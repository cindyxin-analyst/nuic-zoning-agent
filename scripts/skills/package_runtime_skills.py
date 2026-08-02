from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.skills.packaging import package_runtime_skills

def main() -> int:
    archives=package_runtime_skills("skills","dist/skills")
    for path in archives: print(path)
    return 0

if __name__=="__main__": raise SystemExit(main())
