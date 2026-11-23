param(
    [string]$Image = 'osa-proxy:ingress-digest-v32',
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$testRoot = $PSScriptRoot
$runId = [guid]::NewGuid().ToString('N').Substring(0, 12)
$postgres = "osa-durability-pg-$runId"
$writer = "osa-durability-writer-$runId"
$volume = "osa-durability-spool-$runId"
if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $testRoot "durability-runs/$runId"
}
$evidence = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Force -Path $evidence | Out-Null

function Invoke-Docker {
    param([string[]]$Arguments)
    $output = & docker @Arguments 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "docker $($Arguments[0]) failed: $($output -join [Environment]::NewLine)"
    }
    $output
}

$common = @(
    '-e', 'PYTHONPATH=/app', '--network', "container:$postgres",
    '--mount', "type=volume,source=$volume,target=/var/lib/osa-spool",
    '--mount', "type=bind,source=$testRoot,target=/tests,readonly",
    '--mount', "type=bind,source=$evidence,target=/evidence",
    '--entrypoint', 'python'
)
$created = $false
$paused = $false
try {
    Invoke-Docker @('image', 'inspect', $Image, '--format', '{{.Id}}') | Out-Null
    Invoke-Docker @('run', '-d', '--name', $postgres, '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', 'postgres:17-alpine') | Out-Null
    $created = $true
    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        & docker exec $postgres pg_isready -U postgres *> $null
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Milliseconds 250
    }
    if (-not $ready) { throw 'Disposable PostgreSQL did not become ready' }
    Invoke-Docker (@('run', '--rm') + $common + @($Image, '/tests/durability-check.py', 'init')) | Out-Null
    Invoke-Docker (@('run', '--rm') + $common + @($Image, '/tests/schema-readiness.py'))
    Invoke-Docker @('pause', $postgres) | Out-Null
    $paused = $true
    Invoke-Docker (@('run', '-d', '--name', $writer) + $common + @($Image, '/tests/durability-check.py', 'outage')) | Out-Null
    $ready = $false
    for ($attempt = 0; $attempt -lt 120; $attempt++) {
        $logs = Invoke-Docker @('logs', $writer)
        if (($logs -join "`n") -match 'OUTAGE_READY') { $ready = $true; break }
        $running = Invoke-Docker @('inspect', $writer, '--format', '{{.State.Running}}')
        if ($running -ne 'true') { throw "Writer exited early: $logs" }
        Start-Sleep -Milliseconds 250
    }
    if (-not $ready) { throw 'Writer did not confirm durable admission during outage' }
    Invoke-Docker @('kill', $writer) | Out-Null
    Invoke-Docker @('unpause', $postgres) | Out-Null
    $paused = $false
    Invoke-Docker (@('run', '--rm') + $common + @($Image, '/tests/durability-check.py', 'recover'))
    Invoke-Docker (@('run', '--rm') + $common + @($Image, '/tests/durable-http.py'))
    Invoke-Docker (@('run', '--rm') + $common + @($Image, '/tests/log-shutdown.py'))
    $result = Get-Content -LiteralPath (Join-Path $evidence 'result.json') -Raw | ConvertFrom-Json
    if ($result.missing -ne 0 -or $result.duplicates -ne 0) { throw 'Recovery reconciliation failed' }
    Write-Output "PASS: evidence saved in $evidence"
} finally {
    if ($paused) { & docker unpause $postgres *> $null }
    & docker rm -f -v $writer *> $null
    if ($created) { & docker rm -f -v $postgres *> $null }
    & docker volume rm $volume *> $null
}
