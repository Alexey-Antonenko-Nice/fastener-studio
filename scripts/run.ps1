#Requires -Version 5.1
<#
.SYNOPSIS
  Start the Fastener Studio development server on the local machine.

.DESCRIPTION
  Uses the project virtual environment and the application's own entry point.
  Default address is 127.0.0.1:8771 (Fin Studio uses 8765, so they can run side
  by side). Press Ctrl+C to stop. Local development only.
#>
[CmdletBinding()]
param(
    [int]$Port = 0,
    [string]$BindAddress = '',
    [switch]$DebugMode
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) {
        throw 'No virtual environment found. Run .\scripts\setup.ps1 first.'
    }

    $arguments = @('-m', 'fastener_studio')
    if ($Port -gt 0) { $arguments += @('--port', "$Port") }
    if ($BindAddress) { $arguments += @('--host', $BindAddress) }
    if ($DebugMode) { $arguments += '--debug' }

    Write-Host "Starting Fastener Studio with $python"
    Write-Host "Arguments: $($arguments -join ' ')"
    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "The application exited with code $LASTEXITCODE."
    }
}
catch {
    Write-Host ''
    Write-Host "START FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally {
    Pop-Location
}
