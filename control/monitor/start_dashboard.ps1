$ErrorActionPreference = "SilentlyContinue"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
if (Get-NetTCPConnection -LocalPort 8050 -State Listen) {
    exit 0
}
$py = (Get-Command python -ErrorAction Stop).Source
Start-Process -FilePath $py `
    -ArgumentList @("control\monitor\app.py", "COM5", "--host", "127.0.0.1", "--port-http", "8050") `
    -WorkingDirectory $root `
    -WindowStyle Minimized
# Ako vec slusa 8050, skripta izlazi na pocetku.
