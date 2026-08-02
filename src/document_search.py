from __future__ import annotations

import html
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

from src.schemas.document_search import DocumentPageSearchHit, DocumentSearchResult

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHUNKS_DIRECTORY = PROJECT_ROOT / "storage" / "chunks"
EXTRACTED_DIRECTORY = PROJECT_ROOT / "storage" / "extracted"

_PAGE_ARTIFACTS: dict[str, list[dict[str, Any]]] = {}


def register_document_page_artifact(
    document_id: str, pages_or_sections: Iterable[dict[str, Any]]
) -> None:
    """Register an already-extracted, in-memory document; never ingests or OCRs."""
    _PAGE_ARTIFACTS[document_id] = [dict(page) for page in pages_or_sections]


def resolve_document_pdf_path(document_id: str) -> Path | None:
    """Resolve a registered local PDF internally without exposing its path."""
    extracted_path = EXTRACTED_DIRECTORY / f"{document_id}.json"
    try:
        payload = json.loads(extracted_path.read_text(encoding="utf-8"))
        candidate = Path(str(payload.get("local_path") or ""))
        raw_root = (PROJECT_ROOT / "storage" / "raw_pdfs").resolve()
        resolved = candidate.resolve()
        if resolved.is_file() and resolved.is_relative_to(raw_root):
            return resolved
    except (OSError, ValueError, TypeError):
        return None
    return None


def _query_terms(query: str) -> list[str]:
    quoted = [value.strip() for value in re.findall(r'"([^"]+)"', query) if value.strip()]
    if quoted:
        return list(dict.fromkeys(quoted))
    terms = re.findall(r"[\w]+(?:[-'][\w]+)*", query, flags=re.UNICODE)
    if len(terms) > 1:
        # A plain multi-word UI query is treated as a phrase. This keeps
        # "Zone 1" and similar regulatory terms precise; quoted phrases
        # follow the same path above.
        return [" ".join(terms)]
    return list(dict.fromkeys(term for term in terms if term.strip()))


