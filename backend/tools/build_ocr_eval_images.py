#!/usr/bin/env python3
"""Build a phone-photo evaluation set of prescription images.

The repo ships two clean printed sample prescriptions (the images the demo
button uploads). A phone photo of a prescription is not that image: it is a
little rotated, shot from an angle, smaller than a scan, unevenly lit, blurred
by a hand that moved, and compressed before it ever reaches the app.

This script takes the two clean samples and degrades them the way a phone does,
with a fixed seed so the same command always produces the same files. It writes
each image next to a small JSON sidecar holding the text lines the image
contains, so `evaluate_ocr.py` can say how many of those lines the reader
actually got back.

Usage:
    python3 backend/tools/build_ocr_eval_images.py
    python3 backend/tools/build_ocr_eval_images.py --out data/training/ocr_images
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys

import cv2
import numpy as np

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(BACKEND_DIR)
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from tools.create_samples import SAMPLES  # noqa: E402

DEFAULT_OUT = os.path.join(REPO_ROOT, "data", "training", "ocr_images")
ASSETS = os.path.join(REPO_ROOT, "frontend", "assets")

# Plain slips: a pharmacist writes two or three medicines on a blank page with no
# letterhead at all. That page carries a handful of words, and a reader that
# refuses it for being too short is wrong about a completely ordinary
# prescription. Drawn here rather than taken from the samples so the case is
# reproducible and the text is known exactly.
SLIPS = [
    {
        "name": "sparse-slip-three",
        "medicines": [
            "Congestal tab 1x2",
            "Zithromax tab 500mg 24",
            "Betaderm cream",
        ],
    },
    {
        "name": "sparse-slip-two",
        "medicines": [
            "Panadol 500mg 2x3",
            "Augmentin 625mg tab",
        ],
    },
]

SLIP_SIZE = (1000, 520)
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
)


def _slip_font(size):
    from PIL import ImageFont

    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    raise RuntimeError("no TrueType font found to draw the sparse slip")


def draw_slip(medicines):
    """A blank page with a few handwritten-looking medicine lines on it."""

    from PIL import Image, ImageDraw

    width, height = SLIP_SIZE
    image = Image.new("RGB", (width, height), (252, 252, 250))
    draw = ImageDraw.Draw(image)
    font = _slip_font(34)
    for index, medicine in enumerate(medicines):
        draw.text((70, 90 + index * 110), medicine, font=font, fill=(24, 32, 40))
    return np.array(image)[:, :, ::-1].copy()  # RGB -> BGR for cv2

# The variants below are named for what a phone does to the page. Each one is
# the same printed prescription under a different set of photo conditions.
VARIANTS = {
    # Held flat, decent light, one hand-held shot. The easy case.
    "flat": dict(rotate=1.4, perspective=0.006, long_side=1500, blur=0.6, noise=3, shadow=0.10, jpeg=85),
    # Shot a few degrees off square, page smaller in frame.
    "tilted": dict(rotate=4.5, perspective=0.010, long_side=1200, blur=1.0, noise=5, shadow=0.16, jpeg=72),
    # Corner of the page further from the lens than the opposite corner.
    "angled": dict(rotate=-2.2, perspective=0.028, long_side=1300, blur=0.9, noise=5, shadow=0.14, jpeg=70),
    # Indoor light, hand shadow across the lower half of the page.
    "shadow": dict(rotate=2.8, perspective=0.012, long_side=1150, blur=1.1, noise=6, shadow=0.34, jpeg=65),
    # Dim room, high ISO, sent through a chat app.
    "lowlight": dict(rotate=-3.6, perspective=0.018, long_side=1000, blur=1.6, noise=11, shadow=0.30, jpeg=55),
}


# A slip is a small page held closer to the lens, so the same photo faults hit it
# at a slightly smaller working size. Three conditions are enough: held flat,
# tilted, and lit unevenly.
SLIP_VARIANTS = {
    "flat": dict(rotate=1.2, perspective=0.008, long_side=1100, blur=0.6, noise=4, shadow=0.12, jpeg=82),
    "tilted": dict(rotate=4.0, perspective=0.014, long_side=900, blur=1.0, noise=6, shadow=0.18, jpeg=68),
    "shadow": dict(rotate=2.5, perspective=0.010, long_side=850, blur=1.1, noise=7, shadow=0.32, jpeg=62),
}


def rotate(image: np.ndarray, angle: float) -> np.ndarray:
    height, width = image.shape[:2]
    centre = (width / 2.0, height / 2.0)
    matrix = cv2.getRotationMatrix2D(centre, angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def perspective(image: np.ndarray, amount: float, rng: random.Random) -> np.ndarray:
    """Push the four corners around a little, the way a hand-held shot does."""
    height, width = image.shape[:2]
    src = np.float32([[0, 0], [width, 0], [width, height], [0, height]])
    jitter = amount * min(width, height)
    dst = np.float32(
        [
            [rng.uniform(0, jitter), rng.uniform(0, jitter)],
            [width - rng.uniform(0, jitter), rng.uniform(0, jitter)],
            [width - rng.uniform(0, jitter), height - rng.uniform(0, jitter)],
            [rng.uniform(0, jitter), height - rng.uniform(0, jitter)],
        ]
    )
    matrix = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


def shadow_gradient(image: np.ndarray, strength: float, rng: random.Random) -> np.ndarray:
    """Darken part of the page: the photographer's hand, or a lamp to one side."""
    height, width = image.shape[:2]
    ramp = np.linspace(0.0, 1.0, width, dtype=np.float32)
    if rng.random() < 0.5:
        ramp = ramp[::-1]
    ramp = 1.0 - strength * ramp
    mask = np.tile(ramp, (height, 1))
    tinted = image.astype(np.float32) * mask[:, :, None]
    return np.clip(tinted, 0, 255).astype(np.uint8)


