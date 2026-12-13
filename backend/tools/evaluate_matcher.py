#!/usr/bin/env python3
"""Run the medicine matcher over the OCR-style evaluation set and report how it did.

The matcher is backend/services/rx/fuzzy_match.py, the same code the API calls:
one damaged prescription line in, the closest product in the database out, with
a score and a confidence band. This script feeds it the generated set, compares
the pick with the product the line was built from, and writes the numbers plus
the worst failure cases to a results file.

Three levels of correct, because the database holds the same product once per
pack size and once per registry row:

    exact_row      the exact row the line was built from
    right_product  same brand, same dosage form, and the strength the line names
    right_brand    same brand, whatever the form

right_product is the headline. See data/training/README.md for what the numbers
mean and what they do not mean.

The run is resumable: every answer is appended to a raw file as it is produced,
so a long run can be stopped and started again without losing work.

Usage:
    python3 backend/tools/evaluate_matcher.py --split heldout
    python3 backend/tools/evaluate_matcher.py --split both --jobs 4
    python3 backend/tools/evaluate_matcher.py --split both --sample 20000   # fixed random sample
    python3 backend/tools/evaluate_matcher.py --split heldout --max-seconds 600 --resume
    python3 backend/tools/evaluate_matcher.py --split arabic
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import multiprocessing
import os
import platform
import re
import random
import sys
import time
from collections import Counter, defaultdict

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from services.rx import normalize  # noqa: E402
from services.rx.fuzzy_match import get_index  # noqa: E402

DEFAULT_DB = os.path.join(REPO_ROOT, "data", "roshtaty_medicines.db")
DEFAULT_DATA = os.path.join(REPO_ROOT, "data", "training")
DEFAULT_OUT = os.path.join(DEFAULT_DATA, "results")

SPLIT_FILES = {
    "train": "ocr_eval_train.jsonl.gz",
    "heldout": "ocr_eval_heldout.jsonl.gz",
    "arabic": "arabic_eval_heldout.jsonl.gz",
}
HAND_FILE = "hand_transcribed_prescription_lines.jsonl"

BANDS = ("high", "medium", "low")


# --------------------------------------------------------------------------
# reading the set
# --------------------------------------------------------------------------


def read_cases(path: str, sample: int, sample_seed: int) -> list[dict]:
    """All cases, or a fixed random sample of them, in file order."""
    cases: list[dict] = []
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                cases.append(json.loads(line))
    if sample and sample < len(cases):
        rng = random.Random(f"{sample_seed}:{os.path.basename(path)}")
        picked = sorted(rng.sample(range(len(cases)), sample))
        cases = [cases[index] for index in picked]
    return cases


def count_cases(path: str) -> int:
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def count_lines(path: str) -> int:
    if not os.path.isfile(path):
        return 0
    with open(path, "r", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


# --------------------------------------------------------------------------
# one answer
# --------------------------------------------------------------------------


def strength_parts(values) -> set[str]:
    """The parts of a strength, so 125MG matches 125MG/5ML.

    Written here rather than taken from the matcher's normaliser, so the judge
    keeps its own definition of what the strength on the line says.
    """
    out: set[str] = set()
    for value in values or ():
        for part in re.split(r"[/+\\]", value or ""):
            part = part.strip().upper()
            if part:
                out.add(part)
    return out


def judge(case: dict, match: dict) -> dict:
    """Compare one matcher answer with the product the line was built from."""
    truth = case["truth"]
    line = case["line"]
    candidate = match.get("candidate")
    required_forms = normalize.forms(line)
    line_strengths = normalize.strengths(line)

    base = {
        "id": case["id"],
        "line": line,
        "ops": case.get("ops", []),
        "context": case.get("context", []),
        "severity": case.get("severity", 0),
        "mode": case.get("mode", "latin"),
        "tier": truth["tier"],
        "form": truth["form_family"],
        "truth_brand": truth["brand"],
        "truth_form": truth["form_family"],
        "truth_strength": truth["strength"],
    }

    if candidate is None:
        base.update(
            {
                "pred_brand": None,
                "pred_form": None,
                "pred_strength": None,
                "score": 0.0,
                "confidence": 0.0,
                "band": "none",
                "needs_review": True,
                "exact_row": False,
                "right_product": False,
                "right_brand": False,
                "failure": "no_candidate",
            }
        )
        return base

    pred_brand_key = " ".join(normalize.name_tokens(candidate.get("brand_name") or ""))
    truth_brand_key = truth["brand_key"]
    brand_ok = pred_brand_key == truth_brand_key
    form_ok = (not required_forms) or (normalize.form_family(candidate.get("dosage_form_code")) in required_forms)

    # Strength is judged from the row the line was built from, not from the
    # matcher's own flag, so a matcher change cannot move this number by itself.
    # Components are compared because a syrup is written 125MG/5ML and the line
    # often carries only the 125MG.
    line_parts = strength_parts(line_strengths)
    truth_parts = strength_parts(
        normalize.strengths(truth.get("brand") or "") | normalize.strengths(truth.get("strength") or "")
    )
    pred_parts = strength_parts(
        normalize.strengths(candidate.get("brand_name") or "")
        | normalize.strengths(candidate.get("strength") or "")
    )
    # The line has to agree with the row it was built from, and the pick has to
    # agree with the line. Judged from the text, never from the matcher's flag.
    strength_ok = (
        (not line_parts) or bool(line_parts & truth_parts)
    ) and ((not line_parts) or bool(line_parts & pred_parts))

    # The database holds some products more than once with the same brand, form
    # and strength, and no pack data to tell those rows apart. Picking either of
    # them is the same row to a pharmacist, so that counts as the exact row.
    same_row = (
        brand_ok
        and normalize.form_family(candidate.get("dosage_form_code")) == (truth.get("form_family") or None)
        and pred_parts == truth_parts
    )
    exact_row = (
        candidate.get("tier") == truth["tier"] and candidate.get("product_id") == truth["product_id"]
    ) or same_row
    right_product = bool(brand_ok and form_ok and strength_ok)

    if right_product:
        failure = ""
    elif brand_ok and not form_ok:
        failure = "wrong_form"
    elif brand_ok and form_ok and not strength_ok:
        failure = "wrong_strength"
    else:
        short, long = sorted((pred_brand_key, truth_brand_key), key=len)
        near = bool(short) and (short in long or (len(short) >= 4 and short[:4] == long[:4]))
        failure = "near_miss_brand" if near else "wrong_drug"

    base.update(
        {
            "pred_brand": candidate.get("brand_name"),
            "pred_form": candidate.get("dosage_form"),
            "pred_strength": candidate.get("strength"),
            "score": candidate.get("score", 0.0),
            "confidence": candidate.get("confidence", 0.0),
            "band": candidate.get("band", "low"),
            "needs_review": bool(match.get("needs_review")),
            "exact_row": bool(exact_row),
            "right_product": right_product,
            "right_brand": bool(brand_ok),
            "failure": failure,
        }
    )
    return base


def _worker_chunk(payload: tuple[str, list[dict]]) -> list[dict]:
    db_path, chunk = payload
    index = get_index(db_path)
    return [judge(case, index.match_line(case["line"])) for case in chunk]


def run_matching(cases: list[dict], db_path: str, jobs: int) -> list[dict]:
    """Answer every case, spread over worker processes. Order is kept."""
    chunk_size = 500
    chunks = [(db_path, cases[i : i + chunk_size]) for i in range(0, len(cases), chunk_size)]
    results: list[dict] = []
    with multiprocessing.Pool(processes=jobs) as pool:
        for chunk_result in pool.imap(_worker_chunk, chunks):
            results.extend(chunk_result)
    return results


# --------------------------------------------------------------------------
# running the matcher, resumably
# --------------------------------------------------------------------------


def run_split(split: str, cases: list[dict], args, raw_path: str) -> int:
    """Answer as many cases as fit in the time budget. Returns how many were done."""
    done = count_lines(raw_path)
    if done >= len(cases):
        print(f"{split}: already done ({done} cases in {os.path.basename(raw_path)})", flush=True)
        return 0

    remaining = cases[done:]
    print(f"{split}: {done}/{len(cases)} already answered, {len(remaining)} to go", flush=True)
    started = time.time()
    answered = 0
    index = get_index(args.db)

    with open(raw_path, "a", encoding="utf-8") as raw:
        for case in remaining:
            raw.write(json.dumps(judge(case, index.match_line(case["line"])), sort_keys=True))
            raw.write("\n")
            answered += 1
            if answered % 200 == 0:
                raw.flush()
                if args.max_seconds and time.time() - started > args.max_seconds:
                    break
            if answered % 1000 == 0:
                rate = answered / max(1e-9, time.time() - started)
                print(f"  {done + answered}/{len(cases)} lines, {rate:.0f} lines/s", flush=True)
    print(f"{split}: answered {answered} this run, {done + answered}/{len(cases)} total", flush=True)
    return answered


# --------------------------------------------------------------------------
# the numbers
# --------------------------------------------------------------------------


def rate(hits: int, total: int) -> float:
    return round(hits / total, 4) if total else 0.0


def summarise(results: list[dict]) -> dict:
    total = len(results)
    picks = sum(1 for item in results if item["pred_brand"] is not None)
    exact = sum(1 for item in results if item["exact_row"])
    product = sum(1 for item in results if item["right_product"])
    brand = sum(1 for item in results if item["right_brand"])
    reviewed = sum(1 for item in results if item["needs_review"])

    bands = {}
    for band in BANDS:
        in_band = [item for item in results if item["band"] == band]
        correct = sum(1 for item in in_band if item["right_product"])
        bands[band] = {
            "cases": len(in_band),
            "share": rate(len(in_band), total),
            "right_product": correct,
            "precision": rate(correct, len(in_band)),
        }

    failures = Counter(item["failure"] for item in results if item["failure"])
    failure_examples: dict[str, list[dict]] = defaultdict(list)
    for item in results:
        if item["failure"] and len(failure_examples[item["failure"]]) < 5:
            failure_examples[item["failure"]].append(
                {"line": item["line"], "expected": item["truth_brand"], "got": item["pred_brand"]}
            )

    def breakdown(key_fn, label: str) -> dict:
        buckets: dict[str, dict] = defaultdict(lambda: {"cases": 0, "right_product": 0})
        for item in results:
            for key in key_fn(item):
                buckets[key]["cases"] += 1
                if item["right_product"]:
                    buckets[key]["right_product"] += 1
        return {
            label: {
                key: {"cases": value["cases"], "accuracy": rate(value["right_product"], value["cases"])}
                for key, value in sorted(buckets.items(), key=lambda pair: -pair[1]["cases"])
            }
        }

    by_op = defaultdict(lambda: {"cases": 0, "right_product": 0})
    for item in results:
        for op in item["ops"]:
            by_op[op]["cases"] += 1
            if item["right_product"]:
                by_op[op]["right_product"] += 1

    confident = [item for item in results if not item["needs_review"]]
    high = [item for item in results if item["band"] == "high"]

    return {
        "cases": total,
        "picks": picks,
        "no_candidate": total - picks,
        "exact_row": {"count": exact, "accuracy": rate(exact, total)},
        "right_product": {"count": product, "accuracy": rate(product, total)},
        "right_brand": {"count": brand, "accuracy": rate(brand, total)},
        "precision_overall": rate(product, picks),
        "needs_review": {"count": reviewed, "share": rate(reviewed, total)},
        "confident_subset": {
            "cases": len(confident),
            "share": rate(len(confident), total),
            "precision": rate(sum(1 for item in confident if item["right_product"]), len(confident)),
        },
        "high_band_subset": {
            "cases": len(high),
            "share": rate(len(high), total),
            "precision": rate(sum(1 for item in high if item["right_product"]), len(high)),
        },
        "bands": bands,
        "failures": dict(failures),
        "failure_examples": dict(failure_examples),
        **breakdown(lambda item: [item["mode"]], "by_mode"),
        **breakdown(lambda item: [str(item["severity"])], "by_severity"),
        **breakdown(lambda item: [item["tier"]], "by_tier"),
        **breakdown(lambda item: [item["form"] or "unknown"], "by_form"),
        "by_operator": {
            key: {"cases": value["cases"], "accuracy": rate(value["right_product"], value["cases"])}
            for key, value in sorted(by_op.items(), key=lambda pair: -pair[1]["cases"])
        },
    }


def worst_failures(results: list[dict], limit: int) -> list[dict]:
    """Confidently wrong first: that is the case that would mislead a pharmacist."""
    band_rank = {"high": 0, "medium": 1, "low": 2, "none": 3}
    failures = [item for item in results if item["failure"]]
    failures.sort(key=lambda item: (band_rank.get(item["band"], 3), -item["confidence"], -item["severity"]))
    return failures[:limit]


def write_failure_csv(path: str, failures: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "id",
                "band",
                "confidence",
                "failure",
                "line",
                "expected_brand",
                "expected_form",
                "expected_strength",
                "got_brand",
                "got_form",
                "got_strength",
                "ops",
                "context",
            ]
        )
        for item in failures:
            writer.writerow(
                [
                    item["id"],
                    item["band"],
                    item["confidence"],
                    item["failure"],
                    item["line"],
                    item["truth_brand"],
                    item["truth_form"],
                    item["truth_strength"] or "",
                    item["pred_brand"] or "",
                    item["pred_form"] or "",
                    item["pred_strength"] or "",
                    " ".join(item["ops"]),
                    " ".join(item["context"]),
                ]
            )


def percent(value: float) -> str:
    return f"{100 * value:.1f}%"


def markdown_report(summary: dict, split: str, failures: list[dict]) -> str:
    lines = [f"# Matcher results, {split} split", ""]
    lines.append(f"- cases: {summary['cases']}")
    lines.append(f"- exact row recovered: {summary['exact_row']['count']} ({percent(summary['exact_row']['accuracy'])})")
    lines.append(f"- right product recovered: {summary['right_product']['count']} ({percent(summary['right_product']['accuracy'])})")
    lines.append(f"- right brand recovered: {summary['right_brand']['count']} ({percent(summary['right_brand']['accuracy'])})")
    lines.append(f"- precision over lines that got a pick: {percent(summary['precision_overall'])}")
    lines.append(f"- lines flagged for review: {summary['needs_review']['count']} ({percent(summary['needs_review']['share'])})")
    lines.append(f"- precision where the matcher did not ask for review: {percent(summary['confident_subset']['precision'])} on {percent(summary['confident_subset']['share'])} of lines")
    lines.append("")
    lines.append("## Confidence bands")
    lines.append("")
    lines.append("| band | cases | share | precision |")
    lines.append("| --- | --- | --- | --- |")
    for band in BANDS:
        entry = summary["bands"][band]
        lines.append(f"| {band} | {entry['cases']} | {percent(entry['share'])} | {percent(entry['precision'])} |")
    lines.append("")
    lines.append("## Accuracy by kind of damage")
    lines.append("")
    lines.append("| operators on the line | cases | accuracy |")
    lines.append("| --- | --- | --- |")
    for operator, entry in summary["by_operator"].items():
        lines.append(f"| {operator} | {entry['cases']} | {percent(entry['accuracy'])} |")
    lines.append("")
    lines.append("| edits | cases | accuracy |")
    lines.append("| --- | --- | --- |")
    for severity, entry in summary["by_severity"].items():
        lines.append(f"| {severity} | {entry['cases']} | {percent(entry['accuracy'])} |")
    lines.append("")
    lines.append("## Failures")
    lines.append("")
    lines.append("| kind | cases |")
    lines.append("| --- | --- |")
    for kind, count in sorted(summary["failures"].items(), key=lambda pair: -pair[1]):
        lines.append(f"| {kind} | {count} |")
    lines.append("")
    if failures:
        lines.append("## Worst failure cases")
        lines.append("")
        lines.append("| band | confidence | line | expected | got |")
        lines.append("| --- | --- | --- | --- | --- |")
        for item in failures[:25]:
            lines.append(
                f"| {item['band']} | {item['confidence']} | `{item['line'][:60]}` | {item['truth_brand']} | {item['pred_brand'] or '-'} |"
            )
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the medicine matcher on the OCR-style set.")
    parser.add_argument(
        "--split",
        default="heldout",
        choices=("train", "heldout", "both", "real", "arabic"),
        help="which set to run",
    )
    parser.add_argument("--db", default=DEFAULT_DB, help="medicine database")
    parser.add_argument("--data-dir", default=DEFAULT_DATA, help="folder holding the generated set")
    parser.add_argument("--out", default=DEFAULT_OUT, help="folder for the results files")
    parser.add_argument("--sample", type=int, default=0, help="run a fixed random sample of N cases (0 = all)")
    parser.add_argument("--sample-seed", type=int, default=424242, help="seed for --sample")
    parser.add_argument("--jobs", type=int, default=1, help="worker processes for the batch runner (default 1)")
    parser.add_argument("--max-seconds", type=int, default=0, help="stop cleanly after N seconds and keep the work done")
    parser.add_argument("--worst", type=int, default=60, help="how many failure cases to write out")
    parser.add_argument("--rebuild", action="store_true", help="throw away answers from an earlier run and start again")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    raw_dir = os.path.join(args.out, "_raw")
    os.makedirs(raw_dir, exist_ok=True)
    splits = ["train", "heldout"] if args.split == "both" else [args.split]
    overall = {}
    pending = False

    for split in splits:
        path = os.path.join(args.data_dir, HAND_FILE if split == "real" else SPLIT_FILES[split])
        if not os.path.isfile(path):
            print(f"missing {path}, run backend/tools/build_ocr_eval_set.py first", file=sys.stderr)
            return 2
        if split == "real":
            print(
                f"{split}: these lines were transcribed by hand from the prescription photo, "
                "not produced by any OCR engine. They measure the matcher, not the reader.",
                flush=True,
            )
        cases = read_cases(path, args.sample, args.sample_seed)
        raw_path = os.path.join(raw_dir, f"{split}.jsonl")
        if args.rebuild and os.path.isfile(raw_path):
            os.remove(raw_path)

        if args.jobs > 1:
            # The batch runner answers everything in one pass and writes the raw file itself.
            done = count_lines(raw_path)
            if done < len(cases):
                started = time.time()
                results = run_matching(cases[done:], args.db, args.jobs)
                with open(raw_path, "a", encoding="utf-8") as raw:
                    for item in results:
                        raw.write(json.dumps(item, sort_keys=True))
                        raw.write("\n")
                print(f"{split}: answered {len(results)} in {time.time() - started:.0f}s", flush=True)
        else:
            run_split(split, cases, args, raw_path)

        done = count_lines(raw_path)
        if done < len(cases):
            pending = True
            print(f"{split}: {done}/{len(cases)} answered, run again to continue", flush=True)
            continue

        with open(raw_path, "r", encoding="utf-8") as handle:
            results = [json.loads(line) for line in handle if line.strip()]

        summary = summarise(results)
        summary.update(
            {
                "split": split,
                "source_file": os.path.basename(path),
                "database": os.path.relpath(os.path.abspath(args.db), REPO_ROOT),
                "sampled": bool(args.sample and args.sample < count_cases(path)),
                "sample_size": args.sample if args.sample else 0,
                "sample_seed": args.sample_seed,
                "python": platform.python_version(),
            }
        )
        failures = worst_failures(results, args.worst)
        write_failure_csv(os.path.join(args.out, f"worst_failures_{split}.csv"), failures)
        with open(os.path.join(args.out, f"{split}_results.json"), "w", encoding="utf-8") as handle:
            json.dump(summary, handle, indent=2, sort_keys=True)
            handle.write("\n")
        with open(os.path.join(args.out, f"{split}_summary.md"), "w", encoding="utf-8") as handle:
            handle.write(markdown_report(summary, split, failures))

        overall[split] = summary
        print(
            f"  right product {percent(summary['right_product']['accuracy'])}, "
            f"exact row {percent(summary['exact_row']['accuracy'])}, "
            f"high band {percent(summary['bands']['high']['precision'])} precision on "
            f"{percent(summary['bands']['high']['share'])} of lines",
            flush=True,
        )

    if len(overall) > 1:
        with open(os.path.join(args.out, "summary.md"), "w", encoding="utf-8") as handle:
            handle.write("# Matcher results, train and held-out\n\n")
            handle.write("| split | cases | right product | exact row | right brand | high band precision |\n")
            handle.write("| --- | --- | --- | --- | --- | --- |\n")
            for split, summary in overall.items():
                handle.write(
                    f"| {split} | {summary['cases']} | {percent(summary['right_product']['accuracy'])} | "
                    f"{percent(summary['exact_row']['accuracy'])} | {percent(summary['right_brand']['accuracy'])} | "
                    f"{percent(summary['bands']['high']['precision'])} |\n"
                )
            handle.write("\nThe held-out split is the number that matters: it was mangled with a different seed.\n")

    return 1 if pending else 0


if __name__ == "__main__":
    raise SystemExit(main())
