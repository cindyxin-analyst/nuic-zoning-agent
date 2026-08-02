from __future__ import annotations

import pytest

from src.base_zoning_pipeline import BaseZoningPipelineError, canonicalize_base_zone, load_base_zoning_districts


def test_required_base_zoning_districts_are_registered():
    districts = load_base_zoning_districts()
    for code in ["R-1", "R-2", "R-3", "R-4", "NC-1", "HC"]:
        assert code in districts
        assert districts[code].ordinance_section_ids
        assert districts[code].gis_values


def test_aliases_map_to_canonical_districts_and_unknown_fails_closed():
    assert canonicalize_base_zone("R2") == "R-2"
    assert canonicalize_base_zone("Neighborhood Commercial 1") == "NC-1"
    with pytest.raises(BaseZoningPipelineError):
        canonicalize_base_zone("NOT-A-ZONE")


def test_duplicate_alias_triggers_validation_error():
    districts = load_base_zoning_districts()
    r1 = districts["R-1"].model_copy(deep=True)
    r2 = districts["R-2"].model_copy(deep=True)
    r2.aliases.append("R-1")
    with pytest.raises(BaseZoningPipelineError):
        canonicalize_base_zone("R-1", {"R-1": r1, "R-2": r2})
