"""تقييم النظام (القسم 11).

من غير تقييم ثابت، أي رقم دقة كلام. السكربت بيقرا مجموعة صور مقفولة مع
ملفات إجابة مرجعية، وبيحسب كل خانة لوحدها، وبيطلع eval/report.md.

    python eval/score.py --labels eval/labels --results eval/results

شكل ملف الإجابة (eval/labels/<name>.json):
    {"image": "<name>.jpg", "group": "printed|hand_easy|hand_hard",
     "label": {"medicines": [{"name": "...", "strength": "...", "form": "",
                              "dose": "", "frequency": "", "duration": ""}],
               "unclear": ["..."], "notes": ""}}

شكل نتيجة التشغيل (eval/results/<name>.json): رد /api/v1/read زي ما هو.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

FIELDS = ("name", "strength", "form", "dose", "frequency", "duration")
GROUPS = ("printed", "hand_easy", "hand_hard")


def name_key(text: str) -> str:
    """نسخة مستقلة عشان السكربت يشتغل لوحده."""
    import re
    import unicodedata

    if not text:
        return ""
    out = unicodedata.normalize("NFKC", text).upper()
    for src, dst in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("ڤ", "ف")):
        out = out.replace(src, dst)
    out = re.sub(r"[^\w\s\u0600-\u06FF]+", " ", out)
    tokens = [t for t in out.split() if t and not t.isdigit()]
    return " ".join(tokens[:3])


def field_key(text: str) -> str:
    import re

    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def score_one(label: dict, result: dict) -> dict:
    label_medicines = label.get("medicines") or []
    predicted = result.get("medicines") or []
    label_unclear = label.get("unclear") or []
    predicted_unclear = [item.get("text", "") for item in (result.get("unclear") or [])]

    row = {
        "label_lines": len(label_medicines),
        "predicted_lines": len(predicted),
        "name_exact": 0,
        "name_resolved": 0,
        "fields": {field: {"correct": 0, "wrong": 0, "missing": 0} for field in FIELDS},
        "unclear_truth": len(label_unclear),
        "unclear_hit": 0,
        "unclear_predicted": len(predicted_unclear),
        "unclear_false": 0,
        "agreement": len(predicted) > 0,
        "agreement_wrong": 0,
    }

    matched_label_keys: set[str] = set()
    for index, expected in enumerate(label_medicines):
        guess = predicted[index] if index < len(predicted) else None
        if guess is None:
            for field in FIELDS:
                if (expected.get(field) or "").strip():
                    row["fields"][field]["missing"] += 1
            continue
        key_expected = name_key(expected.get("name", ""))
        key_guess = name_key(guess.get("name", ""))
        if key_expected and key_expected == key_guess:
            row["name_exact"] += 1
            matched_label_keys.add(key_expected)
        validation = guess.get("validation") or {}
        canonical = ((validation.get("match") or {}) or {}).get("canonical_name") or ""
        if validation.get("status") == "in_db" and (
            name_key(canonical) == key_expected or key_guess == key_expected
        ):
            row["name_resolved"] += 1
        if row["agreement"] and key_guess != key_expected:
            row["agreement_wrong"] += 1
        for field in FIELDS:
            expected_value = field_key(expected.get(field, ""))
            guess_value = field_key(guess.get(field, ""))
            if not expected_value and not guess_value:
                continue
            if not guess_value:
                row["fields"][field]["missing"] += 1
            elif expected_value == guess_value:
                row["fields"][field]["correct"] += 1
            else:
                row["fields"][field]["wrong"] += 1

    predicted_keys = [field_key(text) for text in predicted_unclear]
    for text in label_unclear:
        if field_key(text) in predicted_keys:
            row["unclear_hit"] += 1
    row["unclear_false"] = max(0, len(predicted_unclear) - row["unclear_hit"])
    return row


def aggregate(rows: list[dict]) -> dict:
    total = {
        "images": len(rows),
        "label_lines": 0,
        "predicted_lines": 0,
        "name_exact": 0,
        "name_resolved": 0,
        "fields": {field: {"correct": 0, "wrong": 0, "missing": 0} for field in FIELDS},
        "unclear_truth": 0,
        "unclear_hit": 0,
        "unclear_predicted": 0,
        "unclear_false": 0,
        "agreement": 0,
        "agreement_wrong": 0,
    }
    for row in rows:
        for key in ("label_lines", "predicted_lines", "name_exact", "name_resolved",
                    "unclear_truth", "unclear_hit", "unclear_predicted", "unclear_false",
                    "agreement", "agreement_wrong"):
            total[key] += row[key]
        for field in FIELDS:
            for bucket in ("correct", "wrong", "missing"):
                total["fields"][field][bucket] += row["fields"][field][bucket]
    return total


def ratio(numerator: int, denominator: int) -> str:
    if not denominator:
        return "—"
    return f"{100 * numerator / denominator:.1f}% ({numerator}/{denominator})"


def render_table(title: str, total: dict) -> list[str]:
    lines = [f"### {title}", ""]
    lines.append(f"- صور: {total['images']}")
    lines.append(f"- أسماء مطابقة بالحرف: {ratio(total['name_exact'], total['label_lines'])}")
    lines.append(f"- أسماء اتحلت لمنتج في القاعدة: {ratio(total['name_resolved'], total['label_lines'])}")
    lines.append(
        f"- عدد السطور: label {total['label_lines']} · النظام {total['predicted_lines']}"
    )
    lines.append(
        f"- unclear: استرجاع {ratio(total['unclear_hit'], total['unclear_truth'])} · "
        f"زيادة {ratio(total['unclear_false'], max(1, total['unclear_predicted']))}"
    )
    lines.append(
        f"- اتفاق الـ providers: {ratio(total['agreement'], total['images'])} · "
        f"اتفاق غلط: {ratio(total['agreement_wrong'], max(1, total['label_lines']))}"
    )
    lines.append("")
    lines.append("| الخانة | صح | غلط | مش مكتوبة |")
    lines.append("| --- | --- | --- | --- |")
    for field in FIELDS:
        bucket = total["fields"][field]
        lines.append(
            f"| {field} | {ratio(bucket['correct'], bucket['correct'] + bucket['wrong'])} | "
            f"{bucket['wrong']} | {bucket['missing']} |"
        )
    lines.append("")
    return lines


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--labels", default="eval/labels")
    parser.add_argument("--results", default="eval/results")
    parser.add_argument("--out", default="eval/report.md")
    args = parser.parse_args()

    labels_dir = Path(args.labels)
    results_dir = Path(args.results)
    label_files = sorted(labels_dir.glob("*.json"))

    header = [
        "# تقرير التقييم",
        "",
        "> رقم واحد للنظام كله ممنوع. كل رقم بيتكتب معاه عدد الحالات، والمطبوع",
        "> والخط بيتقارنوا في جداول منفصلة. المجموعة مقفولة: ممنوع تتعدل بعد أول قياس.",
        "",
    ]

    if not label_files:
        header += [
            "## مفيش قياس لسه",
            "",
            f"مفيش ملفات إجابة في `{labels_dir}`. ضيف 60 صورة على الأقل:",
            "20 مطبوعة، 20 مكتوبة بإيد بخط واضح، 20 بخط صعب، وكل صورة معاها",
            "ملف إجابة بنفس شكل الـ JSON، مكتوب بإيد من شخصين ومراجَع.",
            "",
            "الأرقام المرجعية اللي النظام لازم يتقارن بيها (القسم 11):",
            "",
            "- مطابقة أسماء متضررة صناعياً في المشروع القديم: 76.6% منتج صح و56.7% صف مطابق بالحرف (20,000 حالة).",
            "- خط حقيقي ما شافهوش الموديل (Tesseract + موديل مدرب على 108 ألف عينة): حوالي 25% مطابقة كاملة.",
            "",
            "أي رقم أعلى من كده محتاج إثبات من نفس المجموعة، مش من صور ظبطت عليها الـ prompt.",
            "",
        ]
        Path(args.out).write_text("\n".join(header), encoding="utf-8")
        print(f"no labels found in {labels_dir}; wrote {args.out} with instructions")
        return 0

    by_group: dict[str, list[dict]] = {group: [] for group in GROUPS}
    by_group["unknown"] = []
    missing_results = 0
    for label_path in label_files:
        label_doc = load_json(label_path)
        group = label_doc.get("group") or "unknown"
        by_group.setdefault(group, [])
        result_path = results_dir / label_path.name
        if not result_path.exists():
            missing_results += 1
            continue
        result_doc = load_json(result_path)
        result = result_doc.get("result", result_doc)
        by_group[group].append(score_one(label_doc.get("label") or {}, result))

    lines = header
    lines.append(f"- ملفات الإجابة: {len(label_files)} · نتايج ناقصة: {missing_results}")
    lines.append("")
    everything: list[dict] = []
    for group in list(GROUPS) + (["unknown"] if by_group.get("unknown") else []):
        rows = by_group.get(group) or []
        if not rows:
            continue
        everything.extend(rows)
        lines += render_table(group, aggregate(rows))
    lines += render_table("الكل", aggregate(everything))
    Path(args.out).write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {args.out} from {len(label_files)} labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
