from __future__ import annotations

import argparse

from src.document_resolver import load_registry
from src.pdf_ingestion import ingest_document
from src.html_ingestion import ingest_municode_document
from src.section_chunker import (
    chunk_extracted_document,
)
from src.zoning_retrieval import rebuild_index


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Download, extract, chunk, and index "
            "official zoning documents."
        )
    )

    parser.add_argument(
        "document_ids",
        nargs="*",
        help=(
            "Registry document IDs. "
            "When omitted, all active PDF documents "
            "with an available source are ingested."
        ),
    )

    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Download PDFs again, even if local files exist.",
    )

    args = parser.parse_args()

    registry = load_registry()
    documents = registry["documents"]

    # ---------------------------------------------------------
    # Select documents
    # ---------------------------------------------------------
    if args.document_ids:
        selected_ids = args.document_ids
    else:
        selected_ids = [
            document_id
            for document_id, document in documents.items()
            if document.get("status") == "active"
            and document.get(
                "ingestion_type",
                "pdf",
            )
            == "pdf"
            and (
                document.get("download_url")
                or document.get("portal_dataset_id")
                or document.get("local_path")
            )
        ]

    if not selected_ids:
        raise RuntimeError(
            "No documents were selected for ingestion."
        )

    ingested_count = 0
    skipped_count = 0

    # ---------------------------------------------------------
    # Download, extract, and chunk each selected document
    # ---------------------------------------------------------
    for document_id in selected_ids:
        if document_id not in documents:
            raise KeyError(
                f"Unknown document_id: {document_id}"
            )

        document = dict(
            documents[document_id]
        )

        print("=" * 72)
        print(f"INGESTING: {document_id}")
        print("=" * 72)

        ingestion_type = document.get(
            "ingestion_type",
            "pdf",
        )

        if ingestion_type == "html":
            extracted_path, chunks_path, chunks = ingest_municode_document(
                document_id=document_id,
                document=document,
            )
            ingested_count += 1
            print(f"Source format: municode_html")
            print(f"Extracted file: {extracted_path}")
            print(f"Chunks file: {chunks_path}")
            print(f"Chunks created: {len(chunks)}")
            print()
            continue

        if ingestion_type != "pdf":
            skipped_count += 1

            print(
                f"SKIPPING: {document_id}"
            )
            print(
                f"Ingestion type '{ingestion_type}' "
                "is not supported by the PDF pipeline."
            )
            print(
                "This source is not text retrievable."
            )
            print()

            continue

        extracted_path = ingest_document(
            document_id=document_id,
            document=document,
            overwrite_pdf=args.overwrite,
        )

        chunks = chunk_extracted_document(
            extracted_path
        )

        ingested_count += 1

        print(
            f"Extracted file: {extracted_path}"
        )
        print(
            f"Chunks created: {len(chunks)}"
        )
        print()

    # ---------------------------------------------------------
    # Rebuild the index from all existing chunk files
    # ---------------------------------------------------------
    index_path = rebuild_index()

    print("=" * 72)
    print("PHASE 6 INGESTION COMPLETE")
    print("=" * 72)
    print(
        f"PDF documents ingested: {ingested_count}"
    )
    print(
        f"Non-PDF documents skipped: {skipped_count}"
    )
    print(
        f"Index: {index_path}"
    )
    print("=" * 72)


if __name__ == "__main__":
    main()
