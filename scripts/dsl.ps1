$ErrorActionPreference = 'Stop'
python (Join-Path $PSScriptRoot 'dsl.py') @args
exit $LASTEXITCODE
