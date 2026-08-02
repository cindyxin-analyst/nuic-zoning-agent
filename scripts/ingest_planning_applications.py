from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path

from src.planning_precedents.ingestion import ingest_planning_application
from src.settings import get_settings


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-date", required=True)
    parser.add_argument("--to-date", required=True)
    parser.add_argument("--board", required=True, choices=("planning", "zoning"))
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--records-json", required=True)
    args = parser.parse_args()
    settings = get_settings()
    if args.limit > settings.max_cases_per_ingestion_run:
        raise SystemExit("MAX_CASES_PER_INGESTION_RUN exceeded.")
    start, end = date.fromisoformat(args.from_date), date.fromisoformat(args.to_date)
    if end < start: raise SystemExit("Invalid date range.")
    records = json.loads(Path(args.records_json).read_text(encoding="utf-8"))[:args.limit]
    for record in records:
        ingest_planning_application(record, settings=settings)
    print(f"Indexed {len(records)} bounded planning application records.")


if __name__ == "__main__":
    main()
