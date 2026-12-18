$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

Write-Host "Running Alembic migrations and seeding synthetic demonstration dataset..."
Push-Location (Join-Path $Root "backend")
& $Python -m alembic upgrade head
& $Python -m app.seed
Pop-Location

Write-Host "Starting TOI FastAPI backend on http://127.0.0.1:8000 ..."
$BackendJob = Start-Process -FilePath $Python -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory (Join-Path $Root "backend") -PassThru

Write-Host "Starting TOI React frontend on http://localhost:5173 ..."
try {
    npm --prefix (Join-Path $Root "frontend") run dev
} finally {
    if ($BackendJob -and -not $BackendJob.HasExited) {
        Stop-Process -Id $BackendJob.Id -Force
    }
}
