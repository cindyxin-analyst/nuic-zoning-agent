from __future__ import annotations

import argparse
from src.document_resolver import load_registry


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("document_id")
    args = parser.parse_args()
    document = load_registry()["documents"][args.document_id]
    for field in (
        "document_title", "legal_instrument_type", "amends_document_id",
        "authorization_resolution_adopted_date",
        "adopted_date", "effective_date", "affected_sections", "affected_zones",
        "incorporated_into_primary", "amendment_relationship_status", "ingestion_status",
    ):
        print(f"{field}: {document.get(field)}")
    print("supersession_ready:", bool(
        document.get("amendment_relationship_status") == "verified"
        and document.get("affected_sections")
        and document.get("effective_date")
    ))


if __name__ == "__main__":
    main()
