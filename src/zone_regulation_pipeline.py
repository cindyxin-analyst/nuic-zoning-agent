from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Any

from src.document_resolver import load_registry, normalize_lookup_key
from src.property_question_topics import PropertyQuestionTopic
from src.schemas.documents import ApplicableDocument
from src.schemas.property_rules import RuleFinding, SourceCitation
from src.schemas.zone_regulation import (
    DocumentIndexHealth,
    DocumentIndexStatus,
    ZoneRegulationBundle,
    ZoneRuleSet,
    PropertyValidationResult,
    TopicValidationResult,
)
from src.validation.models import ValidatedRegulatoryAssertion
from src.tiered_development_standards import (
    HeightTier,
    TieredHeightStandard,
    parse_lot_area_range,
    parse_story_height_pair,
    select_tiered_height,
)
from src.zoning_scope import normalize_zone_scope


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHUNK_ROOT = PROJECT_ROOT / "storage" / "chunks"


class ZoneBundleRetrievalError(RuntimeError):
    pass


def _registry_entry(document_id: str) -> dict[str, Any]:
    return load_registry()["documents"].get(document_id, {})


def _load_index(document_id: str) -> list[dict[str, Any]]:
    path = CHUNK_ROOT / f"{document_id}.jsonl"
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def inspect_document_index(document: ApplicableDocument) -> DocumentIndexHealth:
    entry = _registry_entry(document.document_id)
    rows = _load_index(document.document_id)
    hashes = {
        str(row.get("pdf_sha256")) for row in rows if row.get("pdf_sha256")
    }
    indexed_hash = next(iter(hashes)) if len(hashes) == 1 else None
    expected_hash = (
        ((entry.get("currency") or {}).get("verification_sources") or [{}])[0].get(
            "content_hash"
        )
    )
    page_count = max(
        (int(row.get("page_end") or row.get("page") or 0) for row in rows),
        default=0,
    )
    tables = sum(len(row.get("tables") or []) for row in rows)
    sections = {
        row.get("section_id") for row in rows if row.get("section_id")
    }
    diagnostics: list[str] = []
    if not rows:
        status = DocumentIndexStatus.NOT_INDEXED
        diagnostics.append("No derived chunk index exists for the controlling document.")
    elif expected_hash and indexed_hash != expected_hash:
        status = DocumentIndexStatus.STALE
        diagnostics.append("The indexed checksum differs from the registered current source.")
    elif not page_count or not sections:
        status = DocumentIndexStatus.INCOMPLETE
        diagnostics.append("The derived index has no pages or section hierarchy.")
    else:
        status = DocumentIndexStatus.HEALTHY
    path = CHUNK_ROOT / f"{document.document_id}.jsonl"
    return DocumentIndexHealth(
        document_id=document.document_id,
        canonical_title=document.title,
        official_url=document.source_url,
        content_hash=expected_hash,
        indexed_content_hash=indexed_hash,
        page_count=page_count,
        indexed_page_count=page_count,
        chunk_count=len(rows),
        table_count=tables,
        section_count=len(sections),
        indexed_at=(
            datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
            if path.exists()
            else None
        ),
        current_as_of=(entry.get("currency") or {}).get("amended_through"),
        status=status,
        diagnostics=diagnostics,
    )


def _canonical_zone_key(value: str) -> str:
    normalized = normalize_zone_scope(value)
    if normalized and normalized.startswith("zone:"):
        return normalized
    number = re.search(r"\bzone\D*([0-9]+[a-z]?)\b", value, re.I)
    return f"zone:{number.group(1).casefold()}" if number else normalized or normalize_lookup_key(value)


