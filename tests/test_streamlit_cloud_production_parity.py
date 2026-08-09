from __future__ import annotations

import json
from hashlib import sha256
import os
from pathlib import Path

import pytest

from src.current_property_state import (
    attach_development_analysis,
    build_current_property_state,
    conversation_projection,
    load_current_property_state,
    store_current_property_state,
)
from src.runtime_environment import RuntimeBootstrapError
from src.conversation.streamlit_adapter import handle_property_followup_submission
from src.schemas.source_manager import SourceManagerRole
from src.source_manager.permissions import capability_names, resolve_current_user
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.service import SourceManagerService
from tests.test_cloud_runtime_regressions import _publish_valid_runtime
from tests.test_storage_backend import MemorySupabase


def test_clean_cloud_checkout_hydrates_before_service_and_creates_writable_roots(tmp_path, monkeypatch):
    backend = MemorySupabase()
    _publish_valid_runtime(backend, tmp_path / "published")
    cache = tmp_path / "empty-cloud-cache"
    monkeypatch.setenv("NUIC_CACHE_DIR", str(cache))
    service = SourceManagerService(SourceManagerRepository(storage_backend=backend))
    root = service.repository.path.parent.parent
    assert root.parent == cache
    assert service.repository.path.is_file()
    for relative in (
        "storage/source_manager/staging", "storage/source_manager/artifacts",
        "storage/source_manager/test_indexes", "storage/source_manager/uploads",
        "storage/tmp/uploads",
    ):
        assert (root / relative).is_dir()
    assert service.repository.cloud_diagnostics()["production_index_hydrated"] is True


def test_cloud_hydration_atomic_replace_keeps_temp_file_until_replace(tmp_path, monkeypatch):
    backend = MemorySupabase()
    _publish_valid_runtime(backend, tmp_path / "published")
    manifest = json.loads(backend.objects["runtime/manifest.json"])
    cache = tmp_path / "completely-empty-cloud-cache"
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("NUIC_STORAGE_MODE", "supabase")
    monkeypatch.setenv("NUIC_CACHE_DIR", str(cache))
    original_replace = os.replace
    observed_temps = []

    def assert_source_exists(source, destination):
        source_path = Path(source)
        if source_path.suffix == ".tmp":
            assert source_path.is_file()
            assert source_path.parent == Path(destination).parent
            observed_temps.append(source_path.name)
        return original_replace(source, destination)

    monkeypatch.setattr(os, "replace", assert_source_exists)
    service = SourceManagerService(SourceManagerRepository(storage_backend=backend))
    root = service.repository.path.parent.parent
    registry_path = root / "data/zoning_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    index_path = root / registry["source_manager"]["production_index"]["path"]
    index_manifest = next(
        item for item in manifest["files"] if item["path"].endswith("zoning_chunks.sqlite3")
    )
    assert observed_temps
    assert registry_path.is_file()
    assert index_path.is_file()
    assert sha256(index_path.read_bytes()).hexdigest() == index_manifest["sha256"]
    for relative in (
        "storage/source_manager/staging",
        "storage/source_manager/artifacts",
        "storage/source_manager/test_indexes",
    ):
        assert (root / relative).is_dir()
    assert (root / "storage/source_manager/operation_errors.jsonl").parent.is_dir()


def test_manifest_missing_referenced_index_keeps_source_manager_registry_available(tmp_path, monkeypatch):
    backend = MemorySupabase()
    _publish_valid_runtime(backend, tmp_path / "published")
    manifest = json.loads(backend.objects["runtime/manifest.json"])
    index_item = next(item for item in manifest["files"] if item["path"].endswith("zoning_chunks.sqlite3"))
    backend.objects.pop(index_item.get("object_path") or f"runtime/files/{index_item['path']}")
    cache = tmp_path / "empty"
    monkeypatch.setenv("NUIC_CACHE_DIR", str(cache))
    repository = SourceManagerRepository(storage_backend=backend)
    assert repository.degraded_mode is True
    assert not list(cache.rglob("*.sqlite3"))


