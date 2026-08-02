from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from src.confidence import (
    ConfidenceProfile,
    attach_confidence_to_report_payload,
    build_user_facing_confidence,
    confidence_scope_label,
    score_analysis_confidence,
)
from tests.phase12_helpers import confidence_inputs


def test_legacy_assertions_parameter_is_silent_and_fail_closed() -> None:
    _, validation, payload, assertions = confidence_inputs()
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        score_analysis_confidence(validation, payload, regulatory_assertions=assertions)


def test_no_deprecation_warning_on_normal_scoring_path() -> None:
    _, validation, payload, _ = confidence_inputs()
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        score_analysis_confidence(validation, payload)


def test_normal_path_uses_phase11_verified_assertions() -> None:
    _, validation, payload, _ = confidence_inputs()
    result = score_analysis_confidence(validation, payload)
    assert result.internal_score == 100


def test_envelope_user_view_includes_scope_label() -> None:
    _, validation, payload, _ = confidence_inputs()
    view = build_user_facing_confidence(score_analysis_confidence(validation, payload))
    assert view.scope_label == "Development envelope"


def test_full_feasibility_user_view_includes_scope_label() -> None:
    _, validation, payload, _ = confidence_inputs()
    result = score_analysis_confidence(validation, payload, confidence_profile=ConfidenceProfile.FULL_ZONING_FEASIBILITY)
    assert build_user_facing_confidence(result).scope_label == "Full zoning feasibility"


def test_user_view_scope_does_not_expose_numeric_score() -> None:
    _, validation, payload, _ = confidence_inputs()
    dumped = build_user_facing_confidence(score_analysis_confidence(validation, payload)).model_dump()
    assert "scope_label" in dumped
    assert "raw_score" not in dumped
    assert "internal_score" not in dumped
    assert "percentage" not in dumped


def test_report_adapter_includes_scope_but_not_internal_score() -> None:
    _, validation, payload, _ = confidence_inputs()
    result = score_analysis_confidence(validation, payload)
    dumped = attach_confidence_to_report_payload(payload, result).model_dump()
    assert dumped["confidence"]["scope_label"] == "Development envelope"
    assert "raw_score" not in dumped["confidence"]
    assert "internal_score" not in dumped["confidence"]


def test_scope_mapping_is_deterministic() -> None:
    for profile in ConfidenceProfile:
        assert confidence_scope_label(profile) == confidence_scope_label(profile)


def test_normal_ui_entry_points_do_not_pass_legacy_assertions() -> None:
    root = Path(__file__).resolve().parents[1]
    for relative in ("app.py", "streamlit_app.py"):
        assert "regulatory_assertions=" not in (root / relative).read_text(encoding="utf-8")
