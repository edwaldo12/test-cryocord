from __future__ import annotations

from types import TracebackType

from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.repositories import (
    SqlContractRepository,
    SqlCustomerRepository,
    SqlLeadRepository,
    SqlOutboxRepository,
    SqlProcessedEventRepository,
)


class SqlUnitOfWork:
    """SQLAlchemy-backed unit of work. One session per ``with`` block; exiting
    without an explicit ``commit`` rolls back (close discards the transaction)."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None

    def __enter__(self) -> SqlUnitOfWork:
        self._session = self._session_factory()
        self.leads = SqlLeadRepository(self._session)
        self.customers = SqlCustomerRepository(self._session)
        self.contracts = SqlContractRepository(self._session)
        self.outbox = SqlOutboxRepository(self._session)
        self.processed_events = SqlProcessedEventRepository(self._session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        try:
            if exc_type is not None:
                self.rollback()
        finally:
            assert self._session is not None
            self._session.close()
            self._session = None

    def commit(self) -> None:
        assert self._session is not None
        self._session.commit()

    def rollback(self) -> None:
        assert self._session is not None
        self._session.rollback()
