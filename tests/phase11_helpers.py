from __future__ import annotations

from copy import deepcopy
from typing import Any

from src.schemas.property import PropertyRecord, ZoningRecord
from src.validation import RegulatoryDocumentContext, ValidationContext


def valid_context() -> ValidationContext:
    return ValidationContext(
        property_record=PropertyRecord(
            normalized_address="1 Test Ave, Jersey City, NJ",
            latitude=40.72,
            longitude=-74.05,
            block="100",
            lot="1",
            lot_area_sqft=5000.0,
            parcel_geometry={"type": "Point", "coordinates": [-74.05, 40.72]},
            source_name="Official Jersey City parcel layer",
        ),
        zoning_record=ZoningRecord(base_zone="R-1", source_names=["Official zoning layer"]),
        zoning_rules={
            "max_stories": 5,
            "max_lot_coverage_pct": 70.0,
            "min_rear_setback_ft": 10.0,
            "source_sections": [
                {
                    "chunk_id": "stories",
                    "document_id": "official_doc",
                    "document_title": "Official Zoning Code",
                    "section_title": "Height and coverage",
                    "page_number": 12,
                    "supporting_text": "Five stories and seventy percent coverage.",
                    "supports": [
                        {"field": "max_stories", "item_index": None},
                        {"field": "max_lot_coverage_pct", "item_index": None},
                        {"field": "min_rear_setback_ft", "item_index": None},
                    ],
                }
            ],
        },
        regulatory_documents=[
            RegulatoryDocumentContext(
                document_id="official_doc",
                title="Official Zoning Code",
                document_type="zoning_ordinance",
                source_role="primary",
                official=True,
                registry_source="data/zoning_registry.json",
                document_url="https://example.test/code",
                effective_date="2025-01-01",
                status="active",
                legal_status="adopted",
            )
        ],
        calculation_result={
            "status": "calculated",
            "lot_area_sq_ft": 5000.0,
            "envelope": {
                "status": "calculated",
                "lot_area_sq_ft": 5000.0,
                "max_lot_coverage_pct": 70.0,
                "applied_max_stories": 5,
                "coverage_limited_footprint_sq_ft": 3500.0,
                "preliminary_gross_envelope_sq_ft": 17500.0,
                "formula": "lot_area_sq_ft * max_lot_coverage_pct / 100 * stories",
            },
        },
    )


def copied_context(**updates: Any) -> ValidationContext:
    data = valid_context().model_dump(mode="python")
    data.update(deepcopy(updates))
    return ValidationContext.model_validate(data)
