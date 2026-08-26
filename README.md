# trading-backend

FastAPI backend for the trading platform. This repository is split from
[`trading-engine`](../trading-engine) and contains only the HTTP API and its
storage adapters; trading workers, strategies, broker adapters, and execution
logic stay in the engine repository.

**Docker is the only supported toolchain.** No host Python or Poetry install is
needed for anything, including tests and migrations.

## API

Read endpoints, still backed by the legacy JSON file store shared with the
engine:

- `GET /health`
- `GET /ready`
- `GET /bot/status`
- `GET /bot/cycles/latest`
- `GET /signals/latest`
- `GET /orders/latest`

Version 1 ingestion, backed by PostgreSQL:

- `POST /v1/heartbeats`
- `POST /v1/bot-cycles`
- `POST /v1/backtest-reports`
- `POST /v1/signals`
- `POST /v1/order-events`

Each ingestion request needs `Authorization: Bearer <token>` and an
`Idempotency-Key` UUID header.

### Idempotency

The write path records the event and a row in `ingestion_keys` in one
transaction, so a retry is always safe:

| Situation | Response |
| --- | --- |
| Unknown key | `201` with `status: recorded` |
| Known key, identical body | `200` with `status: replayed`, repeating the original receipt |
| Known key, different body | `409` `idempotency_conflict` |
| Known `event_id`, new key | `409` `duplicate_event` |
| Unknown or missing token | `401` `unauthorized` |
| Body fails the contract | `422` `validation_error` |
| `PROVIDERS__INGESTION=unavailable` | `503` `ingestion_unavailable` |

`AUTH__INGESTION_TOKENS` is a comma-separated allowlist and **fails closed**:
with no token configured, every ingestion request is rejected.

### Numeric precision

Prices, quantities, and fees are `NUMERIC(38, 18)`; ratios and metrics are
`NUMERIC(28, 12)`. Nothing on the money path passes through a float. Decimals
nested inside JSONB columns (`extra_metrics`) are stored as strings for the
same reason.

## Local development

```bash
cp .env.example .env      # optional; compose already wires the services
make up                   # postgres + redis + migrations + API on :8000
make logs
make down
```

Without `make`:

```bash
docker compose up -d --wait postgres redis
docker compose run --rm backend alembic upgrade head
docker compose up -d --wait backend
```

## Quality gates

```bash
make check     # lint + format + typecheck + tests + migration drift
```

Individually:

```bash
make lint             # ruff check
make format          # ruff format (pre-commit uses the same formatter)
make typecheck       # mypy --strict
make test-unit       # no database needed
make test-integration # runs against the trading_test database
make db-check        # fails when models and migrations have drifted
```

Integration tests are skipped unless `TEST_DATABASE_DSN` is set, which the
`tests` compose service provides. That service deliberately does **not**
inherit the application environment: any variable named like an `AppSettings`
field would leak into unit tests that assert on defaults.

## Migrations

```bash
make migrate                        # alembic upgrade head
make migration m="add read models"  # autogenerate a revision
make db-check                       # alembic check
```

`alembic/env.py` reads the DSN from `AppSettings`, so migrations and the running
API can never target different databases. An explicit `sqlalchemy.url` still
wins, which is how tooling targets a throwaway database.

## Configuration

Nested settings use `__`. See `.env.example` for the full list.

| Variable | Purpose |
| --- | --- |
| `PROVIDERS__INGESTION` | `postgres` or `unavailable` (returns 503) |
| `PROVIDERS__STORAGE` | `json_file` or `memory`, for the legacy read endpoints |
| `DATABASE__DSN` | must use the `postgresql+asyncpg` driver |
| `AUTH__INGESTION_TOKENS` | comma-separated bearer allowlist; empty rejects all |
| `REDIS__URL` | reserved; not yet used on any request path |

## Running with trading-engine

The bot in [`trading-engine`](../trading-engine) reports its cycles here. This
compose project owns a network named `trading-shared`, which the engine project
joins as external, so start this one first:

```bash
# in trading-backend
make up

# in trading-engine
docker compose run --rm -e BOT__RUN_MODE=once bot
```

The bot then reaches the API at `http://backend:8000` and its rows appear in
`heartbeats` and `bot_cycles`:

```bash
docker compose exec postgres psql -U trading -d trading \
  -c "SELECT bot_id, cycle_id, status, timeframe FROM bot_cycles;"
```

`CycleStatus` carries the engine's own statuses (`no_signal`, `news_blocked`,
`position_open`, `order_rejected`) alongside the generic ones. The engine's
`API_PUBLISHED_PORT` defaults to 8001 so its API does not collide with this one.

## Read APIs

`/bot/status`, `/bot/cycles/latest`, `/signals/latest`, and `/orders/latest`
read from PostgreSQL (most recent row by `occurred_at`) whenever
`PROVIDERS__INGESTION=postgres`; otherwise they fall back to the legacy shared
JSON-file/memory `Storage`, unchanged. `/bot/status` has no dedicated table, so
in Postgres mode it is derived from the latest `heartbeats` row instead of
mirroring the JSON-file shape field for field.

`/ready` probes the database with `SELECT 1` in Postgres mode: `200` with
`"database": "ok"`, or `503` with `"database": "unreachable"`. In non-Postgres
mode there is nothing to probe, so it always answers `ready`, as before.

## Known gaps

- **Learning data has no contract.** `FeatureSnapshot` and `TradeExperience`
  live only in the engine's in-memory stores, so they are lost on restart.
  `POST /v1/feature-snapshots` and `POST /v1/trade-experiences` plus a paginated
  read API are what an offline trainer would need.
- **Redis is running but unused.**
