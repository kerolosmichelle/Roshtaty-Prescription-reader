#!/usr/bin/env python3
"""Measure the OCR reader on the phone-photo evaluation set.

`build_ocr_eval_images.py` produces the images and the lines each one contains.
This script runs the reader over every image (the same `read_prescription` the
API calls) and reports, per image and in total:

    lines detected   how many text lines came back
    mean confidence  Tesseract's own word-weighted confidence for the page
    lines resolved   how many of the lines the image actually contains came
                     back close enough to be read as that line (similarity >= 0.90)
    characters       character error rate against the whole expected text
    seconds          wall-clock time for one page

Similarity is computed on lowercased alphanumerics only, so punctuation and
spacing differences do not count as misses. A line is "resolved" at 0.90 and
"found" at 0.75; both are reported.

Usage:
    python3 backend/tools/evaluate_ocr.py --label baseline
    python3 backend/tools/evaluate_ocr.py --label new --out data/training/results
"""

from __future__ import annotations

import argparse
import glob
import multiprocessing
import json
import os
import re
import sys
import time

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from ocr import read_prescription  # noqa: E402

DEFAULT_IMAGES = os.path.join(REPO_ROOT, "data", "training", "ocr_images")
DEFAULT_OUT = os.path.join(REPO_ROOT, "data", "training", "results")

RESOLVED = 0.90
FOUND = 0.75


def normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def edit_distance(left: str, right: str) -> int:
    """Levenshtein distance, the plain one: no junk heuristics on long strings."""
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, left_char in enumerate(left, start=1):
        current = [i]
        for j, right_char in enumerate(right, start=1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


def similarity(left: str, right: str) -> float:
    left, right = normalise(left), normalise(right)
    if not left or not right:
        return 0.0
    return 1.0 - edit_distance(left, right) / max(len(left), len(right))


def load_truth(images_dir: str) -> dict:
    truth = {}
    for path in glob.glob(os.path.join(images_dir, "*.truth.json")):
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        truth[data["sample"]] = data["lines"]
    return truth


def expected_lines(lines: dict) -> list[str]:
    flat: list[str] = []
    for group in ("clinic", "doctor", "patient", "medicines", "advice"):
        flat.extend(lines.get(group, []))
    return flat


def medicine_lines(lines: dict) -> list[str]:
    return list(lines.get("medicines", []))


def score_image(text: str, truth: dict) -> dict:
    """Compare one page of OCR text with the lines the image contains."""
    got_lines = [line.strip() for line in text.splitlines() if line.strip()]
    expected = expected_lines(truth)
    medicines = medicine_lines(truth)

    def best(line: str) -> float:
        return max((similarity(line, got) for got in got_lines), default=0.0)

    per_line = {line: round(best(line), 3) for line in expected}
    resolved = sum(1 for value in per_line.values() if value >= RESOLVED)
    found = sum(1 for value in per_line.values() if value >= FOUND)
    medicine_scores = {line: per_line[line] for line in medicines}
    medicine_resolved = sum(1 for value in medicine_scores.values() if value >= RESOLVED)

    return {
        "lines_detected": len(got_lines),
        "expected_lines": len(expected),
        "lines_found": found,
        "lines_resolved": resolved,
        "medicine_lines": len(medicines),
        "medicine_lines_resolved": medicine_resolved,
        "cer": round(1.0 - similarity(" ".join(expected), text), 3),
        "per_line": per_line,
    }


def score_path(job: tuple) -> dict:
    """Read one image and score it against the lines it contains."""
    path, lines = job
    base = os.path.basename(path)
    sample, _, rest = base.partition("--")
    variant = rest.rsplit(".", 1)[0]

    started = time.perf_counter()
    result = read_prescription(path)
    seconds = round(time.perf_counter() - started, 2)

    return {
        "image": base,
        "sample": sample,
        "variant": variant,
        "confidence": result["confidence"],
        "word_count": result["word_count"],
        "seconds": seconds,
        **score_image(result["text"], lines),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Score the OCR reader on the phone-photo set.")
    parser.add_argument("--images", default=DEFAULT_IMAGES, help="folder from build_ocr_eval_images.py")
    parser.add_argument("--out", default=DEFAULT_OUT, help="folder for the results files")
    parser.add_argument("--label", default="run", help="name for this run, e.g. baseline or new")
    parser.add_argument("--limit", type=int, default=0, help="only run the first N images")
    parser.add_argument("--jobs", type=int, default=1, help="worker processes (default 1)")
    args = parser.parse_args()

    truth = load_truth(args.images)
    if not truth:
        print(f"no truth sidecars in {args.images}; run backend/tools/build_ocr_eval_images.py", file=sys.stderr)
        return 2

    images = sorted(
        path
        for path in glob.glob(os.path.join(args.images, "*"))
        if path.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"))
    )
    if args.limit:
        images = images[: args.limit]

    jobs = [(path, truth[os.path.basename(path).split("--")[0]]) for path in images]
    jobs = [job for job in jobs if job[1] is not None]

    if args.jobs > 1:
        with multiprocessing.Pool(processes=args.jobs) as pool:
            rows = pool.map(score_path, jobs)
    else:
        rows = [score_path(job) for job in jobs]

    for row in rows:
        print(
            f"{row['image']:<42} lines {row['lines_detected']:>3}  "
            f"resolved {row['lines_resolved']:>2}/{row['expected_lines']:<2}  "
            f"medicines {row['medicine_lines_resolved']}/{row['medicine_lines']}  "
            f"conf {row['confidence']:>5}  cer {row['cer']:.2f}  {row['seconds']:>5}s",
            flush=True,
        )

    if not rows:
        print("no images matched the truth sidecars", file=sys.stderr)
        return 2

    total_expected = sum(row["expected_lines"] for row in rows)
    total_resolved = sum(row["lines_resolved"] for row in rows)
    total_found = sum(row["lines_found"] for row in rows)
    total_detected = sum(row["lines_detected"] for row in rows)
    total_medicines = sum(row["medicine_lines"] for row in rows)
    total_medicine_resolved = sum(row["medicine_lines_resolved"] for row in rows)
    photos = [row for row in rows if row["variant"] != "clean"]
    clean = [row for row in rows if row["variant"] == "clean"]

    def mean(values: list[float]) -> float:
        return round(sum(values) / len(values), 2) if values else 0.0

    summary = {
        "label": args.label,
        "images": len(rows),
        "photo_images": len(photos),
        "lines_detected": total_detected,
        "lines_expected": total_expected,
        "lines_found": total_found,
        "lines_resolved": total_resolved,
        "lines_resolved_rate": round(total_resolved / total_expected, 3) if total_expected else 0.0,
        "medicine_lines_resolved": total_medicine_resolved,
        "medicine_lines": total_medicines,
        "medicine_rate": round(total_medicine_resolved / total_medicines, 3) if total_medicines else 0.0,
        "mean_confidence_all": mean([row["confidence"] for row in rows]),
        "mean_confidence_photos": mean([row["confidence"] for row in photos]),
        "mean_cer_all": mean([row["cer"] for row in rows]),
        "mean_cer_photos": mean([row["cer"] for row in photos]),
        "mean_seconds_all": mean([row["seconds"] for row in rows]),
        "mean_seconds_photos": mean([row["seconds"] for row in photos]),
        "clean_lines_resolved": sum(row["lines_resolved"] for row in clean),
        "clean_lines_expected": sum(row["expected_lines"] for row in clean),
        "clean_mean_confidence": mean([row["confidence"] for row in clean]),
        "clean_mean_cer": mean([row["cer"] for row in clean]),
        "clean_mean_seconds": mean([row["seconds"] for row in clean]),
        "rows": rows,
    }

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, f"ocr_{args.label}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2, sort_keys=True)
        handle.write("\n")

    print("")
    print(f"== {args.label}: {len(rows)} images ({len(photos)} photos, {len(clean)} clean scans)")
    print(f"   lines resolved   {total_resolved}/{total_expected}  ({100 * summary['lines_resolved_rate']:.1f}%)")
    print(f"   medicines        {total_medicine_resolved}/{total_medicines}  ({100 * summary['medicine_rate']:.1f}%)")
    print(f"   mean confidence  {summary['mean_confidence_all']} all / {summary['mean_confidence_photos']} photos")
    print(f"   mean CER         {summary['mean_cer_all']} all / {summary['mean_cer_photos']} photos")
    print(f"   mean seconds     {summary['mean_seconds_all']} all / {summary['mean_seconds_photos']} photos")
    print(f"   written to {os.path.relpath(path, REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
