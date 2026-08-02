from __future__ import annotations

from datetime import datetime, timezone
import re
from time import perf_counter
from typing import Any, Callable
from uuid import uuid4

from pydantic import BaseModel

from src.agent.schemas import (
    AddressResult,
    AgentRunRequest,
    AgentRunStatus,
    CalculateDevelopmentEnvelopeToolInput,
    CalculateUnitCapacityToolInput,
    Coordinates,
    ContextCompletenessResult,
    DocumentCoverageResult,
    EvidenceReference,
    ExtractDevelopmentRulesToolInput,
    FailureStage,
    FeasibilityAnalysisResult,
    FeasibilityReportPayload,
    GetParcelToolInput,
    GetRegulatoryDocumentsToolInput,
    GetRegulatoryDocumentsToolOutput,
    GetZoningToolInput,
    ResolveAddressToolInput,
    RuleCompletenessResult,
    ToolExecutionRecord,
    ToolExecutionStatus,
    ToolName,
)
from src.agent.tools import AgentTools
from src.agent.regulatory_assertions import build_regulatory_assertions
from src.calculations.story_limit import select_story_limit
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.unit_capacity import (
    UnitCapacityAssumptions,
    UnitCapacityCalculationResult,
    UnitCapacityStatus,
)
from src.schemas.zoning_calculation import CalculationStatus, ZoningCalculationResult
from src.schemas.zoning_rules import ApprovalPath, ZoningRules
from src.schemas.regulatory_assertion import RegulatoryAssertion


_SECRET_PATTERN = re.compile(r"(?i)(api[_-]?key|token|secret|authorization)=([^&\s]+)")
LEGAL_DISCLAIMER = (
    "This analysis is preliminary and is not final legal, zoning, planning, "
    "engineering, or architectural approval."
)


def sanitize_error_message(message: str) -> str:
    """Redact common query-string secret values from trace errors."""
    return _SECRET_PATTERN.sub(r"\1=[REDACTED]", message)


def summarize_tool_value(value: Any) -> dict[str, Any]:
    """Produce JSON-safe observability metadata without large sensitive values."""
    if isinstance(value, BaseModel):
        data = value.model_dump(mode="json")
    elif isinstance(value, dict):
        data = dict(value)
    else:
        return {"type": type(value).__name__}
    summary: dict[str, Any] = {"model": type(value).__name__}
    for key in ("address", "normalized_address", "block", "lot", "status"):
        if key in data:
            summary[key] = data[key]
    if "coordinates" in data and isinstance(data["coordinates"], dict):
        summary["coordinates"] = {
            key: round(float(number), 5)
            for key, number in data["coordinates"].items()
        }
    if "property_record" in data and isinstance(data["property_record"], dict):
        record = data["property_record"]
        summary["property"] = {
            key: record.get(key) for key in ("block", "lot", "lot_area_sqft")
        }
        summary["property"]["has_geometry"] = bool(record.get("parcel_geometry"))
    if "documents" in data and isinstance(data["documents"], list):
        summary["document_ids"] = [item.get("document_id") for item in data["documents"]]
    if "evidence_package" in data and isinstance(data["evidence_package"], dict):
        summary["evidence"] = {
            "chunk_count": len(data["evidence_package"].get("chunks", [])),
            "chunk_ids": [
                item.get("chunk_id")
                for item in data["evidence_package"].get("chunks", [])
            ],
        }
    return summary


def assess_zoning_context_completeness(
    zoning_context: ZoningRecord,
) -> ContextCompletenessResult:
    """Assess whether zoning identifiers can drive document resolution."""
    missing = (
        []
        if zoning_context.redevelopment_plan or zoning_context.base_zone
        else ["redevelopment_plan_or_base_zone"]
    )
    ambiguous = any("Multiple" in warning for warning in zoning_context.warnings)
    return ContextCompletenessResult(
        can_resolve_documents=not missing and not ambiguous,
        requires_human_review=ambiguous,
        missing_inputs=missing,
        warnings=list(zoning_context.warnings),
    )


