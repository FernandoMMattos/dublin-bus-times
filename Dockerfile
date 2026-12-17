# ---------- Stage 1: build the frontend ----------
FROM node:26-slim AS frontend

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend ./
RUN npm run build

# ---------- Stage 2: the app that runs ----------
FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --locked --no-dev

COPY backend/app ./app
COPY --from=frontend /frontend/dist ./frontend

ENV PATH="/app/.venv/bin:$PATH" \
    DB_PATH=/data/bus_alarm.db \
    PROFILES_DIR=/data/profiles \
    GTFS_DIR=/data/gtfs \
    FRONTEND_DIR=/app/frontend

EXPOSE 8000
CMD ["fastapi", "run", "app/main.py", "--port", "8000"]