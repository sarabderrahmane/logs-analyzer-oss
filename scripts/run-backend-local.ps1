$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $repoRoot ".env"

foreach ($line in Get-Content -LiteralPath $envFile) {
    $trimmed = $line.Trim()
    if (-not $trimmed -or $trimmed.StartsWith("#")) {
        continue
    }

    $parts = $trimmed.Split("=", 2)
    if ($parts.Count -eq 2) {
        Set-Item -Path ("Env:" + $parts[0]) -Value $parts[1]
    }
}

# Docker Compose requires doubled dollar signs in .env. The Python service
# expects the original Argon2 representation when it runs directly on Windows.
if ($env:ADMIN_PASSWORD_ARGON2) {
    $env:ADMIN_PASSWORD_ARGON2 = $env:ADMIN_PASSWORD_ARGON2.Replace('$$', '$')
}

$env:DATA_DIR = Join-Path $repoRoot "backend\data"
$python = Join-Path $repoRoot "backend\.venv\Scripts\python.exe"

Set-Location -LiteralPath $repoRoot
& $python -m uvicorn logs_analyzer.main:create_app --factory `
    --app-dir (Join-Path $repoRoot "backend\src") `
    --host 127.0.0.1 --port 8990
exit $LASTEXITCODE
