from src.rdp_rule_extractor import extract_rdp_rules

ZONE="Zone 1 - Neighborhood Mixed Use"
def _evidence(text,page=20,section="Density and Height Requirements",chunk="c1"):
    return [{"document_id":"plan","chunk_id":chunk,"page_start":page,"section":section,"text":text}]

def test_extracts_conditional_height_and_story_table_rows():
    text="Maximum and minimum building height: Lot Area up to | Minimum Building | Maximum Building 0 to 3,999 | 3 / 35' | 4 / 45' 4,000 to 8,999 | 3 / 35' | 5 / 55'"
    height=extract_rdp_rules(topic="maximum_building_height",evidence=_evidence(text),internal_zone=ZONE).rules
    stories=extract_rdp_rules(topic="maximum_stories",evidence=_evidence(text),internal_zone=ZONE).rules
    assert [(rule.normalized_value,rule.units) for rule in height]==[(45,"feet"),(55,"feet")]
    assert [(rule.normalized_value,rule.units) for rule in stories]==[(4,"stories"),(5,"stories")]
    assert all(rule.conditions and rule.page_number==20 and rule.source_indexes==["c1"] for rule in height+stories)
def test_extracts_front_side_rear_without_conflating_them():
    text="5 Stories or less | Prevailing or minimum of 8 feet 6 Stories or more | 10 feet. Minimum side yard setback: no requirement. Ground floor level shall not extend greater than 95 feet from any right-of-way."
    front=extract_rdp_rules(topic="minimum_front_yard",evidence=_evidence(text),internal_zone=ZONE).rules
    side=extract_rdp_rules(topic="minimum_side_yard",evidence=_evidence(text),internal_zone=ZONE).rules
    rear=extract_rdp_rules(topic="minimum_rear_yard",evidence=_evidence(text),internal_zone=ZONE).rules
    assert [rule.value for rule in front]==["Prevailing or minimum of 8 feet","10 feet"]
    assert side[0].value=="No requirement" and rear[0].normalized_value==95
def test_far_and_density_not_regulated_are_distinct_and_ambiguous_is_unresolved():
    text="Density is not regulated by floor area ratio or units per acre in this zone."
    far=extract_rdp_rules(topic="floor_area_ratio",evidence=_evidence(text),internal_zone=ZONE).rules[0]
    density=extract_rdp_rules(topic="residential_density",evidence=_evidence(text),internal_zone=ZONE).rules[0]
    assert far.topic.value=="floor_area_ratio" and density.topic.value=="residential_density"
    assert extract_rdp_rules(topic="maximum_building_height",evidence=_evidence("Height varies."),internal_zone=ZONE).rules==[]
def test_unknown_zone_blocks_numeric_rules():
    result=extract_rdp_rules(topic="maximum_stories",evidence=_evidence("Maximum Stories: 5 stories"),internal_zone=None)
    assert result.rules==[] and "internal_zone_unresolved" in result.diagnostics


def test_extracts_distinct_generic_bulk_table_values_with_units():
    text = (
        "Front Yard | 0 feet Side Yard | 5 feet Rear Yard | 20 feet "
        "Building Coverage | 70% Lot Coverage | 80% "
        "Floor Area Ratio | 4.0 Density | 80 dwelling units per acre"
    )
    expected = {
        "minimum_front_yard": (0, "feet"),
        "minimum_side_yard": (5, "feet"),
        "minimum_rear_yard": (20, "feet"),
        "maximum_building_coverage": (70, "percent"),
        "maximum_lot_coverage": (80, "percent"),
        "floor_area_ratio": (4, "ratio"),
        "residential_density": (80, "dwelling units per acre"),
    }
    for topic, (number, units) in expected.items():
        rule = extract_rdp_rules(topic=topic, evidence=_evidence(text), internal_zone=ZONE).rules[0]
        assert rule.normalized_value == number
        assert rule.units == units
        assert rule.source_indexes == ["c1"] and rule.page_number == 20
