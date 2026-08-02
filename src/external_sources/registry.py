from __future__ import annotations

from src.external_sources.models import (
    ExternalDataSource,
    ExternalSourceAccessType as Access,
    ExternalSourceAutomationStatus as Automation,
    ExternalSourceCategory as Category,
    ExternalSourceAuthority as Authority,
    ExternalSourceType as SourceType,
    RegisteredKnowledgeSource,
    KnowledgeStorageMode,
    RegisteredGISSource,
    RegisteredPlanningSource,
    RegisteredAgencySource,
    RegisteredFinancialSource,
    RegisteredElevationSource,
)
from datetime import date

VERIFIED_ON = date(2026, 7, 28)


_SOURCES = (
    ExternalDataSource(
        source_id="hudson_county_sheriff_sales",
        name="Hudson County Sheriff Foreclosure Sales",
        description="Hudson County foreclosure and sheriff sale listings.",
        purpose="Foreclosure listings and sheriff sale research",
        category=Category.FORECLOSURE, access_type=Access.PUBLIC,
        source_type=SourceType.OFFICIAL_GOVERNMENT,
        authority_level=Authority.OFFICIAL_RESEARCH_SOURCE,
        base_url="https://salesweb.civilview.com/Sales/SalesSearch?countyId=10",
        automation_status=Automation.LINK_ONLY, display_order=10,
        official_or_primary_source=True,
        last_verified_on=VERIFIED_ON,
        notes="Search foreclosure listings manually on the external website.",
    ),
    ExternalDataSource(
        source_id="hudson_official_records",
        name="Hudson Official Records Search",
        description="Hudson County public records search for properties, people, businesses, and LLCs.",
        purpose="Public records, deeds, ownership, person, and LLC research",
        category=Category.PUBLIC_RECORDS, access_type=Access.PUBLIC,
        source_type=SourceType.PUBLIC_RECORDS_VENDOR,
        authority_level=Authority.OFFICIAL_RESEARCH_SOURCE,
        base_url="https://acclaim.hcnj.us/AcclaimWeb/",
        automation_status=Automation.LINK_ONLY, display_order=20,
        official_or_primary_source=True,
        last_verified_on=VERIFIED_ON,
        notes="Search by party name, document, property information, or other available fields.",
    ),
    ExternalDataSource(
        source_id="jersey_city_tyler_portal",
        name="Jersey City Tyler Portal",
        description="Jersey City portal for lot information, permit searches, inspections, and zoning-related locations.",
        purpose="Lot information, permit lookup, and zoning location research",
        category=Category.PERMITS, access_type=Access.MIXED,
        source_type=SourceType.OFFICIAL_GOVERNMENT,
        authority_level=Authority.OFFICIAL_RESEARCH_SOURCE,
        account_may_be_required=True,
        base_url="https://jerseycitynj-energovpub.tylerhost.net/apps/selfservice#/dashboard",
        automation_status=Automation.LINK_ONLY, display_order=30,
        official_or_primary_source=True,
        last_verified_on=VERIFIED_ON,
        notes="Some portal functions may require sign-in. Do not automate login.",
    ),
    ExternalDataSource(
        source_id="hudson_county_tax_records",
        name="Hudson County Tax Records",
        description="Property tax, assessment, ownership history, and lot information.",
        purpose="Property history, assessment, tax, ownership, and lot research",
        category=Category.TAX, access_type=Access.PUBLIC,
        source_type=SourceType.PUBLIC_RECORDS_VENDOR,
        base_url="https://taxrecords-nj.com/pub/cgi/prc6.cgi?district=0901&ms_user=ctb09",
        automation_status=Automation.LINK_ONLY, display_order=40,
        last_verified_on=VERIFIED_ON,
        notes="Preserve district and ms_user; do not append unverified parameters.",
    ),
    ExternalDataSource(
        source_id="hudson_county_mls",
        name="Hudson County Multiple Listing System",
        description="MLS platform for property sales, listings, rentals, and comparable property research.",
        purpose="Property sales, rental listings, and comparable research",
        category=Category.SALES, access_type=Access.LOGIN_REQUIRED,
        source_type=SourceType.INDUSTRY_PLATFORM,
        requires_login=True,
        base_url="https://hudson.paragonrels.com/ParagonLS/Default.mvc/Login",
        automation_status=Automation.LINK_ONLY, display_order=50,
        last_verified_on=VERIFIED_ON,
        notes="Authorized credentials are handled only by the external website.",
    ),
    ExternalDataSource(
        source_id="zillow", name="Zillow",
        description="Public real estate listing platform for sales, rentals, estimates, and market research.",
        purpose="Property sales, rental listings, and comparable research",
        category=Category.SALES, access_type=Access.PUBLIC,
        source_type=SourceType.COMMERCIAL_PLATFORM,
        base_url="https://www.zillow.com/",
        automation_status=Automation.LINK_ONLY, display_order=60,
        last_verified_on=VERIFIED_ON,
        notes="General research entry point. Do not scrape or automate Zillow.",
    ),
    ExternalDataSource(
        source_id="streeteasy_jersey_city_rentals",
        name="StreetEasy — Jersey City Rentals",
        description="Rental listing and rental market research for Jersey City.",
        purpose="Rental listings and rental comparable research",
        category=Category.RENTALS, access_type=Access.PUBLIC,
        source_type=SourceType.COMMERCIAL_PLATFORM,
        base_url="https://streeteasy.com/for-rent/jersey-city",
        automation_status=Automation.LINK_ONLY, display_order=70,
        last_verified_on=VERIFIED_ON,
        notes="General Jersey City rental research entry point.",
    ),
    ExternalDataSource(
        source_id="jersey_city_code_of_ordinances",
        name="Jersey City Code of Ordinances",
        description="Official Jersey City municipal code, including zoning and land development regulations.",
        purpose="Jersey City zoning code and ordinance research",
        category=Category.CODE, access_type=Access.PUBLIC,
        source_type=SourceType.OFFICIAL_GOVERNMENT,
        authority_level=Authority.OFFICIAL_RESEARCH_SOURCE,
        base_url="https://library.municode.com/nj/jersey_city/codes/code_of_ordinances",
        automation_status=Automation.LINK_ONLY, display_order=80,
        official_or_primary_source=True,
        last_verified_on=VERIFIED_ON,
        notes="Supplements, but does not replace, the verified document pipeline.",
    ),
)

