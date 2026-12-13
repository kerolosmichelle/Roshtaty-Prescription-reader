# What it would take for Roshtaty to read handwriting

This is a study, not a change to the app. Nothing in this document is wired into
the reading path: `frontend/`, `backend/` logic and the matcher are untouched.
The only code added is `tools/experiments/`, which is standalone.

Date of measurements: 13 December 2026.

## The question

The app reads printed prescriptions well with Tesseract. It reads handwritten
prescriptions badly. The question here is whether any free, offline engine that
runs on a normal laptop without a GPU can read handwriting, Latin or Arabic,
and if not, how far off each one is.

## How the numbers were produced

Everything below was measured, not estimated, on the machine this study ran on:

| | |
| --- | --- |
| CPU | 1 vCPU (shared, no GPU) |
| RAM | 2 GB |
| Python | 3.10.12 |
| Tesseract | 4.1.1 (system), `tessdata_best` `eng` and `ara` |
| EasyOCR | 1.7.x, CPU |
| docTR | 1.0.1 (PyTorch), `db_resnet50` + `crnn_vgg16_bn` |
| PaddleOCR | 2.9.1 / paddlepaddle 2.6.2, `en_PP-OCRv4_rec`, `arabic_PP-OCRv4_rec` |
| TrOCR | `microsoft/trocr-base-handwritten`, `BushraAlmod03/ArTrOCR-HTR` |
| Kraken | 7.3 with `arman_run1_best.mlmodel` (Arabic handwriting) |

Two things to keep in mind when reading the timings. One core is slower than any
laptop made in the last ten years, so seconds per page here are pessimistic by
roughly 2 to 4 times on a real machine. And 2 GB of RAM is below what most of
these toolkits assume, which is why two of them could not be run at page level at
all (see "What could not be measured").

The score for every run is character error rate (CER, the Levenshtein distance
between the engine output and the ground truth divided by the length of the
ground truth) after lowercasing and whitespace normalisation, plus the share of
lines that came out exactly right. CER 0 means a perfect read; 1.0 means nothing
usable at all.

### Test data

| set | what it is | items |
| --- | --- | --- |
| printed | the repo's own two demo prescriptions, `frontend/assets/sample-prescription.png` and `-2.png`. Ground truth taken from the text `backend/tools/create_samples.py` draws onto them, so it is exact. | 2 pages |
| IAM | 12 line images from the IAM handwriting test split (`Teklia/IAM-line` on Hugging Face, MIT). Real English handwriting, transcription provided by the dataset. | 12 lines |
| Khatt | 12 line images from `eDaraty/Handwritten_Khatt` on Hugging Face, real Arabic handwriting with a transcription per line. | 12 lines |

| his prescription | the real photo of a handwritten prescription on lined paper, three handwritten medicine rows, ground truth the three medicine names on it. The image is not in this repo and is not reproduced here. | 1 page, 3 rows |

## Printed pages, for calibration

These two rows show what each engine does when the problem is the easy one. Any
engine that is going to be considered for handwriting should already be good
here.

| engine | mean CER | words wrong | seconds per page |
| --- | --- | --- | --- |
| docTR (`db_resnet50` + `crnn_vgg16_bn`) | 0.009 | 2.8% | 4.3 |
| Tesseract 4.1.1 `eng` | 0.018 | 2.8% | 2.1 |
| EasyOCR `en` | did not run: out of memory at page size (see below) | | |
| PaddleOCR `en` | did not run: out of memory at page size (see below) | | |
| TrOCR | line-level model only; a page needs a detector in front of it, not measured here | | |

## His own handwriting

This is the measurement that matters most, and it is the one that settles the
question.

`microsoft/trocr-base-handwritten` was run on the real prescription photo twice:
once as the whole page, and once on each of the three handwritten rows cropped
out of it, which is how a line recogniser is meant to be used. The rows were
then run a second time binarised and upscaled, the way Tesseract was tried on the
same image.

