"""Real ERPNext adapter over the Frappe REST API.

Encapsulates everything ERPNext-specific: token auth, the Customer/Item/Sales
Invoice document model, optional submission, and (critically) idempotent
creation — every invoice is stamped with the contract reference in ``po_no`` and
we search for it before inserting, so a retry after a lost response reuses the
existing invoice instead of creating a duplicate.

Endpoints used:
* GET  /api/method/ping                         — health
* GET  /api/resource/Sales Invoice?filters=...  — find by reference
* POST /api/resource/Customer | Item            — find-or-create dependencies
* POST /api/resource/Sales Invoice              — create
* PUT  /api/resource/Sales Invoice/{name}       — submit (docstatus=1)
"""

from __future__ import annotations

import json
import logging
from decimal import Decimal

import httpx

from app.application.ports.erpnext import (
    ERPNextError,
    ERPNextResponseError,
    ERPNextUnavailableError,
    InvoiceRequest,
    InvoiceResult,
)
from app.infrastructure.config import Settings

logger = logging.getLogger("crm.erpnext")


class RealERPNext:
    def __init__(self, settings: Settings, client: httpx.Client | None = None) -> None:
        self._settings = settings
        key = settings.erpnext_api_key.get_secret_value()
        secret = settings.erpnext_api_secret.get_secret_value()
        self._client = client or httpx.Client(
            base_url=settings.erpnext_url.rstrip("/"),
            headers={
                "Authorization": f"token {key}:{secret}",
                "Accept": "application/json",
                "Content-Type": "application/json",
            },
            timeout=settings.erpnext_timeout_seconds,
        )

    def close(self) -> None:
        self._client.close()

    # --- HTTP plumbing -------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            response = self._client.request(method, path, **kwargs)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
            raise ERPNextUnavailableError(f"ERPNext unreachable: {exc}") from exc
        except httpx.HTTPError as exc:
            raise ERPNextUnavailableError(f"ERPNext transport error: {exc}") from exc

        if response.status_code >= 500:
            raise ERPNextUnavailableError(
                f"ERPNext server error {response.status_code}: {_error_text(response)}"
            )
        if response.status_code == 429:
            raise ERPNextResponseError("ERPNext rate limited", retriable=True)
        if response.status_code >= 400:
            raise ERPNextResponseError(
                f"ERPNext rejected request ({response.status_code}): {_error_text(response)}",
                retriable=False,
            )
        return response

    # --- port API ------------------------------------------------------------

    def health(self) -> bool:
        try:
            self._request("GET", "/api/method/ping")
            return True
        except Exception:
            return False

    def create_sales_invoice(self, request: InvoiceRequest) -> InvoiceResult:
        existing = self.find_invoice_by_reference(request.reference)
        if existing is not None:
            return existing

        self._ensure_customer(request.customer_name, request.customer_email)
        item_code = self._ensure_item(request.title)

        payload = {
            "customer": request.customer_name,
            "currency": request.currency,
            "po_no": request.reference,
            "items": [
                {
                    "item_code": item_code,
                    "item_name": request.title[:140],
                    "description": request.title,
                    "qty": 1,
                    "rate": float(request.amount),
                }
            ],
        }
        if self._settings.erpnext_company:
            payload["company"] = self._settings.erpnext_company

        response = self._request("POST", "/api/resource/Sales Invoice", json=payload)
        data = response.json()["data"]
        invoice_id = data["name"]

        if self._settings.erpnext_submit_invoice:
            self._try_submit(invoice_id)

        return self._read_invoice(invoice_id) or _to_result(data)

    def find_invoice_by_reference(self, reference: str) -> InvoiceResult | None:
        params = {
            "filters": json.dumps([["po_no", "=", reference]]),
            "fields": json.dumps(["name", "status", "grand_total", "outstanding_amount"]),
            "limit_page_length": 1,
        }
        response = self._request("GET", "/api/resource/Sales Invoice", params=params)
        rows = response.json().get("data", [])
        return _to_result(rows[0]) if rows else None

    def get_invoice(self, invoice_id: str) -> InvoiceResult | None:
        return self._read_invoice(invoice_id)

    # --- helpers -------------------------------------------------------------

    def _read_invoice(self, invoice_id: str) -> InvoiceResult | None:
        try:
            response = self._request("GET", f"/api/resource/Sales Invoice/{invoice_id}")
        except ERPNextResponseError:
            return None
        return _to_result(response.json()["data"])

    def _ensure_customer(self, name: str, email: str | None) -> None:
        if self._exists("Customer", name):
            return
        body: dict = {"customer_name": name, "customer_type": "Company"}
        if email:
            body["email_id"] = email
        try:
            self._request("POST", "/api/resource/Customer", json=body)
        except ERPNextResponseError:
            # Lost race / already exists -> tolerate.
            if not self._exists("Customer", name):
                raise

    def _ensure_item(self, title: str) -> str:
        item_code = self._settings.erpnext_default_item
        if self._exists("Item", item_code):
            return item_code
        body = {
            "item_code": item_code,
            "item_name": item_code,
            "item_group": "Services",
            "stock_uom": "Nos",
            "is_stock_item": 0,
            "is_sales_item": 1,
        }
        try:
            self._request("POST", "/api/resource/Item", json=body)
        except ERPNextResponseError:
            if not self._exists("Item", item_code):
                raise
        return item_code

    def _exists(self, doctype: str, name: str) -> bool:
        try:
            self._request("GET", f"/api/resource/{doctype}/{name}")
            return True
        except ERPNextResponseError:
            return False

    def _try_submit(self, invoice_id: str) -> None:
        # Submit by transitioning docstatus 0 -> 1 (Frappe's REST PUT runs .submit()).
        # Verified against ERPNext v15. A draft is still a valid result, so never
        # fail creation on submit — log instead of swallowing.
        try:
            self._request(
                "PUT", f"/api/resource/Sales Invoice/{invoice_id}", json={"docstatus": 1}
            )
        except ERPNextError as exc:
            logger.warning("Could not submit Sales Invoice %s: %s", invoice_id, exc)


def _to_result(data: dict) -> InvoiceResult:
    return InvoiceResult(
        invoice_id=data["name"],
        status=data.get("status", "Draft"),
        grand_total=_decimal(data.get("grand_total")),
        outstanding_amount=_decimal(data.get("outstanding_amount")),
    )


def _decimal(value) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _error_text(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:500]
    for key in ("exception", "message", "_error_message"):
        if key in body:
            return str(body[key])[:500]
    return json.dumps(body)[:500]
