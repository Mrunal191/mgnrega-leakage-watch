@echo off
REM Start the portal on REAL worker-level data imported with:
REM   backend\.venv\Scripts\python -m app.data.worker_import dataset\private\<folder>
cd /d "%~dp0backend"
if not exist data\real_worker.db (
  echo No real worker-level import found. See dataset\private\README.md
  pause
  exit /b 1
)
start "MW backend (REAL worker data)" cmd /k "set MW_DB_PATH=%~dp0backend\data\real_worker.db&& .venv\Scripts\python -m uvicorn app.main:app --port 8000"
cd /d "%~dp0frontend"
start "MW frontend" cmd /k "npx vite --port 5173"
timeout /t 4 >nul
start http://localhost:5173
