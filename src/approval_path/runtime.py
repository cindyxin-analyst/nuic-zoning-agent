from __future__ import annotations
import hashlib
import json
import logging
from enum import Enum
from typing import Any


class ApprovalFailureCode(str, Enum):
    SOURCE_NOT_CONFIGURED = "SOURCE_NOT_CONFIGURED"
    SOURCE_DISABLED = "SOURCE_DISABLED"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    RULE_NOT_FOUND = "RULE_NOT_FOUND"
    RULE_CONFLICT = "RULE_CONFLICT"
    MISSING_PROJECT_INPUT = "MISSING_PROJECT_INPUT"
    UTILITY_CAPACITY_NOT_VERIFIED = "UTILITY_CAPACITY_NOT_VERIFIED"
    BOARD_ROUTE_NOT_VERIFIED = "BOARD_ROUTE_NOT_VERIFIED"
    CODE_SCREENING_INCOMPLETE = "CODE_SCREENING_INCOMPLETE"
    APPROVAL_PATH_INCOMPLETE = "APPROVAL_PATH_INCOMPLETE"
    DEPENDENCY_CYCLE = "DEPENDENCY_CYCLE"
    PARTIAL_RESULT = "PARTIAL_RESULT"


def _fingerprint(payload: Any) -> str:
    if hasattr(payload, "model_dump"):
        payload = payload.model_dump(mode="json")
    encoded = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def agency_cache_key(*, source_id: str, endpoint: str, topic: str, jurisdiction: str, valid_as_of: str | None, request: Any, schema_version: str = "phase26-v1") -> str:
    return _fingerprint({
        "source_id": source_id, "document_id_or_endpoint": endpoint, "rule_topic": topic,
        "jurisdiction": jurisdiction, "valid_as_of": valid_as_of,
        "request_fingerprint": _fingerprint(request), "schema_version": schema_version,
    })


def analysis_cache_key(*, property_context: Any, scenario: Any, zoning_rule_version: str, environmental_result_version: str, utility_assumption_version: str, building_code_assumption_version: str) -> str:
    return _fingerprint({
        "property": _fingerprint(property_context), "scenario": _fingerprint(scenario),
        "zoning_rule_version": zoning_rule_version,
        "environmental_result_version": environmental_result_version,
        "utility_assumption_version": utility_assumption_version,
        "building_code_assumption_version": building_code_assumption_version,
    })


def log_approval_analysis(logger: logging.Logger, **fields: Any) -> None:
    allowed = {
        "analysis_id", "property_id", "scenario_id", "agency_sources_consulted",
        "procedural_rules_used", "utility_triggers", "code_screening_triggers",
        "approval_steps_generated", "missing_inputs", "partial_failures", "overall_status",
    }
    logger.info("approval_path_analysis", extra={key: value for key, value in fields.items() if key in allowed})