| input | CER | what came out | seconds |
| --- | --- | --- | --- |
| whole page | 0.86 | an unrelated English sentence | 4.2 |
| row 1 | 2.00 | an unrelated English sentence | 3.8 |
| row 2 | 1.50 | an unrelated English sentence | 3.8 |
| row 3 | 1.29 | an unrelated English sentence | 3.2 |
| row 1, binarised and upscaled | 2.00 | a different unrelated English sentence | 3.9 |
| row 2, binarised and upscaled | 2.00 | a different unrelated English sentence | 7.8 |
| row 3, binarised and upscaled | 1.71 | a different unrelated English sentence | 3.9 |

**0 of 3 medicines.** Not one of the three rows produced a single correct
medicine name, in any of the seven runs. CER above 1.0 means the output is not
even the same length as the truth: the model is not misreading the letters, it is
writing something else. Examples of what it produced: "The President of the South
Carolina Legislature" for the whole page, "sponsorship full full time" for the
first row.

That is the failure mode to understand. `trocr-base-handwritten` is trained on
IAM, a corpus of American English handwriting written with a pen on plain paper,
and it carries a strong language-model prior over English sentences. Faced with
blue ballpoint on ruled paper in Egyptian prescription shorthand, it falls back
on that prior and emits fluent English that has nothing to do with the image. A
recogniser with a weaker prior fails more honestly, which is why Tesseract
returns junk characters rather than sentences.

So the answer to the question this study was asked is: **the best free engine
that reads handwriting does not read his handwriting.** It reads IAM at 4.6%
character error and this prescription at 0 of 3.

## Handwriting

| engine | set | mean CER | exactly right | seconds per line |
| --- | --- | --- | --- | --- |
| **TrOCR `microsoft/trocr-base-handwritten`** | IAM (English handwriting) | **0.046** | 3 of 12 | 8.0 |
| docTR | IAM (English handwriting) | 0.205 | 0 of 12 | 2.5 |
| Tesseract `eng` | IAM (English handwriting) | 0.235 | 0 of 12 | 0.33 |
| EasyOCR `en` | IAM (English handwriting) | 0.335 | 0 of 12 | 1.3 |
| PaddleOCR `en` | IAM (English handwriting) | 0.689 | 0 of 12 | 0.15 |
| **TrOCR `BushraAlmod03/ArTrOCR-HTR`** | Khatt (Arabic handwriting) | **0.384** (3 lines only) | 0 of 3 | 27.8 |
| EasyOCR `ar` | Khatt (Arabic handwriting) | 0.488 | 0 of 12 | 2.8 |
| Tesseract `ara` | Khatt (Arabic handwriting) | 0.529 | 0 of 12 | 0.36 |
| PaddleOCR `ar` | Khatt (Arabic handwriting) | 0.795 | 0 of 12 | 0.18 |
| Tesseract `eng` | Khatt (Arabic handwriting) | 0.849 | 0 of 12 | 0.29 |
| Kraken 7.3 + `arman_run1_best.mlmodel` | Khatt (Arabic handwriting) | one line only, unreadable (see below) | 0 of 1 | under 1 |

The ordering is the whole story. Only one family of engines, the TrOCR
vision-encoder-decoder models, was trained on handwriting at all, and it shows:
4.6% CER on English handwriting against 20 to 69% for everything else. Every
other engine here is a printed-text recogniser that degrades into noise on
cursive, and the degradation is worse in Arabic, where letters join and the
recogniser's printed-shape assumptions fail completely.

The Arabic TrOCR row is the most interesting and the least certain. `ArTrOCR-HTR`
is a community fine-tune of `microsoft/trocr-base-handwritten` on the KHATT
Arabic handwriting corpus. It cut the Arabic error rate from 49 to 53% (EasyOCR,
Tesseract) down to 38%, which is a real improvement and still nowhere near
usable: more than a third of the characters wrong on a clean, flat, well-lit line
scan. It also took 27.8 seconds per line on this CPU, so a five-line
prescription would be over two minutes.

A sample of what the gap looks like in practice, first Khatt line, Arabic:

