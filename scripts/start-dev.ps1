$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$serverDir = Join-Path $repositoryRoot "server"
$clientDir = Join-Path $repositoryRoot "client"
$python = Join-Path $serverDir ".venv\Scripts\python.exe"
$logDir = Join-Path $repositoryRoot ".local\tmp\dev"
New-Item -ItemType Directory -Path $logDir -Force | Out-Null

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
  throw "Python virtual environment not found. Run the setup steps in README.md first."
}

$listeningPorts = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty LocalPort)
if ($listeningPorts -notcontains 8000) {
  Start-Process -FilePath $python -ArgumentList @("-m", "uvicorn", "src.main:app", "--reload", "--reload-dir", "src", "--port", "8000") -WorkingDirectory $serverDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir "backend.log") -RedirectStandardError (Join-Path $logDir "backend-error.log")
}
if ($listeningPorts -notcontains 3000) {
  Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev", "--", "--strictPort") -WorkingDirectory $clientDir -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir "frontend.log") -RedirectStandardError (Join-Path $logDir "frontend-error.log")
}

Write-Host "Darkline development services started:"
Write-Host "  Frontend: http://localhost:3000"
Write-Host "  Backend:  http://localhost:8000"
