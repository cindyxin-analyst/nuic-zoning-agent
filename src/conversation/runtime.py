import hashlib, json, logging
from enum import Enum


class ConversationFailureCode(str, Enum):
    CONVERSATION_NOT_FOUND="CONVERSATION_NOT_FOUND"
    PROPERTY_STATE_NOT_READY="PROPERTY_STATE_NOT_READY"
    INVALID_ASSUMPTION_FIELD="INVALID_ASSUMPTION_FIELD"
    INVALID_ASSUMPTION_VALUE="INVALID_ASSUMPTION_VALUE"
    AMBIGUOUS_ASSUMPTION_CHANGE="AMBIGUOUS_ASSUMPTION_CHANGE"
    VERIFIED_FACT_EDIT_REJECTED="VERIFIED_FACT_EDIT_REJECTED"
    RECALCULATION_FAILED="RECALCULATION_FAILED"
    VERSION_NOT_FOUND="VERSION_NOT_FOUND"
    VERSION_PROPERTY_MISMATCH="VERSION_PROPERTY_MISMATCH"
    COMPARISON_NOT_ALLOWED="COMPARISON_NOT_ALLOWED"
    DEPENDENCY_GRAPH_ERROR="DEPENDENCY_GRAPH_ERROR"
    PARTIAL_RECALCULATION="PARTIAL_RECALCULATION"
    CALCULATION_NOT_AVAILABLE="CALCULATION_NOT_AVAILABLE"
    STATE_SERIALIZATION_ERROR="STATE_SERIALIZATION_ERROR"


def recalculation_cache_key(*, property_fingerprint, verified_facts_fingerprint, assumption_hash, scenario_id, calculator_version="phase28-v1", financial_calculation_version="phase27-v1", approval_path_version="phase26-v1"):
    payload=[property_fingerprint,verified_facts_fingerprint,assumption_hash,scenario_id,calculator_version,financial_calculation_version,approval_path_version]
    return hashlib.sha256(json.dumps(payload,separators=(",",":")).encode()).hexdigest()


def log_conversation_event(logger: logging.Logger, **fields):
    allowed={"conversation_id","analysis_id","message_id","intent_type","accepted_changes","rejected_changes","dirty_nodes","calculators_run","calculators_skipped","previous_version","new_version","recalculation_status","duration","warnings"}
    logger.info("property_conversation_event",extra={k:v for k,v in fields.items() if k in allowed})
