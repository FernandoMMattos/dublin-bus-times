FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev

COPY app ./app

ENV PATH="/app/.venv/bin:$PATH" \
    DB_PATH=/data/bus_alarm.db \
    PROFILES_DIR=/data/profiles \
    GTFS_DIR=/data/gtfs

EXPOSE 8000
CMD ["fastapi", "run", "app/main.py", "--port", "8000"]