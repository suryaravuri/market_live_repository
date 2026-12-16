# Run from an elevated PowerShell window after setup and .env configuration.
$Project = Split-Path -Parent $PSScriptRoot
$Pre = Join-Path $PSScriptRoot "run_premarket.ps1"
$Post = Join-Path $PSScriptRoot "run_afterclose.ps1"
schtasks /Create /F /TN "StockScanner Pre-Market" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 08:00 /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Pre`""
schtasks /Create /F /TN "StockScanner After-Close" /SC WEEKLY /D MON,TUE,WED,THU,FRI /ST 16:15 /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Post`""
Write-Host "Created local-time daily tasks at 08:00 and 16:15. Confirm your Windows timezone and adjust these times if needed."
