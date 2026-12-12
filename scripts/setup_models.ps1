# setup_models.ps1
# Pulls the primary (qwen3:0.6b) and fallback (gemma3:270m) models in Ollama

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   J.A.R.V.I.S - Ollama Model Setup Protocol              " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

$primaryModel = "qwen3:0.6b"
$fallbackModel = "gemma3:270m"

Write-Host "`n[1/2] Checking & pulling primary model ($primaryModel)..." -ForegroundColor Yellow
ollama pull $primaryModel

Write-Host "`n[2/2] Checking & pulling fallback model ($fallbackModel)..." -ForegroundColor Yellow
ollama pull $fallbackModel

Write-Host "`nAll models are ready in Ollama:" -ForegroundColor Green
ollama list
