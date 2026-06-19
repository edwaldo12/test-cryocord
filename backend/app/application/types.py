from __future__ import annotations

from collections.abc import Callable

from app.application.ports.unit_of_work import UnitOfWork

UowFactory = Callable[[], UnitOfWork]
