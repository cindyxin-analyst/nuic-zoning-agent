from __future__ import annotations

import hashlib
import json
from collections.abc import Collection, Mapping
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ValidationError

from src.llm.openai_structured_output import (
    STRUCTURED_ZONING_SYSTEM_PROMPT,
    StructuredOutputClient,
    resolve_openai_zoning_model,
)
from src.llm.phase6_artifact_adapter import (
    load_evidence_package_from_phase6_files,
)
from src.llm.phase7_baseline import (
    compare_phase7_to_baseline,
)
from src.llm.structured_answer_quality import (
    evaluate_structured_zoning_answer,
)
from src.llm.zoning_answer_service import (
    build_authoritative_evidence_prompt,
    generate_answer_from_evidence_package_with_metadata,
)
from src.schemas.evidence_package import EvidencePackage
from src.schemas.phase7_pipeline import (
    Phase7ArtifactFingerprints,
    Phase7FailureReport,
    Phase7PipelineResult,
    Phase7PipelineStatus,
)
from src.schemas.phase7_regression import (
    Phase7ApprovedBaseline,
)
from src.schemas.structured_zoning_answer import (
    ZoningTopic,
)
from src.agent.regulatory_assertions import build_assertions_from_structured_answer


class Phase7PipelineError(RuntimeError):
    """
    Raised when Phase 7 pipeline artifacts cannot be loaded or persisted.
    """


def _utc_now_iso() -> str:
    return datetime.now(
        timezone.utc
    ).isoformat()


def _canonical_json_bytes(
    value: Any,
) -> bytes:
    if isinstance(
        value,
        BaseModel,
    ):
        value = value.model_dump(
            mode="json"
        )

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(
            ",",
            ":",
        ),
    ).encode(
        "utf-8"
    )


def _sha256_bytes(
    value: bytes,
) -> str:
    return hashlib.sha256(
        value
    ).hexdigest()


def _sha256_text(
    value: str,
) -> str:
    return _sha256_bytes(
        value.encode(
            "utf-8"
        )
    )


def _sha256_model(
    value: BaseModel,
) -> str:
    return _sha256_bytes(
        _canonical_json_bytes(
            value
        )
    )


def _read_json_file(
    path: str | Path,
) -> Any:
    resolved_path = Path(path)

    try:
        raw_text = resolved_path.read_text(
            encoding="utf-8-sig",
        )
    except FileNotFoundError as exc:
        raise Phase7PipelineError(
            f"Required Phase 7 file does not exist: {resolved_path}"
        ) from exc
    except OSError as exc:
        raise Phase7PipelineError(
            f"Unable to read Phase 7 file: {resolved_path}"
        ) from exc

    try:
        return json.loads(
            raw_text
        )
    except json.JSONDecodeError as exc:
        raise Phase7PipelineError(
            f"Invalid JSON in {resolved_path}: "
            f"line {exc.lineno}, column {exc.colno}."
        ) from exc


def load_approved_phase7_baseline(
    path: str | Path,
) -> Phase7ApprovedBaseline:
    """
    Load and validate one approved Phase 7 baseline.
    """

    try:
        return Phase7ApprovedBaseline.model_validate(
            _read_json_file(
                path
            )
        )
    except ValidationError as exc:
        raise Phase7PipelineError(
            f"Invalid approved Phase 7 baseline: {path}"
        ) from exc


def _build_fingerprints(
    *,
    package: EvidencePackage,
    baseline: Phase7ApprovedBaseline | None,
) -> Phase7ArtifactFingerprints:
    authoritative_prompt = build_authoritative_evidence_prompt(
        package
    )

    return Phase7ArtifactFingerprints(
        system_prompt_sha256=_sha256_text(
            STRUCTURED_ZONING_SYSTEM_PROMPT
        ),
        authoritative_prompt_sha256=_sha256_text(
            authoritative_prompt
        ),
        evidence_package_sha256=_sha256_model(
            package
        ),
        approved_baseline_sha256=(
            _sha256_model(
                baseline
            )
            if baseline is not None
            else None
        ),
    )


def run_phase7_pipeline(
    package: EvidencePackage,
    *,
    client: StructuredOutputClient | None = None,
    model: str | None = None,
    baseline: Phase7ApprovedBaseline | None = None,
    case_id: str | None = None,
    run_id: str | None = None,
    started_at_utc: str | None = None,
) -> Phase7PipelineResult:
    """
    Run the complete in-memory Phase 7 workflow with observability metadata.
    """

    resolved_model = resolve_openai_zoning_model(
        model
    )

    resolved_case_id = (
        case_id.strip()
        if case_id is not None and case_id.strip()
        else None
    )

    if baseline is not None:
        if (
            resolved_case_id is not None
            and resolved_case_id != baseline.case_id
        ):
            raise Phase7PipelineError(
                "Explicit case_id does not match the approved baseline: "
                f"case_id={resolved_case_id!r}, "
                f"baseline.case_id={baseline.case_id!r}."
            )

        resolved_case_id = baseline.case_id

    resolved_run_id = (
        run_id.strip()
        if run_id is not None and run_id.strip()
        else uuid4().hex
    )

    resolved_started_at_utc = (
        started_at_utc
        if started_at_utc is not None
        else _utc_now_iso()
    )

    pipeline_started_at = perf_counter()

    fingerprints = _build_fingerprints(
        package=package,
        baseline=baseline,
    )

    answer, llm_execution = (
        generate_answer_from_evidence_package_with_metadata(
            package,
            client=client,
            model=resolved_model,
            verify_supporting_text=True,
        )
    )

    quality_report = evaluate_structured_zoning_answer(
        answer,
        package=package,
    )

    regression_report = None

    if baseline is not None:
        regression_report = compare_phase7_to_baseline(
            baseline=baseline,
            answer=answer,
            quality_report=quality_report,
        )

    if not quality_report.passed:
        status = Phase7PipelineStatus.QUALITY_FAILED
    elif (
        regression_report is not None
        and not regression_report.passed
    ):
        status = Phase7PipelineStatus.REGRESSION_FAILED
    elif (
        quality_report.requires_review
        or (
            regression_report is not None
            and regression_report.review_change_count > 0
        )
    ):
        status = Phase7PipelineStatus.COMPLETED_WITH_REVIEW
    else:
        status = Phase7PipelineStatus.COMPLETED

    completed_at_utc = _utc_now_iso()

    duration_ms = max(
        0,
        round(
            (
                perf_counter()
                - pipeline_started_at
            )
            * 1000
        ),
    )

    return Phase7PipelineResult(
        run_id=resolved_run_id,
        case_id=resolved_case_id,
        started_at_utc=resolved_started_at_utc,
        completed_at_utc=completed_at_utc,
        duration_ms=duration_ms,
        model=resolved_model,
        citation_validation="strict",
        status=status,
        fingerprints=fingerprints,
        llm=llm_execution,
        answer=answer,
        regulatory_assertions=build_assertions_from_structured_answer(answer),
        quality_report=quality_report,
        regression_report=regression_report,
    )


