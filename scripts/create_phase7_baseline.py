from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.llm.phase7_baseline import (
    create_approved_phase7_baseline,
)
from src.schemas.phase7_evaluation import (
    Phase7EvaluationReport,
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
            "Create an approved semantic regression baseline from "
            "reviewed Phase 7 artifacts."
        )
    )

    parser.add_argument(
        "--case-id",
        default="case_B",
    )

    parser.add_argument(
        "--phase7-dir",
        type=Path,
        default=DEFAULT_PHASE7_DIR,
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
        default=DEFAULT_BASELINE_PATH,
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help=(
            "Allow replacement of an existing approved baseline. "
            "Use only after manual review."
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

    try:
        if args.output.exists() and not args.overwrite:
            raise ValueError(
                f"Approved baseline already exists: {args.output}. "
                "Pass --overwrite only after reviewing the new result."
            )

        answer = StructuredZoningAnswer.model_validate(
            _read_json(answer_path)
        )

        quality_report = Phase7EvaluationReport.model_validate(
            _read_json(quality_path)
        )

        baseline = create_approved_phase7_baseline(
            case_id=args.case_id,
            answer=answer,
            quality_report=quality_report,
        )

        _write_json_atomic(
            args.output,
            baseline.model_dump(mode="json"),
        )

        print("=" * 72)
        print("PHASE 7 APPROVED BASELINE")
        print("=" * 72)
        print(f"Case:              {baseline.case_id}")
        print(f"Address:           {baseline.address}")
        print(
            "Topics:            "
            + ", ".join(
                topic.value
                for topic in baseline.required_topics
            )
        )
        print(
            "Allowed unresolved: "
            + (
                ", ".join(
                    topic.value
                    for topic in baseline.allowed_unresolved_topics
                )
                if baseline.allowed_unresolved_topics
                else "none"
            )
        )
        print(
            "Maximum warnings:  "
            f"{baseline.quality.maximum_warning_count}"
        )
        print(f"Saved:             {args.output}")
        print()
        print(
            "Baseline created. Commit this file only after manual approval."
        )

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
