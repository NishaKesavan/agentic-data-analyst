# Agentic Data Analyst

AI-powered data analyst that accepts CSV/Excel files, cleans and explores data, runs statistical analysis, generates visualizations, and produces downloadable reports.

## Stack

| Layer | Tech |
| --- | --- |
| Frontend | React, Vite, TypeScript, Tailwind CSS |
| Backend | FastAPI, Uvicorn |
| AI | LangGraph, LangChain, OpenAI / Anthropic |
| Data | Pandas, NumPy, SciPy, scikit-learn, Plotly |
| Storage | SQLite (dev) / PostgreSQL (Docker & Railway) |
| Observability | LangSmith |
| Deploy | Docker Compose, Railway (HTTPS) |

## Project layout

```text
agentic-data-analyst/
├── frontend/          # React + Vite + Tailwind (+ multi-stage Dockerfile)
├── backend/           # FastAPI (+ multi-stage Dockerfile)
│   └── app/
├── docker-compose.yml
├── .env.example
├── DEPLOY.md          # Railway walkthrough
└── README.md
```

## Local development (without Docker)

### 1. Python environment (repo root)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
```

### 2. Backend

```powershell
cd backend
uvicorn app.main:app --reload --reload-dir app --port 8000
```

> Important: use `--reload-dir app` so writes under `data/figures` do not restart the API mid-run.

- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/health

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

- App: http://localhost:5173

## Phase 15 — Docker

Multi-stage images for backend and frontend, plus Compose with PostgreSQL.

```powershell
Copy-Item .env.example .env
# Add OPENAI_API_KEY (or ANTHROPIC_API_KEY) to .env
docker compose up --build
```

| Service | URL |
| --- | --- |
| Frontend | http://localhost |
| Backend | http://localhost:8000 |
| Health (via proxy) | http://localhost/api/health |
| Postgres | localhost:5432 |

Environment variables are documented in `.env.example` and `backend/.env.example`.

## Phase 16 — Railway

See **[DEPLOY.md](./DEPLOY.md)** for:

- PostgreSQL plugin + `DATABASE_URL`
- Backend / frontend services and env vars
- HTTPS (automatic on Railway domains)
- Private networking for the frontend → backend `/api` proxy

## Environment

| File | Purpose |
| --- | --- |
| `.env.example` | Docker Compose / root variables |
| `backend/.env.example` | Backend settings & LLM keys |
| `frontend/.env.example` | `VITE_API_BASE_URL` for Vite-only local/dev |

## Phase status

- **Phases 1–14** — Upload through React UI: complete
- **Phase 15** — Docker multi-stage + Compose + Postgres: complete
- **Phase 16** — Railway deploy guide (Postgres, env vars, HTTPS): complete
