from src.tiered_development_standards import extract_density_control_rule


def test_explicit_density_and_far_non_regulation_is_a_verified_rule():
    rule = extract_density_control_rule(
        'Density is not regulated by floor area ratio or units per acre in this zone. '
        'Instead, a "building envelope" is defined depending on the size and shape of the site.',
        source_id="density_source",
        zone_name="Zone 1",
    )
    assert rule.status == "verified"
    assert rule.regulated_by_far is False
    assert rule.regulated_by_units_per_acre is False
    assert rule.alternative_control_method == "building envelope based on site size and shape"
    assert rule.source_ids == ["density_source"]
