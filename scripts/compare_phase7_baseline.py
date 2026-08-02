from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.llm.phase7_baseline import (
    compare_phase7_to_baseline,
)
from src.schemas.phase7_evaluation import (
    Phase7EvaluationReport,
)
from src.schemas.phase7_regression import (
    Phase7ApprovedBaseline,
)
from src.schemas.structured_zoning_answer import (
    StructuredZoningAnswer,
)


DEFAULT_PHASE7_DIR = Path(
    "evidence/case_B/phase7"
)

DEFAULT_BASELINE_PATH = Path(
    "baselines/case_B/phase7_approved_baseline.json"
)


def _read_json(path: Path) -> Any:
    try:
        return json.loads(
            path.read_text(
                encoding="utf-8-sig",
            )
        )
    except FileNotFoundError as exc:
        raise ValueError(
            f"Required artifact does not exist: {path}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON in {path}: "
            f"line {exc.lineno}, column {exc.colno}."
        ) from exc


def _write_json_atomic(
    path: Path,
    payload: Any,
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = path.with_name(
        f".{path.name}.tmp"
    )

    temporary_path.write_text(
        json.dumps(
            payload,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    temporary_path.replace(path)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Compare current Phase 7 artifacts with an approved "
            "semantic regression baseline."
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
        "--answer",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--quality-report",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=None,
    )

    parser.add_argument(
        "--fail-on-review-change",
        action="store_true",
        help=(
            "Return exit code 2 when citation or unexpected-topic "
            "changes require review."
        ),
    )

    return parser


def main() -> int:
    args = _build_parser().parse_args()

    answer_path = (
        args.answer
        or args.phase7_dir / "structured_zoning_answer.json"
    )

    quality_path = (
        args.quality_report
        or args.phase7_dir / "quality_report.json"
    )

    output_path = (
        args.output
        or args.phase7_dir / "regression_report.json"
    )

    try:
        baseline = Phase7ApprovedBaseline.model_validate(
            _read_json(args.baseline)
        )

        answer = StructuredZoningAnswer.model_validate(
            _read_json(answer_path)
        )

        quality_report = Phase7EvaluationReport.model_validate(
            _read_json(quality_path)
        )

        report = compare_phase7_to_baseline(
            baseline=baseline,
            answer=answer,
            quality_report=quality_report,
        )

        _write_json_atomic(
            output_path,
            report.model_dump(mode="json"),
        )

        print("=" * 72)
        print("PHASE 7 REGRESSION COMPARISON")
        print("=" * 72)
        print(f"Case:             {report.case_id}")
        print(f"Passed:           {report.passed}")
        print(f"Regressions:      {report.regression_count}")
        print(f"Review changes:   {report.review_change_count}")
        print(f"Improvements:     {report.improvement_count}")
        print(f"Saved:            {output_path}")
        print()
        print(report.summary)

        if not report.passed:
            return 1

        if (
            args.fail_on_review_change
            and report.review_change_count > 0
        ):
            return 2

        return 0

    except (
        OSError,
        ValueError,
        ValidationError,
    ) as exc:
        print(
            f"[ERROR] {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())
