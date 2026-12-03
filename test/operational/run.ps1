param([string]$Image = 'cancer-wave7a-final:20261104-a', [string]$OutputDirectory,
      [string]$PytestFilter, [switch]$UseWorkspaceSources)
$ErrorActionPreference = 'Stop'
$suffix = [guid]::NewGuid().ToString('N').Substring(0, 12)
$databaseName = 'cancer-wave8c-pg-' + $suffix
$redisName = 'cancer-wave8c-redis-' + $suffix
$runnerName = 'cancer-wave8c-run-' + $suffix
if (-not $OutputDirectory) {
    $OutputDirectory = 'C:/Users/Douglas/.codex/visualizations/2026/11/04/01a1a637-570a-79a1-99ec-c68236471b0e/wave8c-' + $suffix
}
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$OutputDirectory = (Resolve-Path -LiteralPath $OutputDirectory).Path
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
$sourceMounts = @()
if ($UseWorkspaceSources) {
    foreach ($runtimePath in @('src', 'infra/db')) {
        $sourceMounts += @('-v', "${projectRoot}/${runtimePath}:/app/${runtimePath}:ro")
    }
}
$pytestSelection = @()
if ($PytestFilter) { $pytestSelection = @('-k', $PytestFilter) }
$started = @()
try {
    docker image inspect $Image postgres:16-alpine redis:7-alpine --format '{{.Id}}'
    if ($LASTEXITCODE -ne 0) { throw 'Required local test images unavailable.' }
    docker run -d --rm --name $databaseName --network none --tmpfs '/var/lib/postgresql/data:rw' -e POSTGRES_USER=fixture -e POSTGRES_PASSWORD=fixture-only -e POSTGRES_DB=operational_test_disposable postgres:16-alpine
    if ($LASTEXITCODE -ne 0) { throw 'Disposable PG startup failed.' }
    $started += $databaseName
    docker run -d --rm --name $redisName --network "container:$databaseName" --tmpfs /data redis:7-alpine redis-server --save '' --appendonly no
    if ($LASTEXITCODE -ne 0) { throw 'Disposable Redis startup failed.' }
    $started += $redisName
    $ready = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        docker exec $databaseName pg_isready -U fixture -d operational_test_disposable
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'Disposable PG not ready.' }
    docker run --rm --name $runnerName --network "container:$databaseName" --read-only --tmpfs /tmp -v "${projectRoot}/test/operational:/app/test/operational:ro" -v "${OutputDirectory}:/evidence:rw" @sourceMounts -w /app -e PYTHONPATH=/app -e PYTHONDONTWRITEBYTECODE=1 -e 'OPERATIONAL_DATABASE_URL=postgresql://fixture:fixture-only@127.0.0.1:5432/operational_test_disposable' -e 'OPERATIONAL_REDIS_URL=redis://127.0.0.1:6379/15' --entrypoint python $Image -m pytest -p no:cacheprovider --basetemp=/evidence/runtime --junitxml=/evidence/junit.xml @pytestSelection -v /app/test/operational/test_runtime.py 2>&1 | Tee-Object -FilePath (Join-Path $OutputDirectory 'execution.log')
    if ($LASTEXITCODE -ne 0) { throw 'Operational tests failed.' }
} finally {
    $cleanup = @()
    foreach ($containerName in @($runnerName) + $started) {
        docker container inspect $containerName *> $null
        if ($LASTEXITCODE -eq 0) { docker stop --time 5 $containerName | Out-Null }
        docker container inspect $containerName *> $null
        $cleanup += @{ container=$containerName; absent=($LASTEXITCODE -ne 0) }
    }
    Write-Output ('Operational resources cleaned: ' + $runnerName + ', ' + ($started -join ', '))
    @{ image=$Image; workspace_sources=[bool]$UseWorkspaceSources; pytest_filter=$PytestFilter;
       containers=@($runnerName) + $started; cleanup=$cleanup; ports=@(); volumes=@(); external_network=$false } | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'resources.json')
    Write-Output ('Evidence directory: ' + $OutputDirectory)
}
