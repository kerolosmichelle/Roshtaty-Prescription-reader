#!/usr/bin/env bash
# Set up Roshtaty on macOS or Linux: virtual environment, packages, checks.
# Run it again at any time; it only installs what is missing.

set -u
cd "$(dirname "$0")" || exit 1

VENV=".venv"
PY="${PYTHON:-python3}"
VPY="$PWD/$VENV/bin/python"

say() { printf '%s\n' "$*"; }
fail() { printf '\nError: %s\n' "$*" >&2; exit 1; }
blank() { printf '\n'; }

if [ -x "$VPY" ]; then
    say "Virtual environment: $VENV (already there, $("$VPY" -V 2>&1))"
else
    if ! command -v "$PY" >/dev/null 2>&1; then
        fail "Python 3 was not found. Install Python 3.10 or newer, then run this again."
    fi

    if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
        fail "Python 3.10 or newer is required. Found $("$PY" -V 2>&1) at $(command -v "$PY")."
    fi

    # numpy is pinned below 2.3 and numpy has no wheel for 3.14 in that range, so
    # pip would try to build it from source and fail halfway through setup.
    if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info < (3, 14) else 1)' 2>/dev/null; then
        fail "Python $("$PY" -c 'import sys; print("%d.%d" % sys.version_info[:2])') is newer than this project can install: the pinned numpy has no wheel for it yet. Install Python 3.13 and run this again."
    fi

    say "Python: $("$PY" -V 2>&1) ($(command -v "$PY"))"
    say "Virtual environment: creating $VENV"
    "$PY" -m venv "$VENV" || fail "Could not create the virtual environment. On Debian/Ubuntu, install python3-venv first: sudo apt install python3-venv"
    say "Virtual environment: created with $("$VPY" -V 2>&1)"
fi

"$VPY" -m pip install --quiet --upgrade pip >/dev/null 2>&1 \
    || say "Note: could not upgrade pip. Continuing with the version in the venv."

say "Installing Python packages from requirements-lite.txt (the first run takes a minute)"
if ! "$VPY" -m pip install -r requirements-lite.txt; then
    fail "Installing the Python packages failed. The pip output above names the package that failed."
fi

blank
if command -v tesseract >/dev/null 2>&1; then
    say "Tesseract: $(tesseract --version 2>&1 | head -1) ($(command -v tesseract))"
    langs="$(tesseract --list-langs 2>/dev/null | tail -n +2 | tr '\n' ' ')"
    if [ -n "$langs" ]; then
        say "Tesseract languages: $langs"
        case " $langs " in
            *" eng "*) ;;
            *) say "Warning: the English language data (eng) is missing, so scans will fail. Reinstall Tesseract with the English data." ;;
        esac
        case " $langs " in
            *" ara "*) ;;
            *) say "Note: the Arabic language data (ara) is not installed, so Arabic scans will not be recognised." ;;
        esac
    fi
else
    say "Tesseract is NOT installed. The app still starts and the medicine lookup works,"
    say "but every scan stops with 'Tesseract is not installed in this environment'. Install it, then run"
    say "this script again:"
    say ""
    case "$(uname -s)" in
        Darwin)
            say "    brew install tesseract"
            say "    brew install tesseract-lang      # only if you need Arabic"
            ;;
        *)
            say "    sudo apt install tesseract-ocr           # Debian/Ubuntu"
            say "    sudo apt install tesseract-ocr-ara       # only if you need Arabic"
            say "    sudo dnf install tesseract               # Fedora"
            ;;
    esac
    say ""
    say "No admin rights? Download a static build and point the app at it:"
    say "    export TESSERACT_CMD=/full/path/to/tesseract"
fi

blank
if "$VPY" -c 'import paddle' >/dev/null 2>&1; then
    say "PaddleOCR: installed"
else
    pyver="$("$VPY" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
    say "PaddleOCR: not installed. This is expected and not an error."
    say "  The app runs on Tesseract. The Paddle choices stay greyed out in the scanner,"
    say "  and /api/health reports only the engines it really has."
    if "$VPY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 14) else 1)'; then
        say ""
        say "  There is no paddlepaddle wheel for Python $pyver yet (the current release"
        say "  publishes wheels up to Python 3.13), so PaddleOCR cannot be installed here."
        say "  To use it, make a new venv with Python 3.13 or older:"
        say "      rm -rf .venv"
        say "      PYTHON=python3.13 ./setup.sh"
        say "      .venv/bin/python -m pip install -r backend/requirements-paddle.txt"
    else
        say ""
        say "  To add it:  $VPY -m pip install -r backend/requirements-paddle.txt"
    fi
fi

blank
say "Setup done."
say "Start the app with:  ./run.sh"
say "Then open:           http://127.0.0.1:5000"