def retrieve_zone_regulation_bundle(
    *,
    document: ApplicableDocument,
    zone_name: str,
    requested_topics: list[PropertyQuestionTopic] | None = None,
) -> ZoneRegulationBundle:
    del requested_topics  # A complete zone bundle is intentionally topic independent.
    health = inspect_document_index(document)
    if health.status is not DocumentIndexStatus.HEALTHY:
        raise ZoneBundleRetrievalError(
            "; ".join(health.diagnostics) or f"Document index is {health.status.value}."
        )
    rows = _load_index(document.document_id)
    zone_key = _canonical_zone_key(zone_name)
    zone_rows = [row for row in rows if row.get("zone_scope_key") == zone_key]
    if not zone_rows:
        aliases = [zone_name, *(document.applicable_sections or [])]
        candidate_keys = {_canonical_zone_key(alias) for alias in aliases}
        zone_rows = [
            row for row in rows if row.get("zone_scope_key") in candidate_keys
        ]
    if not zone_rows:
        raise ZoneBundleRetrievalError(
            f"The controlling document is indexed, but no section matches {zone_name!r}."
        )
    general = [
        row
        for row in rows
        if any(
            token in str(row.get("section") or "").casefold()
            for token in ("general administrative", "definitions", "general regulation")
        )
    ]
    parking = [
        row
        for row in rows
        if "parking" in str(row.get("section") or "").casefold()
        and row.get("zone_scope_key") in {None, "", zone_key}
    ]
    procedures = [
        row
        for row in rows
        if any(
            token in (str(row.get("section") or "") + " " + str(row.get("text") or "")).casefold()
            for token in ("deviation request", "plan amendment")
        )
        and row.get("zone_scope_key") in {None, "", zone_key}
    ]
    tables: list[dict[str, Any]] = []
    for row in zone_rows:
        table_titles = re.findall(r"Table\s+(\d+(?:\.\d+)?)\b", str(row.get("text") or ""), re.I)
        for ordinal, table in enumerate(row.get("tables") or [], start=1):
            raw = "\n".join(" | ".join(str(cell or "") for cell in cells) for cells in table)
            tables.append(
                {
                    "table_id": f"{row['chunk_id']}:table:{ordinal}",
                    "section_id": row.get("section_id"),
                    "zone_id": zone_key.replace(":", "_"),
                    "title": (
                        f"Table {table_titles[ordinal - 1]}"
                        if ordinal <= len(table_titles)
                        else f"Table {ordinal}"
                    ),
                    "page_index": int(row.get("page") or 1) - 1,
                    "pdf_page_number": int(row.get("page") or 1),
                    "headers": table[:1],
                    "rows": table[1:],
                    "raw_text": raw,
                    "extraction_method": "indexed_pymupdf",
                    "confidence": "high",
                    "chunk_id": row["chunk_id"],
                }
            )
    entry = _registry_entry(document.document_id)
    return ZoneRegulationBundle(
        document_id=document.document_id,
        document_title=document.title,
        official_url=document.source_url,
        zone_id=zone_key.replace(":", "_"),
        zone_name=zone_name,
        controlling_plan_metadata={
            "classification": entry.get("classification"),
            "currency": entry.get("currency"),
            "is_consolidated": (entry.get("classification") or {}).get("classification") == "consolidated",
            "amendments_integrated": (entry.get("classification") or {}).get("classification") == "consolidated",
        },
        zone_chunks=zone_rows,
        general_chunks=general,
        parking_chunks=parking,
        procedure_chunks=procedures,
        tables=tables,
        pages_retrieved=sorted(
            {
                page
                for row in [*zone_rows, *general, *parking, *procedures]
                for page in range(
                    int(row.get("page_start") or row.get("page") or 0),
                    int(row.get("page_end") or row.get("page") or 0) + 1,
                )
                if page
            }
        ),
        section_ids=sorted(
            {str(row["section_id"]) for row in zone_rows if row.get("section_id")}
        ),
        index_health=health,
    )


def _citation(
    bundle: ZoneRegulationBundle,
    row: dict[str, Any],
    *,
    excerpt: str,
    table_title: str | None = None,
) -> SourceCitation:
    page = int(row.get("page") or row.get("page_start") or 1)
    return SourceCitation(
        source_id=f"{row['chunk_id']}:{table_title or row.get('section')}",
        document_id=bundle.document_id,
        source_title=bundle.document_title,
        source_type="pdf",
        official_url=bundle.official_url,
        section_path=list(row.get("section_path") or [row.get("section")]),
        section_identifier=row.get("section_id"),
        page_index=page - 1,
        pdf_page_number=page,
        table_title=table_title,
        excerpt=" ".join(excerpt.split())[:1200],
    )


