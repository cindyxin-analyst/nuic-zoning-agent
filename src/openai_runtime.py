from __future__ import annotations

from hashlib import sha256
from typing import Any

from src.settings import Settings, get_settings


def key_fingerprint(settings: Settings) -> str | None:
    if not settings.openai_api_key:
        return None
    return sha256(settings.openai_api_key.get_secret_value().encode()).hexdigest()[:8]


def create_configured_openai_client(settings: Settings | None = None):
    from openai import OpenAI
    resolved = settings or get_settings()
    if not resolved.openai_enabled:
        raise RuntimeError("OPENAI_DISABLED")
    if not resolved.openai_api_key:
        raise RuntimeError("OPENAI_KEY_MISSING")
    kwargs: dict[str, Any] = {"api_key": resolved.openai_api_key.get_secret_value(), "timeout": resolved.openai_timeout_seconds, "max_retries": resolved.openai_max_retries}
    if resolved.openai_project_id:
        kwargs["project"] = resolved.openai_project_id
    if resolved.openai_organization_id:
        kwargs["organization"] = resolved.openai_organization_id
    return OpenAI(**kwargs)


def classify_openai_error(exc: Exception) -> str:
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    if name == "AuthenticationError" or status == 401:
        return "OPENAI_AUTHENTICATION_FAILED"
    if name == "PermissionDeniedError" or status == 403:
        return "OPENAI_PERMISSION_DENIED"
    if name == "NotFoundError" or status == 404:
        return "OPENAI_MODEL_NOT_AVAILABLE"
    if name == "RateLimitError" or status == 429:
        return "OPENAI_RATE_LIMITED"
    if name in {"APITimeoutError", "TimeoutError"} or status == 408:
        return "OPENAI_TIMEOUT"
    return "OPENAI_API_ERROR"


def safe_openai_health(settings: Settings | None = None) -> dict[str, Any]:
    resolved = settings or get_settings()
    return {"enabled": resolved.openai_enabled, "configured": bool(resolved.openai_api_key),
            "primary_model_configured": bool(resolved.openai_primary_model),
            "fallback_model_configured": bool(resolved.openai_fallback_model),
            "last_safe_status": "not_checked", "last_check_time": None}
