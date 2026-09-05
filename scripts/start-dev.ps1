$ErrorActionPreference = "Stop"

$repositoryRoot = Split-Path -Parent $PSScriptRoot
$serverDir = Join-Path $repositoryRoot "server"
$clientDir = Join-Path $repositoryRoot "client"
$python = Join-Path $serverDir ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
  throw "Python virtual environment not found. Run the setup steps in README.md first."
}

Start-Process -FilePath $python -ArgumentList @("-m", "uvicorn", "src.main:app", "--reload", "--port", "8000") -WorkingDirectory $serverDir
Start-Process -FilePath "npm.cmd" -ArgumentList @("run", "dev") -WorkingDirectory $clientDir

Write-Host "Darkline development services started:"
Write-Host "  Frontend: http://localhost:3000"
Write-Host "  Backend:  http://localhost:8000"
