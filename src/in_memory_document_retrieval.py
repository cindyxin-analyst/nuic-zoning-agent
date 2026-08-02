from __future__ import annotations

from hashlib import sha256
import re
from typing import Iterable

from src.schemas.in_memory_documents import InMemoryDocumentChunk, InMemoryDocumentContent
from src.zoning_scope import normalize_zone_scope

TOKEN = re.compile(r"[a-z0-9]+", re.I)
ZONE = re.compile(r"\b(?:zone\s+\d+(?:\s*[-:][^\n]{1,80})?|neighborhood mixed use|commercial center)\b", re.I)

def chunk_in_memory_document(content: InMemoryDocumentContent, *, max_characters: int=5000) -> list[InMemoryDocumentChunk]:
    chunks=[]
    active_zone: str | None = None
    for part in content.pages_or_sections:
        # Preserve page provenance while separating explicit zone/subdistrict headings.
        zone_starts=list(re.finditer(r"(?im)^\s*(?:zone\s+\d+(?:\s*[-:][^\n]+)?|neighborhood mixed use|commercial center)\s*$",part.text))
        segments=[]
        if zone_starts:
            if part.text[:zone_starts[0].start()].strip(): segments.append(part.text[:zone_starts[0].start()].strip())
            segments.extend(part.text[item.start():(zone_starts[index+1].start() if index+1<len(zone_starts) else len(part.text))].strip() for index,item in enumerate(zone_starts))
        else: segments=[part.text]
        groups=[]
        for segment in segments:
            blocks=[value.strip() for value in re.split(r"\n\s*\n",segment) if value.strip()] or [segment]
            current=""
            for block in blocks:
                if current and len(current)+len(block)+2 > max_characters: groups.append(current); current=block
                else: current=f"{current}\n\n{block}".strip()
            if current: groups.append(current)
        for ordinal,text in enumerate(groups):
            normalized=" ".join(text.split()); digest=sha256(normalized.casefold().encode()).hexdigest()
            locator=part.source_locator + (f" part {ordinal+1}" if len(groups)>1 else "")
            found=ZONE.search(text[:1200])
            if found:
                active_zone=found.group(0)
            zone=active_zone
            chunks.append(InMemoryDocumentChunk(chunk_id=f"mem_{sha256(f'{content.document_id}|{locator}|{digest}'.encode()).hexdigest()[:20]}",document_id=content.document_id,document_title=content.document_title,document_type=content.document_type,page_index=part.page_index,page_number=part.page_number,page_label=f"PDF page {part.page_number}" if part.page_number else None,section_id=part.section_id,section_title=part.section_title,section_path=part.section_path,zone_scope=zone,zone_scope_key=normalize_zone_scope(zone),source_url=content.source_url,source_locator=locator,text=text,content_hash=digest))
    return chunks

def search_in_memory_chunks(query: str, chunks: Iterable[InMemoryDocumentChunk], *, allowed_document_ids: list[str], allowed_section_ids: list[str] | None=None, zone_name: str | None=None, top_k: int=10) -> list[dict]:
    terms={term.casefold() for term in TOKEN.findall(query) if len(term)>2}; requested_zone=normalize_zone_scope(zone_name); allowed=set(allowed_document_ids); sections=set(allowed_section_ids or [])
    ranked=[]
    for chunk in chunks:
        if chunk.document_id not in allowed or (sections and chunk.section_id and chunk.section_id not in sections): continue
        if requested_zone and chunk.zone_scope_key and chunk.zone_scope_key != requested_zone: continue
        lowered=chunk.text.casefold(); score=sum(lowered.count(term) for term in terms)
        if score: ranked.append((-(score + (3 if requested_zone and chunk.zone_scope_key==requested_zone else 0)),chunk.page_number or 0,chunk))
    ranked.sort(key=lambda item:(item[0],item[1],item[2].chunk_id))
    results = [dict(chunk.model_dump(mode="json"),retrieval_score=float(score),zone_match=bool(requested_zone and chunk.zone_scope_key==requested_zone)) for score,_,chunk in ranked[:top_k]]
    from src.evidence_guardrails import validate_retrieved_chunks
    validate_retrieved_chunks(results, allowed_document_ids=allowed_document_ids)
    return results
