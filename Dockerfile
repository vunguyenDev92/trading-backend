# syntax=docker/dockerfile:1

# --- builder: resolve dependencies into a self-contained venv -----------------
FROM python:3.11-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    POETRY_VERSION=2.4.1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false

WORKDIR /app

# Poetry itself goes into the system interpreter; the project goes into
# /opt/venv. VIRTUAL_ENV is what makes Poetry target that venv while
# virtualenvs.create is off -- without it the project would land in system
# site-packages and the runtime stage would copy an empty venv.
RUN pip install --no-cache-dir "poetry==$POETRY_VERSION" \
    && python -m venv /opt/venv

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml poetry.lock README.md ./
COPY apps ./apps
COPY config ./config
COPY src ./src

RUN poetry install --only main --no-ansi


# --- dev: adds the dev group, used for lint, typecheck and tests -------------
FROM builder AS dev

COPY alembic.ini ./
COPY alembic ./alembic
COPY tests ./tests

RUN poetry install --no-ansi

CMD ["pytest"]


# --- runtime: no poetry, non-root, venv only ---------------------------------
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/src:/app"

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY apps ./apps
COPY config ./config
COPY src ./src
COPY alembic.ini ./
COPY alembic ./alembic

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/runtime \
    && chown -R appuser:appuser /app

USER appuser

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('API__PORT', '8000'), timeout=2)"]

CMD ["trading-backend-api"]
