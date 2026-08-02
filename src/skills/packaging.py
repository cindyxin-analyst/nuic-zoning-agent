from __future__ import annotations
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from src.skills.loader import RuntimeSkillLoader

EXCLUDED={"__pycache__",".env","tests","src","scripts"}

def package_runtime_skills(root: str|Path, output: str|Path) -> list[Path]:
    root,out=Path(root),Path(output); out.mkdir(parents=True,exist_ok=True)
    skills=RuntimeSkillLoader(root).load_all(); archives=[]
    for skill in skills:
        directory=root/skill.root_name
        target=out/f"{skill.name}-{skill.metadata.version}.zip"
        with ZipFile(target,"w",ZIP_DEFLATED) as bundle:
            for path in sorted(directory.rglob("*")):
                relative=path.relative_to(directory)
                if path.is_file() and not any(part in EXCLUDED for part in relative.parts):
                    bundle.write(path,Path(skill.root_name)/relative)
        archives.append(target)
    return archives
