from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pymupdf
import requests
from pydantic import BaseModel, ConfigDict, Field


PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = PROJECT_ROOT / "data" / "zoning_registry.json"
REQUEST_TIMEOUT_SECONDS = 60
MAX_PDF_BYTES = 40 * 1024 * 1024
MAX_PDF_PAGES = 600
MAX_PAGE_TEXT_CHARACTERS = 80_000
MAX_CONTEXT_SNIPPETS = 6

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)?", re.IGNORECASE)
_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for",
    "from", "how", "i", "in", "is", "it", "of", "on", "or", "the", "this",
    "to", "what", "when", "where", "which", "with",
}


class DocumentQAError(RuntimeError):
    """Raised when an applicable document cannot be safely processed."""


class DocumentCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_number: int = Field(ge=1)
    supporting_text: str = Field(min_length=1, max_length=700)


class DocumentAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1)
    citations: list[DocumentCitation]
    insufficient_evidence: bool


def _normalize_key(value: Any) -> str:
    return " ".join(str(value or "").strip().casefold().replace("–", "-").split())


def _load_registry() -> dict[str, Any]:
    from src.runtime_environment import runtime_project_root
    registry_path = runtime_project_root() / "data" / "zoning_registry.json"
    try:
        with registry_path.open("r", encoding="utf-8") as file:
            payload = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise DocumentQAError("The local document registry could not be read.") from exc
    if not isinstance(payload, dict):
        raise DocumentQAError("The local document registry is invalid.")
    return payload


def _document_from_binding(
    registry: dict[str, Any],
    *,
    section: str,
    value: Any,
) -> tuple[str, dict[str, Any]] | None:
    lookup = _normalize_key(value)
    aliases = registry.get("aliases", {}).get(section, {})
    canonical = _normalize_key(aliases.get(lookup, lookup))
    binding = registry.get("bindings", {}).get(section, {}).get(canonical)
    if not isinstance(binding, dict):
        return None
    document_id = binding.get("primary_document_id")
    document = registry.get("documents", {}).get(document_id)
    if not document_id or not isinstance(document, dict):
        return None
    return str(document_id), document


def _dataset_slug(url: str) -> str | None:
    match = re.search(r"/(?:dataset|assets)/([^/?#]+)/?", url)
    return match.group(1) if match else None


