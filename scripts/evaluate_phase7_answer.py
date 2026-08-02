from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.llm.structured_answer_quality import (
    evaluate_structured_zoning_answer,
)
from src.schemas.evidence_package import EvidencePackage
from src.schemas.structured_zoning_answer import (
    StructuredZoningAnswer,
)


DEFAULT_PHASE7_DIR = Path(
    "evidence/case_B/phase7"
)


def _read_json(
    path: Path,
) -> Any:
    try:
        raw_text = path.read_text(
            encoding="utf-8-sig",
        )
    except FileNotFoundError as exc:
        raise ValueError(
            f"Required Phase 7 artifact does not exist: {path}"
        ) from exc

    try:
        return json.loads(raw_text)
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
            "Evaluate a generated Phase 7 structured zoning answer "
            "using deterministic quality gates."
        )
    )

    parser.add_argument(
        "--phase7-dir",
        type=Path,
        default=DEFAULT_PHASE7_DIR,
    )

    parser.add_argument(
        "--package",
        type=Path,
        default=None,
        help="Optional explicit evidence_package.json path.",
    )

    parser.add_argument(
        "--answer",
        type=Path,
        default=None,
        help="Optional explicit structured_zoning_answer.json path.",
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional explicit quality_report.json path.",
    )

    parser.add_argument(
        "--fail-on-review",
        action="store_true",
        help=(
            "Return exit code 2 when the report passes but requires "
            "manual review. By default, only blocking errors return "
            "a nonzero exit code."
        ),
    )

    return parser


def main() -> int:
    args = _build_parser().parse_args()

    package_path = (
        args.package
        or args.phase7_dir / "evidence_package.json"
    )

    answer_path = (
        args.answer
        or args.phase7_dir / "structured_zoning_answer.json"
    )

    output_path = (
        args.output
        or args.phase7_dir / "quality_report.json"
    )

    try:
        package = EvidencePackage.model_validate(
            _read_json(package_path)
        )

        answer = StructuredZoningAnswer.model_validate(
            _read_json(answer_path)
        )

        report = evaluate_structured_zoning_answer(
            answer,
            package=package,
        )

        _write_json_atomic(
            output_path,
            report.model_dump(mode="json"),
        )

        print("=" * 72)
        print("PHASE 7 QUALITY EVALUATION")
        print("=" * 72)
        print(f"Address:          {report.address}")
        print(f"Passed:           {report.passed}")
        print(f"Requires review:  {report.requires_review}")
        print(f"Errors:           {report.error_count}")
        print(f"Warnings:         {report.warning_count}")
        print(f"Information:      {report.info_count}")
        print(
            "Topics:           "
            + ", ".join(report.evaluated_topics)
        )
        print(
            "Unresolved:       "
            + (
                ", ".join(report.unresolved_topics)
                if report.unresolved_topics
                else "none"
            )
        )
        print(f"Saved:            {output_path}")
        print()
        print(report.summary)

        if not report.passed:
            return 1

        if (
            args.fail_on_review
            and report.requires_review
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
