from __future__ import annotations

from types import TracebackType
from typing import Protocol

from app.application.ports.repositories import (
    ContractRepository,
    CustomerRepository,
    LeadRepository,
    OutboxRepository,
    ProcessedEventRepository,
)


class UnitOfWork(Protocol):
    """Atomic transaction boundary exposing the repositories.

    Used as a context manager; exiting without an explicit ``commit`` rolls back,
    which is what makes the outbox enqueue atomic with the state change.
    """

    leads: LeadRepository
    customers: CustomerRepository
    contracts: ContractRepository
    outbox: OutboxRepository
    processed_events: ProcessedEventRepository

    def __enter__(self) -> UnitOfWork: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
