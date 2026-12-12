#Requires -Version 5.1
<#
.SYNOPSIS
  Start Fastener Studio with the production Waitress server and production catalogue.

.DESCRIPTION
  Binds to loopback by default. Set FS_PYTHON to select a Python executable;
  otherwise the project .venv is used. FS_ARTIFACT_ID_SECRET must be supplied.
  Use -Host/-Port for a different bind address. Development mode is unchanged.
#>
[CmdletBinding()]
param(
    [string]$HostAddress = '127.0.0.1',
    [int]$Port = 8772,
    [int]$Threads = 4
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = if ($env:FS_PYTHON) { $env:FS_PYTHON } else { Join-Path $root '.venv\Scripts\python.exe' }
if (-not (Test-Path $python)) { throw "Python not found: $python. Run .\scripts\setup.ps1 or set FS_PYTHON." }
if (-not $env:FS_ARTIFACT_ID_SECRET) { throw 'Set FS_ARTIFACT_ID_SECRET to a persistent secret before production startup.' }
$env:FS_ENV = 'production'
$env:FS_DEVELOPMENT_ENABLED = 'false'
$env:FS_CATALOGUE_DIR = Join-Path $root 'data\datasets'
$env:PYTHONPATH = Join-Path $root 'src'
Push-Location $root
try {
    & $python -m fastener_studio.production --host $HostAddress --port $Port --threads $Threads
    if ($LASTEXITCODE -ne 0) { throw "Production server exited with code $LASTEXITCODE." }
}
finally { Pop-Location }
