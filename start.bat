@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -c "import fastapi, uvicorn, pydantic_settings, pandas, numpy, httpx, openpyxl, docx, pptx, reportlab" 2>nul
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install -r requirements.txt || exit /b 1
)
.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app %*
