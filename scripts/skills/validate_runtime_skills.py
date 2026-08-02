from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.skills.orchestration import load_runtime_registry

def main() -> int:
    try:
        registry=load_runtime_registry(Path("skills"),strict=True)
        print(f"Runtime Skills valid: {len(registry.list())}")
        for skill in registry.list(): print(f"OK {skill.name} {skill.metadata.version}")
        return 0
    except Exception as exc:
        print(f"Runtime Skills invalid: {exc}")
        return 1

if __name__=="__main__": raise SystemExit(main())
