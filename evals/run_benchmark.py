#!/usr/bin/env python3
"""Run the corpus through the app and print one honest table.

Every image goes through the same two HTTP calls the browser makes: the image
to /extract-text for the OCR text, then that text to
/api/v1/analysis/prescription for the medicines and the interaction cards. No
shortcut through the internals, so a number here is a number the app produces.

    python3 evals/run_benchmark.py                    # whole corpus, one table
    python3 evals/run_benchmark.py --repeat 2         # prove the counts repeat
    python3 evals/run_benchmark.py --formats pharmacy_note plain_paper
    python3 evals/run_benchmark.py --ocr-lang eng+ara # when Tesseract has Arabic

The corpus is built first if it is missing. Results are written to
evals/results/latest.json and evals/results/latest.md.

Nothing here changes the app. If a page fails, the failure is reported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time

EVAL_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(EVAL_DIR)
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
CORPUS_DIR = os.path.join(EVAL_DIR, "corpus")
RESULTS_DIR = os.path.join(EVAL_DIR, "results")

if EVAL_DIR not in sys.path:
    sys.path.insert(0, EVAL_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import build_corpus  # noqa: E402
import judge  # noqa: E402

# One read-only view of the database, shared by every page in this run.
TRUTH = None


def truth():
    global TRUTH
    if TRUTH is None:
        TRUTH = judge.Truth()
    return TRUTH


# ---------------------------------------------------------------------------
# Running the app
# ---------------------------------------------------------------------------


def make_client():
    """The app's own Flask test client, with the corpus's OCR settings."""
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    import app as application  # noqa: WPS433 - imported here so env applies first

    application.app.config["TESTING"] = True
    return application.app.test_client()


def run_one(client, entry: dict, corpus_dir: str) -> dict:
    """Send one image through both routes and score the answer."""
    path = os.path.join(corpus_dir, entry["path"])
    started = time.perf_counter()
    try:
        with open(path, "rb") as handle:
            form = {"image": (handle, os.path.basename(path)), "ocr_engine": "tesseract"}
            # The scan endpoint takes the OCR language as a form field; older
            # builds read OCR_LANG from the environment, which this run also sets.
            language = os.environ.get("OCR_LANG")
            if language:
                form["language"] = language
            response = client.post(
                "/extract-text",
                data=form,
                content_type="multipart/form-data",
            )
        extracted = response.get_json(silent=True) or {}
        if response.status_code != 200 or not extracted.get("success"):
            return failed(entry, extracted.get("error") or f"extract returned {response.status_code}",
                          time.perf_counter() - started)

        analysis_response = client.post(
            "/api/v1/analysis/prescription",
            json={"text": extracted.get("raw_text") or "",
                  "patient_name": None},
        )
        analysis = analysis_response.get_json(silent=True) or {}
        if analysis_response.status_code != 200 or not analysis.get("success"):
            return failed(entry, analysis.get("error") or f"analysis returned {analysis_response.status_code}",
                          time.perf_counter() - started)
    except Exception as exc:  # noqa: BLE001 - a crash on one page is a result, not a stop
        return failed(entry, f"{type(exc).__name__}: {exc}", time.perf_counter() - started)

    elapsed = time.perf_counter() - started
    row = judge.judge_image(entry, extracted, analysis, truth())
    row["seconds"] = round(elapsed, 2)
    return row


def failed(entry: dict, message: str, elapsed: float) -> dict:
    return {
        "id": entry["id"],
        "format": entry["format"],
        "variant": entry["variant"],
        "font_family": entry["font_family"],
        "font_style": entry["font_style"],
        "script": entry["script"],
        "items": len(entry["items"]),
        "detected": 0, "resolved": 0, "correct": 0, "wrong": 0, "missed": len(entry["items"]),
        "extra": 0, "missed_items": [item["rendered_text"] for item in entry["items"]],
        "conflict_cards": 0, "true_conflicts": 0, "false_conflicts": 0, "duplicates": 0,
        "expected_conflicts": 0, "ocr_confidence": None, "ocr_words": None,
        "seconds": round(elapsed, 2), "error": message, "raw_text": "", "lines": [],
        "unsupported_findings": [],
    }


def run_entries(entries: list[dict], corpus_dir: str, jobs: int, progress) -> list[dict]:
    if jobs <= 1:
        client = make_client()
        rows = []
        for index, entry in enumerate(entries, start=1):
            rows.append(run_one(client, entry, corpus_dir))
            progress(index, len(entries), rows[-1])
        return rows

    import multiprocessing

    chunks = [entries[index::jobs] for index in range(jobs)]
    with multiprocessing.get_context("fork").Pool(jobs) as pool:
        results = pool.starmap(worker, [(chunk, corpus_dir) for chunk in chunks])
    by_id = {row["id"]: row for group in results for row in group}
    rows = [by_id[entry["id"]] for entry in entries]
    progress(len(rows), len(rows), None)
    return rows


def worker(chunk: list[dict], corpus_dir: str) -> list[dict]:
    client = make_client()
    return [run_one(client, entry, corpus_dir) for entry in chunk]


# ---------------------------------------------------------------------------
# Environment facts that change the numbers
# ---------------------------------------------------------------------------


def tesseract_facts() -> dict:
    path = shutil.which("tesseract")
    if not path:
        return {"installed": False}
    try:
        version = subprocess.run([path, "--version"], capture_output=True, text=True,
                                 timeout=20).stdout.splitlines()[0].strip()
        languages = subprocess.run([path, "--list-langs"], capture_output=True, text=True,
                                   timeout=20).stdout.split()
    except Exception as exc:  # noqa: BLE001
        return {"installed": True, "path": path, "error": str(exc)}
    return {"installed": True, "path": path, "version": version,
            "languages": [name for name in languages if name not in {"List", "of", "available", "languages", ":"}]}


def git_sha() -> str:
    try:
        return subprocess.run(["git", "-C", REPO_ROOT, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=20).stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


def corpus_fingerprint(manifest: dict) -> str:
    digest = hashlib.sha256()
    digest.update(str(manifest["seed"]).encode())
    for entry in manifest["images"]:
        digest.update(entry["id"].encode())
        digest.update(entry["sha256"].encode())
    return digest.hexdigest()[:16]


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def render_report(rows: list[dict], manifest: dict, facts: dict) -> str:
    everything = judge.aggregate(rows)
    blocks = []

    header = [
        f"Roshtaty benchmark  {facts['when']}",
        f"commit {facts['sha']}   tesseract {facts['tesseract'].get('version', 'missing')}"
        f"   OCR_LANG={facts['ocr_lang']}   python {platform.python_version()}",
        f"corpus seed {manifest['seed']}   fingerprint {facts['fingerprint']}"
        f"   {manifest['image_count']} images, {manifest['item_count']} printed medicine lines",
    ]
    blocks.append("\n".join(header))

    blocks.append(judge.format_table("by format", judge.group_by(rows, "format"),
                                     list(build_corpus.FORMATS)))
    blocks.append(judge.format_table("by font", judge.group_by(rows, "font_family"),
                                     [build_corpus.FONTS[key]["family"]
                                      for key in build_corpus.FONTS]))
    blocks.append(judge.format_table("ALL", {"whole corpus": everything}))

    coverage = [
        "What the pages contained",
        f"  medicine lines printed: {everything['items']}",
        f"  lines called medicine:  {everything['detected']}"
        f"  ({everything['extra']} of them are not on the prescription)",
        f"  resolved to a product:  {everything['resolved']}"
        f" ({everything['resolution_rate']}% of the lines called medicine)",
        f"  correct product:        {everything['correct']}"
        f" ({everything['correct_rate']}% of resolved,"
        f" {everything['line_recall']}% of the {everything['items']} printed lines)",
        f"  wrong product:          {everything['wrong']}",
        f"  printed lines not answered correctly: {everything['missed']}",
        f"  conflict cards: {everything['conflict_cards']}"
        f"  (true {everything['true_conflicts']}, false {everything['false_conflicts']},"
        f" duplicate {everything['duplicates']})"
        f"  of {everything['expected_conflicts']} the pages should produce",
        f"  time: {everything['total_seconds']}s total, {everything['seconds']}s per image",
    ]
    if everything["errors"]:
        coverage.append(f"  pages that failed outright: {everything['errors']}")
    blocks.append("\n".join(coverage))

    worst = judge.worst_cases(rows, 5)
    lines = ["Five worst pages"]
    for row in worst:
        lines.append(
            f"\n  {row['id']}  ({row['font_family']}, {row['script']})\n"
            f"    {row['items']} printed, {row['detected']} detected, {row['resolved']} resolved,"
            f" {row['correct']} correct, {row['wrong']} wrong\n"
            f"    {judge.explain(row)}"
        )
        lines.extend(judge.detail_lines(row))
    blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--corpus", default=CORPUS_DIR)
    parser.add_argument("--rebuild", action="store_true", help="rebuild the corpus first")
    parser.add_argument("--formats", nargs="+", choices=list(build_corpus.FORMATS))
    parser.add_argument("--variants", nargs="+", choices=list(build_corpus.VARIANTS))
    parser.add_argument("--seed", type=int, default=build_corpus.DEFAULT_SEED)
    parser.add_argument("--ocr-lang", default=os.environ.get("OCR_LANG", "eng"),
                        help="Tesseract languages to run with (default: the app's own default)")
    parser.add_argument("--jobs", type=int,
                        default=4 if hasattr(os, "fork") else 1,
                        help="pages to read in parallel (counts do not change)")
    parser.add_argument("--repeat", type=int, default=1,
                        help="run the whole corpus N times and compare the counts")
    parser.add_argument("--out", default=RESULTS_DIR)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    os.environ["OCR_LANG"] = args.ocr_lang
    manifest_path = os.path.join(args.corpus, "manifest.json")
    if args.rebuild or not os.path.exists(manifest_path):
        print(f"building the corpus in {args.corpus} ...", flush=True)
        manifest = build_corpus.build(
            args.corpus, build_corpus.DEFAULT_DB, args.seed,
            args.formats or list(build_corpus.FORMATS),
            args.variants or list(build_corpus.VARIANTS),
            quiet=True,
        )
        print(f"  {manifest['image_count']} images, {manifest['item_count']} medicine lines",
              flush=True)
    else:
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)

    entries = manifest["images"]
    if args.formats:
        entries = [entry for entry in entries if entry["format"] in args.formats]
    if args.variants:
        entries = [entry for entry in entries if entry["variant"] in args.variants]
    if not entries:
        print("no images selected", file=sys.stderr)
        return 2

    truth()

    def progress(done, total, row):
        if args.quiet:
            return
        status = "ok" if row is None or not row["error"] else "failed"
        print(f"\r  {done}/{total} pages read ({status})   ", end="", flush=True)

    runs = []
    for attempt in range(max(1, args.repeat)):
        print(f"\nrun {attempt + 1} of {args.repeat}: {len(entries)} pages, "
              f"{args.jobs} at a time", flush=True)
        started = time.perf_counter()
        rows = run_entries(entries, args.corpus, max(1, args.jobs), progress)
        print(f"\r  {len(rows)} pages in {time.perf_counter() - started:.1f}s          ",
              flush=True)
        runs.append(rows)

    rows = runs[-1]
    facts = {
        "when": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sha": git_sha(),
        "tesseract": tesseract_facts(),
        "ocr_lang": args.ocr_lang,
        "fingerprint": corpus_fingerprint(manifest),
        "seed": manifest["seed"],
        "jobs": args.jobs,
        "python": platform.python_version(),
    }

    report = render_report(rows, manifest, facts)
    print("\n" + report)

    if args.repeat > 1:
        counts = [
            {row["id"]: {key: row[key] for key in ("detected", "resolved", "correct",
                                                   "wrong", "duplicates", "false_conflicts",
                                                   "true_conflicts")}
             for row in run}
            for run in runs
        ]
        identical = all(count == counts[0] for count in counts[1:])
        print(f"\nrepeat check: {'identical counts on every run' if identical else 'COUNTS DIFFERED'}")
        if not identical:
            for attempt, count in enumerate(counts, start=1):
                differing = [key for key in count if count[key] != counts[0].get(key)]
                if differing:
                    print(f"  run {attempt} differs on {len(differing)} pages: {differing[:5]}")

    os.makedirs(args.out, exist_ok=True)
    payload = {
        "facts": facts,
        "manifest": {key: manifest[key] for key in
                     ("seed", "image_count", "item_count", "database_sha256", "generated_by")},
        "totals": judge.aggregate(rows),
        "by_format": judge.group_by(rows, "format"),
        "by_font": judge.group_by(rows, "font_family"),
        "rows": rows,
    }
    json_path = os.path.join(args.out, "latest.json")
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, sort_keys=True)
        handle.write("\n")
    markdown_path = os.path.join(args.out, "latest.md")
    with open(markdown_path, "w", encoding="utf-8") as handle:
        handle.write("# Roshtaty benchmark\n\n```\n" + report + "\n```\n")
    print(f"\nwrote {json_path}\nwrote {markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
