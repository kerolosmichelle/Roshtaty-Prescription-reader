# Set up Roshtaty on Windows: virtual environment, packages, checks.
# Run it again at any time; it only installs what is missing.
#
# If PowerShell refuses to run this file, use:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Fail([string]$Text) {
    Write-Host ''
    Write-Host "Error: $Text" -ForegroundColor Red
    exit 1
}

function Get-PythonVersion([string]$Exe) {
    return (& $Exe -c "import sys; print('%d.%d.%d' % sys.version_info[:3])").Trim()
}

# --- Virtual environment ----------------------------------------------------

$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

if (Test-Path $venvPython) {
    $pyVersion = Get-PythonVersion $venvPython
    Write-Host "Virtual environment: .venv (already there, Python $pyVersion)"
} else {
    $pyExe = $null
    $pyArgs = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $pyExe = 'py'
        $pyArgs = @('-3')
    } elseif (Get-Command python -ErrorAction SilentlyContinue) {
        $pyExe = 'python'
    } else {
        Fail 'Python 3 was not found. Install Python 3.10 or newer from python.org (tick "Add python.exe to PATH"), then run this again.'
    }

    & $pyExe @pyArgs -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Fail 'Python 3.10 or newer is required. Install it from python.org, then run this again.'
    }

    # numpy is pinned below 2.3 and numpy has no wheel for 3.14 in that range, so
    # pip would try to build it from source and fail halfway through setup.
    & $pyExe @pyArgs -c "import sys; sys.exit(0 if sys.version_info < (3, 14) else 1)" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Fail 'This Python is newer than the project can install: the pinned numpy has no wheel for it yet. Install Python 3.13 from python.org (or run: py -3.13 -m venv .venv), then run this again.'
    }
    $sysVersion = (& $pyExe @pyArgs -c "import sys; print('%d.%d.%d' % sys.version_info[:3])").Trim()
    Write-Host "Python: $sysVersion"

    Write-Host 'Virtual environment: creating .venv'
    & $pyExe @pyArgs -m venv .venv
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPython)) {
        Fail 'Could not create the virtual environment.'
    }
    $pyVersion = Get-PythonVersion $venvPython
    Write-Host "Virtual environment: created with Python $pyVersion"
}

# --- Packages ---------------------------------------------------------------

& $venvPython -m pip install --quiet --upgrade pip 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Note: could not upgrade pip. Continuing with the version in the venv.'
}

Write-Host 'Installing Python packages from requirements-lite.txt (the first run takes a minute)'
& $venvPython -m pip install -r requirements-lite.txt
if ($LASTEXITCODE -ne 0) {
    Fail 'Installing the Python packages failed. The pip output above names the package that failed.'
}

# --- Tesseract --------------------------------------------------------------

Write-Host ''
$tessCmd = Get-Command tesseract -ErrorAction SilentlyContinue
$tessExe = $null
if ($tessCmd) {
    $tessExe = $tessCmd.Source
} else {
    $candidates = @()
    if ($env:ProgramFiles) {
        $candidates += (Join-Path $env:ProgramFiles 'Tesseract-OCR\tesseract.exe')
    }
    if ($env:LOCALAPPDATA) {
        $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Tesseract-OCR\tesseract.exe')
    }
    if (${env:ProgramFiles(x86)}) {
        $candidates += (Join-Path ${env:ProgramFiles(x86)} 'Tesseract-OCR\tesseract.exe')
    }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) { $tessExe = $candidate; break }
    }
}

if ($tessExe) {
    $tessVersion = (& $tessExe --version 2>&1 | Select-Object -First 1)
    Write-Host "Tesseract: $tessVersion"
    Write-Host "Tesseract path: $tessExe"
    $langs = (& $tessExe --list-langs 2>&1) | Select-Object -Skip 1
    if ($langs) {
        Write-Host ("Tesseract languages: " + ($langs -join ' '))
        if ($langs -notcontains 'eng') {
            Write-Host 'Warning: the English language data (eng) is missing, so scans will fail. Reinstall Tesseract and keep English ticked.' -ForegroundColor Yellow
        }
        if ($langs -notcontains 'ara') {
            Write-Host 'Note: the Arabic language data (ara) is not installed, so Arabic scans will not be recognised.'
        }
    }
    if (-not $tessCmd) {
        Write-Host 'Tesseract is not on PATH, but it sits in the folder the app checks, so no change is needed.'
    }
} else {
    Write-Host 'Tesseract is NOT installed. The app still starts and the medicine lookup works,' -ForegroundColor Yellow
    Write-Host 'but every scan stops with "Tesseract is not installed in this environment".'
    Write-Host ''
    Write-Host 'Install it, then run this script again:'
    Write-Host '  1. Download the installer: https://github.com/UB-Mannheim/tesseract/wiki'
    Write-Host '  2. Run it and keep the default folder: C:\Program Files\Tesseract-OCR'
    Write-Host '  3. Under "Additional language data", tick Arabic if you want Arabic scans.'
    Write-Host '  4. No PATH change is needed; the app looks in that folder by itself.'
}

# --- PaddleOCR --------------------------------------------------------------

Write-Host ''
& $venvPython -c "import paddle" 2>$null
if ($LASTEXITCODE -eq 0) {
    Write-Host 'PaddleOCR: installed'
} else {
    Write-Host 'PaddleOCR: not installed. This is expected and not an error.'
    Write-Host '  The app runs on Tesseract. The Paddle choices stay greyed out in the scanner,'
    Write-Host '  and /api/health reports only the engines it really has.'
    $pyMinor = [int]((& $venvPython -c "import sys; print(sys.version_info[0] * 100 + sys.version_info[1])").Trim())
    if ($pyMinor -ge 314) {
        Write-Host ''
        Write-Host "  There is no paddlepaddle wheel for Python $pyVersion yet (the current release"
        Write-Host '  publishes wheels up to Python 3.13), so PaddleOCR cannot be installed here.'
        Write-Host '  To use it, make a new venv with Python 3.13 and add the packages:'
        Write-Host '      Remove-Item -Recurse -Force .venv'
        Write-Host '      py -3.13 -m venv .venv'
        Write-Host '      .venv\Scripts\python.exe -m pip install -r backend\requirements-paddle.txt'
    } else {
        Write-Host ''
        Write-Host '  To add it:  .venv\Scripts\python.exe -m pip install -r backend\requirements-paddle.txt'
    }
}

Write-Host ''
Write-Host 'Setup done.'
Write-Host 'Start the app with:  .\run.ps1'
Write-Host 'Then open:           http://127.0.0.1:5000'
