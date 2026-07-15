# Deploy — Railway (Phase 16)

This app deploys as **three Railway resources**:

1. **PostgreSQL** plugin
2. **Backend** (FastAPI Docker service)
3. **Frontend** (nginx Docker service; proxies `/api` to the backend)

Railway provides **HTTPS** automatically on `*.up.railway.app` (and custom domains).

## Prerequisites

- [Railway CLI](https://docs.railway.com/guides/cli) or Railway dashboard
- GitHub repo (recommended) or local deploy
- At least one LLM key (`OPENAI_API_KEY` or `ANTHROPIC_API_KEY`)

## 1. Create project + PostgreSQL

```bash
railway login
railway init
railway add --database postgres
```

Or in the dashboard: **New Project → Add PostgreSQL**.

Railway injects `DATABASE_URL` (e.g. `postgresql://...`). The backend normalizes it to `postgresql+psycopg2://...` automatically.

## 2. Deploy backend

Create a service with:

| Setting | Value |
| --- | --- |
| Root directory | `backend` |
| Builder | Dockerfile |
| Config | `backend/railway.toml` |

### Backend environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `DATABASE_URL` | yes | Reference the Postgres plugin variable |
| `APP_ENV` | yes | `production` |
| `DEBUG` | yes | `false` |
| `CORS_ORIGINS` | yes | Your frontend HTTPS origin(s), comma-separated |
| `OPENAI_API_KEY` | recommended | Or Anthropic |
| `ANTHROPIC_API_KEY` | optional | |
| `LANGCHAIN_API_KEY` | optional | LangSmith |
| `LANGCHAIN_TRACING_V2` | optional | `true` to enable |
| `LANGCHAIN_PROJECT` | optional | default `agentic-data-analyst` |
| `LLM_MODEL` | optional | default `gpt-4o-mini` |
| `USE_LLM_FOR_VIZ` | optional | default `true` |
| `UPLOAD_DIR` | optional | `/app/data/uploads` |
| `REPORTS_DIR` | optional | `/app/data/reports` |
| `FIGURES_DIR` | optional | `/app/data/figures` |
| `PORT` | auto | Railway sets this; entrypoint respects it |

Attach a **Railway Volume** to `/app/data` if you need uploads/reports to survive restarts.

Generate a public domain for the backend (e.g. `https://ada-api-production.up.railway.app`).

## 3. Deploy frontend

Create a second service with:

| Setting | Value |
| --- | --- |
| Root directory | `frontend` |
| Builder | Dockerfile |
| Config | `frontend/railway.toml` |

### Frontend environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `BACKEND_UPSTREAM` | yes | Private network host:port of the backend, e.g. `backend.railway.internal:8000` (use your service’s private DNS + the port the container listens on) |
| `PORT` | auto | Railway sets this; nginx listens on it |
| `VITE_API_BASE_URL` | build arg | Leave empty so the browser uses same-origin `/api` (nginx proxies). Only set if the API is a different public host. |

In the Railway UI, set a **build argument** `VITE_API_BASE_URL=` (empty) for same-origin proxying.

Point `BACKEND_UPSTREAM` at the backend’s **private** network address so traffic stays inside Railway:

```text
BACKEND_UPSTREAM=<backend-service-name>.railway.internal:${{Backend.PORT}}
```

If private networking is unavailable, set `BACKEND_UPSTREAM` to the backend’s public host (without `https://`), e.g. `ada-api-production.up.railway.app:443`, and switch nginx to HTTPS — prefer private networking.

Generate a public domain for the frontend (HTTPS by default).

### CORS

Set backend `CORS_ORIGINS` to the frontend HTTPS URL:

```text
CORS_ORIGINS=https://ada-web-production.up.railway.app
```

## 4. HTTPS

- Railway terminates TLS on public domains — no cert management needed.
- The frontend nginx sets `X-Forwarded-Proto` and the backend enables `--proxy-headers` / `ProxyHeadersMiddleware` so redirects and absolute URLs respect HTTPS.

## 5. Verify

```bash
curl https://<frontend-domain>/
curl https://<frontend-domain>/api/health
# expect: "status":"healthy" and database.ok true
```

Open the frontend URL, upload a CSV, and run analysis.

## Local Docker (Phase 15)

```powershell
Copy-Item .env.example .env
# Optional: copy LLM keys into .env or backend/.env
docker compose up --build
```

- App: http://localhost  
- API docs: http://localhost/docs (proxied) or http://localhost:8000/docs  
- Postgres: localhost:5432  

## Notes

- Analysis jobs are still **in-memory**; a Railway restart clears active jobs (re-run analysis). Upload files persist only if a volume is mounted at `/app/data`.
- Do not commit real `.env` files — use Railway variables and `.env.example` locally.