def _resolve_dataset_pdf(
    dataset_slug: str,
    *,
    session: Any = requests,
) -> tuple[str, str]:
    metadata_url = (
        "https://data.jerseycitynj.gov/api/explore/v2.1/catalog/datasets/"
        f"{dataset_slug}"
    )
    try:
        response = session.get(metadata_url, timeout=REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise DocumentQAError("The official document metadata could not be retrieved.") from exc
    attachments = payload.get("attachments", []) if isinstance(payload, dict) else []
    pdfs = [
        item
        for item in attachments
        if isinstance(item, dict)
        and (
            str(item.get("mimetype", "")).casefold() == "application/pdf"
            or str(item.get("title", "")).casefold().endswith(".pdf")
        )
        and isinstance(item.get("url"), str)
    ]
    if not pdfs:
        raise DocumentQAError("The official dataset does not currently expose a PDF attachment.")
    selected = pdfs[-1]
    return str(selected.get("title") or "Official regulation PDF"), str(selected["url"])


def resolve_applicable_document(
    zoning_context: dict[str, Any],
    *,
    session: Any = requests,
) -> dict[str, Any]:
    """Resolve the governing GIS context to a verified in-memory PDF source."""
    registry = _load_registry()
    plan = zoning_context.get("redevelopment_plan", {})
    base = zoning_context.get("base_zoning", {})
    binding = None
    if plan.get("plan"):
        binding = _document_from_binding(
            registry, section="redevelopment_plans", value=plan["plan"]
        )
    if binding is None and base.get("zone"):
        binding = _document_from_binding(
            registry, section="base_zones", value=base["zone"]
        )

    source_url = plan.get("link") or base.get("link")
    document_id = None
    document: dict[str, Any] = {}
    if binding is not None:
        document_id, document = binding
        source_url = document.get("document_url") or source_url

    pdf_url = document.get("download_url")
    title = document.get("document_title")
    if isinstance(pdf_url, str) and pdf_url.startswith("https://"):
        return {
            "available": True,
            "document_id": document_id,
            "title": title or "Official regulation PDF",
            "source_url": source_url,
            "pdf_url": pdf_url,
            "message": None,
        }

    candidate_url = source_url if isinstance(source_url, str) else ""
    if candidate_url.casefold().endswith(".pdf"):
        return {
            "available": True,
            "document_id": document_id,
            "title": title or Path(urlparse(candidate_url).path).name,
            "source_url": source_url,
            "pdf_url": candidate_url,
            "message": None,
        }

    dataset_slug = document.get("portal_dataset_id") or _dataset_slug(candidate_url)
    if dataset_slug:
        attachment_title, attachment_url = _resolve_dataset_pdf(
            str(dataset_slug), session=session
        )
        return {
            "available": True,
            "document_id": document_id,
            "title": title or attachment_title,
            "source_url": source_url,
            "pdf_url": attachment_url,
            "message": None,
        }

    ingestion_type = document.get("ingestion_type")
    message = (
        "The applicable regulation is currently published as an HTML code page, "
        "not a verified PDF. In-memory PDF Q&A is not available for this source yet."
        if ingestion_type == "html" or "municode.com" in candidate_url
        else "No verified PDF document is available for this zoning context yet."
    )
    return {
        "available": False,
        "document_id": document_id,
        "title": title,
        "source_url": source_url,
        "pdf_url": None,
        "message": message,
    }


def download_pdf_in_memory(
    pdf_url: str,
    *,
    session: Any = requests,
) -> bytes:
    """Download a bounded official PDF into memory without writing a local file."""
    try:
        response = session.get(
            pdf_url,
            timeout=REQUEST_TIMEOUT_SECONDS,
            headers={"User-Agent": "NUIC-Zoning-Agent/1.0 (document Q&A demo)"},
            stream=True,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise DocumentQAError("The official PDF could not be downloaded.") from exc
    declared_size = response.headers.get("Content-Length")
    if declared_size:
        try:
            if int(declared_size) > MAX_PDF_BYTES:
                raise DocumentQAError("The PDF is too large for the in-memory demo limit.")
        except ValueError:
            pass
    content = bytearray()
    try:
        for chunk in response.iter_content(chunk_size=64 * 1024):
            if not chunk:
                continue
            content.extend(chunk)
            if len(content) > MAX_PDF_BYTES:
                raise DocumentQAError("The PDF is too large for the in-memory demo limit.")
    finally:
        response.close()
    pdf_bytes = bytes(content)
    if not pdf_bytes.startswith(b"%PDF"):
        raise DocumentQAError("The official link did not return a valid PDF document.")
    return pdf_bytes


def extract_pdf_pages(pdf_bytes: bytes) -> list[dict[str, Any]]:
    """Extract page-aware text directly from PDF bytes."""
    try:
        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    except Exception as exc:
        raise DocumentQAError("The downloaded PDF could not be opened.") from exc
    try:
        if document.page_count > MAX_PDF_PAGES:
            raise DocumentQAError("The PDF exceeds the demo page limit.")
        pages = []
        for index, page in enumerate(document):
            text = page.get_text("text", sort=True)
            normalized = re.sub(r"[ \t]+", " ", text).strip()
            pages.append(
                {
                    "page_number": index + 1,
                    "text": normalized[:MAX_PAGE_TEXT_CHARACTERS],
                }
            )
    finally:
        document.close()
    if not any(page["text"] for page in pages):
        raise DocumentQAError(
            "No searchable text was found. The PDF may be image-only and require OCR."
        )
    return pages


def load_document_from_pdf_url(
    *,
    title: str,
    source_url: str | None,
    pdf_url: str,
    session: Any = requests,
) -> dict[str, Any]:
    """Download and extract one official PDF entirely in memory."""
    pdf_bytes = download_pdf_in_memory(pdf_url, session=session)
    pages = extract_pdf_pages(pdf_bytes)
    return {
        "title": title,
        "source_url": source_url,
        "pdf_url": pdf_url,
        "page_count": len(pages),
        "character_count": sum(len(page["text"]) for page in pages),
        "pages": pages,
    }


def _question_terms(question: str) -> list[str]:
    return list(
        dict.fromkeys(
            token.casefold()
            for token in _TOKEN_PATTERN.findall(question)
            if len(token) > 1 and token.casefold() not in _STOP_WORDS
        )
    )


def retrieve_supporting_snippets(
    pages: list[dict[str, Any]], question: str
) -> list[dict[str, Any]]:
    """Rank bounded page passages using transparent lexical relevance."""
    terms = _question_terms(question)
    if not terms:
        return []
    candidates: list[dict[str, Any]] = []
    for page in pages:
        text = str(page.get("text", ""))
        lowered = text.casefold()
        positions = [lowered.find(term) for term in terms if term in lowered]
        score = sum(lowered.count(term) for term in terms)
        if score <= 0:
            continue
        center = min(position for position in positions if position >= 0)
        start = max(0, center - 240)
        end = min(len(text), center + 950)
        snippet = text[start:end].strip()
        candidates.append(
            {
                "page_number": int(page["page_number"]),
                "text": snippet,
                "score": score,
            }
        )
    candidates.sort(key=lambda item: (-item["score"], item["page_number"]))
    return candidates[:MAX_CONTEXT_SNIPPETS]


def _extractive_answer(snippets: list[dict[str, Any]]) -> dict[str, Any]:
    if not snippets:
        return {
            "answer": "The extracted document text does not contain a clear passage matching this question.",
            "citations": [],
            "insufficient_evidence": True,
            "mode": "extractive",
            "warning": None,
        }
    citations = [
        {"page_number": item["page_number"], "supporting_text": item["text"]}
        for item in snippets[:3]
    ]
    return {
        "answer": (
            "The relevant document passages are shown below. A source-grounded "
            "narrative answer requires an OpenAI API key; no conclusion has been inferred."
        ),
        "citations": citations,
        "insufficient_evidence": False,
        "mode": "extractive",
        "warning": None,
    }


def _citation_is_grounded(citation: DocumentCitation, pages: list[dict[str, Any]]) -> bool:
    page = next(
        (item for item in pages if item["page_number"] == citation.page_number), None
    )
    if page is None:
        return False
    source = re.sub(r"\s+", " ", page["text"]).casefold()
    quote = re.sub(r"\s+", " ", citation.supporting_text).casefold()
    return bool(quote) and quote in source


def answer_document_question(
    document: dict[str, Any],
    question: str,
    *,
    client: Any | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """Answer from retrieved PDF passages and validate every returned citation."""
    cleaned_question = re.sub(r"\s+", " ", question).strip()
    if not cleaned_question:
        raise ValueError("Document question cannot be empty.")
    snippets = retrieve_supporting_snippets(document["pages"], cleaned_question)
    fallback = _extractive_answer(snippets)
    if not snippets:
        return fallback
    resolved_client = client
    if resolved_client is None and os.getenv("OPENAI_API_KEY"):
        try:
            from src.llm.openai_structured_output import create_openai_client

            resolved_client = create_openai_client()
        except Exception as exc:
            fallback["warning"] = f"Narrative answer unavailable: {exc}"
            return fallback
    if resolved_client is None:
        return fallback

    context = "\n\n".join(
        f"<page number=\"{item['page_number']}\">\n{item['text']}\n</page>"
        for item in snippets
    )
    try:
        response = resolved_client.responses.parse(
            model=model or os.getenv("OPENAI_DOCUMENT_QA_MODEL", "gpt-5-mini"),
            input=[
                {
                    "role": "system",
                    "content": (
                        "Answer only from the supplied official-document excerpts. "
                        "Do not use outside knowledge or infer unsupported zoning rules. "
                        "If the excerpts do not answer the question, set insufficient_evidence=true. "
                        "Every citation must quote one short contiguous exact passage and its page."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Question: {cleaned_question}\n\nOfficial excerpts:\n{context}",
                },
            ],
            text_format=DocumentAnswer,
        )
        parsed = response.output_parsed
        if not isinstance(parsed, DocumentAnswer):
            raise DocumentQAError("The document answer was not returned in the required format.")
        if any(not _citation_is_grounded(item, document["pages"]) for item in parsed.citations):
            raise DocumentQAError("The generated citations did not match the extracted PDF text.")
        result = parsed.model_dump(mode="json")
        result.update({"mode": "grounded_llm", "warning": None})
        return result
    except Exception as exc:
        fallback["warning"] = f"Narrative answer unavailable; showing source passages instead. {exc}"
        return fallback
