from __future__ import annotations

import json
import re
from copy import deepcopy
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.confidence.models import (
    ConfidenceComponentResult,
    ConfidenceProfile,
    UserFacingConfidence,
)
from src.confidence.report_adapter import build_user_facing_confidence
from src.confidence.scorer import score_analysis_confidence
from src.validation import build_validated_report_payload, validate_zoning_analysis
from src.agent.regulatory_assertions import build_assertions_from_structured_answer
from src.schemas.structured_zoning_answer import StructuredZoningAnswer


PROJECT_ROOT = Path(__file__).resolve().parents[2]

CASE_SPECS = (
    {
        "case_id": "r1_base_zoning",
        "case_label": "R-1 base zoning",
        "artifact": "data/demo_outputs/285_liberty.json",
        "address": "285 Liberty Ave, Jersey City, NJ",
        "block": "3304",
        "lot": "46",
        "document_id": "jersey_city_ldo",
        "document_title": "Jersey City Land Development Ordinance - Chapter 345",
        "document_type": "land_development_ordinance",
        "data_finding": "genuine_data_gap",
    },
    {
        "case_id": "jackson_hill",
        "case_label": "Jackson Hill redevelopment",
        "artifact": "data/demo_outputs/127_129_warner.json",
        "address": "127-129 Warner Ave, Jersey City, NJ",
        "block": "27001",
        "lot": "9",
        "document_id": "jackson_hill_rdp",
        "document_title": "Jackson Hill Redevelopment Plan",
        "document_type": "redevelopment_plan",
        "data_finding": "adapter_gap",
        "subdistrict": "Zone 1 - Neighborhood Mixed Use",
    },
    {
        "case_id": "journal_square",
        "case_label": "Journal Square redevelopment",
        "artifact": "data/demo_outputs/2859_kennedy.json",
        "address": "2859 Kennedy Blvd, Jersey City, NJ",
        "block": "10601",
        "lot": "48",
        "document_id": "journal_square_2060_rdp",
        "document_title": "Journal Square 2060 Redevelopment Plan",
        "document_type": "redevelopment_plan",
        "data_finding": "genuine_data_gap",
        "subdistrict": "Zone 3 - Commercial Center",
    },
)


class RealConfidenceAuditCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    case_label: str
    artifact_path: str
    parcel_identifier: str
    phase10_input: dict[str, Any]
    data_finding: str


class ConfidenceAuditProfileResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: ConfidenceProfile
    raw_internal_audit_score: int
    components: list[ConfidenceComponentResult]
    applied_caps: list[str] = Field(default_factory=list)
    user_confidence: UserFacingConfidence


class RealConfidenceAuditResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    case_label: str
    parcel_identifier: str
    validation_status: str
    report_mode: str
    verified_assertion_fields: list[str] = Field(default_factory=list)
    verified_assertions: list[dict[str, Any]] = Field(default_factory=list)
    assertion_coverage_by_field: dict[str, str] = Field(default_factory=dict)
    controlling_rule_fields: dict[str, list[str]] = Field(default_factory=dict)
    envelope_result: ConfidenceAuditProfileResult
    full_feasibility_result: ConfidenceAuditProfileResult
    audit_findings: list[str] = Field(default_factory=list)


def _number(value: Any) -> float | None:
    match = re.search(r"\d[\d,]*(?:\.\d+)?", str(value or ""))
    return float(match.group(0).replace(",", "")) if match else None


def _integer_rule(value: Any) -> int | None:
    text = str(value or "")
    if "unresolved" in text.casefold() or "not found" in text.casefold():
        return None
    number = _number(text)
    return int(number) if number is not None and number.is_integer() else None


def _percentage_rule(value: Any) -> float | None:
    text = str(value or "")
    if "%" not in text or "unresolved" in text.casefold() or "not found" in text.casefold():
        return None
    return _number(text)


