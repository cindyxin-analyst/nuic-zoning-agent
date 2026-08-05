from __future__ import annotations

import logging

import pytest

from src.api import create_app
from src.knowledge_runtime import (
    DOCUMENT_ID, KnowledgeRuntimeError, ingest_regulatory_document,
)
from src.settings import Settings


def _missing_runtime(monkeypatch, tmp_path, environment):
    monkeypatch.setenv("NUIC_ENVIRONMENT", environment)
    monkeypatch.setenv("NUIC_STORAGE_MODE", "local")
    monkeypatch.setenv("KNOWLEDGE_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("KNOWLEDGE_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.delenv("NUIC_ENFORCE_KNOWLEDGE_STARTUP", raising=False)


def test_test_environment_missing_artifact_allows_app_creation(monkeypatch, tmp_path):
    _missing_runtime(monkeypatch, tmp_path, "test")
    assert create_app().title == "NUIC Zoning Agent"


def test_production_missing_artifact_fails_closed(monkeypatch, tmp_path):
    _missing_runtime(monkeypatch, tmp_path, "production")
    with pytest.raises(KnowledgeRuntimeError, match="ingest_regulatory_document"):
        create_app()


def test_production_valid_offline_artifact_starts(monkeypatch, tmp_path):
    _missing_runtime(monkeypatch, tmp_path, "production")
    settings = Settings(
        knowledge_artifact_dir=tmp_path / "artifacts",
        knowledge_index_dir=tmp_path / "index",
    )
    assert ingest_regulatory_document(DOCUMENT_ID, settings=settings)["status"] == "ingested"
    assert create_app().title == "NUIC Zoning Agent"


def test_explicit_true_enforces_even_in_test(monkeypatch, tmp_path):
    _missing_runtime(monkeypatch, tmp_path, "test")
    with pytest.raises(KnowledgeRuntimeError):
        create_app(enforce_knowledge_runtime=True)


def test_explicit_false_bypasses_even_in_production(monkeypatch, tmp_path):
    _missing_runtime(monkeypatch, tmp_path, "production")
    assert create_app(enforce_knowledge_runtime=False).title == "NUIC Zoning Agent"


@pytest.mark.parametrize(("configured", "raises"), [("true", True), ("false", False)])
def test_environment_override_is_parsed(monkeypatch, tmp_path, configured, raises):
    _missing_runtime(monkeypatch, tmp_path, "test")
    monkeypatch.setenv("NUIC_ENFORCE_KNOWLEDGE_STARTUP", configured)
    if raises:
        with pytest.raises(KnowledgeRuntimeError):
            create_app()
    else:
        assert create_app().title == "NUIC Zoning Agent"


def test_startup_error_and_logs_do_not_include_secrets(monkeypatch, tmp_path, caplog):
    _missing_runtime(monkeypatch, tmp_path, "production")
    sentinel = "startup-secret-sentinel"
    monkeypatch.setenv("SUPABASE_SECRET_KEY", sentinel)
    with caplog.at_level(logging.DEBUG), pytest.raises(KnowledgeRuntimeError) as error:
        create_app()
    assert sentinel not in str(error.value)
    assert sentinel not in caplog.text
