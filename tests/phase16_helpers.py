from src.schemas.documents import (
    ApplicableDocument,
    ApplicableDocumentResolution,
    DocumentType,
)
from src.schemas.property import PropertyRecord, ZoningRecord
from src.validation.models import (
    ValidatedRegulatoryAssertion,
    ValidationResult,
    ValidationStatus,
)


def property_record(*, area=5000.0, source="Official parcel fixture"):
    return PropertyRecord(
        normalized_address="1 Test Street, Jersey City, NJ",
        block="100",
        lot="20",
        lot_area_sqft=area,
        lot_width_ft=50,
        lot_depth_ft=100,
        source_name=source,
    )


def assertion(
    field,
    value,
    document="jersey_city_ldo",
    section="§345-40",
    page=10,
    metadata=None,
):
    return ValidatedRegulatoryAssertion(
        assertion_id=f"{document}:{field}:{section}",
        field_name=field,
        canonical_value=value,
        source_document_id=document,
        source_section_id=section,
        page_number=page,
        metadata={
            "supporting_text": f"Verified {field} provision.",
            **(metadata or {}),
        },
    )


def validation(*assertions, lot_verified=True):
    fields = list(dict.fromkeys(item.field_name for item in assertions))
    return ValidationResult(
        status=ValidationStatus.PASSED_WITH_WARNINGS,
        report_generation_allowed=True,
        blocking_issue_count=0,
        warning_count=0,
        verified_fields=["parcel", *(["lot_area_sqft"] if lot_verified else []), *fields],
        verified_assertions=list(assertions),
        verified_assertion_ids=[item.assertion_id for item in assertions],
    )


def base_resolution():
    return ApplicableDocumentResolution(
        address="1 Test Street, Jersey City, NJ",
        base_zoning={"zone": "R-1"},
        applicable_documents=[
            ApplicableDocument(
                document_id="jersey_city_ldo",
                document_type=DocumentType.BASE_ZONING_ORDINANCE,
                title="Jersey City Land Development Ordinance",
                applicability="R-1",
                priority=1,
                source_role="primary",
                source_url="https://library.municode.com/nj/jersey_city/codes/code_of_ordinances",
            )
        ],
    )


def rdp_resolution(*, include_amendment=False, unresolved=None):
    documents = [
        ApplicableDocument(
            document_id="jackson_hill_rdp",
            document_type=DocumentType.REDEVELOPMENT_PLAN,
            title="Jackson Hill Redevelopment Plan",
            applicability="Jackson Hill / Zone 1",
            priority=1,
            source_role="primary",
            source_url="https://data.jerseycitynj.gov/jackson-hill",
            status="current",
        ),
        ApplicableDocument(
            document_id="jersey_city_ldo",
            document_type=DocumentType.BASE_ZONING_ORDINANCE,
            title="Jersey City Land Development Ordinance",
            applicability="supplemental only",
            priority=2,
            source_role="supplemental",
            source_url="https://library.municode.com/nj/jersey_city/codes/code_of_ordinances",
        ),
    ]
    if include_amendment:
        documents.append(
            ApplicableDocument(
                document_id="jackson_hill_verified_amendment",
                document_type=DocumentType.REDEVELOPMENT_PLAN_AMENDMENT,
                title="Jackson Hill Verified Amendment",
                applicability="Zone 1 height amendment",
                priority=3,
                source_role="amendment",
                source_url="https://data.jerseycitynj.gov/jackson-hill-amendment",
                amends_document_id="jackson_hill_rdp",
                amendment_relationship_status="verified",
                affected_zones=["Zone 1"],
            )
        )
    return ApplicableDocumentResolution(
        address="1 Test Street, Jersey City, NJ",
        base_zoning={"zone": "R-1"},
        redevelopment_plan={
            "name": "Jackson Hill Redevelopment Plan",
            "internal_zone": "Zone 1",
        },
        applicable_documents=documents,
        unresolved_contexts=unresolved or [],
    )


def rdp_zoning(**kwargs):
    subdistrict = kwargs.pop("subdistrict", "Zone 1")
    return ZoningRecord(
        base_zone="R-1",
        redevelopment_plan="Jackson Hill Redevelopment Plan",
        subdistrict=subdistrict,
        **kwargs,
    )