| | |
| --- | --- |
| ground truth | `فقال له إنك في منازل آبائك وأجدادك من الجبابرة الذين أسسوا الملك` |
| ArTrOCR | `فنها ل من السلامات في منازل آبائك مرأ# المدارك` |
| Tesseract `ara` | mostly disconnected letters and wrong words |
| Kraken (Muharaf model) | `ا ني ليلا ع ن اد لابإانم يف كاومعا ىل ب` |

## Engine by engine

Sizes are the weights you actually have to download. Licences are the ones the
project states.

| engine | handwriting model? | Arabic handwriting? | weights | licence | GPU needed? | install |
| --- | --- | --- | --- | --- | --- | --- |
| Tesseract 4.1.1 | no. The LSTM engine is trained on print; there is no official handwriting model for Latin or Arabic | no | `eng` 15 MB, `ara` 13 MB (`tessdata_best`) | Apache-2.0 | no, CPU-native, fastest of the set | system package (`apt install tesseract-ocr tesseract-ocr-ara`) |
| EasyOCR | no. `craft` detector + `english_g2` recogniser are print models | `arabic.pth` is a print model; it reads printed Arabic, not handwriting | detector 83 MB + `english_g2` 15 MB + `arabic` 215 MB | Apache-2.0 | no, but it wants RAM: it ran out of memory on a 1240x1580 page in 2 GB | `pip install easyocr` (pulls PyTorch, about 200 MB) |
| TrOCR | yes. `trocr-base-handwritten` and `trocr-large-handwritten` are trained on IAM handwriting; the printed variant is `trocr-base-printed` | not officially. Community fine-tunes exist and one of them is measured above | base 1.2 GB, large 2.4 GB | MIT (Microsoft checkpoints) | no, but it is the slowest thing here: 8 s per English line on one core | `pip install torch transformers` |
| Kraken | yes, in principle: kraken is an HTR engine, and its model repository holds handwriting models | yes, via community models trained on Arabic manuscript corpora (Muharaf, AraMS). The one measured here is `arman_run1_best.mlmodel`, 20 MB, from `Archatext/HTR_model_Finetued_Arams-28k` | model 20 MB, plus PyTorch | kraken Apache-2.0; **that Arabic model is CC-BY-NC-SA-4.0, non-commercial** | no, CPU is fine and fast (under a second per line) | `pip install kraken` (pulls PyTorch), then download the model file |
| docTR | no. `db_resnet50` detection and `crnn_vgg16_bn` recognition are print models | no Arabic handwriting; the Arabic support is print-oriented | about 100 MB | Apache-2.0 | no | `pip install "python-doctr[torch]"` |
| PaddleOCR | partly. PP-OCRv4 recognisers are print models; PaddleOCR publishes handwritten Chinese models, not Arabic handwriting | `arabic_PP-OCRv4_rec` (8 MB) is a print model | 8 to 10 MB per language | Apache-2.0 | no, fastest recogniser here | `pip install paddlepaddle paddleocr` |

Worth noting for anyone reading the licence column later: the only Arabic
handwriting model that is small and fast enough for a laptop, the Kraken Muharaf
one, is non-commercial. That rules it out for a product even if its accuracy were
good, which it is not.

## What could not be measured, and why

These are gaps in the table above, not silent omissions.

