#!/usr/bin/env python3
"""Run a recognition checkpoint through the same Roshtaty routes and judge as Tesseract."""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from experiment import Recognizer, norm, save_json
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'evals')]


def make_reader(args):
    from paddleocr import TextDetection, TextRecognition
    from paddlex.inference.pipelines.components.common.crop_image_regions import CropByPolys
    from paddlex.inference.pipelines.components.common.sort_boxes import SortQuadBoxes
    from ocr import load_image

    runtime = dict(device='cpu', cpu_threads=1, enable_mkldnn=False)
    det = TextDetection(model_name='PP-OCRv6_small_det', model_dir=str(args.detector),
                        limit_side_len=args.det_side, limit_type='max', **runtime)
    ar = TextRecognition(model_name='arabic_PP-OCRv5_mobile_rec', model_dir=str(args.arabic), **runtime)
    en = Recognizer(args.upstream.resolve(), args.weights)
    rectifier = CropByPolys()
    sorter = SortQuadBoxes()

    def read(image_path, _engine):
        image = load_image(image_path)
        polygons = det.predict(image)[0]['dt_polys']
        crops = rectifier(image, sorter(polygons)) if len(polygons) else []
        if not crops:
            return dict(text='', language='eng+ara', word_count=0, confidence=0.0)
        latin = en.read(crops, args.width)
        # Use no manifest/script truth at runtime. Only the unchanged Arabic
        # recognizer can select an Arabic crop, based on its actual output.
        arabic = ar.predict(crops, batch_size=4)
        predictions = []
        for a, (ltext, lscore) in zip(arabic, latin):
            atext, ascore = a['rec_text'].strip(), float(a['rec_score'])
            if sum('\u0621' <= ch <= '\u064a' for ch in atext) >= 2 and ascore >= 0.65:
                predictions.append((atext, ascore))
            elif ltext.strip():
                predictions.append((ltext.strip(), lscore))
        text = '\n'.join(s for s, _ in predictions)
        return dict(text=text, language='eng+ara', word_count=len(text.split()),
                    confidence=round(100 * sum(s for _, s in predictions) / max(1, len(predictions)), 1))
    return read


def measure_page_cer(entry, raw):
    # All raw OCR including headers is retained. CER is explicitly a
    # medicine-only-reference insertion-penalized page metric; this corpus
    # does not have exhaustive labels for headers, footers or decorations.
    lines = [re.sub(r'^\s*\d+[.)]\s*', '', s) for s in raw.splitlines()]
    pred = norm(' '.join(lines))
    target = norm(' '.join(i['rendered_text'] for i in entry['items']))
    return Levenshtein.distance(target, pred), len(target)


def bench(args):
    import app as application
    import run_benchmark as bench
    import judge
    os.environ['OCR_LANG'] = 'eng+ara'
    manifest = json.loads((args.corpus / 'manifest.json').read_text())
    entries = manifest['images'][:args.limit]
    out = args.output
    if out.exists():
        raise SystemExit(f'Output already exists: {out}')
    partial = out.with_suffix('.partial.json')
    run_key = [str(args.weights), args.width, args.det_side, [e['id'] for e in entries],
               bench.corpus_fingerprint(manifest)]
    if partial.exists():
        saved = json.loads(partial.read_text())
        if saved['run_key'] != run_key:
            raise SystemExit('Different settings or corpus on resume.')
        score_rows = saved['rows']
    else:
        score_rows = []
    reader = make_reader(args) if args.weights else None
    if reader:
        reader(args.corpus / manifest['images'][-2]['path'], 'paddle-en')
        real_post = bench.make_client
        application.read_paddle_prescription = reader

        class Client:
            def __init__(self):
                self.client = real_post()

            def post(self, route, **kwargs):
                if route == '/extract-text':
                    kwargs['data']['ocr_engine'] = 'paddle-en'
                return self.client.post(route, **kwargs)
        client = Client()
    else:
        client = bench.make_client()
    stop = time.monotonic() + args.seconds
    with tempfile.TemporaryDirectory(prefix='paddle-study-uploads-') as upload:
        application.UPLOAD_FOLDER = upload
        for i, entry in enumerate(entries[len(score_rows):], len(score_rows)+1):
            if time.monotonic() >= stop:
                return
            row = bench.run_one(client, entry, str(args.corpus))
            score_rows.append(row | {'page_cer': measure_page_cer(entry, row['raw_text']), 'raw_text': '',
                                     'lines': [{'truth': m['truth'], 'correct': True}
                                               for m in row['lines'] if m['correct']]})
            save_json(partial, {'run_key': run_key, 'rows': score_rows})
            print(i, len(entries), row['id'], row['correct'], row['seconds'], row['error'] or '', flush=True)
    result = judge.aggregate(score_rows)
    edits = sum(row['page_cer'][0] for row in score_rows)
    chars = sum(row['page_cer'][1] for row in score_rows)
    result.update(dict(page_cer=edits / chars, page_edits=edits, page_ref_chars=chars,
                       fingerprint=bench.corpus_fingerprint(manifest)))
    # Final JSON contains only metrics and public synthetic corpus item IDs.
    matched = {row['id']: dict(correct_ids=[m['truth']['item_id'] for m in row['lines'] if m['correct']],
                               correct=row['correct'], resolved=row['resolved'],
                               seconds=row['seconds'], page_cer=row['page_cer']) for row in score_rows}
    save_json(out, dict(totals=result, by_script=judge.group_by(score_rows, 'script'), images=matched))
    partial.unlink()
    print(result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--corpus', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--limit', type=int)
    p.add_argument('--seconds', type=float, default=float('inf'), help='wall seconds per invocation, resume automatically')
    p.add_argument('--weights', type=Path, help='omit to run the Tesseract app path')
    p.add_argument('--detector', type=Path)
    p.add_argument('--arabic', type=Path)
    p.add_argument('--upstream', type=Path)
    p.add_argument('--width', type=int, default=640)
    p.add_argument('--det-side', type=int, default=960)
    args = p.parse_args()
    if args.weights and not (args.detector and args.arabic and args.upstream):
        p.error('Paddle requires --detector, --arabic and --upstream.')
    bench(args)


if __name__ == '__main__':
    main()