def _load_pages(document_id: str) -> tuple[list[dict[str, Any]], str | None]:
    if document_id in _PAGE_ARTIFACTS:
        return _PAGE_ARTIFACTS[document_id], None

    extracted_path = EXTRACTED_DIRECTORY / f"{document_id}.json"
    if extracted_path.is_file():
        try:
            payload = json.loads(extracted_path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                pages = payload.get("pages_or_sections") or payload.get("pages") or []
            else:
                pages = payload
            if pages:
                return [dict(page) for page in pages], None
        except (OSError, ValueError, TypeError) as exc:
            return [], f"Extracted page artifact could not be read: {type(exc).__name__}"

    chunk_path = CHUNKS_DIRECTORY / f"{document_id}.jsonl"
    if not chunk_path.is_file():
        return [], None
    try:
        pages: list[dict[str, Any]] = []
        for line in chunk_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            chunk = json.loads(line)
            if chunk.get("document_id") != document_id:
                continue
            pages.append(
                {
                    "page_number": chunk.get("page_start") or chunk.get("page"),
                    "text": chunk.get("text", ""),
                    "chunk_id": chunk.get("chunk_id"),
                }
            )
        return pages, None
    except (OSError, ValueError, TypeError) as exc:
        return [], f"Indexed chunk artifact could not be read: {type(exc).__name__}"


def _occurrences(text: str, term: str) -> list[tuple[int, int]]:
    return [
        match.span()
        for match in re.finditer(re.escape(term), text, flags=re.IGNORECASE)
    ]


def _snippet(text: str, spans: list[tuple[int, int]], radius: int = 100) -> str:
    if not spans:
        return ""
    start = max(0, spans[0][0] - radius)
    end = min(len(text), spans[0][1] + radius)
    prefix = "…" if start else ""
    suffix = "…" if end < len(text) else ""
    return prefix + " ".join(text[start:end].split()) + suffix


def highlight_search_terms(text: str, terms: Iterable[str]) -> str:
    """Return escaped HTML with case-insensitive matches wrapped in mark tags."""
    cleaned = sorted({term for term in terms if term}, key=len, reverse=True)
    if not cleaned:
        return html.escape(text)
    pattern = re.compile("|".join(re.escape(term) for term in cleaned), re.IGNORECASE)
    pieces: list[str] = []
    cursor = 0
    for match in pattern.finditer(text):
        pieces.append(html.escape(text[cursor : match.start()]))
        pieces.append(f"<mark>{html.escape(match.group(0))}</mark>")
        cursor = match.end()
    pieces.append(html.escape(text[cursor:]))
    return "".join(pieces)


def search_within_document(
    document_id: str,
    query: str,
    limit: int = 100,
) -> DocumentSearchResult:
    """Search every extracted page/chunk belonging to exactly one document."""
    cleaned_query = query.strip()
    terms = _query_terms(cleaned_query)
    if not cleaned_query or not terms or limit <= 0:
        return DocumentSearchResult(
            document_id=document_id,
            query=query,
            search_status="Invalid Query",
            warnings=["Enter at least one searchable word or quoted phrase."],
        )

    pages, load_warning = _load_pages(document_id)
    if load_warning:
        return DocumentSearchResult(
            document_id=document_id,
            query=cleaned_query,
            search_status="Document Unavailable",
            warnings=[load_warning],
        )
    if not pages:
        return DocumentSearchResult(
            document_id=document_id,
            query=cleaned_query,
            search_status="Document Not Indexed",
            warnings=["No extracted pages or indexed chunks are available for this document."],
        )

    grouped: dict[int, dict[str, Any]] = defaultdict(
        lambda: {"texts": [], "chunk_ids": [], "spans": [], "matched_terms": []}
    )
    for ordinal, page in enumerate(pages, start=1):
        text = str(page.get("text") or "")
        page_number = int(page.get("page_number") or page.get("page_start") or ordinal)
        local_spans: list[tuple[int, int]] = []
        local_terms: list[str] = []
        for term in terms:
            found = _occurrences(text, term)
            if found:
                local_spans.extend(found)
                local_terms.append(term)
        if not local_spans:
            continue
        record = grouped[page_number]
        offset = sum(len(item) + 1 for item in record["texts"])
        record["texts"].append(text)
        record["spans"].extend((start + offset, end + offset) for start, end in local_spans)
        record["matched_terms"].extend(local_terms)
        if page.get("chunk_id"):
            record["chunk_ids"].append(str(page["chunk_id"]))

    hits: list[DocumentPageSearchHit] = []
    for page_number, record in grouped.items():
        combined_text = "\n".join(record["texts"])
        spans = sorted(record["spans"])
        matched_terms = list(dict.fromkeys(record["matched_terms"]))
        hits.append(
            DocumentPageSearchHit(
                document_id=document_id,
                page_number=page_number,
                match_count=len(spans),
                snippet=_snippet(combined_text, spans),
                matched_terms=matched_terms,
                chunk_ids=list(dict.fromkeys(record["chunk_ids"])),
                relevance_score=float(len(spans)),
            )
        )
    hits.sort(key=lambda hit: (-float(hit.relevance_score or 0), hit.page_number))
    limited_hits = hits[:limit]
    status = "Results Found" if hits else "No Matches"
    warnings = []
    if len(hits) > limit:
        status = "Partial Results"
        warnings.append(f"Results were limited to {limit} matching pages.")
    return DocumentSearchResult(
        document_id=document_id,
        query=cleaned_query,
        total_matches=sum(hit.match_count for hit in hits),
        matched_pages=sorted(hit.page_number for hit in hits),
        page_hits=limited_hits,
        search_status=status,
        warnings=warnings,
    )


def pdf_highlight_rectangles(
    pdf_path: str | Path,
    page_number: int,
    terms: Iterable[str],
) -> tuple[list[tuple[float, float, float, float]], str | None]:
    """Locate PDF coordinates without changing the source PDF."""
    try:
        import fitz  # type: ignore

        with fitz.open(str(pdf_path)) as document:
            page = document.load_page(page_number - 1)
            rectangles = [
                (rect.x0, rect.y0, rect.x1, rect.y1)
                for term in terms
                for rect in page.search_for(term)
            ]
        if not rectangles:
            return [], "Visual PDF highlight unavailable for this page"
        return rectangles, None
    except Exception:
        return [], "Visual PDF highlight unavailable for this page"


def render_highlighted_pdf_page(
    pdf_path: str | Path,
    page_number: int,
    terms: Iterable[str],
) -> tuple[bytes | None, str | None]:
    """Render a temporary highlighted preview; the source PDF is never saved."""
    try:
        import fitz  # type: ignore

        with fitz.open(str(pdf_path)) as document:
            page = document.load_page(page_number - 1)
            rectangles = [
                rect for term in terms for rect in page.search_for(term)
            ]
            if not rectangles:
                return None, "Visual PDF highlight unavailable for this page"
            for rectangle in rectangles:
                annotation = page.add_highlight_annot(rectangle)
                annotation.set_colors(stroke=(1, 0.85, 0))
                annotation.set_opacity(0.35)
                annotation.update()
            return page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False).tobytes("png"), None
    except Exception:
        return None, "Visual PDF highlight unavailable for this page"
