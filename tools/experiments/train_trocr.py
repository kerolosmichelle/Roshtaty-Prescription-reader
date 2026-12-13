#!/usr/bin/env python3
"""Fine-tune TrOCR on a folder of labelled handwriting lines. Experiment only.

This is the scaffold for the data plan in docs/handwriting-data-plan.md. It is
not imported by the app and it does not touch the reading path in backend/.

Input is a folder holding line images and one labels file, one JSON object per
line:

    {"image": "rx_0001.png", "text": "Congestal tab", "brand": "Congestal",
     "strength": null, "form": "tablet", "writer": "w01", "lang": "en"}

Only `image`, `text` and `writer` are needed to train. The other fields are kept
because the matcher will want them later.

Two commands:

    # 1. prove the plumbing on a generated sample (no real data needed)
    python tools/experiments/train_trocr.py --make-sample /tmp/hw-sample
    python tools/experiments/train_trocr.py --data /tmp/hw-sample --out /tmp/hw-run \
        --max-steps 4 --epochs 1

    # 2. the real run, once there is real data
    python tools/experiments/train_trocr.py --data data/handwriting --out runs/v1

The split is by writer, not by line: every line of a held-out writer stays out
of training, so the reported number is a number about handwriting the model has
never seen. That is the only number worth having.

The generated sample proves the pipeline runs. It says nothing about accuracy:
the images are drawn by a program, there are three writers' worth of variation,
and a model trained on them has learned nothing about real handwriting.
"""

import argparse
import json
import os
import random
import sys
import time

DEFAULT_MODEL = "microsoft/trocr-base-handwritten"

SAMPLE_TEXTS = [
    ("Congestal tab", "Congestal", "tablet"),
    ("Zithromax tab 500mg 24", "Zithromax", "tablet"),
    ("Betaderm cream", "Betaderm", "cream"),
    ("Augmentin 625mg 1x2", "Augmentin", "tablet"),
    ("Panadol 500mg 1x3", "Panadol", "tablet"),
    ("Ventolin inhaler", "Ventolin", "inhaler"),
    ("Omeprazole 20mg cap", "Omeprazole", "capsule"),
    ("Cetirizine 10mg tab", "Cetirizine", "tablet"),
]


# --------------------------------------------------------------------- sample
def make_sample(target, writers=3, lines_per_writer=8, seed=7):
    """Draw a tiny synthetic set so the pipeline can be run without real data."""
    from PIL import Image, ImageDraw, ImageFont

    os.makedirs(target, exist_ok=True)
    rng = random.Random(seed)
    labels = []

    # Different sizes and ink colours stand in for different writers. This is
    # not handwriting and is not meant to look like it.
    inks = [(20, 20, 120), (10, 70, 40), (90, 20, 20), (0, 0, 0)]
    sizes = [30, 34, 38, 42]

    for w in range(writers):
        writer = f"w{w + 1:02d}"
        size = sizes[w % len(sizes)]
        ink = inks[w % len(inks)]
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", size)
        except OSError:
            font = ImageFont.load_default()

        for i in range(lines_per_writer):
            text, brand, form = SAMPLE_TEXTS[(w * lines_per_writer + i) % len(SAMPLE_TEXTS)]
            image = Image.new("RGB", (900, 96), "white")
            draw = ImageDraw.Draw(image)
            draw.text((18, 24), text, font=font, fill=ink)
            name = f"{writer}_{i:03d}.png"
            image.save(os.path.join(target, name))
            labels.append({
                "image": name,
                "text": text,
                "brand": brand,
                "strength": None,
                "form": form,
                "writer": writer,
                "lang": "en",
                "synthetic": True,
            })

    with open(os.path.join(target, "labels.jsonl"), "w", encoding="utf-8") as fh:
        for row in labels:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"wrote {len(labels)} synthetic lines and labels.jsonl to {target}")
    print("This sample proves the plumbing runs. It is not handwriting and a "
          "model trained on it has learned nothing.")


