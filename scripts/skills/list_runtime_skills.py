from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.skills.orchestration import load_runtime_registry

def main() -> int:
    registry=load_runtime_registry()
    print("name\tversion\tstatus\timplicit invocation\tdependencies\tvalidation status")
    for skill in registry.list():
        print(f"{skill.name}\t{skill.metadata.version}\t{skill.metadata.status}\t{skill.metadata.allow_implicit_invocation}\t{','.join(skill.metadata.depends_on) or '-'}\t{skill.validation_status}")
    return 0

if __name__=="__main__": raise SystemExit(main())
