# CRM → ERPNext Backend

FastAPI service implementing the CRM pipeline **Lead → Contract → E-signature →
ERPNext Sales Invoice → Payment** with a hexagonal (ports & adapters)
architecture.

See the [root README](../README.md) for full setup, architecture and API docs.

## Quick start

```bash
uv sync
cp .env.example .env          # defaults run with SQLite + mock ERPNext
uv run uvicorn app.api.main:app --reload
# Swagger UI: http://localhost:8000/docs
```

## Tests

```bash
uv run pytest
```

## Layout

```
app/
  domain/         pure business logic (entities, enums, state machines)
  application/    use cases + ports (interfaces)
  infrastructure/ adapters: DB, ERPNext (real/mock), providers, worker
  api/            FastAPI routers, schemas, DI container
```
