# Start Roshtaty on Windows. Run .\setup.ps1 first.
#
# If PowerShell refuses to run this file, use:
#   powershell -ExecutionPolicy Bypass -File .\run.ps1

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    Write-Host 'No virtual environment found in .venv.' -ForegroundColor Yellow
    Write-Host 'Run .\setup.ps1 first.'
    exit 1
}

if (-not $env:PORT) { $env:PORT = '5000' }
Write-Host "Starting Roshtaty on http://127.0.0.1:$($env:PORT)"
Write-Host 'Open that address in your browser. Press Ctrl+C to stop.'
Write-Host ''

Set-Location -LiteralPath (Join-Path $PSScriptRoot 'backend')
& $venvPython app.py
