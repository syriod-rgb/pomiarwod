# Buduje samodzielny Q-Salt.exe i pakuje do ZIP-a gotowego do wysyłki.
# Uruchom w PowerShell:  ./build_exe.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$version = "1.0.0"
Write-Host "==> Instaluję narzędzia budowania (pyinstaller)..." -ForegroundColor Cyan
python -m pip install --quiet -r wymagania-dev.txt   # to samo srodowisko co CI

Write-Host "==> Buduję aplikację (PyInstaller, tryb --onedir)..." -ForegroundColor Cyan
python -m PyInstaller --clean --noconfirm qsalt.spec

$exe = "dist\Q-Salt\Q-Salt.exe"
if (-not (Test-Path $exe)) { throw "Budowanie nie powiodło się — brak $exe" }

Write-Host "==> Smoke-test spakowanego .exe (--selftest)..." -ForegroundColor Cyan
$p = Start-Process -FilePath $exe -ArgumentList "--selftest" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "Selftest .exe zwrócił kod $($p.ExitCode)" }
Write-Host "    selftest OK" -ForegroundColor Green

$zip = "Q-Salt-$version-win64.zip"
Write-Host "==> Pakuję do $zip ..." -ForegroundColor Cyan
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path "dist\Q-Salt\*" -DestinationPath $zip
$mb = [math]::Round((Get-Item $zip).Length / 1MB, 1)

Write-Host ""
Write-Host "GOTOWE." -ForegroundColor Green
Write-Host "  Aplikacja:  $exe"
Write-Host "  Paczka:     $zip  ($mb MB)  — do wysłania, odbiorca rozpakowuje i uruchamia Q-Salt.exe"
