from pathlib import Path
import pytest
from src.skills.loader import RuntimeSkillLoader, SkillLoadError

def test_loads_four_runtime_skills():
    skills=RuntimeSkillLoader("skills").load_all()
    assert {s.name for s in skills}=={"zoning-feasibility","approval-roadmap","development-scenario-analysis","feasibility-report"}

def _skill(tmp_path,front="name: demo-skill\ndescription: Demo",meta=None):
    root=tmp_path/"skills"; path=root/"demo-skill"; path.mkdir(parents=True)
    (path/"SKILL.md").write_text(f"---\n{front}\n---\nBody",encoding="utf-8")
    (path/"metadata.yaml").write_text(meta or "skill_id: demo-skill\nversion: 1.0.0\nstatus: active\nallow_implicit_invocation: true\nimplementation_binding: demo\ndepends_on: []\nrequired_capabilities: []",encoding="utf-8")
    return root,path

@pytest.mark.parametrize("front,code",[
    ("description: Demo","SKILL_NAME_INVALID"),
    ("name: Demo Skill\ndescription: Demo","SKILL_NAME_INVALID"),
    ("name: demo-skill","SKILL_DESCRIPTION_MISSING"),
])
def test_invalid_frontmatter(tmp_path,front,code):
    root,path=_skill(tmp_path,front)
    with pytest.raises(SkillLoadError,match=code): RuntimeSkillLoader(root).load(path)

def test_invalid_version_and_mismatch(tmp_path):
    root,path=_skill(tmp_path,meta="skill_id: other\nversion: latest\nstatus: active\nallow_implicit_invocation: true\nimplementation_binding: demo")
    with pytest.raises(SkillLoadError,match="NAME_MISMATCH"): RuntimeSkillLoader(root).load(path)

def test_missing_skill_md(tmp_path):
    root=tmp_path/"skills"; (root/"empty").mkdir(parents=True)
    with pytest.raises(SkillLoadError,match="SKILL_MD_REQUIRED"): RuntimeSkillLoader(root).load("empty")

def test_path_traversal_rejected(tmp_path):
    root=tmp_path/"skills"; root.mkdir(); outside=tmp_path/"outside"; outside.mkdir()
    with pytest.raises(SkillLoadError,match="PATH_TRAVERSAL"): RuntimeSkillLoader(root).load(outside)

def test_malformed_yaml_strict_and_non_strict(tmp_path):
    root,path=_skill(tmp_path,"name: [")
    with pytest.raises(SkillLoadError): RuntimeSkillLoader(root,strict=True).load(path)
    assert RuntimeSkillLoader(root,strict=False).load(path).validation_status=="invalid"
