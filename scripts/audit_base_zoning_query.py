from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.base_zoning_pipeline import answer_base_zoning_question


FIXTURE_PATH = Path("data/production_audit_fixtures/phase14_base_zoning_addresses.json")


def _fixture_for_address(address: str) -> dict | None:
    fixtures = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))["cases"]
    for fixture in fixtures.values():
        if fixture["input_address"].lower() == address.lower():
            return fixture
    return None


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit('usage: python -m scripts.audit_base_zoning_query "ADDRESS" "QUESTION"')
    address, question = sys.argv[1], sys.argv[2]
    fixture = _fixture_for_address(address)
    if not fixture:
        raise SystemExit("address is not in deterministic Phase 14 fixture set")
    answer = answer_base_zoning_question(
        base_zone=fixture["base_zone"],
        question=question,
        address=address,
        historic_district=fixture.get("historic_district"),
    )
    print("address:", address)
    print("parcel:", "fixture_only")
    print("district:", answer.district)
    print("applicable documents:", ",".join(answer.applicable_document_ids))
    for bundle in answer.topic_bundles:
        print("topic:", bundle.topic.value)
        print("  allowed sections:", ",".join(bundle.request.allowed_section_ids))
        print("  matched sections:", ",".join(sorted({str(item.get("section_id")) for item in bundle.evidence})))
        print("  evidence count:", len(bundle.evidence))
        print("  answer status:", bundle.answer_status)
        print("  readiness:", bundle.readiness.value)
        print("  requires project details:", bundle.requires_project_details)
        if bundle.answer:
            print("  answer:", bundle.answer)
        print("  source indexes:", ",".join(str(index) for index in bundle.source_indexes))
        if bundle.blocking_diagnostics:
            print("  diagnostics:", " | ".join(bundle.blocking_diagnostics))
        if bundle.reconciliation:
            print("  audit_as_of:", bundle.reconciliation.get("audit_as_of"))
            print("  valid_as_of:", bundle.reconciliation.get("valid_as_of"))
            print("  blocking:", ",".join(bundle.reconciliation.get("blocking_uncodified_ordinance_ids", [])))


if __name__ == "__main__":
    main()
