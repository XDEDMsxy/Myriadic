$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Kill-Browser {
    Get-Process MyRiadic,QtWebEngineProcess -ErrorAction SilentlyContinue |
        Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

function Run-Step($file, $argList, $name) {
    Write-Host "=== BUILD $name ==="
    & $file @argList
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: $name exit=$LASTEXITCODE"
        exit 1
    }
}

function Smoke($exe, $waitSec, $name) {
    Write-Host "=== SMOKE $name ==="
    $p = Start-Process -FilePath $exe -PassThru
    Start-Sleep -Seconds $waitSec
    if ($p.HasExited) {
        Write-Host "SMOKE FAIL $name exited=$($p.ExitCode)"
        Kill-Browser
        exit 1
    }
    Write-Host "$name alive pid=$($p.Id), killing"
    Kill-Browser
}

Kill-Browser

Run-Step "pyinstaller" @(
    "--noconfirm","--clean","--windowed","--name","MyRiadic",
    "--icon","assets\myriadic.ico",
    "--add-data","newtab.html;.",
    "--collect-submodules","paramiko",
    "--version-file","version_info.txt",
    "myriadic.py"
) "onedir"

Smoke ".\dist\MyRiadic\MyRiadic.exe" 14 "onedir"

$iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { Write-Host "ISCC NOT FOUND"; exit 1 }
Run-Step $iscc @("installer.iss") "iscc"

Run-Step "pyinstaller" @(
    "--noconfirm","--clean","--onefile","--windowed","--name","MyRiadic",
    "--icon","assets\myriadic.ico",
    "--add-data","newtab.html;.",
    "--collect-submodules","paramiko",
    "--version-file","version_info.txt",
    "myriadic.py"
) "onefile"

Smoke ".\dist\MyRiadic.exe" 20 "onefile"

Write-Host "ALL BUILD DONE"
Get-ChildItem ".\dist\MyRiadic.exe",".\installer\MyRiadic_V0.3.1_Setup.exe" |
    Select-Object FullName, @{n="MB";e={[math]::Round($_.Length/1MB,2)}}, LastWriteTime
