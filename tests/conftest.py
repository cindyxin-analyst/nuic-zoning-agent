from __future__ import annotations

import os

import pytest


# Offline tests must not inherit cloud persistence from a developer's .env.
# Backend tests opt into mocked Supabase explicitly with monkeypatch.
os.environ.setdefault("NUIC_STORAGE_MODE", "local")
os.environ.setdefault("NUIC_ENVIRONMENT", "test")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Require explicit opt-in before tests call official live services."""

    if os.getenv("RUN_LIVE_NETWORK_TESTS") == "1":
        return
    skip = pytest.mark.skip(
        reason="Set RUN_LIVE_NETWORK_TESTS=1 to run official live-service tests."
    )
    for item in items:
        if item.get_closest_marker("live_network") is not None:
            item.add_marker(skip)
