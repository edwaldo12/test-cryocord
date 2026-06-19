"""Demonstrates safe handling of secrets through environment variables:
loaded from the env, typed as SecretStr, and never leaked via repr/str/dump."""

from __future__ import annotations

from pydantic import SecretStr

from app.infrastructure.config import Settings

SECRET = "super-secret-value-123"
KEY = "api-key-456"


def test_secrets_are_loaded_from_environment(monkeypatch):
    monkeypatch.setenv("ERPNEXT_API_KEY", KEY)
    monkeypatch.setenv("ERPNEXT_API_SECRET", SECRET)
    settings = Settings(_env_file=None)

    assert isinstance(settings.erpnext_api_secret, SecretStr)
    assert settings.erpnext_api_secret.get_secret_value() == SECRET
    assert settings.erpnext_api_key.get_secret_value() == KEY


def test_secret_value_never_leaks_in_repr_str_or_dump():
    settings = Settings(_env_file=None, erpnext_api_key=KEY, erpnext_api_secret=SECRET)

    # The raw value must not appear anywhere it could be logged/serialized.
    assert SECRET not in repr(settings)
    assert SECRET not in str(settings)
    assert SECRET not in str(settings.model_dump())
    assert SECRET not in settings.model_dump_json()
    # Only the masked form is exposed.
    assert "**" in repr(settings.erpnext_api_secret)
