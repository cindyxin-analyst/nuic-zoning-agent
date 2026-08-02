from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from src.llm.openai_structured_output import (
    LLMConfigurationError,
    LLMParsedOutputError,
    LLMRequestError,
)
from src.llm.zoning_rules_service import (
    ZONING_RULES_SYSTEM_PROMPT,
    build_zoning_rules_evidence_prompt,
    generate_zoning_rules_from_evidence_package,
)
from src.llm.zoning_rules_validation import (
    ZoningRulesGroundingError,
    validate_zoning_rules_against_evidence_package,
)
from src.schemas.evidence_package import EvidenceChunk, EvidencePackage
from src.schemas.structured_zoning_answer import ZoningTopic
from src.schemas.zoning_rules import ZoningRules


CHUNK_TEXT = "Retail sales are permitted by right in the district."


def make_package() -> EvidencePackage:
    return EvidencePackage(
        address="1 Test Street, Jersey City, NJ",
        evidence_prompt="Use only the retrieved official provisions.",
        requested_topics=[ZoningTopic.PERMITTED_USES],
        chunks=[
            EvidenceChunk(
                chunk_id="chunk-1",
                document_id="doc-1",
                document_title="Official Zoning Code",
                section_title="Permitted Uses",
                page_number=12,
                text=CHUNK_TEXT,
            )
        ],
    )


def base_payload() -> dict[str, Any]:
    return {
        "permitted_uses": ["Retail sales"],
        "conditional_uses": [],
        "bonus_based_rules": [],
        "variance_dependent_rules": [],
        "unknown_rules": [],
        "max_stories": None,
        "max_stories_approval_path": None,
        "max_height_ft": None,
        "max_lot_coverage_pct": None,
        "min_front_setback_ft": None,
        "min_rear_setback_ft": None,
        "min_side_setback_ft": None,
        "parking_rules": [],
        "lot_size_conditions": [],
        "story_limit_tiers": [],
        "frontage_conditions": [],
        "affordable_housing_rules": [],
        "uncertainties": [],
        "source_sections": [
            {
                "chunk_id": "chunk-1",
                "document_id": "doc-1",
                "document_title": "Official Zoning Code",
                "section_title": "Permitted Uses",
                "page_number": 12,
                "supporting_text": CHUNK_TEXT,
                "supports": [
                    {"field": "permitted_uses", "item_index": 0}
                ],
            }
        ],
    }


def make_rules() -> ZoningRules:
    return ZoningRules.model_validate(base_payload())


class FakeResponsesAPI:
    def __init__(self, response: object) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> object:
        self.calls.append(kwargs)
        return self.response


class FakeOpenAIClient:
    def __init__(self, response: object) -> None:
        self.responses = FakeResponsesAPI(response)


def test_valid_zoning_rules_can_be_created() -> None:
    assert make_rules().permitted_uses == ["Retail sales"]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("extra_field",), True),
        (("source_sections", 0, "extra_field"), True),
        (("max_lot_coverage_pct",), 100.1),
        (("max_lot_coverage_pct",), -0.1),
        (("min_front_setback_ft",), -1.0),
        (("max_stories",), 0),
    ],
)
def test_schema_rejects_invalid_values(
    path: tuple[str | int, ...],
    value: object,
) -> None:
    payload = deepcopy(base_payload())
    target: Any = payload
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        ZoningRules.model_validate(payload)


def test_zero_setback_is_valid_when_evidenced() -> None:
    payload = base_payload()
    payload["min_front_setback_ft"] = 0.0
    payload["source_sections"][0]["supports"].append(
        {"field": "min_front_setback_ft", "item_index": None}
    )
    assert ZoningRules.model_validate(payload).min_front_setback_ft == 0


@pytest.mark.parametrize(
    ("field", "condition"),
    [
        (
            "lot_size_conditions",
            {
                "condition": "Large lots",
                "requirement": "Minimum area",
                "min_lot_area_sq_ft": 5000.0,
                "max_lot_area_sq_ft": 4000.0,
                "approval_path": "permitted_by_right",
            },
        ),
        (
            "frontage_conditions",
            {
                "condition": "Wide lots",
                "requirement": "Minimum frontage",
                "min_frontage_ft": 50.0,
                "max_frontage_ft": 40.0,
                "approval_path": "conditional",
            },
        ),
    ],
)
def test_condition_minimum_cannot_exceed_maximum(
    field: str,
    condition: dict[str, object],
) -> None:
    payload = base_payload()
    payload[field] = [condition]
    payload["source_sections"][0]["supports"].append(
        {"field": field, "item_index": 0}
    )
    with pytest.raises(ValidationError):
        ZoningRules.model_validate(payload)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("permitted_uses", 0), " "),
        (("source_sections", 0, "chunk_id"), " "),
        (("source_sections", 0, "supporting_text"), " "),
    ],
)
def test_empty_strings_are_rejected(
    path: tuple[str | int, ...],
    value: str,
) -> None:
    payload = deepcopy(base_payload())
    target: Any = payload
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = value
    with pytest.raises(ValidationError):
        ZoningRules.model_validate(payload)