_KNOWLEDGE_SOURCES = (
    RegisteredKnowledgeSource(
        source_id="jersey_city_residential_property_guide",
        document_id="jersey_city_residential_property_guide",
        title="What Can I Do With My Residential Property?",
        publisher="Jersey City Division of City Planning",
        jurisdiction="Jersey City, New Jersey",
        source_type="official_planning_guidance",
        authority_level="official_administrative_guidance",
        storage_mode=KnowledgeStorageMode.BUNDLED_LOCAL_FILE,
        local_path=(
            "storage/source_documents/jersey_city/official_guidance/"
            "what_can_i_do_with_my_residential_property.pdf"
        ),
        topics=(
            "residential_density", "accessory_dwelling_unit",
            "affordable_housing_overlay", "garage_conversion",
            "historic_rehabilitation", "townhouse_subdivision",
            "additional_dwelling_units", "zoning_determination_letter",
        ),
        valid_as_of=date(2026, 7, 29),
    ),
)

# Layer IDs are configuration, never duplicated in provider business logic.
_GIS_SOURCES = (
    RegisteredGISSource(
        source_id="fema_nfhl", source_name="FEMA National Flood Hazard Layer",
        jurisdiction="United States", api_url="https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer",
        layer_id=28, allowed_domains=("hazards.fema.gov",), geometry_type="polygon",
        native_crs="EPSG:3857", layer_name="NFHL Flood Hazard Areas",
        agency="Federal Emergency Management Agency", valid_as_of=VERIFIED_ON,
    ),
    RegisteredGISSource(
        source_id="njdep_flood_hazard", source_name="NJDEP Flood Hazard Area",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Hydrography/MapServer",
        layer_id=0, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Flood Hazard Area", agency="New Jersey Department of Environmental Protection",
    ),
    RegisteredGISSource(
        source_id="njdep_wetlands", source_name="NJDEP Wetlands",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Land/MapServer",
        layer_id=1, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Wetlands", agency="New Jersey Department of Environmental Protection",
    ),
    RegisteredGISSource(
        source_id="njdep_wetlands_transition", source_name="NJDEP Wetlands Transition Areas",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Land/MapServer",
        layer_id=2, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Wetlands Transition Areas", agency="New Jersey Department of Environmental Protection",
    ),
    RegisteredGISSource(
        source_id="njdep_waterfront", source_name="NJDEP Waterfront Development",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Planning/MapServer",
        layer_id=0, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Waterfront Development Area", agency="New Jersey Department of Environmental Protection",
    ),
    RegisteredGISSource(
        source_id="njdep_coastal", source_name="NJDEP Coastal Regulated Areas",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Planning/MapServer",
        layer_id=1, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Coastal Regulated Areas", agency="New Jersey Department of Environmental Protection",
    ),
    RegisteredGISSource(
        source_id="njdep_stormwater", source_name="NJDEP Stormwater Review Layers",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Water/MapServer",
        layer_id=0, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Stormwater Review Screening", agency="New Jersey Department of Environmental Protection",
    ),
    RegisteredGISSource(
        source_id="njdep_contaminated_sites", source_name="NJDEP Known Contaminated Sites",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Environmental/MapServer",
        layer_id=0, allowed_domains=("mapsdep.nj.gov",), geometry_type="mixed",
        native_crs="EPSG:3424", layer_name="Known Contaminated Sites", agency="New Jersey Department of Environmental Protection",
        supported_operations=("geometry", "distance", "metadata"),
    ),
    RegisteredGISSource(
        source_id="njdep_groundwater_contamination", source_name="NJDEP Groundwater Contamination",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Environmental/MapServer",
        layer_id=1, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Groundwater Contamination Areas", agency="New Jersey Department of Environmental Protection",
    ),
    RegisteredGISSource(
        source_id="jersey_city_local_historic", source_name="Jersey City Local Historic Resources",
        jurisdiction="Jersey City, New Jersey", api_url="https://services2.arcgis.com/UXbywc7dSkfgdPp4/arcgis/rest/services/Historic_Districts/FeatureServer",
        layer_id=1, allowed_domains=("services2.arcgis.com",), geometry_type="polygon",
        native_crs="EPSG:4326", layer_name="Historic Districts", agency="Jersey City Division of City Planning",
    ),
    RegisteredGISSource(
        source_id="nj_hpo_historic_resources", source_name="New Jersey HPO Historic Resources",
        jurisdiction="New Jersey", api_url="https://mapsdep.nj.gov/arcgis/rest/services/Features/Land/MapServer",
        layer_id=55, allowed_domains=("mapsdep.nj.gov",), geometry_type="polygon",
        native_crs="EPSG:3424", layer_name="Historic Properties", agency="New Jersey Historic Preservation Office",
    ),
)

