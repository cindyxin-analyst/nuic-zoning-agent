from __future__ import annotations
from datetime import datetime, timezone
from time import perf_counter
from src.skills.bindings import SKILL_TOOL_SEQUENCE, SkillBindingError, SkillBindingRegistry
from src.skills.models import SkillExecutionResult, SkillExecutionTrace, SkillTraceStep
from src.skills.registry import RuntimeSkillRegistry, SkillRegistryError

class RuntimeSkillExecutor:
    def __init__(self, registry: RuntimeSkillRegistry, bindings: SkillBindingRegistry): self.registry,self.bindings=registry,bindings

    def execute(self, plan, context: dict, *, mode="active"):
        skills=[step.skill_name for step in plan.steps]
        versions={name:self.registry.get(name).metadata.version for name in skills if name in {s.name for s in self.registry.list()}}
        trace=SkillExecutionTrace(mode=mode,selected_skills=skills,skill_versions=versions,routing_basis=plan.route.routing_basis)
        if plan.blocked_reason:
            trace.result_status="failed"; trace.error_codes.append(plan.blocked_reason)
            trace.finished_at=datetime.now(timezone.utc)
            return SkillExecutionResult(status="failed",error_code=plan.blocked_reason,trace=trace)
        output=dict(context)
        for plan_step in plan.steps:
            try:
                self.registry.resolve_dependencies(plan_step.skill_name)
                for logical in SKILL_TOOL_SEQUENCE[plan_step.skill_name]:
                    started=datetime.now(timezone.utc); clock=perf_counter()
                    try:
                        value=self.bindings.invoke(logical,output)
                        if isinstance(value,dict): output.update(value)
                        else: output[logical]=value
                        status,error="completed",None
                    except SkillBindingError as exc:
                        status,error="failed",str(exc)
                    finished=datetime.now(timezone.utc)
                    trace.steps.append(SkillTraceStep(skill_name=plan_step.skill_name,skill_version=versions[plan_step.skill_name],logical_tool=logical,actual_binding=self.bindings.actual_name(logical) if error!="SKILL_BINDING_MISSING" else "unavailable",started_at=started,finished_at=finished,duration_ms=(perf_counter()-clock)*1000,status=status,error_code=error))
                    if error:
                        trace.error_codes.append(error); trace.result_status="partial" if trace.steps[:-1] else "failed"; trace.finished_at=finished
                        return SkillExecutionResult(status="partial" if trace.steps[:-1] else "failed",outputs=output,error_code=error,trace=trace)
            except SkillRegistryError as exc:
                trace.error_codes.append(str(exc)); trace.result_status="failed"; trace.finished_at=datetime.now(timezone.utc)
                return SkillExecutionResult(status="failed",outputs=output,error_code=str(exc),trace=trace)
        trace.finished_at=datetime.now(timezone.utc); trace.result_status="completed" if mode=="active" else "shadow"
        return SkillExecutionResult(status="completed" if mode=="active" else "shadow",outputs=output,trace=trace)
