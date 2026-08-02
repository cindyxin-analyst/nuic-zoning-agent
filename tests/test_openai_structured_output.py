from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from src.llm.openai_structured_output import (
    DEFAULT_OPENAI_ZONING_MODEL,
    LLMConfigurationError,
    LLMParsedOutputError,
    generate_structured_zoning_answer,
)
from src.llm.structured_output_validation import (
    StructuredOutputValidationError,
)
from src.schemas.structured_zoning_answer import (
    ConfidenceLevel,
    EvidenceCitation,
    FindingStatus,
    StructuredZoningAnswer,
    ZoningFinding,
    ZoningTopic,
)


VALID_CHUNK_ID = "jackson_hill_rdp_chunk_001"


class FakeResponsesAPI:
    """
    Fake implementation of client.responses used by unit tests.
    """

    def __init__(self, response: Any) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def parse(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self.response


class FakeOpenAIClient:
    def __init__(self, response: Any) -> None:
        self.responses = FakeResponsesAPI(response)


def make_answer(
    *,
    chunk_id: str = VALID_CHUNK_ID,
) -> StructuredZoningAnswer:
    citation = EvidenceCitation(
        chunk_id=chunk_id,
        document_id="jackson_hill_rdp",
        document_title="Jackson Hill Redevelopment Plan",
        section_title="Zone 1 - Neighborhood Mixed Use",
        page_number=20,
        supporting_text=(
            "The property is located in Zone 1 - "
            "Neighborhood Mixed Use."
        ),
    )

    finding = ZoningFinding(
        topic=ZoningTopic.ZONE_SCOPE,
        status=FindingStatus.FOUND,
        conclusion=(
            "The property is located in Zone 1 - "
            "Neighborhood Mixed Use."
        ),
        values=[],
        conditions=[],
        citations=[citation],
        confidence=ConfidenceLevel.HIGH,
        notes=[],
    )

    return StructuredZoningAnswer(
        address="127-129 Warner Ave, Jersey City, NJ",
        governing_document_id="jackson_hill_rdp",
        governing_document_title=(
            "Jackson Hill Redevelopment Plan"
        ),
        zone_name="Zone 1 - Neighborhood Mixed Use",
        summary=(
            "The evidence identifies the applicable redevelopment "
            "plan and zoning subdistrict."
        ),
        findings=[finding],
        missing_information=[],
        warnings=[],
        overall_confidence=ConfidenceLevel.HIGH,
    )


def test_generate_structured_zoning_answer_uses_parse() -> None:
    expected_answer = make_answer()

    fake_response = SimpleNamespace(
        output_parsed=expected_answer,
        status="completed",
    )

    fake_client = FakeOpenAIClient(fake_response)

    result = generate_structured_zoning_answer(
        "Phase 6 evidence prompt",
        allowed_chunk_ids={VALID_CHUNK_ID},
        client=fake_client,
    )

    assert result.model_dump() == expected_answer.model_dump()

    assert len(fake_client.responses.calls) == 1

    request = fake_client.responses.calls[0]

    assert request["model"] == DEFAULT_OPENAI_ZONING_MODEL
    assert request["text_format"] is StructuredZoningAnswer

    assert request["input"][0]["role"] == "system"
    assert request["input"][1] == {
        "role": "user",
        "content": "Phase 6 evidence prompt",
    }


def test_environment_model_is_used(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "OPENAI_ZONING_MODEL",
        "test-zoning-model",
    )

    expected_answer = make_answer()

    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=expected_answer,
            status="completed",
        )
    )

    generate_structured_zoning_answer(
        "Phase 6 evidence prompt",
        allowed_chunk_ids={VALID_CHUNK_ID},
        client=fake_client,
    )

    request = fake_client.responses.calls[0]

    assert request["model"] == "test-zoning-model"


def test_empty_evidence_prompt_is_rejected() -> None:
    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=make_answer(),
            status="completed",
        )
    )

    with pytest.raises(
        LLMConfigurationError,
        match="evidence prompt cannot be empty",
    ):
        generate_structured_zoning_answer(
            "   ",
            allowed_chunk_ids={VALID_CHUNK_ID},
            client=fake_client,
        )

    assert fake_client.responses.calls == []


def test_empty_allowed_chunk_ids_are_rejected() -> None:
    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=make_answer(),
            status="completed",
        )
    )

    with pytest.raises(
        LLMConfigurationError,
        match="At least one allowed evidence chunk ID",
    ):
        generate_structured_zoning_answer(
            "Phase 6 evidence prompt",
            allowed_chunk_ids=set(),
            client=fake_client,
        )

    assert fake_client.responses.calls == []


def test_missing_output_parsed_is_rejected() -> None:
    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=None,
            status="completed",
            incomplete_details=None,
        )
    )

    with pytest.raises(
        LLMParsedOutputError,
        match="returned no parsed",
    ):
        generate_structured_zoning_answer(
            "Phase 6 evidence prompt",
            allowed_chunk_ids={VALID_CHUNK_ID},
            client=fake_client,
        )


def test_business_validation_runs_after_llm_parse() -> None:
    answer_with_invalid_citation = make_answer(
        chunk_id="invented_chunk_999"
    )

    fake_client = FakeOpenAIClient(
        SimpleNamespace(
            output_parsed=answer_with_invalid_citation,
            status="completed",
        )
    )

    with pytest.raises(
        StructuredOutputValidationError,
        match="were not supplied",
    ):
        generate_structured_zoning_answer(
            "Phase 6 evidence prompt",
            allowed_chunk_ids={VALID_CHUNK_ID},
            client=fake_client,
        )