# ---------------------------------------------------------------------- data
def load_labels(data_dir):
    path = os.path.join(data_dir, "labels.jsonl")
    if not os.path.isfile(path):
        sys.exit(f"no labels.jsonl in {data_dir}")
    rows = []
    with open(path, encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                sys.exit(f"{path}:{number}: not valid JSON ({exc})")
            if "image" not in row or "text" not in row or "writer" not in row:
                sys.exit(f"{path}:{number}: needs image, text and writer")
            image_path = os.path.join(data_dir, row["image"])
            if not os.path.isfile(image_path):
                sys.exit(f"{path}:{number}: missing image {row['image']}")
            row["path"] = image_path
            rows.append(row)
    if not rows:
        sys.exit(f"{path}: no usable lines")
    return rows


def split_by_writer(rows, heldout_fraction=0.2, seed=13):
    """Keep whole writers out of training. This is the only honest split."""
    writers = sorted({r["writer"] for r in rows})
    if len(writers) < 2:
        sys.exit("need at least two writers: one to train on, one to test on. "
                 "The split is by writer, so a single writer cannot be split.")
    shuffled = writers[:]
    random.Random(seed).shuffle(shuffled)
    n_heldout = max(1, round(len(writers) * heldout_fraction))
    heldout = set(shuffled[:n_heldout])
    train = [r for r in rows if r["writer"] not in heldout]
    test = [r for r in rows if r["writer"] in heldout]
    return train, test, sorted(heldout), writers


# ------------------------------------------------------------------- metrics
def levenshtein(a, b):
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def character_error_rate(truth, guess):
    truth = " ".join((truth or "").split()).lower()
    guess = " ".join((guess or "").split()).lower()
    return levenshtein(truth, guess) / max(len(truth), 1)


# -------------------------------------------------------------------- train
def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", help="folder with line images and labels.jsonl")
    ap.add_argument("--out", default="runs/trocr-rx", help="where the checkpoint goes")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--epochs", type=float, default=3)
    ap.add_argument("--batch-size", type=int, default=1)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--max-steps", type=int, default=0, help="0 = run every epoch")
    ap.add_argument("--max-new-tokens", type=int, default=64)
    ap.add_argument("--heldout-fraction", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--freeze-encoder", action="store_true", default=True)
    ap.add_argument("--no-freeze-encoder", dest="freeze_encoder", action="store_false")
    ap.add_argument("--train-scope", default="decoder", choices=["all", "decoder", "head"],
                    help="head trains only the output projection, the smallest run that "
                         "still exercises the loop (needs under 2 GB of RAM)")
    ap.add_argument("--optimizer", default="adamw", choices=["adamw", "sgd"],
                    help="sgd has no momentum state and fits in less memory")
    ap.add_argument("--make-sample", help="write a synthetic sample here and exit")
    args = ap.parse_args()

    if args.make_sample:
        make_sample(args.make_sample)
        return
    if not args.data:
        sys.exit("give --data, or --make-sample to generate a test set")

    try:
        import torch
        from PIL import Image
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    except ImportError as exc:  # pragma: no cover
        sys.exit(f"missing dependency ({exc}). Run: pip install torch transformers")

    rows = load_labels(args.data)
    train_rows, test_rows, heldout_writers, all_writers = split_by_writer(
        rows, args.heldout_fraction, args.seed)
    print(f"{len(rows)} lines, {len(all_writers)} writers")
    print(f"train: {len(train_rows)} lines / {len(all_writers) - len(heldout_writers)} writers")
    print(f"held out: {len(test_rows)} lines / {len(heldout_writers)} writers {heldout_writers}")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"device: {device}")
    processor = TrOCRProcessor.from_pretrained(args.model)
    model = VisionEncoderDecoderModel.from_pretrained(args.model)
    # TrOCR's tokenizer ids have to be copied onto the config, or the loss has no
    # padding or start token to work with.
    model.config.pad_token_id = processor.tokenizer.pad_token_id
    model.config.decoder_start_token_id = processor.tokenizer.cls_token_id
    model.config.eos_token_id = processor.tokenizer.sep_token_id
    model.config.vocab_size = model.config.decoder.vocab_size
    if args.train_scope == "head":
        for parameter in model.parameters():
            parameter.requires_grad = False
        for parameter in model.decoder.output_projection.parameters():
            parameter.requires_grad = True
    elif args.train_scope == "decoder" or args.freeze_encoder:
        for parameter in model.encoder.parameters():
            parameter.requires_grad = False
    model.to(device)
    model.train()

    trainable = [p for p in model.parameters() if p.requires_grad]
    print(f"training {sum(p.numel() for p in trainable) / 1e6:.1f}M parameters "
          f"({args.train_scope}, {args.optimizer})")
    optimizer = (torch.optim.SGD(trainable, lr=args.lr) if args.optimizer == "sgd"
                 else torch.optim.AdamW(trainable, lr=args.lr))
    os.makedirs(args.out, exist_ok=True)

    def encode(row):
        image = Image.open(row["path"]).convert("RGB").resize((384, 384))
        pixel_values = processor(images=image, return_tensors="pt").pixel_values.to(device)
        labels = processor.tokenizer(row["text"], return_tensors="pt",
                                     padding="max_length", max_length=64).input_ids.to(device)
        labels[labels == processor.tokenizer.pad_token_id] = -100
        return pixel_values, labels

    step = 0
    started = time.time()
    order = list(range(len(train_rows)))
    for epoch in range(int(max(1, args.epochs))):
        random.Random(args.seed + epoch).shuffle(order)
        for start in range(0, len(order), args.batch_size):
            batch = [train_rows[i] for i in order[start:start + args.batch_size]]
            pixel_values, labels = zip(*(encode(r) for r in batch))
            pixel_values = torch.cat(pixel_values)
            labels = torch.cat(labels)
            outputs = model(pixel_values=pixel_values, labels=labels)
            loss = outputs.loss
            loss.backward()
            optimizer.step()
            optimizer.zero_grad()
            step += 1
            print(f"step {step} loss {loss.item():.4f} ({time.time() - started:.0f}s)")
            if args.max_steps and step >= args.max_steps:
                break
        if args.max_steps and step >= args.max_steps:
            break

    model.save_pretrained(args.out)
    processor.save_pretrained(args.out)
    print(f"checkpoint written to {args.out}")

    # ------------------------------------------------------------- evaluate
    model.eval()
    records = []
    with torch.no_grad():
        for row in test_rows:
            image = Image.open(row["path"]).convert("RGB").resize((384, 384))
            pixel_values = processor(images=image, return_tensors="pt").pixel_values.to(device)
            ids = model.generate(pixel_values, max_new_tokens=args.max_new_tokens)
            guess = processor.batch_decode(ids, skip_special_tokens=True)[0]
            records.append({
                "image": row["image"],
                "writer": row["writer"],
                "truth": row["text"],
                "guess": guess,
                "cer": round(character_error_rate(row["text"], guess), 4),
            })

    mean_cer = sum(r["cer"] for r in records) / max(len(records), 1)
    exact = sum(1 for r in records if r["cer"] == 0)
    report = {
        "model": args.model,
        "device": device,
        "steps": step,
        "train_lines": len(train_rows),
        "train_writers": len(all_writers) - len(heldout_writers),
        "heldout_lines": len(test_rows),
        "heldout_writers": heldout_writers,
        "mean_cer_heldout": round(mean_cer, 4),
        "exact_lines": exact,
        "exact_rate": round(exact / max(len(records), 1), 4),
        "records": records,
        "note": ("Held-out writers only. If this set is the synthetic sample, the "
                 "numbers describe the plumbing, not handwriting."),
    }
    with open(os.path.join(args.out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)

    with open(os.path.join(args.out, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("# TrOCR fine-tune report\n\n")
        fh.write(f"- model: `{args.model}`\n- device: {device}\n- steps: {step}\n")
        fh.write(f"- train: {len(train_rows)} lines from "
                 f"{len(all_writers) - len(heldout_writers)} writers\n")
        fh.write(f"- held out: {len(test_rows)} lines from writers {heldout_writers}\n")
        fh.write(f"- character error rate on held-out writers: **{mean_cer:.3f}**\n")
        fh.write(f"- lines exactly right: {exact} of {len(records)}\n\n")
        fh.write("| image | writer | truth | guess | CER |\n| --- | --- | --- | --- | --- |\n")
        for r in records:
            fh.write(f"| {r['image']} | {r['writer']} | {r['truth']} | {r['guess']} "
                     f"| {r['cer']:.2f} |\n")

    print(f"held-out character error rate {mean_cer:.3f} on {len(records)} lines "
          f"from {len(heldout_writers)} unseen writers")
    print(f"report: {os.path.join(args.out, 'report.md')}")


if __name__ == "__main__":
    main()
