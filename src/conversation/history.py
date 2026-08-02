from __future__ import annotations
import hashlib, json
from uuid import uuid4
from src.schemas.conversation import ScenarioVersion
from src.settings import get_settings


def fingerprint(value):
    if hasattr(value, "model_dump"): value=value.model_dump(mode="json")
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def make_version(state, *, assumptions, parent_version_id, changed_fields, summary, created_by, source_message_id=None):
    return ScenarioVersion(
        version_id=uuid4().hex, version_number=len(state.scenario_versions) + 1,
        parent_version_id=parent_version_id, property_fingerprint=fingerprint(state.property_context),
        verified_facts_fingerprint=fingerprint(state.verified_rules),
        regulatory_fingerprint=fingerprint([state.zoning_context, state.applicable_document_ids]),
        assumption_set_id=assumptions.assumption_set_id, assumption_hash=fingerprint(assumptions),
        assumptions=assumptions, scenario_results=state.current_scenarios,
        financial_results=state.current_financial_results,
        approval_path_results=state.current_approval_paths,
        change_summary=summary, changed_fields=changed_fields,
        created_by=created_by, source_message_id=source_message_id,
    )


def append_version(state, version):
    state.scenario_versions.append(version)
    maximum = get_settings().max_scenario_history_versions
    if len(state.scenario_versions) > maximum:
        baseline = next(v for v in state.scenario_versions if v.version_id == state.baseline_version_id)
        removable = next((v for v in state.scenario_versions if v.version_id != baseline.version_id and v.version_id != state.current_version_id), None)
        if removable:
            state.archived_version_summaries.append({"version_id": removable.version_id, "version_number": removable.version_number, "change_summary": removable.change_summary, "assumption_hash": removable.assumption_hash})
            state.scenario_versions.remove(removable)
    state.current_version_id = version.version_id
    return state


def compare_scenario_versions(first, second):
    if first.property_fingerprint != second.property_fingerprint or first.verified_facts_fingerprint != second.verified_facts_fingerprint:
        return {"status": "Not directly comparable.", "reason": "Property or verified regulatory facts differ."}
    if first.calculation_version != second.calculation_version:
        return {"status": "Not directly comparable.", "reason": "Calculation versions differ."}
    return {"status": "Comparable", "from_version": first.version_id, "to_version": second.version_id, "changed_fields": sorted(set(first.changed_fields + second.changed_fields)), "assumption_changes": {
        key: {"before": first.assumptions.model_dump().get(key), "after": second.assumptions.model_dump().get(key)}
        for key in type(first.assumptions).model_fields if first.assumptions.model_dump().get(key) != second.assumptions.model_dump().get(key)
    }}
