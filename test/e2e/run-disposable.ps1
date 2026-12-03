param([string]$AppImage = 'cancer-wave7a-final:20261104-a', [string]$Subnet = '10.254.78.0/28')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$fixture = (Resolve-Path $PSScriptRoot).Path
$run = 'cancer-wave8b-' + [guid]::NewGuid().ToString('N').Substring(0,12)
$output = Join-Path $fixture ('results/' + $run)
New-Item -ItemType Directory -Path $output -Force | Out-Null
$clock = [Diagnostics.Stopwatch]::StartNew()
$owned = [Collections.Generic.List[string]]::new()
$network_created = $false
$report = [ordered]@{ run=$run; started_utc=[DateTime]::UtcNow.ToString('o'); image=$AppImage; commands=@(); result='FAIL'; provider_real='NOT RUN: no explicitly supplied test runtime/credentials; local HTTP stub only'; resources=@(); cleanup=@() }
function Invoke-Docker([string[]]$DockerArgs) {
    $report.commands += ,$DockerArgs
    $lines = & docker @DockerArgs 2>&1
    $code = $LASTEXITCODE
    $lines | Out-File -FilePath (Join-Path $output 'docker.log') -Append -Encoding utf8
    if ($code -ne 0) { throw "Docker failed ($code): $($DockerArgs[0]) $($DockerArgs[1])`n$lines" }
    return $lines
}
function Start-Owned([string]$Name, [string[]]$Extra) {
    $owned.Add($Name)
    Invoke-Docker (@('run','--detach','--name',$Name,'--network',$run,'--read-only','--tmpfs','/tmp:rw,size=768m','--label',"cancer.wave8b=$run") + $Extra) | Out-Null
}
$environment = @('-e',"DATABASE_URL=postgresql://fixture:fixture-only@postgres:5432/e2e_$($run.Replace('-','_'))", '-e','REDIS_URL=redis://redis:6379/0','-e','CELERY_BROKER_URL=redis://redis:6379/0', '-e','ADMIN_LOGIN=fixture-admin','-e','ADMIN_PASSWORD=fixture-admin-only','-e','TOKEN_PEPPER=fixture-pepper-only','-e','TEXTUAL_REPORT_DRIVER=ollama','-e','OLLAMA_BASE_URL=http://source:4500','-e','OLLAMA_MODEL=local-stub-v1','-e','PYTHONPATH=/app:/e2e','-e','OMP_NUM_THREADS=1','-e','MKL_NUM_THREADS=1','-e','WORKER_RETRY_BASE_SECONDS=1','-e','WORKER_RETRY_MAX_SECONDS=2','-e','WORKER_HEARTBEAT_INTERVAL_SECONDS=5','-e','WORKER_HEARTBEAT_TTL_SECONDS=60')
$mount = @('--mount',"type=bind,src=$fixture,dst=/e2e,readonly")
try {
    $report.images = Invoke-Docker @('image','inspect',$AppImage,'postgres:16-alpine','redis:7-alpine','--format','{{.Id}}')
    Invoke-Docker @('network','create','--internal','--subnet',$Subnet,'--label',"cancer.wave8b=$run",$run) | Out-Null
    $network_created = $true
    Start-Owned "$run-postgres" @('--network-alias','postgres','--tmpfs','/var/run/postgresql:rw,size=16m','--tmpfs','/var/lib/postgresql/data:rw,size=256m','-e','POSTGRES_USER=fixture','-e','POSTGRES_PASSWORD=fixture-only','-e',"POSTGRES_DB=e2e_$($run.Replace('-','_'))",'postgres:16-alpine')
    Start-Owned "$run-redis" @('--network-alias','redis','--tmpfs','/data:rw,size=32m','redis:7-alpine','redis-server','--save','','--appendonly','no')
    Start-Owned "$run-source" (@('--network-alias','source') + $mount + @('-e','PYTHONPATH=/app:/e2e','--entrypoint','python',$AppImage,'/e2e/synthetic_source.py'))
    $ready = $false
    for ($i=0; $i -lt 60; $i++) {
        & docker exec "$run-postgres" pg_isready -U fixture *> $null
        if ($LASTEXITCODE -eq 0) { $ready=$true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'Owned PostgreSQL did not become ready' }
    $init = "$run-init"
    $owned.Add($init)
    Invoke-Docker (@('run','--name',$init,'--network',$run,'--read-only','--tmpfs','/tmp:rw,size=64m') + $environment + @('--entrypoint','alembic',$AppImage,'-c','infra/db/alembic.ini','upgrade','head')) | Out-Null
    Start-Owned "$run-api" (@('--network-alias','api') + $environment + @('--entrypoint','uvicorn',$AppImage,'src.entrypoints.api:app','--host','0.0.0.0','--port','8000','--no-access-log'))
    $paths='["/app/src/resources/models/binario-v1.json","/tmp/e2e-models/synthetic-multi-v1.json","/tmp/e2e-models/synthetic-flat-v1.json"]'
    Start-Owned "$run-worker" ($environment + $mount + @('-e',"MODEL_CONFIG_PATHS_JSON=$paths",'--entrypoint','sh',$AppImage,'-ec','python /e2e/prepare_models.py && exec celery -A src.entrypoints.worker.celery_app worker --pool=solo --concurrency=1 --loglevel=warning --without-gossip --without-mingle --without-heartbeat'))
    $runner = "$run-tests"
    $owned.Add($runner)
    $report.commands += ,(@('run','--name',$runner,'--network',$run,'--read-only','--tmpfs','/tmp:rw,size=128m','--mount',"type=bind,src=$output,dst=/results") + $environment + $mount + @('-e','RUN_WAVE8_E2E=1','-e','E2E_ARTIFACT_DIR=/results','--entrypoint','python',$AppImage,'-m','pytest','-p','no:cacheprovider','--basetemp=/tmp/e2e-pytest','-ra','-q','-s','--junitxml=/results/junit.xml','/e2e/test_full_pipeline.py'))
    & docker @($report.commands[-1]) 2>&1 | Tee-Object -FilePath (Join-Path $output 'pytest.log')
    $test_code = $LASTEXITCODE
    $report.test_exit_code=$test_code
    if (-not (Test-Path -LiteralPath (Join-Path $output 'junit.xml'))) { throw 'E2E JUnit artifact missing' }
    $report.runtime = Invoke-Docker @('exec',"$run-api",'python','-c','import sys, importlib.metadata as m, json; print(json.dumps({"python":sys.version,"packages":{p:m.version(p) for p in ["torch","torchvision","fastapi","celery","redis","psycopg2-binary","reportlab","pytest"]}}))')
    $report.synthetic_model_hashes = Invoke-Docker @('exec',"$run-worker",'cat','/tmp/e2e-models/manifest.json')
    $report.resources = Invoke-Docker (@('inspect') + $owned.ToArray() + @('--format','{{json .}}'))
    if ($test_code -ne 0) { throw "E2E pytest failed: $test_code" }
    $report.result='PASS'
} finally {
    foreach ($name in $owned) {
        & docker logs $name 2>&1 | Out-File -LiteralPath (Join-Path $output "$name.log") -Encoding utf8
        & docker rm -f $name 2>&1 | Out-File -LiteralPath (Join-Path $output 'cleanup.log') -Append -Encoding utf8
        $report.cleanup += @{resource=$name;removed=($LASTEXITCODE -eq 0)}
    }
    if ($network_created) {
        & docker network rm $run 2>&1 | Out-File -LiteralPath (Join-Path $output 'cleanup.log') -Append -Encoding utf8
        $report.cleanup += @{resource=$run;removed=($LASTEXITCODE -eq 0)}
    }
    $report.elapsed_seconds=$clock.Elapsed.TotalSeconds
    $report.finished_utc=[DateTime]::UtcNow.ToString('o')
    $report | ConvertTo-Json -Depth 30 | Set-Content -LiteralPath (Join-Path $output 'execution-report.json') -Encoding utf8
    Get-ChildItem -LiteralPath $fixture -File | Get-FileHash -Algorithm SHA256 | Select-Object Path,Hash | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $output 'hashes-after.json') -Encoding utf8
    Write-Output "Report: $output"
}
