"""Transactional outbox event.

Written in the same DB transaction as the state change that triggers a side
effect (e.g. signing -> create ERPNext invoice). A separate worker drains it,
which decouples the API response from ERPNext availability and gives durable,
retriable, exactly-once-effect delivery.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.domain.enums import OutboxStatus

CREATE_INVOICE = "CREATE_INVOICE"


@dataclass
class OutboxEvent:
    type: str
    contract_id: int
    status: OutboxStatus = OutboxStatus.PENDING
    attempts: int = 0
    max_attempts: int = 5
    next_retry_at: datetime | None = None
    last_error: str | None = None
    payload: dict = field(default_factory=dict)
    id: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @staticmethod
    def create_invoice_job(
        *, contract_id: int, now: datetime, max_attempts: int = 5
    ) -> OutboxEvent:
        return OutboxEvent(
            type=CREATE_INVOICE,
            contract_id=contract_id,
            status=OutboxStatus.PENDING,
            next_retry_at=now,
            max_attempts=max_attempts,
            created_at=now,
            updated_at=now,
        )

    def mark_processing(self, now: datetime) -> None:
        self.status = OutboxStatus.PROCESSING
        self.updated_at = now

    def mark_done(self, now: datetime) -> None:
        self.status = OutboxStatus.DONE
        self.last_error = None
        self.updated_at = now

    def schedule_retry(self, *, next_retry_at: datetime, error: str, now: datetime) -> None:
        self.attempts += 1
        self.last_error = error
        self.status = OutboxStatus.PENDING
        self.next_retry_at = next_retry_at
        self.updated_at = now

    def mark_failed(self, *, error: str, now: datetime) -> None:
        self.attempts += 1
        self.last_error = error
        self.status = OutboxStatus.FAILED
        self.updated_at = now

    def reset_for_retry(self, now: datetime) -> None:
        """Re-arm a FAILED job for another attempt (manual retry endpoint)."""
        self.status = OutboxStatus.PENDING
        self.next_retry_at = now
        self.updated_at = now
