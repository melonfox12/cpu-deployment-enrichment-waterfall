# Starts the waterfall on this PC (it asks for the settings first).
#   powershell -ExecutionPolicy Bypass -File .\run_windows.ps1
Set-Location "$PSScriptRoot\leadgen\waterfall"
& "$PSScriptRoot\.venv\Scripts\python.exe" run_parallel.py
