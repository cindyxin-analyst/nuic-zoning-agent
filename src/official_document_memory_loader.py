from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import ipaddress
import re
import socket
import json
from pathlib import Path
from collections import OrderedDict
from threading import RLock
import time
from typing import Any
from urllib.parse import urlparse

import pymupdf
import requests

from src.schemas.documents import ApplicableDocument
from src.schemas.in_memory_documents import InMemoryDocumentContent, InMemoryDocumentPart

MAX_DOCUMENT_BYTES = 75 * 1024 * 1024
MAX_PDF_PAGES = 1000
MAX_EXTRACTED_CHARACTERS = 8_000_000
REQUEST_TIMEOUT = (10, 60)
MAX_REDIRECTS = 5
REGISTRY_PATH = Path(__file__).resolve().parents[1] / "data" / "zoning_registry.json"
CACHE_TTL_SECONDS = 15 * 60
MAX_CACHE_DOCUMENTS = 8
MAX_CACHE_BYTES = 200 * 1024 * 1024
_CACHE: OrderedDict[str, tuple[float, int, InMemoryDocumentContent]] = OrderedDict()
_CACHE_LOCK = RLock()

class OfficialDocumentFetchError(RuntimeError): pass
class UnsupportedOfficialDocumentFormatError(OfficialDocumentFetchError): pass
class OfficialDocumentTooLargeError(OfficialDocumentFetchError): pass
class OfficialDocumentParseError(OfficialDocumentFetchError): pass
class OfficialSourceRedirectRejectedError(OfficialDocumentFetchError): pass
class OfficialSourceSecurityError(OfficialDocumentFetchError): pass
class OfficialSourceRejectedError(OfficialSourceSecurityError): pass

def _validate_url(url: str, allowed_hosts: set[str]) -> None:
    parsed = urlparse(url); host = (parsed.hostname or "").casefold().rstrip(".")
    if parsed.scheme != "https" or not host or host not in allowed_hosts:
        raise OfficialSourceSecurityError("Only registered HTTPS official sources are allowed.")
    try: addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try: addresses = {ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, 443)}
        except OSError: addresses = set()
    if any(ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved for ip in addresses):
        raise OfficialSourceSecurityError("Official sources may not resolve to a non-public address.")

def _registered_urls() -> set[str]:
    try: payload=json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    except (OSError,json.JSONDecodeError) as exc: raise OfficialSourceSecurityError("Official source registry is unavailable.") from exc
    return {str(record[key]) for record in payload.get("documents",{}).values() for key in ("download_url","document_url","structured_source_url") if record.get(key)}

def clear_official_document_memory_cache() -> None:
    with _CACHE_LOCK: _CACHE.clear()

def official_document_memory_cache_info() -> dict[str, int]:
    with _CACHE_LOCK: return {"document_count":len(_CACHE),"total_bytes":sum(item[1] for item in _CACHE.values())}

def _cache_get(url: str) -> InMemoryDocumentContent | None:
    now=time.monotonic()
    with _CACHE_LOCK:
        entry=_CACHE.get(url)
        if not entry: return None
        if now-entry[0] > CACHE_TTL_SECONDS: del _CACHE[url]; return None
        _CACHE.move_to_end(url); return entry[2]

def _cache_put(url: str, size: int, content: InMemoryDocumentContent) -> None:
    if size > MAX_CACHE_BYTES: return
    with _CACHE_LOCK:
        _CACHE[url]=(time.monotonic(),size,content); _CACHE.move_to_end(url)
        while len(_CACHE)>MAX_CACHE_DOCUMENTS or sum(item[1] for item in _CACHE.values())>MAX_CACHE_BYTES: _CACHE.popitem(last=False)

def _read_response(response: Any) -> bytes:
    length = response.headers.get("Content-Length")
    try:
        if length and int(length) > MAX_DOCUMENT_BYTES: raise OfficialDocumentTooLargeError("Official document exceeds the in-memory size limit.")
    except ValueError: pass
    data = bytearray()
    iterator = response.iter_content(64 * 1024) if hasattr(response, "iter_content") else [response.content]
    for piece in iterator:
        if piece: data.extend(piece)
        if len(data) > MAX_DOCUMENT_BYTES: raise OfficialDocumentTooLargeError("Official document exceeds the in-memory size limit.")
    return bytes(data)

class _HTMLTextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(); self.skip=0; self.heading=None; self.anchor=None; self.parts=[]; self.buffer=[]
    def handle_starttag(self, tag, attrs):
        if tag in {"script","style","nav","noscript"}: self.skip += 1
        if self.skip: return
        values=dict(attrs); self.anchor=values.get("id") or self.anchor
        if tag in {"h1","h2","h3","h4","h5","h6"}: self._flush(); self.heading=""
        elif tag in {"p","li","div","section","br"}: self.buffer.append("\n")
    def handle_endtag(self, tag):
        if tag in {"script","style","nav","noscript"} and self.skip: self.skip -= 1; return
        if not self.skip and tag in {"p","li","div","section"}: self.buffer.append("\n")
    def handle_data(self, data):
        if self.skip: return
        if self.heading is not None and not self.buffer: self.heading += data
        else: self.buffer.append(data)
    def _flush(self):
        text=re.sub(r"\n{2,}","\n",re.sub(r"[ \t]+"," ","".join(self.buffer))).strip(); self.buffer.clear()
        if text: self.parts.append(InMemoryDocumentPart(section_id=self.anchor,section_title=self.heading or None,section_path=[self.heading] if self.heading else [],source_locator=f"HTML section #{self.anchor}" if self.anchor else (self.heading or "HTML document"),text=text))
        if self.heading is not None: self.heading=self.heading.strip() or None

