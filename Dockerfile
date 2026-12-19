# One service: React web app + API + planning agent (Groq by default).
# Build: docker build -t continuum .   Run: docker run -p 8080:8080 -e GROQ_API_KEY=... continuum

# ---- web app
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- server
FROM python:3.12-slim
RUN useradd --create-home --uid 1000 app
USER app
ENV HOME=/home/app PATH=/home/app/.local/bin:$PATH

WORKDIR /app/backend
COPY --chown=app backend/requirements-server.txt ./
RUN pip install --no-cache-dir --user -r requirements-server.txt
COPY --chown=app backend/ ./
COPY --chown=app --from=web /web/dist /app/frontend/dist

ENV HOST=0.0.0.0 PORT=8080 PYTHONUNBUFFERED=1 \
    STATIC_DIR=/app/frontend/dist LOCAL_DB_PATH=/tmp/continuum.json \
    AGENT_PROVIDER=groq GROQ_MODEL=openai/gpt-oss-120b
EXPOSE 8080
CMD ["python", "dev_server.py"]
