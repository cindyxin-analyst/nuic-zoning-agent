from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.property_qa import answer_property_question
from src.schemas.property_qa import PropertyQuestionResolutionMode


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit('usage: python -m scripts.audit_property_question "ADDRESS" "QUESTION"')
    address, question = sys.argv[1], sys.argv[2]
    answer = answer_property_question(
        address=address,
        question=question,
        resolution_mode=PropertyQuestionResolutionMode.TEST_FIXTURE,
    )
    print("address:", answer.address)
    print("normalized_address:", answer.normalized_address)
    print("question:", answer.question)
    print("answer_status:", answer.answer_status.value)
    print("applicable_documents:", ",".join(answer.audit_metadata.applicable_document_ids))
    print("evidence_documents:", ",".join(answer.evidence_document_ids))
    print("excluded_documents:", ",".join(document.document_id for document in answer.excluded_documents))
    print("answer:", answer.answer)
    print("claims:")
    for claim in answer.answer_claims:
        print(f"  - {claim.claim_id} {claim.topic} citations={claim.citation_numbers}: {claim.text}")
    print("supporting_sources:")
    for source in answer.supporting_sources:
        print(f"  [{source.citation_number}] {source.document_title} | {source.display_locator}")
    print("important_notes:")
    for note in answer.important_notes:
        print("  -", note)
    print("topic_results:")
    for topic in answer.topic_results:
        print(f"  - {topic.topic}: {topic.answer_status}; sections={','.join(topic.section_ids)}")
    print("rdp_rules:")
    for rule in answer.rdp_development_rules:
        print(f"  - {rule.topic.value}: {rule.value}; zone={rule.zone_scope}; page={rule.page_number}; sources={','.join(rule.source_indexes)}; conditions={'; '.join(rule.conditions)}")
    print("claim_diagnostics:", answer.audit_metadata.claim_diagnostics)


if __name__ == "__main__":
    main()
