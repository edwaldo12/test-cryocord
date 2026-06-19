from __future__ import annotations

from app.application.ports.erpnext import ERPNextPort
from app.infrastructure.config import Settings
from app.infrastructure.erpnext.mock_adapter import MockERPNext
from app.infrastructure.erpnext.real_adapter import RealERPNext


def build_erpnext(settings: Settings) -> ERPNextPort:
    if settings.erpnext_is_real:
        return RealERPNext(settings)
    return MockERPNext()
