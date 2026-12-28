# Starts Immutal for the demo and opens it in the browser. Double-click "Start demo.bat".
# It never seals: that is the button on the demo control page.
param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$started = @()

function Test-PortUsed([int]$Port) {
    [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
}
function Wait-Page([string]$Url, $Process) {
    for ($i = 0; $i -lt 60; $i++) {
        if ($Process.HasExited) { return $false }
        try { Invoke-WebRequest $Url -UseBasicParsing -TimeoutSec 5 | Out-Null; return $true } catch { Start-Sleep 1 }
    }
    return $false
}

try {
    $python = @("$root\.venv\Scripts\python.exe", "$root\venv\Scripts\python.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $python) { throw 'No Python environment (.venv or venv) in this folder. See README.md.' }
    if (-not (Test-Path "$root\.env")) { throw 'There is no .env file in this folder. See README.md.' }
    if (Test-PortUsed 8000) { throw 'Port 8000 is in use. Immutal may be running already: close its window, then try again.' }
    $port = 3000, 3001, 3002 | Where-Object { -not (Test-PortUsed $_) } | Select-Object -First 1
    if (-not $port) { throw 'Ports 3000 to 3002 are all in use. Close another web project, then try again.' }

    Write-Host 'Starting Immutal. This takes about a minute.'
    # For these programs only: nothing is written to .env.
    $env:CSRF_TRUSTED_ORIGINS = "http://localhost:$port"
    $env:DJANGO_API_URL = 'http://127.0.0.1:8000'

    Write-Host '  1 of 3  Database'
    & $python "$root\manage.py" migrate --verbosity 0
    if ($LASTEXITCODE) { throw 'The database could not be prepared.' }

    Write-Host '  2 of 3  Web app'
    Push-Location "$root\frontend"
    try {
        if (-not (Test-Path node_modules)) { & npm.cmd ci --no-audit --no-fund; if ($LASTEXITCODE) { throw 'npm ci failed.' } }
        & npm.cmd run build | Out-File "$env:TEMP\immutal-build.log"
        if ($LASTEXITCODE) { throw "The web app could not be built. See $env:TEMP\immutal-build.log" }
    } finally { Pop-Location }

    Write-Host '  3 of 3  Servers'
    $backend = Start-Process $python -ArgumentList 'manage.py', 'runserver', '127.0.0.1:8000', '--noreload' -WorkingDirectory $root -WindowStyle Minimized -PassThru
    $started += $backend
    $frontend = Start-Process node -ArgumentList 'node_modules/next/dist/bin/next', 'start', '-p', $port -WorkingDirectory "$root\frontend" -WindowStyle Minimized -PassThru
    $started += $frontend
    if (-not (Wait-Page 'http://127.0.0.1:8000/api/health/' $backend)) { throw 'The backend did not start.' }
    if (-not (Wait-Page "http://localhost:$port/login" $frontend)) { throw 'The web app did not start.' }

    # 127.0.0.1 for the demo page and localhost for the app, so that their logins stay separate.
    if (-not $NoBrowser) {
        Start-Process "http://localhost:$port"
        Start-Process 'http://127.0.0.1:8000/demo/'
    }
    Write-Host ''
    Write-Host 'Immutal is running.' -ForegroundColor Green
    Write-Host "  Web app:       http://localhost:$port"
    Write-Host '  Demo control:  http://127.0.0.1:8000/demo/  (admin login)'
    Write-Host ''
    Read-Host 'Keep this window open. Press Enter to stop Immutal' | Out-Null
} catch {
    Write-Host "Could not start: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
} finally {
    foreach ($process in $started) { if (-not $process.HasExited) { taskkill /T /F /PID $process.Id | Out-Null } }
}
