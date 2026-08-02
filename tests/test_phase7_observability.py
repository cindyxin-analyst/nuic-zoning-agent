from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from src.agent.structured_zoning_pipeline import (
    persist_phase7_pipeline_artifacts,
    run_phase7_pipeline,
)
from src.llm.openai_structured_output import (
    generate_structured_zoning_answer_with_metadata,
)
from src.schemas.evidence_package import (
    EvidenceChunk,
    EvidencePackage,
)
from src.schemas.structured_zoning_answer import (
    ConfidenceLevel,
    EvidenceCitation,
    FindingStatus,
    RuleValue,
    StructuredZoningAnswer,
    ZoningFinding,
    ZoningTopic,
)


ADDRESS = "127-129 Warner Ave, Jersey City, NJ"
CHUNK_ID = "jackson_hill_rdp:0008"
CHUNK_TEXT = "ZONE 1: Neighborhood Mixed Use."


class FakeResponsesAPI:
    def __init__(
        self,
        response: Any,
    ) -> None:
        self.response = response
        self.calls: list[dict[str, Any]] = []

    def parse(
        self,
        **kwargs: Any,
    ) -> Any:
        self.calls.append(
            kwargs
        )
        return self.response


class FakeOpenAIClient:
    def __init__(
        self,
        response: Any,
    ) -> None:
        self.responses = FakeResponsesAPI(
            response
        )


def make_answer() -> StructuredZoningAnswer:
    return StructuredZoningAnswer(
        address=ADDRESS,
        governing_document_id="jackson_hill_rdp",
        governing_document_title="Jackson Hill Redevelopment Plan",
        zone_name="Zone 1 - Neighborhood Mixed Use",
        summary="The applicable zone was identified.",
        findings=[
            ZoningFinding(
                topic=ZoningTopic.ZONE_SCOPE,
                status=FindingStatus.FOUND,
                conclusion=(
                    "The property is in Zone 1 - "
                    "Neighborhood Mixed Use."
                ),
                values=[
                    RuleValue(
                        name="zone name",
                        value="ZONE 1: Neighborhood Mixed Use",
                        unit=None,
                        qualifier=None,
                    )
                ],
                conditions=[],
                citations=[
                    EvidenceCitation(
                        chunk_id=CHUNK_ID,
                        document_id="jackson_hill_rdp",
                        document_title=(
                            "Jackson Hill Redevelopment Plan"
                        ),
                        section_title=(
                            "Zone 1 - Neighborhood Mixed Use"
                        ),
                        page_number=20,
                        supporting_text=CHUNK_TEXT,
                    )
                ],
                confidence=ConfidenceLevel.HIGH,
                notes=[],
            )
        ],
        missing_information=[],
        warnings=[],
        overall_confidence=ConfidenceLevel.HIGH,
    )


def make_package() -> EvidencePackage:
    return EvidencePackage(
        address=ADDRESS,
        evidence_prompt="Use only the supplied evidence.",
        requested_topics=[
            ZoningTopic.ZONE_SCOPE,
        ],
        chunks=[
            EvidenceChunk(
                chunk_id=CHUNK_ID,
                document_id="jackson_hill_rdp",
                document_title=(
                    "Jackson Hill Redevelopment Plan"
                ),
                section_title=(
                    "Zone 1 - Neighborhood Mixed Use"
                ),
                page_number=20,
                text=CHUNK_TEXT,
            )
        ],
    )


def make_response() -> Any:
    return SimpleNamespace(
        output_parsed=make_answer(),
        status="completed",
        id="resp_test_123",
        model="gpt-test-snapshot",
        _request_id="req_test_123",
        usage=SimpleNamespace(
            input_tokens=100,
            output_tokens=20,
            total_tokens=120,
            input_tokens_details=SimpleNamespace(
                cached_tokens=25,
            ),
            output_tokens_details=SimpleNamespace(
                reasoning_tokens=5,
            ),
        ),
    )


def test_openai_metadata_is_extracted() -> None:
    answer, metadata = (
        generate_structured_zoning_answer_with_metadata(
            "Authoritative evidence prompt",
            allowed_chunk_ids={
                CHUNK_ID,
            },
            client=FakeOpenAIClient(
                make_response()
            ),
            model="requested-test-model",
        )
    )

    assert answer.address == ADDRESS
    assert metadata.requested_model == "requested-test-model"
    assert metadata.returned_model == "gpt-test-snapshot"
    assert metadata.request_id == "req_test_123"
    assert metadata.response_id == "resp_test_123"
    assert metadata.response_status == "completed"
    assert metadata.usage.input_tokens == 100
    assert metadata.usage.cached_input_tokens == 25
    assert metadata.usage.output_tokens == 20
    assert metadata.usage.reasoning_output_tokens == 5
    assert metadata.usage.total_tokens == 120


def test_pipeline_records_fingerprints_and_llm_metadata() -> None:
    result = run_phase7_pipeline(
        make_package(),
        client=FakeOpenAIClient(
            make_response()
        ),
        model="requested-test-model",
        case_id="case_B",
        run_id="run_test_123",
        started_at_utc="2026-07-18T12:00:00+00:00",
    )

    assert result.run_id == "run_test_123"
    assert result.llm.request_id == "req_test_123"
    assert result.llm.usage.total_tokens == 120

    assert len(
        result.fingerprints.system_prompt_sha256
    ) == 64

    assert len(
        result.fingerprints.authoritative_prompt_sha256
    ) == 64

    assert len(
        result.fingerprints.evidence_package_sha256
    ) == 64


def test_pipeline_artifacts_can_be_archived_per_run(
    tmp_path,
) -> None:
    package = make_package()

    result = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(
            make_response()
        ),
        model="requested-test-model",
        run_id="run_archive_test",
    )

    paths = persist_phase7_pipeline_artifacts(
        package=package,
        result=result,
        output_dir=tmp_path,
        archive_run=True,
    )

    assert paths["pipeline_result"].exists()
    assert paths["archive_pipeline_result"].exists()

    archived_result = json.loads(
        paths[
            "archive_pipeline_result"
        ].read_text(
            encoding="utf-8"
        )
    )

    assert archived_result["run_id"] == "run_archive_test"
    assert archived_result["llm"]["request_id"] == "req_test_123"


def test_fingerprints_are_deterministic() -> None:
    package = make_package()

    first = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(
            make_response()
        ),
        model="requested-test-model",
    )

    second = run_phase7_pipeline(
        package,
        client=FakeOpenAIClient(
            make_response()
        ),
        model="requested-test-model",
    )

    assert (
        first.fingerprints.evidence_package_sha256
        == second.fingerprints.evidence_package_sha256
    )

    assert (
        first.fingerprints.authoritative_prompt_sha256
        == second.fingerprints.authoritative_prompt_sha256
    )
