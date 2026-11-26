#Requires -Version 5.1
<#
.SYNOPSIS
  Run the Fastener Studio automated tests.

.DESCRIPTION
  By default runs the fast, CadQuery-free infrastructure tests. Use -IncludeCad
  to run the complete suite, including real-kernel geometry, STEP export and
  end-to-end worker tests (slower, several seconds).

.EXAMPLE
  .\scripts\test.ps1
  .\scripts\test.ps1 -IncludeCad
  .\scripts\test.ps1 -Path tests\test_app.py -ExtraArgs '-k','static'
#>
[CmdletBinding()]
param(
    [switch]$IncludeCad,
    [string[]]$Path = @(),
    [string[]]$ExtraArgs = @()
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
$exitCode = 1
try {
    $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) {
        throw 'No virtual environment found. Run .\scripts\setup.ps1 first.'
    }

    $arguments = @('-m', 'pytest', '--basetemp', (Join-Path $projectRoot '.pytest-tmp'))
    if (-not $IncludeCad) {
        $arguments += @('-m', 'not cad')
        Write-Host 'Running infrastructure tests only (CadQuery excluded). Use -IncludeCad for the full suite.'
    }
    else {
        Write-Host 'Running the full test suite, including CadQuery tests.'
    }
    if ($Path.Count -gt 0) { $arguments += $Path }
    if ($ExtraArgs.Count -gt 0) { $arguments += $ExtraArgs }

    & $python @arguments
    $exitCode = $LASTEXITCODE
    Write-Host ''
    if ($exitCode -eq 0) { Write-Host 'Tests passed.' -ForegroundColor Green }
    else { Write-Host "Tests failed with exit code $exitCode." -ForegroundColor Red }
}
catch {
    Write-Host ''
    Write-Host "TEST RUN FAILED: $($_.Exception.Message)" -ForegroundColor Red
    $exitCode = 1
}
finally {
    Pop-Location
}
exit $exitCode
