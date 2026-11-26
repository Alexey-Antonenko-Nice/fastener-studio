#Requires -Version 5.1
<#
.SYNOPSIS
  Set up the Fastener Studio virtual environment from the locked dependency set.

.DESCRIPTION
  Requires uv (https://docs.astral.sh/uv/). Creates .venv inside the project,
  installs the locked dependencies and the project itself in editable mode.
  Fails loudly: every error stops the script with a message and exit code 1.
#>
[CmdletBinding()]
param(
    [switch]$Recreate
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    Write-Host "Fastener Studio setup in $projectRoot"

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw 'uv was not found on PATH. Install it first: https://docs.astral.sh/uv/getting-started/installation/'
    }

    if ($Recreate -and (Test-Path '.venv')) {
        Write-Host 'Removing existing .venv (-Recreate).'
        Remove-Item -LiteralPath '.venv' -Recurse -Force
    }

    if (-not (Test-Path 'uv.lock')) {
        throw "uv.lock is missing. Generate it once with 'uv lock' and commit the result."
    }

    Write-Host 'Installing locked dependencies...'
    # uv writes progress to stderr; capture it so success stays quiet and failure
    # still shows the full log.
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $uvOutput = & uv sync --frozen --group dev 2>&1
        $uvExit = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($uvExit -ne 0) {
        $uvOutput | ForEach-Object { Write-Host $_ }
        throw "uv sync failed with exit code $uvExit."
    }
    Write-Host '  Locked environment up to date.'

    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) { throw "Expected interpreter not found: $python" }

    Write-Host 'Verifying the CAD stack...'
    # Passed through stdin: Windows PowerShell 5.1 mangles quotes in native arguments.
    $verify = @'
import importlib.metadata as metadata
import sys

print("python        ", sys.version.split()[0])
for distribution in ("cadquery", "cadquery-ocp", "flask", "waitress"):
    print(f"{distribution:<14}", metadata.version(distribution))
'@
    $previousPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $verify | & $python -
        $verifyExit = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousPreference
    }
    if ($verifyExit -ne 0) { throw "Dependency verification failed with exit code $verifyExit." }

    Write-Host ''
    Write-Host 'Setup complete. Start the application with: .\scripts\run.ps1'
}
catch {
    Write-Host ''
    Write-Host "SETUP FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally {
    Pop-Location
}
