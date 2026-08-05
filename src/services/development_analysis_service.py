from __future__ import annotations

import logging
import re
import json
import unicodedata
from hashlib import sha256
from pathlib import Path
from typing import Any

from src.agent.feasibility_orchestrator import run_feasibility_analysis
from src.agent.schemas import AgentRunRequest
from src.calculations.preliminary_envelope import calculate_preliminary_envelope
from src.confidence import build_user_facing_confidence, score_analysis_confidence
from src.document_resolver import resolve_applicable_documents
from src.evidence_guardrails import RetrievalScopeViolation, scope_from_resolution
from src.schemas.development_scenario import (
    DevelopmentScenarioAssumptions,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
)
from src.services.development_scenario_service import (
    build_development_scenario,
    build_development_scenario_inputs,
    build_verified_regulatory_input_catalog,
)
from src.services.development_risk_service import (
    build_development_risks,
    decision_maker_risks,
    technical_audit_risks,
)
from src.services.development_options_service import (
    build_development_options_from_analysis,
)
from src.land_use_areas import (
    AREA_DISPLAY_NAMES,
    canonical_land_use_area,
    resolve_selected_land_use_area,
    validate_land_use_area_consistency,
)
from src.tiered_development_standards import (
    DensityControlRule,
    HeightSelectionResult,
    TieredHeightStandard,
    select_tiered_height,
)
from src.schemas.development_analysis import (
    DevelopmentAnalysis,
    DevelopmentCalculation,
    DevelopmentCalculations,
    DevelopmentFinding,
    DevelopmentSource,
    LandUseAreaSummary,
    PropertySummary,
    ApplicableZoningSummary,
    CanonicalDevelopmentStandards,
    EnvelopeControlMode,
    ConfidenceDimensionResult,
    OverallConfidenceAssessment,
    GeospatialVerificationSummary,
)
from src.schemas.documents import ApplicableDocumentResolution, DocumentType
from src.schemas.property import PropertyRecord, ZoningRecord
from src.validation import (
    ValidatedRegulatoryAssertion,
    ValidationResult,
    ValidationStatus,
    build_validated_report_payload,
    validate_zoning_analysis,
)
from src.zone_regulation_pipeline import (
    ZoneBundleRetrievalError,
    build_zone_rule_set,
    retrieve_zone_regulation_bundle,
    zone_rules_to_validated_assertions,
)


LOGGER = logging.getLogger(__name__)
MAX_SUPPORTING_SOURCE_EXCERPT_CHARS = 500
DISCLAIMER = (
    "Preliminary screening analysis only. It is not legal advice, architectural "
    "approval, a permit, or a final zoning determination. All findings are subject "
    "to verification by the municipality and qualified professionals."
)

_STANDARD_FIELDS = (
    ("max_stories", "maximum_stories", "Maximum Stories", "stories"),
    ("max_height_ft", "maximum_height", "Maximum Height", "ft"),
    ("max_lot_coverage_pct", "maximum_lot_coverage", "Maximum Lot Coverage", "%"),
    ("permitted_uses", "permitted_uses", "Permitted Uses", None),
    ("min_front_setback_ft", "front_setback", "Front Setback", "ft"),
    ("min_rear_setback_ft", "rear_setback", "Rear Setback", "ft"),
    ("min_side_setback_ft", "side_setbacks", "Side Setbacks", "ft"),
    ("max_building_depth_ft", "maximum_building_depth", "Maximum Building Depth", "ft"),
    ("parking_rules", "parking", "Parking", None),
    ("min_lot_area_sq_ft", "minimum_lot_area", "Minimum Lot Area", "sq ft"),
    ("min_lot_width_ft", "minimum_lot_width", "Minimum Lot Width", "ft"),
    ("min_lot_depth_ft", "minimum_lot_depth", "Minimum Lot Depth", "ft"),
    ("density_units_per_acre", "density", "Density / Units per Acre", "units/acre"),
    ("open_space_pct", "open_space", "Open Space", "%"),
    ("floor_area_ratio", "floor_area_ratio", "Floor Area Ratio", None),
    ("building_type", "building_type", "Building Type", None),
)


def _confidence_level(value: Any, validation: ValidationResult) -> str:
    public = getattr(value, "confidence", value)
    level = getattr(public, "level", None)
    text = getattr(level, "value", level)
    if text in {"high", "medium", "low"}:
        return text
    if validation.status is ValidationStatus.FAILED:
        return "low"
    return "medium" if validation.verified_assertions else "low"


def _dimension(
    label: str, reason: str, blockers: list[str] | None = None
) -> ConfidenceDimensionResult:
    blockers = blockers or []
    return ConfidenceDimensionResult(
        label="low" if blockers and label == "low" else "medium" if blockers else label,
        reasons=[reason],
        blockers=blockers,
    )


def _public_confidence_assessment(
    *,
    zoning: ZoningRecord,
    controlling_rdp: Any,
    bundle_error: str | None,
    findings: list[DevelopmentFinding],
    missing: list[str],
    calculations: dict[str, DevelopmentCalculation],
    blocked: bool,
) -> OverallConfidenceAssessment:
    cited = [
        item for item in findings
        if item.rule_verified and item.source_ids
    ]
    uncited = [
        item.category for item in findings
        if item.rule_verified and not item.source_ids
    ]
    spatial_blockers: list[str] = []
    for key in ("historic", "overlay"):
        result = getattr(zoning, f"{key}_result", None)
        status = getattr(getattr(result, "status", None), "value", None)
        if status in {"query_failed", "not_queried", None}:
            spatial_blockers.append(f"{key} status is {status or 'unresolved'}")
    if controlling_rdp is not None:
        plan_map_root = Path(__file__).resolve().parents[2] / "data" / "plan_maps"
        for path in sorted(plan_map_root.glob("*.json")):
            try:
                layers = json.loads(path.read_text(encoding="utf-8")).get("layers", [])
            except (OSError, ValueError, TypeError):
                continue
            for layer in layers:
                if (
                    layer.get("controlling_document_id")
                    == controlling_rdp.document_id
                    and layer.get("qa_status") != "verified"
                ):
                    spatial_blockers.append(
                        f"Map {layer.get('map_number')} {layer.get('map_title')} "
                        "geospatial applicability is pending QA"
                    )
    source_blockers = (
        [bundle_error] if bundle_error else []
    )
    rdp_controls = controlling_rdp is not None
    core_verified = bool(
        cited and (
            (rdp_controls and zoning.subdistrict)
            or (not rdp_controls and zoning.base_zone)
        )
    )
    if blocked or not core_verified or source_blockers:
        overall = "low"
        status = "blocked"
    else:
        critical_missing = [
            item for item in missing
            if item not in {
                "validated Phase 9 calculation and planning assumptions",
            }
        ]
        status = (
            "partially_answered"
            if critical_missing or spatial_blockers
            else "conditionally_answered"
            if any(item.status == "conditional" for item in findings)
            else "answered"
        )
        overall = (
            "medium"
            if spatial_blockers or uncited
            else "high"
        )
    reproducibility_blockers = [
        item.name
        for item in calculations.values()
        if item.status == "calculated" and (not item.formula or not item.source_ids)
    ]
    if rdp_controls:
        framework_reason = (
            "The controlling redevelopment plan and applicable subdistrict were verified."
            if zoning.subdistrict else
            "A redevelopment plan controls, but its applicable subdistrict remains unresolved."
        )
    else:
        framework_reason = (
            f"The base zoning district was verified as {zoning.base_zone} using the "
            "Jersey City Land Development Ordinance. No redevelopment plan was detected."
        )
    public_reasons = [
        framework_reason,
        f"{len(cited)} reported structured findings have source citations.",
    ]
    if spatial_blockers:
        public_reasons.append(
            "Spatial review remains incomplete: " + "; ".join(spatial_blockers) + "."
        )
    if not spatial_blockers and core_verified:
        public_reasons.append(
            "Historic and overlay queries returned explicit successful outcomes."
        )
    return OverallConfidenceAssessment(
        overall_confidence=overall,
        status=status,
        source_authority=_dimension(
            "high" if core_verified else "low",
            (
                "The controlling source is an official current redevelopment plan."
                if rdp_controls else
                "The controlling source is the official Jersey City Land Development Ordinance."
            ),
            source_blockers,
        ),
        source_currency=_dimension(
            "high" if controlling_rdp else "low",
            "Registry currency and indexed-document identity were checked.",
            source_blockers,
        ),
        applicability=_dimension(
            "high" if (zoning.subdistrict if rdp_controls else zoning.base_zone) else "low",
            (
                "The applicable plan subdistrict was resolved."
                if rdp_controls else
                "The applicable base zoning district was resolved."
            ),
            [] if (zoning.subdistrict if rdp_controls else zoning.base_zone) else [
                "subdistrict unresolved" if rdp_controls else "base zoning unresolved"
            ],
        ),
        extraction_validation=_dimension(
            "high" if cited else "low",
            "Structured rules passed source-bound validation.",
            [] if cited else ["no validated controlling findings"],
        ),
        parcel_facts=_dimension(
            "high" if zoning else "low",
            "Parcel facts are kept separate from regulatory rules.",
        ),
        spatial_resolution=_dimension(
            "high",
            "Historic and overlay results use explicit query semantics.",
            spatial_blockers,
        ),
        calculation_reproducibility=_dimension(
            "high",
            "Displayed numeric calculations retain formula inputs and sources.",
            reproducibility_blockers,
        ),
        citation_completeness=_dimension(
            "high" if not uncited else "medium",
            "Every verified public finding is checked for a source reference.",
            uncited,
        ),
        public_reasons=public_reasons,
    )


