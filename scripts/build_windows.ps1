#Requires -Version 5.1
<#
.SYNOPSIS
    Build StepSync.exe for Windows using PyInstaller.

.DESCRIPTION
    Compiles the StepSync application into a self-contained Windows executable
    using PyInstaller.  Run from the repository root or from any directory —
    the script changes to the project root automatically.

.EXAMPLE
    .\scripts\build_windows.ps1
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Resolve project root (one level up from the scripts/ directory)
$ScriptDir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
Set-Location $ProjectRoot

# Verify we are on Windows
if (-not $IsWindows -and $env:OS -notmatch "Windows") {
    Write-Error "This build script is for Windows only."
    exit 1
}

# Locate the Python / venv to use
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) {
    $Python = $VenvPython
} else {
    $Python = "python"
}

Write-Host "Using Python: $Python"

# Ensure required packages are installed
Write-Host "Installing / verifying dependencies..."
& $Python -m pip install --quiet -e ".[windows,dev]"

# Run PyInstaller
Write-Host "Building StepSync.exe with PyInstaller..."
& $Python -m PyInstaller --noconfirm --clean packaging\stepsync_windows.spec

if ($LASTEXITCODE -ne 0) {
    Write-Error "PyInstaller build failed (exit code $LASTEXITCODE)."
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "Build complete:"
Write-Host "  dist\StepSync\StepSync.exe"
