from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
import re
from typing import Any
from urllib.parse import urlsplit

import requests

from src.external_sources.document_loader import _validate_host
from src.external_sources.registry import (
    get_planning_source_registry, get_registered_planning_source,
)
from src.schemas.planning_precedent import PrecedentSourceDocument
from src.settings import Settings, get_settings


class PlanningSourceError(RuntimeError): pass
class PlanningSourceUnavailableError(PlanningSourceError): pass
class ApplicationNotFoundError(PlanningSourceError): pass
class DocumentDiscoveryError(PlanningSourceError): pass
class PlanningResourceLimitError(PlanningSourceError): pass


def canonical_case_id(case_number: str | None, address: str | None,
                      block: str | None, lots: list[str] | None) -> str:
    seed = "|".join([
        (case_number or "").strip().casefold(),
        re.sub(r"\s+", " ", (address or "").strip().casefold()),
        (block or "").strip().casefold(),
        ",".join(sorted(str(item).strip().casefold() for item in (lots or []))),
    ])
    return "jc_" + sha256(seed.encode()).hexdigest()[:20]


class PlanningSourceTransport:
    """JSON transport constrained to registered planning sources."""
    def __init__(self, settings: Settings | None = None, *, session=None, resolver=None):
        self.settings = settings or get_settings()
        self.session = session or requests.Session()
        self.resolver = resolver

    def get_page(self, source_id: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            source = get_registered_planning_source(source_id)
        except KeyError as exc:
            raise PlanningSourceError("SOURCE_NOT_CONFIGURED") from exc
        if not source.enabled: raise PlanningSourceUnavailableError("SOURCE_DISABLED")
        if not source.api_url: raise PlanningSourceUnavailableError("SOURCE_NOT_CONFIGURED")
        _validate_host(source.api_url, source.allowed_domains, **(
            {"resolver": self.resolver} if self.resolver else {}
        ))
        try:
            response = self.session.get(
                source.api_url, params=params,
                timeout=(self.settings.planning_source_timeout_seconds,
                         self.settings.planning_source_timeout_seconds),
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise PlanningSourceUnavailableError("SOURCE_UNAVAILABLE") from exc
        if not isinstance(payload, dict): raise PlanningSourceError("QUERY_FAILED")
        return payload


def _matches(record: dict[str, Any], filters: dict[str, Any]) -> bool:
    aliases = {"normalized_address": "address", "lot": "lots"}
    for key, expected in filters.items():
        if expected in (None, "", []): continue
        actual = record.get(aliases.get(key, key))
        if key == "lot":
            if str(expected).casefold() not in {str(item).casefold() for item in (actual or [])}: return False
        elif str(expected).strip().casefold() not in str(actual or "").strip().casefold():
            return False
    return True


def discover_planning_applications(
    filters: dict[str, Any], date_range: tuple[date, date] | None = None, *,
    source_ids: list[str] | None = None, transport: PlanningSourceTransport | None = None,
    limit: int = 50, settings: Settings | None = None,
) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    if limit <= 0 or limit > settings.max_precedent_search_limit:
        raise PlanningResourceLimitError("Unbounded planning search limit is forbidden.")
    allowed = {
        "case_number", "address", "normalized_address", "block", "lot",
        "board_type", "zoning_district", "redevelopment_plan", "application_type",
    }
    if set(filters) - allowed: raise PlanningSourceError("Unsupported planning filter.")
    sources = source_ids or [
        source.source_id for source in get_planning_source_registry()
        if source.source_type == "official_application_registry"
    ]
    resolved_transport = transport or PlanningSourceTransport(settings)
    output: dict[str, dict[str, Any]] = {}
    for source_id in sources:
        offset = 0
        while len(output) < limit:
            payload = resolved_transport.get_page(source_id, {
                "limit": min(100, limit), "offset": offset,
                "q": " ".join(str(value) for value in filters.values() if value),
            })
            records = payload.get("results") or payload.get("records") or []
            if not isinstance(records, list): raise PlanningSourceError("QUERY_FAILED")
            for raw in records:
                if not isinstance(raw, dict): continue
                record = dict(raw.get("record") or raw)
                lots = record.get("lots") or ([record["lot"]] if record.get("lot") else [])
                record["lots"] = [str(item) for item in lots]
                if date_range and record.get("application_date"):
                    item_date = date.fromisoformat(str(record["application_date"])[:10])
                    if not date_range[0] <= item_date <= date_range[1]: continue
                if not _matches(record, filters): continue
                case_id = canonical_case_id(record.get("case_number"), record.get("address"),
                                            record.get("block"), record["lots"])
                record.update({"case_id": case_id, "source_id": source_id, "source_status": "available"})
                existing = output.get(case_id)
                if existing:
                    existing["source_ids"] = sorted(set(existing.get("source_ids", [existing["source_id"]])) | {source_id})
                else:
                    record["source_ids"] = [source_id]
                    output[case_id] = record
                if len(output) >= limit: break
            if not payload.get("next_offset") and not payload.get("has_more"): break
            next_offset = payload.get("next_offset", offset + len(records))
            if next_offset <= offset: raise PlanningSourceError("Pagination did not advance.")
            offset = next_offset
    return sorted(output.values(), key=lambda item: (item.get("case_number") or "", item["case_id"]))


DOCUMENT_RULES = (
    ("memorializing_resolution", ("memorializing resolution",), "final_memorializing_resolution", True),
    ("resolution", ("resolution", "board decision"), "final_adopted_resolution", True),
    ("staff_memo", ("staff memo", "staff report"), "staff_memo", False),
    ("agenda", ("agenda",), "agenda_summary", False),
    ("application_form", ("application", "gda"), "application_form", False),
    ("plan_set", ("site plan", "architectural", "plan set"), "applicant_plan", False),
    ("engineering_review", ("engineering", "traffic"), "agency_review", False),
)


def classify_case_document(raw: dict[str, Any], case_id: str) -> PrecedentSourceDocument:
    title = str(raw.get("title") or raw.get("filename") or "Untitled document")
    content = str(raw.get("content_preview") or "")
    normalized = f"{title} {content}".casefold()
    document_type, role, candidate = "other", "supporting_evidence", False
    for candidate_type, markers, candidate_role, final_candidate in DOCUMENT_RULES:
        if any(marker in normalized for marker in markers):
            document_type, role, candidate = candidate_type, candidate_role, final_candidate
            break
    is_draft = any(marker in normalized for marker in ("draft", "proposed resolution", "for discussion"))
    decision_language = raw.get("decision_language") or content
    final = bool(
        candidate and not is_draft
        and raw.get("official_metadata_final") is True
        and raw.get("adoption_date")
        and re.search(r"\b(approved|denied|withdrawn|dismissed|continued|memorialized)\b",
                      str(decision_language), re.I)
    )
    return PrecedentSourceDocument(
        document_id=str(raw.get("document_id") or sha256(title.encode()).hexdigest()[:16]),
        case_id=case_id, document_type=document_type, title=title,
        official_url_internal=raw.get("official_url"), publication_date=raw.get("publication_date"),
        retrieved_at=raw.get("retrieved_at"), content_hash=raw.get("content_hash"),
        page_count=raw.get("page_count"), authority_role=role,
        is_final_decision_document=final, source_status=raw.get("retrieval_status", "discovered"),
        is_draft=is_draft, case_number=raw.get("case_number"), address=raw.get("address"),
        block=raw.get("block"), lots=raw.get("lots", []), board_type=raw.get("board_type"),
        decision_language=decision_language, adoption_date=raw.get("adoption_date"),
        supersedes_document_id=raw.get("supersedes_document_id"),
    )


def discover_case_documents(application_record: dict[str, Any], *,
                            settings: Settings | None = None) -> list[PrecedentSourceDocument]:
    settings = settings or get_settings()
    raw_documents = application_record.get("documents") or []
    if len(raw_documents) > settings.max_documents_per_case:
        raise PlanningResourceLimitError("Maximum documents per case exceeded.")
    allowed_domains = {
        domain.casefold()
        for source in get_planning_source_registry()
        for domain in source.allowed_domains
    }
    for raw in raw_documents:
        url = str(raw.get("official_url") or "")
        if not url: continue
        parsed = urlsplit(url)
        host = (parsed.hostname or "").casefold()
        if (
            parsed.scheme != "https" or parsed.username or parsed.password
            or not any(host == domain or host.endswith("." + domain) for domain in allowed_domains)
        ):
            raise DocumentDiscoveryError("Unregistered or unsafe case-document URL.")
    case_id = application_record.get("case_id") or canonical_case_id(
        application_record.get("case_number"), application_record.get("address"),
        application_record.get("block"), application_record.get("lots"),
    )
    documents = [classify_case_document(raw, case_id) for raw in raw_documents if isinstance(raw, dict)]
    seen = set()
    unique = []
    total_mb = 0.0
    for document, raw in zip(documents, [item for item in raw_documents if isinstance(item, dict)]):
        if document.document_id in seen: continue
        seen.add(document.document_id)
        size_mb = float(raw.get("size_bytes") or 0) / 1024 / 1024
        if size_mb > settings.max_document_size_mb:
            raise PlanningResourceLimitError("Maximum document size exceeded.")
        total_mb += size_mb
        if total_mb > settings.max_total_download_mb:
            raise PlanningResourceLimitError("Maximum total download size exceeded.")
        unique.append(document)
    return unique
