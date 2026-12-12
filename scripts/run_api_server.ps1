# run_api_server.ps1
# Runs the standalone FastAPI REST and Streaming Server for J.A.R.V.I.S

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$rootDir = Split-Path -Parent $scriptDir
Set-Location -Path $rootDir

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   Starting J.A.R.V.I.S Intelligence API Server           " -ForegroundColor Cyan
Write-Host "   Docs: http://127.0.0.1:8000/docs                       " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

python -m uvicorn backend.server:app --host 127.0.0.1 --port 8000 --reload
