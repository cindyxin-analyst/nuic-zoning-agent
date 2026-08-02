import hashlib, json, logging
from enum import Enum


class FinancialFailureCode(str, Enum):
    MARKET_SOURCE_NOT_CONFIGURED="MARKET_SOURCE_NOT_CONFIGURED"
    MARKET_SOURCE_UNAVAILABLE="MARKET_SOURCE_UNAVAILABLE"
    COST_SOURCE_NOT_CONFIGURED="COST_SOURCE_NOT_CONFIGURED"
    MISSING_RENT_INPUT="MISSING_RENT_INPUT"
    MISSING_COST_INPUT="MISSING_COST_INPUT"
    INVALID_RATE="INVALID_RATE"
    CONFLICTING_COST_BASIS="CONFLICTING_COST_BASIS"
    UNIT_MIX_INCOMPLETE="UNIT_MIX_INCOMPLETE"
    AFFORDABLE_APPLICABILITY_NOT_VERIFIED="AFFORDABLE_APPLICABILITY_NOT_VERIFIED"
    CALCULATION_NOT_POSSIBLE="CALCULATION_NOT_POSSIBLE"
    SCENARIOS_NOT_COMPARABLE="SCENARIOS_NOT_COMPARABLE"
    UNPRICED_RISK="UNPRICED_RISK"
    PARTIAL_RESULT="PARTIAL_RESULT"


def _hash(value):
    if hasattr(value, "model_dump"): value=value.model_dump(mode="json")
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def market_cache_key(source_id, metric, geography, period, unit_type, source_version):
    return _hash([source_id, metric, geography, period, unit_type, source_version])


def financial_cache_key(scenario, market_assumptions, cost_assumptions, affordable_result=None, calculation_version="phase27-v1"):
    return _hash([_hash(scenario), _hash(market_assumptions), _hash(cost_assumptions), _hash(affordable_result), calculation_version])


def log_financial_analysis(logger: logging.Logger, **fields):
    allowed={"analysis_id","scenario_id","market_assumption_set_id","cost_assumption_set_id","calculation_version","calculated_fields","missing_fields","financial_risks","sensitivity_cases","partial_failures","overall_status"}
    logger.info("financial_feasibility_analysis", extra={k:v for k,v in fields.items() if k in allowed})
