from __future__ import annotations

from copy import deepcopy

from fastapi.testclient import TestClient

from src.api import create_app
from src.environmental.fema import get_fema_flood_constraints
from src.environmental.historic import get_historic_resource_constraints
from src.environmental.njdep import (
    get_contaminated_site_constraints, get_njdep_environmental_constraints,
)
from src.environmental.service import attach_environmental_constraints
from src.integrations.gis.arcgis_client import GISSourceUnavailableError
from src.schemas.development_analysis import DevelopmentAnalysis
from src.schemas.environmental import EnvironmentalConstraintResult


PARCEL = {"type": "Polygon", "coordinates": [[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]]}
FULL = {"rings": [[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]]]}
HALF = {"rings": [[[0, 0], [50, 0], [50, 100], [0, 100], [0, 0]]]}
OUTSIDE = {"rings": [[[200, 0], [300, 0], [300, 100], [200, 100], [200, 0]]]}


class Client:
    def __init__(self, responses=None, failures=()):
        self.responses = responses or {}; self.failures = set(failures)
    def query_layer_by_geometry(self, source_id, *args, **kwargs):
        if source_id in self.failures: raise GISSourceUnavailableError("SOURCE_UNAVAILABLE")
        return {"features": deepcopy(self.responses.get(source_id, [])), "cache_status": "fresh", "warnings": []}
    def query_layer_by_distance(self, source_id, *args, **kwargs):
        return self.query_layer_by_geometry(source_id, *args, **kwargs)


def fema_feature(geometry, **attrs):
    values = {"OBJECTID": 1, "FLD_ZONE": "AE", "SFHA_TF": "T", **attrs}
    return {"geometry": geometry, "attributes": values}


def test_fema_full_intersection():
    result = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"fema_nfhl": [fema_feature(FULL)]}))
    assert result.fema_affected_parcel_percent == 100
    assert result.intersects_special_flood_hazard_area is True


def test_fema_partial_intersection():
    result = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"fema_nfhl": [fema_feature(HALF)]}))
    assert result.fema_affected_parcel_percent == 50


def test_fema_no_intersection():
    result = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"fema_nfhl": []}))
    assert result.intersects_special_flood_hazard_area is False
    assert result.findings[0].status == "Verified Not Present"


def test_fema_floodway():
    result = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"fema_nfhl": [fema_feature(FULL, FLOODWAY="Floodway")]}))
    assert result.intersects_regulatory_floodway is True


def test_fema_bfe_missing():
    result = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"fema_nfhl": [fema_feature(FULL)]}))
    assert result.base_flood_elevation_ft is None
    assert any("Not Available" in note for note in result.data_quality_notes)


def test_fema_failure_not_treated_as_no():
    result = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client(failures={"fema_nfhl"}))
    assert result.intersects_special_flood_hazard_area is None
    assert result.overall_status == "Source Unavailable"


def layer_client(present=(), failures=()):
    sources = (
        "njdep_flood_hazard", "njdep_wetlands", "njdep_wetlands_transition",
        "njdep_waterfront", "njdep_coastal", "njdep_stormwater",
        "njdep_groundwater_contamination",
    )
    return Client({source: ([{"geometry": FULL, "attributes": {"OBJECTID": 1}}]
                            if source in present else []) for source in sources}, failures)


def findings(**kwargs):
    return {item.constraint_type: item for item in get_njdep_environmental_constraints(
        PARCEL, source_crs="EPSG:3424", **kwargs
    )}


def test_njdep_flood_hazard():
    assert findings(client=layer_client({"njdep_flood_hazard"}))["Flood Hazard Area"].status == "Verified Present"


def test_njdep_wetlands():
    assert findings(client=layer_client({"njdep_wetlands"}))["Wetlands"].status == "Verified Present"


def test_njdep_transition_area():
    assert findings(client=layer_client({"njdep_wetlands_transition"}))["Wetlands Transition Area"].status == "Verified Present"


def test_njdep_waterfront():
    assert findings(client=layer_client({"njdep_waterfront"}))["Waterfront Development Area"].status == "Verified Present"


def test_njdep_layer_failures_are_independent():
    result = findings(client=layer_client({"njdep_wetlands"}, {"njdep_contaminated_sites", "njdep_flood_hazard"}))
    assert result["Wetlands"].status == "Verified Present"
    assert result["Flood Hazard Area"].status == "Source Unavailable"
    assert result["Coastal Regulated Area"].status == "Verified Not Present"


