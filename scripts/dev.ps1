param(
    [ValidateSet("up", "down", "test", "logs", "status")]
    [string]$Action = "up"
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$compose = Join-Path $projectRoot "infra/compose.yaml"
$base = @("compose", "--project-directory", $projectRoot, "-f", $compose)

switch ($Action) {
    "up" {
        & docker @base config --quiet
        & docker @base up --build -d
        & docker @base ps
        Write-Host "Portal: http://localhost:8000/demo"
        Write-Host "API:    http://localhost:8000/docs"
    }
    "down" { & docker @base down --remove-orphans }
    "test" { & docker @base run --rm test }
    "logs" { & docker @base logs --follow api worker }
    "status" { & docker @base ps }
}

if ($LASTEXITCODE -ne 0) {
    throw "docker compose failed with exit code $LASTEXITCODE"
}