_PLANNING_SOURCES = (
    RegisteredPlanningSource(
        source_id="jersey_city_planning_board_applications",
        source_name="Jersey City Planning Board Applications",
        source_type="official_application_registry", authority_level="official_application_record",
        base_url="https://data.jerseycitynj.gov/explore/",
        api_url="https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets",
        allowed_domains=("data.jerseycitynj.gov",),
        document_discovery_method="official_open_data_catalog",
        pagination_method="offset_limit", board_type="Planning Board",
        valid_as_of=VERIFIED_ON,
    ),
    RegisteredPlanningSource(
        source_id="jersey_city_zoning_board_applications",
        source_name="Jersey City Zoning Board Applications",
        source_type="official_application_registry", authority_level="official_application_record",
        base_url="https://data.jerseycitynj.gov/explore/",
        api_url="https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets",
        allowed_domains=("data.jerseycitynj.gov",),
        document_discovery_method="official_open_data_catalog",
        pagination_method="offset_limit", board_type="Zoning Board of Adjustment",
        valid_as_of=VERIFIED_ON,
    ),
    RegisteredPlanningSource(
        source_id="jersey_city_planning_board_agendas",
        source_name="Jersey City Planning Board Agendas",
        source_type="official_board_agenda", authority_level="agenda_summary",
        base_url="https://data.jerseycitynj.gov/explore/",
        api_url="https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets",
        allowed_domains=("data.jerseycitynj.gov",),
        document_discovery_method="official_open_data_catalog",
        pagination_method="offset_limit", board_type="Planning Board",
        valid_as_of=VERIFIED_ON,
    ),
    RegisteredPlanningSource(
        source_id="jersey_city_zoning_board_agendas",
        source_name="Jersey City Zoning Board Agendas",
        source_type="official_board_agenda", authority_level="agenda_summary",
        base_url="https://data.jerseycitynj.gov/explore/",
        api_url="https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets",
        allowed_domains=("data.jerseycitynj.gov",),
        document_discovery_method="official_open_data_catalog",
        pagination_method="offset_limit", board_type="Zoning Board of Adjustment",
        valid_as_of=VERIFIED_ON,
    ),
    RegisteredPlanningSource(
        source_id="jersey_city_planning_documents",
        source_name="Jersey City Official Planning Case Documents",
        source_type="official_case_documents", authority_level="mixed_official_case_record",
        base_url="https://www.jerseycitynj.gov/CityHall/HousingAndDevelopment/cityplanning",
        api_url=None, allowed_domains=("jerseycitynj.gov", "www.jerseycitynj.gov", "data.jerseycitynj.gov"),
        document_discovery_method="case_scoped_official_links",
        pagination_method="none", date_filter_support=False, valid_as_of=VERIFIED_ON,
    ),
)

