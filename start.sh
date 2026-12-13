#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3.12 -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi, uvicorn, pydantic_settings, pandas, numpy, httpx, openpyxl, docx, pptx, reportlab, scipy, sklearn' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python -m uvicorn app.main:app "$@"
