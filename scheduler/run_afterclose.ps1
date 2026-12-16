$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
& ".\.venv\Scripts\python.exe" "main.py" --run-type AFTER_CLOSE --download --months 6 --options
