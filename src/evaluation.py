from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.evidence_retrieval import Topic


class GoldEvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    address_or_fixture: str
    controlling_document: str
    zone: str
    question: str
    expected_topics: list[Topic]
    expected_values: dict[str, Any] = Field(default_factory=dict)
    expected_conditions: dict[str, list[str]] = Field(default_factory=dict)
    expected_pages: dict[str, list[int]] = Field(default_factory=dict)
    expected_status: dict[str, str] = Field(default_factory=dict)


class EvaluationMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_resolution_accuracy: float
    zone_resolution_accuracy: float
    retrieval_recall_at_bundle: float
    table_extraction_exact_match: float
    rule_extraction_accuracy: float
    condition_preservation: float
    citation_correctness: float
    page_correctness: float
    calculation_reproducibility: float
    answer_completeness: float
    false_verified_rate: float
    cross_zone_contamination_rate: float


class GoldenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str
    address: str
    question: str
    expected_documents: list[str] = Field(default_factory=list)
    expected_zone: str
    expected_topics: list[Topic] = Field(default_factory=list)
    expected_findings: list[dict[str, Any]] = Field(default_factory=list)
    expected_missing_topics: list[Topic] = Field(default_factory=list)
    expected_status: str
    group: str
    human_reviewed: bool = False
    status: str = "draft"


class GoldenEvaluationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewed_case_count: int
    draft_case_count: int
    metrics: EvaluationMetrics | None = None
    threshold_evaluation_status: str
    case_results: list[dict[str, Any]] = Field(default_factory=list)


def evaluate_golden_cases(
    cases: list[GoldenCase],
    runner,
) -> GoldenEvaluationSummary:
    reviewed = [case for case in cases if case.human_reviewed and case.status == "reviewed"]
    drafts = [case for case in cases if case not in reviewed]
    if not reviewed:
        return GoldenEvaluationSummary(
            reviewed_case_count=0,
            draft_case_count=len(drafts),
            threshold_evaluation_status=(
                "Insufficient human-reviewed gold cases for production threshold evaluation."
            ),
        )
    results: list[dict[str, Any]] = []
    counts = {
        "document": 0, "zone": 0, "topics": 0, "status": 0,
        "false_verified": 0, "cross_zone": 0,
    }
    for case in reviewed:
        actual = runner(case)
        documents = set(actual.get("documents") or [])
        topics = set(actual.get("topics") or [])
        result = {
            "case_id": case.case_id,
            "document_match": set(case.expected_documents) <= documents,
            "zone_match": actual.get("zone") == case.expected_zone,
            "topic_match": set(item.value for item in case.expected_topics) <= topics,
            "status_match": actual.get("status") == case.expected_status,
            "false_verified": bool(actual.get("false_verified")),
            "cross_zone_contamination": bool(actual.get("cross_zone_contamination")),
        }
        results.append(result)
        counts["document"] += result["document_match"]
        counts["zone"] += result["zone_match"]
        counts["topics"] += result["topic_match"]
        counts["status"] += result["status_match"]
        counts["false_verified"] += result["false_verified"]
        counts["cross_zone"] += result["cross_zone_contamination"]
    total = len(reviewed)
    # Metrics without sufficient annotated fields are reported conservatively as 0,
    # never invented from draft cases.
    metrics = EvaluationMetrics(
        document_resolution_accuracy=counts["document"] / total,
        zone_resolution_accuracy=counts["zone"] / total,
        retrieval_recall_at_bundle=counts["topics"] / total,
        table_extraction_exact_match=0,
        rule_extraction_accuracy=0,
        condition_preservation=0,
        citation_correctness=0,
        page_correctness=0,
        calculation_reproducibility=0,
        answer_completeness=counts["status"] / total,
        false_verified_rate=counts["false_verified"] / total,
        cross_zone_contamination_rate=counts["cross_zone"] / total,
    )
    gate_passed = (
        metrics.false_verified_rate == 0
        and metrics.cross_zone_contamination_rate == 0
    )
    return GoldenEvaluationSummary(
        reviewed_case_count=total,
        draft_case_count=len(drafts),
        metrics=metrics,
        threshold_evaluation_status="passed" if gate_passed else "failed",
        case_results=results,
    )