def test_normalized_duplicate_rules_are_rejected() -> None:
    payload = base_payload()
    payload["permitted_uses"] = ["Retail Sales", " retail   sales "]
    with pytest.raises(ValidationError, match="Duplicate rule"):
        ZoningRules.model_validate(payload)


def test_material_scalar_requires_evidence() -> None:
    payload = base_payload()
    payload["max_height_ft"] = 50.0
    with pytest.raises(ValidationError, match="max_height_ft has no"):
        ZoningRules.model_validate(payload)


def test_material_list_item_requires_evidence() -> None:
    payload = base_payload()
    payload["conditional_uses"] = ["School"]
    with pytest.raises(ValidationError, match=r"conditional_uses\[0\]"):
        ZoningRules.model_validate(payload)


def test_scalar_target_cannot_have_index() -> None:
    payload = base_payload()
    payload["max_height_ft"] = 50.0
    payload["source_sections"][0]["supports"].append(
        {"field": "max_height_ft", "item_index": 0}
    )
    with pytest.raises(ValidationError, match="scalar field cannot"):
        ZoningRules.model_validate(payload)


def test_list_target_index_cannot_be_out_of_range() -> None:
    payload = base_payload()
    payload["source_sections"][0]["supports"][0]["item_index"] = 1
    with pytest.raises(ValidationError, match="out of range"):
        ZoningRules.model_validate(payload)


def test_source_cannot_target_empty_list() -> None:
    payload = base_payload()
    payload["source_sections"][0]["supports"].append(
        {"field": "parking_rules", "item_index": None}
    )
    with pytest.raises(ValidationError, match="cannot target empty list"):
        ZoningRules.model_validate(payload)


def test_empty_output_requires_explanation() -> None:
    payload = base_payload()
    payload["permitted_uses"] = []
    payload["source_sections"] = []
    with pytest.raises(ValidationError, match="no material rules"):
        ZoningRules.model_validate(payload)


def test_unknown_rules_require_uncertainties() -> None:
    payload = base_payload()
    payload["permitted_uses"] = []
    payload["unknown_rules"] = ["Use classification unknown"]
    payload["source_sections"] = []
    with pytest.raises(ValidationError, match="uncertainties must explain"):
        ZoningRules.model_validate(payload)


def test_whole_list_evidence_is_valid() -> None:
    payload = base_payload()
    payload["source_sections"][0]["supports"][0]["item_index"] = None
    assert ZoningRules.model_validate(payload).permitted_uses


def test_item_level_evidence_is_valid() -> None:
    assert make_rules().source_sections[0].supports[0].item_index == 0


def _payload_with_story_tier() -> dict[str, Any]:
    payload = base_payload()
    payload["permitted_uses"] = []
    payload["story_limit_tiers"] = [
        {
            "description": "Lots from 4,000 through 8,999 square feet",
            "min_lot_area_sq_ft": 4000.0,
            "max_lot_area_sq_ft": 8999.0,
            "min_inclusive": True,
            "max_inclusive": True,
            "max_stories": 5,
            "approval_path": "permitted_by_right",
        }
    ]
    payload["source_sections"][0]["supports"] = [
        {"field": "story_limit_tiers", "item_index": 0}
    ]
    return payload


def test_story_tier_item_level_evidence_is_valid() -> None:
    assert ZoningRules.model_validate(_payload_with_story_tier()).story_limit_tiers


def test_story_tier_field_level_evidence_is_valid() -> None:
    payload = _payload_with_story_tier()
    payload["source_sections"][0]["supports"][0]["item_index"] = None
    assert ZoningRules.model_validate(payload).story_limit_tiers


def test_story_tier_requires_evidence() -> None:
    payload = _payload_with_story_tier()
    payload["source_sections"] = []
    with pytest.raises(ValidationError, match=r"story_limit_tiers\[0\]"):
        ZoningRules.model_validate(payload)


