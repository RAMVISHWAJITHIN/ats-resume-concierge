.PHONY: install playground run test lint typecheck frontend audit e2e

install:
	uv sync --all-groups
	cd frontend && npm install

playground:
	uv run adk web app --host 127.0.0.1 --port 18081 --reload_agents

frontend:
	cd frontend && npm install && npm run build

run: frontend
	uv run uvicorn app.main:app --host 0.0.0.0 --port 8000

dev:
	uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

test:
	uv run pytest tests/unit tests/integration tests/eval -q

lint:
	uv run ruff check app tests
	cd frontend && npm run typecheck

typecheck:
	uv run ty check app tests
	cd frontend && npm run typecheck

audit:
	uv run pip-audit
	cd frontend && npm audit --omit=dev || true

e2e:
	uv run pytest tests/e2e -q
