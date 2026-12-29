FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 VAPID_KEY_PATH=/data/vapid.pem
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home andaaza && mkdir /data && chown andaaza /data
COPY backend/*.py backend/*.json ./backend/
COPY --from=frontend /build/dist ./frontend/dist
USER andaaza
EXPOSE 8000
CMD ["sh","-c","exec python -m uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
