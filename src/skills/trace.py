from __future__ import annotations
import json
import re
from typing import Any
from src.skills.models import SkillExecutionTrace

SECRET = re.compile(r"(?i)(api[_-]?key|token|secret|authorization|credential)")

def public_trace(trace: SkillExecutionTrace) -> dict:
    return {
        "mode": trace.mode, "selected_skills": trace.selected_skills,
        "skill_versions": trace.skill_versions, "routing_basis": trace.routing_basis,
        "result_status": trace.result_status,
        "warning_codes": trace.warning_codes, "error_codes": trace.error_codes,
    }

def trace_json(trace: SkillExecutionTrace) -> str:
    payload=trace.model_dump(mode="json")
    def clean(value: Any):
        if isinstance(value,dict): return {k:("[REDACTED]" if SECRET.search(k) else clean(v)) for k,v in value.items()}
        if isinstance(value,list): return [clean(v) for v in value]
        if isinstance(value,str) and SECRET.search(value): return "[REDACTED]"
        return value
    return json.dumps(clean(payload),sort_keys=True)
