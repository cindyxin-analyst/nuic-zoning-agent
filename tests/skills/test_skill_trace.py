from src.skills.models import SkillExecutionTrace
from src.skills.trace import public_trace,trace_json

def test_trace_serialization_and_redaction():
    trace=SkillExecutionTrace(mode="shadow",selected_skills=["zoning-feasibility"],skill_versions={"zoning-feasibility":"1.0.0"},routing_basis="height",warning_codes=["token=secret"])
    encoded=trace_json(trace)
    assert trace.run_id and "secret" not in encoded and "[REDACTED]" in encoded
    assert "steps" not in public_trace(trace)