def assess_document_coverage(
    zoning_context: ZoningRecord,
    documents: GetRegulatoryDocumentsToolOutput,
) -> DocumentCoverageResult:
    """Check deterministic minimum registry coverage before extraction."""
    ids = [item.document_id for item in documents.documents]
    duplicate_ids = sorted({item for item in ids if ids.count(item) > 1})
    missing = list(documents.unresolved_document_requirements)
    if not documents.documents:
        missing.append("primary_regulatory_document")
    if not any(item.source_role == "primary" for item in documents.documents):
        missing.append("primary_regulatory_document")
    warnings = list(documents.warnings)
    if duplicate_ids:
        warnings.append(f"Duplicate regulatory document IDs: {duplicate_ids}.")
    return DocumentCoverageResult(
        can_extract_rules=not missing and not duplicate_ids,
        requires_human_review=bool(duplicate_ids),
        missing_inputs=list(dict.fromkeys(missing)),
        warnings=warnings,
    )


def assess_rule_completeness(
    *, rules: ZoningRules, property_record: PropertyRecord
) -> RuleCompletenessResult:
    """Assess whether validated rules contain deterministic envelope inputs."""
    missing: list[str] = []
    warnings: list[str] = []
    if property_record.lot_area_sqft is None:
        missing.append("lot_area_sqft")
    if rules.max_lot_coverage_pct is None:
        missing.append("max_lot_coverage_pct")
    if not rules.story_limit_tiers and rules.max_stories is None:
        missing.append("max_stories_or_story_limit_tiers")
    unknown_paths = any(
        tier.approval_path is ApprovalPath.UNKNOWN for tier in rules.story_limit_tiers
    )
    if rules.max_stories is not None and rules.max_stories_approval_path in (
        None,
        ApprovalPath.UNKNOWN,
    ):
        unknown_paths = True
    if unknown_paths:
        warnings.append("At least one applicable story rule has an unknown approval path.")
    conflicts = [item for item in rules.uncertainties if "conflict" in item.casefold()]
    return RuleCompletenessResult(
        can_calculate_envelope=not missing and not unknown_paths and not conflicts,
        requires_human_review=unknown_paths or bool(conflicts),
        missing_inputs=missing,
        conflicts=conflicts,
        warnings=warnings,
    )


def build_feasibility_report_payload(
    *,
    property_record: PropertyRecord,
    zoning_context: ZoningRecord,
    documents: GetRegulatoryDocumentsToolOutput,
    rules: ZoningRules | None,
    zoning_calculation: ZoningCalculationResult | None,
    unit_capacity: UnitCapacityCalculationResult | None,
    assumptions: UnitCapacityAssumptions | None,
    warnings: list[str],
    uncertainties: list[str],
    human_review_items: list[str],
) -> FeasibilityReportPayload:
    """Build the sole typed input for a later report explanation layer."""
    evidence = (
        []
        if rules is None
        else [
            EvidenceReference(
                source_section_index=index,
                document_id=source.document_id,
                chunk_id=source.chunk_id,
                section_title=source.section_title,
                page_number=source.page_number,
            )
            for index, source in enumerate(rules.source_sections)
        ]
    )
    disclaimer = LEGAL_DISCLAIMER
    if unit_capacity and unit_capacity.estimate:
        disclaimer = f"{disclaimer} {unit_capacity.estimate.disclaimer}"
    return FeasibilityReportPayload(
        property_summary=property_record,
        zoning_summary=zoning_context,
        regulatory_documents=documents.documents,
        development_rules=rules,
        regulatory_assertions=[],
        zoning_calculation=zoning_calculation,
        unit_capacity=unit_capacity,
        evidence_references=evidence,
        planning_assumptions=assumptions,
        uncertainties=uncertainties,
        warnings=list(dict.fromkeys(warnings)),
        human_review_items=list(dict.fromkeys(human_review_items)),
        legal_disclaimer=disclaimer,
    )


