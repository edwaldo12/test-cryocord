"""Tests the real ERPNext REST adapter against a mocked Frappe API (respx).

Proves the parts that matter without a live ERPNext: token auth, idempotent
search-before-create, dependency provisioning, and error classification.
"""

from __future__ import annotations

from decimal import Decimal

import httpx
import pytest
import respx

from app.application.ports.erpnext import (
    ERPNextResponseError,
    ERPNextUnavailableError,
    InvoiceRequest,
)
from app.infrastructure.config import Settings
from app.infrastructure.erpnext.real_adapter import RealERPNext

BASE = "http://erp.test"


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        erpnext_mode="real",
        erpnext_url=BASE,
        erpnext_api_key="key123",
        erpnext_api_secret="secret456",
        erpnext_company="My Company",
        erpnext_default_item="CRM Service",
        erpnext_submit_invoice=True,
    )


def _request() -> InvoiceRequest:
    return InvoiceRequest(
        customer_name="John Tan",
        title="Service Package A",
        amount=Decimal("50000"),
        currency="MYR",
        reference="ref-abc",
    )


@respx.mock
def test_create_sales_invoice_provisions_and_is_idempotent():
    # 1) no existing invoice for the reference
    find = respx.get(f"{BASE}/api/resource/Sales Invoice").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    # 2) customer + item do not exist -> created
    respx.get(f"{BASE}/api/resource/Customer/John Tan").mock(return_value=httpx.Response(404))
    create_customer = respx.post(f"{BASE}/api/resource/Customer").mock(
        return_value=httpx.Response(200, json={"data": {"name": "John Tan"}})
    )
    respx.get(f"{BASE}/api/resource/Item/CRM Service").mock(return_value=httpx.Response(404))
    respx.post(f"{BASE}/api/resource/Item").mock(
        return_value=httpx.Response(200, json={"data": {"name": "CRM Service"}})
    )
    # 3) create + submit + read back
    create_invoice = respx.post(f"{BASE}/api/resource/Sales Invoice").mock(
        return_value=httpx.Response(
            200, json={"data": {"name": "ACC-SINV-2026-00001", "status": "Draft"}}
        )
    )
    respx.put(f"{BASE}/api/resource/Sales Invoice/ACC-SINV-2026-00001").mock(
        return_value=httpx.Response(
            200, json={"data": {"name": "ACC-SINV-2026-00001", "docstatus": 1}}
        )
    )
    respx.get(f"{BASE}/api/resource/Sales Invoice/ACC-SINV-2026-00001").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "name": "ACC-SINV-2026-00001",
                    "status": "Unpaid",
                    "grand_total": 50000,
                    "outstanding_amount": 50000,
                }
            },
        )
    )

    adapter = RealERPNext(_settings())
    result = adapter.create_sales_invoice(_request())

    assert result.invoice_id == "ACC-SINV-2026-00001"
    assert result.status == "Unpaid"
    # token auth header is attached
    assert create_invoice.calls.last.request.headers["Authorization"] == "token key123:secret456"
    # the contract reference is stamped on the invoice for idempotency
    assert b'"po_no":"ref-abc"' in create_invoice.calls.last.request.content.replace(b" ", b"")
    assert create_customer.called
    assert find.called


@respx.mock
def test_create_is_idempotent_when_invoice_already_exists():
    respx.get(f"{BASE}/api/resource/Sales Invoice").mock(
        return_value=httpx.Response(
            200,
            json={"data": [{"name": "ACC-SINV-2026-00009", "status": "Unpaid"}]},
        )
    )
    create_invoice = respx.post(f"{BASE}/api/resource/Sales Invoice").mock(
        return_value=httpx.Response(200, json={"data": {"name": "SHOULD-NOT-BE-CALLED"}})
    )

    adapter = RealERPNext(_settings())
    result = adapter.create_sales_invoice(_request())

    assert result.invoice_id == "ACC-SINV-2026-00009"
    assert not create_invoice.called  # no duplicate creation


@respx.mock
def test_server_error_is_retriable():
    respx.get(f"{BASE}/api/resource/Sales Invoice").mock(return_value=httpx.Response(503))
    adapter = RealERPNext(_settings())
    with pytest.raises(ERPNextUnavailableError) as exc:
        adapter.create_sales_invoice(_request())
    assert exc.value.retriable is True


@respx.mock
def test_connection_error_is_retriable():
    respx.get(f"{BASE}/api/resource/Sales Invoice").mock(
        side_effect=httpx.ConnectError("refused")
    )
    adapter = RealERPNext(_settings())
    with pytest.raises(ERPNextUnavailableError):
        adapter.create_sales_invoice(_request())


@respx.mock
def test_client_error_is_not_retriable():
    respx.get(f"{BASE}/api/resource/Sales Invoice").mock(
        return_value=httpx.Response(400, json={"exception": "ValidationError"})
    )
    adapter = RealERPNext(_settings())
    with pytest.raises(ERPNextResponseError) as exc:
        adapter.create_sales_invoice(_request())
    assert exc.value.retriable is False


@respx.mock
def test_health_returns_true_on_ping():
    respx.get(f"{BASE}/api/method/ping").mock(
        return_value=httpx.Response(200, json={"message": "pong"})
    )
    assert RealERPNext(_settings()).health() is True