| gap | why |
| --- | --- |
| A fine-tuned model on his handwriting | nothing has been trained on Egyptian prescription handwriting, so there is nothing to measure. See "What it would take" below. |
| EasyOCR and PaddleOCR at page level | both were killed by the 2 GB memory limit on the repo's 1240x1580 demo pages. On line crops they ran. On a real laptop with 8 to 16 GB this is not a limitation, but on this machine it could not be timed. |
| TrOCR at page level | TrOCR is a line recogniser. Running it on a full prescription needs a line detector in front of it (docTR's detector, for example) and then one TrOCR pass per line. That pipeline was not assembled here, and at 8 s per line on one core it would be 30 to 60 s per page even if it were. |
| `trocr-large-handwritten` and the other Arabic TrOCR checkpoints (`RayR1/trocr-base-arabic-handwritten`, `David-Magdy/TR_OCR_LARGE`) | 2.4 GB of weights does not fit in 2 GB of RAM alongside Python and PyTorch. Not tested. |
| Kraken full Arabic run | the model loads and runs, but its output on the first Khatt line was unreadable and the run was stopped there. A 12-line measurement is the next step, not a result. |
| PP-OCRv6 handwritten multilingual (Zenodo, August 2026) | published after this study started and not evaluated. It is the one open model that claims handwriting for many scripts, so it is worth a look before writing off PaddleOCR. |

## What this means for Roshtaty

0. **Nothing available today reads his handwriting.** TrOCR, the one engine
   that genuinely reads handwriting, produced 0 of 3 medicines on the real
   prescription, with or without preprocessing, and answered with unrelated
   English sentences. Everything else is worse. There is no configuration of a
   free offline engine that reads this paper today.
1. **No engine available today reads Arabic handwriting well.** The best result
   on clean, flat, labelled Arabic handwriting was 38% character error, on three
   lines. On a phone photo of a doctor's scrawl it will be worse. Anything the
   app shows from handwriting must be presented as a guess to check, never as a
   reading.
2. **The engine choice is not the bottleneck; the training data is.** The gap
   between TrOCR (trained on handwriting) and every printed recogniser is the
   gap between a model that has seen cursive and one that has not. A fine-tune of
   TrOCR on Egyptian prescription handwriting is the only route with a real
   chance, and it needs exactly what the project has never had: a few thousand
   labelled handwritten lines from Egyptian doctors, with consent.
## What it would take

A TrOCR fine-tune on prescription handwriting is the only route with a real
chance, and the honest cost is this:

- **Data.** A few thousand labelled lines is the realistic floor for a line
  recogniser, not a few dozen. IAM, which `trocr-base-handwritten` was trained
  on, has 13,353 labelled lines from 657 writers; the Arabic KHATT fine-tune used
  11,000 lines. For Egyptian prescriptions the labels have to be made by a
  pharmacist reading the line and typing it, which is minutes per line. A
  starting set of 3,000 to 5,000 lines from 20 or more doctors and pharmacists,
  written on the paper and with the pens they actually use, is the smallest thing
  worth training on.
- **Training.** Fine-tuning TrOCR-base takes a few GPU-hours on a free Kaggle or
  Colab GPU. That part is not the obstacle; it was already done once for the
  handwriting model in November.
- **Running it.** Inference is the cost that stays. 3 to 8 seconds per line on a
  CPU, so 15 to 40 seconds for a five-line prescription, against roughly 2
  seconds for the whole page with Tesseract today. On a phone or a free web host
  that is the difference between a usable app and a spinner.
- **What it still would not do.** A model trained on 20 writers reads those 20
  writers. A doctor with unfamiliar handwriting remains out of distribution, and
  the honest interface is still "here is a guess, check it", which is what the
  app should say about handwriting either way.

3. **If anything is added, add it as an experiment, not as a dependency.**
   `tools/experiments/trocr_handwriting.py` runs the TrOCR models on one image
   and prints text, timing and the model's own confidence-free output. It is not
   imported by the app, it downloads its weights on first run, and it changes
   nothing in the reading path.

## The script

`tools/experiments/trocr_handwriting.py` is the one-command next step:

```bash
python tools/experiments/trocr_handwriting.py --image path/to/prescription.jpg --lang ar
```

It installs nothing. It needs `torch` and `transformers`, it downloads the
chosen checkpoint from Hugging Face on first run (about 1.2 GB), and it prints
the transcription plus how long it took. `--lang en` uses
`microsoft/trocr-base-handwritten`, `--lang ar` uses `BushraAlmod03/ArTrOCR-HTR`.
Treat its output as a raw recogniser's guess, with no medicine matching, no
confidence and no safety logic behind it.

## Reproducing the numbers

The harness that produced every row above is not in the repo: it is a scratch
script that also fetched the two Hugging Face datasets. The method is short
enough to repeat: take the line images and their transcriptions, run the engine,
lowercase and normalise whitespace on both sides, compute the Levenshtein
distance over characters, divide by the length of the ground truth. The script
in `tools/experiments/` produces the raw text for one image at a time, which is
enough to spot-check any row in this document.
