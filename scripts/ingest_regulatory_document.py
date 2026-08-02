from __future__ import annotations

import argparse

from src.knowledge_runtime import ingest_regulatory_document


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("document_id")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    result = ingest_regulatory_document(args.document_id, force=args.force)
    print(result["message"])


if __name__ == "__main__":
    main()
