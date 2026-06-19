"""Maps domain errors to HTTP responses with a consistent ``{"error": {...}}`` body."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.errors import (
    ConflictError,
    DomainError,
    InvalidContractTransition,
    InvalidStageTransition,
    NotFoundError,
    ValidationError,
)

_STATUS_BY_TYPE: list[tuple[type[DomainError], int]] = [
    (NotFoundError, 404),
    (InvalidStageTransition, 409),
    (InvalidContractTransition, 409),
    (ConflictError, 409),
    (ValidationError, 422),
]


def _status_for(exc: DomainError) -> int:
    for exc_type, status in _STATUS_BY_TYPE:
        if isinstance(exc, exc_type):
            return status
    return 400


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _handle_domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=_status_for(exc),
            content={"error": {"code": exc.code, "message": exc.message}},
        )
