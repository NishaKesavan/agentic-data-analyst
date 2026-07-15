#!/bin/sh
set -eu

mkdir -p "${UPLOAD_DIR:-./data/uploads}" \
         "${REPORTS_DIR:-./data/reports}" \
         "${FIGURES_DIR:-./data/figures}"

PORT="${PORT:-8000}"

exec python -m uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT}" \
  --proxy-headers \
  --forwarded-allow-ips='*'
