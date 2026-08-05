from __future__ import annotations

import argparse
import json

from src.source_manager.errors import operation_error_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect an administrator-only Source Manager error reference.")
    parser.add_argument("error_reference")
    args = parser.parse_args()
    error_log_path = operation_error_path()
    if not error_log_path.is_file():
        print("Error reference not found.")
        return 1
    for line in error_log_path.read_text(encoding="utf-8").splitlines():
        entry = json.loads(line)
        if entry.get("error_reference") == args.error_reference:
            print(json.dumps(entry, ensure_ascii=False, indent=2))
            return 0
    print("Error reference not found.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