def run_phase7_pipeline_from_phase6_files(
    *,
    prompt_path: str | Path,
    evidence_bundle_path: str | Path,
    normalized_result_path: str | Path | None = None,
    address: str | None = None,
    topics: Collection[ZoningTopic | str] | None = None,
    document_title_overrides: Mapping[str, str] | None = None,
    client: StructuredOutputClient | None = None,
    model: str | None = None,
    baseline: Phase7ApprovedBaseline | None = None,
    case_id: str | None = None,
    run_id: str | None = None,
    started_at_utc: str | None = None,
) -> tuple[
    EvidencePackage,
    Phase7PipelineResult,
]:
    """
    Load Phase 6 artifacts and execute the complete Phase 7 workflow.
    """

    package = load_evidence_package_from_phase6_files(
        prompt_path=prompt_path,
        evidence_bundle_path=evidence_bundle_path,
        normalized_result_path=normalized_result_path,
        address=address,
        topics=topics,
        document_title_overrides=document_title_overrides,
    )

    result = run_phase7_pipeline(
        package,
        client=client,
        model=model,
        baseline=baseline,
        case_id=case_id,
        run_id=run_id,
        started_at_utc=started_at_utc,
    )

    return (
        package,
        result,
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

        raise Phase7PipelineError(
            f"Unable to write Phase 7 artifact: {path}"
        ) from exc


def _artifact_payloads(
    *,
    package: EvidencePackage,
    result: Phase7PipelineResult,
) -> dict[str, Any]:
    payloads: dict[str, Any] = {
        "evidence_package.json": package.model_dump(
            mode="json"
        ),
        "structured_zoning_answer.json": result.answer.model_dump(
            mode="json"
        ),
        "quality_report.json": result.quality_report.model_dump(
            mode="json"
        ),
        "pipeline_result.json": result.model_dump(
            mode="json"
        ),
    }

    if result.regression_report is not None:
        payloads["regression_report.json"] = (
            result.regression_report.model_dump(
                mode="json"
            )
        )

    return payloads


def persist_phase7_pipeline_artifacts(
    *,
    package: EvidencePackage,
    result: Phase7PipelineResult,
    output_dir: str | Path,
    archive_run: bool = False,
) -> dict[str, Path]:
    """
    Persist latest artifacts and optionally create an immutable run archive.

    Existing tests can keep archive_run=False. Production CLI runs should use
    archive_run=True.
    """

    resolved_output_dir = Path(
        output_dir
    )

    payloads = _artifact_payloads(
        package=package,
        result=result,
    )

    paths: dict[str, Path] = {}

    for filename, payload in payloads.items():
        latest_path = (
            resolved_output_dir
            / filename
        )

        _write_json_atomic(
            latest_path,
            payload,
        )

        paths[
            filename.removesuffix(
                ".json"
            )
        ] = latest_path

    if archive_run:
        archive_dir = (
            resolved_output_dir
            / "runs"
            / result.run_id
        )

        for filename, payload in payloads.items():
            archive_path = (
                archive_dir
                / filename
            )

            _write_json_atomic(
                archive_path,
                payload,
            )

            paths[
                "archive_"
                + filename.removesuffix(
                    ".json"
                )
            ] = archive_path

    return paths


def persist_phase7_failure_report(
    *,
    output_dir: str | Path,
    report: Phase7FailureReport,
    archive_run: bool = True,
) -> dict[str, Path]:
    """
    Persist a safe failure report without overwriting successful artifacts.
    """

    resolved_output_dir = Path(
        output_dir
    )

    latest_failure_path = (
        resolved_output_dir
        / "latest_failure.json"
    )

    _write_json_atomic(
        latest_failure_path,
        report.model_dump(
            mode="json"
        ),
    )

    paths = {
        "latest_failure": latest_failure_path,
    }

    if archive_run:
        archive_failure_path = (
            resolved_output_dir
            / "runs"
            / report.run_id
            / "failure_report.json"
        )

        _write_json_atomic(
            archive_failure_path,
            report.model_dump(
                mode="json"
            ),
        )

        paths["archive_failure"] = (
            archive_failure_path
        )

    return paths
