.PHONY: install migrate seed dev-api dev-web test lint format clean

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
	cd frontend && npm install

migrate:
	cd backend && .venv/bin/alembic upgrade head

seed:
	cd backend && .venv/bin/python -m app.seed.runner

dev-api:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && npm run dev -- --port 5173

test:
	cd backend && .venv/bin/pytest --cov=app/services --cov-report=term-missing

lint:
	cd backend && .venv/bin/ruff check app tests
	cd backend && .venv/bin/black --check app tests
	cd frontend && npm run lint

format:
	cd backend && .venv/bin/ruff check --fix app tests
	cd backend && .venv/bin/black app tests

clean:
	rm -rf backend/.venv backend/.pytest_cache backend/.ruff_cache backend/remit.db
	rm -rf frontend/node_modules frontend/dist

