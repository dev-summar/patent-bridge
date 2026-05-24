# PatentBridge Deployment Guide

This guide assumes:

- The frontend is deployed on Vercel from the `frontend/` directory.
- The backend is deployed separately by the team from this repository.
- PostgreSQL is hosted on Supabase with `pgvector` enabled.

## 1. Push Source To GitHub

Repository:

```text
https://github.com/dev-summar/patent-bridge
```

Recommended branch: `main`.

## 2. Supabase Database

Create a Supabase project and enable the required extensions in the SQL editor:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
```

Use:

- Pooler URL on port `6543` for `DATABASE_URL`
- Direct URL on port `5432` for `SYNC_DATABASE_URL` and Alembic migrations

The app also supports `SUPABASE_DB_PASSWORD`, which replaces `YOUR_PASSWORD` inside the default URLs.

## 3. Backend Deployment

Use Python 3.12+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

For production, run behind a process manager such as `systemd`, Gunicorn/Uvicorn workers, or the hosting platform's native process runner.

Required backend environment variables:

```env
DATABASE_URL=postgresql+asyncpg://...
SYNC_DATABASE_URL=postgresql+psycopg2://...
SUPABASE_DB_PASSWORD=
ENCRYPTION_KEY=
APP_SECRET_KEY=
APP_ENV=production
DEBUG=false
ALLOWED_ORIGINS=https://your-vercel-app.vercel.app,http://localhost:8000
```

AI and patent sync variables:

```env
MIET_GATEWAY_URL=https://ai-services.mietjmu.in/gateway/llm/chat
MIET_GATEWAY_TOKEN=
MIET_LLM_MODEL=qwen3:latest
PI360_PATENT_API_URL=
MIET_UNIVERSITY_EMAIL=
MIET_UNIVERSITY_PASSWORD=
```

Health check:

```bash
curl https://your-backend-domain.com/health
```

## 4. Frontend Deployment On Vercel

In Vercel:

1. Import `https://github.com/dev-summar/patent-bridge`.
2. Set the project root directory to `frontend`.
3. Use static deployment settings:
   - Build command: leave empty
   - Output directory: `.`
4. After backend deployment, set the API origin in `frontend/assets/config.js`:

```js
window.PATENTBRIDGE_API_BASE = "https://your-backend-domain.com";
```

Leave it as an empty string for local development where FastAPI serves both `/` and `/api/v1`.

## 5. Local Development

```bash
cp .env.example .env
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open:

```text
http://127.0.0.1:8000
```

## 6. Production Checklist

- Generate a strong Fernet `ENCRYPTION_KEY`.
- Change `APP_SECRET_KEY`.
- Set `DEBUG=false`.
- Add the Vercel URL to `ALLOWED_ORIGINS`.
- Run `alembic upgrade head` before opening the app to users.
- Confirm `/health` returns `{"status":"ok"}`.
- Confirm frontend login/register calls reach `/api/v1`.