def _finding(
    bundle: ZoneRegulationBundle,
    row: dict[str, Any],
    topic: PropertyQuestionTopic,
    value: Any,
    *,
    status: str = "verified",
    unit: str | None = None,
    conditions: list[str] | None = None,
    excerpt: str | None = None,
    table_title: str | None = None,
    method: str = "deterministic",
) -> RuleFinding:
    evidence = excerpt or str(row.get("text") or "")
    return RuleFinding(
        topic=topic,
        resolution_status=status,
        value=value,
        unit=unit,
        conditions=conditions or [],
        controlling_document_id=bundle.document_id,
        controlling_section=row.get("section"),
        citations=[_citation(bundle, row, excerpt=evidence, table_title=table_title)],
        extraction_method=method,
        confidence="high",
    )


def _height_standard(bundle: ZoneRegulationBundle) -> tuple[TieredHeightStandard, dict[str, Any]] | None:
    for row in bundle.zone_chunks:
        for table in row.get("tables") or []:
            tiers: list[HeightTier] = []
            for cells in table:
                values = [" ".join(str(cell or "").split()) for cell in cells]
                if len(values) < 3:
                    continue
                try:
                    area_text = next(
                        value
                        for value in values[:-1]
                        if "/" not in value
                        and re.search(r"\d", value)
                        and re.search(r"\b(?:to|up|above|more)\b|\+", value, re.I)
                    )
                    area_min, area_max = parse_lot_area_range(area_text)
                    stories, height = parse_story_height_pair(values[-1])
                except (ValueError, StopIteration):
                    continue
                if stories is None or height is None:
                    continue
                excerpt = " | ".join(values)
                tiers.append(
                    HeightTier(
                        tier_id=f"{bundle.zone_id}_height_{len(tiers)}",
                        lot_area_min_sqft=area_min,
                        lot_area_max_sqft=area_max,
                        maximum_stories=stories,
                        maximum_height_ft=height,
                        source_id=row["chunk_id"],
                        page_start=int(row.get("page") or 1),
                        page_end=int(row.get("page_end") or row.get("page") or 1),
                        raw_excerpt=excerpt,
                        normalized_table_excerpt=(
                            f"Lot area {area_min:g}–"
                            f"{area_max:g}" if area_max is not None else f"Lot area {area_min:g}+"
                        )
                        + f" sq ft: {stories} stories / {height:g} feet",
                    )
                )
            if len(tiers) >= 2:
                return (
                    TieredHeightStandard(
                        zone_name=bundle.zone_name,
                        table_name="Lot-area-based maximum building height",
                        table_number="Table 8" if "Table 8" in str(row.get("text")) else None,
                        applicability_type="standard",
                        tiers=tiers,
                        source_ids=[row["chunk_id"]],
                    ),
                    row,
                )
    return None


