# --- 1) Compilation du frontend ---
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# --- 2) API + frontend servis par gunicorn ---
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 FRONTEND_DIST=/app/static FLASK_ENV=production
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY --from=web /web/dist /app/static
RUN useradd -m app && chown -R app /app
USER app
EXPOSE 8000
# 1 seul worker : le planificateur interne ne doit tourner qu'une fois. Les threads gèrent la concurrence.
CMD ["sh", "-c", "gunicorn wsgi:app --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 8 --timeout 60"]
