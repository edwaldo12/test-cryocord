"""Domain-level errors.

These are pure exceptions with no knowledge of HTTP. The API layer maps them to
status codes (see ``app/api/errors.py``). Keeping them here means the domain and
application layers stay framework-agnostic and independently testable.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for all expected business-rule violations."""

    code: str = "domain_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(DomainError):
    """A referenced aggregate does not exist."""

    code = "not_found"


class ValidationError(DomainError):
    """A value violates a business invariant (distinct from schema validation)."""

    code = "validation_error"


class InvalidStageTransition(DomainError):
    """A lead stage change is not allowed by the pipeline state machine."""

    code = "invalid_stage_transition"


class InvalidContractTransition(DomainError):
    """A contract lifecycle change is not allowed by the state machine."""

    code = "invalid_contract_transition"


class ConflictError(DomainError):
    """The operation conflicts with the current state of the resource."""

    code = "conflict"
