from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pymupdf
import requests


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXTRACTED_DIR = PROJECT_ROOT / "storage" / "extracted"


class PdfIngestionError(Exception):
    """Base exception for PDF ingestion errors."""


class PdfDownloadError(PdfIngestionError):
    """Raised when an official PDF cannot be downloaded."""


class PdfExtractionError(PdfIngestionError):
    """Raised when PDF text extraction fails."""


def resolve_project_path(path_value: str | Path) -> Path:
    path = Path(path_value)

    if path.is_absolute():
        return path

    return PROJECT_ROOT / path


def calculate_sha256(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)

    return digest.hexdigest()


def download_official_pdf(
    document_id: str,
    document: dict[str, Any],
    overwrite: bool = False,
) -> Path:
    """
    Download a PDF from the registry's direct download URL.

    The function refuses HTML pages or non-PDF responses.
    """
    local_path_value = document.get("local_path")

    if not local_path_value:
        raise PdfDownloadError(
            f"Document '{document_id}' has no local_path."
        )

    local_path = resolve_project_path(local_path_value)

    if local_path.exists() and not overwrite:
        return local_path

    download_url = resolve_download_url(
    document_id=document_id,
    document=document,
)

    response = requests.get(
        download_url,
        timeout=60,
        headers={
            "User-Agent": (
                "NUIC-Zoning-Agent/1.0 "
                "(official zoning document ingestion)"
            )
        },
    )

    if response.status_code != 200:
        raise PdfDownloadError(
            f"Failed to download '{document_id}'. "
            f"HTTP status: {response.status_code}"
        )

    content = response.content

    if not content.startswith(b"%PDF"):
        content_type = response.headers.get(
            "Content-Type",
            "unknown",
        )

        raise PdfDownloadError(
            f"URL for '{document_id}' did not return a PDF. "
            f"Content-Type: {content_type}"
        )

    local_path.parent.mkdir(parents=True, exist_ok=True)

    temporary_path = local_path.with_suffix(
        local_path.suffix + ".tmp"
    )

    temporary_path.write_bytes(content)
    temporary_path.replace(local_path)

    return local_path


def _table_to_text(rows: list[list[Any]]) -> str:
    cleaned_rows: list[str] = []

    for row in rows:
        cleaned_cells = [
            str(cell).strip() if cell is not None else ""
            for cell in row
        ]

        cleaned_rows.append(" | ".join(cleaned_cells))

    return "\n".join(cleaned_rows)