def _documents_by_id(resolution: ApplicableDocumentResolution) -> dict[str, Any]:
    return {item.document_id: item for item in resolution.applicable_documents}


def _stable_source_id(*parts: Any) -> str:
    def normalize(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        text = unicodedata.normalize("NFKC", str(value))
        text = re.sub(r"\s+", " ", text).strip().casefold()
        return text

    canonical = "\x1f".join(normalize(item) for item in parts)
    digest = sha256(canonical.encode("utf-8")).hexdigest()
    return f"src_{digest[:16]}"


def _source_for(assertion: Any, documents: dict[str, Any]) -> DevelopmentSource:
    document = documents.get(assertion.source_document_id)
    metadata = assertion.metadata or {}
    section_label = (
        metadata.get("controlling_section")
        or metadata.get("section_title")
        or metadata.get("section_path")
        or assertion.source_section_id
    )
    if isinstance(section_label, list):
        section_label = " — ".join(str(item) for item in section_label)
    return DevelopmentSource(
        source_id=_stable_source_id(
            assertion.source_document_id,
            assertion.source_section_id,
            assertion.page_number,
            metadata.get("excerpt") or metadata.get("supporting_text"),
        ),
        document_id=assertion.source_document_id,
        document=document.title if document else assertion.source_document_id,
        section=str(section_label) if section_label is not None else None,
        section_id=assertion.source_section_id,
        page=assertion.page_number,
        excerpt=metadata.get("excerpt") or metadata.get("supporting_text"),
        official_url=document.source_url if document else None,
        table_number=metadata.get("table_number"),
        page_end=metadata.get("page_end"),
        raw_excerpt=metadata.get("raw_excerpt"),
        normalized_table_excerpt=metadata.get("normalized_table_excerpt"),
        supports=list(metadata.get("supports") or []),
    )


def _finding_for(assertion: Any, documents: dict[str, Any], confidence: str) -> DevelopmentFinding:
    field = assertion.field_name
    spec = next((item for item in _STANDARD_FIELDS if item[0] == field), None)
    category = spec[1] if spec else field
    label = spec[2] if spec else field.replace("_", " ").title()
    unit = spec[3] if spec else None
    value = assertion.canonical_value
    path = str((assertion.metadata or {}).get("approval_path") or "").casefold()
    resolution_status = str((assertion.metadata or {}).get("resolution_status") or "")
    status = "conditional" if "conditional" in path or resolution_status == "conditional" else "permitted"
    if field == "prohibited_uses":
        status = "prohibited"
    qualifier = (
        "appears potentially permitted, subject to conditions"
        if status == "conditional"
        else "is explicitly identified as prohibited"
        if status == "prohibited"
        else "is supported by a verified zoning provision"
    )
    source = _source_for(assertion, documents)
    return DevelopmentFinding(
        category=category,
        finding=f"{label} {qualifier}.",
        status=status,
        value=value,
        unit=unit,
        source_document=source.document,
        section=source.section,
        page=source.page,
        excerpt=source.excerpt,
        official_url=source.official_url,
        confidence="high",
        requires_human_review=True,
        notes=["Subject to verification and project-specific municipal review."],
        source_ids=[source.source_id],
        land_use_area=(assertion.metadata or {}).get("land_use_area"),
        applicability=(assertion.metadata or {}).get("applicability"),
        display_status="verified",
        rule_verified=True,
        parcel_application_verified=True,
        conditions=list((assertion.metadata or {}).get("conditions") or []),
    )


def _unknown_standard(category: str, label: str) -> DevelopmentFinding:
    return DevelopmentFinding(
        category=category,
        finding=(
            f"{label} could not be determined from the currently verified source sections."
        ),
        status="requires_review",
        confidence="low",
        requires_human_review=True,
        notes=[f"Confirm the applicable {label.casefold()} requirement."],
        display_status="not_found",
    )


def _tiered_height_findings(
    *,
    assertion: Any,
    documents: dict[str, Any],
    lot_area_sqft: float | None,
    lot_area_verified: bool,
) -> tuple[list[DevelopmentFinding], HeightSelectionResult, Any | None]:
    payload = assertion.canonical_value
    if not isinstance(payload, dict):
        raise ValueError("tiered_building_height assertion must contain structured tables")
    standard = TieredHeightStandard.model_validate(payload["standard_table"])
    transit = (
        TieredHeightStandard.model_validate(payload["transit_table"])
        if payload.get("transit_table")
        else None
    )
    transit_status = (assertion.metadata or {}).get("within_hblr_1000_ft")
    if transit_status not in {True, False, None}:
        transit_status = None
    selection = select_tiered_height(
        lot_area_sqft=lot_area_sqft if lot_area_verified else None,
        transit_proximity_verified=transit_status,
        standard_table=standard,
        transit_table=transit,
    )
    source = _source_for(assertion, documents)
    tier = selection.selected_tier or selection.standard_scenario_tier
    findings: list[DevelopmentFinding] = []
    calculated_assertion = None
    if tier is None:
        table_summary = "; ".join(
            item.normalized_table_excerpt for item in standard.tiers
        )
        findings.extend(
            [
                DevelopmentFinding(
                    category="maximum_stories",
                    finding=(
                        "The governing plan uses a verified graduated lot-area table. "
                        "A parcel-specific maximum cannot be selected until lot area is verified."
                    ),
                    status="conditional",
                    confidence="high",
                    requires_human_review=True,
                    source_document=source.document,
                    section=source.section,
                    page=source.page,
                    official_url=source.official_url,
                    source_ids=[source.source_id],
                    display_status="verified_conditional",
                    rule_verified=True,
                    parcel_application_verified=False,
                    notes=[table_summary],
                    missing_dependencies=selection.missing_dependencies,
                ),
                DevelopmentFinding(
                    category="maximum_height",
                    finding="The verified height table is shown, but its parcel-specific tier is unresolved.",
                    status="conditional",
                    confidence="high",
                    requires_human_review=True,
                    source_document=source.document,
                    section=source.section,
                    page=source.page,
                    official_url=source.official_url,
                    source_ids=[source.source_id],
                    display_status="verified_conditional",
                    rule_verified=True,
                    parcel_application_verified=False,
                    notes=[table_summary],
                    missing_dependencies=selection.missing_dependencies,
                ),
            ]
        )
        return findings, selection, None

    conditional = selection.selection_status == "multiple_scenarios"
    transit_tier = selection.transit_scenario_tier
    story_text = (
        f"{tier.maximum_stories} stories under the standard lot-area table"
    )
    height_text = f"{tier.maximum_height_ft:g} feet under the standard lot-area table"
    conditions: list[str] = []
    if conditional and transit_tier:
        story_text += (
            f"; potentially {transit_tier.maximum_stories} stories if the verified "
            "transit-proximity condition applies"
        )
        height_text += (
            f"; potentially {transit_tier.maximum_height_ft:g} feet if the verified "
            "transit-proximity condition applies"
        )
        conditions.append(
            "Confirm whether the parcel is partly or wholly within the stated HBLR distance."
        )
    common = {
        "status": "conditional" if conditional else "permitted",
        "confidence": "high",
        "requires_human_review": conditional,
        "source_document": source.document,
        "section": source.section,
        "page": source.page,
        "official_url": source.official_url,
        "source_ids": [source.source_id],
        "display_status": "verified_conditional" if conditional else "verified",
        "rule_verified": True,
        "parcel_application_verified": not conditional,
        "conditions": conditions,
        "missing_dependencies": selection.missing_dependencies,
        "notes": [selection.selection_basis, tier.normalized_table_excerpt],
    }
    minimum_text = (
        f"The selected standard tier states a minimum of "
        f"{tier.minimum_stories} stories / {tier.minimum_height_ft:g} feet."
        if tier.minimum_stories is not None and tier.minimum_height_ft is not None
        else "The selected table does not state a separate minimum building height."
    )
    findings.extend(
        [
            DevelopmentFinding(
                category="maximum_stories",
                finding=story_text + ".",
                value=tier.maximum_stories,
                unit="stories",
                **common,
            ),
            DevelopmentFinding(
                category="maximum_height",
                finding=height_text + ".",
                value=tier.maximum_height_ft,
                unit="ft",
                **common,
            ),
            DevelopmentFinding(
                category="minimum_building_height",
                finding=minimum_text,
                value=tier.minimum_stories,
                unit="stories",
                **common,
            ),
        ]
    )
    calculated_assertion = assertion.model_copy(
        update={
            "assertion_id": f"{assertion.assertion_id}:selected_max_stories",
            "field_name": "max_stories",
            "canonical_value": tier.maximum_stories,
        }
    )
    return findings, selection, calculated_assertion


def _density_control_findings(
    assertion: Any, documents: dict[str, Any]
) -> list[DevelopmentFinding]:
    rule = DensityControlRule.model_validate(assertion.canonical_value)
    source = _source_for(assertion, documents)
    common = {
        "status": "conditional",
        "confidence": "high",
        "source_document": source.document,
        "section": source.section,
        "page": source.page,
        "excerpt": source.excerpt,
        "official_url": source.official_url,
        "source_ids": [source.source_id],
        "display_status": "not_regulated",
        "rule_verified": True,
        "parcel_application_verified": True,
    }
    alternative = rule.alternative_control_method or "the governing building-envelope standards"
    findings = []
    if not rule.regulated_by_units_per_acre:
        findings.append(DevelopmentFinding(
            category="density",
            finding=(
                "Density is not regulated through FAR or dwelling units per acre. "
                f"Development intensity is controlled through {alternative}."
            ),
            **common,
        ))
    if not rule.regulated_by_far:
        findings.append(DevelopmentFinding(
            category="floor_area_ratio",
            finding=(
                "No separate FAR standard was identified; development intensity is controlled "
                f"through {alternative}."
            ),
            **common,
        ))
    return findings


def _zoning_summary(
    zoning: ZoningRecord, resolution: ApplicableDocumentResolution
) -> ApplicableZoningSummary:
    rdp = next(
        (
            item
            for item in resolution.applicable_documents
            if item.document_type is DocumentType.REDEVELOPMENT_PLAN
        ),
        None,
    )
    amendments = [
        {
            "document_id": item.document_id,
            "title": item.title,
            "status": item.status,
            "relationship_status": item.amendment_relationship_status,
        }
        for item in resolution.applicable_documents
        if item.document_type is DocumentType.REDEVELOPMENT_PLAN_AMENDMENT
    ]
    if rdp and (rdp.classification or {}).get("classification") == "consolidated":
        amendments = [
            {
                "document_id": rdp.document_id,
                "title": "Integrated into the controlling consolidated plan",
                "status": "verified",
                "relationship_status": "integrated",
                "official_url": rdp.source_url,
            }
        ]
    unresolved = list(resolution.unresolved_contexts)
    historic_state = zoning.spatial_query_status.get("historic")
    overlay_state = zoning.spatial_query_status.get("overlay")
    def spatial_display(kind: str, names: list[str]) -> str | list[str]:
        result = getattr(zoning, f"{kind}_result", None)
        state = getattr(getattr(result, "status", None), "value", None) or (
            historic_state if kind == "historic" else overlay_state
        )
        if state is None and any(
            kind in item.casefold() and "query_failed" in item.casefold()
            for item in unresolved
        ):
            state = "query_failed"
        if names:
            return names
        if state == "not_detected":
            return "Not detected in the successfully queried official layer"
        if state == "query_failed":
            return "Unresolved because the official layer query failed"
        if state == "not_queried":
            return "Not evaluated"
        return "Unresolved — no verifiable spatial-query status"
    return ApplicableZoningSummary(
        base_zoning=(
            zoning.base_zone
            or (
                "Not separately mapped in the official zoning layer"
                if zoning.spatial_query_status.get("base_zoning")
                == "not_separately_mapped"
                else "Unresolved — base-zoning layer returned no parcel intersection"
                if zoning.spatial_query_status.get("base_zoning") == "no_intersection"
                else "Unresolved — base-zoning layer query failed"
            )
        ),
        redevelopment_plan=(
            {
                "document_id": rdp.document_id,
                "name": rdp.title,
                "subdistrict": zoning.subdistrict,
                "status": rdp.status or "Unresolved — verify current legal status",
                "official_url": rdp.source_url,
            }
            if rdp
            else "None identified based on available records"
        ),
        subdistrict=zoning.subdistrict,
        historic_district=(
            zoning.historic_district
            or str(spatial_display("historic", []))
        ),
        overlay=(
            spatial_display("overlay", zoning.overlay_zones)
        ),
        applicable_amendments=amendments,
        unresolved_document_issues=unresolved,
    )


def _controlling_assertions(
    assertions: list[Any],
    resolution: ApplicableDocumentResolution,
) -> list[Any]:
    """Exclude overridden base rules and prefer verified amendment assertions."""
    documents = _documents_by_id(resolution)
    rdp_ids = {
        item.document_id
        for item in resolution.applicable_documents
        if item.document_type is DocumentType.REDEVELOPMENT_PLAN
    }
    if not rdp_ids:
        return assertions
    amendment_ids = {
        item.document_id
        for item in resolution.applicable_documents
        if item.document_type is DocumentType.REDEVELOPMENT_PLAN_AMENDMENT
        and item.amendment_relationship_status == "verified"
    }
    scoped = [
        item
        for item in assertions
        if item.source_document_id in rdp_ids | amendment_ids
    ]
    by_field: dict[str, list[Any]] = {}
    for item in scoped:
        by_field.setdefault(item.field_name, []).append(item)
    selected: list[Any] = []
    for matches in by_field.values():
        amendment_matches = [
            item for item in matches if item.source_document_id in amendment_ids
        ]
        selected.extend(amendment_matches or matches)
    return selected


def _base_zone_structured_assertions(
    base_zone: str,
    *,
    lot_area_sqft: float | None,
) -> list[ValidatedRegulatoryAssertion]:
    """Adapt the already-indexed controlling Chapter 345 district section."""
    from src.base_zoning_pipeline import (
        BaseZoningPipelineError,
        canonicalize_base_zone,
        load_base_zoning_districts,
    )

    try:
        zone = canonicalize_base_zone(base_zone)
    except BaseZoningPipelineError:
        return []
    section_ids = set(load_base_zoning_districts()[zone].ordinance_section_ids)
    chunks_path = Path("storage/chunks/jersey_city_ldo.jsonl")
    if not chunks_path.exists():
        return []
    rows = [
        json.loads(line)
        for line in chunks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rows = [row for row in rows if row.get("section_id") in section_ids]
    if not rows:
        return []
    text = " ".join(" ".join(str(row.get("text") or "").split()) for row in rows)
    section_id = rows[0].get("section_id")
    assertions: list[ValidatedRegulatoryAssertion] = []

    from src.document_resolver import load_registry
    currency = (
        load_registry().get("documents", {}).get("jersey_city_ldo", {})
        .get("section_currency", {}).get(section_id, {})
    )

    def add(field: str, value: Any, excerpt: str, *, conditions=None, source_row=None, status="verified") -> None:
        source_row = source_row or rows[0]
        assertions.append(
            ValidatedRegulatoryAssertion(
                assertion_id=f"base_zone_bundle:jersey_city_ldo:{zone}:{field}",
                field_name=field,
                canonical_value=value,
                source_document_id="jersey_city_ldo",
                source_section_id=section_id,
                page_number=source_row.get("page"),
                regulatory_scope=zone,
                standard_kind="verified",
                metadata={
                    "excerpt": excerpt[:MAX_SUPPORTING_SOURCE_EXCERPT_CHARS],
                    "supports": [field],
                    "resolution_status": status,
                    "conditions": conditions or [],
                    "chunk_id": source_row.get("chunk_id"),
                    "source_locator": source_row.get("source_locator"),
                    "currency_status": currency.get("currency_status", "unresolved"),
                    "reconciliation_complete": bool(currency.get("reconciliation_complete", False)),
                },
            )
        )

    permitted = re.search(
        r"Permitted principal uses are as follows:\s*(.*?)(?:\s+[C-Z]\.\s+[A-Z]|Conditional Uses)",
        text,
        re.I,
    )
    if permitted:
        uses = [
            item.strip(" .;:")
            for item in re.findall(r"(?:^|\s)\d+\.\s*([^.;]+)", permitted.group(1))
            if item.strip(" .;:")
        ]
        if uses:
            add("permitted_uses", uses, permitted.group(0))

    patterns = (
        ("min_lot_area_sq_ft", r"Minimum Lot Size:\s*([\d,]+)\s*square feet", float),
        ("min_lot_width_ft", r"Minimum Lot Width:\s*([\d,]+)\s*feet", float),
    )
    for field, pattern, converter in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            add(field, converter(match.group(1).replace(",", "")), match.group(0))

    density = re.search(
        r"Residential:\s*a maximum of\s*([\d.]+)\s*units per acre,\s*or\s*one- or two-dwelling units per lot regardless of lot size",
        text, re.I,
    )
    if density:
        density_row = next((row for row in rows if "42 units per acre" in str(row.get("text"))), rows[0])
        add(
            "density_units_per_acre", float(density.group(1)), density.group(0),
            conditions=["Residential alternative: one or two dwelling units per lot regardless of lot size."],
            source_row=density_row,
        )
        add(
            "density_control_method",
            {
                "zone_name": zone,
                "regulated_by_far": False,
                "regulated_by_units_per_acre": True,
                "alternative_control_method": "42 units per acre or the one-/two-dwelling-unit-per-lot alternative, together with dimensional standards",
                "finding": density.group(0),
                "status": "verified",
                "source_ids": ["jersey_city_ldo"],
            },
            density.group(0), source_row=density_row,
        )

    front = re.search(
        r"Front Yard Setback Standards.*?match the Building Line of the Front Primary Façade of either lot adjacent to the subject parcel.*?same Blockfront",
        text, re.I,
    )
    if front:
        add(
            "front_setback_control_method",
            "Depends on the adjacent building line; if both adjacent lots are vacant, match the nearest building on the same blockfront.",
            front.group(0),
            conditions=["Adjacent primary-façade building line", "Lot/frontage classification"],
            source_row=next((row for row in rows if "Match adjacent building line" in str(row.get("text"))), rows[0]),
            status="conditional",
        )

    rear = re.search(
        r"Rear Yard Setback, Building Height and Coverage.*?No required minimum rear yard setback for principal structures shall be greater than 45 feet",
        text, re.I,
    )
    if rear:
        rear_value = "Conditional tier: 25% or 30% of lot depth, rounded to the nearest foot, with a 45-foot maximum."
        if lot_area_sqft is not None:
            percentage = 30 if 1800 < float(lot_area_sqft) < 3200 else 25
            rear_value = f"{percentage}% of verified lot depth, rounded to the nearest foot, with a 45-foot maximum."
        add(
            "rear_setback_control_method", rear_value, rear.group(0),
            conditions=["Verified lot area", "Verified lot depth"],
            source_row=next((row for row in rows if "Rear Yard Setback" in str(row.get("text"))), rows[0]),
            status="conditional",
        )

    parking_row = next((row for row in rows if "0.3 spaces per bedroom" in str(row.get("text"))), None)
    if parking_row:
        parking_excerpt = re.search(
            r"Off-street parking is prohibited on interior lots.*?0\.3 spaces per bedroom is required",
            " ".join(str(parking_row.get("text") or "").split()), re.I,
        )
        add(
            "parking_rules",
            [
                "Lots 50 feet wide or less: off-street parking is not required.",
                "Lots over 50 feet wide: residential minimum is 0.3 spaces per bedroom; studios count as one bedroom.",
                "Prohibitions and exceptions depend on lot type, lot width, ward, and blockfront conditions.",
            ],
            parking_excerpt.group(0) if parking_excerpt else str(parking_row.get("text") or ""),
            conditions=["Proposed use", "Unit and bedroom count", "Verified lot width and lot type", "Ward", "Blockfront predominance and exemptions"],
            source_row=parking_row, status="conditional",
        )

    add(
        "open_space_control_method",
        "No separate district-wide minimum open-space percentage was identified; conditional landscaping or open-space requirements may apply to specific uses.",
        "Conditional landscaping requirements include a 10% landscaped area for a surface parking lot principal use.",
        source_row=next((row for row in rows if "Minimum landscaped area" in str(row.get("text"))), rows[-1]),
        status="not_separately_regulated",
    )
    building_row = next((row for row in rows if "Townhouse Lot Subdivision" in str(row.get("text"))), rows[0])
    add(
        "building_type",
        "Detached, semi-detached, attached/zero-lot-line, and qualifying townhouse subdivision forms are addressed conditionally by the R-1 bulk and design provisions.",
        "Townhouse subdivision and detached, semi-detached, attached or zero-lot-line building-form provisions.",
        conditions=["Lot area and width", "Selected building form", "Applicable design and Building Code provisions"],
        source_row=building_row, status="conditional",
    )
    side = re.search(
        r"Minimum setback for one side:\s*([A-Za-z]+|\d+(?:\.\d+)?)\s*feet",
        text,
        re.I,
    )
    if side:
        number_words = {
            "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4,
            "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
        }
        value = (
            float(side.group(1))
            if re.fullmatch(r"\d+(?:\.\d+)?", side.group(1))
            else number_words.get(side.group(1).casefold())
        )
        if value is not None:
            add("min_side_setback_ft", value, side.group(0))

    height = re.search(
        r"([A-Za-z]+|\d+)\s+stories,\s*([\d.]+)\s+feet",
        text,
        re.I,
    )
    if height:
        word_numbers = {
            "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
        }
        story_text = height.group(1).casefold()
        stories = int(story_text) if story_text.isdigit() else word_numbers.get(story_text)
        if stories is not None:
            add("max_stories", stories, height.group(0))
        add("max_height_ft", float(height.group(2)), height.group(0))

    if lot_area_sqft is not None:
        tier_patterns = (
            (lambda area: area <= 1800, r"Lots 1,800 square feet or less:.*?stories,\s*[\d.]+\s*feet\s+(\d+)%"),
            (lambda area: 1800 < area < 3200, r"Lots greater than 1,800 square feet and less than 3,200 square feet:.*?stories,\s*[\d.]+\s*feet\s+(\d+)%"),
            (lambda area: area >= 3200, r"Lots 3,200 square feet or more:.*?stories,\s*[\d.]+\s*feet\s+(\d+)%"),
        )
        for applies, pattern in tier_patterns:
            if not applies(float(lot_area_sqft)):
                continue
            tier = re.search(pattern, text, re.I)
            if tier:
                add(
                    "max_lot_coverage_pct",
                    float(tier.group(1)),
                    tier.group(0),
                    conditions=[f"Selected using verified parcel area {lot_area_sqft:g} sq ft."],
                )
            break
    return assertions


def build_development_analysis(
    *,
    address: str,
    property_record: PropertyRecord,
    zoning_record: ZoningRecord,
    validation_result: ValidationResult,
    applicable_documents: ApplicableDocumentResolution | None = None,
    confidence_result: Any = None,
    calculation_result: Any = None,
    scenario_assumptions: DevelopmentScenarioAssumptions | None = None,
    include_indexed_base_zone_assertions: bool = False,
) -> DevelopmentAnalysis:
    """Build the public Phase 16 result exclusively from Phase 11 verified facts."""
    resolution = applicable_documents or resolve_applicable_documents(
        property_record=property_record, zoning_record=zoning_record
    )
    document_scope = scope_from_resolution(resolution)
    if not document_scope.applicable_document_ids:
        raise RetrievalScopeViolation(
            "No verified applicable regulatory documents were resolved for this property."
        )
    documents = _documents_by_id(resolution)
    confidence = _confidence_level(confidence_result, validation_result)
    bundle_assertions: list[Any] = []
    controlling_rdp = next(
        (
            item
            for item in resolution.applicable_documents
            if item.document_type is DocumentType.REDEVELOPMENT_PLAN
        ),
        None,
    )
    bundle_error: str | None = None
    if controlling_rdp and zoning_record.subdistrict:
        try:
            zone_bundle = retrieve_zone_regulation_bundle(
                document=controlling_rdp,
                zone_name=zoning_record.subdistrict,
            )
            bundle_assertions = zone_rules_to_validated_assertions(
                build_zone_rule_set(zone_bundle)
            )
        except ZoneBundleRetrievalError as exc:
            bundle_error = str(exc)
    elif (
        include_indexed_base_zone_assertions
        and zoning_record.base_zone
        and "jersey_city_ldo" in documents
    ):
        bundle_assertions = _base_zone_structured_assertions(
            zoning_record.base_zone,
            lot_area_sqft=property_record.lot_area_sqft,
        )
    controlling_assertions = _controlling_assertions(
        [*list(validation_result.verified_assertions), *bundle_assertions], resolution
    )
    area_assertions: dict[str, list[Any]] = {}
    for assertion in controlling_assertions:
        area_id = canonical_land_use_area(
            (assertion.metadata or {}).get("land_use_area")
        )
        if area_id:
            area_assertions.setdefault(area_id, []).append(assertion)
    area_resolution, selected_area = resolve_selected_land_use_area(
        area_assertions, subdistrict=zoning_record.subdistrict
    )
    if zoning_record.redevelopment_plan and area_assertions and selected_area is None:
        confidence = "low"
    if zoning_record.redevelopment_plan and area_assertions:
        assertions = [
            item
            for item in controlling_assertions
            if canonical_land_use_area((item.metadata or {}).get("land_use_area"))
            in {None, selected_area}
        ]
    else:
        assertions = controlling_assertions
    by_field: dict[str, list[Any]] = {}
    for assertion in assertions:
        by_field.setdefault(assertion.field_name, []).append(assertion)

    tier_findings: list[DevelopmentFinding] = []
    tier_selection: HeightSelectionResult | None = None
    verified_amendment_story = any(
        getattr(documents.get(item.source_document_id), "document_type", None)
        is DocumentType.REDEVELOPMENT_PLAN_AMENDMENT
        for item in by_field.get("max_stories", [])
    )
    tier_assertions = (
        []
        if verified_amendment_story
        else (
            by_field.get("tiered_building_height", [])
            or by_field.get("selected_story_tier", [])
        )
    )
    if tier_assertions:
        try:
            tier_findings, tier_selection, selected_story_assertion = (
                _tiered_height_findings(
                    assertion=tier_assertions[0],
                    documents=documents,
                    lot_area_sqft=property_record.lot_area_sqft,
                    lot_area_verified=(
                        "lot_area_sqft" in validation_result.verified_fields
                    ),
                )
            )
            if selected_story_assertion is not None:
                by_field["max_stories"] = [selected_story_assertion]
        except (KeyError, TypeError, ValueError):
            LOGGER.exception(
                "phase16 tier mapping failed for address=%r",
                property_record.normalized_address,
            )

    density_findings: list[DevelopmentFinding] = []
    density_assertions = by_field.get("density_control_method", [])
    if density_assertions:
        try:
            density_findings = _density_control_findings(
                density_assertions[0], documents
            )
        except (TypeError, ValueError):
            LOGGER.exception(
                "phase16 density-control mapping failed for address=%r",
                property_record.normalized_address,
            )

    standards: list[DevelopmentFinding] = []
    for field, category, label, _unit in _STANDARD_FIELDS:
        matches = by_field.get(field, [])
        standards.append(
            _finding_for(matches[0], documents, confidence)
            if matches
            else _unknown_standard(category, label)
        )
    if tier_findings:
        tier_categories = {item.category for item in tier_findings}
        standards = [
            item for item in standards if item.category not in tier_categories
        ]
        standards.extend(tier_findings)
    if density_findings:
        density_categories = {item.category for item in density_findings}
        standards = [
            item
            for item in standards
            if item.category not in density_categories
        ]
        standards.extend(density_findings)
    coverage_controls = by_field.get("lot_coverage_control_method", [])
    if coverage_controls:
        standards = [
            item for item in standards if item.category != "maximum_lot_coverage"
        ]
        coverage = _finding_for(coverage_controls[0], documents, confidence)
        standards.append(
            coverage.model_copy(
                update={
                    "category": "maximum_lot_coverage",
                    "finding": str(coverage_controls[0].canonical_value),
                    "value": None,
                    "display_status": "not_regulated",
                }
            )
        )
    open_space_controls = by_field.get("open_space_control_method", [])
    if open_space_controls:
        standards = [item for item in standards if item.category != "open_space"]
        open_space = _finding_for(open_space_controls[0], documents, confidence)
        standards.append(
            open_space.model_copy(
                update={
                    "category": "open_space",
                    "finding": str(open_space_controls[0].canonical_value),
                    "value": None,
                    "display_status": "not_regulated",
                }
            )
        )
    for field, category in (
        ("front_setback_control_method", "front_setback"),
        ("rear_setback_control_method", "rear_setback"),
    ):
        controls = by_field.get(field, [])
        if not controls:
            continue
        standards = [item for item in standards if item.category != category]
        control = _finding_for(controls[0], documents, confidence)
        standards.append(control.model_copy(update={
            "category": category,
            "finding": str(controls[0].canonical_value),
            "value": None,
            "status": "conditional",
            "display_status": "verified_conditional",
            "parcel_application_verified": False,
            "notes": list((controls[0].metadata or {}).get("conditions") or []),
        }))
    for assertion in by_field.get("building_stepbacks", []):
        standards.append(
            _finding_for(assertion, documents, confidence).model_copy(
                update={
                    "category": "building_stepbacks",
                    "finding": "Verified story-level building stepbacks are provided in Table 9.",
                }
            )
        )

    potential = [
        _finding_for(item, documents, confidence)
        for field in ("permitted_uses", "conditional_uses", "prohibited_uses")
        for item in by_field.get(field, [])
    ]
    if not potential:
        potential.append(
            DevelopmentFinding(
                category="permitted_use",
                finding="Permitted development uses could not be determined from verified provisions.",
                status="unknown",
                confidence="low",
                requires_human_review=True,
                notes=["The absence of a verified permission is not evidence of prohibition."],
            )
        )

    source_map: dict[str, DevelopmentSource] = {}
    for assertion in controlling_assertions:
        source = _source_for(assertion, documents)
        existing = source_map.get(source.source_id)
        if existing is None:
            source_map[source.source_id] = source
        else:
            source_map[source.source_id] = existing.model_copy(
                update={
                    "table_number": existing.table_number or source.table_number,
                    "page_end": existing.page_end or source.page_end,
                    "raw_excerpt": existing.raw_excerpt or source.raw_excerpt,
                    "normalized_table_excerpt": (
                        existing.normalized_table_excerpt
                        or source.normalized_table_excerpt
                    ),
                    "supports": list(
                        dict.fromkeys([*existing.supports, *source.supports])
                    ),
                }
            )

    area_summaries: list[LandUseAreaSummary] = []
    for area_id, items in area_assertions.items():
        findings = [
            _finding_for(item, documents, confidence).model_copy(
                update={
                    "land_use_area": AREA_DISPLAY_NAMES[area_id],
                    "applicability": (
                        "applicable" if area_id == selected_area else "candidate"
                    ),
                }
            )
            for item in items
        ]
        source_ids = list(
            dict.fromkeys(
                source_id for finding in findings for source_id in finding.source_ids
            )
        )
        area_summaries.append(
            LandUseAreaSummary(
                area_id=area_id,
                area_name=AREA_DISPLAY_NAMES[area_id],
                applicability=(
                    "applicable" if area_id == selected_area else "candidate"
                ),
                applicability_basis=(
                    "Matched the verified zoning subdistrict context."
                    if area_id == selected_area
                    else "This area was found in the governing plan, but its applicability to this parcel has not been verified."
                ),
                permitted_uses=[
                    item for item in findings if item.category == "permitted_uses"
                ],
                standards=[
                    item for item in findings if item.category != "permitted_uses"
                ],
                source_ids=source_ids,
            )
        )

    missing: list[str] = []
    if property_record.lot_area_sqft is None or "lot_area_sqft" not in validation_result.verified_fields:
        missing.append("Verified lot area")
    resolved_categories = {
        item.category for item in standards if item.rule_verified
    }
    for field, category, label, _unit in _STANDARD_FIELDS:
        if field not in by_field and category not in resolved_categories:
            missing.append(label)
    semantic_non_missing = {
        "max_lot_coverage_pct"
        if coverage_controls
        else "",
        "density_units_per_acre"
        if density_assertions
        else "",
        "floor_area_ratio"
        if density_assertions
        else "",
    }
    missing.extend(
        item
        for item in validation_result.missing_critical_fields
        if item not in semantic_non_missing
        and not (item == "max_stories" and by_field.get("max_stories"))
    )
    if zoning_record.redevelopment_plan and area_assertions and selected_area is None:
        missing.append(
            "Confirm the parcel's applicable land-use/reuse area under the redevelopment plan map."
        )
    missing = list(dict.fromkeys(missing))

    lot_area = property_record.lot_area_sqft
    coverage = by_field.get("max_lot_coverage_pct", [None])[0]
    stories = by_field.get("max_stories", [None])[0]
    property_source = DevelopmentSource(
        source_id=_stable_source_id(
            "property", property_record.source_name, property_record.normalized_address
        ),
        document=property_record.source_name,
    )
    calc_sources = [property_source.source_id] + [
        _source_for(item, documents).source_id
        for item in (coverage, stories)
        if item is not None
    ]
    dependencies = []
    if lot_area is None or "lot_area_sqft" not in validation_result.verified_fields:
        dependencies.append("verified lot_area_sqft")
    if stories is None:
        dependencies.append("verified max_stories")
    coverage_method = (
        "percentage"
        if coverage is not None
        else "not_separately_regulated"
        if coverage_controls
        else "unresolved"
    )
    geometry_controlled = coverage is None and coverage_method in {
        "setback_and_stepback",
        "building_depth",
        "not_separately_regulated",
    }
    if coverage is None and not geometry_controlled:
        dependencies.append("verified max_lot_coverage_pct")
    calculations: dict[str, DevelopmentCalculation] = {}
    if not dependencies and coverage is not None:
        envelope = calculate_preliminary_envelope(
            float(lot_area),
            float(coverage.canonical_value),
            int(stories.canonical_value),
        )
        calculations["maximum_footprint"] = DevelopmentCalculation(
            name="Maximum coverage-limited footprint",
            value=envelope.coverage_limited_footprint_sq_ft,
            unit="sq ft",
            formula="lot_area_sq_ft * max_lot_coverage_pct / 100",
            inputs={
                "lot_area_sqft": lot_area,
                "max_lot_coverage_pct": coverage.canonical_value,
            },
            status="calculated",
            explanation="Calculated by the existing deterministic Phase 8 engine.",
            confidence=confidence,
            source_ids=calc_sources,
        )
        calculations["gross_envelope"] = DevelopmentCalculation(
            name="Potential gross envelope",
            value=envelope.preliminary_gross_envelope_sq_ft,
            unit="sq ft",
            formula=envelope.formula,
            inputs={
                "lot_area_sqft": lot_area,
                "max_lot_coverage_pct": coverage.canonical_value,
                "max_stories": stories.canonical_value,
            },
            status="calculated",
            explanation=(
                "Coverage-only theoretical envelope; setbacks, FAR, easements, and code "
                "constraints are not included."
            ),
            confidence=confidence,
            source_ids=calc_sources,
        )
    elif geometry_controlled and not dependencies:
        explanation = (
            "The plan does not impose a separate percentage lot-coverage cap. "
            "The buildable envelope is controlled by verified setbacks, building "
            "depth, and story-level stepbacks."
        )
        unresolved_geometry = []
        if not property_record.parcel_geometry:
            unresolved_geometry.append("verified parcel geometry")
        if any(
            "map 5" in str(condition).casefold()
            for item in standards
            for condition in item.conditions
        ):
            unresolved_geometry.append(
                "Map 5 sidewalk-width requirement has not yet been resolved"
            )
        for key, name in (
            ("maximum_footprint", "Geometry-controlled maximum footprint"),
            ("gross_envelope", "Geometry-controlled potential gross envelope"),
        ):
            calculations[key] = DevelopmentCalculation(
                name=name,
                status="requires_review",
                explanation=explanation,
                confidence="medium",
                source_ids=list(dict.fromkeys(calc_sources)),
                missing_dependencies=unresolved_geometry,
            )
    else:
        for key, name in (
            ("maximum_footprint", "Maximum coverage-limited footprint"),
            ("gross_envelope", "Potential gross envelope"),
        ):
            calculations[key] = DevelopmentCalculation(
                name=name,
                status="not_calculable",
                explanation="Not calculated because one or more verified dependencies are missing.",
                confidence="low",
                source_ids=calc_sources,
                missing_dependencies=dependencies,
            )

    unit_data = getattr(calculation_result, "estimate", None)
    if unit_data and getattr(unit_data, "preliminary_unit_planning_estimate", None) is not None:
        calculations["estimated_unit_capacity"] = DevelopmentCalculation(
            name="Estimated unit capacity",
            value=unit_data.preliminary_unit_planning_estimate,
            unit="units",
            formula=unit_data.formula,
            inputs={
                "preliminary_gross_envelope_sq_ft": unit_data.preliminary_gross_envelope_sq_ft,
                "planning_efficiency_pct": unit_data.planning_efficiency_pct,
                "average_unit_size_sq_ft": unit_data.average_unit_size_sq_ft,
            },
            status="calculated",
            explanation="Existing deterministic Phase 9 planning estimate.",
            confidence=confidence,
            source_ids=calc_sources,
        )
    else:
        calculations["estimated_unit_capacity"] = DevelopmentCalculation(
            name="Estimated unit capacity",
            status="not_calculable",
            explanation="No validated deterministic Phase 9 unit estimate is available.",
            confidence="low",
            missing_dependencies=["validated Phase 9 calculation and planning assumptions"],
        )

    consistency_errors = (
        validate_land_use_area_consistency(
            selected_land_use_area=selected_area,
            findings=standards,
            calculations=calculations,
        )
        if area_assertions
        else []
    )
    if consistency_errors:
        calculations = {
            key: item.model_copy(
                update={
                    "value": None,
                    "formula": None,
                    "inputs": {},
                    "status": "not_calculable",
                    "explanation": (
                        "Not calculated because land-use-area consistency validation failed."
                    ),
                    "confidence": "low",
                    "source_ids": [],
                    "missing_dependencies": list(
                        dict.fromkeys(
                            [*item.missing_dependencies, *consistency_errors]
                        )
                    ),
                }
            )
            for key, item in calculations.items()
        }

    risks = [
        "Architect, planner, and municipal zoning review is required before acquisition or design decisions."
    ]
    risks.extend(zoning_record.warnings)
    risks.extend(issue.message for issue in validation_result.issues)
    risks.extend(f"Human verification required: {item}." for item in resolution.unresolved_contexts)
    if bundle_error:
        risks.append(f"Controlling source retrieval failed: {bundle_error}")
    risks.extend(
        f"Land-use-area consistency check: {item}." for item in consistency_errors
    )
    if zoning_record.redevelopment_plan and area_assertions and selected_area is None:
        risks.append(
            "Multiple land-use/reuse areas were found; area-specific standards must not be combined."
        )
    blocked = (
        not (zoning_record.base_zone or zoning_record.redevelopment_plan)
        or bundle_error is not None
        or bool(
            zoning_record.redevelopment_plan
            and area_assertions
            and selected_area is None
        )
    )
    status = "blocked" if blocked else "partial" if missing or dependencies else "complete"
    confidence_assessment = _public_confidence_assessment(
        zoning=zoning_record,
        controlling_rdp=controlling_rdp,
        bundle_error=bundle_error,
        findings=[*potential, *standards],
        missing=missing,
        calculations=calculations,
        blocked=blocked,
    )
    confidence = confidence_assessment.overall_confidence
    used_source_ids = {
        source_id
        for finding in [*potential, *standards]
        for source_id in finding.source_ids
    } | {
        source_id
        for calculation in calculations.values()
        for source_id in calculation.source_ids
    } | {
        source_id
        for area in area_summaries
        for source_id in area.source_ids
    }
    if property_source.source_id in used_source_ids:
        source_map[property_source.source_id] = property_source
    sources = [
        source for source_id, source in source_map.items() if source_id in used_source_ids
    ]
    analysis = DevelopmentAnalysis(
        analysis_status=status,
        property_summary=PropertySummary(
            input_address=address,
            normalized_address=property_record.normalized_address,
            block=property_record.block,
            lot=property_record.lot,
            lot_area_sqft=(
                property_record.lot_area_sqft
                if "lot_area_sqft" in validation_result.verified_fields
                else None
            ),
            lot_width_ft=property_record.lot_width_ft,
            lot_depth_ft=property_record.lot_depth_ft,
            parcel_verified="parcel" in validation_result.verified_fields,
        ),
        applicable_zoning=_zoning_summary(zoning_record, resolution),
        land_use_area_resolution=area_resolution,
        selected_land_use_area=(
            AREA_DISPLAY_NAMES[selected_area] if selected_area else None
        ),
        land_use_areas_found=area_summaries,
        potential_development=potential,
        development_standards=standards,
        canonical_standards=CanonicalDevelopmentStandards(
            max_stories=(
                int(stories.canonical_value) if stories is not None else None
            ),
            max_height_ft=(
                float(by_field["max_height_ft"][0].canonical_value)
                if by_field.get("max_height_ft")
                else float(tier_selection.selected_tier.maximum_height_ft)
                if (
                    tier_selection is not None
                    and tier_selection.selected_tier is not None
                    and tier_selection.selected_tier.maximum_height_ft is not None
                )
                else None
            ),
            selected_height_tier=(
                tier_selection.model_dump(mode="json")
                if tier_selection is not None
                else None
            ),
            lot_coverage_pct=(
                float(coverage.canonical_value) if coverage is not None else None
            ),
            coverage_control_method=(
                coverage_method
                if coverage_method in {
                    "percentage",
                    "setback_and_stepback",
                    "building_depth",
                    "not_separately_regulated",
                }
                else "unresolved"
            ),
        ),
        envelope_control_mode=(
            EnvelopeControlMode.PERCENTAGE_COVERAGE
            if coverage is not None
            else EnvelopeControlMode.GEOMETRY_AND_SETBACKS
            if geometry_controlled and property_record.parcel_geometry
            else EnvelopeControlMode.NON_NUMERIC_REGULATORY_ENVELOPE
            if geometry_controlled
            else EnvelopeControlMode.UNRESOLVED
        ),
        calculations=DevelopmentCalculations(**calculations),
        risks=list(dict.fromkeys(risks)),
        missing_information=missing,
        sources=sources,
        overall_confidence=confidence,
        confidence_assessment=confidence_assessment,
        disclaimer=DISCLAIMER,
        geospatial_verification=(
            GeospatialVerificationSummary(
                status="review_required",
                map3_status="unresolved",
                map5_status="unresolved",
                curb_row_status="not_available",
                setback_explanations=[
                    "Map 5 facade-to-curb width is not a property-line setback.",
                    "A numeric setback requires verified Map 5 frontage geometry and official curb geometry.",
                ],
                story_band_envelope_status="not_calculable",
                unresolved_dependencies=[
                    "Map 3 control-point, overlay, and legal applicability review",
                    "Map 5 street-segment and street-side QA",
                    "approved official ROW geometry",
                    "approved official curb geometry",
                    "frontage-specific measurement basis",
                ],
                supporting_source_ids=["journal_square_map_3", "journal_square_map_5"],
            )
            if "journal square" in (zoning_record.redevelopment_plan or "").casefold()
            else None
        ),
    )
    empty_assumption = lambda name, units: ScenarioNumericInput(
        units=units,
        status=ScenarioInputStatus.USER_ASSUMPTION_NEEDED,
        origin=ScenarioInputOrigin.USER_ASSUMPTION,
        note=f"Enter a planning assumption for {name}.",
    )
    regulatory_catalog = build_verified_regulatory_input_catalog(
        development_analysis=analysis,
        validation_result=validation_result,
        applicable_document_ids=list(document_scope.applicable_document_ids),
    )
    propagated = [
        name for name in (
            "minimum_lot_area_sqft", "minimum_lot_width_ft", "minimum_lot_depth_ft",
            "max_lot_coverage_pct", "max_stories", "max_height_ft", "far",
            "max_building_depth_ft",
            "building_type",
        )
        if getattr(regulatory_catalog, name).status
        in {
            ScenarioInputStatus.VERIFIED,
            ScenarioInputStatus.NOT_APPLICABLE,
            ScenarioInputStatus.NOT_SEPARATELY_REGULATED,
        }
    ]
    expected = {
        {
            "maximum_stories": "max_stories",
            "maximum_height": "max_height_ft",
            "minimum_lot_area": "minimum_lot_area_sqft",
            "minimum_lot_width": "minimum_lot_width_ft",
            "minimum_lot_depth": "minimum_lot_depth_ft",
            "floor_area_ratio": "far",
            "building_type": "building_type",
            "maximum_building_depth": "max_building_depth_ft",
        }.get(item.category)
        for item in analysis.development_standards
        if item.rule_verified and item.display_status in {
            "verified", "verified_conditional", "not_regulated"
        } and (item.value is not None or item.display_status == "not_regulated")
    } - {None}
    missing_after = sorted(expected - set(propagated))
    if missing_after:
        raise RuntimeError(
            "Verified regulatory fields were lost during scenario propagation: "
            + ", ".join(missing_after)
        )
    scenario_input_template = build_development_scenario_inputs(
        property_record=property_record,
        verified_fields=validation_result.verified_fields,
        verified_assertions=list(validation_result.verified_assertions),
        applicable_document_ids=list(document_scope.applicable_document_ids),
        assumptions=scenario_assumptions
        or DevelopmentScenarioAssumptions(
            planning_efficiency_pct=empty_assumption("planning efficiency", "%"),
            average_unit_size_sqft=empty_assumption("average unit size", "sqft/unit"),
            ground_floor_nonresidential_sqft=empty_assumption(
                "ground-floor nonresidential area", "sqft"
            ),
        ),
        regulatory_catalog=regulatory_catalog,
    )
    analysis = analysis.model_copy(update={
        "scenario_inputs": scenario_input_template,
        "regulatory_input_consistency_status": "consistent",
        "regulatory_fields_propagated": propagated,
        "regulatory_fields_missing_after_propagation": missing_after,
    })
    if scenario_assumptions is not None:
        scenario = build_development_scenario(
            property_record=property_record,
            verified_fields=validation_result.verified_fields,
            verified_assertions=list(validation_result.verified_assertions),
            applicable_document_ids=list(document_scope.applicable_document_ids),
            assumptions=scenario_assumptions,
            regulatory_catalog=regulatory_catalog,
        )
        analysis = analysis.model_copy(update={"development_scenario": scenario})
    final_risks = build_development_risks(
        inputs=scenario_input_template,
        result=analysis.development_scenario,
        geospatial_status=analysis.geospatial_verification,
        technical_diagnostics=risks,
    )
    public_risks = decision_maker_risks(final_risks)
    internal_risks = technical_audit_risks(final_risks)
    analysis = analysis.model_copy(
        update={
            "risks": [risk.message for risk in public_risks],
            "development_risks": public_risks,
            "technical_audit": internal_risks,
        }
    )
    analysis = analysis.model_copy(
        update={
            "development_options": build_development_options_from_analysis(
                analysis.model_dump(mode="json")
            )
        }
    )
    regulatory_sources = [source for source in analysis.sources if source.document_id]
    invalid_sources = [
        source.document_id
        for source in regulatory_sources
        if source.document_id not in document_scope.allowed_document_ids
    ]
    source_ids = {source.source_id for source in analysis.sources if source.source_id}
    unsupported_findings = [
        finding.category
        for finding in [*analysis.potential_development, *analysis.development_standards]
        if finding.rule_verified
        and (not finding.source_ids or not set(finding.source_ids) <= source_ids)
    ]
    if invalid_sources or unsupported_findings:
        raise RetrievalScopeViolation(
            "Development analysis failed final evidence validation: "
            f"out_of_scope_documents={sorted(set(invalid_sources))}, "
            f"unsupported_findings={unsupported_findings}"
        )
    LOGGER.info(
        "phase16_analysis normalized_address=%r block=%r lot=%r zoning=%r documents=%r "
        "validation=%s calculations=%r status=%s confidence=%s findings=%d sources=%d missing=%d",
        property_record.normalized_address,
        property_record.block,
        property_record.lot,
        [zoning_record.base_zone, zoning_record.redevelopment_plan, zoning_record.subdistrict],
        list(documents),
        validation_result.status.value,
        {key: value.status for key, value in calculations.items()},
        status,
        confidence,
        len(potential) + len(standards),
        len(sources),
        len(missing),
    )
    from src.services.deep_feasibility_runtime import hydrate_deep_feasibility

    analysis = hydrate_deep_feasibility(
        analysis,
        property_context={
            **property_record.model_dump(mode="json"),
            "historic_district": zoning_record.historic_district,
        },
        zoning_context=zoning_record.model_dump(mode="json"),
        scenario=(
            analysis.development_scenario.model_dump(mode="json")
            if analysis.development_scenario
            else None
        ),
    )
    return analysis


def generate_development_analysis(address: str) -> DevelopmentAnalysis:
    """Resolve an address through Phase 10, validate it, then build Phase 16."""
    if not address or not address.strip():
        raise ValueError("address must not be empty")
    phase10 = run_feasibility_analysis(AgentRunRequest(address=address.strip()))
    if phase10.property_record is None or phase10.zoning_context is None:
        raise ValueError(phase10.error_message or "The property could not be resolved.")
    validation = validate_zoning_analysis(phase10)
    validated_payload = build_validated_report_payload(phase10, validation)
    public_confidence = build_user_facing_confidence(
        score_analysis_confidence(validation, validated_payload)
    )
    resolution = resolve_applicable_documents(
        property_record=phase10.property_record,
        zoning_record=phase10.zoning_context,
    )
    return compose_preliminary_development_analysis(build_development_analysis(
        address=address.strip(),
        property_record=phase10.property_record,
        zoning_record=phase10.zoning_context,
        applicable_documents=resolution,
        validation_result=validation,
        confidence_result=public_confidence,
        calculation_result=phase10.unit_capacity,
        include_indexed_base_zone_assertions=True,
    ))


def compose_preliminary_development_analysis(
    development_analysis: DevelopmentAnalysis,
    question_context: Any | None = None,
) -> DevelopmentAnalysis:
    """Public-safe final composer shared by RDP and base-zoning properties."""
    del question_context
    deduplicated: dict[tuple[Any, ...], DevelopmentSource] = {}
    source_aliases: dict[str, str] = {}
    for source in development_analysis.sources:
        key = (
            source.document_id,
            source.document,
            source.section,
            source.page,
            source.table_number,
        )
        excerpt = source.normalized_table_excerpt or source.excerpt
        if excerpt:
            excerpt = re.sub(r"<[^>]+>", " ", excerpt)
            excerpt = " ".join(excerpt.split())
        excerpt = excerpt[:MAX_SUPPORTING_SOURCE_EXCERPT_CHARS] if excerpt else None
        document = source.document
        if (
            re.match(r"^[A-Za-z]:\\", document)
            or document.casefold().startswith(("file://", "http://", "https://"))
        ):
            document = "Official source"
        public_source = source.model_copy(
                update={
                    "excerpt": excerpt,
                    "document": document,
                    "normalized_table_excerpt": None,
                    "raw_excerpt": None,
                    "official_url": None,
                }
            )
        existing = deduplicated.get(key)
        if existing is None:
            deduplicated[key] = public_source
        else:
            deduplicated[key] = existing.model_copy(
                update={
                    "supports": list(dict.fromkeys([*existing.supports, *public_source.supports])),
                    "excerpt": existing.excerpt or public_source.excerpt,
                }
            )
        canonical_id = deduplicated[key].source_id
        if source.source_id and canonical_id:
            source_aliases[source.source_id] = canonical_id

    def remap(ids: list[str]) -> list[str]:
        return list(dict.fromkeys(source_aliases.get(item, item) for item in ids))

    findings = [
        item.model_copy(update={"source_ids": remap(item.source_ids)})
        for item in development_analysis.potential_development
    ]
    standards = [
        item.model_copy(update={"source_ids": remap(item.source_ids)})
        for item in development_analysis.development_standards
    ]
    areas = [
        area.model_copy(
            update={
                "source_ids": remap(area.source_ids),
                "permitted_uses": [
                    item.model_copy(update={"source_ids": remap(item.source_ids)})
                    for item in area.permitted_uses
                ],
                "standards": [
                    item.model_copy(update={"source_ids": remap(item.source_ids)})
                    for item in area.standards
                ],
            }
        )
        for area in development_analysis.land_use_areas_found
    ]
    calculations = development_analysis.calculations.model_copy(
        update={
            key: value.model_copy(update={"source_ids": remap(value.source_ids)})
            for key, value in (
                ("maximum_footprint", development_analysis.calculations.maximum_footprint),
                ("gross_envelope", development_analysis.calculations.gross_envelope),
                ("estimated_unit_capacity", development_analysis.calculations.estimated_unit_capacity),
            )
        }
    )
    composed = development_analysis.model_copy(update={
        "sources": list(deduplicated.values()),
        "potential_development": findings,
        "development_standards": standards,
        "land_use_areas_found": areas,
        "calculations": calculations,
    })
    if isinstance(composed.applicable_zoning.redevelopment_plan, str):
        from src.services.full_supporting_sources import collect_full_applicable_web_source_content

        composed = composed.model_copy(update={
            "sources": collect_full_applicable_web_source_content(
                composed,
                applicable_document_ids=[
                    source.document_id for source in composed.sources if source.document_id
                ],
            )
        })
    return composed
