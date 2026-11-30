<#
.SYNOPSIS
One-step developer script to build a protected standalone HeyNova-Setup-1.2.3.exe installer.
End-users only run HeyNova-Setup-1.2.3.exe — no Python, venv, or pip needed.
#>
param(
    [switch]$Native
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    $Py = "python"
}

if ($Native) {
    Write-Host "[0/3] Validating official Microsoft VC++ Redistributable CRT files..." -ForegroundColor Cyan
    & $Py (Join-Path $Root "scripts\vc_runtime.py")
    if ($LASTEXITCODE -ne 0) {
        throw "Missing official Microsoft VC++ Redistributable CRT files required for portable native builds."
    }
}

Write-Host "[1/3] Installing dependencies & packager..." -ForegroundColor Cyan
& $Py -m pip install --upgrade pip
& $Py -m pip install -r (Join-Path $Root "requirements.txt")
if ($Native) {
    & $Py -m pip install nuitka ordered-set zstandard
    Write-Host "[2/3] Compiling HeyNova to native C++ binary via Nuitka..." -ForegroundColor Cyan
    & $Py (Join-Path $Root "scripts\build_exe.py") --nuitka
} else {
    & $Py -m pip install pyinstaller
    Write-Host "[2/3] Building hardened single-file HeyNova.exe (-OO stripped)..." -ForegroundColor Cyan
    & $Py (Join-Path $Root "scripts\build_exe.py")
}

if ($LASTEXITCODE -ne 0) {
    throw "Executable build failed."
}

$BuiltExe = Join-Path $Root "dist\HeyNova\HeyNova.exe"
if (-not (Test-Path $BuiltExe)) {
    throw "Build completed without producing expected executable: $BuiltExe"
}

Write-Host "[3/3] Building Windows Installer (HeyNova-Setup-1.2.3.exe)..." -ForegroundColor Cyan
$IsccCandidates = @(
    "iscc.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
)
$Iscc = $null
foreach ($cand in $IsccCandidates) {
    if ($cand -eq "iscc.exe") {
        $cmd = Get-Command iscc.exe -ErrorAction SilentlyContinue
        if ($cmd) { $Iscc = $cmd.Source; break }
    } elseif (Test-Path $cand) {
        $Iscc = $cand; break
    }
}

if (-not $Iscc) {
    Write-Warning "Inno Setup (ISCC.exe) not found. Install it once via: winget install JRSoftware.InnoSetup"
    Write-Host "Protected executable ready at: dist\HeyNova\HeyNova.exe" -ForegroundColor Green
    exit 0
}

& $Iscc (Join-Path $Root "installer\HeyNova.iss")
if ($LASTEXITCODE -eq 0) {
    Write-Host "`nDone! Share ONLY dist\installer\HeyNova-Setup-1.2.3.exe with users." -ForegroundColor Green
}
