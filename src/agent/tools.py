from __future__ import annotations

from typing import Any

from src.agent.dependencies import AgentDependencies
from src.agent.schemas import (
    AddressResult,
    CalculateDevelopmentEnvelopeToolInput,
    CalculateDevelopmentEnvelopeToolOutput,
    CalculateUnitCapacityToolInput,
    CalculateUnitCapacityToolOutput,
    Coordinates,
    ExtractDevelopmentRulesToolInput,
    ExtractDevelopmentRulesToolOutput,
    GetParcelToolInput,
    GetParcelToolOutput,
    GetRegulatoryDocumentsToolInput,
    GetRegulatoryDocumentsToolOutput,
    GetZoningToolInput,
    GetZoningToolOutput,
    RegulatoryDocumentReference,
    ResolveAddressToolInput,
    ResolveAddressToolOutput,
)
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.documents import ApplicableDocumentResolution


class AgentTools:
    """Thin typed wrappers around existing Phase 1–9 domain functions."""

    def __init__(self, dependencies: AgentDependencies | None = None) -> None:
        self.dependencies = dependencies or AgentDependencies()

    def resolve_address(self, data: ResolveAddressToolInput) -> ResolveAddressToolOutput:
        result = self.dependencies.resolve_address(data.address)
        return ResolveAddressToolOutput(address_result=AddressResult.model_validate(result))

    def get_parcel(self, data: GetParcelToolInput) -> GetParcelToolOutput:
        result = self.dependencies.resolve_parcel(
            data.coordinates.latitude, data.coordinates.longitude
        )
        record = PropertyRecord(
            normalized_address=data.normalized_address,
            latitude=data.coordinates.latitude,
            longitude=data.coordinates.longitude,
            block=result.get("block"),
            lot=result.get("lot"),
            lot_area_sqft=result.get("lot_area_sqft"),
            lot_width_ft=None,
            lot_depth_ft=None,
            parcel_geometry=result.get("geometry"),
            source_name="ArcGIS Geocoding Service + Jersey City Open Data Parcels",
            source_timestamp=None,
        )
        return GetParcelToolOutput(property_record=record)

    def get_zoning(self, data: GetZoningToolInput) -> GetZoningToolOutput:
        if not data.property_record.parcel_geometry:
            raise ValueError("property_record.parcel_geometry is required for zoning resolution.")
        result = self.dependencies.get_zoning(data.property_record.parcel_geometry)
        return GetZoningToolOutput(zoning_context=ZoningRecord.model_validate(result))

    def get_regulatory_documents(
        self, data: GetRegulatoryDocumentsToolInput
    ) -> GetRegulatoryDocumentsToolOutput:
        context = data.zoning_context
        resolved = self.dependencies.resolve_documents(
            property_record=data.property_record,
            zoning_record=context,
        )
        if isinstance(resolved, ApplicableDocumentResolution):
            documents = [
                RegulatoryDocumentReference(
                    document_id=item.document_id,
                    title=item.title,
                    document_type=item.document_type.value,
                    applicability_reason=item.applicability,
                    registry_source="data/zoning_registry.json",
                    local_artifact_path=item.local_path,
                    source_role=item.source_role,
                    status=item.status,
                    legal_status=item.legal_status,
                    applicable_sections=item.applicable_sections,
                    priority=item.priority,
                    text_retrieval_available=item.text_retrieval_available,
                    amends_document_id=item.amends_document_id,
                    amendment_relationship_status=item.amendment_relationship_status,
                    affected_sections=item.affected_sections,
                    affected_zones=item.affected_zones,
                    currency=item.currency,
                    classification=item.classification,
                )
                for item in resolved.applicable_documents
            ]
            unavailable = set(resolved.unavailable_for_text_retrieval)
            primary_unavailable = [
                item.document_id
                for item in resolved.applicable_documents
                if item.source_role == "primary" and item.document_id in unavailable
            ]
            return GetRegulatoryDocumentsToolOutput(
                documents=documents,
                applicable_document_resolution=resolved,
                unresolved_document_requirements=[
                    f"text_retrieval_unavailable:{item}"
                    for item in primary_unavailable
                ],
                warnings=[
                    *[f"Unresolved regulatory context: {item}." for item in resolved.unresolved_contexts],
                    *[f"Document {item!r} is unavailable for text retrieval." for item in resolved.unavailable_for_text_retrieval],
                ],
            )

        package = resolved
        documents: list[RegulatoryDocumentReference] = []
        groups = (
            ("primary", [package.get("primary_document")]),
            ("supplemental", package.get("supplemental_documents", [])),
            ("amendment", package.get("amendments", [])),
        )
        for role, records in groups:
            for record in records:
                if not record:
                    continue
                documents.append(
                    RegulatoryDocumentReference(
                        document_id=record["document_id"],
                        title=record["document_title"],
                        document_type=record["document_type"],
                        applicability_reason=f"Existing registry resolved this document as {role}.",
                        registry_source="data/zoning_registry.json",
                        local_artifact_path=record.get("local_path"),
                        source_role=role,
                        status=record.get("status"),
                        legal_status=record.get("legal_status"),
                        applicable_sections=record.get("applicable_sections", []),
                        apply_separately=record.get("apply_separately"),
                        incorporated_into_primary=record.get("incorporated_into_primary"),
                        text_retrieval_available=True,
                    )
                )
        unresolved: list[str] = []
        warnings: list[str] = []
        if context.historic_district:
            unresolved.append(
                f"historic_district_document:{context.historic_district}"
            )
            warnings.append(
                "The existing document registry has no historic-district binding "
                f"group for {context.historic_district!r}; human review is required."
            )
        return GetRegulatoryDocumentsToolOutput(
            documents=documents,
            applicable_document_resolution=None,
            unresolved_document_requirements=unresolved,
            warnings=warnings,
        )

    def extract_development_rules(
        self, data: ExtractDevelopmentRulesToolInput
    ) -> ExtractDevelopmentRulesToolOutput:
        package = self.dependencies.build_evidence_package(data)
        rules = self.dependencies.extract_rules(package)
        return ExtractDevelopmentRulesToolOutput(
            evidence_package=package, zoning_rules=rules
        )

    def calculate_development_envelope(
        self, data: CalculateDevelopmentEnvelopeToolInput
    ) -> CalculateDevelopmentEnvelopeToolOutput:
        result = self.dependencies.calculate_envelope(
            data.property_record,
            data.zoning_rules,
            story_limit_selection=data.story_limit_selection,
        )
        return CalculateDevelopmentEnvelopeToolOutput(zoning_calculation=result)

    def calculate_preliminary_unit_capacity(
        self, data: CalculateUnitCapacityToolInput
    ) -> CalculateUnitCapacityToolOutput:
        result = self.dependencies.calculate_units(
            zoning_calculation=data.zoning_calculation,
            assumptions=data.assumptions,
        )
        return CalculateUnitCapacityToolOutput(unit_capacity=result)
