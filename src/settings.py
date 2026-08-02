from __future__ import annotations

import os
from pathlib import Path
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _load_local_environment() -> None:
    """Load local development values once without logging or returning secrets."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv(PROJECT_ROOT / ".env", override=False)


def _bool(name: str, default: bool) -> bool:
    value = os.environ.get(name)
    return default if value is None else value.strip().casefold() in {"1", "true", "yes", "on"}


class Settings(BaseModel):
    """Single typed configuration boundary for server-side knowledge sources."""

    model_config = ConfigDict(frozen=True)

    external_sources_enabled: bool = True
    allow_remote_document_fetch: bool = False
    external_source_timeout_seconds: float = Field(default=20, gt=0)
    external_source_max_retries: int = Field(default=3, ge=0, le=10)
    external_source_cache_dir: Path = Path("storage/cache/external_sources")
    auto_ingest_on_startup: bool = False
    require_knowledge_index_on_startup: bool = True
    knowledge_artifact_dir: Path = Path("storage/knowledge_artifacts")
    knowledge_index_dir: Path = Path("storage/indexes/zoning_documents")
    document_storage_provider: str = "local"
    document_storage_bucket: str = ""
    document_storage_prefix: str = ""
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = ""
    admin_api_enabled: bool = False
    admin_api_token: str = ""
    hud_api_token: str = Field(default="", exclude=True, repr=False)
    census_api_key: str = Field(default="", exclude=True, repr=False)
    licensed_market_api_key: str = Field(default="", exclude=True, repr=False)
    max_cases_per_ingestion_run: int = Field(default=100, gt=0, le=1000)
    max_documents_per_case: int = Field(default=25, gt=0, le=100)
    max_document_size_mb: int = Field(default=50, gt=0)
    max_total_download_mb: int = Field(default=500, gt=0)
    max_pages_per_document: int = Field(default=500, gt=0)
    max_precedent_search_limit: int = Field(default=50, gt=0, le=100)
    planning_source_timeout_seconds: float = Field(default=20, gt=0)
    planning_source_max_retries: int = Field(default=3, ge=0, le=10)
    max_sensitivity_cases: int = Field(default=25, gt=0, le=100)
    max_scenario_history_versions: int = Field(default=50, ge=2, le=500)
    max_chat_history_messages: int = Field(default=200, gt=0, le=2000)
    max_changes_per_message: int = Field(default=20, gt=0, le=100)
    max_comparison_versions: int = Field(default=5, ge=2, le=20)
    unit_mix_tolerance: Decimal = Decimal("0.001")
    max_target_yield: Decimal = Decimal("0.50")
    topography_enabled: bool = False
    elevation_provider: str = "disabled"
    max_elevation_sample_points: int = Field(default=500,gt=1,le=5000)
    default_elevation_sample_spacing_ft: Decimal = Decimal("20")
    steep_slope_threshold_percent: Decimal = Decimal("15")
    max_topography_raster_mb: int = Field(default=100,gt=0)
    max_geometry_vertices: int = Field(default=1000,gt=3,le=10000)
    max_story_envelopes: int = Field(default=100,gt=0,le=500)
    max_geojson_response_mb: Decimal = Decimal("5")
    nuic_runtime_skills_mode: str = "shadow"
    nuic_runtime_skills_root: Path = Path("skills")
    nuic_runtime_skills_strict: bool = True
    nuic_runtime_skill_trace_enabled: bool = True
    nuic_runtime_skill_trace_persist: bool = False

    @classmethod
    def from_environment(cls) -> "Settings":
        _load_local_environment()
        return cls(
            external_sources_enabled=_bool("EXTERNAL_SOURCES_ENABLED", True),
            allow_remote_document_fetch=_bool("ALLOW_REMOTE_DOCUMENT_FETCH", False),
            external_source_timeout_seconds=float(os.environ.get("EXTERNAL_SOURCE_TIMEOUT_SECONDS", "20")),
            external_source_max_retries=int(os.environ.get("EXTERNAL_SOURCE_MAX_RETRIES", "3")),
            external_source_cache_dir=Path(os.environ.get("EXTERNAL_SOURCE_CACHE_DIR", "storage/cache/external_sources")),
            auto_ingest_on_startup=_bool("AUTO_INGEST_ON_STARTUP", False),
            require_knowledge_index_on_startup=_bool("REQUIRE_KNOWLEDGE_INDEX_ON_STARTUP", True),
            knowledge_artifact_dir=Path(os.environ.get("KNOWLEDGE_ARTIFACT_DIR", "storage/knowledge_artifacts")),
            knowledge_index_dir=Path(os.environ.get("KNOWLEDGE_INDEX_DIR", "storage/indexes/zoning_documents")),
            document_storage_provider=os.environ.get("DOCUMENT_STORAGE_PROVIDER", "local"),
            document_storage_bucket=os.environ.get("DOCUMENT_STORAGE_BUCKET", ""),
            document_storage_prefix=os.environ.get("DOCUMENT_STORAGE_PREFIX", ""),
            aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", ""),
            aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", ""),
            aws_region=os.environ.get("AWS_REGION", ""),
            admin_api_enabled=_bool("ADMIN_API_ENABLED", False),
            admin_api_token=os.environ.get("ADMIN_API_TOKEN", ""),
            hud_api_token=os.environ.get("HUD_API_TOKEN", ""),
            census_api_key=os.environ.get("CENSUS_API_KEY", ""),
            licensed_market_api_key=os.environ.get("LICENSED_MARKET_API_KEY", ""),
            max_cases_per_ingestion_run=int(os.environ.get("MAX_CASES_PER_INGESTION_RUN", "100")),
            max_documents_per_case=int(os.environ.get("MAX_DOCUMENTS_PER_CASE", "25")),
            max_document_size_mb=int(os.environ.get("MAX_DOCUMENT_SIZE_MB", "50")),
            max_total_download_mb=int(os.environ.get("MAX_TOTAL_DOWNLOAD_MB", "500")),
            max_pages_per_document=int(os.environ.get("MAX_PAGES_PER_DOCUMENT", "500")),
            max_precedent_search_limit=int(os.environ.get("MAX_PRECEDENT_SEARCH_LIMIT", "50")),
            planning_source_timeout_seconds=float(os.environ.get("PLANNING_SOURCE_TIMEOUT_SECONDS", "20")),
            planning_source_max_retries=int(os.environ.get("PLANNING_SOURCE_MAX_RETRIES", "3")),
            max_sensitivity_cases=int(os.environ.get("MAX_SENSITIVITY_CASES", "25")),
            max_scenario_history_versions=int(os.environ.get("MAX_SCENARIO_HISTORY_VERSIONS", "50")),
            max_chat_history_messages=int(os.environ.get("MAX_CHAT_HISTORY_MESSAGES", "200")),
            max_changes_per_message=int(os.environ.get("MAX_CHANGES_PER_MESSAGE", "20")),
            max_comparison_versions=int(os.environ.get("MAX_COMPARISON_VERSIONS", "5")),
            unit_mix_tolerance=Decimal(os.environ.get("UNIT_MIX_TOLERANCE", "0.001")),
            max_target_yield=Decimal(os.environ.get("MAX_TARGET_YIELD", "0.50")),
            topography_enabled=_bool("TOPOGRAPHY_ENABLED",False),
            elevation_provider=os.environ.get("ELEVATION_PROVIDER","disabled"),
            max_elevation_sample_points=int(os.environ.get("MAX_ELEVATION_SAMPLE_POINTS","500")),
            default_elevation_sample_spacing_ft=Decimal(os.environ.get("DEFAULT_ELEVATION_SAMPLE_SPACING_FT","20")),
            steep_slope_threshold_percent=Decimal(os.environ.get("STEEP_SLOPE_THRESHOLD_PERCENT","15")),
            max_topography_raster_mb=int(os.environ.get("MAX_TOPOGRAPHY_RASTER_MB","100")),
            max_geometry_vertices=int(os.environ.get("MAX_GEOMETRY_VERTICES","1000")),
            max_story_envelopes=int(os.environ.get("MAX_STORY_ENVELOPES","100")),
            max_geojson_response_mb=Decimal(os.environ.get("MAX_GEOJSON_RESPONSE_MB","5")),
            nuic_runtime_skills_mode=os.environ.get("NUIC_RUNTIME_SKILLS_MODE","shadow").casefold(),
            nuic_runtime_skills_root=Path(os.environ.get("NUIC_RUNTIME_SKILLS_ROOT","skills")),
            nuic_runtime_skills_strict=_bool("NUIC_RUNTIME_SKILLS_STRICT",True),
            nuic_runtime_skill_trace_enabled=_bool("NUIC_RUNTIME_SKILL_TRACE_ENABLED",True),
            nuic_runtime_skill_trace_persist=_bool("NUIC_RUNTIME_SKILL_TRACE_PERSIST",False),
        )


def get_settings() -> Settings:
    return Settings.from_environment()
