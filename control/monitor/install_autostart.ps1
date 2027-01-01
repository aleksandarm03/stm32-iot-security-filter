$startup = [Environment]::GetFolderPath("Startup")
$ps1 = (Resolve-Path (Join-Path $PSScriptRoot "start_dashboard.ps1")).Path
$vbs = Join-Path $startup "IoT-LAB-STM32-Dashboard.vbs"
$cmd = "powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$ps1`""
@(
    'Set sh = CreateObject("WScript.Shell")'
    "sh.Run `"$cmd`", 0, False"
) | Set-Content -Path $vbs -Encoding ASCII
Write-Output "Autostart: $vbs"
Write-Output "Pokretanje: $ps1"
