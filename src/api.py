from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from src.development_analysis_api import router as development_analysis_router
from src.property_question_api import router as property_question_router
from src.knowledge_runtime import enforce_knowledge_startup, verify_knowledge_runtime
from src.external_sources.registry import get_gis_source_registry
from src.external_sources.registry import get_planning_source_registry
from src.external_sources.registry import get_agency_source_registry
from src.external_sources.registry import get_financial_source_registry
from src.external_sources.registry import get_elevation_source_registry
from src.approval_path.integration import analyze_approval_path
from src.financial.scenario import calculate_scenario_financial_feasibility
from src.financial.sensitivity import run_financial_sensitivity
from src.financial.providers import ManualAdminMarketProvider, InternalPlanningCostProvider
from src.schemas.financial import CostAssumptions, FinancialFeasibilityResult, MarketAssumptions
from src.settings import get_settings
from src.conversation.repository import DEFAULT_CONVERSATION_REPOSITORY
from src.conversation.service import (
    create_property_conversation, handle_follow_up, persist_follow_up,
    reset_to_baseline_assumptions, restore_scenario_version,
    undo_last_assumption_change,
)
from src.schemas.conversation import DevelopmentAssumptions
from pydantic import BaseModel, ConfigDict, Field, model_validator
from src.planning_precedents.repository import (
    DEFAULT_PRECEDENT_INDEX, initialize_precedent_index, load_precedent_cases,
)
import os
import sqlite3


class ApprovalPathRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    property_context: dict
    zoning_context: dict = Field(default_factory=dict)
    zoning_rules: dict = Field(default_factory=dict)
    scenario: dict
    procedural_requirements: list[dict] = Field(default_factory=list)
    environmental_constraints: dict | None = None
    building_assumptions: dict = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def reject_unsafe_inputs(cls, payload):
        forbidden = {"url", "source_url", "raw_ordinance_text", "raw_sql", "internal_path", "file_path"}
        def walk(item):
            if isinstance(item, dict):
                if {str(key).casefold() for key in item} & forbidden:
                    raise ValueError("Arbitrary sources, SQL, and internal paths are forbidden.")
                for nested in item.values(): walk(nested)
            elif isinstance(item, list):
                for nested in item: walk(nested)
        walk(payload)
        return payload


class FinancialAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: dict
    market_assumptions: MarketAssumptions
    cost_assumptions: CostAssumptions
    target_yield: str | None = None
    environmental_constraints: dict | None = None
    approval_path: dict | None = None

    @model_validator(mode="before")
    @classmethod
    def safe_payload(cls, payload):
        ApprovalPathRequest.reject_unsafe_inputs(payload)
        return payload


class FinancialSensitivityRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_result: FinancialFeasibilityResult
    cases: list[dict]


class ConversationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    address: str
    session_id: str
    property_context: dict = Field(default_factory=dict)
    zoning_context: dict = Field(default_factory=dict)
    verified_rules: dict = Field(default_factory=dict)
    applicable_document_ids: list[str] = Field(default_factory=list)
    environmental_constraints: dict | None = None
    planning_precedents: list[dict] = Field(default_factory=list)
    assumptions: DevelopmentAssumptions
    scenarios: dict[str, dict] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def safe(cls, payload):
        ApprovalPathRequest.reject_unsafe_inputs(payload); return payload


class ConversationFollowUpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str
    session_id: str
    message_id: str
    current_version_id: str | None = None


class GeometryAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    property_context: dict = Field(default_factory=dict)
    verified_zoning_rules: dict
    parcel_geometry: dict
    source_crs: str = "EPSG:4326"
    street_adjacencies: list[dict] = Field(default_factory=list)
    scenario: dict
    geometry_assumptions: dict = Field(default_factory=dict)
    environmental_constraints: dict | None = None

    @model_validator(mode="before")
    @classmethod
    def safe(cls, payload):
        ApprovalPathRequest.reject_unsafe_inputs(payload)
        if payload.get("source_crs", "EPSG:4326").upper() not in {"EPSG:4326", "EPSG:3424"}:
            raise ValueError("Only EPSG:4326 and EPSG:3424 inputs are accepted.")
        coordinates = (payload.get("parcel_geometry") or {}).get("coordinates", [])
        def count_vertices(value):
            if isinstance(value, (list, tuple)) and value and isinstance(value[0], (int, float)):
                return 1
            return sum(count_vertices(item) for item in value) if isinstance(value, (list, tuple)) else 0
        if count_vertices(coordinates) > get_settings().max_geometry_vertices:
            raise ValueError("MAX_GEOMETRY_VERTICES exceeded.")
        return payload


class TopographyAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    property_id: str | None = None
    parcel_geometry: dict
    source_crs: str = "EPSG:4326"
    sampling_spacing_ft: float | None = Field(default=None, gt=0)

    @model_validator(mode="before")
    @classmethod
    def safe(cls, payload):
        ApprovalPathRequest.reject_unsafe_inputs(payload)
        if payload.get("source_crs", "EPSG:4326").upper() not in {"EPSG:4326", "EPSG:3424"}:
            raise ValueError("Only EPSG:4326 and EPSG:3424 inputs are accepted.")
        return payload


def _enforce_knowledge_runtime_policy(explicit: bool | None) -> bool:
    """Resolve startup enforcement without weakening production defaults."""
    if explicit is not None:
        return explicit
    configured = os.environ.get("NUIC_ENFORCE_KNOWLEDGE_STARTUP")
    if configured is not None:
        normalized = configured.strip().casefold()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False
        raise ValueError(
            "NUIC_ENFORCE_KNOWLEDGE_STARTUP must be true or false."
        )
    environment = os.environ.get("NUIC_ENVIRONMENT", "development").strip().casefold()
    return environment != "test"


def create_app(*, enforce_knowledge_runtime: bool | None = None) -> FastAPI:
    """Create the production ASGI application and register public API routers."""
    if _enforce_knowledge_runtime_policy(enforce_knowledge_runtime):
        enforce_knowledge_startup()
    application = FastAPI(title="NUIC Zoning Agent")
    application.include_router(development_analysis_router)
    application.include_router(property_question_router)

    @application.get("/health")
    def health() -> dict[str, str]:
        knowledge = verify_knowledge_runtime()
        return {"status": "ok" if knowledge["status"] == "healthy" else "degraded"}

    @application.get("/health/knowledge")
    def knowledge_health() -> dict:
        return verify_knowledge_runtime()

    @application.get("/health/openai")
    def openai_health() -> dict:
        from src.openai_runtime import safe_openai_health
        return safe_openai_health()

    @application.get("/health/source-manager")
    def source_manager_health() -> dict:
        from src.source_manager.service import SourceManagerService
        service = SourceManagerService()
        registry = service.repository.load()
        staging = service.repository.path.parent.parent / "storage" / "source_manager" / "staging"
        try:
            staging.mkdir(parents=True, exist_ok=True)
            writable = staging.is_dir() and os.access(staging, os.W_OK)
        except OSError:
            writable = False
        documents = list(registry.get("documents", {}).values())
        return {"staging_writable": writable, "database_ready": True, "draft_creation_ready": writable,
                "processing_worker_ready": True, "production_index_ready": "production_index" in registry.get("source_manager", {}),
                "pending_draft_count": sum(item.get("activation_status") == "Draft" for item in documents),
                "failed_processing_count": sum(item.get("activation_status") == "Failed" for item in documents)}

    @application.get("/health/environmental-sources")
    def environmental_health() -> dict:
        sources = get_gis_source_registry()
        return {
            "registry_status": "available",
            "provider_configuration": "configured",
            "cache_status": "available",
            "source_count": len(sources),
            "enabled_source_count": sum(source.enabled for source in sources),
            "required_for_startup_count": sum(source.required_for_startup for source in sources),
            "connectivity_status": "not_checked_on_public_health_request",
            "last_successful_query_time": None,
            "last_failure_reason_category": None,
        }

    @application.get("/health/planning-precedents")
    def precedent_health() -> dict:
        path = initialize_precedent_index()
        try:
            with sqlite3.connect(path) as connection:
                case_count = connection.execute(
                    "SELECT COUNT(*) FROM planning_precedent_cases"
                ).fetchone()[0]
                validated = connection.execute(
                    "SELECT COUNT(*) FROM planning_precedent_cases WHERE extraction_status='Validated'"
                ).fetchone()[0]
                last_indexed = connection.execute(
                    "SELECT MAX(indexed_at) FROM planning_precedent_cases"
                ).fetchone()[0]
        except sqlite3.Error:
            case_count = validated = 0; last_indexed = None
        return {
            "registry_status": "available",
            "artifact_index_status": "ready",
            "source_count": len(get_planning_source_registry()),
            "case_count": case_count, "validated_case_count": validated,
            "last_indexed_time": last_indexed,
            "last_successful_source_update": None,
            "failure_summary": None,
        }

    @application.get("/health/agency-sources")
    def agency_source_health() -> dict:
        sources = get_agency_source_registry()
        return {
            "registry_status": "available",
            "enabled_provider_count": sum(source.enabled for source in sources),
            "configured_provider_count": len(sources),
            "cache_status": "available",
            "last_successful_public_safe_summary": None,
            "source_unavailable_summary": None,
        }

    @application.get("/health/financial-sources")
    def financial_source_health() -> dict:
        sources = get_financial_source_registry()
        market = ManualAdminMarketProvider().get_assumptions()
        cost = InternalPlanningCostProvider().get_assumptions()
        ready = bool(market.residential_rent_by_unit_type and (
            cost.hard_cost_per_gross_sqft is not None or cost.residential_hard_cost_per_sqft is not None
        ))
        return {
            "registry_status": "available",
            "configured_provider_count": len(sources),
            "enabled_provider_count": sum(source.enabled for source in sources),
            "assumption_set_readiness": "ready" if ready else "not_ready",
            "cache_status": "available",
            "public_safe_failure_summary": None,
            "last_successful_refresh": None,
        }

    @application.get("/health/geometry")
    def geometry_health() -> dict:
        return {
            "status": "ready",
            "calculation_crs": "EPSG:3424",
            "vertex_limit": get_settings().max_geometry_vertices,
            "story_envelope_limit": get_settings().max_story_envelopes,
            "repository": "available",
        }

    @application.get("/health/elevation-sources")
    def elevation_health() -> dict:
        sources = get_elevation_source_registry()
        settings = get_settings()
        return {
            "registry_status": "available",
            "configured_provider_count": len(sources),
            "enabled": settings.topography_enabled,
            "provider": settings.elevation_provider,
            "connectivity_status": "not_checked_on_public_health_request",
            "last_failure_reason_category": None,
        }

    @application.get("/api/v1/runtime-skills")
    def runtime_skills() -> dict:
        from src.skills.orchestration import load_runtime_registry
        try:
            registry = load_runtime_registry()
            return {
                "mode": get_settings().nuic_runtime_skills_mode,
                "status": registry.health()["status"],
                "skills": [
                    {
                        "name": skill.name,
                        "version": skill.metadata.version,
                        "enabled": skill.metadata.status == "active",
                        "status": skill.metadata.status,
                        "dependencies": skill.metadata.depends_on,
                        "validation_status": skill.validation_status,
                    }
                    for skill in registry.list()
                ],
            }
        except Exception:
            return {"mode": get_settings().nuic_runtime_skills_mode, "status": "invalid", "skills": []}

    @application.post("/geometry/analyze")
    def geometry_analyze(request: GeometryAnalyzeRequest) -> dict:
        from src.geometry.service import analyze_geometry
        try:
            record = analyze_geometry(**request.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        return {
            "analysis_id": record["analysis_id"],
            "parcel_geometry_analysis": record["parcel_geometry_analysis"].model_dump(mode="json"),
            "buildable_envelope": record["buildable_envelope"].model_dump(mode="json"),
            "preliminary_massing": record["preliminary_massing"].model_dump(mode="json"),
        }

    @application.get("/geometry/{analysis_id}")
    def geometry_result(analysis_id: str) -> dict:
        from src.geometry.service import DEFAULT_GEOMETRY_REPOSITORY
        record = DEFAULT_GEOMETRY_REPOSITORY.get(analysis_id)
        if not record:
            raise HTTPException(status_code=404, detail="GEOMETRY_ANALYSIS_NOT_FOUND")
        return {
            "analysis_id": analysis_id,
            "parcel_geometry_analysis": record["parcel_geometry_analysis"].model_dump(mode="json"),
            "buildable_envelope": record["buildable_envelope"].model_dump(mode="json"),
            "preliminary_massing": record["preliminary_massing"].model_dump(mode="json"),
        }

    @application.get("/geometry/{analysis_id}/geojson")
    def geometry_geojson(analysis_id: str) -> dict:
        from src.geometry.service import DEFAULT_GEOMETRY_REPOSITORY
        from src.geometry.visualization import envelope_geojson, geojson_size_mb
        record = DEFAULT_GEOMETRY_REPOSITORY.get(analysis_id)
        if not record:
            raise HTTPException(status_code=404, detail="GEOMETRY_ANALYSIS_NOT_FOUND")
        payload = envelope_geojson(record["buildable_envelope"])
        if geojson_size_mb(payload) > get_settings().max_geojson_response_mb:
            raise HTTPException(status_code=413, detail="RESPONSE_LIMIT_EXCEEDED")
        return payload

    @application.get("/geometry/{analysis_id}/scenario/{scenario_id}")
    def geometry_scenario_result(analysis_id: str, scenario_id: str) -> dict:
        result = geometry_result(analysis_id)
        if result["buildable_envelope"]["scenario_id"] != scenario_id:
            raise HTTPException(status_code=404, detail="GEOMETRY_SCENARIO_NOT_FOUND")
        return result

    @application.get("/geometry/{analysis_id}/scenario/{scenario_id}/geojson")
    def geometry_scenario_geojson(analysis_id: str, scenario_id: str) -> dict:
        result = geometry_result(analysis_id)
        if result["buildable_envelope"]["scenario_id"] != scenario_id:
            raise HTTPException(status_code=404, detail="GEOMETRY_SCENARIO_NOT_FOUND")
        return geometry_geojson(analysis_id)

    @application.post("/topography/analyze")
    def topography_analyze(request: TopographyAnalyzeRequest) -> dict:
        settings = get_settings()
        if not settings.topography_enabled:
            raise HTTPException(status_code=503, detail="TOPOGRAPHY_PROVIDER_DISABLED")
        # Providers are administrator-selected; callers cannot supply paths or URLs.
        if settings.elevation_provider != "mock":
            raise HTTPException(status_code=503, detail="ELEVATION_SOURCE_UNAVAILABLE")
        from src.geometry.elevation import MockElevationProvider, sample_parcel_topography
        result = sample_parcel_topography(
            request.parcel_geometry, MockElevationProvider(),
            {"sample_spacing_ft": request.sampling_spacing_ft or settings.default_elevation_sample_spacing_ft},
            source_crs=request.source_crs, property_id=request.property_id,
        )
        return result.model_dump(mode="json")

    @application.post("/financial-feasibility/analyze")
    def financial_analyze(request: FinancialAnalyzeRequest) -> dict:
        from decimal import Decimal
        result = calculate_scenario_financial_feasibility(
            request.scenario, request.market_assumptions, request.cost_assumptions,
            environmental_constraints=request.environmental_constraints,
            approval_path=request.approval_path,
            target_yield=Decimal(request.target_yield) if request.target_yield is not None else None,
        )
        return result.model_dump(mode="json")

    @application.post("/financial-feasibility/sensitivity")
    def financial_sensitivity(request: FinancialSensitivityRequest) -> dict:
        maximum = get_settings().max_sensitivity_cases
        if len(request.cases) > maximum:
            raise HTTPException(status_code=422, detail="Sensitivity case limit exceeded.")
        return {"cases": run_financial_sensitivity(request.base_result, request.cases, max_cases=maximum)}

    def conversation_or_404(conversation_id: str, session_id: str):
        state=DEFAULT_CONVERSATION_REPOSITORY.get(conversation_id,session_id=session_id)
        if state is None: raise HTTPException(status_code=404,detail="CONVERSATION_NOT_FOUND")
        return state

    @application.post("/property-conversations")
    def create_conversation(request: ConversationCreateRequest) -> dict:
        state=create_property_conversation(
            address=request.address,property_context=request.property_context,
            zoning_context=request.zoning_context,verified_rules=request.verified_rules,
            assumptions=request.assumptions,scenarios=request.scenarios,
            environmental_constraints=request.environmental_constraints,
            planning_precedents=request.planning_precedents,
            applicable_document_ids=request.applicable_document_ids,
            session_id=request.session_id,
        )
        return {"conversation_id":state.conversation_id,"analysis_id":state.analysis_id,"current_version_id":state.current_version_id,"baseline_version_id":state.baseline_version_id,"restart_persistence_status":state.restart_persistence_status}

    @application.post("/property-conversations/{conversation_id}/follow-up")
    def conversation_follow_up(conversation_id: str, request: ConversationFollowUpRequest) -> dict:
        state=conversation_or_404(conversation_id,request.session_id)
        if request.current_version_id and request.current_version_id != state.current_version_id:
            raise HTTPException(status_code=409,detail="VERSION_NOT_FOUND")
        from src.conversation.service import PropertyConversationService
        updated,response=PropertyConversationService.handle_follow_up(state,request.message,message_id=request.message_id)
        persist_follow_up(DEFAULT_CONVERSATION_REPOSITORY,updated,response,request.message,request.message_id)
        return response.model_dump(mode="json")

    @application.get("/property-conversations/{conversation_id}")
    def get_conversation(conversation_id: str, session_id: str) -> dict:
        state=conversation_or_404(conversation_id,session_id)
        return state.model_dump(mode="json",exclude={"property_context","zoning_context","verified_rules","environmental_constraints","planning_precedents"})

    @application.get("/property-conversations/{conversation_id}/versions")
    def get_conversation_versions(conversation_id: str, session_id: str) -> dict:
        state=conversation_or_404(conversation_id,session_id)
        return {"current_version_id":state.current_version_id,"baseline_version_id":state.baseline_version_id,"versions":[{"version_id":v.version_id,"version_number":v.version_number,"parent_version_id":v.parent_version_id,"change_summary":v.change_summary,"changed_fields":v.changed_fields,"created_at":v.created_at} for v in state.scenario_versions]}

    @application.post("/property-conversations/{conversation_id}/undo")
    def conversation_undo(conversation_id: str, session_id: str) -> dict:
        state=undo_last_assumption_change(conversation_or_404(conversation_id,session_id)); DEFAULT_CONVERSATION_REPOSITORY.save(state)
        return {"current_version_id":state.current_version_id}

    @application.post("/property-conversations/{conversation_id}/reset")
    def conversation_reset(conversation_id: str, session_id: str) -> dict:
        state=reset_to_baseline_assumptions(conversation_or_404(conversation_id,session_id)); DEFAULT_CONVERSATION_REPOSITORY.save(state)
        return {"current_version_id":state.current_version_id}

    @application.post("/property-conversations/{conversation_id}/restore/{version_id}")
    def conversation_restore(conversation_id: str,version_id: str,session_id: str) -> dict:
        state=conversation_or_404(conversation_id,session_id)
        try: state,version=restore_scenario_version(state,version_id)
        except KeyError: raise HTTPException(status_code=404,detail="VERSION_NOT_FOUND")
        DEFAULT_CONVERSATION_REPOSITORY.save(state); return {"current_version_id":version.version_id}

    @application.post("/approval-path/analyze")
    def approval_path_analyze(request: ApprovalPathRequest) -> dict:
        result = analyze_approval_path(**request.model_dump())
        def public(value):
            if hasattr(value, "model_dump"): return value.model_dump(mode="json")
            if isinstance(value, list): return [public(item) for item in value]
            return value
        return {key: public(value) for key, value in result.items()}

    @application.get("/precedents/search")
    def precedent_search(
        request: Request,
        address: str | None = None, block: str | None = None, lot: str | None = None,
        case_number: str | None = None, board_type: str | None = None,
        zoning_district: str | None = None, redevelopment_plan: str | None = None,
        application_type: str | None = None,
        limit: int = Query(default=10, ge=1, le=50),
    ) -> dict:
        allowed_query_keys = {
            "address", "block", "lot", "case_number", "board_type",
            "zoning_district", "redevelopment_plan", "application_type", "limit",
        }
        if set(request.query_params) - allowed_query_keys:
            raise HTTPException(status_code=422, detail="Unsupported precedent search filter.")
        filters = {
            key: value for key, value in {
                "block": block, "case_number": case_number, "board_type": board_type,
                "zoning_district": zoning_district, "redevelopment_plan": redevelopment_plan,
                "application_type": application_type,
            }.items() if value
        }
        cases = load_precedent_cases(filters=filters)[:limit]
        if address:
            cases = [case for case in cases if address.casefold() in (case.address or "").casefold()]
        if lot:
            cases = [case for case in cases if lot.casefold() in {item.casefold() for item in case.lots}]
        return {"count": len(cases), "cases": [case.model_dump(mode="json") for case in cases]}

    @application.exception_handler(Exception)
    async def safe_server_error(
        _request: Request, _exc: Exception
    ) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "detail": (
                    "The preliminary development analysis could not be completed."
                )
            },
        )

    return application


app = create_app()
