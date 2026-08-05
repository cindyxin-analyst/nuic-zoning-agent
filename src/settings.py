from __future__ import annotations

import os
from pathlib import Path
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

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

    openai_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    openai_project_id: str | None = None
    openai_organization_id: str | None = None
    openai_primary_model: str = "gpt-5-mini"
    openai_fallback_model: str | None = None
    openai_timeout_seconds: int = Field(default=30, gt=0)
    openai_max_retries: int = Field(default=2, ge=0, le=10)
    openai_enabled: bool = True
    openai_required_for_source_processing: bool = False
    source_manager_enabled: bool = True
    source_manager_public_upload_enabled: bool = True
    source_manager_require_auth_for_upload: bool = False
    source_manager_require_admin_for_upload: bool = False
    source_manager_require_review: bool = False
    source_manager_auto_process: bool = True
    source_manager_auto_test: bool = True
    source_manager_auto_activate_on_pass: bool = True
    source_manager_allow_incomplete_metadata: bool = True
    source_manager_allow_unclassified_draft: bool = True
    source_manager_provisional_activation: bool = True
    source_manager_runtime_auto_refresh: bool = True
    source_manager_max_file_size_mb: int = Field(default=50, gt=0)
    source_manager_max_uploads_per_session_per_hour: int = Field(default=10, gt=0)
    source_manager_max_uploads_per_ip_per_hour: int = Field(default=30, gt=0)
    source_manager_max_uploads_global_per_hour: int = Field(default=100, gt=0)
    source_manager_max_uploads_global_per_day: int = Field(default=500, gt=0)
    source_manager_max_pending_sources_per_session: int = Field(default=20, gt=0)
    source_manager_allowed_file_types: str = "pdf,html,htm,txt,docx"
    source_manager_staging_dir: Path = Path("storage/source_manager/staging")
    source_manager_artifact_dir: Path = Path("storage/source_manager/artifacts")
    source_manager_test_index_dir: Path = Path("storage/indexes/source_manager_test")
    source_manager_production_index_dir: Path = Path("storage/indexes/zoning_documents")
    source_manager_enable_malware_scan: bool = False
    source_manager_enable_duplicate_detection: bool = True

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
        legacy_names = ("OPENAI_KEY", "OPENAI_API_TOKEN", "OPENAI_SECRET_KEY")
        legacy_present = [name for name in legacy_names if os.environ.get(name)]
        if legacy_present and not os.environ.get("OPENAI_API_KEY"):
            import warnings
            warnings.warn(
                f"{', '.join(legacy_present)} is deprecated; configure OPENAI_API_KEY instead. "
                "Legacy values are not loaded automatically.",
                DeprecationWarning,
                stacklevel=2,
            )
        return cls(
            openai_api_key=SecretStr(os.environ["OPENAI_API_KEY"]) if os.environ.get("OPENAI_API_KEY") else None,
            openai_project_id=os.environ.get("OPENAI_PROJECT_ID") or None,
            openai_organization_id=os.environ.get("OPENAI_ORGANIZATION_ID") or None,
            openai_primary_model=os.environ.get("OPENAI_PRIMARY_MODEL") or os.environ.get("OPENAI_ZONING_MODEL") or "gpt-5-mini",
            openai_fallback_model=os.environ.get("OPENAI_FALLBACK_MODEL") or None,
            openai_timeout_seconds=int(os.environ.get("OPENAI_TIMEOUT_SECONDS", "30")),
            openai_max_retries=int(os.environ.get("OPENAI_MAX_RETRIES", "2")),
            openai_enabled=_bool("OPENAI_ENABLED", True),
            openai_required_for_source_processing=_bool("OPENAI_REQUIRED_FOR_SOURCE_PROCESSING", False),
            source_manager_enabled=_bool("SOURCE_MANAGER_ENABLED", True),
            source_manager_public_upload_enabled=_bool("SOURCE_MANAGER_PUBLIC_UPLOAD_ENABLED", True),
            source_manager_require_auth_for_upload=_bool("SOURCE_MANAGER_REQUIRE_AUTH_FOR_UPLOAD", False),
            source_manager_require_admin_for_upload=_bool("SOURCE_MANAGER_REQUIRE_ADMIN_FOR_UPLOAD", False),
            source_manager_require_review=_bool("SOURCE_MANAGER_REQUIRE_REVIEW", False),
            source_manager_auto_process=_bool("SOURCE_MANAGER_AUTO_PROCESS", True),
            source_manager_auto_test=_bool("SOURCE_MANAGER_AUTO_TEST", True),
            source_manager_auto_activate_on_pass=_bool("SOURCE_MANAGER_AUTO_ACTIVATE_ON_PASS", True),
            source_manager_allow_incomplete_metadata=_bool("SOURCE_MANAGER_ALLOW_INCOMPLETE_METADATA", True),
            source_manager_allow_unclassified_draft=_bool("SOURCE_MANAGER_ALLOW_UNCLASSIFIED_DRAFT", True),
            source_manager_provisional_activation=_bool("SOURCE_MANAGER_PROVISIONAL_ACTIVATION", True),
            source_manager_runtime_auto_refresh=_bool("SOURCE_MANAGER_RUNTIME_AUTO_REFRESH", True),
            source_manager_max_file_size_mb=int(os.environ.get("NUIC_MAX_UPLOAD_MB", os.environ.get("SOURCE_MANAGER_MAX_FILE_SIZE_MB", "50"))),
            source_manager_max_uploads_per_session_per_hour=int(os.environ.get("SOURCE_MANAGER_MAX_UPLOADS_PER_SESSION_PER_HOUR", "10")),
            source_manager_max_uploads_per_ip_per_hour=int(os.environ.get("SOURCE_MANAGER_MAX_UPLOADS_PER_IP_PER_HOUR", "30")),
            source_manager_max_uploads_global_per_hour=int(os.environ.get("NUIC_PUBLIC_SOURCE_GLOBAL_HOURLY_LIMIT", "100")),
            source_manager_max_uploads_global_per_day=int(os.environ.get("NUIC_PUBLIC_SOURCE_GLOBAL_DAILY_LIMIT", "500")),
            source_manager_max_pending_sources_per_session=int(os.environ.get("SOURCE_MANAGER_MAX_PENDING_SOURCES_PER_SESSION", "20")),
            source_manager_allowed_file_types=os.environ.get("SOURCE_MANAGER_ALLOWED_FILE_TYPES", "pdf,html,htm,txt,docx"),
            source_manager_staging_dir=Path(os.environ.get("SOURCE_MANAGER_STAGING_DIR", "storage/source_manager/staging")),
            source_manager_artifact_dir=Path(os.environ.get("SOURCE_MANAGER_ARTIFACT_DIR", "storage/source_manager/artifacts")),
            source_manager_test_index_dir=Path(os.environ.get("SOURCE_MANAGER_TEST_INDEX_DIR", "storage/indexes/source_manager_test")),
            source_manager_production_index_dir=Path(os.environ.get("SOURCE_MANAGER_PRODUCTION_INDEX_DIR", "storage/indexes/zoning_documents")),
            source_manager_enable_malware_scan=_bool("SOURCE_MANAGER_ENABLE_MALWARE_SCAN", False),
            source_manager_enable_duplicate_detection=_bool("SOURCE_MANAGER_ENABLE_DUPLICATE_DETECTION", True),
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