def build_zone_rule_set(bundle: ZoneRegulationBundle) -> ZoneRuleSet:
    findings: list[RuleFinding] = []
    for row in bundle.zone_chunks:
        text = str(row.get("text") or "")
        lower = text.casefold()
        if "permitted uses" in str(row.get("section") or "").casefold():
            findings.append(
                _finding(
                    bundle,
                    row,
                    PropertyQuestionTopic.PERMITTED_USES,
                    text,
                    excerpt=text,
                )
            )
        for label, topic, unit in (
            ("minimum lot area", PropertyQuestionTopic.MIN_LOT_AREA, "sq ft"),
            ("minimum lot width", PropertyQuestionTopic.MIN_LOT_WIDTH, "ft"),
            ("minimum lot depth", PropertyQuestionTopic.MIN_LOT_DEPTH, "ft"),
        ):
            match = re.search(rf"{label}\s*:\s*([\d,]+)", text, re.I)
            if match:
                value = float(match.group(1).replace(",", ""))
                findings.append(_finding(bundle, row, topic, value, unit=unit, excerpt=match.group()))
        density = re.search(
            r"density\s+is\s+not\s+regulated\s+by\s+floor\s+area\s+ratio\s+or\s+units\s+per\s+acre[^.]*\.",
            text,
            re.I,
        )
        if density:
            value = "Controlled through the permitted building envelope."
            findings.extend(
                [
                    _finding(bundle, row, PropertyQuestionTopic.DENSITY, value, status="not_separately_regulated", excerpt=density.group()),
                    _finding(bundle, row, PropertyQuestionTopic.FAR, value, status="not_separately_regulated", excerpt=density.group()),
                    _finding(bundle, row, PropertyQuestionTopic.LOT_COVERAGE, "No separate numerical percentage cap; footprint is controlled by yard, sidewalk, stepback and building-envelope requirements.", status="not_separately_regulated", excerpt=text),
                ]
            )
        front = re.search(r"Front Yard Requirements:(.*?)(?=\(b\)\s*Side Yard)", text, re.I | re.S)
        side = re.search(r"Side Yard Requirements:(.*?)(?=\(c\)\s*Rear Yard)", text, re.I | re.S)
        rear = re.search(r"Rear Yard Requirements:(.*?)(?=\n9\)|$)", text, re.I | re.S)
        if front:
            findings.append(_finding(bundle, row, PropertyQuestionTopic.FRONT_SETBACK, "Setback must provide the sidewalk width required by Map 5.", status="conditional", conditions=["Resolve the parcel frontage's Map 5 sidewalk width."], excerpt=front.group()))
        if side:
            findings.append(_finding(bundle, row, PropertyQuestionTopic.SIDE_SETBACK, "Side yards are restricted within 10 feet of a right-of-way.", status="conditional", conditions=["Fire/building-code window and Tower-on-a-Base exceptions apply."], excerpt=side.group()))
        if rear:
            status = "no_requirement" if "no rear yard is required" in rear.group().casefold() else "conditional"
            findings.append(_finding(bundle, row, PropertyQuestionTopic.REAR_SETBACK, "No ordinary rear yard is required; upper-floor stepbacks and a through-lot exception apply.", status=status, conditions=["Apply Table 9 stepbacks.", "A centered 50-foot rear yard applies to qualifying through lots at least 170 feet deep."], excerpt=rear.group()))
        bonus = re.search(r"Corner Lot Bonus:(.*?)(?=\n[A-Z0-9]+\)|$)", text, re.I | re.S)
        if bonus:
            findings.append(_finding(bundle, row, PropertyQuestionTopic.MAX_HEIGHT, bonus.group().strip(), status="conditional", conditions=["Map eligibility, lot-area, sidewalk-width and commercial-use restrictions must be verified."], excerpt=bonus.group()))
    height = _height_standard(bundle)
    if height:
        standard, row = height
        findings.append(
            _finding(
                bundle,
                row,
                PropertyQuestionTopic.MAX_HEIGHT,
                standard.model_dump(mode="json"),
                status="conditional",
                conditions=["Select the tier deterministically from verified lot_area_sqft."],
                excerpt=str(row.get("text") or ""),
                table_title=standard.table_number or standard.table_name,
                method="table",
            )
        )
        table_row = height[1]
        if len(table_row.get("tables") or []) > 1:
            stepback_table = table_row["tables"][1]
            findings.append(
                _finding(
                    bundle,
                    table_row,
                    PropertyQuestionTopic.BUILDING_STEPBACK,
                    stepback_table,
                    status="conditional",
                    conditions=["Apply the row corresponding to each proposed story level."],
                    excerpt="\n".join(
                        " | ".join(str(cell or "") for cell in cells)
                        for cells in stepback_table
                    ),
                    table_title="Table 9",
                    method="table",
                )
            )
        findings.extend(
            [
                _finding(
                    bundle,
                    table_row,
                    PropertyQuestionTopic.OPEN_SPACE,
                    "No separate zone-wide numerical open-space percentage was identified; applicable plaza, roof, bonus, and parcel-specific provisions control.",
                    status="not_separately_regulated",
                    excerpt=str(table_row.get("text") or ""),
                ),
                _finding(
                    bundle,
                    table_row,
                    PropertyQuestionTopic.BUILDING_TYPE,
                    "Building form is conditional on the selected height tier, stepback table, and referenced Tower-on-a-Base/design provisions.",
                    status="conditional",
                    excerpt=str(table_row.get("text") or ""),
                ),
            ]
        )
    for row in bundle.parking_chunks:
        findings.append(_finding(bundle, row, PropertyQuestionTopic.PARKING, row.get("text"), excerpt=str(row.get("text") or "")))
    for row in bundle.procedure_chunks:
        findings.append(_finding(bundle, row, PropertyQuestionTopic.VARIANCE, row.get("text"), status="conditional", excerpt=str(row.get("text") or "")))
    return ZoneRuleSet(document_id=bundle.document_id, zone_id=bundle.zone_id, findings=findings)


