FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    OMP_NUM_THREADS=1 \
    U2NET_HOME=/opt/models \
    PATH="/app/.venv/bin:$PATH"
WORKDIR /app

COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-cache \
    && useradd --system --create-home --uid 10001 studio \
    && mkdir -p /app/media /opt/models \
    && chown studio:studio /app/media /opt/models

COPY backend/app/ app/
ENV HOME=/home/studio NUMBA_CACHE_DIR=/home/studio/.cache/numba
USER studio
EXPOSE 8000
