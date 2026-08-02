from __future__ import annotations

import argparse
from pathlib import Path

from src.external_sources.audit import audit_external_sources
from src.external_sources.registry import get_external_source_registry


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit the approved external-source registry.")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = audit_external_sources(
            get_external_source_registry(), live=args.live
        )
    except Exception as exc:
        print(f"External source registry audit failed: {type(exc).__name__}: {exc}")
        return 2
    rendered = report.model_dump_json(indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report.static_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
