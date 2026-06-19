from __future__ import annotations

from typing import Protocol


class IdGenerator(Protocol):
    """Generates opaque idempotency keys (e.g. for contract -> invoice dedup)."""

    def new_id(self) -> str: ...
