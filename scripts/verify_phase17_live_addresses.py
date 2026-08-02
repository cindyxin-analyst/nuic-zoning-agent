from __future__ import annotations

import json
from pathlib import Path

from src.agent.demo_orchestrator import retrieve_live_zoning_context
from src.property_qa import answer_property_question, property_context_from_demo_result

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    ("Jackson Hill", "127-129 Warner Ave, Jersey City, NJ"),
    ("Journal Square", "2859 Kennedy Blvd, Jersey City, NJ"),
    ("R-1", "285 Liberty Ave, Jersey City, NJ"),
    ("Jackson Hill repeat", "127-129 Warner Ave, Jersey City, NJ"),
]
QUESTIONS = [
    "What is the maximum height?",
    "What are the setbacks?",
    "What is the maximum lot coverage?",
    "What can I build here?",
]


def main() -> None:
    results = []
    for label, address in CASES:
        context = retrieve_live_zoning_context(address)
        property_record, zoning = property_context_from_demo_result(context, address=address)
        questions = []
        for question in QUESTIONS:
            response = answer_property_question(
                address=address,
                question=question,
                property_record=property_record,
                zoning_record=zoning,
            )
            questions.append({
                "question": question,
                "answer_status": response.answer_status.value,
                "applicable_document_ids": response.audit_metadata.applicable_document_ids,
                "retrieved_document_ids": response.audit_metadata.claim_diagnostics.get("retrieved_document_ids", []),
                "rejected_document_ids": response.audit_metadata.claim_diagnostics.get("rejected_document_ids", []),
                "final_source_document_ids": sorted({item.document_id for item in response.supporting_sources}),
                "evidence_status": response.audit_metadata.claim_diagnostics.get("evidence_validation_result"),
                "source_locators": [
                    {"document_id": item.document_id, "page": item.page_number, "section": item.section_id}
                    for item in response.supporting_sources
                ],
            })
        results.append({
            "label": label,
            "address": address,
            "normalized_address": property_record.normalized_address,
            "block": property_record.block,
            "lot": property_record.lot,
            "base_zone": zoning.base_zone,
            "redevelopment_plan": zoning.redevelopment_plan,
            "subdistrict": zoning.subdistrict,
            "historic_district": zoning.historic_district,
            "overlays": zoning.overlay_zones,
            "questions": questions,
        })
    first, repeated = results[0], results[-1]
    first_scope = [item["applicable_document_ids"] for item in first["questions"]]
    repeat_scope = [item["applicable_document_ids"] for item in repeated["questions"]]
    payload = {
        "status": "passed" if first_scope == repeat_scope else "failed",
        "sequential_scope_isolation": first_scope == repeat_scope,
        "cases": results,
    }
    output = ROOT / "artifacts" / "phase17_5_live_address_verification.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    lines = [f"Status: {payload['status']}", f"Sequential isolation: {payload['sequential_scope_isolation']}"]
    for item in results:
        lines.extend([
            "", item["label"], f"Address: {item['normalized_address']}",
            f"Block/Lot: {item['block']}/{item['lot']}",
            f"Zoning: {item['redevelopment_plan'] or item['base_zone']}",
        ])
        for question in item["questions"]:
            lines.append(
                f"- {question['question']} | {question['answer_status']} | "
                f"applicable={question['applicable_document_ids']} | "
                f"retrieved={question['retrieved_document_ids']} | "
                f"sources={question['final_source_document_ids']}"
            )
    output.with_suffix(".txt").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
