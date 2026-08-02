from __future__ import annotations
from typing import Any

class SkillOutputValidationError(ValueError): pass

def validate_zoning_feasibility(output: dict) -> list[str]:
    errors=[]
    scope=set(output.get("applicable_document_ids",[]))
    for claim in output.get("claims",[]):
        if isinstance(claim.get("value"),(int,float)) and not (claim.get("validated_assertion_id") or claim.get("calculation_id")): errors.append("UNSUPPORTED_NUMERIC_CLAIM")
        if claim.get("status")=="verified" and claim.get("input_status")=="unresolved": errors.append("UNRESOLVED_PROMOTED_TO_VERIFIED")
        source=claim.get("source")
        if source:
            if scope and source.get("document_id") not in scope: errors.append("OUT_OF_SCOPE_SOURCE")
            if not source.get("title") or not (source.get("page") or source.get("section")): errors.append("SOURCE_LOCATOR_MISSING")
    return sorted(set(errors))

def validate_approval_roadmap(output: dict) -> list[str]:
    errors=[]
    graph={}
    for item in output.get("approvals",[]):
        if item.get("status")=="required" and not item.get("source"): errors.append("APPROVAL_SOURCE_MISSING")
        if (item.get("duration") or item.get("fee")) and not item.get("official_estimate_source"): errors.append("UNSUPPORTED_APPROVAL_ESTIMATE")
        graph[item.get("id")]=item.get("depends_on",[])
    visiting=set()
    def visit(node):
        if node in visiting: errors.append("APPROVAL_DEPENDENCY_CYCLE"); return
        visiting.add(node)
        for child in graph.get(node,[]): visit(child)
        visiting.remove(node)
    for node in graph: visit(node)
    return sorted(set(errors))

def validate_scenarios(output: dict) -> list[str]:
    scenarios=output.get("scenarios",[])
    if output.get("prerequisites_complete",True) and [s.get("name") for s in scenarios]!=["Conservative","Maximum By-Right","Approval-Dependent Upside"]: return ["INVALID_SCENARIO_SET"]
    errors=[]
    for item in scenarios:
        if item.get("name")=="Maximum By-Right" and item.get("variance_dependencies"): errors.append("BY_RIGHT_VARIANCE_ASSUMPTION")
        if item.get("name")=="Approval-Dependent Upside" and not item.get("dependencies"): errors.append("UPSIDE_DEPENDENCY_MISSING")
        if item.get("numeric_origin") not in {None,"deterministic_calculator"}: errors.append("SCENARIO_NUMERIC_ORIGIN_INVALID")
    return sorted(set(errors))

def validate_report(report: dict, source: dict) -> list[str]:
    errors=[]
    source_numbers=set(_numbers(source)); report_numbers=set(_numbers(report))
    if not report_numbers <= source_numbers: errors.append("REPORT_NEW_NUMERIC_CLAIM")
    critical={str(x) for x in source.get("critical_risks",[])}
    if not critical <= {str(x) for x in report.get("critical_risks",[])}: errors.append("REPORT_DROPPED_CRITICAL_RISK")
    if report.get("supporting_sources_section_count",1)!=1: errors.append("DUPLICATE_SUPPORTING_SOURCES")
    return errors

def _numbers(value: Any):
    if isinstance(value,bool): return []
    if isinstance(value,(int,float)): return [str(value)]
    if isinstance(value,dict): return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value,list): return [n for v in value for n in _numbers(v)]
    return []
