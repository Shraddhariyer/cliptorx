<#
.SYNOPSIS
    Non-admin one-command installer for Cliptorx (Windows).
.PARAMETER Profile
    Installation profile: core (default), studio, advanced, agent, or full.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1 -Profile agent
#>
[CmdletBinding()]
param(
    [ValidateSet("core", "studio", "advanced", "agent", "full")]
    [string]$Profile = "core",
    [switch]$Minimal,
    [switch]$DownloadModels,
    [switch]$SkipVerify
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

if ($Minimal) { $Profile = "core" }

Write-Host "`n=== Cliptorx Installer (Windows | Profile: $Profile) ===" -ForegroundColor Cyan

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
    Write-Host "Recovery (no admin required): winget install Python.Python.3.12" -ForegroundColor Yellow
    exit 1
}

$PyVer = & $PyExe -c "import platform; print(platform.python_version())"
Write-Host "[ok] Python $PyVer ($PyExe)" -ForegroundColor Green

$VenvDir = Join-Path $Root ".venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $VenvPy)) {
    Write-Host "Creating isolated user virtual environment at .venv ..."
    & $PyExe -m venv $VenvDir
}
Write-Host "[ok] Virtual environment ready" -ForegroundColor Green

$Extras = if ($Profile -eq "core") { "" } else { "[$Profile]" }
Write-Host "Installing cliptorx$Extras (without forcing unnecessary extras or models)..."
try {
    & $VenvPy -m pip install --upgrade pip --disable-pip-version-check --retries 8 --timeout 60 -q
    & $VenvPy -m pip install -e "$Root$Extras" --disable-pip-version-check --retries 8 --timeout 60 -q
    if ($LASTEXITCODE -ne 0) { throw "pip exited with code $LASTEXITCODE" }
} catch {
    Write-Host "[ERROR] Package installation failed: $_" -ForegroundColor Red
    Write-Host "Recovery: retry with higher timeout:" -ForegroundColor Yellow
    Write-Host "  `"$VenvPy`" -m pip install --retries 15 --timeout 120 -e `"$Root$Extras`"" -ForegroundColor Yellow
    exit 1
}

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "[WARN] ffmpeg not found on PATH. Recovery (no admin needed): winget install Gyan.FFmpeg" -ForegroundColor Yellow
}
if (-not ((Get-Command deno -ErrorAction SilentlyContinue) -or (Get-Command node -ErrorAction SilentlyContinue))) {
    Write-Host "[WARN] deno/node not found (only needed for YouTube URLs). Install via: winget install DenoLand.Deno" -ForegroundColor Yellow
}

Write-Host "`nRunning environment diagnostics..." -ForegroundColor Cyan
& $VenvPy -m cliptorx doctor

if ($DownloadModels) {
    Write-Host "`nPre-downloading Whisper base & YuNet face detector into local model cache..." -ForegroundColor Cyan
    & $VenvPy -m cliptorx setup --current-env --profile $Profile --download-models
}

if (-not $SkipVerify) {
    Write-Host "`nRunning quick synthetic render verification..." -ForegroundColor Cyan
    & $VenvPy -m cliptorx setup --verify-smoke
}

Write-Host "`nREADY ($Profile profile). Activate with: .\.venv\Scripts\Activate.ps1" -ForegroundColor Green
Write-Host "Next: .\.venv\Scripts\cliptorx.exe doctor --json" -ForegroundColor Green
if ($Profile -eq "agent" -or $Profile -eq "full") {
    Write-Host "Optional MCP: .\.venv\Scripts\cliptorx.exe skill install --agent all --scope user --with-mcp" -ForegroundColor Green
}
