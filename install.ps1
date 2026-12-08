<#
.SYNOPSIS
    Non-admin one-command installer for myclip (Windows).
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1
#>
[CmdletBinding()]
param(
    [switch]$Minimal,
    [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "`n=== myclip Installer (Windows) ===" -ForegroundColor Cyan

function Find-SupportedPython {
    $candidates = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($ver in @("3.14", "3.13", "3.12", "3.11", "3.10")) {
            try {
                $exe = & py "-$ver" -c "import sys; print(sys.executable)" 2>$null
                if ($LASTEXITCODE -eq 0 -and $exe -and (Test-Path $exe.Trim())) {
                    $candidates += $exe.Trim()
                }
            } catch {}
        }
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        $candidates += (Get-Command python).Source
    }
    foreach ($py in $candidates) {
        try {
            $ok = & $py -c "import sys; print(int((3,10) <= sys.version_info[:2] < (3,15)))" 2>$null
            if ($LASTEXITCODE -eq 0 -and $ok.Trim() -eq "1") {
                return $py
            }
        } catch {}
    }
    return $null
}

$PyExe = Find-SupportedPython
if (-not $PyExe) {
    Write-Host "[MISSING] Python 3.10 - 3.14 not found." -ForegroundColor Red
    Write-Host "Install Python 3.12 via: winget install Python.Python.3.12" -ForegroundColor Yellow
    exit 1
}

$PyVer = & $PyExe -c "import platform; print(platform.python_version())"
Write-Host "[ok] Python $PyVer ($PyExe)" -ForegroundColor Green

$VenvDir = Join-Path $Root ".venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
$MyClipExe = Join-Path $VenvDir "Scripts\myclip.exe"

if (-not (Test-Path $VenvPy)) {
    Write-Host "Creating isolated virtual environment at .venv ..."
    & $PyExe -m venv $VenvDir
}
Write-Host "[ok] Virtual environment ready" -ForegroundColor Green

$Extras = if ($Minimal) { "" } else { "[all]" }
Write-Host "Installing myclip$Extras ..."
& $VenvPy -m pip install --upgrade pip -q
& $VenvPy -m pip install -e "$Root$Extras" -q

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "[WARN] ffmpeg not found on PATH. Install with: winget install Gyan.FFmpeg" -ForegroundColor Yellow
}
if (-not ((Get-Command deno -ErrorAction SilentlyContinue) -or (Get-Command node -ErrorAction SilentlyContinue))) {
    Write-Host "[WARN] deno/node not found (required for YouTube URLs). Install with: winget install DenoLand.Deno" -ForegroundColor Yellow
}

Write-Host "`nRunning environment diagnostics..." -ForegroundColor Cyan
& $VenvPy -m myclip doctor

if (-not $SkipVerify) {
    Write-Host "`nRunning quick synthetic render verification..." -ForegroundColor Cyan
    & $VenvPy -m myclip setup --verify-smoke
}

Write-Host "`nREADY. Activate with: .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
Write-Host "Try: .\.venv\Scripts\myclip.exe studio --open" -ForegroundColor Green
