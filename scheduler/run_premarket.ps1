$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
& ".\.venv\Scripts\python.exe" "main.py" --run-type PRE_MARKET --download --months 6 --options
