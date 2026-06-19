from __future__ import annotations

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    """Time source. Injected so use cases are deterministic under test."""

    def now(self) -> datetime: ...
