# MGNREGA Leakage Watch - single container: React site + FastAPI API on one port.
# Stage 1: build the React website
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python API + analysis
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MW_LLM_ENABLED=0
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY dataset/ dataset/
COPY --from=web /web/dist frontend/dist
WORKDIR /app/backend
# Build the demonstration database and load the real district data from the committed CSVs (no internet needed).
RUN python -m app.pipeline.run && python -m app.data.realdata
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
