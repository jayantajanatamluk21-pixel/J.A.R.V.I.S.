# run_jarvis.ps1
# Launches the full J.A.R.V.I.S Desktop application (PyQt5 HUD + Ollama Engine)

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$rootDir = Split-Path -Parent $scriptDir
Set-Location -Path $rootDir

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   Starting J.A.R.V.I.S (PyQt5 HUD + Local Ollama Engine) " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

$venvPython = Join-Path $rootDir ".venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    & $venvPython Main.py
} else {
    python Main.py
}
