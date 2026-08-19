# trading-backend

FastAPI backend for the trading platform. This repository is split from
`trading-engine` and contains only the HTTP API and its storage adapter; trading
workers, strategies, broker adapters, and execution logic belong in
`trading-bot`.

## API

- `GET /health`
- `GET /ready`
- `GET /bot/status`
- `GET /bot/cycles/latest`
- `GET /signals/latest`
- `GET /orders/latest`

## Local development

```bash
poetry install
cp .env.example .env
poetry run trading-backend-api
```

Run the quality gates:

```bash
poetry run ruff check .
poetry run mypy src apps config tests
poetry run pytest
```

## Docker

```bash
docker compose up --build
```

The API is available at `http://localhost:8000`. Runtime data is stored in the
named `backend_runtime` volume. PostgreSQL and Redis will be added in the next
local-infrastructure step; this extraction intentionally preserves the current
JSON storage contract so the existing bot can continue to interoperate during
the migration.
