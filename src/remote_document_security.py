from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import os
import socket
from urllib.parse import urlsplit


APPROVED_OFFICIAL_DOMAINS = (
    "jerseycitynj.gov", "data.jerseycitynj.gov", "library.municode.com",
    "nj.gov", "dep.nj.gov", "fema.gov", "arcgis.com", "arcgis.com",
    "civiclive.com",
)


def approved_official_domains() -> tuple[str, ...]:
    configured = os.getenv("NUIC_PUBLIC_SOURCE_ALLOWED_DOMAINS", "")
    if not configured.strip():
        return APPROVED_OFFICIAL_DOMAINS
    return tuple(
        value.strip().rstrip(".").casefold()
        for value in configured.split(",")
        if value.strip()
    )


class RemoteDocumentSecurityError(ValueError):
    pass


@dataclass(frozen=True)
class RemoteDocumentLimits:
    max_bytes: int = int(os.getenv("NUIC_MAX_REMOTE_DOCUMENT_BYTES", str(50 * 1024 * 1024)))
    max_pdf_pages: int = int(os.getenv("NUIC_MAX_PDF_PAGES", "500"))
    max_ocr_pages: int = int(os.getenv("NUIC_MAX_OCR_PAGES_PER_REQUEST", "50"))
    max_page_image_pixels: int = int(os.getenv("NUIC_MAX_PAGE_IMAGE_PIXELS", "40000000"))
    pdf_parse_timeout_seconds: float = float(os.getenv("NUIC_PDF_PARSE_TIMEOUT_SECONDS", "30"))
    ocr_timeout_seconds: float = float(os.getenv("NUIC_OCR_TIMEOUT_SECONDS", "60"))
    max_redirects: int = int(os.getenv("NUIC_MAX_REDIRECTS", "5"))


def validate_remote_url(url: str, *, resolver=socket.getaddrinfo) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise RemoteDocumentSecurityError("Only HTTPS official URLs are allowed.")
    if parsed.username or parsed.password:
        raise RemoteDocumentSecurityError("URL credentials are forbidden.")
    host = parsed.hostname.rstrip(".").casefold()
    if not any(host == domain or host.endswith("." + domain) for domain in approved_official_domains()):
        raise RemoteDocumentSecurityError("Domain is not on the official-source allowlist.")
    try:
        addresses = {item[4][0] for item in resolver(host, 443, type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise RemoteDocumentSecurityError("Official domain DNS resolution failed.") from exc
    if not addresses:
        raise RemoteDocumentSecurityError("Official domain resolved to no addresses.")
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global:
            raise RemoteDocumentSecurityError("Official domain resolved to a non-public address.")
    return url


def validate_pdf_response(*, content_type: str, data: bytes, limits: RemoteDocumentLimits | None = None) -> None:
    limits = limits or RemoteDocumentLimits()
    media_type = content_type.partition(";")[0].strip().casefold()
    if media_type not in {"application/pdf", "application/octet-stream"}:
        raise RemoteDocumentSecurityError("Remote response Content-Type is not PDF.")
    if len(data) > limits.max_bytes:
        raise RemoteDocumentSecurityError("Remote PDF exceeds the byte limit.")
    if not data.startswith(b"%PDF"):
        raise RemoteDocumentSecurityError("Remote response lacks PDF magic bytes.")


def validate_ocr_request(*, page_count: int, width: int, height: int, limits: RemoteDocumentLimits | None = None) -> None:
    limits = limits or RemoteDocumentLimits()
    if page_count > limits.max_ocr_pages:
        raise RemoteDocumentSecurityError("OCR request exceeds the page limit.")
    if width <= 0 or height <= 0 or width * height > limits.max_page_image_pixels:
        raise RemoteDocumentSecurityError("OCR page image exceeds the pixel limit.")