def blur_and_noise(image: np.ndarray, blur: float, noise: float, rng: random.Random) -> np.ndarray:
    if blur > 0:
        image = cv2.GaussianBlur(image, (0, 0), blur)
    if noise > 0:
        rng_np = np.random.default_rng(rng.randrange(1 << 30))
        grain = rng_np.normal(0.0, noise, image.shape).astype(np.float32)
        image = np.clip(image.astype(np.float32) + grain, 0, 255).astype(np.uint8)
    return image


def resize_long_side(image: np.ndarray, long_side: int) -> np.ndarray:
    height, width = image.shape[:2]
    scale = long_side / max(height, width)
    if abs(scale - 1.0) < 0.01:
        return image
    return cv2.resize(
        image,
        (int(round(width * scale)), int(round(height * scale))),
        interpolation=cv2.INTER_AREA,
    )


def make_variant(clean: np.ndarray, spec: dict, seed: int) -> np.ndarray:
    rng = random.Random(seed)
    image = resize_long_side(clean, spec["long_side"])
    image = rotate(image, spec["rotate"])
    image = perspective(image, spec["perspective"], rng)
    image = shadow_gradient(image, spec["shadow"], rng)
    image = blur_and_noise(image, spec["blur"], spec["noise"], rng)
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), spec["jpeg"]])
    if not ok:
        raise RuntimeError("JPEG encode failed")
    return cv2.imdecode(encoded, cv2.IMREAD_COLOR)


def truth_lines(config: dict) -> dict:
    """The lines the image contains, in the order the sample draws them."""
    return {
        "clinic": [config["clinic"], config["specialty"], config["address"]],
        "doctor": [config["doctor"], config["title"]],
        "patient": [f"Date: {config['date']}", f"Patient: {config['patient']}", f"Age: {config['age']}"],
        "medicines": list(config["medicines"]),
        "advice": [config["advice"]],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a phone-photo OCR evaluation set.")
    parser.add_argument("--out", default=DEFAULT_OUT, help="folder to write the images and sidecars into")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    written = []

    for sample_index, config in enumerate(SAMPLES):
        clean_path = os.path.join(ASSETS, config["filename"])
        clean = cv2.imread(clean_path)
        if clean is None:
            print(f"missing clean sample {clean_path}", file=sys.stderr)
            return 2

        base = os.path.splitext(config["filename"])[0]
        lines = truth_lines(config)

        # The clean scan itself is the control: what the reader already did well.
        clean_out = os.path.join(args.out, f"{base}--clean.png")
        cv2.imwrite(clean_out, clean)
        written.append(clean_out)

        for variant_index, (name, spec) in enumerate(VARIANTS.items()):
            seed = 1000 * (sample_index + 1) + variant_index
            image = make_variant(clean, spec, seed)
            out_path = os.path.join(args.out, f"{base}--{name}.jpg")
            cv2.imwrite(out_path, image, [int(cv2.IMWRITE_JPEG_QUALITY), spec["jpeg"]])
            written.append(out_path)

        sidecar = os.path.join(args.out, f"{base}.truth.json")
        with open(sidecar, "w", encoding="utf-8") as handle:
            json.dump({"sample": base, "lines": lines, "variants": list(VARIANTS)}, handle, indent=2)
            handle.write("\n")

    for slip in SLIPS:
        clean = draw_slip(slip["medicines"])
        clean_out = os.path.join(args.out, f"{slip['name']}--clean.png")
        cv2.imwrite(clean_out, clean)
        written.append(clean_out)

        for variant_index, (name, spec) in enumerate(SLIP_VARIANTS.items()):
            image = make_variant(clean, spec, 7000 + variant_index + len(slip["name"]))
            out_path = os.path.join(args.out, f"{slip['name']}--{name}.jpg")
            cv2.imwrite(out_path, image, [int(cv2.IMWRITE_JPEG_QUALITY), spec["jpeg"]])
            written.append(out_path)

        sidecar = os.path.join(args.out, f"{slip['name']}.truth.json")
        with open(sidecar, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "sample": slip["name"],
                    "lines": {"clinic": [], "doctor": [], "patient": [], "medicines": slip["medicines"], "advice": []},
                    "variants": list(SLIP_VARIANTS),
                },
                handle,
                indent=2,
            )
            handle.write("\n")

    print(f"wrote {len(written)} images and {len(SAMPLES) + len(SLIPS)} sidecars into {args.out}")
    for path in written:
        print(f"  {os.path.relpath(path, REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
