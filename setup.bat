@echo off
REM One-time setup: Python venv + packages, npm packages, first analysis run
cd /d "%~dp0backend"
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --retries 10 --timeout 60 -r requirements.txt
.venv\Scripts\python -m app.pipeline.run
.venv\Scripts\python -m app.data.realdata
cd /d "%~dp0frontend"
npm install
echo.
echo Setup complete. Run start.bat to launch the portal.
