from __future__ import annotations

from uuid import uuid4
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
import traceback
import tempfile
from hashlib import sha256
from urllib.parse import urlsplit

ERROR_LOG_PATH = Path("storage/source_manager/operation_errors.jsonl")
LOGGER = logging.getLogger("nuic.source_manager")
LOGGER.setLevel(logging.INFO)


def operation_error_path() -> Path:
    try:
        from src.storage_backend import StorageConfig
        config = StorageConfig.from_sources()
        if config.mode == "supabase":
            from src.runtime_environment import runtime_project_root
            return runtime_project_root() / "storage/source_manager/operation_errors.jsonl"
    except Exception:
        return Path(tempfile.gettempdir()) / "nuic-agent" / "diagnostics" / "operation_errors.jsonl"
    return ERROR_LOG_PATH


def _redact(value: str) -> str:
    value = re.sub(r"sk-[A-Za-z0-9_-]{8,}", "[REDACTED_OPENAI_KEY]", value)
    value = re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+", r"\1[REDACTED]", value)
    value = re.sub(r"(?i)((?:password|passwd|secret|token|api[_-]?key|database[_-]?url)\s*[:=]\s*)[^\s,;]+", r"\1[REDACTED]", value)
    value = re.sub(r"(?i)(postgres(?:ql)?://[^:\s/@]+:)[^@\s]+(@)", r"\1[REDACTED]\2", value)
    return re.sub(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}(?:\.[A-Za-z0-9_-]{10,})?\b", "[REDACTED_JWT]", value)


def safe_source_url(value: str | None) -> dict[str, str | None]:
    """Return non-secret URL diagnostics; never include userinfo or query values."""
    if not value:
        return {"source_scheme": None, "source_host": None, "source_path_sha256": None}
    try:
        parsed = urlsplit(str(value))
        safe_path = parsed.path or "/"
        return {
            "source_scheme": parsed.scheme.casefold() or None,
            "source_host": (parsed.hostname or "").casefold() or None,
            "source_path_sha256": sha256(safe_path.encode("utf-8")).hexdigest()[:16],
        }
    except Exception:
        return {"source_scheme": None, "source_host": None, "source_path_sha256": None}


class _SafeLoggedException(RuntimeError):
    """Exception rendered to logs after credential redaction."""


def log_source_manager_exception(
    *,
    error_reference: str,
    operation: str,
    processing_stage: str,
    exception: Exception,
    draft_id: str | None = None,
    source_type: str | None = None,
    source_url: str | None = None,
    storage_bucket: str | None = None,
    object_path: str | None = None,
) -> None:
    safe_bucket = storage_bucket if storage_bucket and re.fullmatch(r"[A-Za-z0-9._-]+", storage_bucket) else None
    safe_object = object_path if object_path and re.fullmatch(r"[A-Za-z0-9._/-]+", object_path) and ".." not in object_path else None
    url_fields = safe_source_url(source_url)
    safe_message = _redact(str(exception))
    safe_traceback = _redact("".join(traceback.format_exception(type(exception), exception, exception.__traceback__)))
    safe_exception = _SafeLoggedException(safe_message)
    # Include a fully redacted traceback in the structured message.  exc_info is
    # still present for logging integrations, but carries no raw source lines or
    # raw exception message that could contain credentials.
    LOGGER.error(
        "Source Manager operation failed error_reference=%s operation=%s processing_stage=%s "
        "draft_id=%s source_type=%s source_scheme=%s source_host=%s source_path_sha256=%s "
        "storage_bucket=%s object_path=%s exception_type=%s exception_message=%s traceback=%s",
        error_reference, operation, processing_stage, draft_id, source_type,
        url_fields["source_scheme"], url_fields["source_host"], url_fields["source_path_sha256"],
        safe_bucket, safe_object, type(exception).__name__, safe_message, safe_traceback,
        exc_info=(type(safe_exception), safe_exception, None),
    )


def log_source_manager_stage(*, operation: str, processing_stage: str, status: str,
                             draft_id: str | None = None, source_type: str | None = None,
                             source_url: str | None = None) -> None:
    url_fields = safe_source_url(source_url)
    LOGGER.info(
        "Source Manager stage operation=%s processing_stage=%s status=%s draft_id=%s "
        "source_type=%s source_scheme=%s source_host=%s source_path_sha256=%s",
        operation, processing_stage, status, draft_id, source_type,
        url_fields["source_scheme"], url_fields["source_host"], url_fields["source_path_sha256"],
    )


def record_operation_error(exc: Exception, *, operation: str = "source_manager_operation", stage: str = "unknown", source_id: str | None = None, actor: str | None = None, runtime_version: str | None = None, content_hash: str | None = None, source_type: str | None = None, source_url: str | None = None, storage_bucket: str | None = None, object_path: str | None = None) -> str:
    reference = getattr(exc, "error_reference", None) or uuid4().hex[:12]
    log_source_manager_exception(error_reference=reference, operation=operation, processing_stage=stage,
                                 draft_id=source_id, source_type=source_type, source_url=source_url,
                                 storage_bucket=storage_bucket, object_path=object_path, exception=exc)
    entry = {"error_reference": reference, "operation": operation, "source_id": source_id, "stage": stage,
             "exception_type": type(exc).__name__, "error_code": getattr(exc, "code", "SOURCE_MANAGER_FAILED"),
             "runtime_version": runtime_version, "content_hash": content_hash,
             "storage_bucket": storage_bucket if storage_bucket and re.fullmatch(r"[A-Za-z0-9._-]+", storage_bucket) else None,
             "object_path": object_path if object_path and re.fullmatch(r"[A-Za-z0-9._/-]+", object_path) and ".." not in object_path else None,
             "safe_message": getattr(exc, "public_message", "The source operation could not be completed."),
             "internal_traceback": _redact("".join(traceback.format_exception(type(exc), exc, exc.__traceback__))),
             "timestamp": datetime.now(timezone.utc).isoformat(), "actor": actor}
    try:
        target = operation_error_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception as log_file_error:
        LOGGER.error("Source Manager diagnostic JSONL write failed error_reference=%s exception_type=%s",
                     reference, type(log_file_error).__name__)
    return reference


class SourceManagerError(RuntimeError):
    def __init__(self, public_message: str, *, code: str = "SOURCE_MANAGER_FAILED"):
        self.public_message = public_message
        self.code = code
        self.error_reference = uuid4().hex[:12]
        super().__init__(public_message)


def human_friendly_error(exc: Exception, **diagnostics) -> tuple[str, str]:
    if isinstance(exc, SourceManagerError):
        return exc.public_message, record_operation_error(exc, **diagnostics)
    mappings = {
        "effective date": "The effective date is missing or invalid.",
        "applicab": "This document has not been assigned to a zoning district, overlay, or redevelopment area.",
        "duplicate": "This source has already been uploaded.",
        "ocr": "This PDF appears to be scanned, but OCR could not complete.",
    }
    text = str(exc).casefold()
    message = next((value for key, value in mappings.items() if key in text), "The source operation could not be completed. The production index was not changed.")
    return message, record_operation_error(exc, **diagnostics)
