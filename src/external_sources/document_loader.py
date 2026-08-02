from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import ipaddress
import os
from pathlib import Path
import socket
import time
from urllib.parse import urljoin, urlsplit

import requests

from src.external_sources.models import KnowledgeStorageMode, RegisteredKnowledgeSource
from src.external_sources.registry import get_registered_knowledge_source
from src.settings import Settings, get_settings


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ExternalDocumentError(RuntimeError): pass
class SourceNotRegisteredError(ExternalDocumentError): pass
class SourceUnavailableError(ExternalDocumentError): pass
class UnsafeSourceError(ExternalDocumentError): pass
class InvalidDocumentError(ExternalDocumentError): pass
class DocumentTooLargeError(ExternalDocumentError): pass


@dataclass(frozen=True)
class LoadedDocument:
    document_id: str
    internal_path: Path
    content_hash: str
    content_type: str
    source_mode: str
    retrieved_at: datetime

    def public_metadata(self) -> dict[str, str]:
        return {
            "document_id": self.document_id,
            "content_hash": self.content_hash,
            "content_type": self.content_type,
            "source_mode": self.source_mode,
            "retrieved_at": self.retrieved_at.isoformat(),
        }


def _digest(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _validate_host(url: str, allowed: tuple[str, ...], resolver=socket.getaddrinfo) -> None:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise UnsafeSourceError("Only credential-free HTTPS registered sources are allowed.")
    host = parsed.hostname.rstrip(".").casefold()
    if not any(host == domain or host.endswith("." + domain) for domain in allowed):
        raise UnsafeSourceError("Source domain is not registered.")
    try:
        addresses = {item[4][0] for item in resolver(host, 443, type=socket.SOCK_STREAM)}
    except OSError as exc:
        raise UnsafeSourceError("Registered source DNS validation failed.") from exc
    if not addresses or any(not ipaddress.ip_address(value).is_global for value in addresses):
        raise UnsafeSourceError("Private, loopback, link-local, or metadata destinations are forbidden.")


class SafeExternalHttpClient:
    def __init__(self, settings: Settings | None = None, *, session: requests.Session | None = None):
        self.settings = settings or get_settings()
        self.session = session or requests.Session()

    def fetch_registered_source(self, source: RegisteredKnowledgeSource, destination: Path) -> LoadedDocument:
        if source.storage_mode is not KnowledgeStorageMode.REMOTE_OFFICIAL_URL:
            raise SourceUnavailableError("Source is not registered for remote retrieval.")
        if not self.settings.allow_remote_document_fetch:
            raise SourceUnavailableError("Remote document fetching is disabled.")
        url = os.environ.get(source.remote_url_env or "", "")
        if not url:
            raise SourceUnavailableError("Registered remote URL is not configured.")
        maximum = source.maximum_file_size_mb * 1024 * 1024
        for attempt in range(self.settings.external_source_max_retries + 1):
            try:
                current = url
                for _ in range(6):
                    _validate_host(current, source.allowed_domains)
                    response = self.session.get(
                        current, stream=True, allow_redirects=False,
                        timeout=(self.settings.external_source_timeout_seconds,
                                 self.settings.external_source_timeout_seconds),
                    )
                    if response.is_redirect:
                        current = urljoin(current, response.headers.get("Location", ""))
                        continue
                    response.raise_for_status()
                    content_type = response.headers.get("Content-Type", "").partition(";")[0].casefold()
                    if content_type not in source.expected_content_types:
                        raise InvalidDocumentError("Unexpected registered-source Content-Type.")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    total = 0
                    digest = sha256()
                    with destination.open("wb") as output:
                        for block in response.iter_content(65536):
                            if not block: continue
                            total += len(block)
                            if total > maximum:
                                output.close()
                                destination.unlink(missing_ok=True)
                                raise DocumentTooLargeError("Registered source exceeds maximum file size.")
                            digest.update(block)
                            output.write(block)
                    with destination.open("rb") as stream:
                        valid_signature = stream.read(4) == b"%PDF"
                    if not valid_signature:
                        destination.unlink(missing_ok=True)
                        raise InvalidDocumentError("Registered PDF has an invalid signature.")
                    return LoadedDocument(
                        source.document_id, destination, digest.hexdigest(), content_type,
                        source.storage_mode.value, datetime.now(timezone.utc),
                    )
                raise UnsafeSourceError("Registered source exceeded redirect limit.")
            except (requests.RequestException, OSError) as exc:
                if attempt >= self.settings.external_source_max_retries:
                    raise SourceUnavailableError("Registered source retrieval failed.") from exc
                time.sleep(min(0.25 * (2 ** attempt), 2))
        raise SourceUnavailableError("Registered source retrieval failed.")


def load_registered_document(
    document_id: str, *, settings: Settings | None = None,
    client: SafeExternalHttpClient | None = None,
) -> LoadedDocument:
    try:
        source = get_registered_knowledge_source(document_id)
    except KeyError as exc:
        raise SourceNotRegisteredError(str(exc)) from exc
    settings = settings or get_settings()
    if not source.enabled or not settings.external_sources_enabled:
        raise SourceUnavailableError("Registered knowledge source is disabled.")
    if source.storage_mode is KnowledgeStorageMode.BUNDLED_LOCAL_FILE:
        path = (PROJECT_ROOT / str(source.local_path)).resolve()
        root = PROJECT_ROOT.resolve()
        if root not in path.parents or not path.is_file():
            raise SourceUnavailableError("Required bundled knowledge source is unavailable.")
        if path.stat().st_size > source.maximum_file_size_mb * 1024 * 1024:
            raise DocumentTooLargeError("Bundled document exceeds maximum file size.")
        with path.open("rb") as stream:
            if stream.read(4) != b"%PDF":
                raise InvalidDocumentError("Bundled PDF has an invalid signature.")
        return LoadedDocument(
            document_id, path, _digest(path), "application/pdf",
            source.storage_mode.value, datetime.fromtimestamp(path.stat().st_mtime, timezone.utc),
        )
    if source.storage_mode is KnowledgeStorageMode.REMOTE_OFFICIAL_URL:
        cache = settings.external_source_cache_dir
        if not cache.is_absolute(): cache = PROJECT_ROOT / cache
        destination = cache / f"{document_id}.pdf"
        try:
            return (client or SafeExternalHttpClient(settings)).fetch_registered_source(source, destination)
        except ExternalDocumentError:
            if destination.is_file():
                return LoadedDocument(
                    document_id, destination, _digest(destination), "application/pdf",
                    "last_valid_cache", datetime.fromtimestamp(destination.stat().st_mtime, timezone.utc),
                )
            raise
    if source.storage_mode is KnowledgeStorageMode.PREEXTRACTED_ARTIFACT:
        artifact = settings.knowledge_artifact_dir / document_id / "manifest.json"
        if not artifact.is_absolute(): artifact = PROJECT_ROOT / artifact
        if not artifact.is_file(): raise SourceUnavailableError("Pre-extracted artifact is unavailable.")
        return LoadedDocument(document_id, artifact, _digest(artifact), "application/json",
                              source.storage_mode.value, datetime.fromtimestamp(artifact.stat().st_mtime, timezone.utc))
    raise SourceUnavailableError("Object storage provider is not configured.")
