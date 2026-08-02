from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from src.agent.structured_zoning_pipeline import (
    Phase7PipelineError,
    load_approved_phase7_baseline,
    persist_phase7_failure_report,
    persist_phase7_pipeline_artifacts,
    run_phase7_pipeline_from_phase6_files,
)
from src.llm.openai_structured_output import (
    StructuredOutputLLMError,
    resolve_openai_zoning_model,
)
from src.llm.phase6_artifact_adapter import (
    Phase6ArtifactAdapterError,
)
from src.schemas.phase7_pipeline import (
    Phase7FailureReport,
)


DEFAULT_PHASE6_DIR = Path(
    "evidence/case_B/phase6"
)

DEFAULT_PHASE7_DIR = Path(
    "evidence/case_B/phase7"
)


def _utc_now_iso() -> str:
    return datetime.now(
        timezone.utc
    ).isoformat()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run Phase 7 with structured generation, strict grounding, "
            "quality evaluation, regression comparison, observability, "
            "and immutable run archives."
        )
    )

    parser.add_argument(
        "--phase6-dir",
        type=Path,
        default=DEFAULT_PHASE6_DIR,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_PHASE7_DIR,
    )

    parser.add_argument(
        "--prompt",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--bundle",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--normalized-result",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--address",
        type=str,
        default=None,
    )

    parser.add_argument(
        "--topics",
        nargs="+",
        default=None,
    )

    parser.add_argument(
        "--model",
        type=str,
        default=None,
    )

    parser.add_argument(
        "--case-id",
        type=str,
        default=None,
    )

    parser.add_argument(
        "--baseline",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--archive-run",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Store an immutable copy under output-dir/runs/<run_id>. "
            "Enabled by default."
        ),
    )

    parser.add_argument(
        "--fail-on-review",
        action="store_true",
    )

    return parser


def main() -> int:
    args = _build_parser().parse_args()

    run_id = uuid4().hex
    started_at_utc = _utc_now_iso()
    resolved_model = (
        args.model.strip()
        if args.model is not None and args.model.strip()
        else "unresolved"
    )

    prompt_path = (
        args.prompt
        or args.phase6_dir / "zoning_answer_prompt.txt"
    )

    bundle_path = (
        args.bundle
        or args.phase6_dir / "evidence_bundle.json"
    )

    normalized_result_path = (
        args.normalized_result
        or args.phase6_dir / "normalized_zoning_result.json"
    )

    if not normalized_result_path.exists():
        normalized_result_path = None

    try:
        resolved_model = resolve_openai_zoning_model(
            args.model
        )

        baseline = (
            load_approved_phase7_baseline(
                args.baseline
            )
            if args.baseline is not None
            else None
        )

        package, result = run_phase7_pipeline_from_phase6_files(
            prompt_path=prompt_path,
            evidence_bundle_path=bundle_path,
            normalized_result_path=normalized_result_path,
            address=args.address,
            topics=args.topics,
            model=resolved_model,
            baseline=baseline,
            case_id=args.case_id,
            run_id=run_id,
            started_at_utc=started_at_utc,
        )

        artifacts = persist_phase7_pipeline_artifacts(
            package=package,
            result=result,
            output_dir=args.output_dir,
            archive_run=args.archive_run,
        )

        print("=" * 72)
        print("PHASE 7 PRODUCTION PIPELINE")
        print("=" * 72)
        print(f"Run ID:              {result.run_id}")
        print(f"Case:                {result.case_id or 'not specified'}")
        print(f"Address:             {result.answer.address}")
        print(f"Requested model:     {result.llm.requested_model}")
        print(
            "Returned model:      "
            f"{result.llm.returned_model or 'not reported'}"
        )
        print(
            "OpenAI request ID:   "
            f"{result.llm.request_id or 'not reported'}"
        )
        print(
            "OpenAI response ID:  "
            f"{result.llm.response_id or 'not reported'}"
        )
        print(
            "Response status:     "
            f"{result.llm.response_status or 'not reported'}"
        )
        print(f"LLM duration:        {result.llm.duration_ms} ms")
        print(f"Pipeline duration:   {result.duration_ms} ms")

        usage = result.llm.usage

        print(
            "Input tokens:        "
            f"{usage.input_tokens if usage.input_tokens is not None else 'n/a'}"
        )
        print(
            "Cached input tokens: "
            f"{usage.cached_input_tokens if usage.cached_input_tokens is not None else 'n/a'}"
        )
        print(
            "Output tokens:       "
            f"{usage.output_tokens if usage.output_tokens is not None else 'n/a'}"
        )
        print(
            "Reasoning tokens:    "
            f"{usage.reasoning_output_tokens if usage.reasoning_output_tokens is not None else 'n/a'}"
        )
        print(
            "Total tokens:        "
            f"{usage.total_tokens if usage.total_tokens is not None else 'n/a'}"
        )

        print(f"Status:              {result.status.value}")
        print(
            "Quality passed:      "
            f"{result.quality_report.passed}"
        )
        print(
            "Requires review:     "
            f"{result.quality_report.requires_review}"
        )

        if result.regression_report is not None:
            print(
                "Regression passed:   "
                f"{result.regression_report.passed}"
            )
            print(
                "Regressions:         "
                f"{result.regression_report.regression_count}"
            )
            print(
                "Review changes:      "
                f"{result.regression_report.review_change_count}"
            )

        print(
            "Evidence fingerprint: "
            f"{result.fingerprints.evidence_package_sha256[:16]}..."
        )
        print(
            "Prompt fingerprint:   "
            f"{result.fingerprints.authoritative_prompt_sha256[:16]}..."
        )

        print()
        print("Artifacts:")

        for artifact_name, artifact_path in artifacts.items():
            print(
                f"  {artifact_name}: {artifact_path}"
            )

        if result.status.value in {
            "quality_failed",
            "regression_failed",
        }:
            print()
            print("PHASE 7.9 FAILED")
            return 1

        has_review_condition = (
            result.quality_report.requires_review
            or (
                result.regression_report is not None
                and result.regression_report.review_change_count > 0
            )
        )

        if (
            args.fail_on_review
            and has_review_condition
        ):
            print()
            print("PHASE 7.9 REQUIRES REVIEW")
            return 2

        print()
        print("PHASE 7.9 COMPLETE")
        return 0

    except (
        OSError,
        ValueError,
        ValidationError,
        Phase6ArtifactAdapterError,
        Phase7PipelineError,
        StructuredOutputLLMError,
    ) as exc:
        failure_report = Phase7FailureReport(
            run_id=run_id,
            case_id=args.case_id,
            started_at_utc=started_at_utc,
            failed_at_utc=_utc_now_iso(),
            model=resolved_model,
            error_type=type(exc).__name__,
            error_message=str(exc),
            request_id=getattr(
                exc,
                "request_id",
                None,
            ),
            status_code=getattr(
                exc,
                "status_code",
                None,
            ),
            retryable=getattr(
                exc,
                "retryable",
                None,
            ),
        )

        print(
            f"[ERROR] {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )

        try:
            failure_paths = persist_phase7_failure_report(
                output_dir=args.output_dir,
                report=failure_report,
                archive_run=args.archive_run,
            )
        except Exception as persistence_error:
            print(
                "Unable to persist the Phase 7 failure report: "
                f"{type(persistence_error).__name__}: "
                f"{persistence_error}",
                file=sys.stderr,
            )
        else:
            for name, path in failure_paths.items():
                print(
                    f"{name}: {path}",
                    file=sys.stderr,
                )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