def zone_rules_to_validated_assertions(
    rules: ZoneRuleSet,
) -> list[ValidatedRegulatoryAssertion]:
    """Adapt citation-complete deterministic findings into the Phase 11 public contract."""
    field_map = {
        PropertyQuestionTopic.PERMITTED_USES: "permitted_uses",
        PropertyQuestionTopic.MIN_LOT_AREA: "min_lot_area_sq_ft",
        PropertyQuestionTopic.MIN_LOT_WIDTH: "min_lot_width_ft",
        PropertyQuestionTopic.MIN_LOT_DEPTH: "min_lot_depth_ft",
        PropertyQuestionTopic.FRONT_SETBACK: "min_front_setback_ft",
        PropertyQuestionTopic.SIDE_SETBACK: "min_side_setback_ft",
        PropertyQuestionTopic.REAR_SETBACK: "min_rear_setback_ft",
        PropertyQuestionTopic.LOT_COVERAGE: "lot_coverage_control_method",
        PropertyQuestionTopic.OPEN_SPACE: "open_space_control_method",
        PropertyQuestionTopic.BUILDING_TYPE: "building_type",
        PropertyQuestionTopic.BUILDING_STEPBACK: "building_stepbacks",
        PropertyQuestionTopic.PARKING: "parking_rules",
        PropertyQuestionTopic.VARIANCE: "variance_procedure",
    }
    assertions: list[ValidatedRegulatoryAssertion] = []
    for index, finding in enumerate(rules.findings):
        citation = finding.citations[0]
        field_name = field_map.get(finding.topic)
        value = finding.value
        if (
            finding.topic is PropertyQuestionTopic.MAX_HEIGHT
            and isinstance(value, dict)
            and value.get("tiers")
        ):
            field_name = "tiered_building_height"
            value = {"standard_table": value, "transit_table": None}
        elif finding.topic is PropertyQuestionTopic.DENSITY:
            field_name = "density_control_method"
            value = {
                "zone_name": rules.zone_id,
                "regulated_by_far": False,
                "regulated_by_units_per_acre": False,
                "alternative_control_method": "building envelope based on site size and shape",
                "finding": str(finding.value),
                "status": "verified",
                "source_ids": [citation.source_id],
            }
        elif finding.topic is PropertyQuestionTopic.FAR:
            continue
        elif finding.topic is PropertyQuestionTopic.MAX_HEIGHT:
            field_name = "height_bonus"
        if field_name is None:
            continue
        assertions.append(
            ValidatedRegulatoryAssertion(
                assertion_id=f"zone_bundle:{rules.document_id}:{rules.zone_id}:{index}",
                field_name=field_name,
                canonical_value=value,
                source_document_id=rules.document_id,
                source_section_id=citation.section_identifier,
                page_number=citation.pdf_page_number,
                regulatory_scope=rules.zone_id,
                standard_kind=finding.resolution_status,
                metadata={
                    "excerpt": citation.excerpt,
                    "raw_excerpt": citation.excerpt,
                    "table_number": citation.table_title,
                    "supports": [finding.topic.value],
                    "resolution_status": finding.resolution_status,
                    "conditions": finding.conditions,
                    "page_index": citation.page_index,
                    "printed_page_label": citation.printed_page_label,
                },
            )
        )
    return assertions


