# PaddleOCR fine-tuning on real handwriting

December 13, 2026. This experiment does not change Roshtaty's OCR path.

**On real IAM handwriting from held-out writers, fine-tuning lowered character error from 21.89% to 12.03%. Tesseract had 44.83% on the same line images.** On the 72-page prescription fixture, the experimental Paddle pipeline read 12 fewer products than Tesseract and took over twice as long. Keep the current engine.

## The handwriting test

| Recognizer | Character errors / reference characters | CER | Exact lines / 160 | Seconds per crop (mean) |
| --- | ---: | ---: | ---: | ---: |
| Tesseract 4.1.1, `eng`, single-line mode | 3,234 / 7,214 | 44.83% | 0 | 0.129 |
| Original PP-OCRv5 English mobile | 1,579 / 7,214 | 21.89% | 6 | 0.307 |
| Fine-tuned PP-OCRv5 English mobile | 868 / 7,214 | 12.03% | 12 | 0.306 |

The same 160 line images from 131 IAM writers went to all three systems. We joined line IDs to IAM form IDs, then forms to writer IDs, and split by writer before sampling. There were 3,000 eligible training lines from 526 other writers. This is a seeded custom writer split, not the official IAM challenge benchmark. CER is total Levenshtein edits divided by total reference characters, after Unicode NFC, case folding and whitespace normalization. These were already-cropped lines, so line detection and drug matching were not measured here. The pretrained model's original dataset composition was not audited for IAM overlap. The untrained model made 1,579 edits on these lines; fine-tuning removed 711 net edits, but 148 lines still had at least one error.

## Training

Python 3.10.12, PaddlePaddle 3.3.1, PaddleOCR 3.7.0, one CPU core, about 1.9 GiB RAM, no GPU. The 90-minute budget was a ceiling, not the amount of training performed. The run stopped at 250 optimizer updates, or 1,000 line exposures (847 distinct lines), in **355.9 seconds of training-loop time**, excluding setup and evaluation. No 100,000-line run was done. Batch size 4, Adam at 0.0003, gradient clipping at 5, CTC loss, seed 20261213, BGR input at height 48 with variable widths capped at 640 pixels. The pretrained PPLCNetV3 backbone was frozen; 620,838 parameters in the SVTR CTC neck and output head were trained. The auxiliary NRTR decoder was not trained. A checkpoint was saved locally; the weights are research-only and are not redistributed.