_AGENCY_SOURCES = (
    RegisteredAgencySource(source_id="jcmua", source_name="Jersey City Municipal Utilities Authority", agency="JCMUA", jurisdiction="Jersey City, New Jersey", source_type="official_utility_authority", authority_level="official_agency_guidance", base_url="https://www.jcmua.com/", allowed_domains=("jcmua.com", "www.jcmua.com"), topics=("water", "sewer", "stormwater", "treatment_works", "fire_flow")),
    RegisteredAgencySource(source_id="jersey_city_construction_code", source_name="Jersey City Construction Code", agency="Jersey City Division of Construction Code", jurisdiction="Jersey City, New Jersey", source_type="official_municipal_code_administration", authority_level="official_agency_guidance", base_url="https://www.jerseycitynj.gov/cityhall/housinganddevelopment/constructioncode", allowed_domains=("jerseycitynj.gov", "www.jerseycitynj.gov"), topics=("building_permit", "trade_permits", "inspections", "certificate_of_occupancy")),
    RegisteredAgencySource(source_id="jersey_city_city_planning", source_name="Jersey City Division of City Planning", agency="Jersey City Division of City Planning", jurisdiction="Jersey City, New Jersey", source_type="official_planning_agency", authority_level="official_agency_guidance", base_url="https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning", allowed_domains=("jerseycitynj.gov", "www.jerseycitynj.gov"), topics=("planning_board", "zoning_board", "site_plan", "subdivision")),
    RegisteredAgencySource(source_id="jersey_city_historic_preservation", source_name="Jersey City Historic Preservation", agency="Jersey City Historic Preservation Commission", jurisdiction="Jersey City, New Jersey", source_type="official_historic_agency", authority_level="official_agency_guidance", base_url="https://www.jerseycitynj.gov/cityhall/housinganddevelopment/cityplanning/historicpreservation", allowed_domains=("jerseycitynj.gov", "www.jerseycitynj.gov"), topics=("historic_review",)),
    RegisteredAgencySource(source_id="nj_dca_construction_codes", source_name="NJ Department of Community Affairs Construction Codes", agency="New Jersey Department of Community Affairs", jurisdiction="New Jersey", source_type="official_state_code_agency", authority_level="current_state_code", base_url="https://www.nj.gov/dca/codes/", allowed_domains=("nj.gov", "www.nj.gov"), topics=("uniform_construction_code", "rehabilitation_subcode")),
    RegisteredAgencySource(source_id="nj_uniform_construction_code", source_name="New Jersey Uniform Construction Code", agency="New Jersey Department of Community Affairs", jurisdiction="New Jersey", source_type="official_state_regulation", authority_level="current_state_code", base_url="https://www.nj.gov/dca/codes/codreg/", allowed_domains=("nj.gov", "www.nj.gov"), topics=("building_code", "accessibility", "fire_protection", "energy", "trade_subcodes")),
    RegisteredAgencySource(source_id="njdep_permit_resources", source_name="NJDEP Permit and Review Resources", agency="New Jersey Department of Environmental Protection", jurisdiction="New Jersey", source_type="official_state_permitting", authority_level="official_agency_guidance", base_url="https://dep.nj.gov/permits/", allowed_domains=("dep.nj.gov", "www.nj.gov"), topics=("environmental_permits", "treatment_works", "flood", "wetlands", "waterfront")),
    RegisteredAgencySource(source_id="electric_new_service", source_name="Electric Utility New-Service Information", agency="Electric service provider", jurisdiction="Jersey City, New Jersey", source_type="official_utility_guidance", authority_level="provider_guidance", enabled=False, topics=("electric_service", "load_information")),
    RegisteredAgencySource(source_id="gas_new_service", source_name="Gas Utility New-Service Information", agency="Gas service provider", jurisdiction="Jersey City, New Jersey", source_type="official_utility_guidance", authority_level="provider_guidance", enabled=False, topics=("gas_service", "load_information")),
    RegisteredAgencySource(source_id="fire_prevention_review", source_name="Fire Prevention Review Resources", agency="Local fire-code official", jurisdiction="Jersey City, New Jersey", source_type="official_fire_review", authority_level="official_agency_guidance", enabled=False, topics=("fire_prevention", "fire_flow")),
)

