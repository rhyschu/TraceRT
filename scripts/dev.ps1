param([ValidateSet('start','stop','status')][string]$Action = 'start')
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$runtimeDir = Join-Path $projectRoot 'data'
$pidFile = Join-Path $runtimeDir 'dev-processes.json'

if ($Action -ne 'start') {
    if (!(Test-Path -LiteralPath $pidFile)) { Write-Output 'No recorded development services.'; exit }
    $records = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json
    foreach ($record in $records) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId = $($record.id)"
        $belongsToProject = $process -and $process.CommandLine -and $process.CommandLine.Contains($projectRoot)
        if ($Action -eq 'stop' -and $belongsToProject) {
            $result = Invoke-CimMethod -InputObject $process -MethodName Terminate
            if ($result.ReturnValue -ne 0) { throw "Could not stop $($record.name): $($result.ReturnValue)" }
            Write-Output "$($record.name) stopped."
        }
        elseif ($Action -eq 'status') { Write-Output "$($record.name): $([bool]$belongsToProject)" }
    }
    if ($Action -eq 'stop') { Remove-Item -LiteralPath $pidFile }
    exit
}

if (Test-Path -LiteralPath $pidFile) { throw 'Development services are already recorded. Run status or stop first.' }
New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $pythonPath)) { $pythonPath = Join-Path (Split-Path $projectRoot -Parent) 'Discovify\.venv\Scripts\python.exe' }
if (!(Test-Path -LiteralPath $pythonPath)) { throw 'Create .venv and install backend/requirements.txt first.' }
$nodePath = (Get-Command node.exe).Source
$vitePath = Join-Path $projectRoot 'frontend\node_modules\vite\bin\vite.js'
if (!(Test-Path -LiteralPath $vitePath)) { throw 'Install frontend dependencies first: cd frontend; npm install' }
$envFile = Join-Path $projectRoot '.env.local'
if (Test-Path -LiteralPath $envFile) {
    foreach ($line in Get-Content -LiteralPath $envFile) {
        if ($line -match '^\s*(TRACERT_[A-Z_]+|MODEL_PROVIDER|DEEPSEEK_[A-Z_]+|OPENAI_[A-Z_]+)\s*=\s*(.*?)\s*$') {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim('"').Trim("'"), 'Process')
        }
    }
}
$apiProcess = Start-Process -FilePath $pythonPath -ArgumentList @('-m','uvicorn','app.main:app','--app-dir',"`"$(Join-Path $projectRoot 'backend')`"",'--host','127.0.0.1','--port','8018') -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeDir 'api.log') -RedirectStandardError (Join-Path $runtimeDir 'api-error.log')
try {
    $webProcess = Start-Process -FilePath $nodePath -ArgumentList @("`"$vitePath`"",'--host','127.0.0.1') -WorkingDirectory (Join-Path $projectRoot 'frontend') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimeDir 'web.log') -RedirectStandardError (Join-Path $runtimeDir 'web-error.log')
} catch { Stop-Process -Id $apiProcess.Id; throw }
@(@{name='API';id=$apiProcess.Id},@{name='Web';id=$webProcess.Id}) | ConvertTo-Json | Set-Content -LiteralPath $pidFile
$ready = $false
for ($attempt = 0; $attempt -lt 20; $attempt++) {
    try {
        $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8018/api/health' -TimeoutSec 2
        $page = Invoke-WebRequest -Uri 'http://127.0.0.1:5178' -TimeoutSec 2
        if ($health.status -eq 'ok' -and $page.StatusCode -eq 200) { $ready = $true; break }
    } catch { Start-Sleep -Milliseconds 500 }
}
if (!$ready) { throw 'Services did not become ready. Check data/api-error.log and data/web-error.log; run stop before retrying.' }
Write-Output 'TraceRT: http://127.0.0.1:5178'
Write-Output 'API docs: http://127.0.0.1:8018/docs'
Write-Output 'Stop: .\scripts\dev.ps1 stop'
