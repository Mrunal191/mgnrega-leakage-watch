@echo off
REM MGNREGA Leakage Watch - start backend + frontend (Windows)
cd /d "%~dp0backend"
if not exist data\mgnrega_watch.db (
  echo First run: building the demonstration dataset and running the analysis...
  .venv\Scripts\python -m app.pipeline.run
  .venv\Scripts\python -m app.data.realdata
)
start "MW backend" cmd /k ".venv\Scripts\python -m uvicorn app.main:app --port 8000"
cd /d "%~dp0frontend"
start "MW frontend" cmd /k "npx vite --port 5173"
timeout /t 4 >nul
start http://localhost:5173
