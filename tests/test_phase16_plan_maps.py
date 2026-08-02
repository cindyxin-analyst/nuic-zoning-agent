from src.plan_map_resolver import (
    PlanMapResolver,
    assess_bonus_eligibility,
    resolve_map5_sidewalk_requirement,
    resolve_plan_map_eligibility,
)
from src.schemas.plan_maps import ParcelFrontage, PlanMapRuleFeature, PlanMapRuleLayer
from src.schemas.property_rules import SourceCitation


def citation():
    return SourceCitation(
        source_id="map",
        document_id="plan",
        source_title="Journal Square 2060 Redevelopment Plan",
        source_type="pdf",
        section_identifier="Map 5",
        pdf_page_number=95,
        excerpt="15 Foot Minimum Sidewalk Width",
    )


def polygon(x1, y1, x2, y2):
    return {"type": "Polygon", "coordinates": [[[x1,y1],[x2,y1],[x2,y2],[x1,y2],[x1,y1]]]}


def layer(number="5"):
    return PlanMapRuleLayer(
        plan_id="plan",
        map_number=number,
        map_title="Map",
        controlling_document_id="plan",
        source_pdf_pages=[95 if number == "5" else 93],
        document_checksum="a" * 64,
        derivation_method="official_gis",
        qa_status="verified",
        applicability_criterion="Entire parcel must be inside the mapped area.",
        features=[
            PlanMapRuleFeature(
                feature_id="f1",
                geometry=polygon(0, 0, 10, 10),
                rule_type="sidewalk_width" if number == "5" else "corner_bonus",
                value=15,
                unit="ft",
                street_name="Kennedy Boulevard",
                citation=citation(),
            )
        ],
    )


def test_map5_width_is_not_misreported_as_property_line_setback():
    result = resolve_map5_sidewalk_requirement(
        polygon(1, 1, 2, 2),
        [ParcelFrontage(street_name="Kennedy Blvd", geometry={"paths": [[[1,1],[2,1]]]})],
        layer(),
    )
    assert result.status == "conditional"
    assert result.frontages[0].required_facade_to_curb_width_ft == 15
    assert result.frontages[0].required_front_setback_ft is None


def test_verified_curb_distance_produces_front_setback():
    result = resolve_map5_sidewalk_requirement(
        polygon(1, 1, 2, 2),
        [ParcelFrontage(
            street_name="Kennedy Boulevard",
            geometry={"paths": [[[1,1],[2,1]]]},
            existing_curb_to_property_line_ft=8,
            source_verified=True,
        )],
        layer(),
    )
    assert result.frontages[0].required_front_setback_ft == 7


def test_unresolved_bonus_never_overwrites_base_maximum():
    map_result = resolve_plan_map_eligibility(
        polygon(1, 1, 2, 2), "plan",
        resolver=PlanMapResolver([layer("3")]),
    )
    result = assess_bonus_eligibility(
        map_result=map_result,
        lot_area_eligible=True,
        sidewalk_eligible=None,
        use_eligible=None,
        design_eligible=None,
        base_max_stories=8,
        base_max_height_ft=90,
        candidate_bonus_stories=12,
        candidate_bonus_height_ft=130,
    )
    assert result.final_status == "potentially_eligible"
    assert result.base_max_stories == 8
    assert result.bonus_max_stories is None
