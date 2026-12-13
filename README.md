# Roshtaty - Prescription Reader

Roshtaty reads a photo of a prescription and turns it into text plus a medicine list you can check. OpenCV cleans up the image, Tesseract reads the text, and a rule-based parser picks out medicine names, strengths, doses and durations. It is a small Flask app with a browser front end.

**Roshtaty is a reading aid, not a prescription.** It does not diagnose, prescribe or confirm a dose. Always read the original prescription, and ask the pharmacist or doctor about anything that looks wrong or unclear.

## What it does

- **Upload prescriptions:** Choose a file, drag and drop it, take a photo with the phone camera, or paste a screenshot with Ctrl + V. Supported formats include JPG, PNG, WEBP, BMP, and TIFF, with a maximum file size of 10 MB.
- **Extract text from images:** a phone photo is straightened, its lighting flattened, deskewed and enlarged before Tesseract reads it, more than once if the first pass is unsure; the best reading of each line is kept. How that was measured is in [`data/training/README.md`](data/training/README.md).
- **Organize medicine details:** The parser identifies available information such as medicine name, strength, dosage form, dose, frequency, duration, and additional instructions.
- **Read patient information:** When available and readable, the application can extract details such as the patient's name, age, prescription date, and doctor's name.
- **Review scan results:** Each scan includes information such as OCR confidence, word count, number of medicines, and processing time.
- **Export results:** Copy the extracted summary or download it as a text file or CSV spreadsheet.
- **View recent scans:** The browser keeps a history of the last six scans, including thumbnails.
- **Try sample prescriptions:** Two sample prescriptions are included to help users explore the application without uploading their own images.

## Screenshots

The interface is Arabic first, with an English switch in the header. Both are shown below.

### العربية (default)

Empty state, then a finished scan with the prescription check:

![Arabic empty state](screenshots/ar-01-empty.png)

![Arabic scan result](screenshots/ar-03-result.png)

The prescription check, in Arabic, with the label quote and the review list:

![Arabic prescription check](screenshots/ar-05-rx-check.png)

Reading a page, and the error state when nothing readable is found:

![Arabic reading state](screenshots/ar-02-scanning.png)

![Arabic error state](screenshots/ar-06-error.png)

### English

![English empty state](screenshots/en-01-empty.png)

![English scan result](screenshots/en-03-result.png)

![English prescription check](screenshots/en-05-rx-check.png)

### Mobile

![Arabic result on a phone](screenshots/ar-07-mobile-result.png)

![English result on a phone](screenshots/en-07-mobile-result.png)

Full page captures are in the [`screenshots`](screenshots/) folder (`*-04-result-full.png`).

## Technologies Used

- **Python** – backend logic and prescription processing
- **Flask** – web server and API endpoints
- **OpenCV** – image preprocessing
- **Tesseract OCR** – text extraction from prescription images
- **HTML, CSS, and JavaScript** – frontend interface
- **SQLite** – local database support in the project

## Project Structure

```text
Roshtaty-Prescription-reader/
├── backend/
│   ├── api/
│   │   └── v1/
│   │       └── routes/
│   │           ├── __init__.py
│   │           ├── medicines.py
│   │           └── safety.py
│   ├── core/
│   │   ├── config.py
│   │   └── database.py
│   ├── data/
│   │   └── roshtaty.db
│   ├── models/
│   │   └── medicine.py
│   ├── services/
│   │   ├── ingestion/
│   │   └── safety/
│   ├── tools/
│   ├── app.py
│   ├── init_db.py
│   ├── ocr.py
│   ├── parser.py
│   └── requirements.txt
├── frontend/
│   ├── assets/
│   ├── index.html
│   ├── script.js
│   └── style.css
├── screenshots/
├── tools/
├── .gitignore
├── README.md
└── start.bat
```

## Getting Started

### Requirements

Before running the application, make sure you have:

- Python 3.10 to 3.13. Not 3.14: numpy is pinned below 2.3 and has no wheel for 3.14, so setup stops with that message instead of failing halfway through. 3.13 is the newest supported.
- Tesseract OCR 4.x or 5.x (5.x recommended; 4.1 is what the numbers in `data/training/README.md` were measured on)
- Git, to clone the repo

### Install Tesseract

Windows: use the [UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki) and keep the default folder, `C:\Program Files\Tesseract-OCR`. The app looks there by itself, so PATH does not need changing. Under "Additional language data", tick Arabic if you want Arabic scans.

macOS: `brew install tesseract` (Arabic: `brew install tesseract-lang`)

Debian/Ubuntu: `sudo apt install tesseract-ocr` (Arabic: `sudo apt install tesseract-ocr-ara`)

## Set up and run

Clone the repo and open a terminal in its folder:

```bash
git clone https://github.com/kerolosmichelle/Roshtaty-Prescription-reader.git
cd Roshtaty-Prescription-reader
```

Windows, in PowerShell:

```powershell
.\setup.ps1
.\run.ps1
```

