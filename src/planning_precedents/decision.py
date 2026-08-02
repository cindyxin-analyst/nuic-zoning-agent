from __future__ import annotations

import re
from typing import Any

from src.schemas.planning_precedent import PrecedentSourceDocument


ROLE_RANK = {
    "final_memorializing_resolution": 1, "final_adopted_resolution": 2,
    "official_board_decision": 3, "final_approved_plan": 4,
    "staff_memo": 5, "application_form": 6, "applicant_narrative": 7,
    "draft_plan": 8, "agenda_summary": 9, "third_party": 10,
}


def resolve_case_decision(
    case_documents: list[PrecedentSourceDocument], *,
    case_number: str | None = None, address: str | None = None,
    block: str | None = None, lots: list[str] | None = None,
    board_type: str | None = None,
) -> dict[str, Any]:
    candidates = []
    for document in case_documents:
        if not document.is_final_decision_document or document.is_draft: continue
        if case_number and document.case_number and document.case_number.casefold() != case_number.casefold(): continue
        if block and document.block and document.block.casefold() != block.casefold(): continue
        if board_type and document.board_type and document.board_type.casefold() != board_type.casefold(): continue
        if lots and document.lots and not set(lots).intersection(document.lots): continue
        if address and document.address and address.casefold() not in document.address.casefold(): continue
        candidates.append(document)
    if not candidates:
        return {"final_decision": None, "final_decision_status": "Not Verified",
                "decision_date": None, "controlling_document_id": None}
    superseded = {item.supersedes_document_id for item in candidates if item.supersedes_document_id}
    candidates = [item for item in candidates if item.document_id not in superseded]
    candidates.sort(key=lambda item: (
        ROLE_RANK.get(item.authority_role, 99),
        -(item.adoption_date.toordinal() if item.adoption_date else 0),
        item.document_id,
    ))
    winner = candidates[0]
    language = str(winner.decision_language or "")
    status = "Not Verified"
    if re.search(r"\bapproved\b", language, re.I):
        status = "Verified Approved With Conditions" if re.search(r"\bcondition", language, re.I) else "Verified Approved"
    elif re.search(r"\bdenied\b", language, re.I): status = "Verified Denied"
    elif re.search(r"\bwithdrawn\b", language, re.I): status = "Verified Withdrawn"
    elif re.search(r"\bdismissed\b", language, re.I): status = "Verified Dismissed"
    elif re.search(r"\bcontinued\b", language, re.I): status = "Verified Continued"
    return {
        "final_decision": language.strip() or None, "final_decision_status": status,
        "decision_date": winner.adoption_date, "controlling_document_id": winner.document_id,
    }
