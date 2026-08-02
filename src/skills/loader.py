from __future__ import annotations
import re
from pathlib import Path
import yaml
from src.skills.models import RuntimeSkill, RuntimeSkillMetadata

NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")

class SkillLoadError(ValueError): pass

class RuntimeSkillLoader:
    def __init__(self, root: str | Path, *, strict: bool = True):
        self.root = Path(root).resolve()
        self.strict = strict

    def _inside(self, path: Path) -> Path:
        resolved = path.resolve()
        if resolved != self.root and self.root not in resolved.parents:
            raise SkillLoadError("SKILL_PATH_TRAVERSAL")
        if path.is_symlink() and self.root not in resolved.parents:
            raise SkillLoadError("SKILL_EXTERNAL_SYMLINK")
        return resolved

    @staticmethod
    def _frontmatter(text: str) -> dict:
        if not text.startswith("---\n"):
            raise SkillLoadError("SKILL_FRONTMATTER_MISSING")
        parts = text.split("---", 2)
        if len(parts) < 3:
            raise SkillLoadError("SKILL_FRONTMATTER_INVALID")
        try:
            data = yaml.safe_load(parts[1])
        except yaml.YAMLError as exc:
            raise SkillLoadError("SKILL_YAML_INVALID") from exc
        if not isinstance(data, dict):
            raise SkillLoadError("SKILL_FRONTMATTER_INVALID")
        return data

    def load(self, directory: str | Path) -> RuntimeSkill:
        path = self._inside(Path(directory) if Path(directory).is_absolute() else self.root / directory)
        files = list(path.glob("SKILL.md"))
        if len(files) != 1:
            raise SkillLoadError("SKILL_MD_REQUIRED_EXACTLY_ONCE")
        try:
            front = self._frontmatter(files[0].read_text(encoding="utf-8"))
            if set(front) - {"name", "description"}:
                raise SkillLoadError("SKILL_FRONTMATTER_FIELDS_INVALID")
            name, description = front.get("name"), front.get("description")
            if not name or not NAME.fullmatch(str(name)):
                raise SkillLoadError("SKILL_NAME_INVALID")
            if not description or not str(description).strip():
                raise SkillLoadError("SKILL_DESCRIPTION_MISSING")
            metadata_path = path / "metadata.yaml"
            if not metadata_path.is_file():
                raise SkillLoadError("SKILL_METADATA_MISSING")
            metadata_data = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
            metadata = RuntimeSkillMetadata.model_validate(metadata_data)
            if metadata.skill_id != name:
                raise SkillLoadError("SKILL_METADATA_NAME_MISMATCH")
            if not VERSION.fullmatch(metadata.version):
                raise SkillLoadError("SKILL_VERSION_INVALID")
            return RuntimeSkill(name=name, description=str(description).strip(), metadata=metadata, root_name=path.name)
        except Exception as exc:
            if self.strict:
                raise
            return RuntimeSkill(
                name=path.name if NAME.fullmatch(path.name) else "invalid-skill",
                description="Invalid skill",
                metadata=RuntimeSkillMetadata(skill_id=path.name if NAME.fullmatch(path.name) else "invalid-skill", version="0.0.0", status="disabled", allow_implicit_invocation=False, implementation_binding="invalid"),
                root_name=path.name, validation_status="invalid", validation_errors=[type(exc).__name__],
            )

    def load_all(self) -> list[RuntimeSkill]:
        if not self.root.is_dir():
            if self.strict: raise SkillLoadError("SKILLS_ROOT_MISSING")
            return []
        return [self.load(item) for item in sorted(self.root.iterdir(), key=lambda p: p.name) if item.is_dir()]
