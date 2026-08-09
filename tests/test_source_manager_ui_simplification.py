from __future__ import annotations

from pathlib import Path


def test_upload_success_copy_is_short_and_does_not_expose_draft_internals():
    page = Path("src/ui/pages/source_manager.py").read_text(encoding="utf-8")
    assert 'st.success("Source uploaded successfully.")' in page
    for removed in (
        "The production source runtime is temporarily being restored.",
        "New submissions can be saved and processed, but activation may be delayed.",
        "Automatic processing started...",
        "Automatic processing could not be completed.",
        "The uploaded source has been preserved.",
        "Processing completed. Activation is temporarily delayed.",
        "Draft source created successfully.",
        "The source is saved but is not available to the Agent.",
    ):
        assert removed not in page


def test_upload_processing_failure_keeps_public_success_copy(monkeypatch):
    from src.ui.pages import source_manager as page

    shown = []
    monkeypatch.setattr(page.st, "success", shown.append)
    monkeypatch.setattr(page, "human_friendly_error", lambda *_a, **_k: ("safe", "reference123"))

    class FailingService:
        def run_public_submission_pipeline(self, _document_id):
            raise RuntimeError("processing failed")

    page._render_upload_result(FailingService(), None, {"document_id": "draft-1"})
    assert shown == ["Source uploaded successfully."]


def test_submission_status_uses_public_friendly_labels():
    from src.ui.pages import source_manager as page

    assert page._public_submission_status_label({"processing_status": "awaiting_runtime_publication"}) == "Awaiting Activation"
    assert page._public_submission_status_label({"processing_status": "failed"}) == "Processing Issue"

import ast
from pathlib import Path


UI_PATH = Path("src/ui/pages/source_manager.py")
UI = UI_PATH.read_text(encoding="utf-8")
TREE = ast.parse(UI)


def function_source(name: str) -> str:
    node = next(item for item in TREE.body if isinstance(item, ast.FunctionDef) and item.name == name)
    return ast.get_source_segment(UI, node) or ""


def test_manual_activation_controls_not_rendered():
    source = function_source("_verification")
    assert "I confirm this tested source should be activated" not in source
    assert 'button("Activate Source"' not in source
    assert 'button("Rebuild Production Index"' not in source
    assert "activate_confirmation" not in source


def test_verification_buttons_still_rendered():
    source = function_source("_verification")
    for label in ("Validate Source", "Build Test Index", "Run Source Tests"):
        assert label in source


def test_automatic_activation_still_uses_existing_service():
    service = Path("src/source_manager/service.py").read_text(encoding="utf-8")
    pipeline = service[service.index("def run_automatic_pipeline"):service.index("def search_activated_source")]
    assert "source_manager_auto_activate_on_pass" in pipeline
    assert "self.activate(" in pipeline
    assert "def activate_tested_source" in service


def test_source_library_renders_all_current_sources_without_query():
    source = function_source("_library")
    assert "rows = service.library()" in source
    assert "for item in rows" in source
    assert "filtered" not in source
    assert "query" not in source.casefold()


def test_source_library_query_controls_not_rendered():
    source = function_source("_library")
    for removed in (
        "Search document name", "source_library_search", "source_library_type_filter",
        "source_library_authority_filter", "source_library_area_filter", "multiselect(",
        "Search Document", "Test Retrieval", "Test With Address",
    ):
        assert removed not in source


def test_source_library_lists_all_statuses_without_status_filter():
    source = function_source("_library")
    assert "status_filter" not in source
    assert "display_status" in source
    assert "for item in rows" in source


def test_source_library_empty_state_and_null_values_are_friendly():
    source = function_source("_library")
    assert "No sources are currently registered" in source
    for fallback in ("Not provided", "Unclassified", "Not available"):
        assert fallback in source


def test_library_render_is_read_only_until_explicit_management_action():
    source = function_source("_library")
    prefix = source[:source.index("managed = [item for item in rows")]
    assert "SourceManagerRole.PUBLIC_CONTRIBUTOR" in prefix
    for forbidden in ("search_activated_source", "run_source_automated_tests", "run_automatic_pipeline", "fetch_public_source_url", "OpenAI"):
        assert forbidden not in prefix


def test_old_query_and_activation_session_keys_are_ignored():
    source = function_source("_library") + "\n" + function_source("_verification")
    for key in (
        "source_activation_confirmed", "source_manual_activation_result", "source_rebuild_index_result",
        "source_library_search_query", "source_library_status_filter", "source_library_query_result",
    ):
        assert key not in source


def test_removed_controls_leave_stable_component_tree():
    source = function_source("_library") + "\n" + function_source("_verification")
    assert "st.empty(" not in source
    keys = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            keys.extend(keyword.value.value for keyword in node.keywords if keyword.arg == "key" and isinstance(keyword.value, ast.Constant))
    assert len(keys) == len(set(keys))
