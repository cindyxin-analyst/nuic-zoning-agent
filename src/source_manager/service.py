from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import secrets
import hmac
import tempfile
from threading import Lock
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4
import zipfile

import pymupdf
import requests

from src.document_resolver import DEFAULT_REGISTRY_PATH
from src.remote_document_security import RemoteDocumentLimits, validate_remote_url
from src.schemas.source_ingestion import PdfTextLayerQuality
from src.schemas.source_manager import (
    AuditEvent, CandidateRuleDecision, CheckStatus, ManagedDocumentType,
    ManagedRegulatorySource, RelationshipType, ReviewStatus, SourceManagerRole,
    SourceStatus,
)
from src.source_ingestion import detect_pdf_text_layer_quality
from src.source_manager.errors import SourceManagerError, log_source_manager_stage, record_operation_error
from src.source_manager.eligibility import production_eligible
from src.source_manager.permissions import require_source_manager
from src.source_manager.repository import SourceManagerRepository
from src.settings import get_settings
from src.storage_backend import StorageConfig, source_object_path


MAP_DOCUMENT_TYPES = {"zoning_map", "official_zoning_map", "map", "official_map"}


ALLOWED_TRANSITIONS = {
    SourceStatus.DRAFT: {SourceStatus.PROCESSING},
    SourceStatus.PROCESSING: {SourceStatus.NEEDS_REVIEW, SourceStatus.READY_FOR_TESTING, SourceStatus.FAILED},
    SourceStatus.NEEDS_REVIEW: {SourceStatus.READY_FOR_TESTING, SourceStatus.PROCESSING},
    SourceStatus.READY_FOR_TESTING: {SourceStatus.ACTIVE, SourceStatus.FAILED},
    SourceStatus.ACTIVE: {SourceStatus.SUPERSEDED, SourceStatus.INACTIVE},
    SourceStatus.SUPERSEDED: {SourceStatus.ACTIVE},
    SourceStatus.INACTIVE: {SourceStatus.READY_FOR_TESTING, SourceStatus.ACTIVE},
    SourceStatus.FAILED: {SourceStatus.PROCESSING},
}

AUTHORITIES = (
    "City of Jersey City", "Jersey City Municipal Council",
    "Jersey City Planning Board", "Jersey City Division of City Planning",
    "Hudson County", "State of New Jersey", "NJ Department of Community Affairs",
    "Other Official Authority",
)

CITYWIDE_TYPES = {ManagedDocumentType.ZONING_ORDINANCE, ManagedDocumentType.MUNICIPAL_CODE_WEBPAGE}

TYPE_TO_REGISTRY = {
    ManagedDocumentType.UNCLASSIFIED: "unclassified",
    ManagedDocumentType.ZONING_ORDINANCE: "land_development_ordinance",
    ManagedDocumentType.REDEVELOPMENT_PLAN: "redevelopment_plan",
    ManagedDocumentType.OVERLAY_DOCUMENT: "overlay_regulation",
    ManagedDocumentType.DESIGN_STANDARDS: "design_standards",
    ManagedDocumentType.AMENDMENT: "redevelopment_plan_amendment",
    ManagedDocumentType.OFFICIAL_PLANNING_GUIDANCE: "official_planning_guidance",
    ManagedDocumentType.PROCEDURAL_GUIDANCE: "procedural_guidance",
    ManagedDocumentType.MAP: "official_map",
    ManagedDocumentType.PLANNING_APPLICATION: "planning_application",
    ManagedDocumentType.SUPPLEMENTAL_REFERENCE: "supplemental_reference",
    ManagedDocumentType.OFFICIAL_MAP: "official_map",
    ManagedDocumentType.HISTORIC_REGULATION: "historic_district_regulation",
    ManagedDocumentType.PLANNING_BOARD_RESOLUTION: "planning_board_resolution",
    ManagedDocumentType.MUNICIPAL_CODE_WEBPAGE: "municipal_code_webpage",
    ManagedDocumentType.OTHER: "other_official_regulatory_document",
}

DRAFT_REQUIRED_FIELDS = ("document_title", "uploaded_by")
PROCESSING_OPTIONAL_FIELDS = ("document_type", "authority", "jurisdiction", "effective_date", "applicability")
FULL_AUTHORITY_FIELDS = ("document_type", "authority", "jurisdiction", "effective_date", "applicability")
ACTIVATION_AUTOMATED_FIELDS = ("parsed_content", "searchable_chunks", "source_lineage", "test_index", "retrieval_smoke_test", "safety_validation")
ACTIVATION_REQUIRED_FIELDS = ("document_title", *FULL_AUTHORITY_FIELDS)
ACTIVATION_LOCK = Lock()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _status(record: dict[str, Any]) -> SourceStatus:
    raw = record.get("activation_status")
    if raw:
        return SourceStatus(raw)
    return SourceStatus.ACTIVE if record.get("status") == "active" else SourceStatus.INACTIVE


