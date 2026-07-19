from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.agent.phase7_acceptance import (
    Phase7AcceptanceError,
    evaluate_phase7_acceptance,
    load_phase7_acceptance_inputs,
    persist_phase7_acceptance_report,
)


DEFAULT_PHASE7_DIR = Path(
    "evidence/case_B/phase7"
)

DEFAULT_BASELINE_PATH = Path(
    "baselines/case_B/phase7_approved_baseline.json"
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Run the final offline Phase 7 acceptance gate. "
            "No OpenAI request is made."
        )
    )

    parser.add_argument(
        "--phase7-dir",
        type=Path,
        default=DEFAULT_PHASE7_DIR,
    )

    parser.add_argument(
        "--baseline",
        type=Path,
        default=DEFAULT_BASELINE_PATH,
    )

    parser.add_argument(
        "--acknowledge-review",
        action="store_true",
        help=(
            "Explicitly acknowledge quality warnings, review-only regression "
            "changes, and performance threshold warnings for this run."
        ),
    )

    parser.add_argument(
        "--require-archive",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Require the immutable runs/<run_id>/pipeline_result.json archive. "
            "Enabled by default."
        ),
    )

    parser.add_argument(
        "--archive-report",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Archive acceptance_report.json under runs/<run_id>. "
            "Enabled by default."
        ),
    )

    parser.add_argument(
        "--max-input-tokens-warning",
        type=int,
        default=25_000,
    )

    parser.add_argument(
        "--max-pipeline-duration-ms-warning",
        type=int,
        default=30_000,
    )

    return parser


def main() -> int:
    args = _build_parser().parse_args()

    try:
        (
            package,
            answer,
            quality_report,
            regression_report,
            pipeline_result,
            baseline,
            archived_pipeline_result,
        ) = load_phase7_acceptance_inputs(
            phase7_dir=args.phase7_dir,
            baseline_path=args.baseline,
            archive_required=args.require_archive,
        )

        report = evaluate_phase7_acceptance(
            package=package,
            answer=answer,
            quality_report=quality_report,
            regression_report=regression_report,
            pipeline_result=pipeline_result,
            baseline=baseline,
            archived_pipeline_result=archived_pipeline_result,
            archive_required=args.require_archive,
            review_acknowledged=args.acknowledge_review,
            max_input_tokens_warning=(
                args.max_input_tokens_warning
            ),
            max_pipeline_duration_ms_warning=(
                args.max_pipeline_duration_ms_warning
            ),
        )

        paths = persist_phase7_acceptance_report(
            phase7_dir=args.phase7_dir,
            report=report,
            archive_report=args.archive_report,
        )

        print("=" * 72)
        print("PHASE 7 FINAL ACCEPTANCE")
        print("=" * 72)
        print(f"Case:                 {report.case_id}")
        print(f"Run ID:               {report.run_id}")
        print(f"Accepted:             {report.accepted}")
        print(f"Requires review:      {report.requires_review}")
        print(
            "Review acknowledged: "
            f"{report.review_acknowledged}"
        )
        print(f"Errors:               {report.error_count}")
        print(f"Warnings:             {report.warning_count}")
        print(f"Information:          {report.info_count}")
        print(
            "Quality warnings:     "
            + (
                ", ".join(
                    report.quality_warning_check_ids
                )
                if report.quality_warning_check_ids
                else "none"
            )
        )
        print(
            "Regression reviews:   "
            + (
                ", ".join(
                    report.regression_review_change_ids
                )
                if report.regression_review_change_ids
                else "none"
            )
        )
        print()
        print("Artifacts:")

        for name, path in paths.items():
            print(f"  {name}: {path}")

        print()
        print(report.summary)

        if report.error_count > 0:
            print()
            print("PHASE 7.10 FAILED")
            return 1

        if not report.accepted:
            print()
            print(
                "PHASE 7.10 REVIEW ACKNOWLEDGMENT REQUIRED"
            )
            return 2

        print()
        print("PHASE 7.10 COMPLETE")
        return 0

    except (
        OSError,
        ValueError,
        Phase7AcceptanceError,
    ) as exc:
        print(
            f"[ERROR] {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
