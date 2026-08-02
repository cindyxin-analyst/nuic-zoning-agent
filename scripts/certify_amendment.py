from __future__ import annotations

import json
import sys
from pathlib import Path

from src.amendment_certification import certify_registered_amendment
from src.document_resolver import load_registry


OUTPUT_PATH = Path("data/amendment_certifications.json")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.certify_amendment DOCUMENT_ID")
    document_id = sys.argv[1]
    registry = load_registry()
    document = registry["documents"].get(document_id)
    if document is None:
        raise SystemExit(f"unknown document_id: {document_id}")
    certification = certify_registered_amendment(document_id, document)
    existing = {}
    if OUTPUT_PATH.exists():
        existing = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
    existing[document_id] = certification.model_dump(mode="json")
    OUTPUT_PATH.write_text(json.dumps(existing, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(certification.model_dump(mode="json"), indent=2, sort_keys=True))
    print("artifact:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