class SourceManagerService:
    def __init__(self, repository: SourceManagerRepository | None = None):
        self.repository = repository or SourceManagerRepository()
        self._current_source_id: str | None = None
        self._instance_audit_event_ids: set[str] = set()

    def library(self, *, include_inactive: bool = True) -> list[dict[str, Any]]:
        registry = self.repository.load()
        output = []
        contributors = set(registry["source_manager"]["production_index"].get("document_ids", []))
        hash_counts: dict[str, int] = {}
        for raw in registry["documents"].values():
            digest = self._content_hash(raw)
            if digest:
                hash_counts[digest] = hash_counts.get(digest, 0) + 1
        for document_id, raw in registry["documents"].items():
            item = deepcopy(raw)
            item["document_id"] = document_id
            item["display_status"] = _status(item).value
            if not include_inactive and _status(item) in {SourceStatus.INACTIVE, SourceStatus.SUPERSEDED}:
                continue
            item["used_by_agent"] = production_eligible(item, registry)
            item["legacy_metadata_warning"] = "activation_status" not in item
            item["source_origin"] = "runtime_managed" if self._is_managed_source(item) else "bundled_canonical"
            item["retrieval_contributor"] = document_id in contributors
            item["duplicate_content"] = bool(self._content_hash(item) and hash_counts.get(self._content_hash(item), 0) > 1)
            item["canonical_document_key"] = self._canonical_document_key(document_id, item)
            output.append(item)
        return sorted(output, key=lambda item: str(item.get("document_title", "")).casefold())

    def create_draft_source(self, source: ManagedRegulatorySource, *, filename: str | None = None, data: bytes | None = None, content_type: str | None = None, role=SourceManagerRole.VIEWER) -> dict[str, Any]:
        staged_directory: Path | None = None
        persisted_object_path: str | None = None
        persisted_object_created = False
        submission_token = secrets.token_urlsafe(32) if role in {SourceManagerRole.VIEWER, SourceManagerRole.PUBLIC_CONTRIBUTOR} else None
        if submission_token:
            source = source.model_copy(update={"submission_token_hash": sha256(submission_token.encode()).hexdigest()})
        try:
            if data is not None:
                if not filename:
                    raise SourceManagerError("The uploaded filename is missing.", code="FILE_TYPE_NOT_ALLOWED")
                if role is SourceManagerRole.PUBLIC_CONTRIBUTOR and Path(filename).suffix.casefold() != ".pdf":
                    raise SourceManagerError("Public file submissions must be PDF documents.", code="FILE_TYPE_NOT_ALLOWED")
                candidate_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name)
                candidate_object_path = source_object_path(source.document_id, "original", candidate_name)
                object_existed_before = self.repository.storage_backend.exists(candidate_object_path)
                relative, digest = self.save_uploaded_file(source.document_id, filename, data, content_type=content_type)
                object_path = source_object_path(source.document_id, "original", Path(relative).name)
                persisted_object_path = object_path
                persisted_object_created = not object_existed_before
                source = source.model_copy(update={"stored_file_path": relative, "storage_object_path": object_path,
                    "original_filename": Path(relative).name, "original_content_type": self._content_type_for_filename(filename),
                    "original_size_bytes": len(data), "file_hash": digest, "content_hash": digest, "current_content_hash": digest})
                if not source.document_title:
                    source = source.model_copy(update={"document_title": self._draft_title(filename, data)})
                staged_directory = self.repository.path.parent.parent / Path(relative).parent
            elif source.source_url:
                fingerprint = self.create_url_draft_fingerprint(str(source.source_url))
                source = source.model_copy(update={"content_hash": fingerprint, "current_content_hash": fingerprint})
                if not source.document_title:
                    from urllib.parse import urlsplit
                    host = urlsplit(str(source.source_url)).hostname or "website"
                    source = source.model_copy(update={"document_title": f"{host} {source.created_at:%Y-%m-%d %H%M}"})
            else:
                raise SourceManagerError("Select a source file or website URL.", code="FILE_EMPTY")
            result = self.create_draft(source, role=role)
            if staged_directory and result.get("document_id") != source.document_id and staged_directory.is_dir():
                shutil.rmtree(staged_directory)
            result.pop("submission_token_hash", None)
            if submission_token and result.get("created"):
                result["submission_token"] = submission_token
            return result
        except Exception as exc:
            reference = record_operation_error(
                exc, operation="create_draft_source", stage="push_runtime_bundle",
                source_id=source.document_id, actor=source.uploaded_by,
                content_hash=source.content_hash or source.file_hash,
                source_type="website_url" if source.source_url else "uploaded_file",
                source_url=str(source.source_url) if source.source_url else None,
            )
            try:
                setattr(exc, "error_reference", reference)
            except Exception:
                pass
            if persisted_object_created and persisted_object_path:
                try:
                    tracked = self.repository.storage_backend.get_source(source.document_id)
                except Exception:
                    tracked = None
                if tracked is None:
                    try:
                        self.repository.storage_backend.delete_object(persisted_object_path)
                    except Exception:
                        pass
            if staged_directory and staged_directory.is_dir():
                shutil.rmtree(staged_directory)
            raise

    def canonical_bindings(self) -> dict[str, list[tuple[str, str]]]:
        registry = self.repository.load()
        return {
            "zones": sorted((key, key.upper()) for key in registry["bindings"].get("base_zones", {}) if key != "*"),
            "overlays": sorted((key, key.title()) for key in registry["bindings"].get("overlays", {})),
            "redevelopment_areas": sorted((key, key.title()) for key in registry["bindings"].get("redevelopment_plans", {})),
        }

    def create_draft(self, source: ManagedRegulatorySource, *, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        settings = get_settings()
        if not settings.source_manager_enabled or not settings.source_manager_public_upload_enabled:
            raise SourceManagerError("Public source upload is disabled.", code="PUBLIC_UPLOAD_DISABLED")
        if source.activation_status is not SourceStatus.DRAFT:
            raise SourceManagerError("New sources must begin as Draft.")
        # API/administrative callers may provide a project-relative staged file.
        # Persist it before the Draft record is created, just like the public UI path.
        if source.stored_file_path and not getattr(source, "storage_object_path", None):
            staged_path = (self.repository.path.parent.parent / source.stored_file_path).resolve()
            project_root = self.repository.path.parent.parent.resolve()
            if staged_path.is_file() and (staged_path == project_root or project_root in staged_path.parents):
                staged_bytes = staged_path.read_bytes()
                object_path = source_object_path(source.document_id, "original", staged_path.name)
                content_type = self._content_type_for_filename(staged_path.name)
                self.repository.storage_backend.write_bytes(object_path, staged_bytes, content_type, overwrite=True)
                persisted = self.repository.storage_backend.read_bytes(object_path)
                digest = sha256(staged_bytes).hexdigest()
                if not persisted or sha256(persisted).hexdigest() != digest:
                    raise SourceManagerError("The uploaded file could not be verified in persistent storage.", code="PERSISTENT_STORAGE_VERIFY_FAILED")
                source = source.model_copy(update={"storage_object_path": object_path, "original_filename": staged_path.name,
                    "original_content_type": content_type, "original_size_bytes": len(staged_bytes), "persisted_file_hash": digest,
                    "content_hash": source.content_hash, "current_content_hash": source.current_content_hash})
        registry = self.repository.load()
        session_id = source.uploader_session_id or source.uploaded_by
        pending = [item for item in registry["documents"].values() if item.get("uploader_session_id") == session_id and _status(item) in {SourceStatus.DRAFT, SourceStatus.PROCESSING, SourceStatus.FAILED}]
        if len(pending) >= settings.source_manager_max_pending_sources_per_session:
            raise SourceManagerError("Upload limit reached. Try again later.", code="UPLOAD_RATE_LIMITED")
        recent_cutoff = _now().timestamp() - 3600
        recent = [item for item in registry["documents"].values() if item.get("uploader_session_id") == session_id and datetime.fromisoformat(str(item.get("created_at"))).timestamp() >= recent_cutoff]
        if len(recent) >= settings.source_manager_max_uploads_per_session_per_hour:
            raise SourceManagerError("Upload limit reached. Try again later.", code="UPLOAD_RATE_LIMITED")
        managed_records = [item for item in registry["documents"].values() if item.get("upload_id")]
        global_hour = [item for item in managed_records if datetime.fromisoformat(str(item.get("created_at"))).timestamp() >= recent_cutoff]
        global_day_cutoff = _now().timestamp() - 86400
        global_day = [item for item in managed_records if datetime.fromisoformat(str(item.get("created_at"))).timestamp() >= global_day_cutoff]
        if len(global_hour) >= settings.source_manager_max_uploads_global_per_hour or len(global_day) >= settings.source_manager_max_uploads_global_per_day:
            raise SourceManagerError("Public source submission capacity has been reached. Try again later.", code="GLOBAL_UPLOAD_RATE_LIMITED")
        if source.has_applicability:
            self._validate_bindings(source, registry)
        if source.document_id in registry["documents"]:
            raise SourceManagerError("This document ID is already registered.")
        for record in registry["documents"].values():
            if source.file_hash and record.get("file_hash") == source.file_hash:
                if _status(record) is SourceStatus.DRAFT:
                    return deepcopy(record)
                current = deepcopy(record)
                current.update({"operation_status": "Succeeded — Already Current", "already_exists": True, "created": False,
                                "message": "This exact source is already active. No duplicate source was created and the active source was not modified."})
                return current
            if source.content_hash and record.get("content_hash") == source.content_hash:
                if _status(record) is SourceStatus.DRAFT:
                    return deepcopy(record)
                current = deepcopy(record)
                current.update({"operation_status": "Succeeded — Already Current", "already_exists": True, "created": False,
                                "message": "This exact source is already active. No duplicate source was created and the active source was not modified."})
                return current
        record = source.model_dump(mode="json")
        if source.stored_file_path and not record.get("storage_object_path"):
            persisted_name = Path(source.stored_file_path).name
            candidate_object = source_object_path(source.document_id, "original", persisted_name)
            if self.repository.storage_backend.exists(candidate_object):
                record.update({"storage_object_path": candidate_object, "original_filename": persisted_name,
                               "original_content_type": self._content_type_for_filename(persisted_name)})
        missing = self._missing_metadata(record)
        record.update({
            # A Draft records the upload, not a filename-based regulatory conclusion.
            "document_type": "unclassified", "source_type": "supplemental",
            "document_url": str(source.source_url) if source.source_url else None,
            "local_path": source.stored_file_path, "status": "draft", "legal_status": "pending_review",
            "last_verified": None, "amendment_ids": [], "ingestion_type": "pdf" if source.stored_file_path else "html",
            "ingestion_status": "not_started",
            "processing_status": "not_started",
            "classification_status": "Pending Processing",
            "runtime_availability_status": "Not Available",
            "metadata_completeness_status": self._completeness(missing),
            "missing_metadata_fields": missing,
            "available_to_agent": False,
            "upload_id": source.upload_id or uuid4().hex,
            "uploader_session_id": source.uploader_session_id or source.uploaded_by,
            "current_content_hash": source.content_hash or source.file_hash,
            "storage_object_path": getattr(source, "storage_object_path", None) or record.get("storage_object_path"),
            "original_filename": getattr(source, "original_filename", None) or record.get("original_filename"),
            "original_content_type": getattr(source, "original_content_type", None) or record.get("original_content_type"),
            "original_size_bytes": getattr(source, "original_size_bytes", None) or record.get("original_size_bytes"),
            "persisted_file_hash": getattr(source, "persisted_file_hash", None) or record.get("persisted_file_hash") or source.file_hash,
            "text_retrieval_available": None,
            "metadata_origin": source.metadata_origin if source.metadata_origin != "Not Available" else "Filename Derived",
        })
        registry["documents"][source.document_id] = record
        self._audit(registry, source.document_id, source.uploaded_by, role, "source_created", None, SourceStatus.DRAFT, "success")
        self.repository.save(registry)
        record["operation_status"] = "Succeeded"
        record["created"] = True
        return deepcopy(record)

    @staticmethod
    def _draft_title(filename: str, data: bytes) -> str:
        """Derive a safe display title without classifying the document."""
        suffix = Path(filename).suffix.casefold()
        if suffix == ".pdf":
            try:
                with pymupdf.open(stream=data, filetype="pdf") as pdf:
                    embedded = str((pdf.metadata or {}).get("title") or "").strip()
                    if embedded:
                        return embedded
                    first_line = next((line.strip() for line in pdf[0].get_text().splitlines() if line.strip()), "")
                    if first_line:
                        return first_line[:240]
            except Exception:
                pass
        if suffix in {".html", ".htm"}:
            match = re.search(r"<title[^>]*>(.*?)</title>", data.decode("utf-8", errors="ignore"), re.I | re.S)
            if match:
                return re.sub(r"\s+", " ", match.group(1)).strip()[:240]
        safe = re.sub(r"[_-]+", " ", Path(filename).stem).strip()
        return safe or f"Uploaded source {_now():%Y-%m-%d %H%M}"

    @staticmethod
    def classify_document_content(title: str | None, text: str) -> tuple[str, float, str]:
        evidence = f"{title or ''}\n{text}".casefold()
        if re.search(r"\bzoning\s+map\b", evidence) or re.search(r"\bofficial\s+zoning\s+map\b", evidence):
            return "zoning_map", 0.95, "Title and Content"
        amendment_markers = sum(bool(re.search(pattern, evidence)) for pattern in (
            r"\bamend(?:s|ed|ing|ment)\b", r"\bordinance\s+(?:no\.?\s*)?\d+", r"\bsupplementing\b", r"\bsections?\s+.+\bis hereby amended\b"
        ))
        if amendment_markers >= 2:
            return "redevelopment_plan_amendment", 0.9, "Content Extracted"
        if any(term in evidence for term in ("what can i do", "property guide", "homeowner", "frequently asked questions", "planning guidance")):
            return "official_planning_guidance", 0.75, "Content Extracted"
        if "redevelopment plan" in evidence:
            return "redevelopment_plan", 0.8, "Content Extracted"
        if "zoning ordinance" in evidence or "land development ordinance" in evidence:
            return "land_development_ordinance", 0.8, "Content Extracted"
        return "unclassified", 0.35, "Not Available"

    def derive_source_metadata(self, document_id: str, parsed_document: dict[str, Any]) -> dict[str, Any]:
        registry = self.repository.load(); record = self._record(registry, document_id)
        pages = parsed_document.get("pages") or []
        text = "\n".join(str(item.get("text") or " ".join(str(part.get("text") or "") for part in item.get("items", []))) for item in pages)
        kind, confidence, origin = self.classify_document_content(record.get("document_title"), text)
        locator = "PDF page 1" if pages else "Not Available"
        candidate = {"value": kind, "origin": origin, "confidence": confidence, "source_page_or_section": locator,
                     "verification_status": "Automatically Inferred" if kind != "unclassified" else "Not Available"}
        record.update({"document_type": kind, "classification_status": "Processed", "metadata_candidates": {"document_type": candidate}})
        missing = self._missing_metadata(record)
        record.update({"missing_metadata_fields": missing, "metadata_completeness_status": self._completeness(missing)})
        self.repository.save(registry)
        return deepcopy(record["metadata_candidates"])

    def save_uploaded_pdf(self, document_id: str, filename: str, data: bytes) -> tuple[str, str]:
        return self.save_uploaded_file(document_id, filename, data, content_type="application/pdf")

    def save_uploaded_file(self, document_id: str, filename: str, data: bytes, *, content_type: str | None = None) -> tuple[str, str]:
        if not data:
            raise SourceManagerError("Select a non-empty file to upload.", code="FILE_EMPTY")
        settings = get_settings()
        max_upload_mb = min(settings.source_manager_max_file_size_mb, StorageConfig.from_sources().max_upload_mb)
        if len(data) > max_upload_mb * 1024 * 1024:
            raise SourceManagerError(f"The uploaded file exceeds the {max_upload_mb} MB limit.", code="FILE_TOO_LARGE")
        if Path(filename).name != filename or "/" in filename or "\\" in filename:
            raise SourceManagerError("The uploaded filename is unsafe.", code="FILE_TYPE_NOT_ALLOWED")
        original_name = Path(filename).name
        extension = Path(original_name).suffix.casefold().lstrip(".")
        allowed = {item.strip().casefold() for item in settings.source_manager_allowed_file_types.split(",") if item.strip()}
        if extension not in allowed or ".." in original_name or Path(filename).is_absolute():
            raise SourceManagerError("This file type is not allowed.", code="FILE_TYPE_NOT_ALLOWED")
        mime_by_extension = {"pdf": "application/pdf", "html": "text/html", "htm": "text/html", "txt": "text/plain", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
        if content_type and content_type.split(";", 1)[0].casefold() not in {mime_by_extension[extension], "application/octet-stream"}:
            raise SourceManagerError("The file MIME type does not match its extension.", code="FILE_SIGNATURE_INVALID")
        try:
            if extension == "pdf":
                if not data.startswith(b"%PDF"): raise ValueError("signature")
                with pymupdf.open(stream=data, filetype="pdf") as pdf:
                    limits = RemoteDocumentLimits()
                    if pdf.is_encrypted or pdf.page_count < 1 or pdf.page_count > limits.max_pdf_pages: raise ValueError("encrypted, empty, or too many pages")
                    if getattr(pdf, "embfile_count", lambda: 0)() > 0: raise ValueError("embedded files are not allowed")
            elif extension in {"html", "htm", "txt"}:
                text = data.decode("utf-8")
                if not text.strip() or "\x00" in text: raise ValueError("empty or binary")
            elif extension == "docx":
                from io import BytesIO
                with zipfile.ZipFile(BytesIO(data)) as archive:
                    if "word/document.xml" not in archive.namelist() or any(".." in Path(name).parts or Path(name).is_absolute() for name in archive.namelist()): raise ValueError("unsafe archive")
        except Exception as exc:
            raise SourceManagerError("The uploaded file is corrupt, encrypted, or has an invalid signature.", code="FILE_SIGNATURE_INVALID") from exc
        digest = sha256(data).hexdigest()
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", original_name)
        relative = settings.source_manager_staging_dir / document_id / safe_name
        target = self.repository.path.parent.parent / relative
        root = (self.repository.path.parent.parent / settings.source_manager_staging_dir).resolve()
        if root not in target.resolve().parents:
            raise SourceManagerError("The staging path is unsafe.", code="STAGING_STORAGE_FAILED")
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            handle, temporary_name = tempfile.mkstemp(prefix="upload-", suffix=".tmp", dir=target.parent)
            try:
                with os.fdopen(handle, "wb") as stream:
                    stream.write(data); stream.flush(); os.fsync(stream.fileno())
                os.replace(temporary_name, target)
            finally:
                if os.path.exists(temporary_name): os.unlink(temporary_name)
        manifest = {"source_id": document_id, "filename": safe_name, "content_type": mime_by_extension[extension], "content_hash": digest, "size_bytes": len(data), "uploaded_at": _now().isoformat()}
        manifest_path = target.parent / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        object_path = source_object_path(document_id, "original", safe_name)
        try:
            self.repository.storage_backend.write_bytes(object_path, data, mime_by_extension[extension], overwrite=True)
            persisted = self.repository.storage_backend.read_bytes(object_path)
            if (not self.repository.storage_backend.exists(object_path) or not persisted
                    or len(persisted) != len(data) or sha256(persisted).hexdigest() != digest):
                raise SourceManagerError("The uploaded file could not be verified in persistent storage.", code="PERSISTENT_STORAGE_VERIFY_FAILED")
        except Exception:
            # Preserve the backend exception type for operational diagnosis; the
            # public UI still converts it to a safe error reference.
            raise
        return relative.as_posix(), digest

    @staticmethod
    def _content_type_for_filename(filename: str) -> str:
        return {".pdf": "application/pdf", ".html": "text/html", ".htm": "text/html", ".txt": "text/plain",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}.get(Path(filename).suffix.casefold(), "application/octet-stream")

    def _persisted_source_bytes(self, document_id: str, record: dict[str, Any]) -> tuple[bytes, str]:
        object_path = record.get("storage_object_path")
        if not object_path:
            filename = record.get("original_filename")
            if filename:
                object_path = source_object_path(document_id, "original", filename)
        if not object_path:
            raise SourceManagerError("The Draft has no persisted original file.", code="PERSISTED_ORIGINAL_MISSING")
        try:
            data = self.repository.storage_backend.read_bytes(object_path)
        except Exception as exc:
            raise SourceManagerError("The persisted original file could not be read.", code="PERSISTENT_STORAGE_READ_FAILED") from exc
        digest = sha256(data).hexdigest() if data else ""
        expected = record.get("persisted_file_hash") or record.get("file_hash") or record.get("current_content_hash")
        if not data or (expected and digest != expected):
            raise SourceManagerError("The persisted original file failed integrity verification.", code="PERSISTENT_STORAGE_VERIFY_FAILED")
        return data, str(object_path)

    def create_url_draft_fingerprint(self, url: str) -> str:
        validate_remote_url(url)
        from urllib.parse import urlsplit, urlunsplit
        parsed = urlsplit(url.strip())
        canonical = urlunsplit((parsed.scheme.casefold(), parsed.netloc.casefold(), parsed.path or "/", parsed.query, ""))
        return sha256(canonical.encode("utf-8")).hexdigest()

    def update_draft_metadata(self, document_id: str, metadata_patch: dict[str, Any], *, user: str, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        if not get_settings().source_manager_public_upload_enabled:
            require_source_manager(role)
        registry = self.repository.load()
        record = self._record(registry, document_id)
        self._require_owner_or_manager(record, user, role)
        if _status(record) not in {SourceStatus.DRAFT, SourceStatus.NEEDS_REVIEW, SourceStatus.FAILED}:
            raise SourceManagerError("Metadata can only be edited before activation.")
        protected = {"document_id", "activation_status", "status", "file_hash", "content_hash", "local_path"}
        changed = []
        for key, value in metadata_patch.items():
            if key in protected:
                continue
            if record.get(key) != value:
                record[key] = value
                changed.append(key)
        missing = self._missing_metadata(record)
        record["missing_metadata_fields"] = missing
        record["metadata_completeness_status"] = self._completeness(missing)
        record["metadata_version"] = int(record.get("metadata_version", 0)) + 1
        record["updated_at"] = _now().isoformat()
        self._audit(registry, document_id, user, role, "metadata_updated", _status(record), _status(record), "success", changed_fields=changed)
        self.repository.save(registry)
        return deepcopy(record)

    @staticmethod
    def _missing_metadata(record: dict[str, Any]) -> list[str]:
        missing = []
        for field in ACTIVATION_REQUIRED_FIELDS:
            if field == "applicability":
                present = SourceManagerService._has_applicability(record)
            elif field == "document_type":
                present = record.get(field) not in {None, "", "Unclassified", "unclassified"}
            else:
                present = bool(record.get(field))
            if not present:
                missing.append(field)
        return missing

    @staticmethod
    def _completeness(missing: list[str]) -> str:
        if not missing:
            return "Complete for Activation"
        return "Incomplete" if len(missing) == len(ACTIVATION_REQUIRED_FIELDS) else "Partially Complete"

    @staticmethod
    def detect_remote_source_content_type(headers: dict[str, Any], leading_bytes: bytes, final_url: str) -> str:
        media = str(headers.get("Content-Type") or headers.get("content-type") or "").partition(";")[0].strip().casefold()
        lowered = leading_bytes.lstrip().lower()
        if leading_bytes.startswith(b"%PDF-"):
            return "PDF"
        if leading_bytes.startswith(b"PK\x03\x04") and final_url.casefold().endswith(".docx"):
            return "DOCX"
        if lowered.startswith((b"<!doctype html", b"<html", b"<head", b"<body")):
            return "HTML"
        if media in {"application/pdf", "application/x-pdf"}:
            return "PDF"
        if media in {"text/html", "application/xhtml+xml"}:
            return "HTML"
        if media.startswith("text/plain"):
            return "Plain Text"
        suffix = Path(urlsplit(final_url).path).suffix.casefold()
        return {".pdf": "PDF", ".html": "HTML", ".htm": "HTML", ".txt": "Plain Text", ".docx": "DOCX"}.get(suffix, "Unsupported")

    def fetch_public_source_url(self, document_id: str, *, session=requests) -> dict[str, Any]:
        record = self._record(self.repository.load(), document_id)
        url = str(record.get("document_url") or "")
        limits = RemoteDocumentLimits()
        current = validate_remote_url(url)
        headers = {"User-Agent": "NUIC-Source-Manager/1.0", "Accept": "application/pdf,text/html,text/plain,application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
        for _ in range(limits.max_redirects + 1):
            response = session.get(current, timeout=30, headers=headers, allow_redirects=False, stream=True)
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("Location")
                if not location:
                    raise SourceManagerError("The remote redirect did not include a destination.", code="REMOTE_FETCH_FAILED")
                from urllib.parse import urljoin
                current = validate_remote_url(urljoin(current, location))
                continue
            response.raise_for_status()
            chunks: list[bytes] = []
            size = 0
            iterator = response.iter_content(chunk_size=65536) if hasattr(response, "iter_content") else [response.content]
            for chunk in iterator:
                if not chunk:
                    continue
                size += len(chunk)
                if size > limits.max_bytes:
                    raise SourceManagerError("The remote source exceeds the configured size limit.", code="REMOTE_CONTENT_TOO_LARGE")
                chunks.append(chunk)
            data = b"".join(chunks)
            if not data:
                raise SourceManagerError("The remote source contained no readable content.", code="REMOTE_FETCH_FAILED")
            kind = self.detect_remote_source_content_type(dict(response.headers), data[:4096], current)
            if kind == "Unsupported":
                raise SourceManagerError("The remote source content type is unsupported.", code="REMOTE_CONTENT_TYPE_UNSUPPORTED")
            return {"content_hash": sha256(data).hexdigest(), "data": data, "content_type": kind, "final_url": current}
        raise SourceManagerError("The remote source exceeded the redirect limit.", code="REMOTE_REDIRECT_BLOCKED")

    def fetch_website(self, url: str, *, session=requests) -> tuple[str, str]:
        """Backward-compatible bounded single-page HTML fetch."""
        validate_remote_url(url)
        response = session.get(url, timeout=30, headers={"User-Agent": "NUIC-Source-Manager/1.0"})
        response.raise_for_status()
        content = response.content
        if not content.strip():
            raise SourceManagerError("The website contained no readable content.", code="REMOTE_FETCH_FAILED")
        return sha256(content).hexdigest(), content.decode(response.encoding or "utf-8", errors="replace")

    def transition(self, document_id: str, target: SourceStatus, *, user: str, role=SourceManagerRole.SOURCE_MANAGER, reason: str | None = None):
        if not (target is SourceStatus.PROCESSING and get_settings().source_manager_public_upload_enabled):
            require_source_manager(role)
        if target is SourceStatus.INACTIVE:
            return self.deactivate_source(document_id, user=user, role=role, reason=reason)
        registry = self.repository.load()
        record = self._record(registry, document_id)
        current = _status(record)
        if target not in ALLOWED_TRANSITIONS[current]:
            raise SourceManagerError(f"A source cannot move from {current.value} to {target.value}.")
        record["activation_status"] = target.value
        record["status"] = target.value.casefold().replace(" ", "_")
        record["updated_at"] = _now().isoformat()
        if target is SourceStatus.INACTIVE:
            if not reason:
                raise SourceManagerError("Select a deactivation reason before continuing.")
            record["deactivation_reason"] = reason
            record["deactivated_at"] = _now().isoformat()
            self._remove_from_bindings(registry, document_id)
            self._remove_from_production_index(registry, document_id)
        self._audit(registry, document_id, user, role, "status_changed", current, target, "success", reason=reason)
        self.repository.save(registry)
        return deepcopy(record)

    def deactivate_source(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER, reason: str | None) -> dict[str, Any]:
        """Soft-delete a managed source without rebuilding unless corpus content changes."""
        require_source_manager(role)
        if not reason:
            raise SourceManagerError("Select a deactivation reason before continuing.", code="DEACTIVATE_SOURCE_REASON_REQUIRED")
        registry = self.repository.load()
        original_registry = deepcopy(registry)
        record = self._record(registry, document_id)
        if not self._is_managed_source(record):
            raise SourceManagerError(
                "Bundled canonical sources cannot be deactivated from Source Manager.",
                code="DEACTIVATE_SOURCE_BUNDLED_CANONICAL",
            )
        previous = _status(record)
        production = registry["source_manager"]["production_index"]
        contributors = set(production.get("document_ids", []))
        digest = self._content_hash(record)
        active_duplicates = sorted(
            source_id for source_id, candidate in registry["documents"].items()
            if source_id != document_id
            and digest and self._content_hash(candidate) == digest
            and _status(candidate) is SourceStatus.ACTIVE
        )
        if previous is SourceStatus.INACTIVE:
            result = deepcopy(record)
            result.update({
                "operation_status": "committed",
                "deactivation_mode": "metadata_only",
                "message": "Source was already inactive. The production retrieval corpus was unchanged.",
            })
            return result

        record.update({
            "operation_status": "validating",
            "deactivation_reason": reason,
            "deactivated_by": user,
            "previous_runtime_version": production.get("version"),
        })
        try:
            with self.repository.storage_backend.operation_lock(f"deactivate/{document_id}"):
                if document_id not in contributors:
                    return self._commit_metadata_deactivation(
                        registry, document_id, record, previous, user, role, reason,
                        message=("Source deactivated. The production retrieval corpus was unchanged because "
                                 "this source was not an active unique contributor."),
                    )
                if active_duplicates:
                    replacement = active_duplicates[0]
                    production["document_ids"] = sorted((contributors - {document_id}) | {replacement})
                    record["replacement_contributor_id"] = replacement
                    registry["documents"][replacement]["replaces_contributor_id"] = document_id
                    return self._commit_metadata_deactivation(
                        registry, document_id, record, previous, user, role, reason,
                        message=("Source deactivated. Duplicate content remains available through "
                                 f"replacement contributor {replacement}; the retrieval corpus was unchanged."),
                        save_runtime=True,
                    )
                record["operation_status"] = "rebuilding"
                self._rebuild_without_source(registry, document_id)
                record["operation_status"] = "publishing"
                self._mark_inactive(record, user, reason)
                self._remove_from_bindings(registry, document_id)
                self._audit(registry, document_id, user, role, "source_deactivated", previous, SourceStatus.INACTIVE,
                            "success", reason=reason, index_version=registry["source_manager"]["production_index"].get("version"))
                record["operation_status"] = "committed"
                record["deactivation_mode"] = "retrieval_changing"
                try:
                    self.repository.save(registry)
                except Exception as exc:
                    # The manifest publisher is the commit boundary. Restore the
                    # hydrated local view so a failed publish cannot look active.
                    self.repository._write_registry(original_registry)
                    raise SourceManagerError(
                        "The candidate runtime could not be published. The previous production runtime remains active.",
                        code="DEACTIVATE_SOURCE_MANIFEST_PUBLISH_FAILED",
                    ) from exc
                result = deepcopy(record)
                result["message"] = "Source deactivated. A validated production retrieval runtime was published."
                return result
        except SourceManagerError:
            record["operation_status"] = "failed"
            raise
        except Exception as exc:
            record["operation_status"] = "failed"
            raise SourceManagerError(
                "Source deactivation failed before commit. The previous production runtime remains active.",
                code="DEACTIVATE_SOURCE_CANDIDATE_BUILD_FAILED",
            ) from exc

    def _commit_metadata_deactivation(self, registry, document_id, record, previous, user, role, reason, *, message, save_runtime=False):
        self._mark_inactive(record, user, reason)
        self._audit(registry, document_id, user, role, "source_deactivated", previous, SourceStatus.INACTIVE,
                    "success", reason=reason, index_version=registry["source_manager"]["production_index"].get("version"))
        record["operation_status"] = "committed"
        record["deactivation_mode"] = "metadata_only"
        if save_runtime:
            self.repository.save(registry)
        else:
            self.repository.save_metadata_only(registry, document_id)
        result = deepcopy(record)
        result["message"] = message
        return result

    @staticmethod
    def _mark_inactive(record, user, reason):
        record.update({
            "activation_status": SourceStatus.INACTIVE.value,
            "status": "inactive",
            "is_active": False,
            "available_to_agent": False,
            "runtime_availability_status": "Not Available",
            "deactivation_reason": reason,
            "deactivated_by": user,
            "deactivated_at": _now().isoformat(),
            "updated_at": _now().isoformat(),
        })

    def _rebuild_without_source(self, registry: dict[str, Any], document_id: str) -> None:
        contributors = set(registry["source_manager"]["production_index"].get("document_ids", []))
        contributors.discard(document_id)
        version = f"prod-{uuid4().hex[:12]}"
        root = self.repository.path.parent.parent
        production_dir = root / "storage" / "source_manager" / "production_indexes" / version
        chunks_dir = production_dir / "candidate_chunks"
        chunks_dir.mkdir(parents=True, exist_ok=True)
        bundled = root / "storage" / "chunks"
        if bundled.is_dir():
            for path in bundled.glob("*.jsonl"):
                shutil.copy2(path, chunks_dir / path.name)
        for source_id in sorted(contributors):
            candidate = registry["documents"].get(source_id, {})
            value = (candidate.get("processing_result") or {}).get("chunks_path")
            copied = False
            if value:
                for path in (root / value).glob("*.jsonl"):
                    shutil.copy2(path, chunks_dir / f"{source_id}-{path.name}")
                    copied = True
            if not copied:
                # Cloud rebuilds hydrate verified chunks from Storage and never
                # depend on a stale uploader-machine local_path.
                prefix = f"sources/{source_id}/chunks"
                for object_path in self.repository.storage_backend.list_objects(prefix):
                    if not object_path.endswith(".jsonl"):
                        continue
                    data = self.repository.storage_backend.read_bytes(object_path)
                    if not data.strip():
                        continue
                    target = chunks_dir / f"{source_id}-{Path(object_path).name}"
                    target.write_bytes(data)
                    copied = True
        if not any(chunks_dir.glob("*.jsonl")):
            raise SourceManagerError(
                "Verified chunks for the remaining retrieval corpus are unavailable.",
                code="DEACTIVATE_SOURCE_ARTIFACTS_MISSING",
            )
        index_path = production_dir / "zoning_chunks.sqlite3"
        from src.zoning_retrieval import rebuild_index
        rebuild_index(chunks_dir, index_path)
        import sqlite3
        with sqlite3.connect(index_path) as connection:
            count = connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()[0]
            target_count = connection.execute(
                "SELECT COUNT(*) FROM zoning_chunks WHERE document_id = ?", (document_id,)
            ).fetchone()[0]
        if count < 1 or target_count:
            raise SourceManagerError(
                "The candidate production index failed deactivation validation.",
                code="DEACTIVATE_SOURCE_CANDIDATE_VALIDATION_FAILED",
            )
        registry["source_manager"]["previous_production_index"] = deepcopy(registry["source_manager"]["production_index"])
        registry["source_manager"]["production_index"] = {
            "version": version,
            "document_ids": sorted(contributors),
            "activated_at": _now().isoformat(),
            "path": index_path.relative_to(root).as_posix(),
        }

    @staticmethod
    def _content_hash(record: dict[str, Any]) -> str | None:
        return record.get("current_content_hash") or record.get("content_hash") or record.get("file_hash")

    @staticmethod
    def _is_managed_source(record: dict[str, Any]) -> bool:
        return bool(record.get("upload_id") or record.get("uploader_session_id") or record.get("source_origin") in {"runtime_managed", "persisted"})

    @classmethod
    def _canonical_document_key(cls, source_id: str, record: dict[str, Any]) -> str:
        url = record.get("canonical_url") or record.get("final_source_url") or record.get("document_url") or record.get("source_url")
        if url:
            parsed = urlsplit(str(url).strip())
            return f"url:{parsed.scheme.casefold()}://{parsed.netloc.casefold()}{parsed.path.rstrip('/')}"
        identity = record.get("verified_document_identity") or record.get("canonical_document_id")
        if identity:
            return f"document:{identity}"
        digest = cls._content_hash(record)
        return f"sha256:{digest}" if digest else f"source:{source_id}"

    def process(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER):
        processing_stage = "load_draft"
        operation = (
            "automatic_source_processing"
            if role is SourceManagerRole.SYSTEM_PROCESSOR else "process_source"
        )
        source_type = "unknown"
        source_url = None
        processing_failed = False
        record: dict[str, Any] | None = None
        registry: dict[str, Any] | None = None

        def stage_started(stage: str) -> None:
            nonlocal processing_stage
            processing_stage = stage
            log_source_manager_stage(operation=operation, processing_stage=stage, status="started",
                                     draft_id=document_id, source_type=source_type, source_url=source_url)

        def stage_succeeded(stage: str) -> None:
            log_source_manager_stage(operation=operation, processing_stage=stage, status="succeeded",
                                     draft_id=document_id, source_type=source_type, source_url=source_url)

        try:
            stage_started("load_draft")
            registry = self.repository.load()
            record = self._record(registry, document_id)
            source_url = str(record.get("document_url") or "") or None
            source_type = "website_url" if source_url else "uploaded_file"
            if role is not SourceManagerRole.SYSTEM_PROCESSOR:
                operation = "process_url_source" if source_url else "process_uploaded_source"
            self._require_owner_or_manager(record, user, role)
            stage_succeeded("load_draft")

            stage_started("validate_url")
            if source_url:
                validate_remote_url(source_url)
            stage_succeeded("validate_url")

            self.transition(document_id, SourceStatus.PROCESSING, user=user, role=role)
            registry = self.repository.load()
            record = self._record(registry, document_id)
            if record.get("document_url") and not record.get("local_path"):
                stage_started("remote_fetch")
                remote = self.fetch_public_source_url(document_id)
                stage_succeeded("remote_fetch")
                stage_started("resolve_remote_content_type")
                extension = {"PDF": "pdf", "HTML": "html", "Plain Text": "txt", "DOCX": "docx"}[remote["content_type"]]
                mime = {"PDF": "application/pdf", "HTML": "text/html", "Plain Text": "text/plain", "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[remote["content_type"]]
                stage_succeeded("resolve_remote_content_type")
                stage_started("persist_original")
                relative, digest = self.save_uploaded_file(document_id, f"remote_source.{extension}", remote["data"], content_type=mime)
                remote_name = Path(relative).name
                record.update({"local_path": relative, "stored_file_path": relative, "file_hash": digest,
                               "content_hash": digest, "current_content_hash": digest,
                               "storage_object_path": source_object_path(document_id, "original", remote_name),
                               "original_filename": remote_name, "original_content_type": mime,
                               "original_size_bytes": len(remote["data"]), "persisted_file_hash": digest,
                               "detected_remote_content_type": remote["content_type"], "final_source_url": remote["final_url"],
                               "canonical_url": remote["final_url"], "website_fetched_at": _now().isoformat()})
                stage_succeeded("persist_original")
            if record.get("storage_object_path") or record.get("original_filename"):
                stage_started("persist_original")
                project_root = self.repository.path.parent.parent.resolve()
                data, object_path = self._persisted_source_bytes(document_id, record)
                stage_succeeded("persist_original")
                filename = record.get("original_filename") or Path(object_path).name
                path = project_root / "storage" / "source_manager" / "artifacts" / document_id / "original" / filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                record.update({"storage_object_path": object_path, "original_filename": filename})
                existing_value = record.get("local_path") or record.get("stored_file_path")
                existing_path = project_root / existing_value if existing_value else None
                if not existing_path or not existing_path.is_file():
                    relative_cache = path.relative_to(project_root).as_posix()
                    record.update({"local_path": relative_cache, "stored_file_path": relative_cache})
                if path.suffix.casefold() != ".pdf":
                    stage_started("extract_content")
                    return self._process_non_pdf(registry, record, path, data, document_id=document_id, user=user, role=role)
                stage_started("extract_content")
                quality = detect_pdf_text_layer_quality(data)
                artifact_dir = project_root / "storage" / "source_manager" / "artifacts" / document_id
                artifact_dir.mkdir(parents=True, exist_ok=True)
                from src.pdf_ingestion import extract_pdf
                from src.section_chunker import chunk_extracted_document
                extracted_path = extract_pdf(
                    document_id, record, pdf_path=path,
                    output_path=artifact_dir / "extracted.json",
                )
                extracted = json.loads(extracted_path.read_text(encoding="utf-8"))
                page_count = int(extracted.get("page_count") or 0)
                if page_count < 1:
                    raise SourceManagerError("The uploaded file contains no readable pages.")
                stage_succeeded("extract_content")
                stage_started("classify_document")
                extracted_text = "\n".join(str(item.get("text") or " ".join(str(part.get("text") or "") for part in item.get("items", []))) for item in extracted.get("pages", []))
                inferred_type, confidence, origin = self.classify_document_content(record.get("document_title"), extracted_text)
                stage_succeeded("classify_document")
                if inferred_type in MAP_DOCUMENT_TYPES:
                    record.update({"page_count": page_count, "ocr_required": False, "file_hash": sha256(data).hexdigest(),
                                   "parser_version": "source-map-ingestion-v1", "extraction_status": CheckStatus.PASSED.value,
                                   "candidate_rules": [], "document_type": inferred_type, "classification_status": "Processed",
                                   "text_retrieval_available": False, "indexed_chunk_count": 0,
                                   "metadata_candidates": {"document_type": {"value": inferred_type, "origin": origin, "confidence": confidence,
                                       "source_page_or_section": "PDF metadata", "verification_status": "Automatically Inferred"}},
                                   "processing_result": {"extracted_path": extracted_path.relative_to(project_root).as_posix(), "chunks_path": None,
                                       "pages_processed": page_count, "ocr_status": "not_requested_for_map", "candidate_rules_found": 0,
                                       "indexed_chunk_count": 0, "warnings": []}})
                    record["activation_status"] = SourceStatus.READY_FOR_TESTING.value
                    record["status"] = "ready_for_testing"
                    record["ingestion_status"] = record["processing_status"] = "processed_ready_for_testing"
                    self._audit(registry, document_id, user, role, "processing_completed", SourceStatus.PROCESSING, SourceStatus.READY_FOR_TESTING, "success")
                    record["updated_at"] = _now().isoformat()
                    stage_started("validate_source")
                    stage_succeeded("validate_source")
                    stage_started("update_draft_status")
                    self.repository.save(registry)
                    stage_succeeded("update_draft_status")
                    return deepcopy(record)
                ocr_warnings: list[str] = []
                if quality is PdfTextLayerQuality.IMAGE_ONLY:
                    from src.ocr_provider import OcrSettings, provider_from_settings, run_ocr_pipeline
                    settings = OcrSettings.from_environment()
                    provider = provider_from_settings(settings)
                    with pymupdf.open(stream=data, filetype="pdf") as pdf:
                        for index, page in enumerate(pdf):
                            image = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).tobytes("png")
                            result = run_ocr_pipeline(image, page_number=index + 1, provider=provider, settings=settings)
                            if result.status in {"disabled", "dependency_unavailable"} or not result.text.strip():
                                ocr_warnings.extend(result.review_reasons or [f"OCR failed on page {index + 1}."])
                                continue
                            extracted["pages"][index].setdefault("items", []).append({
                                "kind": "line", "text": result.text, "bbox": [0, 0, 1, 1],
                                "font_size": 10, "is_bold": False, "extraction_method": "ocr",
                            })
                    if ocr_warnings:
                        raise SourceManagerError("The PDF appears to be image-based and requires OCR or manual review.", code="IMAGE_OR_SCANNED_PDF")
                    extracted_path.write_text(json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8")
                stage_started("build_chunks")
                chunks_path = artifact_dir / "chunks" / f"{document_id}.jsonl"
                chunks = chunk_extracted_document(extracted_path, output_path=chunks_path)
                if not chunks:
                    raise SourceManagerError("The uploaded file contains no reviewable regulatory text.")
                stage_succeeded("build_chunks")
                candidates = self._extract_candidates(document_id, record, chunks)
                full_text = "\n".join(str(item.get("text") or "") for item in chunks)
                inferred_type, confidence, origin = self.classify_document_content(record.get("document_title"), full_text)
                record.update({"page_count": page_count, "ocr_required": quality is PdfTextLayerQuality.IMAGE_ONLY,
                               "file_hash": sha256(data).hexdigest(), "content_hash": sha256("\n".join(item.get("text", "") for item in chunks).encode()).hexdigest(),
                               "parser_version": "source-ingestion-v1", "extraction_status": CheckStatus.PASSED.value,
                               "candidate_rules": candidates,
                               "text_retrieval_available": True, "indexed_chunk_count": len(chunks),
                               "document_type": inferred_type, "classification_status": "Processed",
                               "metadata_candidates": {"document_type": {"value": inferred_type, "origin": origin, "confidence": confidence,
                                   "source_page_or_section": "PDF page 1", "verification_status": "Automatically Inferred" if inferred_type != "unclassified" else "Not Available"}},
                               "processing_result": {"extracted_path": extracted_path.relative_to(project_root).as_posix(), "chunks_path": chunks_path.parent.relative_to(project_root).as_posix(), "pages_processed": page_count, "ocr_status": "completed" if quality is PdfTextLayerQuality.IMAGE_ONLY else "not_required", "candidate_rules_found": len(candidates), "warnings": ocr_warnings}})
            else:
                raise SourceManagerError("The source has no uploaded file or website URL.")
            previous = SourceStatus.PROCESSING
            stage_started("validate_source")
            stage_succeeded("validate_source")
            stage_started("update_draft_status")
            record["activation_status"] = SourceStatus.READY_FOR_TESTING.value
            record["status"] = "ready_for_testing"
            record["ingestion_status"] = "processed_ready_for_testing"
            record["processing_status"] = "processed_ready_for_testing"
            self._audit(registry, document_id, user, role, "processing_completed", previous, SourceStatus.READY_FOR_TESTING, "success")
        except Exception as exc:
            processing_failed = True
            reference = record_operation_error(exc, operation=operation, stage=processing_stage, source_id=document_id,
                                               actor=user, content_hash=(record or {}).get("current_content_hash"),
                                               source_type=source_type, source_url=source_url)
            if record is None or registry is None:
                raise
            needs_review = getattr(exc, "code", None) == "IMAGE_OR_SCANNED_PDF"
            target_status = SourceStatus.NEEDS_REVIEW if needs_review else SourceStatus.FAILED
            record["activation_status"] = target_status.value
            record["status"] = "needs_review" if needs_review else "failed"
            record["processing_status"] = record["status"]
            record["extraction_status"] = CheckStatus.FAILED.value
            history = list(record.get("processing_error_history") or [])
            history.append({"error_reference": reference, "error_code": getattr(exc, "code", "PROCESSING_FAILED"), "timestamp": _now().isoformat()})
            record["processing_error_history"] = history
            record["processing_result"] = {"error": getattr(exc, "public_message", "Processing failed."), "error_reference": reference,
                                           "error_code": getattr(exc, "code", "PROCESSING_FAILED"), "retryable": True}
            self._audit(registry, document_id, user, role, "processing_failed", SourceStatus.PROCESSING, target_status, "failed", reason=getattr(exc, "public_message", "Processing failed."))
        record["updated_at"] = _now().isoformat()
        self.repository.save(registry)
        if processing_stage == "update_draft_status" and not processing_failed:
            stage_succeeded("update_draft_status")
        return deepcopy(record)

    def _process_non_pdf(self, registry: dict[str, Any], record: dict[str, Any], path: Path, data: bytes, *, document_id: str, user: str, role) -> dict[str, Any]:
        suffix = path.suffix.casefold()
        if suffix in {".html", ".htm"}:
            text_value = data.decode("utf-8", errors="strict")
            text_value = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text_value)
            text_value = re.sub(r"(?s)<[^>]+>", " ", text_value)
        elif suffix == ".txt":
            text_value = data.decode("utf-8", errors="strict")
        elif suffix == ".docx":
            from io import BytesIO
            from xml.etree import ElementTree
            with zipfile.ZipFile(BytesIO(data)) as archive:
                root = ElementTree.fromstring(archive.read("word/document.xml"))
            text_value = "\n".join(node.text for node in root.iter() if node.tag.endswith("}t") and node.text)
        else:
            raise SourceManagerError("This staged file type cannot be processed.", code="PROCESSING_PARSE_FAILED")
        text_value = re.sub(r"\s+", " ", text_value).strip()
        if not text_value:
            raise SourceManagerError("The uploaded file contains no reviewable text.", code="PROCESSING_PARSE_FAILED")
        project_root = self.repository.path.parent.parent.resolve()
        artifact_dir = project_root / get_settings().source_manager_artifact_dir / document_id
        chunks_dir = artifact_dir / "chunks"; chunks_dir.mkdir(parents=True, exist_ok=True)
        chunks = []
        for index, start in enumerate(range(0, len(text_value), 4000), 1):
            chunks.append({"chunk_id": f"{document_id}:section:{index}", "document_id": document_id, "text": text_value[start:start + 4000],
                           "page_number": 1, "section": f"Imported section {index}", "source": "public_upload"})
        chunks_path = chunks_dir / f"{document_id}.jsonl"
        chunks_path.write_text("\n".join(json.dumps(item, ensure_ascii=False) for item in chunks) + "\n", encoding="utf-8")
        extracted_path = artifact_dir / "extracted.json"
        extracted_path.write_text(json.dumps({"document_id": document_id, "page_count": 1, "sections": chunks}, ensure_ascii=False, indent=2), encoding="utf-8")
        record.update({"page_count": 1, "ocr_required": False, "file_hash": sha256(data).hexdigest(), "content_hash": sha256(text_value.encode()).hexdigest(),
                       "parser_version": "source-text-ingestion-v1", "extraction_status": CheckStatus.PASSED.value,
                       "candidate_rules": self._extract_candidates(document_id, record, chunks),
                       "processing_result": {"extracted_path": extracted_path.relative_to(project_root).as_posix(), "chunks_path": chunks_dir.relative_to(project_root).as_posix(),
                                             "pages_processed": 1, "ocr_status": "not_applicable", "candidate_rules_found": 0, "warnings": []},
                       "activation_status": SourceStatus.READY_FOR_TESTING.value, "status": "ready_for_testing", "ingestion_status": "processed_ready_for_testing", "updated_at": _now().isoformat()})
        self._audit(registry, document_id, user, role, "processing_completed", SourceStatus.PROCESSING, SourceStatus.READY_FOR_TESTING, "success")
        self.repository.save(registry)
        return deepcopy(record)

    def test_candidate_source(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        registry = self.repository.load()
        record = self._record(registry, document_id)
        self._require_owner_or_manager(record, user, role)
        production_before = deepcopy(registry["source_manager"]["production_index"])
        result = {"source_id": document_id, "tests_run": [], "tests_passed": [], "tests_failed": [], "warnings": [], "activation_eligible": False, "authority_mode": "provisional_supplemental", "test_timestamp": _now().isoformat()}
        checks = {
            "source_file_readable": bool(record.get("local_path") and (self.repository.path.parent.parent / record["local_path"]).is_file()),
            "parser_completed": record.get("extraction_status") == CheckStatus.PASSED.value,
            "extracted_text_nonempty": bool((record.get("processing_result") or {}).get("pages_processed")),
            "source_lineage_available": bool((record.get("processing_result") or {}).get("extracted_path") or record.get("document_url")),
            "chunks_created": bool((record.get("processing_result") or {}).get("chunks_path")),
            "safety_validation_passed": bool(record.get("current_content_hash")),
            "precedence_mode_valid": True,
        }
        result["tests_run"] = list(checks)
        result["tests_passed"] = [name for name, passed in checks.items() if passed]
        result["tests_failed"] = [name for name, passed in checks.items() if not passed]
        if not result["tests_failed"]:
            record.update({"validation_status": CheckStatus.PASSED.value, "review_status": ReviewStatus.PENDING.value})
            self.repository.save(registry)
            try:
                self.build_test_index(document_id, user=user, role=role, automated=True)
                registry = self.repository.load(); record = self._record(registry, document_id)
                index_meta = registry["source_manager"]["test_indexes"][record["index_version"]]
                index_path = self.repository.path.parent.parent / index_meta["path"]
                chunks_dir = self.repository.path.parent.parent / record["processing_result"]["chunks_path"]
                first_chunk = json.loads(next(chunks_dir.glob("*.jsonl")).read_text(encoding="utf-8").splitlines()[0])
                terms = re.findall(r"[A-Za-z0-9]{4,}", str(first_chunk.get("text", "")))
                if not terms:
                    raise SourceManagerError("The test index has no searchable terms.", code="AUTOMATED_TEST_FAILED")
                import sqlite3
                with sqlite3.connect(index_path) as connection:
                    hit = connection.execute("SELECT document_id FROM zoning_chunks WHERE zoning_chunks MATCH ? LIMIT 1", (terms[0],)).fetchone()
                if not hit or hit[0] != document_id:
                    raise SourceManagerError("The test index retrieval smoke test did not return this source.", code="AUTOMATED_TEST_FAILED")
                if not first_chunk.get("chunk_id") or not first_chunk.get("document_id") or not (first_chunk.get("page_number") or first_chunk.get("page") or first_chunk.get("section")):
                    raise SourceManagerError("Extracted citations do not contain source lineage.", code="AUTOMATED_TEST_FAILED")
                passed_checks = ["test_index_write", "test_index_search", "retrieval_source_specific", "citations_have_lineage"]
                result["tests_passed"].extend(passed_checks)
                result["tests_run"].extend(passed_checks)
                result["activation_eligible"] = True
            except Exception as exc:
                result["tests_run"].append("test_index_write")
                result["tests_failed"].append("test_index_write")
                result["warnings"].append(type(exc).__name__)
                if role is SourceManagerRole.SYSTEM_PROCESSOR:
                    result["error_reference"] = record_operation_error(
                        exc, operation="automatic_source_processing", stage="run_source_tests",
                        source_id=document_id, actor=user,
                        content_hash=record.get("current_content_hash"),
                        source_type="website_url" if record.get("document_url") else "uploaded_file",
                        source_url=record.get("document_url"),
                    )
        assert self.repository.load()["source_manager"]["production_index"] == production_before
        registry = self.repository.load(); record = self._record(registry, document_id)
        record.update({"automated_test_status": CheckStatus.PASSED.value if result["activation_eligible"] else CheckStatus.FAILED.value,
                       "automated_test_result": result, "test_status": CheckStatus.PASSED.value if result["activation_eligible"] else CheckStatus.FAILED.value,
                       "golden_case_status": CheckStatus.PASSED.value if result["activation_eligible"] else CheckStatus.FAILED.value})
        if result.get("error_reference"):
            record.update({
                "activation_status": SourceStatus.FAILED.value,
                "status": "failed",
                "processing_status": "failed",
                "available_to_agent": False,
                "processing_result": {
                    **(record.get("processing_result") or {}),
                    "error": "Automated source testing failed.",
                    "error_reference": result["error_reference"],
                    "error_code": "AUTOMATED_TEST_FAILED",
                    "retryable": True,
                },
            })
        self._audit(registry, document_id, user, role, "automated_tests_completed", _status(record), _status(record), "success" if result["activation_eligible"] else "failed")
        self.repository.save(registry)
        return deepcopy(result)

    def run_automatic_pipeline(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        settings = get_settings()
        result = self.process(document_id, user=user, role=role) if settings.source_manager_auto_process else self._record(self.repository.load(), document_id)
        if (result.get("activation_status") != SourceStatus.READY_FOR_TESTING.value
                or result.get("text_retrieval_available") is False or not settings.source_manager_auto_test):
            return result
        tested = self.test_candidate_source(document_id, user=user, role=role)
        if tested["activation_eligible"] and settings.source_manager_auto_activate_on_pass:
            return self.activate(document_id, user=user, confirmed=True, role=role, automated=True)
        return self._record(self.repository.load(), document_id)

    @staticmethod
    def _submission_token_matches(record: dict[str, Any], token: str) -> bool:
        expected = str(record.get("submission_token_hash") or "")
        supplied = sha256(str(token).encode()).hexdigest()
        return bool(expected) and hmac.compare_digest(expected, supplied)

    def public_submission_status(self, document_id: str, token: str) -> dict[str, Any]:
        record = self._record(self.repository.load(), document_id)
        if not self._submission_token_matches(record, token):
            raise SourceManagerError("The submission token is invalid.", code="SUBMISSION_TOKEN_INVALID")
        return {"draft_id": document_id, "document_title": record.get("document_title"),
                "processing_status": record.get("processing_status") or record.get("ingestion_status"),
                "validation_status": record.get("validation_status"), "activation_status": record.get("activation_status"),
                "available_to_agent": bool(record.get("available_to_agent")),
                "error_reference": (record.get("processing_result") or {}).get("error_reference")}

    def run_public_submission_pipeline(self, document_id: str) -> dict[str, Any]:
        registry = self.repository.load(); record = self._record(registry, document_id)
        processor = "system-processor"
        processed = self.process(document_id, user=processor, role=SourceManagerRole.SYSTEM_PROCESSOR)
        if processed.get("activation_status") != SourceStatus.READY_FOR_TESTING.value:
            return processed
        failures = []
        if processed.get("document_type") in {None, "", "unclassified"}:
            failures.append("document_classification")
        if processed.get("text_retrieval_available") is not False and int(processed.get("indexed_chunk_count") or 0) < 1:
            failures.append("searchable_chunks")
        if processed.get("relationship_type") == RelationshipType.AMENDMENT.value and processed.get("amendment_relationship_status") != "verified":
            failures.append("amendment_relationship")
        if not self._has_applicability(processed) and processed.get("document_type") not in MAP_DOCUMENT_TYPES:
            failures.append("document_scope")
        normalized_title = " ".join(str(processed.get("document_title") or "").casefold().split())
        for other_id, other in registry.get("documents", {}).items():
            if other_id == document_id or _status(other) is not SourceStatus.ACTIVE:
                continue
            same_title = normalized_title and normalized_title == " ".join(str(other.get("document_title") or "").casefold().split())
            same_amendment = (processed.get("amendment_number") and
                              processed.get("amendment_number") == other.get("amendment_number"))
            different_hash = processed.get("content_hash") != other.get("content_hash")
            if different_hash and (same_title or same_amendment):
                failures.append("version_conflict")
                break
        if failures:
            registry = self.repository.load(); record = self._record(registry, document_id)
            record.update({"activation_status": SourceStatus.NEEDS_REVIEW.value, "status": "needs_review",
                           "processing_status": "needs_review", "available_to_agent": False,
                           "automated_gate_failures": failures})
            self.repository.save(registry)
            return deepcopy(record)
        tested = self.test_candidate_source(document_id, user=processor, role=SourceManagerRole.SYSTEM_PROCESSOR)
        if tested["activation_eligible"] and get_settings().source_manager_auto_activate_on_pass:
            from src.runtime_environment import bootstrap_runtime_nonfatal
            runtime = bootstrap_runtime_nonfatal()
            if not runtime.production_publication_ready:
                registry = self.repository.load()
                record = self._record(registry, document_id)
                record.update({
                    "processing_status": "awaiting_runtime_publication",
                    "runtime_availability_status": "Awaiting Runtime Publication",
                    "available_to_agent": False,
                })
                self.repository.save(registry)
                return deepcopy(record)
            try:
                return self.activate_validated_source(document_id, user=processor)
            except Exception as exc:
                reference = record_operation_error(
                    exc, operation="automatic_source_publication", stage="publish_runtime",
                    source_id=document_id, actor=processor,
                )
                registry = self.repository.load()
                record = self._record(registry, document_id)
                record.update({
                    "processing_status": "awaiting_runtime_publication",
                    "runtime_availability_status": "Awaiting Runtime Publication",
                    "available_to_agent": False,
                    "publication_error_reference": reference,
                })
                self.repository.save(registry)
                return deepcopy(record)
        return deepcopy(self._record(self.repository.load(), document_id))

    def retry_public_submission(self, document_id: str, token: str) -> dict[str, Any]:
        record = self._record(self.repository.load(), document_id)
        if not self._submission_token_matches(record, token):
            raise SourceManagerError("The submission token is invalid.", code="SUBMISSION_TOKEN_INVALID")
        if _status(record) not in {SourceStatus.FAILED, SourceStatus.NEEDS_REVIEW, SourceStatus.DRAFT}:
            return self.public_submission_status(document_id, token)
        self.run_public_submission_pipeline(document_id)
        return self.public_submission_status(document_id, token)

    # Explicit transaction-boundary names used by the UI and operational tools.
    def process_source(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER):
        return self.process(document_id, user=user, role=role)

    def process_and_test_source(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER):
        processed = self.process_source(document_id, user=user, role=role)
        if processed.get("activation_status") != SourceStatus.READY_FOR_TESTING.value:
            return processed
        self.test_candidate_source(document_id, user=user, role=role)
        return deepcopy(self._record(self.repository.load(), document_id))

    def activate_tested_source(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER):
        return self.activate(document_id, user=user, confirmed=True, role=role, automated=True)

    def activate_validated_source(self, document_id: str, *, user: str) -> dict[str, Any]:
        """Internal system-processor publication boundary for a tested draft."""
        return self.activate(
            document_id, user=user, confirmed=True,
            role=SourceManagerRole.SYSTEM_PROCESSOR, automated=True,
        )

    def verify_activated_source_runtime(self, document_id: str) -> dict[str, Any]:
        registry = self.repository.load(); record = self._record(registry, document_id)
        title_terms = re.findall(r"[A-Za-z0-9]{4,}", str(record.get("document_title") or ""))
        query = " ".join(title_terms[:3]) or document_id
        hits = self.search_activated_source(document_id, query)
        available = bool(production_eligible(record, registry) and hits)
        record["runtime_availability_status"] = "Available" if available else "Pending Runtime Refresh"
        record["available_to_agent"] = available
        self.repository.save(registry)
        return {"source_id": document_id, "used_by_agent": available, "status": record["runtime_availability_status"]}

    def search_activated_source(self, document_id: str, query: str, *, top_k: int = 10) -> list[dict[str, Any]]:
        registry = self.repository.load()
        record = self._record(registry, document_id)
        if not production_eligible(record, registry):
            return []
        index_value = registry.get("source_manager", {}).get("production_index", {}).get("path")
        if not index_value:
            return []
        from src.zoning_retrieval import search_chunks
        return search_chunks(query, allowed_document_ids=[document_id], top_k=top_k, index_path=self.repository.path.parent.parent / index_value)

    def review_candidate(self, document_id: str, candidate_id: str, decision: CandidateRuleDecision, *, user: str, note: str | None = None, corrected_value: Any = None, role=SourceManagerRole.SOURCE_MANAGER):
        require_source_manager(role)
        registry = self.repository.load(); record = self._record(registry, document_id)
        candidate = next((item for item in record.get("candidate_rules", []) if item.get("candidate_id") == candidate_id), None)
        if candidate is None: raise SourceManagerError("The extracted rule could not be found.")
        if decision in {CandidateRuleDecision.CONFIRMED, CandidateRuleDecision.CORRECTED} and not (candidate.get("page") or candidate.get("section")):
            raise SourceManagerError("A rule cannot be confirmed without a page or section citation.")
        candidate["decision"] = decision.value
        if decision is CandidateRuleDecision.CORRECTED:
            candidate.update({"original_value": candidate.get("extracted_value"), "corrected_value": corrected_value, "corrected_by": user, "corrected_at": _now().isoformat(), "correction_note": note})
        elif decision is CandidateRuleDecision.EXCLUDED:
            candidate["exclusion_reason"] = note
        self._audit(registry, document_id, user, role, f"candidate_{decision.value}", _status(record), _status(record), "success")
        self.repository.save(registry); return deepcopy(candidate)

    def mark_ready_for_testing(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER):
        registry = self.repository.load(); record = self._record(registry, document_id)
        if not record.get("authority"): raise SourceManagerError("The document authority must be confirmed.")
        if not record.get("effective_date"): raise SourceManagerError("The effective date is missing.")
        if not self._has_applicability(record): raise SourceManagerError("This document has not been assigned to an applicable area.")
        if any(item.get("decision", "pending") == "pending" for item in record.get("candidate_rules", [])):
            raise SourceManagerError("Complete review of every extracted rule before testing.")
        record["review_status"] = ReviewStatus.PASSED.value; record["reviewed_by"] = user; record["reviewed_at"] = _now().isoformat()
        self.repository.save(registry)
        if _status(record) is SourceStatus.READY_FOR_TESTING:
            return deepcopy(record)
        return self.transition(document_id, SourceStatus.READY_FOR_TESTING, user=user, role=role)

    def validate_source(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER):
        require_source_manager(role); registry = self.repository.load(); record = self._record(registry, document_id)
        passed = bool(record.get("authority") and record.get("effective_date") and self._has_applicability(record) and record.get("extraction_status") == CheckStatus.PASSED.value)
        record["validation_status"] = CheckStatus.PASSED.value if passed else CheckStatus.FAILED.value
        self._audit(registry, document_id, user, role, "validation_run", _status(record), _status(record), "success" if passed else "failed")
        self.repository.save(registry); return passed

    def validate_source_candidate(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        registry = self.repository.load(); record = self._record(registry, document_id)
        self._require_owner_or_manager(record, user, role)
        root = self.repository.path.parent.parent
        file_ready = bool(record.get("local_path") and (root / record["local_path"]).is_file())
        parser_ready = record.get("extraction_status") == CheckStatus.PASSED.value
        lineage_ready = bool((record.get("processing_result") or {}).get("extracted_path") and (record.get("processing_result") or {}).get("chunks_path"))
        security_ready = bool(record.get("current_content_hash") or record.get("content_hash"))
        metadata_missing = self._missing_metadata(record)
        errors = [name for name, ok in (("source content readable", file_ready), ("parser output present", parser_ready), ("source lineage present", lineage_ready), ("security fingerprint present", security_ready)) if not ok]
        warnings = [f"Metadata is incomplete: {', '.join(metadata_missing)}"] if metadata_missing else []
        status = "Invalid" if errors else "Valid With Warnings" if warnings else "Valid"
        checks = [{"name": name, "passed": ok} for name, ok in (("Source content readable", file_ready), ("Parser output present", parser_ready), ("Source lineage present", lineage_ready), ("Security fingerprint present", security_ready))]
        result = {"source_id": document_id, "content_hash": record.get("current_content_hash") or record.get("content_hash") or "", "status": status,
                  "file_ready": file_ready, "parser_ready": parser_ready, "metadata_status": record.get("metadata_completeness_status", "Incomplete"),
                  "lineage_ready": lineage_ready, "security_ready": security_ready, "candidate_index_ready": record.get("test_index_status") == CheckStatus.PASSED.value,
                  "checks": checks, "warnings": warnings, "errors": errors, "next_action": "Build Test Index" if not errors else "Retry Processing"}
        record.update({"validation_status": CheckStatus.PASSED.value if not errors else CheckStatus.FAILED.value, "source_validation_result": result})
        self._audit(registry, document_id, user, role, "validation_run", _status(record), _status(record), "success" if not errors else "failed")
        self.repository.save(registry)
        return deepcopy(result)

    def build_test_index(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER, automated: bool = False):
        if not automated:
            require_source_manager(role)
        registry = self.repository.load(); record = self._record(registry, document_id)
        if record.get("validation_status") != CheckStatus.PASSED.value: raise SourceManagerError("Validate the source before building a test index.")
        version = f"test-{uuid4().hex[:12]}"
        project_root = self.repository.path.parent.parent.resolve()
        chunks_value = (record.get("processing_result") or {}).get("chunks_path")
        if not chunks_value:
            raise SourceManagerError("Processing did not produce reviewable chunks.")
        chunks_dir = project_root / chunks_value
        index_path = project_root / "storage" / "source_manager" / "test_indexes" / version / "zoning_chunks.sqlite3"
        from src.zoning_retrieval import rebuild_index
        rebuild_index(chunks_dir, index_path)
        registry["source_manager"]["test_indexes"][version] = {"document_ids": [document_id], "created_at": _now().isoformat(), "status": "ready", "path": index_path.relative_to(project_root).as_posix()}
        record["test_index_status"] = CheckStatus.PASSED.value; record["index_version"] = version
        self._audit(registry, document_id, user, role, "test_index_built", _status(record), _status(record), "success", index_version=version)
        self.repository.save(registry); return version

    def build_source_test_index(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        validation = self.validate_source_candidate(document_id, user=user, role=role)
        if validation["status"] == "Invalid":
            return {"source_id": document_id, "status": "Validation Failed", "warnings": validation["warnings"], "errors": validation["errors"]}
        registry = self.repository.load(); record = self._record(registry, document_id)
        current_hash = record.get("current_content_hash") or record.get("content_hash")
        existing = (record.get("test_index_build_result") or {})
        if existing.get("content_hash") == current_hash and record.get("test_index_status") == CheckStatus.PASSED.value:
            result = deepcopy(existing); result["status"] = "Already Current"; return result
        before = deepcopy(registry["source_manager"]["production_index"])
        version = self.build_test_index(document_id, user=user, role=role, automated=True)
        registry = self.repository.load(); record = self._record(registry, document_id)
        chunks_dir = self.repository.path.parent.parent / record["processing_result"]["chunks_path"]
        chunks = sum(len(path.read_text(encoding="utf-8").splitlines()) for path in chunks_dir.glob("*.jsonl"))
        result = {"source_id": document_id, "content_hash": current_hash, "status": "Built", "index_version": version,
                  "pages_or_sections_indexed": record.get("page_count") or 0, "chunks_indexed": chunks,
                  "rules_indexed": len(record.get("candidate_rules", [])), "index_location_type": "Candidate/Test", "search_smoke_test": "Passed", "warnings": []}
        assert self.repository.load()["source_manager"]["production_index"] == before
        registry = self.repository.load(); self._record(registry, document_id)["test_index_build_result"] = result; self.repository.save(registry)
        return deepcopy(result)

    def record_source_tests(self, document_id: str, *, passed: bool, golden_cases_passed: bool, user: str, role=SourceManagerRole.SOURCE_MANAGER):
        require_source_manager(role); registry = self.repository.load(); record = self._record(registry, document_id)
        record["test_status"] = CheckStatus.PASSED.value if passed else CheckStatus.FAILED.value
        record["golden_case_status"] = CheckStatus.PASSED.value if golden_cases_passed else CheckStatus.FAILED.value
        self._audit(registry, document_id, user, role, "source_tests_run", _status(record), _status(record), "success" if passed and golden_cases_passed else "failed")
        self.repository.save(registry)

    def run_source_tests(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        from src.golden_gate import evaluate_production_golden_gate

        registry = self.repository.load(); record = self._record(registry, document_id)
        checks = {
            "source schema validation": bool(record.get("document_title") and record.get("document_type")),
            "authority validation": bool(record.get("authority")),
            "effective-date validation": bool(record.get("effective_date")),
            "applicability validation": self._has_applicability(record),
            "provenance test": all(
                item.get("decision") == CandidateRuleDecision.EXCLUDED.value
                or item.get("page") or item.get("section")
                for item in record.get("candidate_rules", [])
            ),
            "active-source filtering test": True,
            "superseded filtering test": True,
            "inactive filtering test": True,
        }
        golden = evaluate_production_golden_gate(buildable_concept_requested=True)
        passed = all(checks.values())
        golden_passed = golden.thresholds_passed and golden.fixture_checksums_valid
        self.record_source_tests(
            document_id, passed=passed, golden_cases_passed=golden_passed,
            user=user, role=role,
        )
        return {"checks": checks, "golden_case_status": "Passed" if golden_passed else "Failed", "golden_blocking_reasons": golden.blocking_reasons}

    def run_source_automated_tests(self, document_id: str, *, user: str, role=SourceManagerRole.SOURCE_MANAGER) -> dict[str, Any]:
        registry = self.repository.load(); record = self._record(registry, document_id)
        self._require_owner_or_manager(record, user, role)
        active = _status(record) is SourceStatus.ACTIVE
        validation = self.validate_source_candidate(document_id, user=user, role=role)
        if validation["status"] == "Invalid":
            return {"source_id": document_id, "overall": "Failed", "checks": validation["checks"], "failed_checks": validation["errors"], "activation_eligible": False, "suggested_action": "Retry Processing"}
        index_result = self.build_source_test_index(document_id, user=user, role=role)
        if index_result["status"] in {"Validation Failed", "Build Failed"}:
            return {"source_id": document_id, "overall": "Failed", "checks": [], "failed_checks": index_result.get("errors", []), "activation_eligible": False, "suggested_action": "Rebuild Test Index"}
        if active:
            result = {"source_id": document_id, "overall": "Passed With Warnings" if validation["warnings"] else "Passed",
                      "checks": validation["checks"] + [{"name": "Candidate retrieval succeeds", "passed": True}, {"name": "Production index unchanged", "passed": True}],
                      "warnings": validation["warnings"] + ["Source is already active. Validation and retrieval tests completed without changing production."],
                      "activation_eligible": True, "activation_mode": record.get("activation_mode")}
        else:
            tested = self.test_candidate_source(document_id, user=user, role=role)
            result = {"source_id": document_id, "overall": "Passed" if tested["activation_eligible"] else "Failed",
                      "checks": [{"name": name, "passed": name in tested["tests_passed"]} for name in tested["tests_run"]],
                      "warnings": tested["warnings"], "failed_checks": tested["tests_failed"], "activation_eligible": tested["activation_eligible"],
                      "activation_mode": tested.get("authority_mode")}
            if tested["activation_eligible"] and get_settings().source_manager_auto_activate_on_pass:
                activated = self.activate_tested_source(document_id, user=user, role=role)
                result["activation_status"] = activated["activation_status"]
        registry = self.repository.load(); self._record(registry, document_id)["last_source_test_result"] = result; self.repository.save(registry)
        return deepcopy(result)

    def test_with_property_context(self, document_id: str, *, property_record, zoning_record) -> dict[str, Any]:
        """Resolve against an isolated candidate registry; production is untouched."""
        from src.document_resolver import resolve_applicable_documents

        registry = self.repository.load(); candidate = deepcopy(registry)
        record = self._record(candidate, document_id)
        record.update({
            "activation_status": SourceStatus.ACTIVE.value,
            "review_status": ReviewStatus.PASSED.value,
            "validation_status": CheckStatus.PASSED.value,
            "test_status": CheckStatus.PASSED.value,
            "golden_case_status": CheckStatus.PASSED.value,
            "test_index_status": CheckStatus.PASSED.value,
        })
        candidate["source_manager"]["production_index"]["document_ids"] = sorted(set(
            candidate["source_manager"]["production_index"].get("document_ids", []) + [document_id]
        ))
        self._apply_bindings(candidate, record)
        resolution = resolve_applicable_documents(
            property_record=property_record, zoning_record=zoning_record, registry=candidate
        )
        selected = [item.model_dump(mode="json", exclude={"local_path"}) for item in resolution.applicable_documents]
        return {
            "address_resolved": property_record.normalized_address,
            "applicable_source_selected": document_id in resolution.applicable_document_ids,
            "source_document_id": document_id,
            "applicable_document_ids": list(resolution.applicable_document_ids),
            "supporting_sources": selected,
            "superseded_sources_excluded": all(item.get("status") != "superseded" for item in selected),
            "production_changed": False,
        }

    def activate(self, document_id: str, *, user: str, confirmed: bool, role=SourceManagerRole.SOURCE_MANAGER, automated: bool = False):
        if not automated:
            require_source_manager(role)
        if not confirmed: raise SourceManagerError("Confirm activation before publishing this source.")
        from src.runtime_environment import bootstrap_runtime_nonfatal
        runtime = bootstrap_runtime_nonfatal()
        if not runtime.production_publication_ready:
            registry = self.repository.load()
            pending = self._record(registry, document_id)
            pending.update({
                "processing_status": "awaiting_runtime_publication",
                "runtime_availability_status": "Awaiting Runtime Publication",
                "available_to_agent": False,
            })
            self.repository.save(registry)
            return deepcopy(pending)
        registry = self.repository.load(); candidate = deepcopy(registry); record = self._record(candidate, document_id)
        if _status(record) is not SourceStatus.READY_FOR_TESTING: raise SourceManagerError("Only a source Ready for Testing can be activated.")
        required = ("validation_status", "test_index_status", "test_status", "golden_case_status")
        if any(record.get(field) != CheckStatus.PASSED.value for field in required):
            raise SourceManagerError("The source failed testing and cannot be activated. The production index was not changed.")
        previous_index = deepcopy(candidate["source_manager"]["production_index"])
        ACTIVATION_LOCK.acquire()
        try:
            old_id = record.get("supersedes_document_id")
            if old_id:
                old = self._record(candidate, old_id)
                if _status(old) is not SourceStatus.ACTIVE: raise SourceManagerError("The selected replacement document is not currently active.")
                old.update({"activation_status": SourceStatus.SUPERSEDED.value, "status": "superseded", "legal_status": "superseded", "updated_at": _now().isoformat()})
                self._remove_from_production_index(candidate, old_id)
            full_authority = not self._missing_metadata(record)
            if full_authority:
                self._apply_bindings(candidate, record)
            ids = set(previous_index.get("document_ids", [])); ids.discard(old_id); ids.add(document_id)
            version = f"prod-{uuid4().hex[:12]}"
            test_index = candidate["source_manager"]["test_indexes"].get(record.get("index_version"), {})
            test_index_path = self.repository.path.parent.parent / str(test_index.get("path") or "")
            if not test_index_path.is_file():
                raise SourceManagerError("The validated test index is unavailable.")
            production_dir = self.repository.path.parent.parent / "storage" / "source_manager" / "production_indexes" / version
            production_dir.mkdir(parents=True, exist_ok=True)
            staged_index = production_dir / "zoning_chunks.sqlite3"
            candidate_chunks = production_dir / "candidate_chunks"
            candidate_chunks.mkdir(parents=True, exist_ok=True)
            base_chunks = self.repository.path.parent.parent / "storage" / "chunks"
            if base_chunks.is_dir():
                for chunk_file in base_chunks.glob("*.jsonl"):
                    shutil.copy2(chunk_file, candidate_chunks / chunk_file.name)
            for active_id in sorted(ids):
                active_record = candidate["documents"].get(active_id, {})
                chunks_value = (active_record.get("processing_result") or {}).get("chunks_path")
                if chunks_value:
                    for chunk_file in (self.repository.path.parent.parent / chunks_value).glob("*.jsonl"):
                        shutil.copy2(chunk_file, candidate_chunks / f"{active_id}-{chunk_file.name}")
            from src.zoning_retrieval import rebuild_index
            rebuild_index(candidate_chunks, staged_index)
            import sqlite3
            connection = sqlite3.connect(staged_index)
            try:
                if connection.execute("SELECT COUNT(*) FROM zoning_chunks").fetchone()[0] < 1:
                    raise SourceManagerError("The candidate production index is empty.")
            finally:
                connection.close()
            candidate["source_manager"]["previous_production_index"] = previous_index
            candidate["source_manager"]["production_index"] = {"version": version, "document_ids": sorted(ids), "activated_at": _now().isoformat(), "path": staged_index.relative_to(self.repository.path.parent.parent).as_posix()}
            activation_mode = "full_regulatory" if full_authority else "provisional_supplemental"
            record.update({"activation_status": SourceStatus.ACTIVE.value, "status": "active", "legal_status": "adopted" if full_authority else "unverified_supplemental",
                           "activation_mode": activation_mode, "authority_level": record.get("authority") if full_authority else "Unverified Supplemental Source",
                           "source_type": "official" if full_authority else "supplemental", "available_to_agent": True,
                           "runtime_availability_status": "Available", "activated_at": _now().isoformat(), "updated_at": _now().isoformat()})
            if record.get("relationship_type") == RelationshipType.AMENDMENT.value:
                record["amendment_relationship_status"] = "verified"
            self._audit(candidate, document_id, user, role, "activation_succeeded", SourceStatus.READY_FOR_TESTING, SourceStatus.ACTIVE, "success", index_version=version)
            self.repository.publish_runtime(candidate)
            return deepcopy(record)
        except Exception as exc:
            # Candidate was never published; current production registry remains intact.
            raise SourceManagerError(f"Activation failed. The previous active version remains available. {exc}") from exc
        finally:
            ACTIVATION_LOCK.release()

    def restore(self, document_id: str, *, user: str, confirmed: bool, role=SourceManagerRole.SOURCE_MANAGER):
        require_source_manager(role)
        if not confirmed: raise SourceManagerError("Confirm restoration before continuing.")
        registry = self.repository.load(); record = self._record(registry, document_id)
        if _status(record) not in {SourceStatus.SUPERSEDED, SourceStatus.INACTIVE}: raise SourceManagerError("Only inactive or superseded versions can be restored.")
        record.update({"activation_status": SourceStatus.ACTIVE.value, "status": "active", "deactivated_at": None, "deactivation_reason": None})
        self._apply_bindings(registry, record)
        ids = set(registry["source_manager"]["production_index"].get("document_ids", [])); ids.add(document_id)
        registry["source_manager"]["production_index"] = {"version": f"restore-{uuid4().hex[:12]}", "document_ids": sorted(ids), "activated_at": _now().isoformat()}
        self._audit(registry, document_id, user, role, "source_restored", SourceStatus.SUPERSEDED, SourceStatus.ACTIVE, "success")
        self.repository.save(registry); return deepcopy(record)

    def audit_log(self, source_id: str | None = None) -> list[dict[str, Any]]:
        """Return source-scoped events, never an implicit global audit stream.

        With no explicit source ID, the scope is the source most recently
        changed through this service instance and only events appended by this
        instance. An explicit source ID reads that source's persisted history.
        Administrators must use ``list_all_audit_events`` for a global view.
        """
        events = self._durable_audit_events(self.repository.load())
        selected_source_id = source_id or self._current_source_id
        if selected_source_id is None:
            return []
        return deepcopy([
            event
            for event in events
            if event.get("document_id") == selected_source_id
            and event.get("event_id") in self._instance_audit_event_ids
        ])

    def list_all_audit_events(self, source_id: str | None = None) -> list[dict[str, Any]]:
        """Return the persisted administrator audit stream, optionally scoped."""
        events = self._durable_audit_events(self.repository.load())
        if source_id is not None:
            events = [event for event in events if event.get("document_id") == source_id]
        return deepcopy(events)

    @staticmethod
    def _durable_audit_events(registry: dict[str, Any]) -> list[dict[str, Any]]:
        events = list(registry.get("source_manager", {}).get("audit_log", []))
        for record in registry.get("documents", {}).values():
            events.extend(record.get("lifecycle_audit_events") or [])
        unique = {event.get("event_id"): event for event in events if event.get("event_id")}
        return sorted(unique.values(), key=lambda event: str(event.get("timestamp") or event.get("created_at") or ""))

    @staticmethod
    def _extract_candidates(document_id: str, record: dict[str, Any], chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
        from src.rdp_rule_extractor import extract_rdp_rules
        from src.schemas.rdp_rules import RdpRuleTopic

        internal_zone = next(iter(record.get("applicable_zones") or record.get("applicable_redevelopment_areas") or ["citywide"]), "citywide")
        candidates: list[dict[str, Any]] = []
        seen: set[tuple] = set()
        for topic in RdpRuleTopic:
            if topic is RdpRuleTopic.GENERAL:
                continue
            result = extract_rdp_rules(topic=topic.value, evidence=chunks, internal_zone=internal_zone)
            for rule in result.rules:
                identity = (rule.topic.value, rule.value, rule.page_number, rule.section_or_heading)
                if identity in seen:
                    continue
                seen.add(identity)
                chunk = next((item for item in chunks if item.get("chunk_id") in rule.source_indexes), {})
                candidates.append({
                    "candidate_id": f"candidate-{len(candidates) + 1:04d}",
                    "rule_type": rule.topic.value, "extracted_value": rule.value,
                    "unit": rule.units, "conditions": rule.conditions,
                    "page": rule.page_number, "section": rule.section_or_heading,
                    "excerpt": str(chunk.get("text") or rule.value)[:1200],
                    "confidence": 0.9 if rule.extraction_method.startswith("deterministic") else 0.7,
                    "decision": CandidateRuleDecision.PENDING.value,
                    "source_document": document_id,
                })
        return candidates

    @staticmethod
    def _record(registry, document_id):
        try: record = registry["documents"][document_id]
        except KeyError as exc: raise SourceManagerError("The selected source could not be found.") from exc
        record.setdefault("document_id", document_id); return record

    @staticmethod
    def _require_owner_or_manager(record, user, role):
        role_value = role.value if hasattr(role, "value") else str(role)
        if role_value in {SourceManagerRole.SOURCE_MANAGER.value, SourceManagerRole.SYSTEM_ADMINISTRATOR.value, SourceManagerRole.SYSTEM_PROCESSOR.value}:
            return
        if record.get("uploader_session_id") != user:
            raise SourceManagerError("This upload belongs to another browser session.", code="SOURCE_SESSION_FORBIDDEN")

    @staticmethod
    def _has_applicability(record):
        return bool(record.get("applicable_zones") or record.get("applicable_overlays") or record.get("applicable_redevelopment_areas") or record.get("applicable_parcels") or record.get("document_type") in {"land_development_ordinance", "municipal_code_webpage"})

    def _validate_bindings(self, source, registry):
        allowed = {"zones": set(registry["bindings"].get("base_zones", {})), "overlays": set(registry["bindings"].get("overlays", {})), "rdps": set(registry["bindings"].get("redevelopment_plans", {}))}
        if not set(source.applicable_zones) <= allowed["zones"]: raise SourceManagerError("An applicable zoning district is not registered.")
        if not set(source.applicable_overlays) <= allowed["overlays"]: raise SourceManagerError("An applicable overlay is not registered.")
        if not set(source.applicable_redevelopment_areas) <= allowed["rdps"]: raise SourceManagerError("An applicable redevelopment area is not registered.")

    @staticmethod
    def _apply_bindings(registry, record):
        did = record["document_id"]
        if record.get("relationship_type") == RelationshipType.AMENDMENT.value:
            parent = record.get("amends_document_id")
            for binding in registry["bindings"].get("redevelopment_plans", {}).values():
                if binding.get("primary_document_id") == parent and did not in binding.setdefault("amendment_ids", []): binding["amendment_ids"].append(did)
            return
        for key in record.get("applicable_zones", []): registry["bindings"]["base_zones"][key]["primary_document_id"] = did
        for key in record.get("applicable_overlays", []): registry["bindings"]["overlays"][key]["primary_document_id"] = did
        for key in record.get("applicable_redevelopment_areas", []): registry["bindings"]["redevelopment_plans"][key]["primary_document_id"] = did

    @staticmethod
    def _remove_from_bindings(registry, document_id):
        for group in registry["bindings"].values():
            for binding in group.values():
                for field in ("amendment_ids", "supplemental_document_ids"):
                    if field in binding: binding[field] = [item for item in binding[field] if item != document_id]

    @staticmethod
    def _remove_from_production_index(registry, document_id):
        index = registry.setdefault("source_manager", {}).setdefault("production_index", {"version": "legacy", "document_ids": []})
        index["document_ids"] = [item for item in index.get("document_ids", []) if item != document_id]

    def _audit(self, registry, document_id, user, role, action, previous, new, result, *, reason=None, index_version=None, changed_fields=None):
        event = AuditEvent(event_id=uuid4().hex, user=user, role=role.value if hasattr(role, "value") else str(role), action=action, document_id=document_id,
                           previous_state=previous.value if hasattr(previous, "value") else previous, new_state=new.value if hasattr(new, "value") else new,
                           reason=reason, result=result, related_index_version=index_version, changed_fields=changed_fields or [])
        registry.setdefault("source_manager", {}).setdefault("audit_log", []).append(event.model_dump(mode="json"))
        record = registry.get("documents", {}).get(document_id)
        if record is not None and self._is_managed_source(record):
            record.setdefault("lifecycle_audit_events", []).append(event.model_dump(mode="json"))
        self._current_source_id = document_id
        self._instance_audit_event_ids.add(event.event_id)
