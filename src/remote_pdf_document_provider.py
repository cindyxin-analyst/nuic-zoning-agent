from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import re
from typing import Any, Callable

import httpx
import pymupdf

from src.official_document_memory_loader import (
    MAX_DOCUMENT_BYTES,
    MAX_PDF_PAGES,
    OfficialDocumentFetchError,
    OfficialDocumentParseError,
    OfficialDocumentTooLargeError,
    UnsupportedOfficialDocumentFormatError,
)
from src.schemas.remote_pdf import ExtractedTable, PdfPage, RemotePdfDocument, TextBlock
from src.remote_document_security import (
    RemoteDocumentLimits,
    validate_pdf_response,
    validate_remote_url,
)


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def _printed_page_label(page: Any) -> str | None:
    try:
        label = _clean(page.get_label())
    except Exception:
        return None
    return label or None


def parse_remote_pdf_bytes(
    *,
    document_id: str,
    title: str,
    official_url: str,
    pdf_bytes: bytes,
    ocr_engine: Callable[[bytes, int], list[tuple[str, tuple[float, float, float, float]]]] | None = None,
) -> RemotePdfDocument:
    """Parse an official PDF byte stream without writing the source PDF to disk."""
    if len(pdf_bytes) > MAX_DOCUMENT_BYTES:
        raise OfficialDocumentTooLargeError("Official document exceeds the in-memory size limit.")
    if not pdf_bytes.startswith(b"%PDF"):
        raise UnsupportedOfficialDocumentFormatError("Response is not a PDF.")
    try:
        source = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise OfficialDocumentParseError("Official PDF is corrupt.") from exc
    try:
        limits = RemoteDocumentLimits()
        if source.needs_pass:
            raise OfficialDocumentParseError("Encrypted official PDFs are unsupported.")
        if source.page_count == 0:
            raise OfficialDocumentParseError("Official PDF contains no pages.")
        if source.page_count > min(MAX_PDF_PAGES, limits.max_pdf_pages):
            raise OfficialDocumentTooLargeError("Official PDF exceeds the page limit.")
        page_character_counts = [
            len("".join(page.get_text("text").split())) for page in source
        ]
        has_text_layer = (
            sum(page_character_counts) / max(len(page_character_counts), 1) >= 40
            and sum(count >= 20 for count in page_character_counts)
            >= max(1, len(page_character_counts) // 3)
        )
        pages: list[PdfPage] = []
        section_path: list[str] = []
        for page_index, page in enumerate(source):
            raw_text = page.get_text("text", sort=True).strip()
            text = raw_text
            headings = [
                line.strip()
                for line in text.splitlines()
                if 2 < len(line.strip()) < 120
                and (line.strip().isupper() or re.match(r"^(?:\d+|[IVX]+)[.)]\s+\S", line.strip()))
            ]
            if headings:
                section_path = [headings[-1]]
            blocks = [
                TextBlock(
                    text=_clean(block[4]),
                    bounding_box=(float(block[0]), float(block[1]), float(block[2]), float(block[3])),
                    block_number=int(block[5]),
                )
                for block in page.get_text("blocks", sort=True)
                if len(block) >= 7 and _clean(block[4])
            ]
            if not has_text_layer and ocr_engine is not None:
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                ocr_blocks = ocr_engine(pixmap.tobytes("png"), page_index)
                blocks = [
                    TextBlock(
                        text=_clean(item_text),
                        bounding_box=tuple(float(value) for value in bbox),
                        block_number=index,
                        extraction_method="ocr",
                    )
                    for index, (item_text, bbox) in enumerate(ocr_blocks)
                    if _clean(item_text)
                ]
                text = "\n".join(block.text for block in blocks)
            tables: list[ExtractedTable] = []
            try:
                found = page.find_tables()
                for table_index, table in enumerate(found.tables):
                    cells = [[_clean(cell) for cell in row] for row in table.extract()]
                    if not cells:
                        continue
                    headers = cells[0]
                    rows = cells[1:]
                    bbox = tuple(float(value) for value in table.bbox)
                    preceding = [block.text for block in blocks if block.bounding_box[3] <= bbox[1]]
                    title_guess = preceding[-1] if preceding else None
                    tables.append(
                        ExtractedTable(
                            page_index=page_index,
                            pdf_page_number=page_index + 1,
                            title=title_guess or f"Table {table_index + 1}",
                            section_path=list(section_path),
                            headers=headers,
                            rows=rows,
                            raw_text="\n".join(" | ".join(row) for row in cells),
                            bounding_box=bbox,
                        )
                    )
            except Exception:
                # Coordinate-aware text blocks remain available for deterministic fallback.
                tables = []
            pages.append(
                PdfPage(
                    page_index=page_index,
                    pdf_page_number=page_index + 1,
                    printed_page_label=_printed_page_label(page),
                    text=text,
                    raw_text=raw_text,
                    normalized_text=" ".join(text.split()),
                    text_blocks=blocks,
                    tables=tables,
                )
            )
    finally:
        source.close()
    return RemotePdfDocument(
        document_id=document_id,
        title=title,
        official_url=official_url,
        retrieved_at=datetime.now(timezone.utc),
        checksum=sha256(pdf_bytes).hexdigest(),
        page_count=len(pages),
        has_text_layer=has_text_layer,
        pages=pages,
    )


class RemotePdfDocumentProvider:
    """Allowlisted callers supply the resolved official URL; bytes never leave memory."""

    def __init__(self, client: httpx.Client | None = None, timeout: float = 60.0) -> None:
        self._client = client
        self._timeout = timeout

    def fetch(self, *, document_id: str, title: str, official_url: str) -> RemotePdfDocument:
        owns_client = self._client is None
        limits = RemoteDocumentLimits()
        if owns_client:
            validate_remote_url(official_url)
        client = self._client or httpx.Client(
            follow_redirects=True,
            max_redirects=limits.max_redirects,
            timeout=min(self._timeout, limits.pdf_parse_timeout_seconds),
        )
        try:
            with client.stream(
                "GET",
                official_url,
                headers={"User-Agent": "NUIC-Zoning-Agent/16"},
            ) as response:
                response.raise_for_status()
                if owns_client:
                    validate_remote_url(str(response.url))
                data = bytearray()
                for piece in response.iter_bytes(64 * 1024):
                    data.extend(piece)
                    if len(data) > min(MAX_DOCUMENT_BYTES, limits.max_bytes):
                        raise OfficialDocumentTooLargeError(
                            "Official document exceeds the in-memory size limit."
                        )
                final_url = str(response.url)
                if owns_client:
                    validate_pdf_response(
                        content_type=response.headers.get("content-type", ""),
                        data=bytes(data),
                        limits=limits,
                    )
        except (httpx.HTTPError, httpx.StreamError) as exc:
            raise OfficialDocumentFetchError("Official PDF request failed.") from exc
        finally:
            if owns_client:
                client.close()
        return parse_remote_pdf_bytes(
            document_id=document_id,
            title=title,
            official_url=final_url,
            pdf_bytes=bytes(data),
        )
