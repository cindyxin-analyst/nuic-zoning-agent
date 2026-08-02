from __future__ import annotations

import argparse
from src.agent.orchestrator import resolve_property_zoning
from src.document_resolver import resolve_applicable_documents


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("address")
    args = parser.parse_args()
    property_record, zoning = resolve_property_zoning(args.address)
    documents = resolve_applicable_documents(property_record=property_record, zoning_record=zoning)
    print(property_record.model_dump_json(indent=2))
    print(zoning.model_dump_json(indent=2))
    print(documents.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
