# Starts Elsa on the made-up demo family, for the Telegram screenshots in the demo video.
# Run it from anywhere:
#
#   powershell -ExecutionPolicy Bypass -File demo-video\start-telegram-demo.ps1
#   ... -Fresh   makes the demo data again. This also deletes the bot token and the API key
#                saved in this demo (they live in demo-video\telegram-demo\secrets.json).
#
# Then open http://localhost:8000 and stop it with Ctrl+C.
# The demo data goes in demo-video\telegram-demo, which git ignores. Never commit it.
param([switch]$Fresh)

$repo = Split-Path $PSScriptRoot -Parent
$backend = Join-Path $repo "backend"
$py = Join-Path $backend ".venv\Scripts\python.exe"
$data = Join-Path $PSScriptRoot "telegram-demo"

if (-not (Test-Path $py)) {
    Write-Host "No Python environment yet. Once, in the repo's backend folder:"
    Write-Host "  python -m venv .venv"
    Write-Host "  .venv\Scripts\pip install -r requirements.txt"
    exit 1
}
if (-not (Test-Path (Join-Path $repo "frontend-dist\index.html"))) {
    Write-Host "The web app isn't built yet. Once, in the repo's frontend folder:"
    Write-Host "  npm ci; npm run build; Copy-Item -Recurse dist ..\frontend-dist"
    exit 1
}

Set-Location $backend
if ($Fresh -and (Test-Path $data)) { & $py scripts/demo_data.py $data --remove }
if (-not (Test-Path $data)) { & $py scripts/demo_data.py $data }

$env:APP_DATA_DIR = $data
$env:NEEDLE_ENABLED = "0"   # Needle runs on the Pi only; the cloud model reads the sentences here
$env:SPEECH_ENABLED = "0"
& $py -m uvicorn app.main:app --port 8000
