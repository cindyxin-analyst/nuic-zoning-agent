"""Public, secret-free deployment identity for production diagnostics."""

from __future__ import annotations

import os


COMMIT_ENV_KEYS = (
    "COMMIT_SHA",
    "GIT_COMMIT",
    "SOURCE_VERSION",
    "RENDER_GIT_COMMIT",
    "VERCEL_GIT_COMMIT_SHA",
)


def public_deployment_version() -> dict[str, str]:
    commit = next(
        (os.environ[key].strip() for key in COMMIT_ENV_KEYS if os.environ.get(key, "").strip()),
        "unknown",
    )
    try:
        from src.runtime_context import get_runtime_context

        runtime = get_runtime_context().runtime_version or "unknown"
    except Exception:
        runtime = "unknown"
    return {"deployed_commit_sha": commit, "active_runtime_version": str(runtime)}
