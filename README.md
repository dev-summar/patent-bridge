# PatentBridge

PatentBridge is an AI-powered patent IP marketplace backend built with FastAPI, PostgreSQL + pgvector, and the Anthropic/OpenAI APIs.

## Deployment

See [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) for GitHub, Vercel frontend, Supabase, and backend deployment steps.

## Architecture overview

```
FastAPI (async)  ←→  PostgreSQL 16 + pgvector
                 ←→  In-process FastAPI background tasks
                 ←→  Anthropic Claude (patent summarisation, domain classification)
                 ←→  OpenAI text-embedding-3-large (semantic embeddings)
```

---

## Quick start

### Prerequisites

- Docker + Docker Compose
- Python 3.12+ (for local development without Docker)

### 1. Clone and configure

```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY, OPENAI_API_KEY, and ENCRYPTION_KEY
```

Generate a valid Fernet encryption key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. Start all services

```bash
docker compose up --build
```

The API will be available at `http://localhost:8000`.  
Interactive docs: `http://localhost:8000/docs`

### 3. Run database migrations

```bash
docker compose exec api alembic upgrade head
```

---

## Supabase (hosted PostgreSQL)

No data migration from another database is required — use a fresh Supabase project.

1. In **Supabase → SQL Editor**, run:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
```

2. Copy `.env.example` to `.env` and set your Supabase URLs (add `+asyncpg` / `+psycopg2` prefixes):

```env
DATABASE_URL=postgresql+asyncpg://postgres.hlrufxnpeuaeqbwuywvh:YOUR_PASSWORD@aws-1-ap-northeast-1.pooler.supabase.com:6543/postgres?pgbouncer=true
SYNC_DATABASE_URL=postgresql+psycopg2://postgres.hlrufxnpeuaeqbwuywvh:YOUR_PASSWORD@aws-1-ap-northeast-1.pooler.supabase.com:5432/postgres
```

3. Create tables once:

```bash
alembic upgrade head
```

4. Start the API:

```bash
uvicorn app.main:app --reload --port 8000
```

Re-register MIET accounts and re-import patents via the app or `scripts/setup-miet-pi360.py` (fresh DB).

---

## Local development (without Docker)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Start Postgres separately
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

---

## Environment variables

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Yes | Async PostgreSQL URL (`postgresql+asyncpg://...`) |
| `SYNC_DATABASE_URL` | Yes | Sync PostgreSQL URL for Alembic + background processing (`postgresql+psycopg2://...`) |
| `ANTHROPIC_API_KEY` | Yes | Anthropic API key for Claude |
| `OPENAI_API_KEY` | Yes | OpenAI API key for embeddings |
| `ENCRYPTION_KEY` | Yes | Fernet key for message encryption (generate with `Fernet.generate_key()`) |
| `APP_ENV` | No | `development` or `production` (default: `development`) |
| `APP_SECRET_KEY` | No | App secret — change for production |
| `DEBUG` | No | Enable SQLAlchemy query logging (default: `true`) |
| `ALLOWED_ORIGINS` | No | Comma-separated CORS origins |

---

## API endpoints

### Entities

#### Register entity
```bash
curl -s -X POST http://localhost:8000/api/v1/entities \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Acme Pharma Pvt Ltd",
    "contact_email": "bd@acmepharma.in",
    "org_type": "Startup",
    "entity_type": "Private",
    "domains": ["Pharma", "Biotech"],
    "intent": "sell"
  }' | jq .
```

#### Get public profile
```bash
curl -s http://localhost:8000/api/v1/entities/{entity_id}/profile | jq .
```

#### Verify entity
```bash
curl -s -X POST http://localhost:8000/api/v1/entities/{entity_id}/verify | jq .
```

---

### Patents

#### Ingest patent
```bash
curl -s -X POST http://localhost:8000/api/v1/patents/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "entity_id": "{entity_id}",
    "patent_no": "IN202241012345"
  }' | jq .
```

