.PHONY: install fmt lint test check db-down db-up db-migrate db-seed

install:
	uv sync --locked

fmt:
	uv run ruff format .

lint:
	uv run ruff check .

test:
	uv run pytest

db-up:
	docker compose up -d --wait

db-down:
	docker compose down

db-migrate:
	uv run alembic upgrade head

db-seed:
	uv run seed-lots

check:
	uv run ruff format --check .
	uv run ruff check .
	uv run pyright
	uv run pytest --cov=parking_reservation --cov-report=term-missing:skip-covered
