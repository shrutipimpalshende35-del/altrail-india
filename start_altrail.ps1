param([switch]$NoBrowser, [switch]$Synthetic)

$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
$logDirectory = Join-Path $project '.venv'
$env:ALTRAIL_BACKEND_URL = 'http://127.0.0.1:8081'
$env:ALTRAIL_FRONTEND_PORT = '8080'
$env:ALTRAIL_TIMETABLE_MODE = if ($Synthetic) { 'synthetic' } else { 'imported' }
if (Test-Path Env:SSLKEYLOGFILE) { $env:SSLKEYLOGFILE = $null }

function Test-AltrailPort {
    param([int]$Port)
    $socket = [System.Net.Sockets.TcpClient]::new()
    try {
        $connection = $socket.ConnectAsync('127.0.0.1', $Port)
        return ($connection.Wait(400) -and $socket.Connected)
    } catch {
        return $false
    } finally {
        $socket.Dispose()
    }
}

function Test-AltrailHealth {
    param([string]$Url, [string]$Marker, [string]$Mode)
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
        if ($response.StatusCode -ne 200 -or -not $response.Content.Contains($Marker)) { return $false }
        if ($Mode) {
            $payload = $response.Content | ConvertFrom-Json
            return $payload.service -eq $Marker -and $payload.dataset_mode -eq $Mode
        }
        return $true
    } catch {
        return $false
    }
}

function Start-AltrailService {
    param([string]$Name, [int]$Port, [string]$Url, [string]$Marker, [string[]]$Arguments)
    if (Test-AltrailPort $Port) {
        if (Test-AltrailHealth $Url $Marker $env:ALTRAIL_TIMETABLE_MODE) {
            Write-Host "$Name is already healthy on port $Port."
            return
        }
        throw "Port $Port is in use by a different mode or unresponsive service. See STARTUP_GUIDE.md before switching."
    }
    $stdout = Join-Path $logDirectory "altrail-$Name.out.log"
    $stderr = Join-Path $logDirectory "altrail-$Name.err.log"
    $server = Start-Process -FilePath $python -ArgumentList $Arguments -WorkingDirectory $project `
        -WindowStyle Hidden -PassThru -RedirectStandardOutput $stdout -RedirectStandardError $stderr
    for ($attempt = 0; $attempt -lt 24; $attempt++) {
        $server.Refresh()
        if ($server.HasExited) { break }
        if ((Test-AltrailPort $Port) -and (Test-AltrailHealth $Url $Marker $env:ALTRAIL_TIMETABLE_MODE)) {
            Write-Host "$Name is healthy at $Url (launcher process ID $($server.Id))."
            return
        }
        Start-Sleep -Milliseconds 500
    }
    throw "$Name failed to start. Check $stderr for details. No existing process was stopped."
}

try {
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw "The .venv Python interpreter is missing at $python."
    }
    Set-Location -LiteralPath $project
    & $python -c "import sys; assert sys.prefix != sys.base_prefix; import nicegui, fastapi, httpx2"
    if ($LASTEXITCODE -ne 0) { throw 'The project virtual environment failed its import check.' }
    & $python -m database.seed
    if ($LASTEXITCODE -ne 0) { throw 'Database initialization or seeding failed.' }
    $backendArguments = @('-m', 'uvicorn', 'backend.api:app', '--host', '127.0.0.1', '--port', '8081')
    if (-not $Synthetic) {
        if (-not (Test-Path -LiteralPath (Join-Path $project 'data\railway_timetable_nationwide.db') -PathType Leaf)) {
            & $python -m database.railway_import
            if ($LASTEXITCODE -ne 0) { throw 'Timetable import failed. See REAL_DATASET_GUIDE.md.' }
        }
        $backendArguments = @('-m', 'uvicorn', 'backend.api:imported_app', '--factory', '--host', '127.0.0.1', '--port', '8081')
    }
    Start-AltrailService -Name backend -Port 8081 -Url 'http://127.0.0.1:8081/health' `
        -Marker 'altrail-india-backend' -Arguments $backendArguments
    Start-AltrailService -Name frontend -Port 8080 -Url 'http://127.0.0.1:8080/health' `
        -Marker 'altrail-india-frontend' -Arguments @('app.py')
    if (-not (Test-AltrailHealth 'http://127.0.0.1:8080/' 'Intelligence Behind Every Journey.')) {
        throw 'The frontend process is running, but the dashboard page did not load.'
    }
    if (-not $NoBrowser) {
        $edge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
        if (Test-Path -LiteralPath $edge) {
            Start-Process -FilePath $edge -ArgumentList 'http://127.0.0.1:8080/' -WindowStyle Normal
        } else {
            Start-Process 'http://127.0.0.1:8080/'
        }
    }
    exit 0
} catch {
    Write-Host "ALTRAIL INDIA startup failed. $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
