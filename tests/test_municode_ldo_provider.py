from src.municode_ldo_provider import MunicodeLdoProvider


def test_r1_bundle_preserves_full_current_section_and_metadata():
    bundle = MunicodeLdoProvider().get_district_bundle("R-1")
    assert bundle.district == "R-1"
    assert bundle.code_version
    assert bundle.checksum
    assert bundle.controlling_sections
    section = bundle.controlling_sections[0]
    assert section.section_identifier == "CH345ZO_ARTVZODEST_S345-41NEHODI"
    assert "permitted" in section.full_text.casefold()
    assert "height" in section.full_text.casefold()
    assert section.official_url.startswith("https://library.municode.com/")
    assert section.node_id
    assert section.code_version == bundle.code_version
