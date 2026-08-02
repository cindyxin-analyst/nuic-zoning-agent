from __future__ import annotations

import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from typing import Any

import requests

from src.pdf_ingestion import PROJECT_ROOT


EXTRACTED_DIR = PROJECT_ROOT / "storage" / "extracted"
CHUNKS_DIR = PROJECT_ROOT / "storage" / "chunks"


class HtmlIngestionError(Exception):
    """Raised when an official structured HTML source cannot be ingested."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        value = re.sub(r"\s+", " ", data).strip()
        if value:
            self.parts.append(value)


def _plain_text(value: str | None) -> str:
    parser = _TextExtractor()
    parser.feed(html.unescape(value or ""))
    return "\n".join(parser.parts).strip()


def _stable_hash(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def ingest_municode_document(
    document_id: str,
    document: dict[str, Any],
    *,
    session: Any = requests,
) -> tuple[Path, Path, list[dict[str, Any]]]:
    """Ingest one Municode node without storing an HTML download cache."""
    product_id = document.get("municode_product_id")
    root_node_id = document.get("municode_root_node_id")
    api_url = document.get("structured_source_url")
    if not product_id or not root_node_id or not api_url:
        raise HtmlIngestionError(
            f"Document '{document_id}' lacks Municode structured-source metadata."
        )

    node_ids = list(dict.fromkeys([
        root_node_id,
        *document.get("ingestion_section_ids", []),
    ]))
    docs: list[dict[str, Any]] = []
    payload_parts: list[bytes] = []
    for node_id in node_ids:
        response = session.get(
            api_url,
            params={"productId": product_id, "nodeId": node_id},
            timeout=120,
            headers={"User-Agent": "NUIC-Zoning-Agent/1.0 official-code-ingestion"},
        )
        response.raise_for_status()
        payload_parts.append(response.content)
        payload = response.json()
        returned = payload.get("Docs")
        if isinstance(returned, list):
            docs.extend(returned)
    payload_bytes = b"\n".join(payload_parts)
    if not isinstance(docs, list) or not docs:
        raise HtmlIngestionError("Municode response contained no code sections.")

    sections: list[dict[str, Any]] = []
    chunks: list[dict[str, Any]] = []
    unique_docs = {str(item.get("Id")): item for item in docs if item.get("Id")}
    for doc in sorted(unique_docs.values(), key=lambda item: (item.get("DocOrderId", 0), item.get("Id", ""))):
        section_id = str(doc.get("Id") or "").strip()
        title = _plain_text(doc.get("TitleHtml")) or str(doc.get("Title") or "").strip()
        text = _plain_text(doc.get("Content"))
        if not section_id or not text:
            continue
        section_path = [title]
        locator = f"municode:{product_id}:{section_id}"
        section = {
            "section_id": section_id,
            "section_number": _section_number(title),
            "section_title": title,
            "section_path": section_path,
            "source_anchor": section_id,
            "source_locator": locator,
            "source_url": f"{document['document_url']}?nodeId={section_id}",
            "text": text,
        }
        sections.append(section)
        for part_index, part in enumerate(_split_text(text), start=1):
            content_hash = _stable_hash(part.encode("utf-8"))
            chunk_id = f"{document_id}:{section_id}:{part_index:03d}:{content_hash[:12]}"
            chunks.append({
                "chunk_id": chunk_id,
                "document_id": document_id,
                "document": document.get("document_title"),
                "document_type": document.get("document_type"),
                "section": title,
                "section_id": section_id,
                "section_number": section["section_number"],
                "section_path": section_path,
                "source_locator": locator,
                "source_anchor": section_id,
                "source_page_url": section["source_url"],
                "source_format": "municode_html",
                "source": document.get("source_type", "official"),
                "effective_date": document.get("effective_date"),
                "zone_scope": _zone_scope(title),
                "zone_scope_key": _zone_scope(title).casefold() if _zone_scope(title) else None,
                "content_hash": content_hash,
                "text": part,
            })

    if not sections or not chunks:
        raise HtmlIngestionError("No non-empty Municode sections were extracted.")

    extracted = {
        "document_id": document_id,
        "document_title": document.get("document_title"),
        "document_type": document.get("document_type"),
        "source_url": document.get("document_url"),
        "structured_source_url": api_url,
        "source_format": "municode_html",
        "content_hash": _stable_hash(payload_bytes),
        "extraction_timestamp": None,
        "section_count": len(sections),
        "currency": document.get("currency"),
        "classification": document.get("classification"),
        "sections": sections,
    }
    extracted_path = EXTRACTED_DIR / f"{document_id}.json"
    chunks_path = CHUNKS_DIR / f"{document_id}.jsonl"
    extracted_path.parent.mkdir(parents=True, exist_ok=True)
    chunks_path.parent.mkdir(parents=True, exist_ok=True)
    extracted_path.write_text(json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8")
    chunks_path.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in chunks),
        encoding="utf-8",
    )
    return extracted_path, chunks_path, chunks


def _section_number(title: str) -> str | None:
    match = re.search(r"§+\s*([0-9]+(?:-[0-9.]+)?)", title)
    return match.group(1) if match else None


def _zone_scope(title: str) -> str | None:
    for zone, marker in (("R-1", "345-41"), ("R-3", "345-43")):
        if marker in title:
            return zone
    return None


def _split_text(text: str, limit: int = 5000) -> list[str]:
    paragraphs = [item.strip() for item in text.splitlines() if item.strip()]
    parts: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if current and len(current) + len(paragraph) + 1 > limit:
            parts.append(current)
            current = ""
        current = f"{current}\n{paragraph}".strip()
    if current:
        parts.append(current)
    return parts
