from __future__ import annotations

import argparse
import json

from src.external_sources.runtime_audit import audit_external_source_runtime


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit configured external sources safely.")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--source")
    arguments = parser.parse_args()
    records = audit_external_source_runtime(
        live=arguments.live,
        source_id=arguments.source,
    )
    print(json.dumps(
        [record.model_dump(mode="json") for record in records],
        indent=2,
    ))


if __name__ == "__main__":
    main()
