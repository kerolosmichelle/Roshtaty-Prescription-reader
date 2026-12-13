#!/usr/bin/env python3
"""CPU-friendly PP-OCRv5 recognition fine-tune on real English handwriting."""
import argparse
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
import zipfile
from pathlib import Path

os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_THREAD_LIMIT', '1')
os.environ.setdefault('FLAGS_use_mkldnn', '0')
os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK', 'True')

import cv2
import numpy as np
import paddle
import yaml
from rapidfuzz.distance import Levenshtein


def require_new(path):
    if path.exists():
        raise SystemExit(f'Output already exists: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)


def save_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def text_rows(path):
    return [line for line in path.read_text(encoding='utf-8').splitlines()
            if line.strip() and not line.startswith('#')]


def prepare(args):
    require_new(args.output)
    writers = dict(line.split()[:2] for line in text_rows(args.forms))
    with zipfile.ZipFile(args.archive) as archive:
        members = {Path(name).stem: name for name in archive.namelist() if name.endswith('.png')}
    by_writer = {}
    for line in text_rows(args.lines):
        uid, _, _, _, _, _, _, _, label = line.split(maxsplit=8)
        if uid in members and (writer := writers.get(uid.rsplit('-', 1)[0])):
            by_writer.setdefault(writer, []).append((members[uid], label.replace('|', ' '), writer))
    if len(by_writer) < 2:
        raise SystemExit('At least two verified writer IDs are required.')
    rng = random.Random(args.seed)
    keys = sorted(by_writer)
    rng.shuffle(keys)
    heldout = max(1, round(0.2 * len(keys)))
    def select(ids, limit):
        groups = [list(by_writer[k]) for k in ids]
        for group in groups:
            rng.shuffle(group)
        # Sample across writers before taking a writer's second line.
        return [g[i] for i in range(max(map(len, groups))) for g in groups if i < len(g)][:limit]
    test = select(keys[:heldout], args.test_lines)
    train = select(keys[heldout:], args.train_lines)
    assert {row[2] for row in train}.isdisjoint(row[2] for row in test)
    save_json(args.output, dict(train=train, test=test, seed=args.seed, writers=len(keys)))
    print({k: (len(v), len({r[2] for r in v})) for k, v in [('train', train), ('test', test)]})


class Recognizer:
    def __init__(self, upstream, weights, device='cpu'):
        sys.path.insert(0, str(upstream))
        from ppocr.modeling.architectures import build_model
        paddle.set_device(device)
        cfg_dir = upstream / 'configs/rec/PP-OCRv5/multi_language'
        with (cfg_dir / 'en_PP-OCRv5_mobile_rec.yaml').open() as f:
            cfg = yaml.safe_load(f)
        chars = upstream / cfg['Global']['character_dict_path']
        self.chars = [''] + chars.read_text(encoding='utf-8').splitlines() + [' ']
        self.encode = {c: i for i, c in enumerate(self.chars) if i}
        cfg['Architecture']['Head']['out_channels_list'] = {
            'CTCLabelDecode': len(self.chars), 'NRTRLabelDecode': len(self.chars) + 3,
        }
        self.net = build_model(cfg['Architecture'])
        original = paddle.load(str(weights))
        expected = self.net.state_dict()
        if any(k not in original or original[k].shape != v.shape for k, v in expected.items()):
            mismatch = [k for k, v in expected.items() if k not in original or original[k].shape != v.shape]
            raise ValueError(f'Incompatible recognition checkpoint: {mismatch[:10]}')
        self.net.set_state_dict({k: original[k] for k in expected})
        self.net.eval()
        cv2.setNumThreads(1)

    def tensors(self, images, max_width):
        widths = [min(max_width, math.ceil(48 * im.shape[1] / im.shape[0])) for im in images]
        width = max(32, math.ceil(max(widths) / 8) * 8)
        batch = np.zeros((len(images), 3, 48, width), dtype=np.float32)
        for i, (im, w) in enumerate(zip(images, widths)):
            batch[i, :, :, :w] = cv2.resize(im, (w, 48)).transpose(2, 0, 1) / 127.5 - 1
        return paddle.to_tensor(batch)

    def logits(self, images, max_width):
        with paddle.no_grad():
            feat = self.net.backbone(self.tensors(images, max_width))
        head = self.net.head
        return head.ctc_head(head.ctc_encoder(feat))

    @paddle.no_grad()
    def read(self, images, max_width):
        # One crop per inference to avoid CTC reading padding from a longer line.
        results = []
        for im in images:
            scores = self.logits([im], max_width).numpy()[0]
            ids = scores.argmax(axis=-1)
            keep = (ids != 0) & np.r_[True, ids[1:] != ids[:-1]]
            results.append((''.join(self.chars[i] for i in ids[keep]),
                            float(scores.max(axis=-1)[keep].mean()) if keep.any() else 0.0))
        return results


def decode_image(archive, member):
    out = cv2.imdecode(np.frombuffer(archive.read(member), dtype=np.uint8), cv2.IMREAD_COLOR)
    if out is None:
        raise ValueError(f'Cannot decode archive member: {member}')
    return out


def train(args):
    paddle.seed(args.seed)
    rng = random.Random(args.seed)
    r = Recognizer(args.upstream, args.weights, args.device)
    r.net.backbone.eval()
    for param in r.net.parameters():
        param.stop_gradient = True
    modules = [r.net.head.ctc_encoder, r.net.head.ctc_head]
    params = [p for layer in modules for p in layer.parameters()]
    for p in params:
        p.stop_gradient = False
    for layer in modules:
        layer.train()
    opt = paddle.optimizer.Adam(learning_rate=args.lr, parameters=params,
                                grad_clip=paddle.nn.ClipGradByGlobalNorm(5.0))
    rows = json.loads(args.split.read_text())['train']
    # Reject out-of-vocabulary labels rather than training an edited transcription.
    rows = [(im, [r.encode[c] for c in text], writer) for im, text, writer in rows
            if text and all(c in r.encode for c in text)]
    args.output.mkdir(parents=True, exist_ok=True)
    progress = args.output / 'training.json'
    checkpoint = args.output / 'last.pdparams'
    optimizer_path = args.output / 'last.pdopt'
    config = dict(seed=args.seed, lr=args.lr, max_width=args.width, batch=args.batch,
                  device=args.device, eligible=len(rows), trainable=sum(math.prod(p.shape) for p in params))
    if args.resume:
        state = json.loads(progress.read_text())
        if state['config'] != config:
            raise ValueError('Training configuration changed on resume')
        r.net.set_state_dict(paddle.load(str(checkpoint)))
        opt.set_state_dict(paddle.load(str(optimizer_path)))
    else:
        require_new(progress)
        state = dict(config=config, steps=0, seconds=0.0, rng_seed=args.seed, examples=0, data_indices=[], loss=[])
    rng.seed(args.seed + state['steps'])
    paddle.seed(args.seed + state['steps'])
    started = time.monotonic()
    with zipfile.ZipFile(args.archive) as archive:
        while state['steps'] < args.steps and (time.monotonic() - started < args.seconds):
            indices = rng.sample(range(len(rows)), args.batch)
            batch = [rows[i] for i in indices]
            images = [decode_image(archive, row[0]) for row in batch]
            lengths = [len(row[1]) for row in batch]
            label = np.zeros((args.batch, max(lengths)), dtype=np.int32)
            for i, (_, ids, _) in enumerate(batch):
                label[i, :len(ids)] = ids
            logits = r.logits(images, args.width)
            # The full padded timeline is valid for CTC, as in PaddleOCR CTCLoss.
            steps = logits.shape[1]
            if any(n + sum(a == b for a, b in zip(row[1], row[1][1:])) > steps
                   for n, row in zip(lengths, batch)):
                continue
            loss = paddle.nn.functional.ctc_loss(
                logits.transpose((1, 0, 2)), paddle.to_tensor(label),
                paddle.full([args.batch], steps, dtype='int64'),
                paddle.to_tensor(lengths, dtype='int64'), reduction='mean')
            value = float(loss.item())
            if not math.isfinite(value):
                raise RuntimeError('Non-finite CTC loss')
            loss.backward()
            opt.step()
            opt.clear_grad()
            state['steps'] += 1
            state['examples'] += args.batch
            state['data_indices'].extend(indices)
            state['loss'].append(value)
            if state['steps'] % 20 == 0:
                print(f"step={state['steps']} loss(last 20)={np.mean(state['loss'][-20:]):.4f}", flush=True)
    state['seconds'] += time.monotonic() - started
    for data, path in [(r.net.state_dict(), checkpoint), (opt.state_dict(), optimizer_path)]:
        tmp = path.with_suffix('.tmp')
        paddle.save(data, str(tmp))
        tmp.replace(path)
    save_json(progress, state)
    print(f"{state['steps']} steps, {len(set(state['data_indices']))} distinct lines, "
          f"{state['seconds']:.1f} training-loop seconds", flush=True)


def norm(text):
    return ' '.join(unicodedata.normalize('NFC', text).casefold().split())


def summary(rows):
    truth_chars = sum(len(norm(r[0])) for r in rows)
    edits = sum(Levenshtein.distance(norm(t), norm(g)) for t, g, _ in rows)
    return dict(lines=len(rows), exact=sum(norm(t) == norm(g) for t, g, _ in rows),
                edits=edits, truth_chars=truth_chars, cer=edits / truth_chars,
                median_seconds=float(np.median([s for _, _, s in rows])),
                mean_seconds=sum(r[2] for r in rows) / len(rows))


def evaluate(args):
    require_new(args.output)
    if args.tesseract:
        import pytesseract
    else:
        r = Recognizer(args.upstream, args.weights, args.device)
    rows = []
    writers = set()
    entries = json.loads(args.split.read_text())['test'][:args.limit]
    with zipfile.ZipFile(args.archive) as archive:
        for member, text, writer in entries:
            im = decode_image(archive, member)
            start = time.perf_counter()
            if args.tesseract:
                pred = pytesseract.image_to_string(im, lang='eng', config='--psm 7')
            else:
                pred = r.read([im], args.width)[0][0]
            rows.append((text, pred, time.perf_counter() - start))
            writers.add(writer)
    result = summary(rows) | {'writers': len(writers)}
    save_json(args.output, result)
    print(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for fn in [prepare, train, evaluate]:
        p = commands.add_parser(fn.__name__)
        p.set_defaults(fn=fn)
        p.add_argument('--archive', type=Path, required=True)
        p.add_argument('--output', type=Path, required=True)
        if fn == prepare:
            p.add_argument('--forms', type=Path, required=True)
            p.add_argument('--lines', type=Path, required=True)
            p.add_argument('--seed', type=int, default=20261213)
            p.add_argument('--train-lines', type=int, default=3000)
            p.add_argument('--test-lines', type=int, default=160)
        else:
            p.add_argument('--split', type=Path, required=True)
            p.add_argument('--upstream', type=Path)
            p.add_argument('--weights', type=Path)
            p.add_argument('--width', type=int, default=640)
            p.add_argument('--device', default='cpu')
            if fn == train:
                p.add_argument('--seed', type=int, default=20261213)
                p.add_argument('--batch', type=int, default=4)
                p.add_argument('--lr', type=float, default=0.0003)
                p.add_argument('--steps', type=int, default=1000)
                p.add_argument('--seconds', type=float, default=5400)
                p.add_argument('--resume', action='store_true')
            else:
                p.add_argument('--limit', type=int, default=None)
                p.add_argument('--tesseract', action='store_true')
    args = parser.parse_args()
    if args.fn != prepare and not getattr(args, 'tesseract', False):
        if args.upstream is None or args.weights is None:
            parser.error('Paddle requires --upstream and --weights.')
        args.upstream = args.upstream.resolve()
    args.fn(args)


if __name__ == '__main__':
    main()
