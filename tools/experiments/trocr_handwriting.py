#!/usr/bin/env python3
"""Read one handwritten image with a TrOCR model. Experiment only.

This is not part of the app. Nothing imports it, and it does not touch the
reading path in backend/. It exists so the handwriting question can be tested
with one command instead of a research project.

    python tools/experiments/trocr_handwriting.py --image rx.jpg --lang ar
    python tools/experiments/trocr_handwriting.py --image line.png --lang en

Needs torch and transformers:

    pip install torch transformers

The weights are downloaded from Hugging Face on the first run (about 1.2 GB) and
cached under ~/.cache/huggingface. They are not stored in this repo.

Output is a raw recogniser's guess. There is no medicine matching, no
confidence and no safety logic here, so do not put its output in front of a
patient.
"""

import argparse
import os
import sys
import time

MODELS = {
    # Microsoft's IAM-trained handwriting recogniser, Latin script.
    "en": "microsoft/trocr-base-handwritten",
    # Community fine-tune of the same architecture on KHATT Arabic handwriting.
    "ar": "BushraAlmod03/ArTrOCR-HTR",
}

# Both checkpoints are line recognisers with a 384x384 encoder. Feed them one
# text line at a time: a whole page crammed into 384x384 is unreadable.
INPUT_SIZE = (384, 384)


def read_line(model, processor, image, max_new_tokens=64):
    import torch

    image = image.convert("RGB").resize(INPUT_SIZE)
    pixel_values = processor(images=image, return_tensors="pt").pixel_values
    with torch.no_grad():
        ids = model.generate(pixel_values, max_new_tokens=max_new_tokens)
    return processor.batch_decode(ids, skip_special_tokens=True)[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--image", required=True, help="path to the image to read")
    ap.add_argument("--lang", default="ar", choices=sorted(MODELS),
                    help="ar = Arabic handwriting model, en = Latin handwriting model")
    ap.add_argument("--model", default=None,
                    help="override the checkpoint, e.g. another TrOCR fine-tune")
    ap.add_argument("--crop", default=None,
                    help="optional crop as left,top,right,bottom before reading")
    args = ap.parse_args()

    if not os.path.isfile(args.image):
        sys.exit(f"no such image: {args.image}")

    try:
        import torch
        from PIL import Image
        from transformers import TrOCRProcessor, VisionEncoderDecoderModel
    except ImportError as exc:  # pragma: no cover - environment problem
        sys.exit(f"missing dependency ({exc}). Run: pip install torch transformers")

    name = args.model or MODELS[args.lang]
    print(f"model: {name}")
    started = time.time()
    processor = TrOCRProcessor.from_pretrained(name)
    model = VisionEncoderDecoderModel.from_pretrained(name)
    model.eval()
    torch.set_num_threads(max(1, (os.cpu_count() or 2)))
    print(f"loaded in {time.time() - started:.1f}s")

    image = Image.open(args.image)
    if args.crop:
        image = image.crop(tuple(int(x) for x in args.crop.split(",")))
    print(f"image: {args.image} {image.size[0]}x{image.size[1]}")

    started = time.time()
    text = read_line(model, processor, image)
    elapsed = time.time() - started

    print(f"read in {elapsed:.1f}s")
    print("---")
    print(text)
    print("---")
    print("This is one line-level guess from a raw recogniser. Not a reading of "
          "the prescription, and not checked against the medicines database.")


if __name__ == "__main__":
    main()