def _content(document, url, fmt, data, parts):
    return InMemoryDocumentContent(document_id=document.document_id,document_title=document.title,document_type=document.document_type.value,source_url=url,source_format=fmt,content_hash=sha256(data).hexdigest(),loaded_at=datetime.now(timezone.utc),pages_or_sections=parts,persisted_to_disk=False)

def load_pdf_bytes_in_memory(document: ApplicableDocument, data: bytes, source_url: str) -> InMemoryDocumentContent:
    if not data.startswith(b"%PDF"): raise UnsupportedOfficialDocumentFormatError("Response is not a PDF.")
    try: pdf=pymupdf.open(stream=data,filetype="pdf")
    except Exception as exc: raise OfficialDocumentParseError("Official PDF is corrupt.") from exc
    try:
        if pdf.needs_pass: raise OfficialDocumentParseError("Encrypted official PDFs are unsupported.")
        if pdf.page_count > MAX_PDF_PAGES: raise OfficialDocumentTooLargeError("Official PDF exceeds the page limit.")
        parts=[]; total=0
        for index,page in enumerate(pdf):
            text=re.sub(r"[ \t]+"," ",page.get_text("text",sort=True)).strip(); total += len(text)
            if total > MAX_EXTRACTED_CHARACTERS: raise OfficialDocumentTooLargeError("Extracted text exceeds the character limit.")
            tables=[]; table_status="unavailable"
            try:
                finder=page.find_tables()
                tables=[[["" if cell is None else " ".join(str(cell).split()) for cell in row] for row in table.extract()] for table in finder.tables]
                table_status="extracted" if tables else "none_found"
            except Exception:
                table_status="unavailable"
            headings=[line.strip() for line in text.splitlines() if 2 < len(line.strip()) < 120 and (line.strip().isupper() or re.match(r"^\d+\)\s+[A-Z]",line.strip()))][:20]
            if text: parts.append(InMemoryDocumentPart(page_index=index,page_number=index+1,source_locator=f"PDF page {index+1}",text=text,detected_headings=headings,table_data=tables,table_extraction_status=table_status))
    except OfficialDocumentFetchError: raise
    except Exception as exc: raise OfficialDocumentParseError("Official PDF could not be parsed.") from exc
    finally: pdf.close()
    if not parts: raise OfficialDocumentParseError("Official PDF contains no searchable text.")
    return _content(document,source_url,"application/pdf",data,parts)

def load_html_in_memory(document: ApplicableDocument, data: bytes, source_url: str) -> InMemoryDocumentContent:
    text=data.decode("utf-8",errors="replace")
    try: parser=_HTMLTextParser(); parser.feed(text); parser._flush()
    except Exception as exc: raise OfficialDocumentParseError("Official HTML could not be parsed.") from exc
    if not parser.parts or "<" not in text: raise OfficialDocumentParseError("Official HTML contains no usable text.")
    return _content(document,source_url,"text/html",data,parser.parts)

def load_official_document_in_memory(document: ApplicableDocument, *, session: Any=requests) -> InMemoryDocumentContent:
    url=document.source_url
    if not url: raise OfficialDocumentFetchError("No registered official source URL is available.")
    registered=_registered_urls()
    if url not in registered: raise OfficialSourceSecurityError("The source URL is not registered as an official source.")
    allowed={(urlparse(item).hostname or "").casefold() for item in registered}; _validate_url(url,allowed)
    cached=_cache_get(url)
    if cached is not None: return cached
    try:
        response=session.get(url,timeout=REQUEST_TIMEOUT,headers={"User-Agent":"NUIC-Zoning-Agent/15.2"},stream=True,allow_redirects=True); response.raise_for_status()
    except requests.RequestException as exc: raise OfficialDocumentFetchError("Official document request failed.") from exc
    final_url=str(getattr(response,"url",url) or url)
    if len(getattr(response,"history",[]) or []) > MAX_REDIRECTS:
        if hasattr(response,"close"): response.close()
        raise OfficialSourceRedirectRejectedError("Official source exceeded the redirect limit.")
    try: _validate_url(final_url,allowed)
    except OfficialSourceSecurityError as exc: raise OfficialSourceRedirectRejectedError("Redirect left the registered official host.") from exc
    try: data=_read_response(response)
    finally:
        if hasattr(response,"close"): response.close()
    kind=str(response.headers.get("Content-Type","")).split(";",1)[0].casefold(); hint=(document.source_format or "").casefold()
    if kind=="application/pdf" or (kind in {"","application/octet-stream","binary/octet-stream"} and hint=="pdf" and data.startswith(b"%PDF")): content=load_pdf_bytes_in_memory(document,data,final_url)
    elif kind in {"text/html","application/xhtml+xml"} or (not kind and hint in {"html","text/html"}): content=load_html_in_memory(document,data,final_url)
    else: raise UnsupportedOfficialDocumentFormatError(f"Unsupported official Content-Type: {kind or 'missing'}.")
    _cache_put(url,len(data),content)
    return content
