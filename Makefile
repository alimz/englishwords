SHELL := /bin/sh
PYTHON ?= python3.12
E2E_PORT ?= 18080
MESSAGE ?=
DATASET ?= scripts/fixtures/vocabulary.csv
export PYTHON E2E_PORT MESSAGE DATASET

.PHONY: setup dev build up down logs migrate migration seed test test-backend test-frontend \
        test-e2e lint format format-check typecheck check api-types api-types-check

setup:
	cd backend && poetry env use "$$PYTHON" && poetry sync
	cd frontend && npm ci

dev:
	@set -eu; \
	(cd backend && exec poetry run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log) & \
	api_pid=$$!; \
	trap 'kill "$$api_pid" 2>/dev/null || true' EXIT; \
	trap 'exit 130' INT; trap 'exit 143' TERM; \
	cd frontend && npm run dev -- --host 127.0.0.1

build:
	docker compose build

up:
	docker compose up --build -d --wait

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	cd backend && poetry run alembic upgrade head

migration:
	@test -n "$$MESSAGE" || (echo "Set MESSAGE to the Alembic migration description." >&2 && exit 1)
	cd backend && poetry run alembic revision --autogenerate -m "$$MESSAGE"

seed:
	cd backend && poetry run python -m scripts.import_vocabulary "$$DATASET"

test: test-backend test-frontend test-e2e

test-backend:
	cd backend && poetry run pytest --cov=app --cov-report=term-missing --cov-report=xml --cov-fail-under=85

test-frontend:
	cd frontend && npm run test

test-e2e:
	@set -eu; \
	export WEB_PORT="$$E2E_PORT" WEB_BIND=127.0.0.1; \
	project="englishwords-e2e-$$$$"; \
	compose() { docker compose -p "$$project" -f compose.yaml -f infrastructure/compose.e2e.yaml "$$@"; }; \
	trap 'status=$$?; if [ "$$status" -ne 0 ]; then compose logs --tail 100 || true; fi; compose down --volumes || status=1; exit "$$status"' EXIT; \
	trap 'exit 130' INT; trap 'exit 143' TERM; \
	compose up --build --wait --wait-timeout 120; \
	(cd frontend && E2E_BASE_URL="http://127.0.0.1:$$WEB_PORT" npm run e2e)

lint:
	cd backend && poetry run ruff check .
	cd frontend && npm run lint

format:
	cd backend && poetry run ruff format .
	cd frontend && npm run format

format-check:
	cd backend && poetry run ruff format --check .
	cd frontend && npm run format:check

typecheck:
	cd backend && poetry run mypy
	cd frontend && npm run typecheck

api-types:
	cd frontend && npm run api:generate

api-types-check:
	cd frontend && npm run api:check

check: lint format-check typecheck api-types-check test
	cd frontend && npm run build
