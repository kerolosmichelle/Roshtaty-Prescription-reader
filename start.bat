@echo off
setlocal

cd /d "%~dp0backend"

if not exist uploads mkdir uploads

python -c "import flask, cv2, pytesseract" >nul 2>&1
if errorlevel 1 (
    echo Installing Python dependencies...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo.
        echo Could not install the dependencies. Check that Python is installed.
        pause
        exit /b 1
    )
)

echo.
echo Starting Roshata on http://127.0.0.1:5000
echo Press Ctrl+C to stop.
echo.

start "" http://127.0.0.1:5000
python app.py

pause
