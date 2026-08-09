from __future__ import annotations

import json
import sqlite3

import pytest
import requests

import streamlit_app
from src.agent.demo_orchestrator import LAYER_CONFIGS, retrieve_live_zoning_context
from src.schemas.source_manager import SourceManagerRole
from src.source_manager.permissions import auth_configuration_errors, resolve_current_user
from src.source_manager.repository import SourceManagerRepository
from src.source_manager.permissions import SourceManagerIdentity
from src.ui.pages import source_manager as source_manager_page
from tests.test_storage_backend import MemorySupabase
from src.runtime_environment import RuntimeBootstrapError


def _publish_valid_runtime(backend, root):
    registry = json.loads(open("data/zoning_registry.json", encoding="utf-8").read())
    index_relative = "storage/source_manager/production_indexes/cloud/zoning_chunks.sqlite3"
    index = root / index_relative
    index.parent.mkdir(parents=True)
    connection = sqlite3.connect(index)
    connection.execute("CREATE VIRTUAL TABLE zoning_chunks USING fts5(document_id UNINDEXED, text)")
    connection.execute("INSERT INTO zoning_chunks VALUES ('jersey_city_ldo', 'zoning')")
    connection.commit(); connection.close()
    registry.setdefault("source_manager", {})["production_index"] = {
        "version": "cloud", "document_ids": [], "path": index_relative,
    }
    target = root / "data" / "zoning_registry.json"
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(registry), encoding="utf-8")
    backend.push_runtime_bundle(root)


