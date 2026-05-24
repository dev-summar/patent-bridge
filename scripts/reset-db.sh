#!/usr/bin/env bash
# Wipe PatentBridge Postgres + Redis volumes and re-run migrations.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> Stopping containers and removing DB/Redis volumes..."
docker compose down -v

echo "==> Starting stack..."
docker compose up --build -d

echo "==> Waiting for Postgres..."
for i in $(seq 1 45); do
  if docker compose exec -T postgres pg_isready -U patentbridge -d patentbridge >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

echo "==> Running migrations..."
docker compose exec api alembic upgrade head

echo ""
echo "Database reset complete."
echo "  Open http://localhost:8000 — use Register or Run pharma portfolio demo."
