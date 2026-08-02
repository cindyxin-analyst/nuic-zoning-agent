from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from src.evaluation import GoldenCase, evaluate_golden_cases


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases", type=Path,
        default=Path("tests/golden_cases/templates.json"),
    )
    parser.add_argument(
        "--status", choices=["all", "reviewed"], default="all",
        help="Evaluate all loaded cases or only formally reviewed cases.",
    )
    arguments = parser.parse_args()
    payload = json.loads(arguments.cases.read_text(encoding="utf-8"))
    cases = [GoldenCase.model_validate(item) for item in payload["cases"]]
    if arguments.status == "reviewed":
        cases = [
            case for case in cases
            if case.status == "reviewed" and case.human_reviewed
        ]
    summary = evaluate_golden_cases(
        cases,
        lambda _case: {
            "documents": [], "zone": None, "topics": [], "status": "not_run"
        },
    )
    print(summary.model_dump_json(indent=2))
    return 0 if summary.threshold_evaluation_status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