def test_trusted_private_viewer_defaults_fail_closed(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("NUIC_AUTH_MODE", "disabled")
    monkeypatch.delenv("NUIC_TRUST_PRIVATE_APP_VIEWERS", raising=False)
    assert resolve_current_user().role is SourceManagerRole.VIEWER


def test_cloud_failure_uses_canonical_fallback_without_second_fatal_resolution(monkeypatch):
    from src import runtime_context
    from src.runtime_environment import RuntimeBootstrapStatus, ensure_bundled_canonical_runtime

    root, index = ensure_bundled_canonical_runtime()
    status = RuntimeBootstrapStatus(
        False, True, True, True, True, True, False, True, str(index),
        "runtime-fdd434acb4d5", None, True, False, "safe-reference", "restoring", root,
    )
    monkeypatch.setattr("src.runtime_environment.bootstrap_runtime_nonfatal", lambda: status)
    monkeypatch.setattr("src.runtime_environment.runtime_project_root", lambda: (_ for _ in ()).throw(RuntimeBootstrapError("must not run")))
    context = runtime_context.get_runtime_context()
    assert context.property_analysis_ready is True
    assert context.cloud_runtime_ready is False
    assert context.analysis_fallback_ready is True
    assert context.runtime_source == "bundled_fallback"


def test_bootstrap_initialize_failure_is_non_reentrant_and_uses_canonical_fallback(monkeypatch):
    from src import runtime_environment
    from src.storage_backend import StorageConfig

    class FailingBackend:
        mode = "supabase"
        initialize_calls = 0

        def initialize(self):
            self.initialize_calls += 1
            raise RecursionError("simulated response-header recursion")

    backend = FailingBackend()
    config = StorageConfig(mode="supabase", supabase_url="https://example.supabase.co",
                           supabase_secret_key="secret", bucket="private")
    runtime_environment.clear_runtime_project_root_cache()
    monkeypatch.setattr(runtime_environment.StorageConfig, "from_sources", lambda: config)
    monkeypatch.setattr(runtime_environment, "create_storage_backend", lambda _config: backend)
    status = runtime_environment.bootstrap_runtime_nonfatal()

    assert backend.initialize_calls == 1
    assert status.cloud_runtime_healthy is False
    assert status.analysis_fallback_ready is True
    assert status.runtime_root is not None
    runtime_environment.clear_runtime_project_root_cache()


def test_failure_logging_does_not_resolve_runtime_or_initialize_storage(monkeypatch, tmp_path):
    from src.source_manager import errors

    calls = []
    monkeypatch.setattr(errors, "operation_error_path", lambda: tmp_path / "operation-errors.jsonl")
    monkeypatch.setattr(
        "src.runtime_environment.runtime_project_root",
        lambda: calls.append("runtime") or (_ for _ in ()).throw(AssertionError("must not bootstrap")),
    )
    errors.record_operation_error(RuntimeError("bootstrap failure"), operation="bootstrap_runtime_nonfatal")
    assert calls == []


def test_same_missing_runtime_is_not_repaired_again_during_cooldown(tmp_path, monkeypatch):
    from src import runtime_environment

    backend = MemorySupabase()
    root = tmp_path / "published"
    _publish_valid_runtime(backend, root)
    manifest = json.loads(backend.objects["runtime/manifest.json"])
    missing = next(item for item in manifest["files"] if item["path"].endswith("zoning_chunks.sqlite3"))
    backend.objects.pop(missing["object_path"])
    attempts = []
    monkeypatch.setenv("NUIC_RUNTIME_REPAIR_COOLDOWN_SECONDS", "300")
    monkeypatch.setattr(runtime_environment, "_repair_missing_production_index", lambda *_a: attempts.append(1) or (_ for _ in ()).throw(RuntimeError("repair failed")))
    config = backend.config
    config = type(config)(mode=config.mode, supabase_url=config.supabase_url, supabase_secret_key=config.supabase_secret_key,
                          bucket=config.bucket, cache_dir=tmp_path / "cache")
    runtime_environment._REPAIR_FAILURES.clear()
    with pytest.raises(RuntimeBootstrapError):
        runtime_environment.prepare_cloud_runtime(backend, config)
    with pytest.raises(RuntimeBootstrapError, match="cooldown"):
        runtime_environment.prepare_cloud_runtime(backend, config)
    assert attempts == [1]


def test_trusted_private_viewer_receives_full_operator_role(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("NUIC_AUTH_MODE", "disabled")
    monkeypatch.setenv("NUIC_TRUST_PRIVATE_APP_VIEWERS", "true")
    monkeypatch.setenv("NUIC_APP_SURFACE", "private_source_manager")
    monkeypatch.setenv("NUIC_PRIVATE_APP_CONFIRMED", "true")
    identity = resolve_current_user()
    assert identity.role is SourceManagerRole.SYSTEM_ADMINISTRATOR
    assert identity.is_trusted_private_viewer
    assert not any("Trusted" in item for item in auth_configuration_errors())


def test_public_app_cannot_enable_trusted_operator_writes(monkeypatch):
    monkeypatch.setenv("NUIC_ENVIRONMENT", "production")
    monkeypatch.setenv("SOURCE_MANAGER_ENABLED", "true")
    monkeypatch.setenv("NUIC_TRUST_PRIVATE_APP_VIEWERS", "true")
    monkeypatch.setenv("NUIC_APP_SURFACE", "public_property")
    monkeypatch.setenv("NUIC_PRIVATE_APP_CONFIRMED", "true")
    identity = resolve_current_user()
    assert identity.role is SourceManagerRole.VIEWER
    assert any("forbidden on the public" in item for item in auth_configuration_errors())


def test_cloud_public_and_trusted_operator_tab_sets(monkeypatch):
    labels_seen = []

    class Tab:
        def __enter__(self): return self
        def __exit__(self, *_args): return False

    class St:
        def tabs(self, labels):
            labels_seen.append(labels)
            return [Tab() for _ in labels]

    monkeypatch.setattr(source_manager_page, "st", St())
    for name in ("_library", "_add_source", "_submission_status", "_review", "_verification", "_history"):
        monkeypatch.setattr(source_manager_page, name, lambda *_args: None)
    viewer = SourceManagerIdentity(None, "Public", SourceManagerRole.PUBLIC_CONTRIBUTOR, False, "disabled")
    operator = SourceManagerIdentity(
        "trusted", "Operator", SourceManagerRole.SYSTEM_ADMINISTRATOR, True,
        "trusted_private_app_viewer", is_trusted_private_viewer=True,
    )
    source_manager_page._render_source_manager_workspace(object(), viewer)
    source_manager_page._render_source_manager_workspace(object(), operator)
    assert labels_seen[0] == ["Source Library", "Add New Source", "Submission Status"]
    assert labels_seen[1] == [
        "Source Library", "Add New Source", "Review Queue",
        "Verification & Testing", "Version History & Audit Log",
    ]


def test_missing_cloud_manifest_keeps_source_registry_available_without_publishing(tmp_path, monkeypatch):
    backend = MemorySupabase()
    cache = tmp_path / "runtime"
    monkeypatch.setenv("NUIC_CACHE_DIR", str(cache))
    repository = SourceManagerRepository(storage_backend=backend)
    assert repository.degraded_mode is True
    assert repository.cloud_initialized is False
    assert repository.path.is_file()
    assert "runtime/manifest.json" not in backend.objects


def test_persisted_cloud_sources_merge_with_canonical_seed(tmp_path, monkeypatch):
    backend = MemorySupabase()
    backend.sources["cloud_source"] = {
        "document_id": "cloud_source",
        "document_title": "Cloud source",
        "document_type": "ordinance",
        "source_type": "official",
        "ingestion_type": "html",
        "document_url": "https://example.test/source",
        "legal_status": "effective",
        "last_verified": "2026-08-03",
        "amendment_ids": [],
        "status": "active",
    }
    _publish_valid_runtime(backend, tmp_path / "published")
    monkeypatch.setenv("NUIC_CACHE_DIR", str(tmp_path / "runtime"))
    repository = SourceManagerRepository(storage_backend=backend)
    documents = repository.load()["documents"]
    assert "jersey_city_ldo" in documents
    assert documents["cloud_source"]["document_title"] == "Cloud source"


def test_current_property_state_preserves_partial_verified_context():
    result = {
        "location": {"matched_address": "1 Test St", "input_address": "1 Test St"},
        "base_zoning": {"zone": "R-1", "name": "Neighborhood Housing"},
        "redevelopment_plan": {"plan": None},
        "historic_district": None,
        "overlays": [],
        "warnings": ["Palisade Preservation Overlay could not be checked: timeout"],
    }
    state = streamlit_app._build_current_property_state("1 Test St", result)
    assert state["zoning_context"]["base_zoning"]["zone"] == "R-1"
    assert state["unresolved_checks"] == result["warnings"]


def test_address_bound_clear_removes_canonical_property_state(monkeypatch):
    class St:
        session_state = {
            streamlit_app.CURRENT_PROPERTY_STATE_KEY: {"normalized_address": "old"},
            "zoning_result": {"base_zoning": {"zone": "R-1"}},
        }

    monkeypatch.setattr(streamlit_app, "st", St())
    streamlit_app._clear_property_specific_state()
    assert streamlit_app.CURRENT_PROPERTY_STATE_KEY not in St.session_state
    assert "zoning_result" not in St.session_state


def test_overlay_timeout_is_bounded_and_preserves_base_zoning():
    class Response:
        def __init__(self, payload): self.payload = payload
        def raise_for_status(self): return None
        def json(self): return self.payload

    class Session:
        def __init__(self): self.overlay_attempts = 0
        def get(self, url, *, params, timeout):
            if "GeocodeServer" in url:
                return Response({"candidates": [{"address": "1 Test St", "score": 99, "location": {"x": -74.05, "y": 40.74}}]})
            layer = next(item for item in LAYER_CONFIGS if item["url"] in url)
            if layer["key"] == "palisade_preservation_overlay":
                self.overlay_attempts += 1
                raise requests.Timeout("timeout")
            if layer["key"] == "base_zoning":
                return Response({"features": [{"attributes": {"ZONE": "R-1", "NAME": "Neighborhood Housing", "REPLAN": "No"}}]})
            return Response({"features": []})

    session = Session()
    result = retrieve_live_zoning_context("1 Test St", session=session)
    assert session.overlay_attempts == 2
    assert result["base_zoning"]["zone"] == "R-1"
    assert result["spatial_query_status"]["palisade_preservation_overlay"] == "query_failed"
    assert any("Palisade Preservation Overlay" in item for item in result["warnings"])