_CORE_ORDER = [
    ToolName.RESOLVE_ADDRESS,
    ToolName.GET_PARCEL,
    ToolName.GET_ZONING,
    ToolName.GET_REGULATORY_DOCUMENTS,
    ToolName.EXTRACT_DEVELOPMENT_RULES,
    ToolName.CALCULATE_DEVELOPMENT_ENVELOPE,
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _warnings_from_output(output: BaseModel) -> list[str]:
    data = output.model_dump()
    warnings = data.get("warnings", [])
    if not warnings:
        for value in data.values():
            if isinstance(value, dict) and isinstance(value.get("warnings"), list):
                warnings.extend(value["warnings"])
    return list(warnings)


def _execute(
    *, sequence: int, name: ToolName, input_value: BaseModel, call: Callable[[], BaseModel]
) -> tuple[BaseModel | None, ToolExecutionRecord, Exception | None]:
    started_at = _now()
    timer = perf_counter()
    try:
        output = call()
    except Exception as exc:
        completed_at = _now()
        return None, ToolExecutionRecord(
            sequence=sequence,
            tool_name=name,
            status=ToolExecutionStatus.FAILED,
            started_at=started_at,
            completed_at=completed_at,
            duration_ms=max(0.0, (perf_counter() - timer) * 1000),
            input_summary=summarize_tool_value(input_value),
            output_summary=None,
            error_type=type(exc).__name__,
            error_message=sanitize_error_message(str(exc)),
            warnings=[],
        ), exc
    completed_at = _now()
    return output, ToolExecutionRecord(
        sequence=sequence,
        tool_name=name,
        status=ToolExecutionStatus.SUCCEEDED,
        started_at=started_at,
        completed_at=completed_at,
        duration_ms=max(0.0, (perf_counter() - timer) * 1000),
        input_summary=summarize_tool_value(input_value),
        output_summary=summarize_tool_value(output),
        error_type=None,
        error_message=None,
        warnings=_warnings_from_output(output),
    ), None


def _skipped(sequence: int, name: ToolName, reason: str) -> ToolExecutionRecord:
    timestamp = _now()
    return ToolExecutionRecord(
        sequence=sequence,
        tool_name=name,
        status=ToolExecutionStatus.SKIPPED,
        started_at=timestamp,
        completed_at=timestamp,
        duration_ms=0,
        input_summary={},
        output_summary=None,
        error_type=None,
        error_message=None,
        warnings=[reason],
    )


def run_feasibility_analysis(
    request: AgentRunRequest,
    *,
    tools: AgentTools | None = None,
    run_id: str | None = None,
) -> FeasibilityAnalysisResult:
    """Run the fixed, fail-fast Phase 10 feasibility workflow."""
    resolved_tools = tools or AgentTools()
    trace: list[ToolExecutionRecord] = []
    warnings: list[str] = []
    uncertainties: list[str] = []
    unresolved: list[str] = []
    address_result: AddressResult | None = None
    property_record: PropertyRecord | None = None
    zoning_context: ZoningRecord | None = None
    documents: GetRegulatoryDocumentsToolOutput | None = None
    rules: ZoningRules | None = None
    calculation: ZoningCalculationResult | None = None
    units: UnitCapacityCalculationResult | None = None
    assertions: list[RegulatoryAssertion] = []

    def finish_failure(stage: FailureStage, exc: Exception, failed_index: int) -> FeasibilityAnalysisResult:
        for name in _CORE_ORDER[failed_index + 1 :]:
            trace.append(_skipped(len(trace) + 1, name, f"Skipped after {stage.value} failure."))
        return FeasibilityAnalysisResult(
            run_id=run_id or uuid4().hex,
            status=AgentRunStatus.FAILED,
            request=request,
            address_result=address_result,
            property_record=property_record,
            zoning_context=zoning_context,
            regulatory_documents=documents,
            zoning_rules=rules,
            regulatory_assertions=assertions,
            zoning_calculation=calculation,
            unit_capacity=units,
            report_payload=None,
            warnings=warnings,
            uncertainties=uncertainties,
            unresolved_inputs=unresolved,
            failure_stage=stage,
            error_type=type(exc).__name__,
            error_message=sanitize_error_message(str(exc)),
            tool_trace=trace,
        )

    output, record, error = _execute(sequence=1, name=ToolName.RESOLVE_ADDRESS, input_value=ResolveAddressToolInput(address=request.address), call=lambda: resolved_tools.resolve_address(ResolveAddressToolInput(address=request.address)))
    trace.append(record)
    if error:
        return finish_failure(FailureStage.ADDRESS, error, 0)
    address_result = output.address_result  # type: ignore[union-attr]

    parcel_input = GetParcelToolInput(coordinates=Coordinates(latitude=address_result.latitude, longitude=address_result.longitude), normalized_address=address_result.normalized_address)
    output, record, error = _execute(sequence=2, name=ToolName.GET_PARCEL, input_value=parcel_input, call=lambda: resolved_tools.get_parcel(parcel_input))
    trace.append(record)
    if error:
        return finish_failure(FailureStage.PARCEL, error, 1)
    property_record = output.property_record  # type: ignore[union-attr]

    zoning_input = GetZoningToolInput(property_record=property_record)
    output, record, error = _execute(sequence=3, name=ToolName.GET_ZONING, input_value=zoning_input, call=lambda: resolved_tools.get_zoning(zoning_input))
    trace.append(record)
    if error:
        return finish_failure(FailureStage.ZONING, error, 2)
    zoning_context = output.zoning_context  # type: ignore[union-attr]
    context_check = assess_zoning_context_completeness(zoning_context)
    warnings.extend(context_check.warnings)
    unresolved.extend(context_check.missing_inputs)
    if not context_check.can_resolve_documents:
        exc = ValueError("Zoning context is incomplete for document resolution.")
        return finish_failure(FailureStage.ZONING, exc, 2)

    document_input = GetRegulatoryDocumentsToolInput(
        property_record=property_record,
        zoning_context=zoning_context,
    )
    output, record, error = _execute(sequence=4, name=ToolName.GET_REGULATORY_DOCUMENTS, input_value=document_input, call=lambda: resolved_tools.get_regulatory_documents(document_input))
    trace.append(record)
    if error:
        return finish_failure(FailureStage.DOCUMENTS, error, 3)
    documents = output  # type: ignore[assignment]
    document_check = assess_document_coverage(zoning_context, documents)
    warnings.extend(document_check.warnings)
    unresolved.extend(document_check.missing_inputs)
    if not document_check.can_extract_rules:
        next_sequence = len(trace) + 1
        trace.extend(
            _skipped(next_sequence + offset, name, "Document coverage is incomplete.")
            for offset, name in enumerate(_CORE_ORDER[4:])
        )
        report = build_feasibility_report_payload(property_record=property_record, zoning_context=zoning_context, documents=documents, rules=None, zoning_calculation=None, unit_capacity=None, assumptions=request.unit_capacity_assumptions, warnings=warnings, uncertainties=uncertainties, human_review_items=document_check.warnings)
        return FeasibilityAnalysisResult(run_id=run_id or uuid4().hex, status=AgentRunStatus.NEEDS_HUMAN_REVIEW if document_check.requires_human_review else AgentRunStatus.PARTIAL, request=request, address_result=address_result, property_record=property_record, zoning_context=zoning_context, regulatory_documents=documents, zoning_rules=None, zoning_calculation=None, unit_capacity=None, report_payload=report, warnings=list(dict.fromkeys(warnings)), uncertainties=uncertainties, unresolved_inputs=list(dict.fromkeys(unresolved)), failure_stage=FailureStage.DOCUMENTS, error_type=None, error_message=None, tool_trace=trace)

    extraction_input = ExtractDevelopmentRulesToolInput(documents=documents, property_record=property_record, zoning_context=zoning_context, requested_topics=request.requested_topics)
    output, record, error = _execute(sequence=5, name=ToolName.EXTRACT_DEVELOPMENT_RULES, input_value=extraction_input, call=lambda: resolved_tools.extract_development_rules(extraction_input))
    trace.append(record)
    if error:
        return finish_failure(FailureStage.RULE_EXTRACTION, error, 4)
    rules = output.zoning_rules  # type: ignore[union-attr]
    assertions = build_regulatory_assertions(
        rules,
        zoning_context=zoning_context,
        documents=documents.documents,
    )
    uncertainties.extend(rules.uncertainties)
    rule_check = assess_rule_completeness(rules=rules, property_record=property_record)
    warnings.extend(rule_check.warnings)
    unresolved.extend(rule_check.missing_inputs)
    if not rule_check.can_calculate_envelope:
        trace.append(_skipped(6, ToolName.CALCULATE_DEVELOPMENT_ENVELOPE, "Rules are not calculation-ready."))
        report = build_feasibility_report_payload(property_record=property_record, zoning_context=zoning_context, documents=documents, rules=rules, zoning_calculation=None, unit_capacity=None, assumptions=request.unit_capacity_assumptions, warnings=warnings, uncertainties=uncertainties, human_review_items=rule_check.conflicts + rule_check.warnings)
        return FeasibilityAnalysisResult(run_id=run_id or uuid4().hex, status=AgentRunStatus.NEEDS_HUMAN_REVIEW if rule_check.requires_human_review else AgentRunStatus.PARTIAL, request=request, address_result=address_result, property_record=property_record, zoning_context=zoning_context, regulatory_documents=documents, zoning_rules=rules, regulatory_assertions=assertions, zoning_calculation=None, unit_capacity=None, report_payload=report, warnings=list(dict.fromkeys(warnings)), uncertainties=list(dict.fromkeys(uncertainties)), unresolved_inputs=list(dict.fromkeys(unresolved)), failure_stage=FailureStage.RULE_VALIDATION, error_type=None, error_message=None, tool_trace=trace)

    story_limit_selection = select_story_limit(property_record.lot_area_sqft, rules)
    calculation_input = CalculateDevelopmentEnvelopeToolInput(
        property_record=property_record,
        zoning_rules=rules,
        story_limit_selection=story_limit_selection,
    )
    output, record, error = _execute(sequence=6, name=ToolName.CALCULATE_DEVELOPMENT_ENVELOPE, input_value=calculation_input, call=lambda: resolved_tools.calculate_development_envelope(calculation_input))
    trace.append(record)
    if error:
        return finish_failure(FailureStage.ENVELOPE_CALCULATION, error, 5)
    calculation = output.zoning_calculation  # type: ignore[union-attr]
    warnings.extend(calculation.warnings)
    unresolved.extend(calculation.unresolved_inputs)
    if calculation.status is not CalculationStatus.CALCULATED:
        status = AgentRunStatus.NEEDS_HUMAN_REVIEW if calculation.status in (CalculationStatus.AMBIGUOUS_RULES, CalculationStatus.CONFLICTING_RULES) else AgentRunStatus.PARTIAL
    else:
        status = AgentRunStatus.COMPLETED_WITH_WARNINGS if warnings else AgentRunStatus.COMPLETED

    if request.include_preliminary_unit_capacity and calculation.status is CalculationStatus.CALCULATED:
        unit_input = CalculateUnitCapacityToolInput(zoning_calculation=calculation, assumptions=request.unit_capacity_assumptions)
        output, record, error = _execute(sequence=7, name=ToolName.CALCULATE_PRELIMINARY_UNIT_CAPACITY, input_value=unit_input, call=lambda: resolved_tools.calculate_preliminary_unit_capacity(unit_input))
        trace.append(record)
        if error:
            status = AgentRunStatus.PARTIAL
            warnings.append(sanitize_error_message(str(error)))
        else:
            units = output.unit_capacity  # type: ignore[union-attr]
            warnings.extend(units.warnings)
            if units.status is not UnitCapacityStatus.CALCULATED:
                status = AgentRunStatus.PARTIAL

    report = build_feasibility_report_payload(property_record=property_record, zoning_context=zoning_context, documents=documents, rules=rules, zoning_calculation=calculation, unit_capacity=units, assumptions=request.unit_capacity_assumptions, warnings=warnings, uncertainties=uncertainties, human_review_items=[])
    assertions = build_regulatory_assertions(
        rules,
        zoning_context=zoning_context,
        documents=documents.documents,
        story_limit_selection=story_limit_selection,
    )
    return FeasibilityAnalysisResult(run_id=run_id or uuid4().hex, status=status, request=request, address_result=address_result, property_record=property_record, zoning_context=zoning_context, regulatory_documents=documents, zoning_rules=rules, regulatory_assertions=assertions, zoning_calculation=calculation, unit_capacity=units, report_payload=report, warnings=list(dict.fromkeys(warnings)), uncertainties=list(dict.fromkeys(uncertainties)), unresolved_inputs=list(dict.fromkeys(unresolved)), failure_stage=None, error_type=None, error_message=None, tool_trace=trace)
