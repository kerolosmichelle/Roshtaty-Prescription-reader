@echo off
setlocal

cd /d "%~dp0"

set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    python -m venv .venv
    if errorlevel 1 goto setup_failed
)

"%PYTHON%" -c "import flask, flask_cors, cv2, pytesseract, sqlalchemy, pydantic_settings" >nul 2>&1
if errorlevel 1 (
    echo Installing Python dependencies...
    "%PYTHON%" -m pip install -r backend\requirements.txt
    if errorlevel 1 goto setup_failed
)

if not defined PORT set "PORT=5000"
set "ROSHTATY_URL=http://127.0.0.1:%PORT%"
cd /d "%~dp0backend"
echo.
echo Starting Roshtaty on %ROSHTATY_URL%
echo Press Ctrl+C to stop.
echo.

start "" /b powershell.exe -NoProfile -Command "for ($i = 0; $i -lt 20; $i++) { try { Invoke-WebRequest -UseBasicParsing ($env:ROSHTATY_URL + '/api/health') -TimeoutSec 2 -ErrorAction Stop | Out-Null; Start-Process $env:ROSHTATY_URL; break } catch { Start-Sleep -Seconds 1 } }"
"%PYTHON%" app.py
if not errorlevel 1 exit /b 0
pause
exit /b 1

:setup_failed
echo Could not set up Roshtaty. Check the Python error above.
pause
exit /b 1
