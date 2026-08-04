from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.openai_runtime import classify_openai_error, key_fingerprint, safe_openai_health
from src.settings import Settings


def test_openai_key_loaded_from_canonical_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-company-key-placeholder")
    settings = Settings.from_environment()
    assert settings.openai_api_key.get_secret_value() == "test-company-key-placeholder"


def test_openai_key_secret_not_serialized(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-company-key-placeholder")
    settings = Settings.from_environment()
    assert "test-company-key-placeholder" not in json.dumps(settings.model_dump(mode="json"), default=str)
    assert "test-company-key-placeholder" not in repr(settings)


def test_openai_key_not_in_sample_env():
    for name in (".env.sample", ".env.example"):
        values = [line.split("=", 1)[1] for line in Path(name).read_text(encoding="utf-8").splitlines() if line.startswith("OPENAI_API_KEY=")]
        assert values == [""]


def test_openai_key_not_in_health(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-company-key-placeholder")
    payload = safe_openai_health(Settings.from_environment())
    assert "test-company-key-placeholder" not in json.dumps(payload)


def test_legacy_key_variable_deprecated(monkeypatch):
    monkeypatch.setattr("src.settings._load_local_environment", lambda: None)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_KEY", "legacy-placeholder")
    with pytest.warns(DeprecationWarning):
        settings = Settings.from_environment()
    assert settings.openai_api_key is None


@pytest.mark.parametrize(("name", "status", "expected"), [
    ("AuthenticationError", 401, "OPENAI_AUTHENTICATION_FAILED"),
    ("PermissionDeniedError", 403, "OPENAI_PERMISSION_DENIED"),
    ("NotFoundError", 404, "OPENAI_MODEL_NOT_AVAILABLE"),
    ("APITimeoutError", 408, "OPENAI_TIMEOUT"),
])
def test_openai_failures_classified(name, status, expected):
    exc = type(name, (Exception,), {"status_code": status})("safe")
    assert classify_openai_error(exc) == expected


def test_primary_and_fallback_model_configuration(monkeypatch):
    monkeypatch.setenv("OPENAI_PRIMARY_MODEL", "primary-test-model")
    monkeypatch.setenv("OPENAI_FALLBACK_MODEL", "fallback-test-model")
    settings = Settings.from_environment()
    assert settings.openai_primary_model == "primary-test-model"
    assert settings.openai_fallback_model == "fallback-test-model"


def test_key_fingerprint_does_not_reveal_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-company-key-placeholder")
    fingerprint = key_fingerprint(Settings.from_environment())
    assert len(fingerprint) == 8 and "test-company" not in fingerprint
