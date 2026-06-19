"""Typed application settings sourced from environment variables / .env.

Secrets use ``SecretStr`` so they are never accidentally logged or serialized.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "CRM ERPNext Integration"
    environment: str = "development"
    log_level: str = "INFO"
    cors_allow_origins: list[str] = ["*"]

    # Persistence
    database_url: str = "sqlite:///./crm.db"

    # ERPNext integration
    erpnext_mode: str = "mock"  # "mock" | "real"
    erpnext_url: str = "http://localhost:8080"
    erpnext_api_key: SecretStr = SecretStr("")
    erpnext_api_secret: SecretStr = SecretStr("")
    erpnext_company: str = "My Company"
    erpnext_default_item: str = "CRM Service"
    erpnext_timeout_seconds: float = 10.0
    erpnext_submit_invoice: bool = True

    # Outbox worker
    run_worker_in_process: bool = True
    outbox_poll_interval_seconds: float = 3.0
    outbox_batch_size: int = 20
    outbox_max_attempts: int = 5
    outbox_backoff_base_seconds: float = 5.0
    outbox_backoff_factor: float = 3.0
    outbox_backoff_max_seconds: float = 600.0
    # Visibility timeout: a job stuck PROCESSING longer than this (e.g. worker
    # crashed mid-flight) is reclaimed. Safe because invoice creation is
    # idempotent on the contract reference.
    outbox_lease_seconds: float = 60.0

    # Reconciliation
    reconcile_interval_seconds: float = 300.0

    # Provider sandboxes (e-signature + payment)
    # When the *_url settings are empty the CRM uses fast in-process mocks (and
    # the auto_* flags fire the webhook in-process). When a URL is set it calls
    # the standalone Mock Providers server, which delivers the webhook over HTTP
    # back to CRM_PUBLIC_URL (so auto_* is ignored in that mode).
    esign_provider_url: str = ""
    payment_gateway_url: str = ""
    crm_public_url: str = "http://localhost:8000"
    esign_auto_sign: bool = True
    payment_auto_capture: bool = True

    @property
    def erpnext_is_real(self) -> bool:
        return self.erpnext_mode.lower() == "real"


@lru_cache
def get_settings() -> Settings:
    return Settings()
