<#
.SYNOPSIS
One-step builder for HeyNova Windows packages (Standard, No-Admin User, Low-End Lite, Portable ZIPs, or all 5 at once with -BuildAll).
#>
param(
    [switch]$Native,
    [switch]$Lite,
    [switch]$User,
    [switch]$Portable,
    [switch]$BuildAll
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    $PyCmd = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PyCmd -or $PyCmd.Source -like "*\WindowsApps\*") {
        throw "Real Python executable not found (.venv missing and global python unavailable)."
    }
    $Py = $PyCmd.Source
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
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed (exit code $LASTEXITCODE)." }
& $Py -m pip install -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install requirements.txt failed (exit code $LASTEXITCODE)." }

if ($Native) {
    & $Py -m pip install nuitka ordered-set zstandard
    if ($LASTEXITCODE -ne 0) { throw "pip install nuitka failed (exit code $LASTEXITCODE)." }
} else {
    & $Py -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "pip install pyinstaller failed (exit code $LASTEXITCODE)." }
}

function Find-Iscc {
    $candidates = @(
        "iscc.exe",
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    foreach ($cand in $candidates) {
        if ($cand -eq "iscc.exe") {
            $cmd = Get-Command iscc.exe -ErrorAction SilentlyContinue
            if ($cmd) { return $cmd.Source }
        } elseif (Test-Path $cand) {
            return $cand
        }
    }
    return $null
}

$Iscc = Find-Iscc
$ReleaseDir = Join-Path $Root "dist\releases"
New-Item -ItemType Directory -Force -Path $ReleaseDir | Out-Null

if ($BuildAll) {
    Write-Host "[2/3] Building ALL 5 Windows --onedir editions (Standard, User, Lite, Portable ZIPs)..." -ForegroundColor Cyan
    & $Py (Join-Path $Root "scripts\build_exe.py") --portable
    if ($LASTEXITCODE -ne 0) { throw "Standard build failed." }

    & $Py (Join-Path $Root "scripts\build_exe.py") --lite --portable
    if ($LASTEXITCODE -ne 0) { throw "Lite build failed." }

    if ($Iscc) {
        Write-Host "[3/3] Compiling Inno Setup Installers (Standard, User No-Admin, Lite)..." -ForegroundColor Cyan
        & $Iscc (Join-Path $Root "installer\HeyNova.iss")
        if ($LASTEXITCODE -ne 0) { throw "Standard ISCC build failed." }
        & $Iscc "/DUserInstall" (Join-Path $Root "installer\HeyNova.iss")
        if ($LASTEXITCODE -ne 0) { throw "User ISCC build failed." }
        & $Iscc "/DLiteBuild" (Join-Path $Root "installer\HeyNova.iss")
        if ($LASTEXITCODE -ne 0) { throw "Lite ISCC build failed." }

        Copy-Item -Force (Join-Path $Root "dist\installer\*.exe") $ReleaseDir
    } else {
        Write-Warning "Inno Setup (ISCC.exe) not found — skipped .exe installers, Portable ZIPs still created."
    }

    Write-Host "`nAll Windows packages ready in dist\releases\:" -ForegroundColor Green
    Get-ChildItem $ReleaseDir | ForEach-Object { Write-Host ("  - {0} ({1:N1} MB)" -f $_.Name, ($_.Length / 1MB)) }
    exit 0
}

Write-Host "[2/3] Building HeyNova executable..." -ForegroundColor Cyan
$buildArgs = @((Join-Path $Root "scripts\build_exe.py"))
if ($Native) { $buildArgs += "--nuitka" }
if ($Lite) { $buildArgs += "--lite" }
if ($Portable) { $buildArgs += "--portable" }
& $Py @buildArgs
if ($LASTEXITCODE -ne 0) { throw "Executable build failed." }

if (-not $Iscc) {
    Write-Warning "Inno Setup (ISCC.exe) not found. Install it once via: winget install JRSoftware.InnoSetup"
    exit 0
}

Write-Host "[3/3] Building Windows Installer..." -ForegroundColor Cyan
$isccArgs = @()
if ($Lite) { $isccArgs += "/DLiteBuild" }
if ($User) { $isccArgs += "/DUserInstall" }
$isccArgs += (Join-Path $Root "installer\HeyNova.iss")
& $Iscc @isccArgs
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compiler (ISCC.exe) failed with exit code $LASTEXITCODE." }

Copy-Item -Force (Join-Path $Root "dist\installer\*.exe") $ReleaseDir -ErrorAction SilentlyContinue
Write-Host "`nDone! Outputs in dist\installer\ and dist\releases\" -ForegroundColor Green
