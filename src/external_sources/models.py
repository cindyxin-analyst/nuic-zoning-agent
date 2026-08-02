from __future__ import annotations

from datetime import date
from enum import Enum
from string import Formatter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


class ExternalSourceAccessType(str, Enum):
    PUBLIC = "public"
    LOGIN_REQUIRED = "login_required"
    MIXED = "mixed"


class ExternalSourceAutomationStatus(str, Enum):
    LINK_ONLY = "link_only"
    PARAMETERIZED_LINK = "parameterized_link"
    DISABLED = "disabled"


class ExternalSourceCategory(str, Enum):
    FORECLOSURE = "foreclosure"
    PUBLIC_RECORDS = "public_records"
    DEEDS = "deeds"
    TAX = "tax"
    PARCEL = "parcel"
    PERMITS = "permits"
    ZONING = "zoning"
    SALES = "sales"
    RENTALS = "rentals"
    CODE = "code"
    COST_RESEARCH = "cost_research"
    OTHER = "other"


class ExternalSourceType(str, Enum):
    OFFICIAL_GOVERNMENT = "official_government"
    PUBLIC_RECORDS_VENDOR = "public_records_vendor"
    COMMERCIAL_PLATFORM = "commercial_platform"
    INDUSTRY_PLATFORM = "industry_platform"


class ExternalSourceAuthority(str, Enum):
    OFFICIAL_RESEARCH_SOURCE = "official_research_source"
    THIRD_PARTY_RESEARCH_ONLY = "third_party_research_only"


class ExternalSourceLifecycle(str, Enum):
    ENABLED = "enabled"
    DISABLED = "disabled"
    DEPRECATED = "deprecated"


class KnowledgeStorageMode(str, Enum):
    BUNDLED_LOCAL_FILE = "bundled_local_file"
    REMOTE_OFFICIAL_URL = "remote_official_url"
    OBJECT_STORAGE = "object_storage"
    PREEXTRACTED_ARTIFACT = "preextracted_artifact"


class RegisteredKnowledgeSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1, pattern=r"^[a-z0-9_]+$")
    document_id: str = Field(min_length=1, pattern=r"^[a-z0-9_]+$")
    title: str
    publisher: str
    jurisdiction: str
    source_type: str
    authority_level: str
    enabled: bool = True
    required_for_startup: bool = True
    storage_mode: KnowledgeStorageMode
    local_path: str | None = None
    remote_url_env: str | None = None
    object_key: str | None = None
    allowed_domains: tuple[str, ...] = ()
    expected_content_types: tuple[str, ...] = ("application/pdf",)
    maximum_file_size_mb: int = Field(default=25, gt=0)
    update_frequency: str = "manual"
    valid_as_of: date | None = None
    topics: tuple[str, ...] = ()

    @model_validator(mode="after")
    def storage_contract(self) -> "RegisteredKnowledgeSource":
        if self.storage_mode is KnowledgeStorageMode.BUNDLED_LOCAL_FILE and not self.local_path:
            raise ValueError("bundled_local_file requires local_path")
        if self.storage_mode is KnowledgeStorageMode.REMOTE_OFFICIAL_URL:
            if not self.remote_url_env or not self.allowed_domains:
                raise ValueError("remote_official_url requires remote_url_env and allowed_domains")
        if self.storage_mode is KnowledgeStorageMode.OBJECT_STORAGE and not self.object_key:
            raise ValueError("object_storage requires object_key")
        return self


class RegisteredAgencySource(BaseModel):
    """Configuration-only Phase 26 source; endpoints stay server-side."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    source_name: str
    agency: str
    jurisdiction: str
    source_type: str
    authority_level: str
    base_url: HttpUrl | None = Field(default=None, exclude=True)
    api_url: HttpUrl | None = Field(default=None, exclude=True)
    document_ids: tuple[str, ...] = ()
    enabled: bool = True
    required_for_startup: bool = False
    allowed_domains: tuple[str, ...] = ()
    retrieval_method: str = "registered_source_only"
    update_frequency: str = "agency_managed"
    valid_as_of: date | None = None
    topics: tuple[str, ...] = ()


class RegisteredFinancialSource(BaseModel):
    """Configured market/cost source; URLs and credential names stay server-side."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    source_name: str
    source_type: str
    authority_level: str
    jurisdiction: str
    api_url: HttpUrl | None = Field(default=None, exclude=True)
    allowed_domains: tuple[str, ...] = ()
    enabled: bool = True
    required_for_startup: bool = False
    credential_env: str | None = Field(default=None, exclude=True)
    auth_mode: Literal[
        "none", "query_parameter", "bearer_header", "api_key_header",
        "basic", "provider_specific",
    ] = "none"
    update_frequency: str = "annual"
    valid_as_of: date | None = None
    supported_geographies: tuple[str, ...] = ()
    supported_metrics: tuple[str, ...] = ()
    rate_limit_notes: str | None = None


class RegisteredElevationSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    source_name: str
    source_type: str
    authority_level: str
    enabled: bool = False
    required_for_startup: bool = False
    api_url: HttpUrl | None = Field(default=None, exclude=True)
    allowed_domains: tuple[str,...] = ()
    native_crs: str | None = None
    supported_resolution: str | None = None
    supported_operations: tuple[str,...] = ()
    credential_env: str | None = Field(default=None, exclude=True)
    update_frequency: str = "provider_managed"
    valid_as_of: date | None = None


