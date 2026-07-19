from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.schemas.evidence_package import EvidencePackage
from src.schemas.phase7_evaluation import (
    Phase7EvaluationReport,
    QualitySeverity,
)
from src.schemas.phase7_pipeline import (
    Phase7PipelineResult,
    Phase7PipelineStatus,
)
from src.schemas.phase7_regression import (
    Phase7ApprovedBaseline,
    Phase7RegressionReport,
)
from src.schemas.structured_zoning_answer import (
    StructuredZoningAnswer,
)


class Phase7AcceptanceError(RuntimeError):
    """
    Raised when final Phase 7 acceptance artifacts cannot be loaded or saved.
    """


class AcceptanceSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class AcceptanceSchema(BaseModel):
    """
    Strict base model for Phase 7 acceptance artifacts.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class Phase7AcceptanceCheck(AcceptanceSchema):
    """
    One deterministic final-acceptance check.
    """

    check_id: str = Field(min_length=1)
    severity: AcceptanceSeverity
    passed: bool
    message: str = Field(min_length=1)


class Phase7AcceptanceReport(AcceptanceSchema):
    """
    Final offline acceptance report for one completed Phase 7 run.
    """

    schema_version: str = Field(default="1.0", min_length=1)

    case_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    evaluated_at_utc: str = Field(min_length=1)

    accepted: bool
    requires_review: bool
    review_acknowledged: bool

    error_count: int = Field(ge=0)
    warning_count: int = Field(ge=0)
    info_count: int = Field(ge=0)

    quality_warning_check_ids: list[str]
    regression_review_change_ids: list[str]

    checks: list[Phase7AcceptanceCheck]
    summary: str = Field(min_length=1)


_HEX_SHA256_PATTERN = re.compile(
    r"^[0-9a-f]{64}$"
)


_ACCEPTABLE_PIPELINE_STATUSES = frozenset(
    {
        Phase7PipelineStatus.COMPLETED,
        Phase7PipelineStatus.COMPLETED_WITH_REVIEW,
    }
)


def _utc_now_iso() -> str:
    return datetime.now(
        timezone.utc
    ).isoformat()


def _canonical_json_bytes(
    value: Any,
) -> bytes:
    if isinstance(value, BaseModel):
        value = value.model_dump(
            mode="json"
        )

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _sha256_model(
    value: BaseModel,
) -> str:
    return hashlib.sha256(
        _canonical_json_bytes(value)
    ).hexdigest()


def _models_equal(
    left: BaseModel,
    right: BaseModel,
) -> bool:
    return (
        left.model_dump(mode="json")
        == right.model_dump(mode="json")
    )


def _add_check(
    checks: list[Phase7AcceptanceCheck],
    *,
    check_id: str,
    severity: AcceptanceSeverity,
    passed: bool,
    success_message: str,
    failure_message: str,
) -> None:
    checks.append(
        Phase7AcceptanceCheck(
            check_id=check_id,
            severity=severity,
            passed=passed,
            message=(
                success_message
                if passed
                else failure_message
            ),
        )
    )


def evaluate_phase7_acceptance(
    *,
    package: EvidencePackage,
    answer: StructuredZoningAnswer,
    quality_report: Phase7EvaluationReport,
    regression_report: Phase7RegressionReport,
    pipeline_result: Phase7PipelineResult,
    baseline: Phase7ApprovedBaseline,
    archived_pipeline_result: Phase7PipelineResult | None,
    archive_required: bool = True,
    review_acknowledged: bool = False,
    max_input_tokens_warning: int = 25_000,
    max_pipeline_duration_ms_warning: int = 30_000,
) -> Phase7AcceptanceReport:
    """
    Perform the final deterministic acceptance gate for Phase 7.

    No LLM call is made. The function validates:

        - latest artifacts agree with pipeline_result.json
        - baseline, evidence, and prompt fingerprints are present
        - quality and regression gates passed
        - OpenAI observability metadata is complete and internally consistent
        - immutable run archive matches the latest successful result
        - review-only conditions are explicitly acknowledged before acceptance

    Performance thresholds are warnings, not correctness failures.
    """

    if max_input_tokens_warning < 0:
        raise ValueError(
            "max_input_tokens_warning cannot be negative."
        )

    if max_pipeline_duration_ms_warning < 0:
        raise ValueError(
            "max_pipeline_duration_ms_warning cannot be negative."
        )

    checks: list[Phase7AcceptanceCheck] = []

    _add_check(
        checks,
        check_id="pipeline_status",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            pipeline_result.status
            in _ACCEPTABLE_PIPELINE_STATUSES
        ),
        success_message=(
            "Pipeline status is completed or completed_with_review."
        ),
        failure_message=(
            "Pipeline status is a blocking failure state."
        ),
    )

    _add_check(
        checks,
        check_id="strict_citation_validation",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            pipeline_result.citation_validation
            == "strict"
        ),
        success_message=(
            "Strict citation validation was enabled."
        ),
        failure_message=(
            "Strict citation validation was not recorded."
        ),
    )

    _add_check(
        checks,
        check_id="quality_gate",
        severity=AcceptanceSeverity.ERROR,
        passed=quality_report.passed,
        success_message=(
            "Deterministic quality gate passed."
        ),
        failure_message=(
            "Deterministic quality gate failed."
        ),
    )

    _add_check(
        checks,
        check_id="regression_gate",
        severity=AcceptanceSeverity.ERROR,
        passed=regression_report.passed,
        success_message=(
            "Approved-baseline regression gate passed."
        ),
        failure_message=(
            "Approved-baseline regression gate failed."
        ),
    )

    _add_check(
        checks,
        check_id="latest_answer_consistency",
        severity=AcceptanceSeverity.ERROR,
        passed=_models_equal(
            answer,
            pipeline_result.answer,
        ),
        success_message=(
            "Standalone structured answer matches pipeline_result.json."
        ),
        failure_message=(
            "Standalone structured answer differs from pipeline_result.json."
        ),
    )

    _add_check(
        checks,
        check_id="latest_quality_consistency",
        severity=AcceptanceSeverity.ERROR,
        passed=_models_equal(
            quality_report,
            pipeline_result.quality_report,
        ),
        success_message=(
            "Standalone quality report matches pipeline_result.json."
        ),
        failure_message=(
            "Standalone quality report differs from pipeline_result.json."
        ),
    )

    embedded_regression = pipeline_result.regression_report

    _add_check(
        checks,
        check_id="latest_regression_consistency",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            embedded_regression is not None
            and _models_equal(
                regression_report,
                embedded_regression,
            )
        ),
        success_message=(
            "Standalone regression report matches pipeline_result.json."
        ),
        failure_message=(
            "Standalone regression report is missing or differs from "
            "pipeline_result.json."
        ),
    )

    _add_check(
        checks,
        check_id="case_id_consistency",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            pipeline_result.case_id
            == baseline.case_id
            == regression_report.case_id
        ),
        success_message=(
            "Case IDs agree across baseline, regression, and pipeline result."
        ),
        failure_message=(
            "Case IDs do not agree across Phase 7 artifacts."
        ),
    )

    _add_check(
        checks,
        check_id="address_consistency",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            package.address
            == answer.address
            == baseline.address
            == quality_report.address
        ),
        success_message=(
            "Property address agrees across all Phase 7 artifacts."
        ),
        failure_message=(
            "Property address differs across Phase 7 artifacts."
        ),
    )

    package_topics = {
        topic.value
        for topic in package.requested_topics
    }

    answer_topics = {
        finding.topic.value
        for finding in answer.findings
    }

    baseline_topics = {
        topic.value
        for topic in baseline.required_topics
    }

    quality_topics = set(
        quality_report.evaluated_topics
    )

    _add_check(
        checks,
        check_id="topic_coverage_consistency",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            package_topics
            == answer_topics
            == baseline_topics
            == quality_topics
        ),
        success_message=(
            "Requested, answered, evaluated, and approved topics agree."
        ),
        failure_message=(
            "Topic coverage differs across package, answer, quality report, "
            "or baseline."
        ),
    )

    current_evidence_fingerprint = _sha256_model(
        package
    )

    _add_check(
        checks,
        check_id="evidence_fingerprint",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            pipeline_result.fingerprints.evidence_package_sha256
            == current_evidence_fingerprint
        ),
        success_message=(
            "Evidence-package SHA-256 matches the current package."
        ),
        failure_message=(
            "Evidence-package SHA-256 does not match the current package."
        ),
    )

    current_baseline_fingerprint = _sha256_model(
        baseline
    )

    _add_check(
        checks,
        check_id="baseline_fingerprint",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            pipeline_result.fingerprints.approved_baseline_sha256
            == current_baseline_fingerprint
        ),
        success_message=(
            "Approved-baseline SHA-256 matches the current baseline."
        ),
        failure_message=(
            "Approved-baseline SHA-256 does not match the current baseline."
        ),
    )

    fingerprint_values = [
        pipeline_result.fingerprints.system_prompt_sha256,
        pipeline_result.fingerprints.authoritative_prompt_sha256,
        pipeline_result.fingerprints.evidence_package_sha256,
        pipeline_result.fingerprints.approved_baseline_sha256,
    ]

    fingerprints_valid = all(
        value is not None
        and _HEX_SHA256_PATTERN.fullmatch(value) is not None
        for value in fingerprint_values
    )

    _add_check(
        checks,
        check_id="fingerprint_format",
        severity=AcceptanceSeverity.ERROR,
        passed=fingerprints_valid,
        success_message=(
            "All required SHA-256 fingerprints are present and valid."
        ),
        failure_message=(
            "One or more required SHA-256 fingerprints are missing or invalid."
        ),
    )

    llm = pipeline_result.llm

    _add_check(
        checks,
        check_id="llm_observability",
        severity=AcceptanceSeverity.ERROR,
        passed=all(
            (
                bool(llm.requested_model),
                bool(llm.returned_model),
                bool(llm.request_id),
                bool(llm.response_id),
                llm.response_status == "completed",
                llm.duration_ms >= 0,
                llm.prompt_char_count > 0,
                bool(llm.openai_sdk_version),
            )
        ),
        success_message=(
            "OpenAI model, IDs, status, SDK version, and latency are recorded."
        ),
        failure_message=(
            "Required OpenAI observability metadata is incomplete."
        ),
    )

    usage = llm.usage

    usage_values_present = all(
        value is not None
        for value in (
            usage.input_tokens,
            usage.output_tokens,
            usage.total_tokens,
            usage.cached_input_tokens,
            usage.reasoning_output_tokens,
        )
    )

    usage_consistent = False

    if usage_values_present:
        assert usage.input_tokens is not None
        assert usage.output_tokens is not None
        assert usage.total_tokens is not None
        assert usage.cached_input_tokens is not None
        assert usage.reasoning_output_tokens is not None

        usage_consistent = (
            usage.total_tokens
            == usage.input_tokens + usage.output_tokens
            and usage.cached_input_tokens <= usage.input_tokens
            and usage.reasoning_output_tokens <= usage.output_tokens
        )

    _add_check(
        checks,
        check_id="token_usage_consistency",
        severity=AcceptanceSeverity.ERROR,
        passed=(
            usage_values_present
            and usage_consistent
        ),
        success_message=(
            "Token usage is complete and internally consistent."
        ),
        failure_message=(
            "Token usage is missing or internally inconsistent."
        ),
    )

    if archive_required:
        archive_matches = (
            archived_pipeline_result is not None
            and _models_equal(
                pipeline_result,
                archived_pipeline_result,
            )
        )

        _add_check(
            checks,
            check_id="immutable_run_archive",
            severity=AcceptanceSeverity.ERROR,
            passed=archive_matches,
            success_message=(
                "Immutable archived pipeline result matches the latest result."
            ),
            failure_message=(
                "Immutable archived pipeline result is missing or inconsistent."
            ),
        )
    else:
        _add_check(
            checks,
            check_id="immutable_run_archive",
            severity=AcceptanceSeverity.INFO,
            passed=True,
            success_message=(
                "Immutable run archive check was explicitly disabled."
            ),
            failure_message=(
                "Immutable run archive check was explicitly disabled."
            ),
        )

    quality_warning_check_ids = sorted(
        {
            check.check_id
            for check in quality_report.checks
            if check.severity == QualitySeverity.WARNING
        }
    )

    regression_review_change_ids = sorted(
        {
            change.difference_id
            for change in regression_report.review_changes
        }
    )

    quality_review_present = bool(
        quality_warning_check_ids
        or quality_report.requires_review
    )

    _add_check(
        checks,
        check_id="quality_review_conditions",
        severity=(
            AcceptanceSeverity.WARNING
            if quality_review_present
            else AcceptanceSeverity.INFO
        ),
        passed=not quality_review_present,
        success_message=(
            "No quality warnings require review."
        ),
        failure_message=(
            "Quality warnings remain and require explicit acknowledgment: "
            + ", ".join(quality_warning_check_ids)
        ),
    )

    regression_review_present = bool(
        regression_review_change_ids
    )

    _add_check(
        checks,
        check_id="regression_review_conditions",
        severity=(
            AcceptanceSeverity.WARNING
            if regression_review_present
            else AcceptanceSeverity.INFO
        ),
        passed=not regression_review_present,
        success_message=(
            "No regression review-only changes remain."
        ),
        failure_message=(
            "Regression review-only changes require explicit acknowledgment: "
            + ", ".join(regression_review_change_ids)
        ),
    )

    input_token_warning = (
        usage.input_tokens is not None
        and usage.input_tokens
        > max_input_tokens_warning
    )

    _add_check(
        checks,
        check_id="input_token_budget",
        severity=(
            AcceptanceSeverity.WARNING
            if input_token_warning
            else AcceptanceSeverity.INFO
        ),
        passed=not input_token_warning,
        success_message=(
            "Input-token usage is within the configured review threshold."
        ),
        failure_message=(
            "Input-token usage exceeds the configured review threshold: "
            f"{usage.input_tokens} > {max_input_tokens_warning}."
        ),
    )

    duration_warning = (
        pipeline_result.duration_ms
        > max_pipeline_duration_ms_warning
    )

    _add_check(
        checks,
        check_id="pipeline_latency",
        severity=(
            AcceptanceSeverity.WARNING
            if duration_warning
            else AcceptanceSeverity.INFO
        ),
        passed=not duration_warning,
        success_message=(
            "Pipeline duration is within the configured review threshold."
        ),
        failure_message=(
            "Pipeline duration exceeds the configured review threshold: "
            f"{pipeline_result.duration_ms} ms > "
            f"{max_pipeline_duration_ms_warning} ms."
        ),
    )

    error_count = sum(
        check.severity == AcceptanceSeverity.ERROR
        and not check.passed
        for check in checks
    )

    warning_count = sum(
        check.severity == AcceptanceSeverity.WARNING
        and not check.passed
        for check in checks
    )

    info_count = sum(
        check.severity == AcceptanceSeverity.INFO
        for check in checks
    )

    requires_review = warning_count > 0

    accepted = (
        error_count == 0
        and (
            not requires_review
            or review_acknowledged
        )
    )

    if error_count > 0:
        summary = (
            "Phase 7 final acceptance failed because one or more blocking "
            "artifact, quality, regression, fingerprint, archive, or "
            "observability checks failed."
        )
    elif requires_review and not review_acknowledged:
        summary = (
            "Phase 7 functional acceptance checks passed, but review-only "
            "conditions must be acknowledged before final approval."
        )
    elif requires_review:
        summary = (
            "Phase 7 is accepted with explicitly acknowledged review and "
            "performance conditions."
        )
    else:
        summary = (
            "Phase 7 is fully accepted with no remaining review conditions."
        )

    return Phase7AcceptanceReport(
        case_id=baseline.case_id,
        run_id=pipeline_result.run_id,
        evaluated_at_utc=_utc_now_iso(),
        accepted=accepted,
        requires_review=requires_review,
        review_acknowledged=review_acknowledged,
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
        quality_warning_check_ids=quality_warning_check_ids,
        regression_review_change_ids=regression_review_change_ids,
        checks=checks,
        summary=summary,
    )


def _read_json(
    path: Path,
) -> Any:
    try:
        return json.loads(
            path.read_text(
                encoding="utf-8-sig",
            )
        )
    except FileNotFoundError as exc:
        raise Phase7AcceptanceError(
            f"Required Phase 7 acceptance artifact does not exist: {path}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise Phase7AcceptanceError(
            f"Invalid JSON in {path}: "
            f"line {exc.lineno}, column {exc.colno}."
        ) from exc
    except OSError as exc:
        raise Phase7AcceptanceError(
            f"Unable to read Phase 7 acceptance artifact: {path}"
        ) from exc


def load_phase7_acceptance_inputs(
    *,
    phase7_dir: str | Path,
    baseline_path: str | Path,
    archive_required: bool = True,
) -> tuple[
    EvidencePackage,
    StructuredZoningAnswer,
    Phase7EvaluationReport,
    Phase7RegressionReport,
    Phase7PipelineResult,
    Phase7ApprovedBaseline,
    Phase7PipelineResult | None,
]:
    """
    Load and validate all final Phase 7 acceptance inputs.
    """

    resolved_phase7_dir = Path(
        phase7_dir
    )

    try:
        package = EvidencePackage.model_validate(
            _read_json(
                resolved_phase7_dir
                / "evidence_package.json"
            )
        )

        answer = StructuredZoningAnswer.model_validate(
            _read_json(
                resolved_phase7_dir
                / "structured_zoning_answer.json"
            )
        )

        quality_report = Phase7EvaluationReport.model_validate(
            _read_json(
                resolved_phase7_dir
                / "quality_report.json"
            )
        )

        regression_report = Phase7RegressionReport.model_validate(
            _read_json(
                resolved_phase7_dir
                / "regression_report.json"
            )
        )

        pipeline_result = Phase7PipelineResult.model_validate(
            _read_json(
                resolved_phase7_dir
                / "pipeline_result.json"
            )
        )

        baseline = Phase7ApprovedBaseline.model_validate(
            _read_json(
                Path(baseline_path)
            )
        )

        archived_pipeline_result = None

        if archive_required:
            archived_pipeline_result = Phase7PipelineResult.model_validate(
                _read_json(
                    resolved_phase7_dir
                    / "runs"
                    / pipeline_result.run_id
                    / "pipeline_result.json"
                )
            )

    except ValidationError as exc:
        raise Phase7AcceptanceError(
            "One or more Phase 7 acceptance artifacts failed schema validation."
        ) from exc

    return (
        package,
        answer,
        quality_report,
        regression_report,
        pipeline_result,
        baseline,
        archived_pipeline_result,
    )


def _write_json_atomic(
    path: Path,
    payload: Any,
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = path.with_name(
        f".{path.name}.{uuid4().hex}.tmp"
    )

    try:
        temporary_path.write_text(
            json.dumps(
                payload,
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

        temporary_path.replace(
            path
        )
    except OSError as exc:
        try:
            temporary_path.unlink(
                missing_ok=True,
            )
        except OSError:
            pass

        raise Phase7AcceptanceError(
            f"Unable to write Phase 7 acceptance report: {path}"
        ) from exc


def persist_phase7_acceptance_report(
    *,
    phase7_dir: str | Path,
    report: Phase7AcceptanceReport,
    archive_report: bool = True,
) -> dict[str, Path]:
    """
    Save the latest acceptance report and optionally archive it with the run.
    """

    resolved_phase7_dir = Path(
        phase7_dir
    )

    payload = report.model_dump(
        mode="json"
    )

    latest_path = (
        resolved_phase7_dir
        / "acceptance_report.json"
    )

    _write_json_atomic(
        latest_path,
        payload,
    )

    paths = {
        "acceptance_report": latest_path,
    }

    if archive_report:
        archive_path = (
            resolved_phase7_dir
            / "runs"
            / report.run_id
            / "acceptance_report.json"
        )

        _write_json_atomic(
            archive_path,
            payload,
        )

        paths["archive_acceptance_report"] = (
            archive_path
        )

    return paths
