# Provera sa Windows laptopa. Laptop MORA biti 192.168.61.2 / gw 192.168.61.1
#   powershell -ExecutionPolicy Bypass -File .\lab-network\proveri_laptop.ps1

$ErrorActionPreference = "Continue"
$Ap = "192.168.61.1"
$ApOld = "192.168.50.1"
$Filter = "192.168.60.50"
$Cam = "192.168.50.10"
$Lock = "192.168.50.102"
$Laptop = "192.168.61.2"

function Test-PingOk([string]$Ip, [int]$Count = 2) {
    $r = Test-Connection -ComputerName $Ip -Count $Count -Quiet -ErrorAction SilentlyContinue
    return [bool]$r
}

Write-Host "=== IP adrese na laptopu ==="
Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" } |
    Format-Table InterfaceAlias, IPAddress, PrefixLength -AutoSize

$mine = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -eq $Laptop }
if ($mine) {
    Write-Host "[OK]  laptop ima $Laptop"
} else {
    Write-Host "[FAIL] laptop NIJE $Laptop - stavi 192.168.61.2 / gw 192.168.61.1"
}

Write-Host ""
Write-Host "=== ping (ocekuje se da prodje) ==="
if (Test-PingOk $Ap) { Write-Host "[OK]  ping $Ap  (Jetson klijentski gw)" } else { Write-Host "[FAIL] ping $Ap" }
if (Test-PingOk $Filter) { Write-Host "[OK]  ping $Filter  (STM32 filter)" } else { Write-Host "[FAIL] ping $Filter - STM ili rute" }
if (Test-PingOk $ApOld) { Write-Host "[OK]  ping $ApOld  (Jetson 50.1, sme)" } else { Write-Host "[INFO] ping $ApOld ne odgovara" }

Write-Host ""
Write-Host "=== direktno na uredjaje (MORA da padne) ==="
if (Test-PingOk $Cam 2) {
    Write-Host "[FAIL] ping $Cam PROSAO - stara ruta 50.x ili nisi na 61.2"
} else {
    Write-Host "[OK]  ping $Cam pada"
}
if (Test-PingOk $Lock 2) {
    Write-Host "[FAIL] ping $Lock PROSAO - stara ruta 50.x ili nisi na 61.2"
} else {
    Write-Host "[OK]  ping $Lock pada"
}

Write-Host ""
Write-Host "=== stari 50.x na laptopu ==="
$oldIp = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -eq "192.168.50.2" }
if ($oldIp) {
    Write-Host "[FAIL] jos postoji 192.168.50.2 na $($oldIp.InterfaceAlias)"
} else {
    Write-Host "[OK]  nema 192.168.50.2"
}

$badGw = Get-NetRoute -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.DestinationPrefix -eq "0.0.0.0/0" -and $_.NextHop -eq "192.168.50.1" }
if ($badGw) {
    Write-Host "[FAIL] default gateway 192.168.50.1 jos postoji - obrisi persistent rutu"
    $badGw | Format-Table DestinationPrefix, NextHop, InterfaceAlias, RouteMetric
} else {
    Write-Host "[OK]  nema default preko 192.168.50.1"
}

$onlink = Get-NetRoute -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.DestinationPrefix -eq "192.168.50.0/24" -and $_.NextHop -eq "0.0.0.0" }
if ($onlink) {
    Write-Host "[FAIL] on-link ruta 192.168.50.0/24"
    $onlink | Format-Table DestinationPrefix, NextHop, InterfaceAlias
} else {
    Write-Host "[OK]  nema on-link 192.168.50.0/24"
}

Write-Host ""
Write-Host "Komande:  python control\iot_control.py status"
