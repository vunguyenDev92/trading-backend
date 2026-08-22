# Docker is the only supported toolchain: no host Python or Poetry is required.
DC := docker compose
DC_TEST := docker compose --profile test
RUN := $(DC_TEST) run --rm tests
DEV_DSN := postgresql+asyncpg://trading:trading@postgres:5432/trading
RUN_DEV_DB := $(DC_TEST) run --rm -e DATABASE__DSN=$(DEV_DSN) tests

.PHONY: build up down down-volumes logs ps \
        lint format typecheck test test-unit test-integration check \
        db-up db-create-test migrate migration db-check db-shell

## --- lifecycle ---------------------------------------------------------------
build:
	$(DC) build

up: db-up migrate
	$(DC) up -d --build backend

down:
	$(DC) down

down-volumes:
	$(DC) down --volumes

logs:
	$(DC) logs -f backend

ps:
	$(DC) ps

## --- database ----------------------------------------------------------------
db-up:
	$(DC) up -d postgres redis

# Ignores the error when the database is already there.
db-create-test: db-up
	-$(DC) exec -T postgres psql -U trading -d trading -c "CREATE DATABASE trading_test"

migrate: db-up
	$(DC) run --rm backend alembic upgrade head

# Usage: make migration m="add read models"
migration: db-up
	$(RUN_DEV_DB) alembic revision --autogenerate -m "$(m)"

# Fails when the models and the migrations have drifted apart.
db-check: db-up migrate
	$(RUN_DEV_DB) alembic check

db-shell:
	$(DC) exec postgres psql -U trading -d trading

## --- quality gates -----------------------------------------------------------
lint:
	$(RUN) ruff check .

# ruff-format only: pre-commit runs ruff-format, and pairing it with black
# means two formatters fighting over the same files.
format:
	$(RUN) ruff format .

format-check:
	$(RUN) ruff format --check .

typecheck:
	$(RUN) mypy src apps config tests

test-unit:
	$(RUN) pytest tests/unit

test-integration: db-create-test
	$(RUN) pytest tests/integration

test: db-create-test
	$(RUN) pytest

check: lint format-check typecheck test db-check