_FINANCIAL_SOURCES = (
    RegisteredFinancialSource(source_id="hud_fair_market_rents", source_name="HUD Fair Market Rents", source_type="official_public_dataset", authority_level="regional_public_benchmark", jurisdiction="United States", api_url="https://www.huduser.gov/hudapi/public/fmr", allowed_domains=("huduser.gov", "www.huduser.gov"), credential_env="HUD_API_TOKEN", auth_mode="bearer_header", supported_geographies=("county", "metropolitan_area"), supported_metrics=("fair_market_rent_by_bedroom",), rate_limit_notes="Use registered HUD API limits."),
    RegisteredFinancialSource(source_id="hud_income_limits", source_name="HUD Income Limits", source_type="official_public_dataset", authority_level="regional_public_benchmark", jurisdiction="United States", api_url="https://www.huduser.gov/hudapi/public/il", allowed_domains=("huduser.gov", "www.huduser.gov"), credential_env="HUD_API_TOKEN", auth_mode="bearer_header", supported_geographies=("county", "metropolitan_area"), supported_metrics=("income_limits",)),
    RegisteredFinancialSource(source_id="census_acs", source_name="Census American Community Survey API", source_type="official_public_dataset", authority_level="regional_public_benchmark", jurisdiction="United States", api_url="https://api.census.gov/data/", allowed_domains=("api.census.gov",), credential_env="CENSUS_API_KEY", auth_mode="query_parameter", supported_geographies=("tract", "place", "county"), supported_metrics=("median_gross_rent", "vacancy", "household_income", "household_size")),
    RegisteredFinancialSource(source_id="licensed_market_provider", source_name="Optional Licensed Market Provider", source_type="licensed_market_dataset", authority_level="licensed_research", jurisdiction="Configured geography", enabled=False, credential_env="LICENSED_MARKET_API_KEY", auth_mode="api_key_header", supported_metrics=("licensed_market_metrics",)),
    RegisteredFinancialSource(source_id="internal_financial_assumptions", source_name="Internal Administrator Financial Assumptions", source_type="internal_versioned_configuration", authority_level="planning_assumption", jurisdiction="Configured geography", update_frequency="administrator_managed", supported_geographies=("Jersey City",), supported_metrics=("market_assumptions", "cost_assumptions")),
)