If PowerShell blocks the scripts, run them like this:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

macOS or Linux:

```bash
chmod +x setup.sh run.sh     # only if git dropped the executable bit
./setup.sh
./run.sh
```

`setup` makes a virtual environment in `.venv`, installs `requirements-lite.txt`, and checks Tesseract. `run` starts the app and prints the address. Open **http://127.0.0.1:5000**. Ctrl+C stops it.

If port 5000 is busy, use another one: `PORT=5001 ./run.sh` on macOS/Linux, or `$env:PORT=5001; .\run.ps1` on Windows.

The scripts never install Tesseract for you. When it is missing they print the exact command to run.

`start.bat` still works on Windows if you prefer it: it sets up `.venv`, installs the packages and opens the browser for you.

## What you should see

- The upload page, with two sample prescriptions you can try without a photo.
- After a scan: the raw text, the medicine list, and the OCR confidence, word count and processing time.
- A short page, such as two or three medicines on a blank slip, still reads, and comes back marked low confidence (`"page_confidence": "low"` in the response, every line flagged) so nothing on it is presented as certain.
- A page the reader cannot read, such as a photo of handwriting, says so ("No readable text was found") instead of returning a list of junk.
- `http://127.0.0.1:5000/api/health` shows what the server has. On a plain install it reports `"ocr_engines": ["tesseract"]`.

## PaddleOCR is optional

The scanner can also use PaddleOCR for English and Arabic. It needs its own packages:

```powershell
.venv\Scripts\python.exe -m pip install -r backend\requirements-paddle.txt
```

```bash
.venv/bin/python -m pip install -r backend/requirements-paddle.txt
```

If you had `opencv-python-headless` installed in the same environment, remove it first: both OpenCV builds use the `cv2` name.

**On Python 3.14 PaddleOCR cannot be installed yet.** The current paddlepaddle release has wheels up to Python 3.13, and 3.14 is not supported for the app itself either (see Requirements). Setup says so and carries on. The app runs on Tesseract, and the Paddle choices stay greyed out in the scanner instead of failing.

## Screenshots

The `screenshots/` folder holds captures of the current app in both languages: `ar-01-empty.png` and `en-01-empty.png` for the upload screen, `ar-03-result.png` and `en-03-result.png` for a scan result, `ar-05-rx-check.png` and `en-05-rx-check.png` for the prescription check, `ar-06-error.png` and `en-06-error.png` for the error state, `ar-07-mobile-result.png` and `en-07-mobile-result.png` for a phone-sized window, and the `*-04-result-full.png` files for full-page captures. The `code/` folder holds the source files as code images and predates the current interface.

![Prescription results workspace](screenshots/03b-results-workspace.png)

## Tests

The parser and matcher tests use the standard library, so no extra package is needed:

```bash
.venv/bin/python -m unittest discover -s backend/tests -t backend
```

On Windows: `.venv\Scripts\python.exe -m unittest discover -s backend\tests -t backend`

## Project layout

```text
setup.sh, run.sh    set up and start on macOS/Linux
setup.ps1, run.ps1  the same two steps on Windows
start.bat           older Windows one-click setup
backend/            Flask app, OCR, parser, matcher, tests
  app.py            the server and its endpoints
  ocr.py            OpenCV preprocessing and Tesseract
  paddle_reader.py  optional PaddleOCR engines
  parser.py         turns OCR text into medicines and patient details
  services/         matcher, interaction checks, the analysis pipeline
  tests/            unittest suite
frontend/           index.html, style.css, script.js, sample images
data/               medicine database and the evaluation set
evals/              the 72-page printed benchmark and its judge
docs/               notes on handwriting engines and the data plan
screenshots/        app screenshots
requirements-lite.txt   packages without PaddleOCR
```

## Endpoints

- `POST /extract-text` (alias `POST /api/extract`) takes a `multipart/form-data` upload in the field `image`, plus an optional `ocr_engine` of `tesseract`, `paddle-en` or `paddle-ar`. Without `ocr_engine` it uses Tesseract.
- `GET /api/health` reports status, the OCR language and the engines actually available.
- `POST /api/medicines/lookup` searches the medicine database for a short piece of text.

Accepted images: JPG, PNG, WEBP, BMP, TIFF, up to 10 MB.

## Evaluation set

`data/training/` holds a 100,000 case set of OCR-style prescription lines and the scripts that build and measure it:

```bash
python3 backend/tools/build_ocr_eval_set.py --out data/training
python3 backend/tools/evaluate_matcher.py --split both
```

It measures how well the matcher recovers the right product from damaged text. It does not measure clinical accuracy, and it does not measure the OCR engine. `data/training/README.md` has the numbers and the caveats.

## Privacy

Prescription images can carry personal data. Uploads are deleted after each request, but the browser history, server logs and any deployment still need reviewing before real patient data goes near this app. Use sample or anonymised prescriptions for testing.

## License

No license has been set yet. Ask before reusing or distributing this code.
