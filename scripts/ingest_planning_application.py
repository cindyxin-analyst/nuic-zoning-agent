from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.planning_precedents.ingestion import ingest_planning_application


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("case_id", nargs="?")
    parser.add_argument("--case-number")
    parser.add_argument("--address")
    parser.add_argument("--record-json")
    args = parser.parse_args()
    if not args.record_json:
        raise SystemExit("Administrator must supply a discovered registered-source --record-json artifact.")
    record = json.loads(Path(args.record_json).read_text(encoding="utf-8"))
    if args.case_id: record["case_id"] = args.case_id
    if args.case_number: record["case_number"] = args.case_number
    if args.address: record["address"] = args.address
    result = ingest_planning_application(record)
    print(f"Indexed planning precedent {result['case'].case_id}: {result['case'].extraction_status}")


if __name__ == "__main__":
    main()