_ELEVATION_SOURCES = (
    RegisteredElevationSource(source_id="usgs_3dep_elevation",source_name="USGS 3DEP Elevation Service",source_type="official_public_elevation",authority_level="official_elevation_screening",api_url="https://epqs.nationalmap.gov/v1/json",allowed_domains=("epqs.nationalmap.gov",),native_crs="EPSG:4326",supported_resolution="provider dependent",supported_operations=("point_sample","metadata")),
    RegisteredElevationSource(source_id="local_dem_raster",source_name="Optional Administrator Local DEM Raster",source_type="local_preconfigured_raster",authority_level="administrator_dataset",native_crs=None,supported_resolution="configured raster",supported_operations=("point_sample","polygon_sample","raster_window")),
    RegisteredElevationSource(source_id="state_county_elevation",source_name="Optional State or County Elevation Source",source_type="official_public_elevation",authority_level="official_elevation_screening",supported_operations=("point_sample","metadata")),
)


def get_external_source_registry() -> tuple[ExternalDataSource, ...]:
    """Return the immutable, deterministic Phase 22 registry."""
    output = tuple(sorted(_SOURCES, key=lambda item: (item.display_order, item.source_id)))
    from src.external_sources.validation import assert_valid_registry
    assert_valid_registry(output)
    return output


def validate_external_source_registry(
    sources: tuple[ExternalDataSource, ...] | None = None,
) -> list[str]:
    from src.external_sources.validation import validate_registry
    return [item.code.value for item in validate_registry(sources or _SOURCES)]


def get_knowledge_source_registry() -> tuple[RegisteredKnowledgeSource, ...]:
    return tuple(sorted(_KNOWLEDGE_SOURCES, key=lambda item: item.source_id))


def get_registered_knowledge_source(document_id: str) -> RegisteredKnowledgeSource:
    for source in get_knowledge_source_registry():
        if source.document_id == document_id:
            return source
    raise KeyError(f"Unregistered knowledge document: {document_id}")


def get_gis_source_registry() -> tuple[RegisteredGISSource, ...]:
    return tuple(sorted(_GIS_SOURCES, key=lambda item: item.source_id))


def get_registered_gis_source(source_id: str) -> RegisteredGISSource:
    for source in get_gis_source_registry():
        if source.source_id == source_id:
            return source
    raise KeyError(f"Unregistered GIS source: {source_id}")


def get_planning_source_registry() -> tuple[RegisteredPlanningSource, ...]:
    return tuple(sorted(_PLANNING_SOURCES, key=lambda item: item.source_id))


def get_registered_planning_source(source_id: str) -> RegisteredPlanningSource:
    for source in get_planning_source_registry():
        if source.source_id == source_id:
            return source
    raise KeyError(f"Unregistered planning source: {source_id}")


def get_agency_source_registry() -> tuple[RegisteredAgencySource, ...]:
    return tuple(sorted(_AGENCY_SOURCES, key=lambda item: item.source_id))


def get_registered_agency_source(source_id: str) -> RegisteredAgencySource:
    for source in get_agency_source_registry():
        if source.source_id == source_id:
            return source
    raise KeyError(f"Unregistered agency source: {source_id}")


def get_financial_source_registry() -> tuple[RegisteredFinancialSource, ...]:
    return tuple(sorted(_FINANCIAL_SOURCES, key=lambda item: item.source_id))


def get_elevation_source_registry() -> tuple[RegisteredElevationSource,...]:
    return tuple(sorted(_ELEVATION_SOURCES,key=lambda item:item.source_id))
