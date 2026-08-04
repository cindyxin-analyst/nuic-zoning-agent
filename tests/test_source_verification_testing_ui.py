from __future__ import annotations

import ast
from pathlib import Path


UI_PATH = Path("src/ui/pages/source_manager.py")
UI = UI_PATH.read_text(encoding="utf-8")
TREE = ast.parse(UI)


def _verification_source() -> str:
    node = next(item for item in TREE.body if isinstance(item, ast.FunctionDef) and item.name == "_verification")
    return ast.get_source_segment(UI, node) or ""


def test_test_address_label_not_rendered():
    assert '"Test Address"' not in _verification_source()


def test_test_address_input_not_rendered():
    source = _verification_source()
    assert "test_address" not in source
    assert "source_address_test_input" not in source


def test_test_source_with_address_button_not_rendered():
    assert "Test This Source With an Address" not in _verification_source()


def test_address_test_help_and_result_not_rendered():
    source = _verification_source()
    assert "address_test" not in source
    assert "source_address_test_result" not in source


def test_core_verification_controls_still_rendered():
    source = _verification_source()
    for label in (
        "Source for testing", "Validate Source", "Build Test Index", "Run Source Tests",
    ):
        assert label in source


def test_manual_activation_controls_not_rendered():
    source = _verification_source()
    assert "I confirm this tested source should be activated" not in source
    assert 'button("Activate Source"' not in source
    assert 'button("Rebuild Production Index"' not in source


def test_run_source_tests_does_not_require_address_and_persists():
    source = _verification_source()
    assert "run_source_automated_tests" in source
    assert "last_source_test_result" in source
    assert "test_address" not in source


def test_run_source_tests_still_uses_deterministic_retrieval():
    service = Path("src/source_manager/service.py").read_text(encoding="utf-8")
    assert "retrieval_source_specific" in service
    assert "test_index_search" in service
    assert "test_address" not in service[service.index("def run_source_automated_tests"):service.index("def test_with_property_context")]


def test_old_address_session_keys_do_not_affect_page():
    source = _verification_source()
    for key in ("source_test_address", "source_address_test_input", "source_address_test_result", "source_address_test_error"):
        assert key not in source


def test_no_duplicate_explicit_widget_keys():
    source = _verification_source()
    keys = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg == "key" and isinstance(keyword.value, ast.Constant):
                    keys.append(keyword.value.value)
    assert len(keys) == len(set(keys))


def test_no_empty_address_test_container_and_component_tree_stable():
    source = _verification_source()
    assert "st.empty(" not in source
    assert "st.container(" not in source
    assert "st.rerun()" not in source