def compose_zone_rule_answer(
    rules: ZoneRuleSet,
    *,
    requested_topics: list[PropertyQuestionTopic],
    lot_area_sqft: float | None,
) -> str | None:
    by_topic: dict[PropertyQuestionTopic, list[RuleFinding]] = {}
    for finding in rules.findings:
        by_topic.setdefault(finding.topic, []).append(finding)
    if any(
        topic in requested_topics
        for topic in (PropertyQuestionTopic.MAX_STORIES, PropertyQuestionTopic.MAX_HEIGHT)
    ):
        table_finding = next(
            (
                item
                for item in by_topic.get(PropertyQuestionTopic.MAX_HEIGHT, [])
                if isinstance(item.value, dict) and item.value.get("tiers")
            ),
            None,
        )
        if table_finding:
            standard = TieredHeightStandard.model_validate(table_finding.value)
            citation = table_finding.citations[0]
            if lot_area_sqft is None:
                tiers = "; ".join(
                    tier.normalized_table_excerpt for tier in standard.tiers
                )
                return (
                    "The plan contains a verified lot-area-based height table, but the "
                    "parcel-specific maximum cannot be selected until lot area is resolved. "
                    f"The complete base table is: {tiers}. "
                    f"Source: {citation.source_title}, {citation.table_title}, PDF page "
                    f"{citation.pdf_page_number}."
                )
            selection = select_tiered_height(
                lot_area_sqft=lot_area_sqft,
                transit_proximity_verified=False,
                standard_table=standard,
            )
            if selection.selected_tier:
                tier = selection.selected_tier
                return (
                    f"Based on the verified lot area of {lot_area_sqft:,.0f} square feet, "
                    f"the base maximum is {tier.maximum_stories} stories / "
                    f"{tier.maximum_height_ft:g} feet. "
                    f"Selected tier: {tier.normalized_table_excerpt}. Conditional bonuses "
                    "require separate eligibility verification. "
                    f"Source: {citation.source_title}, {citation.table_title}, PDF page "
                    f"{citation.pdf_page_number}."
                )
    topic_order = (
        PropertyQuestionTopic.PARKING,
        PropertyQuestionTopic.PERMITTED_USES,
        PropertyQuestionTopic.FRONT_SETBACK,
        PropertyQuestionTopic.SIDE_SETBACK,
        PropertyQuestionTopic.REAR_SETBACK,
        PropertyQuestionTopic.VARIANCE,
    )
    selected = [
        finding
        for topic in topic_order
        if topic in requested_topics
        for finding in by_topic.get(topic, [])
    ]
    if not selected:
        return None
    parts = []
    for finding in selected:
        citation = finding.citations[0]
        value = " ".join(str(finding.value or "").split())
        parts.append(
            f"{value} Source: {citation.source_title}, "
            f"{citation.table_title + ', ' if citation.table_title else ''}"
            f"PDF page {citation.pdf_page_number}."
        )
    return "\n\n".join(parts)


def validate_zone_topics(
    rules: ZoneRuleSet,
    requested_topics: list[PropertyQuestionTopic],
    *,
    non_blocking_warnings: list[str] | None = None,
    global_critical_failures: list[str] | None = None,
) -> PropertyValidationResult:
    critical = list(global_critical_failures or [])
    results: dict[str, TopicValidationResult] = {}
    for topic in requested_topics:
        accepted = [finding for finding in rules.findings if finding.topic is topic]
        status = (
            "answered"
            if accepted and all(item.resolution_status == "verified" for item in accepted)
            else "conditionally_answered"
            if accepted
            else "partially_answered"
        )
        results[topic.value] = TopicValidationResult(
            topic=topic.value,
            status=status,
            accepted_findings=accepted,
            controlling_sources=list(
                dict.fromkeys(item.controlling_document_id for item in accepted)
            ),
        )
    if critical:
        overall = "blocked"
    elif results and all(item.status == "answered" for item in results.values()):
        overall = "answered"
    elif any(item.accepted_findings for item in results.values()):
        overall = "conditionally_answered"
    else:
        overall = "partially_answered"
    return PropertyValidationResult(
        topic_results=results,
        global_critical_failures=critical,
        non_blocking_warnings=list(non_blocking_warnings or []),
        overall_status=overall,
    )