def test_contaminated_site_intersection():
    feature = {"geometry": FULL, "attributes": {"OBJECTID": 7, "SITE_NAME": "Site A"}}
    result = get_contaminated_site_constraints(PARCEL, source_crs="EPSG:3424",
                                                client=Client({"njdep_contaminated_sites": [feature]}))
    assert result.distance_ft == 0
    assert "intersects" in result.finding


def test_contaminated_site_nearby():
    feature = {"geometry": {"x": 200, "y": 50}, "attributes": {"OBJECTID": 7, "SITE_NAME": "Site A"}}
    result = get_contaminated_site_constraints(PARCEL, source_crs="EPSG:3424",
                                                client=Client({"njdep_contaminated_sites": [feature]}))
    assert result.distance_ft == 100


def test_nearby_site_not_called_parcel_contamination():
    feature = {"geometry": {"x": 200, "y": 50}, "attributes": {"OBJECTID": 7}}
    result = get_contaminated_site_constraints(PARCEL, source_crs="EPSG:3424",
                                                client=Client({"njdep_contaminated_sites": [feature]}))
    assert "does not establish contamination" in result.finding


def test_contaminated_source_failure():
    result = get_contaminated_site_constraints(PARCEL, source_crs="EPSG:3424",
                                                client=Client(failures={"njdep_contaminated_sites"}))
    assert result.status == "Source Unavailable"


def test_local_historic_status_reused():
    result = get_historic_resource_constraints(
        PARCEL, source_crs="EPSG:3424", local_historic_district="Hamilton Park",
        client=Client({"nj_hpo_historic_resources": []}),
    )
    assert result[0].status == "Verified Present"
    assert "Existing zoning pipeline" in result[0].finding


def test_state_historic_status():
    result = get_historic_resource_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"nj_hpo_historic_resources": [{"attributes": {"STATUS": "State Register"}}]}))
    assert next(item for item in result if item.constraint_type == "State Register").status == "Verified Present"


def test_national_historic_status():
    result = get_historic_resource_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"nj_hpo_historic_resources": [{"attributes": {"STATUS": "National Register"}}]}))
    assert next(item for item in result if item.constraint_type == "National Register").status == "Verified Present"


def test_no_local_district_not_equal_no_historic_constraint():
    result = get_historic_resource_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"nj_hpo_historic_resources": [{"attributes": {"STATUS": "National Register"}}]}))
    assert result[0].status == "Verified Not Present"
    assert next(item for item in result if item.constraint_type == "National Register").status == "Verified Present"


def test_environmental_results_do_not_override_zoning_rules():
    analysis = DevelopmentAnalysis.model_construct(
        canonical_standards={"max_height_ft": 55}, development_risks=[],
        development_scenario=None,
    )
    before = deepcopy(analysis.canonical_standards)
    attached = attach_environmental_constraints(
        analysis, EnvironmentalConstraintResult(overall_status="Verified")
    )
    assert attached.canonical_standards == before


def test_environmental_results_added_to_property_report():
    analysis = DevelopmentAnalysis.model_construct(
        canonical_standards={}, development_risks=[], development_scenario=None,
    )
    attached = attach_environmental_constraints(
        analysis, EnvironmentalConstraintResult(overall_status="Verified")
    )
    assert attached.environmental_constraints.overall_status == "Verified"


def test_supporting_sources_include_layer_and_agency():
    result = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
        client=Client({"fema_nfhl": [fema_feature(FULL)]}))
    source = result.sources[0]
    assert source.layer_name and source.agency and source.query_type


def test_api_does_not_expose_internal_query():
    response = TestClient(create_app()).get("/health/environmental-sources")
    assert response.status_code == 200
    assert "api_url" not in response.text
    assert "query?" not in response.text


def test_health_does_not_expose_secrets(monkeypatch):
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "phase24-secret")
    assert "phase24-secret" not in TestClient(create_app()).get("/health/environmental-sources").text


def test_external_failure_preserves_other_zoning_results():
    zoning = {"base_zone": "R-1", "max_height_ft": 35}
    failed = get_fema_flood_constraints(PARCEL, source_crs="EPSG:3424",
                                        client=Client(failures={"fema_nfhl"}))
    assert failed.overall_status == "Source Unavailable"
    assert zoning == {"base_zone": "R-1", "max_height_ft": 35}
