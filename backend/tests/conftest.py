from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.container import Container
from app.api.main import create_app
from app.infrastructure.config import get_settings


class FakeClock:
    """Controllable clock for deterministic time-based tests (retry backoff)."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)


@pytest.fixture
def api(tmp_path, monkeypatch) -> Iterator[tuple[TestClient, Container]]:
    """A TestClient plus its Container, on an isolated SQLite db with the mock
    ERPNext. The in-process worker is off so tests drive the outbox explicitly."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path/'test.db'}")
    monkeypatch.setenv("ERPNEXT_MODE", "mock")
    monkeypatch.setenv("RUN_WORKER_IN_PROCESS", "false")
    monkeypatch.setenv("ESIGN_AUTO_SIGN", "true")
    monkeypatch.setenv("PAYMENT_AUTO_CAPTURE", "true")
    get_settings.cache_clear()

    app = create_app()
    with TestClient(app) as client:
        yield client, app.state.container
    get_settings.cache_clear()


def create_signed_ready_contract(client: TestClient) -> int:
    """Create a lead + contract and return the contract id (still DRAFT)."""
    lead = client.post("/leads", json={"name": "John Tan", "email": "john@example.com"})
    lead_id = lead.json()["id"]
    contract = client.post(
        "/contracts",
        json={
            "lead_id": lead_id,
            "customer_name": "John Tan",
            "contract_title": "Service Package A",
            "amount": 50000,
            "currency": "MYR",
        },
    )
    return contract.json()["id"]
