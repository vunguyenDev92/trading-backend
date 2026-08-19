.PHONY: install lint format typecheck test check api docker-up docker-down

install:
	poetry install

lint:
	poetry run ruff check .

format:
	poetry run ruff format .
	poetry run black .

typecheck:
	poetry run mypy src apps config tests

test:
	poetry run pytest

check: lint typecheck test

api:
	poetry run trading-backend-api

docker-up:
	docker compose up --build

docker-down:
	docker compose down