Available sample patent numbers:
- `IN202241012345` — Drug delivery nanoparticles (Pharma)
- `IN202141056789` — CRISPR gene editing (Biotech)
- `IN202041078901` — AI crop disease detection (Agritech)
- `IN202341023456` — Perovskite solar cells (Clean Energy)
- `IN201941034567` — Blockchain land registry (Software/IT)
- `IN202241045678` — Biopesticide formulation (Agritech)
- `IN202041089012` — 5G mmWave antenna (Electronics)
- `IN202141067890` — Solid-state battery (Clean Energy)
- `IN202341034567` — Point-of-care diagnostics (Pharma)
- `IN202041012345` — Legal NLP system (Software/IT)
- `IN201841056789` — Graphene composite (Materials)
- `IN202241067890` — Smart grid IoT (Clean Energy)
- `IN202041023456` — Probiotic microencapsulation (Pharma)
- `IN202141089012` — Agricultural robot navigation (Agritech)
- `IN201941089012` — GaN semiconductor process (Electronics)
- `IN202341056789` — mRNA vaccine platform (Pharma)
- `IN202041045678` — Green hydrogen electrolyser (Clean Energy)
- `IN202141012345` — Automotive vision inspection (Manufacturing)
- `IN201841089012` — Enzymatic API synthesis (Pharma)
- `IN202241034567` — Wearable glucose monitor (Pharma)

#### Get patent details
```bash
curl -s http://localhost:8000/api/v1/patents/{patent_id} | jq .
```

#### List entity patents
```bash
curl -s http://localhost:8000/api/v1/entities/{entity_id}/patents | jq .
```

#### Reprocess patent
```bash
curl -s -X POST http://localhost:8000/api/v1/patents/{patent_id}/reprocess | jq .
```

---

### Matches

#### Get top-10 matches for entity
```bash
curl -s http://localhost:8000/api/v1/entities/{entity_id}/matches | jq .
```

#### Perform match action (explore or pass)
```bash
curl -s -X POST http://localhost:8000/api/v1/matches/{match_id}/action \
  -H "Content-Type: application/json" \
  -d '{
    "entity_id": "{entity_id}",
    "action": "explore"
  }' | jq .
```

#### Get match details (with optional identity reveal)
```bash
curl -s "http://localhost:8000/api/v1/matches/{match_id}?entity_id={entity_id}" | jq .
```

---

### Deals

#### Record a closed deal
```bash
curl -s -X POST http://localhost:8000/api/v1/deals \
  -H "Content-Type: application/json" \
  -d '{
    "negotiation_id": "{negotiation_id}",
    "deal_type": "license",
    "consideration_inr": 5000000.00,
    "patent_ids": ["{patent_id}"],
    "notes": "Exclusive 5-year license for South Asian markets"
  }' | jq .
```

#### List entity deals
```bash
curl -s http://localhost:8000/api/v1/entities/{entity_id}/deals | jq .
```

---

## Matching algorithm

```
match_score = (
    0.40 × cosine_similarity(portfolio_embedding_A, portfolio_embedding_B)  [pgvector ANN]
  + 0.35 × domain_overlap_jaccard(domain_tags_A, domain_tags_B)
  + 0.15 × intent_alignment_score(A.intent, B.intent)
  + 0.10 × trl_compatibility(A.avg_trl, B.avg_trl)
)
```

**Intent alignment matrix:**

| A \ B | sell | buy | license | collaborate |
|---|---|---|---|---|
| sell | 0.2 | 1.0 | 0.7 | 0.2 |
| buy | 1.0 | 0.2 | 0.5 | 0.2 |
| license | 0.7 | 0.5 | 0.2 | 0.2 |
| collaborate | 0.2 | 0.2 | 0.2 | 1.0 |

---

## AI pipeline

### Summarisation (Claude claude-sonnet-4-6)
- System prompt cached with `cache_control: ephemeral` for token savings
- Two outputs per patent via tool use structured output:
  - `summary_short`: ≤35 words, plain English, starts with invention category
  - `summary_long`: ≤120 words, problem + approach + differentiators + industry fit

### Embeddings (OpenAI text-embedding-3-large)
- 1536-dimension vectors
- Input: `title + abstract + first_claim` truncated to 2000 chars
- Portfolio embedding: mean of all active patent embeddings

### Domain classification
- Hardcoded IPC taxonomy for 18 code prefixes
- Fallback to Claude structured output for unknown codes

### TRL inference
- Heuristic scoring based on grant date recency, claim language signals, and domain bias
- No LLM call required

---

## Project structure

```
patentbridge/
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── requirements.txt
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/001_initial_schema.py
└── app/
    ├── main.py          # FastAPI app, CORS, router registration
    ├── config.py        # Pydantic-settings configuration
    ├── database.py      # SQLAlchemy async engine + session factory
    ├── models/          # SQLAlchemy ORM models
    ├── schemas/         # Pydantic v2 request/response schemas
    ├── api/v1/          # Route handlers (entities, patents, matches, deals)
    ├── services/        # Business logic (AI pipeline, matching, classifier, IPO client)
    ├── workers/         # In-process background tasks
    └── utils/           # Encryption utilities
```
