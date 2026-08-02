from __future__ import annotations

import json

from src.knowledge_runtime import verify_knowledge_runtime


def main() -> None:
    result = verify_knowledge_runtime()
    print(json.dumps(result, indent=2))
    if result["status"] == "unavailable":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