class RegisteredGISSource(BaseModel):
    """Configuration-only official GIS layer; URLs never enter public findings."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    source_name: str
    source_type: str = "official_gis"
    authority_level: str = "official_dataset"
    jurisdiction: str
    api_url: str
    layer_id: int = Field(ge=0)
    enabled: bool = True
    required_for_startup: bool = False
    allowed_domains: tuple[str, ...]
    geometry_type: str
    native_crs: str
    query_crs: str = "EPSG:4326"
    supported_operations: tuple[str, ...] = ("geometry", "metadata")
    update_frequency: str = "agency_managed"
    valid_as_of: date | None = None
    timeout_override: float | None = Field(default=None, gt=0)
    maximum_record_count: int = Field(default=2000, gt=0)
    pagination_required: bool = True
    layer_name: str
    agency: str


class RegisteredPlanningSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: str = Field(pattern=r"^[a-z0-9_]+$")
    source_name: str
    source_type: str
    authority_level: str
    jurisdiction: str = "Jersey City, New Jersey"
    storage_mode: str = "remote_official_url"
    base_url: str
    api_url: str | None = None
    allowed_domains: tuple[str, ...]
    document_discovery_method: str
    pagination_method: str
    date_filter_support: bool = True
    case_number_field: str = "case_number"
    address_field: str = "address"
    block_field: str = "block"
    lot_field: str = "lot"
    board_field: str = "board"
    document_link_field: str = "documents"
    enabled: bool = True
    required_for_startup: bool = False
    update_frequency: str = "agency_managed"
    valid_as_of: date | None = None
    board_type: str | None = None


SUPPORTED_PROPERTY_PARAMETERS = frozenset({
    "address", "normalized_address", "block", "lot", "latitude", "longitude",
    "coordinates", "municipality", "state", "zip_code",
})


class ExternalDataSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_id: str = Field(min_length=1, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    category: ExternalSourceCategory
    source_type: ExternalSourceType = ExternalSourceType.COMMERCIAL_PLATFORM
    authority_level: ExternalSourceAuthority = (
        ExternalSourceAuthority.THIRD_PARTY_RESEARCH_ONLY
    )
    access_type: ExternalSourceAccessType
    requires_login: bool = False
    account_may_be_required: bool = False
    api_available: bool | None = None
    supported_parameters: list[str] = Field(default_factory=list)
    base_url: HttpUrl
    canonical_url: HttpUrl | None = None
    allowed_hostnames: tuple[str, ...] = ()
    url_template: str | None = None
    automation_status: ExternalSourceAutomationStatus = (
        ExternalSourceAutomationStatus.LINK_ONLY
    )
    display_order: int = 100
    enabled: bool = True
    lifecycle: ExternalSourceLifecycle = ExternalSourceLifecycle.ENABLED
    official_or_primary_source: bool = False
    jurisdictions: tuple[str, ...] = ("Jersey City, NJ", "Hudson County, NJ")
    last_verified_on: date | None = None
    review_interval_days: int | None = Field(default=180, gt=0)
    review_owner: str | None = "NUIC data governance"
    review_notes: str | None = None
    deprecation_reason: str | None = None
    notes: str | None = None

    @field_validator("base_url")
    @classmethod
    def https_only(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme != "https":
            raise ValueError("External source URLs must use HTTPS.")
        return value

    @field_validator("supported_parameters")
    @classmethod
    def supported_parameter_allowlist(cls, values: list[str]) -> list[str]:
        unknown = set(values) - SUPPORTED_PROPERTY_PARAMETERS
        if unknown:
            raise ValueError(f"Unsupported property parameters: {sorted(unknown)}")
        if len(values) != len(set(values)):
            raise ValueError("supported_parameters must be unique.")
        return values

    @model_validator(mode="after")
    def automation_contract(self) -> "ExternalDataSource":
        if self.canonical_url is None:
            object.__setattr__(self, "canonical_url", self.base_url)
        if not self.allowed_hostnames:
            object.__setattr__(self, "allowed_hostnames", (self.base_url.host,))
        if self.automation_status is ExternalSourceAutomationStatus.LINK_ONLY:
            if self.url_template is not None or self.supported_parameters:
                raise ValueError("link_only sources cannot configure property parameters.")
        if self.automation_status is ExternalSourceAutomationStatus.PARAMETERIZED_LINK:
            if not self.url_template:
                raise ValueError("parameterized_link requires url_template.")
            placeholders = {
                field_name
                for _, field_name, _, _ in Formatter().parse(self.url_template)
                if field_name
            }
            if not placeholders or not placeholders <= set(self.supported_parameters):
                raise ValueError("Template placeholders must be supported parameters.")
        return self

    def lifecycle_status(self, *, as_of: date | None = None) -> str:
        lifecycle = (
            self.lifecycle.value
            if isinstance(self.lifecycle, ExternalSourceLifecycle)
            else str(self.lifecycle)
        )
        if not self.enabled or lifecycle == ExternalSourceLifecycle.DISABLED.value:
            return "disabled"
        if lifecycle == ExternalSourceLifecycle.DEPRECATED.value:
            return "deprecated"
        today = as_of or date.today()
        if (
            self.last_verified_on is not None
            and self.review_interval_days is not None
            and (today - self.last_verified_on).days > self.review_interval_days
        ):
            return "review_required"
        return "enabled"


class ExternalSourcePropertyContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    address: str | None = None
    normalized_address: str | None = None
    block: str | None = None
    lot: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    municipality: str | None = None
    state: str | None = None
    zip_code: str | None = None

    @property
    def coordinates(self) -> str | None:
        if self.latitude is None or self.longitude is None:
            return None
        return f"{self.latitude},{self.longitude}"
