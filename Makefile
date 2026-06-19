.DEFAULT_GOAL := help
API ?= http://localhost:8000

.PHONY: help up up-erpnext down logs test lint backend frontend seed demo openapi

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
	  awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

up: ## Start the full stack in Docker (Postgres + API + worker + frontend, mock ERPNext)
	docker compose up --build

up-erpnext: ## Start the stack WITH a real ERPNext (see README §4 for API keys)
	docker compose -f docker-compose.yml -f docker-compose.erpnext.yml up --build -d

down: ## Stop and remove the Docker stack
	docker compose -f docker-compose.yml -f docker-compose.erpnext.yml down

logs: ## Tail Docker logs
	docker compose logs -f

backend: ## Run the API locally (SQLite + mock ERPNext + in-process worker)
	cd backend && uv run uvicorn app.api.main:app --reload

frontend: ## Run the Next.js dev server
	cd frontend && npm run dev

test: ## Run the backend test suite with coverage
	cd backend && uv run pytest

lint: ## Lint the backend
	cd backend && uv run ruff check app tests

openapi: ## Regenerate docs/openapi.json from the app
	cd backend && DATABASE_URL=sqlite:///./_tmp.db RUN_WORKER_IN_PROCESS=false \
	  uv run python -c "import json; from app.api.main import create_app; \
	  json.dump(create_app().openapi(), open('../docs/openapi.json','w'), indent=2)" && rm -f backend/_tmp.db

seed: ## Seed a couple of demo leads/contracts against $(API)
	@API=$(API) ./scripts/demo.sh seed

demo: ## Run the full pipeline end-to-end against $(API)
	@API=$(API) ./scripts/demo.sh
