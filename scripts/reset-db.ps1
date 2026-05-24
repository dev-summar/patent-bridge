# Wipe PatentBridge Postgres + Redis volumes and re-run migrations.
# From patentbridge folder: .\scripts\reset-db.ps1

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root

Write-Host "==> Stopping containers and removing DB/Redis volumes..." -ForegroundColor Cyan
docker compose down -v

Write-Host "==> Starting stack..." -ForegroundColor Cyan
docker compose up --build -d

Write-Host "==> Waiting for Postgres..." -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 45; $i++) {
    docker compose exec -T postgres pg_isready -U patentbridge -d patentbridge 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $ready = $true
        break
    }
    Start-Sleep -Seconds 2
}
if (-not $ready) {
    Write-Host "Postgres did not become ready. Check: docker compose logs postgres" -ForegroundColor Red
    exit 1
}

Write-Host "==> Running migrations..." -ForegroundColor Cyan
docker compose exec api alembic upgrade head

Write-Host ""
Write-Host "Database reset complete." -ForegroundColor Green
Write-Host "  Open http://localhost:8000 - log out, then register or run the pharma demo."
Write-Host ""
