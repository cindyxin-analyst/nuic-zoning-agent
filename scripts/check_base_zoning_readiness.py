from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.base_zoning_pipeline import load_base_zoning_districts
from src.base_zoning_readiness import READINESS_TOPICS, build_base_zoning_readiness_matrix
from src.schemas.base_zoning import TopicReadinessStatus


def main() -> None:
    districts = sorted(load_base_zoning_districts())
    matrix = build_base_zoning_readiness_matrix(districts=districts, topics=READINESS_TOPICS)
    by_key = {(entry.district, entry.topic): entry for entry in matrix.entries}
    print("District | " + " | ".join(topic.value for topic in READINESS_TOPICS))
    for district in districts:
        cells = []
        for topic in READINESS_TOPICS:
            entry = by_key[(district, topic)]
            cells.append(_cell(entry.readiness))
        print(f"{district} | " + " | ".join(cells))
    print("Overall:", matrix.overall_status.value)
    if matrix.blockers:
        print("Blockers:")
        for blocker in matrix.blockers:
            print(" -", blocker)


def _cell(status: TopicReadinessStatus) -> str:
    return {
        TopicReadinessStatus.READY: "ready",
        TopicReadinessStatus.PARTIAL: "partial",
        TopicReadinessStatus.NOT_APPLICABLE: "n/a",
        TopicReadinessStatus.BLOCKED_MISSING_SECTION: "blocked:section",
        TopicReadinessStatus.BLOCKED_MISSING_EVIDENCE: "blocked:evidence",
        TopicReadinessStatus.BLOCKED_CURRENCY: "blocked:currency",
        TopicReadinessStatus.REQUIRES_PROJECT_DETAILS: "project-facts",
    }[status]


if __name__ == "__main__":
    main()
