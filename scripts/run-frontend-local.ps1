$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath (Join-Path $repoRoot "frontend")

& npm.cmd run dev -- -p 3990
exit $LASTEXITCODE
