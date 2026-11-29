# One-time setup on a Windows PC. Run from this folder in PowerShell:
#   powershell -ExecutionPolicy Bypass -File .\setup_windows.ps1
# Needs Python 3.11+ (python.org). Creates .venv, installs the packages, downloads Chromium (about 150 MB, from Playwright),
# and runs the self-tests (no network except a local test server).
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$v = & python -c "import sys; print(sys.version_info[0]*100+sys.version_info[1])"
if ([int]$v -lt 311) { throw "Python 3.11 or newer is required (found $v). Install it from python.org." }
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe -m playwright install chromium
Push-Location leadgen\waterfall
& ..\..\.venv\Scripts\python.exe tests\test_core.py | Select-Object -Last 1
& ..\..\.venv\Scripts\python.exe tests\test_run.py | Select-Object -Last 1
Pop-Location
Write-Host "Setup done. Start it with:  powershell -ExecutionPolicy Bypass -File .\run_windows.ps1"