@pytest.mark.parametrize("branch", [
    "full_development", "base_only", "non_rdp", "extraction_unavailable",
    "overlay_timeout", "no_redevelopment_plan",
])
def test_every_analysis_branch_writes_lookup_state(branch):
    result = {
        "location": {"input_address": "1 Test St", "matched_address": "1 Test St"},
        "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
        "redevelopment_plan": {"plan": None}, "overlays": [],
        "historic_district": None, "warnings": [],
    }
    if branch == "overlay_timeout":
        result["warnings"] = ["Palisade Preservation Overlay could not be checked: timeout"]
    if branch == "full_development":
        result["development_analysis"] = {"sources": [{"document_id": "ldo"}], "development_options": {"conservative": {"units": 1}}}
    state = build_current_property_state("1 Test St", result)
    session = {}
    store_current_property_state(session, state)
    restored = load_current_property_state(session)
    assert restored.lookup_ready is True
    assert restored.base_zoning["zone"] == "R-1"
    assert conversation_projection(restored)["zoning_context"]["base_zoning"]["zone"] == "R-1"


def test_reruns_preserve_state_and_analysis_updates_readiness():
    result = {
        "location": {"input_address": "1 Test St", "matched_address": "1 Test St"},
        "base_zoning": {"zone": "R-1"}, "redevelopment_plan": {"plan": None},
        "overlays": [], "historic_district": None,
        "warnings": ["Overlay lookup unresolved"],
    }
    session = {}
    store_current_property_state(session, build_current_property_state("1 Test St", result))
    for _ in range(3):
        assert load_current_property_state(session).base_zoning["zone"] == "R-1"
    updated = attach_development_analysis(session, {
        "sources": [{"document_id": "ldo"}],
        "development_options": {"conservative": {"units": 1}},
    })
    assert updated.lookup_ready and updated.rules_ready
    assert not updated.feasibility_ready
    assert updated.missing_feasibility_inputs == [
        "Re-run Analyze Property with the current calculation model"
    ]


def test_base_zoning_only_analyze_rerun_then_inquire_uses_same_state():
    result = {
        "location": {"input_address": "1 Test St", "matched_address": "1 Test St"},
        "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
        "redevelopment_plan": {"plan": None},
        "overlays": [],
        "historic_district": None,
        "warnings": ["Detailed rule extraction is unavailable."],
    }
    session = {}
    store_current_property_state(session, build_current_property_state("1 Test St", result))
    # A Streamlit rerun retains session state but has no pre-created legacy
    # conversation keys.  The submission handler must derive them one-way.
    updated, response = handle_property_followup_submission(
        "What is the current zoning?", session, message_id="base-only"
    )
    assert updated.zoning_context["base_zoning"]["zone"] == "R-1"
    assert "R-1" in response.answer
    assert load_current_property_state(session).base_zoning["zone"] == "R-1"


def test_missing_property_state_returns_ui_status_instead_of_raising():
    session = {}
    assert handle_property_followup_submission("What is the zoning?", session) is None
    assert session["property_followup_error"] == "Analyze a property first."


def test_production_trusted_mode_and_default_public_capabilities(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("SOURCE_MANAGER_ENABLED", "1")
    monkeypatch.setenv("NUIC_TRUST_PRIVATE_APP_VIEWERS", "true")
    monkeypatch.setenv("NUIC_APP_SURFACE", "private_source_manager")
    monkeypatch.setenv("NUIC_PRIVATE_APP_CONFIRMED", "true")
    trusted = resolve_current_user()
    assert trusted.role is SourceManagerRole.SYSTEM_ADMINISTRATOR
    assert "verification_and_testing" in capability_names(trusted)
    monkeypatch.setenv("NUIC_TRUST_PRIVATE_APP_VIEWERS", "false")
    viewer = resolve_current_user()
    assert viewer.role is SourceManagerRole.VIEWER
    assert capability_names(viewer) == (
        "analyze_property", "ask_follow_up", "view_supporting_sources", "view_public_source_library"
    )


def test_streamlit_secrets_boolean_enables_trusted_private_mode(monkeypatch):
    import streamlit as st

    for key in ("NUIC_ENVIRONMENT", "SOURCE_MANAGER_ENABLED", "NUIC_TRUST_PRIVATE_APP_VIEWERS", "NUIC_APP_SURFACE", "NUIC_PRIVATE_APP_CONFIRMED"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(st, "secrets", {
        "NUIC_ENVIRONMENT": "production",
        "SOURCE_MANAGER_ENABLED": 1,
        "NUIC_TRUST_PRIVATE_APP_VIEWERS": True,
        "NUIC_APP_SURFACE": "private_source_manager",
        "NUIC_PRIVATE_APP_CONFIRMED": True,
    })
    assert resolve_current_user().is_trusted_private_viewer is True
