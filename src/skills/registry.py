from __future__ import annotations
from threading import RLock
from src.skills.models import RuntimeSkill

class SkillRegistryError(ValueError): pass

class RuntimeSkillRegistry:
    def __init__(self):
        self._skills: dict[str, RuntimeSkill] = {}
        self._lock = RLock()

    def reset(self):
        with self._lock: self._skills.clear()

    def register(self, skill: RuntimeSkill):
        with self._lock:
            if skill.name in self._skills: raise SkillRegistryError("SKILL_DUPLICATE_NAME")
            self._skills[skill.name] = skill

    def get(self, name: str) -> RuntimeSkill:
        with self._lock:
            if name not in self._skills: raise SkillRegistryError("SKILL_NOT_FOUND")
            return self._skills[name]

    def list(self) -> list[RuntimeSkill]:
        with self._lock: return [self._skills[name] for name in sorted(self._skills)]

    def detect_cycles(self):
        visiting, visited = set(), set()
        def visit(name):
            if name in visiting: raise SkillRegistryError("SKILL_DEPENDENCY_CYCLE")
            if name in visited: return
            visiting.add(name)
            for dependency in self.get(name).metadata.depends_on: visit(dependency)
            visiting.remove(name); visited.add(name)
        for name in sorted(self._skills): visit(name)

    def validate(self):
        for skill in self.list():
            for dependency in skill.metadata.depends_on:
                if dependency not in self._skills: raise SkillRegistryError("SKILL_DEPENDENCY_MISSING")
        self.detect_cycles()
        return True

    def resolve_dependencies(self, name: str) -> list[str]:
        self.validate(); result=[]
        def add(item):
            skill=self.get(item)
            if skill.metadata.status != "active": raise SkillRegistryError("SKILL_DISABLED")
            for dependency in skill.metadata.depends_on: add(dependency)
            if item not in result: result.append(item)
        add(name); return result

    def health(self) -> dict:
        try: self.validate(); status="healthy"; error=None
        except SkillRegistryError as exc: status="invalid"; error=str(exc)
        return {"status": status, "skill_count": len(self._skills), "active_count": sum(s.metadata.status=="active" for s in self._skills.values()), "error_code": error}