No typeface rendering was used for training. No Arabic fine-tune was run. The [KHATT paper](https://pure.kfupm.edu.sa/en/publications/khatt-an-open-arabic-offline-handwritten-text-database/) describes a form-level split with one distinct writer per form, and [LDC](https://catalog.ldc.upenn.edu/LDC2015T23) lists its licensing route. The accessible mirror did not state its provenance and usage terms clearly enough to use here. The Arabic recognizer in the separate page evaluation retained its original weights.

## Reproduce

- Use [PaddleOCR upstream v3.7.0](https://github.com/PaddlePaddle/PaddleOCR/tree/v3.7.0), commit `b03f46425e8ff4442b268ce449e3eef758146cd4`, and the official [`en_PP-OCRv5_mobile_rec_pretrained.pdparams`](https://paddle-model-ecology.bj.bcebos.com/paddlex/official_pretrained_model/en_PP-OCRv5_mobile_rec_pretrained.pdparams), SHA-256 `e25c9536f39791dfbd2f005f7e0fbbc2652d35b79bae999740059d93fec8e950`.
- Obtain [IAM Handwriting Database 3.0](https://zenodo.org/records/19003721) under its [non-commercial research terms](https://fki.tic.heia-fr.ch/databases/iam-handwriting-database). The primary download returned HTTP 403 in this environment. The test used independently matched IAM ASCII annotations (`forms.txt` and `lines.txt` from the [ASCII archive mirror](https://www.kaggle.com/datasets/bustergone/iam-handwriting-dataset), SHA-256 `29e86ae01bb71ed9ae15510af74ec9c0e05969e6ccfc4a9557f9d4e5f4dce1ec`) and named line PNGs from [the line image repack](https://huggingface.co/datasets/AlhitawiMohammed22/En_IAM_lines), `images.zip` SHA-256 `609aed7f2c9e56702bc19042ce8fa293d2ce62fb81333f108ebecb7a149fe64c`. The repack's license tag does not override the IAM authors' terms. Data and transcripts are not redistributed. Cite U. Marti and H. Bunke, *The IAM-database: An English Sentence Database for Off-line Handwriting Recognition*, IJDAR 5, 39-46 (2002), [DOI](https://doi.org/10.1007/s100320200071).
- Install `backend/requirements-paddle.txt` and `rapidfuzz`; the run used NumPy 2.2.6, OpenCV 4.10.0.84, Pillow 12.3.0 with RAQM and PaddleX 3.7.2. Install Tesseract and `eng`/`ara` language packs. Keep downloaded artifacts, labels, and checkpoints outside the checkout.

```sh
exp=tools/experiments/paddle_handwriting
python "$exp/experiment.py" prepare --archive "$IAM/lines.zip" \
  --forms "$IAM/forms.txt" --lines "$IAM/lines.txt" --output "$RUN/iam-split.json"
python "$exp/experiment.py" train --archive "$IAM/lines.zip" \
  --split "$RUN/iam-split.json" --upstream "$PADDLEOCR_SRC" --weights "$START_WEIGHTS" \
  --output "$RUN/tuned" --steps 250 --seconds 5400
python "$exp/experiment.py" evaluate --archive "$IAM/lines.zip" \
  --split "$RUN/iam-split.json" --upstream "$PADDLEOCR_SRC" \
  --weights "$RUN/tuned/last.pdparams" --output "$RUN/iam-tuned.json"
```

Repeat `evaluate` with `$START_WEIGHTS` and then with `--tesseract` in place of the Paddle options. The measured training run was resumed after updates 8, 76, 145 and 216. To reproduce its sampling exactly, run the same `train` command with those `--steps` targets in order, then 250, adding `--resume` after the first run. A single 250-step invocation is the same method but will not take the same random draws as those resumed chunks. Checkpoint SHA-256 for this run: `dbd8e273ffc0b75c2bf3130282f73ef4c8b43d2cf881cf52a361eade013c4aec`.

## Whole-page prescription fixture

Same 72 pages, 332 labeled medicine lines, seed `20261214`, fingerprint `50c87c9852a51e64`, base Roshtaty commit `116a19f`. No page was used for training. These are generated or demo prescriptions, including handwriting-style fonts, not a clinical test.

| Page OCR route | Resolved | Correct products / 332 | Wrong resolved | Raw medicine-reference CER | Mean seconds/page |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tesseract 4.1.1 `eng+ara` | 402 | 253 (76.2%) | 149 | 86.68% | 3.02 |
| Experimental Paddle with fine-tuned English recognition | 361 | 241 (72.6%) | 120 | 96.23% | 6.46 |

Paddle got 11 items right that Tesseract missed but lost 23 that Tesseract got right. For example, it recovered the Clindacin Adco item on the monospace plain-paper fixture. It missed the Lustral and Gastrocure items on the Ruqaa clinic-pad fixture that Tesseract got right. Latin pages: 184/206 vs 182/206 for Tesseract; mixed pages: 29/34 vs 27/34; Arabic pages: 28/92 vs 44/92. Both systems completed all pages. This compares page pipelines, not just English recognizers. The original English checkpoint was tested head-to-head at line level; no original-checkpoint full-corpus total is claimed here.

Raw medicine-reference CER counts insertions for all OCR text (including headers and footers) against medicine-only ground truth. This is a separate diagnostic, not clean transcription CER like the IAM line test. Correct products use the existing repository judge after both app routes. This run used system Tesseract `eng` and `tessdata_fast` 4.1.0 `ara`; its speed and counts should not be mixed with earlier runs using other settings.

For the page benchmark, set `TESSDATA_PREFIX` to the local language data directory and build the fixture using `python evals/build_corpus.py --seed 20261214 --out "$RUN/corpus"`. Run `python "$exp/pages.py" --corpus "$RUN/corpus" --output "$RUN/pages-tess.json"` for Tesseract. For the tuned run, use a new output name and pass `--upstream "$PADDLEOCR_SRC" --weights "$RUN/tuned/last.pdparams" --detector "$DET_DIR" --arabic "$AR_DIR"`. Obtain `inference.json`, `inference.pdiparams` and `inference.yml` from PaddlePaddle's [PP-OCRv6 small detector](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_det/tree/106c97591b235f607453300d9fc8c1cad1b25488) and [PP-OCRv5 Arabic recognizer](https://huggingface.co/PaddlePaddle/arabic_PP-OCRv5_mobile_rec/tree/33d91636a65dca87f5562cc48860332ae367ee1b). The page runner uses the same application routes and judge, with a temporary process-only OCR adapter. It runs the detector at a maximum side of 960 and picks Arabic when its unchanged recognizer returns at least two Arabic characters with confidence of at least 0.65. No ground-truth language hints are applied.

## A GPU run worth doing

Start with consented, de-identified Egyptian handwritten prescription lines and verified transcriptions, including strength and dosage form where legible. Hold out entire writers and clinics; do not move pages from test into training. Label the lines as they are written, then separately score exact medicine, strength and form, wrong suggestions, and timing on real phone photos. A GPU can allow larger batches or unfreezing more of the model, but cannot fix the domain gap without the right data. Pilot a batch on the target GPU before estimating a full run. Keep handwriting results for human review only.
