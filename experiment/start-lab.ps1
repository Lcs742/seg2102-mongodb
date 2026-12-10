param([string]$MongoBin = "C:\Program Files\MongoDB\Server\8.0\bin\mongod.exe")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path $MongoBin)) {
  throw "MongoDB 8.0 was not found. Install it, or pass -MongoBin with the full mongod.exe path."
}
$LabDirectory = Join-Path $PSScriptRoot ".local"
$DataDirectory = Join-Path $LabDirectory "db"
$KeyPath = Join-Path $LabDirectory "repl.key"
New-Item -ItemType Directory -Force -Path $DataDirectory | Out-Null
if (!(Test-Path $KeyPath)) {
  $KeyBytes = New-Object byte[] 128
  $KeyRng = [Security.Cryptography.RandomNumberGenerator]::Create()
  $KeyRng.GetBytes($KeyBytes)
  $KeyRng.Dispose()
  [Convert]::ToBase64String($KeyBytes) | Set-Content -Encoding ASCII -NoNewline $KeyPath
}
Write-Host "Starting the dedicated SEG2102 lab on localhost:27018. Keep this window open."
Write-Host "Use a second PowerShell window for bootstrap.py and study.py. Ctrl+C stops this lab."
& $MongoBin --dbpath $DataDirectory --port 27018 --bind_ip localhost `
  --replSet seg2102 --keyFile $KeyPath --auth