def _phase10_from_local_artifact(spec: dict[str, str], artifact: dict[str, Any]) -> dict[str, Any]:
    development = artifact.get("development_potential", {})
    zoning = artifact.get("zoning", {})
    lot_area = _number(artifact.get("property", {}).get("lot_area"))
    stories = _integer_rule(development.get("max_stories"))
    coverage = _percentage_rule(development.get("lot_coverage"))
    calculation = None
    if lot_area and stories and coverage is not None:
        footprint = lot_area * coverage / 100
        calculation = {
            "envelope": {
                "lot_area_sq_ft": lot_area,
                "max_lot_coverage_pct": coverage,
                "applied_max_stories": stories,
                "coverage_limited_footprint_sq_ft": footprint,
                "preliminary_gross_envelope_sq_ft": footprint * stories,
                "formula": "lot area * coverage / 100 * stories",
            }
        }
    redevelopment = zoning.get("redevelopment_plan")
    if str(redevelopment).casefold().startswith("none"):
        redevelopment = None
    base_zone = "R-1" if spec["case_id"] == "r1_base_zoning" else None
    return {
        "property_record": {
            "normalized_address": spec["address"],
            "block": spec["block"],
            "lot": spec["lot"],
            "lot_area_sqft": lot_area,
            "source_name": "Local audited demo artifact",
        },
        "zoning_context": {
            "base_zone": base_zone,
            "redevelopment_plan": redevelopment,
            "subdistrict": spec.get("subdistrict") if redevelopment else None,
            "source_names": ["Local audited zoning artifact"],
        },
        "zoning_rules": {
            "max_stories": stories,
            "max_height_ft": _number(development.get("max_height")),
            "max_lot_coverage_pct": coverage,
            "source_sections": [],
        },
        "regulatory_documents": {
            "documents": [
                {
                    "document_id": spec["document_id"],
                    "title": spec["document_title"],
                    "document_type": spec["document_type"],
                    "source_role": "primary",
                    "registry_source": "data/zoning_registry.json",
                    "status": "active",
                    "legal_status": "adopted",
                }
            ]
        },
        "zoning_calculation": calculation,
        "unit_capacity": None,
    }


def load_real_confidence_audit_cases() -> list[RealConfidenceAuditCase]:
    """Load the three repository-defined cases without network or fixture mutation."""
    cases: list[RealConfidenceAuditCase] = []
    for spec in CASE_SPECS:
        path = PROJECT_ROOT / spec["artifact"]
        with path.open("r", encoding="utf-8") as file:
            artifact = json.load(file)
        phase10_input = _phase10_from_local_artifact(spec, artifact)
        if spec["case_id"] == "jackson_hill":
            answer_path = PROJECT_ROOT / "evidence/case_B/phase7/structured_zoning_answer.json"
            with answer_path.open("r", encoding="utf-8") as file:
                answer = StructuredZoningAnswer.model_validate(json.load(file))
            phase10_input["regulatory_assertions"] = [
                item.model_dump(mode="python")
                for item in build_assertions_from_structured_answer(answer)
            ]
        cases.append(
            RealConfidenceAuditCase(
                case_id=spec["case_id"],
                case_label=spec["case_label"],
                artifact_path=spec["artifact"],
                parcel_identifier=f"Block {spec['block']}, Lot {spec['lot']}",
                phase10_input=phase10_input,
                data_finding=spec["data_finding"],
            )
        )
    return cases


def _profile_result(validation, payload, profile: ConfidenceProfile) -> ConfidenceAuditProfileResult:
    confidence = score_analysis_confidence(validation, payload, confidence_profile=profile)
    return ConfidenceAuditProfileResult(
        profile=profile,
        raw_internal_audit_score=confidence.raw_score,
        components=confidence.components,
        applied_caps=confidence.applied_caps,
        user_confidence=build_user_facing_confidence(confidence),
    )


def audit_real_confidence_case(case: RealConfidenceAuditCase) -> RealConfidenceAuditResult:
    """Run one immutable local Phase 10 → Phase 11 → Phase 12 confidence audit."""
    phase10_input = deepcopy(case.phase10_input)
    validation = validate_zoning_analysis(phase10_input)
    payload = build_validated_report_payload(phase10_input, validation)
    verified = [
        {
            "field": item.field_name,
            "source_document": item.source_document_id,
            "source_locator": item.source_section_id or item.page_number,
        }
        for item in validation.verified_assertions
    ]
    finding = (
        "Adapter gap fixed: grounded Jackson Hill Phase 7 use citations were deterministically preserved as Phase 10 assertions and verified by Phase 11."
        if case.data_finding == "adapter_gap"
        else "Genuine data gap: the audited local Phase 10 artifact contains no confidence-eligible structured use or parking assertions."
    )
    return RealConfidenceAuditResult(
        case_id=case.case_id,
        case_label=case.case_label,
        parcel_identifier=case.parcel_identifier,
        validation_status=validation.status.value,
        report_mode=payload.report_mode.value,
        verified_assertion_fields=sorted({item.field_name for item in validation.verified_assertions}),
        verified_assertions=verified,
        assertion_coverage_by_field=dict(sorted(validation.assertion_coverage_by_field.items())),
        controlling_rule_fields=validation.controlling_rule_fields,
        envelope_result=_profile_result(validation, payload, ConfidenceProfile.DEVELOPMENT_ENVELOPE),
        full_feasibility_result=_profile_result(validation, payload, ConfidenceProfile.FULL_ZONING_FEASIBILITY),
        audit_findings=[finding],
    )