def test_story_tier_rejects_out_of_range_and_empty_targets() -> None:
    payload = _payload_with_story_tier()
    payload["source_sections"][0]["supports"][0]["item_index"] = 1
    with pytest.raises(ValidationError, match="out of range"):
        ZoningRules.model_validate(payload)

    empty_payload = base_payload()
    empty_payload["source_sections"][0]["supports"].append(
        {"field": "story_limit_tiers", "item_index": None}
    )
    with pytest.raises(ValidationError, match="cannot target empty list"):
        ZoningRules.model_validate(empty_payload)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("chunk_id", "missing", "unknown chunk_id"),
        ("document_id", "wrong", "document_id"),
        ("document_title", "Wrong title", "document_title"),
        ("section_title", "Wrong section", "section_title"),
        ("page_number", 99, "page_number"),
        ("supporting_text", "Invented standard.", "supporting_text"),
    ],
)
def test_grounding_rejects_false_source_values(
    field: str,
    value: object,
    message: str,
) -> None:
    payload = base_payload()
    payload["source_sections"][0][field] = value
    rules = ZoningRules.model_validate(payload)
    with pytest.raises(ZoningRulesGroundingError, match=message):
        validate_zoning_rules_against_evidence_package(
            rules,
            package=make_package(),
        )


def test_correct_grounding_passes() -> None:
    validate_zoning_rules_against_evidence_package(
        make_rules(), package=make_package()
    )


def test_pdf_line_break_grounding_passes() -> None:
    package = make_package().model_copy(
        update={
            "chunks": [
                make_package().chunks[0].model_copy(
                    update={
                        "text": "Retail sales are permitted\nby right in the district."
                    }
                )
            ]
        }
    )
    validate_zoning_rules_against_evidence_package(make_rules(), package=package)


def test_prompt_contains_authoritative_context() -> None:
    prompt = build_zoning_rules_evidence_prompt(make_package())
    for expected in (
        "1 Test Street",
        "permitted_uses",
        "chunk-1",
        "Official Zoning Code",
        CHUNK_TEXT,
    ):
        assert expected in prompt


def test_service_uses_schema_prompt_and_returns_rules() -> None:
    expected = make_rules()
    client = FakeOpenAIClient(
        SimpleNamespace(output_parsed=expected, status="completed")
    )
    result = generate_zoning_rules_from_evidence_package(
        make_package(), client=client, model="test-model"
    )
    assert result == expected
    assert len(client.responses.calls) == 1
    request = client.responses.calls[0]
    assert request["text_format"] is ZoningRules
    assert request["input"][0]["content"] == ZONING_RULES_SYSTEM_PROMPT
    assert "chunk-1" in request["input"][1]["content"]


def test_service_validates_mapping_output_as_zoning_rules() -> None:
    client = FakeOpenAIClient(
        SimpleNamespace(output_parsed=base_payload(), status="completed")
    )
    result = generate_zoning_rules_from_evidence_package(
        make_package(), client=client
    )
    assert isinstance(result, ZoningRules)


def test_service_rejects_missing_parsed_output() -> None:
    client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=None,
            status="incomplete",
            incomplete_details="token limit",
        )
    )
    with pytest.raises(LLMParsedOutputError, match="token limit"):
        generate_zoning_rules_from_evidence_package(make_package(), client=client)


def test_service_wraps_request_exception() -> None:
    class FailingResponsesAPI:
        def parse(self, **kwargs: Any) -> object:
            raise OSError("network down")

    client = SimpleNamespace(responses=FailingResponsesAPI())
    with pytest.raises(LLMRequestError) as exc_info:
        generate_zoning_rules_from_evidence_package(make_package(), client=client)
    assert isinstance(exc_info.value.__cause__, OSError)


def test_service_rejects_empty_chunks() -> None:
    empty_package = make_package().model_copy(update={"chunks": []})
    with pytest.raises(LLMConfigurationError, match="chunks cannot be empty"):
        generate_zoning_rules_from_evidence_package(
            empty_package,
            client=FakeOpenAIClient(SimpleNamespace()),
        )


def test_service_runs_grounding_before_return() -> None:
    payload = base_payload()
    payload["source_sections"][0]["document_id"] = "invented"
    client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=ZoningRules.model_validate(payload),
            status="completed",
        )
    )
    with pytest.raises(ZoningRulesGroundingError):
        generate_zoning_rules_from_evidence_package(make_package(), client=client)
