# Agentic Data Analyst

An AI-assisted analytics workspace that turns CSV or Excel uploads into cleaned data, statistical findings, Plotly charts, and a downloadable report — orchestrated by a LangGraph multi-agent pipeline.

Upload a dataset, run analysis, review insights in the UI, and export a single HTML or PDF report with embedded visualizations.

## Features

- **File ingest** — CSV and Excel upload with profiling (types, missingness, duplicates)
- **Cleaning** — Automated prep steps with a change log and cleaned artifact
- **Exploratory analysis** — Numeric and categorical summaries, correlations, mutual information
- **Outcome-aware charts** — Prefers decision questions (e.g. rate by segment, revenue by dimension); skips identifiers and high-cardinality noise
- **Anomaly detection** — IQR-based outlier reports on measure columns
- **Insights & recommendations** — Plain-language takeaways with evidence and suggested actions
- **Unified report export** — HTML and PDF with charts embedded (not separate plot downloads)
- **Supervisor agent** — Plans focus (outcome vs measure) and which stages to run
- **Observability** — Optional LangSmith tracing for the full pipeline and LLM calls
- **Deployable stack** — Docker Compose (API, UI, PostgreSQL) and Railway-ready config

## Architecture

```text
Browser (React)
    │
    ▼
Frontend (Vite + nginx)  ──proxy /api──►  Backend (FastAPI)
                                              │
                                              ├── LangGraph pipeline
                                              │     inspect → clean → EDA → correlation
                                              │     → outliers → viz plan → code → run
                                              │     → insights → report
                                              │
                                              ├── Pandas / SciPy / scikit-learn / Plotly
                                              └── SQLite (local) or PostgreSQL (Compose / Railway)
```

| Layer | Technology |
| --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | FastAPI, Uvicorn |
| Agents | LangGraph, LangChain (OpenAI / Anthropic) |
| Analytics | Pandas, NumPy, SciPy, scikit-learn, Plotly |
| Database | SQLite or PostgreSQL |
| Containers | Multi-stage Docker images, Docker Compose |
| Hosting | Railway (HTTPS, managed Postgres) |

## Repository layout

```text
.
├── backend/                 FastAPI application
│   ├── app/
│   │   ├── agents/          Cleaning, planning, code gen, insights, report, outliers
│   │   ├── api/             REST routes
│   │   ├── graph/           LangGraph workflow and job runner
│   │   ├── services/        Upload, EDA, execution, relationships
│   │   └── core/            Settings and tracing
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                React SPA
│   ├── Dockerfile
│   └── src/
├── docker-compose.yml
├── .env.example
├── DEPLOY.md                Production deploy guide (Railway)
└── README.md
```

## Requirements

- Python 3.12+
- Node.js 22+ (for local frontend development)
- Docker Desktop (optional, for Compose)
- An OpenAI or Anthropic API key (optional but recommended for LLM-assisted planning/insights; rule-based fallbacks still run)

## Quick start

### Option A — Docker Compose (recommended)

```powershell
Copy-Item .env.example .env
# Set OPENAI_API_KEY or ANTHROPIC_API_KEY in .env

docker compose up --build
```

| Service | URL |
| --- | --- |
| Application | http://localhost |
| API (direct) | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| Health | http://localhost/api/health |
| PostgreSQL | localhost:5432 |

The UI calls `/api` on the same origin; nginx proxies those requests to the backend.

### Option B — Local processes

**1. Backend**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
# Edit backend\.env with API keys as needed

cd backend
uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000
```

Use `--reload-dir app` so chart/report writes under `data/` do not restart the server mid-run.

**2. Frontend**

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

- App: http://localhost:5173  
- API (proxied by Vite): http://localhost:8000  

## Configuration

| File | Purpose |
| --- | --- |
| [`.env.example`](./.env.example) | Root / Compose variables |
| [`backend/.env.example`](./backend/.env.example) | API, database, LLM, storage, LangSmith |
| [`frontend/.env.example`](./frontend/.env.example) | `VITE_API_BASE_URL` (leave empty when using nginx same-origin proxy) |

Important backend settings:

| Variable | Description |
| --- | --- |
| `DATABASE_URL` | SQLite locally, or PostgreSQL in Compose/Railway (`postgresql://` is normalized automatically) |
| `CORS_ORIGINS` | Comma-separated allowed origins |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | LLM providers |
| `LANGCHAIN_TRACING_V2` | Enable LangSmith when set with `LANGCHAIN_API_KEY` |
| `UPLOAD_DIR` / `REPORTS_DIR` / `FIGURES_DIR` | Artifact storage paths |

Do not commit real `.env` files.

## How analysis works

1. Upload a CSV or Excel file  
2. Start a pipeline job (`POST /api/analysis/run`)  
3. Track stages until completion  
4. Review executive summary, charts, anomalies, and insights in the UI  
5. Download **one** HTML or PDF report with embedded charts  

The planner chooses charts from analytical goals (outcome rates, measure-by-dimension views, relationships, trends), not from “numeric → histogram” defaults alone. Identifier and noisy text columns are excluded from charts and association tests.

## API overview

Interactive docs: http://localhost:8000/docs

| Area | Examples |
| --- | --- |
| Health | `GET /api/health` |
| Upload | `POST /api/upload` |
| Analysis jobs | `POST /api/analysis/run`, `GET /api/analysis/{job_id}` |
| Datasets | profile, cleaning, EDA, correlations, outliers |
| Reports | `GET /api/datasets/{file_id}/report/download?format=pdf\|html` |

## Deployment

Production deployment (Railway, PostgreSQL, environment variables, HTTPS) is documented in **[DEPLOY.md](./DEPLOY.md)**.

## Notes

- Analysis jobs are held in memory for the running process; restarting the API clears active jobs (re-run analysis as needed).
- Persist `/app/data` with a volume in Compose or Railway if uploads and reports must survive restarts.
- LLM steps enhance planning and wording; statistical stages and rule-based insights continue without keys.

## License

Proprietary / all rights reserved unless a license file is added to this repository.