def _extract_page_items(
    page: pymupdf.Page,
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    Extract text lines and tables while preserving page position.
    """
    warnings: list[str] = []
    items: list[dict[str, Any]] = []

    page_dict = page.get_text("dict", sort=True)

    for block in page_dict.get("blocks", []):
        if block.get("type") != 0:
            continue

        for line in block.get("lines", []):
            spans = [
                span
                for span in line.get("spans", [])
                if span.get("text", "").strip()
            ]

            if not spans:
                continue

            line_text = " ".join(
                span["text"].strip()
                for span in spans
            )

            font_size = max(
                float(span.get("size", 0))
                for span in spans
            )

            font_names = [
                str(span.get("font", ""))
                for span in spans
            ]

            is_bold = any(
                any(
                    marker in font_name.casefold()
                    for marker in (
                        "bold",
                        "semibold",
                        "demi",
                        "black",
                    )
                )
                for font_name in font_names
            )

            bbox = list(
                line.get(
                    "bbox",
                    block.get("bbox", (0, 0, 0, 0)),
                )
            )

            items.append(
                {
                    "kind": "line",
                    "text": line_text,
                    "font_size": font_size,
                    "font_names": font_names,
                    "is_bold": is_bold,
                    "bbox": bbox,
                }
            )

    # Zoning standards frequently appear in tables.
    if hasattr(page, "find_tables"):
        try:
            table_finder = page.find_tables()

            for table_index, table in enumerate(
                table_finder.tables
            ):
                rows = table.extract()
                table_text = _table_to_text(rows)

                if not table_text.strip():
                    continue

                items.append(
                    {
                        "kind": "table",
                        "text": table_text,
                        "rows": rows,
                        "table_index": table_index,
                        "font_size": 0,
                        "font_names": [],
                        "is_bold": False,
                        "bbox": list(table.bbox),
                    }
                )

        except Exception as exc:
            warnings.append(
                f"Table extraction failed: {exc}"
            )

    items.sort(
        key=lambda item: (
            item.get("bbox", [0, 0, 0, 0])[1],
            item.get("bbox", [0, 0, 0, 0])[0],
        )
    )

    return items, warnings


def extract_pdf(
    document_id: str,
    document: dict[str, Any],
    pdf_path: str | Path | None = None,
    output_path: str | Path | None = None,
) -> Path:
    """
    Extract a PDF into page-aware structured JSON.
    """
    if pdf_path is None:
        local_path_value = document.get("local_path")

        if not local_path_value:
            raise PdfExtractionError(
                f"Document '{document_id}' has no local_path."
            )

        resolved_pdf_path = resolve_project_path(
            local_path_value
        )
    else:
        resolved_pdf_path = resolve_project_path(pdf_path)

    if not resolved_pdf_path.exists():
        raise PdfExtractionError(
            f"PDF does not exist: {resolved_pdf_path}"
        )

    if output_path is None:
        resolved_output_path = (
            EXTRACTED_DIR / f"{document_id}.json"
        )
    else:
        resolved_output_path = resolve_project_path(
            output_path
        )

    try:
        pdf = pymupdf.open(str(resolved_pdf_path))
    except Exception as exc:
        raise PdfExtractionError(
            f"Unable to open PDF '{resolved_pdf_path}': {exc}"
        ) from exc

    pages: list[dict[str, Any]] = []
    extraction_warnings: list[str] = []

    for page_index in range(len(pdf)):
        page = pdf[page_index]

        items, page_warnings = _extract_page_items(page)

        page_text = "\n".join(
            item["text"]
            for item in items
            if item.get("text")
        )

        requires_ocr = len(page_text.strip()) < 40

        if requires_ocr:
            page_warnings.append(
                "Very little text was extracted. "
                "This page may require OCR."
            )

        pages.append(
            {
                "page": page_index + 1,
                "width": float(page.rect.width),
                "height": float(page.rect.height),
                "text": page_text,
                "items": items,
                "requires_ocr": requires_ocr,
                "warnings": page_warnings,
            }
        )

        extraction_warnings.extend(
            f"Page {page_index + 1}: {warning}"
            for warning in page_warnings
        )

    pdf.close()

    output = {
        "document_id": document_id,
        "document_title": document.get(
            "document_title"
        ),
        "document_type": document.get(
            "document_type"
        ),
        "effective_date": document.get(
            "effective_date"
        ),
        "source_type": document.get(
            "source_type",
            "official",
        ),
        "source_page_url": document.get(
            "document_url"
        ),
        "download_url": document.get(
            "download_url"
        ),
        "local_path": str(resolved_pdf_path),
        "pdf_sha256": calculate_sha256(
            resolved_pdf_path
        ),
        "page_count": len(pages),
        "warnings": extraction_warnings,
        "currency": document.get("currency"),
        "classification": document.get("classification"),
        "pages": pages,
    }

    resolved_output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with resolved_output_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2,
        )

    return resolved_output_path


def ingest_document(
    document_id: str,
    document: dict[str, Any],
    overwrite_pdf: bool = False,
) -> Path:
    pdf_path = download_official_pdf(
        document_id=document_id,
        document=document,
        overwrite=overwrite_pdf,
    )

    return extract_pdf(
        document_id=document_id,
        document=document,
        pdf_path=pdf_path,
    )

JERSEY_CITY_PORTAL_ROOT = (
    "https://data.jerseycitynj.gov"
)


class PdfDownloadError(Exception):
    """Raised when an official PDF cannot be downloaded."""


def resolve_download_url(
    document_id: str,
    document: dict[str, Any],
) -> str:
    """
    Resolve the direct PDF URL.

    Resolution order:
    1. Explicit download_url in the registry.
    2. Open Data Portal attachment API.
    """

    explicit_url = document.get("download_url")

    if explicit_url:
        return str(explicit_url)

    dataset_id = document.get(
        "portal_dataset_id"
    )

    if not dataset_id:
        raise PdfDownloadError(
            f"Document '{document_id}' has neither "
            "download_url nor portal_dataset_id."
        )

    attachments_api_url = (
        f"{JERSEY_CITY_PORTAL_ROOT}"
        "/api/explore/v2.1/catalog/datasets/"
        f"{dataset_id}/attachments"
    )

    try:
        response = requests.get(
            attachments_api_url,
            timeout=30,
            headers={
                "User-Agent": (
                    "NUIC-Zoning-Agent/1.0 "
                    "(official document ingestion)"
                )
            },
        )

        response.raise_for_status()

    except requests.RequestException as exc:
        raise PdfDownloadError(
            f"Unable to query attachments for "
            f"'{document_id}': {exc}"
        ) from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise PdfDownloadError(
            f"Attachment API for '{document_id}' "
            "did not return valid JSON."
        ) from exc

    attachments = payload.get(
        "attachments",
        []
    )

    if not attachments:
        raise PdfDownloadError(
            f"No attachments were found for "
            f"dataset '{dataset_id}'."
        )

    expected_name = document.get(
        "attachment_name"
    )

    pdf_candidates: list[
        dict[str, str]
    ] = []

    for attachment in attachments:
        metadata = (
            attachment.get("metas")
            or {}
        )

        title = (
            metadata.get("title")
            or attachment.get("title")
            or ""
        )

        mime_type = (
            metadata.get("mime-type")
            or metadata.get("mimetype")
            or attachment.get("mimetype")
            or ""
        )

        href = (
            attachment.get("href")
            or attachment.get("download_url")
            or ""
        )

        # Some catalog responses may expose an attachment ID
        # instead of a complete href.
        attachment_id = attachment.get(
            "id"
        )

        if not href and attachment_id:
            href = (
                f"{JERSEY_CITY_PORTAL_ROOT}"
                "/api/explore/v2.1/catalog/datasets/"
                f"{dataset_id}/attachments/"
                f"{attachment_id}"
            )

        is_pdf = (
            mime_type.casefold()
            == "application/pdf"
            or title.casefold().endswith(
                ".pdf"
            )
        )

        if is_pdf and href:
            pdf_candidates.append(
                {
                    "title": title,
                    "href": href,
                }
            )

    if not pdf_candidates:
        available_titles = [
            (
                attachment.get("metas")
                or {}
            ).get(
                "title",
                attachment.get(
                    "title",
                    "Unnamed attachment",
                ),
            )
            for attachment in attachments
        ]

        raise PdfDownloadError(
            f"No PDF attachment was found for "
            f"'{document_id}'. "
            f"Available attachments: "
            f"{available_titles}"
        )

    if expected_name:
        expected_normalized = (
            expected_name.strip().casefold()
        )

        for candidate in pdf_candidates:
            candidate_name = (
                candidate["title"]
                .strip()
                .casefold()
            )

            if (
                candidate_name
                == expected_normalized
            ):
                return candidate["href"]

        available_pdf_names = [
            candidate["title"]
            for candidate in pdf_candidates
        ]

        raise PdfDownloadError(
            f"Expected attachment "
            f"'{expected_name}' was not found for "
            f"'{document_id}'. "
            f"Available PDFs: "
            f"{available_pdf_names}"
        )

    if len(pdf_candidates) == 1:
        return pdf_candidates[0]["href"]

    available_pdf_names = [
        candidate["title"]
        for candidate in pdf_candidates
    ]

    raise PdfDownloadError(
        f"Multiple PDF attachments were found for "
        f"'{document_id}'. Add attachment_name to "
        f"the registry. Available PDFs: "
        f"{available_pdf_names}"
    )
