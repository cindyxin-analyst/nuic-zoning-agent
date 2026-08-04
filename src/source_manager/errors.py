from __future__ import annotations

from uuid import uuid4
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import traceback
import tempfile

ERROR_LOG_PATH = Path("storage/source_manager/operation_errors.jsonl")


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
    return re.sub(r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+", r"\1[REDACTED]", value)


def record_operation_error(exc: Exception, *, operation: str = "source_manager_operation", stage: str = "unknown", source_id: str | None = None, actor: str | None = None, runtime_version: str | None = None, content_hash: str | None = None) -> str:
    reference = getattr(exc, "error_reference", None) or uuid4().hex[:12]
    entry = {"error_reference": reference, "operation": operation, "source_id": source_id, "stage": stage,
             "exception_type": type(exc).__name__, "error_code": getattr(exc, "code", "SOURCE_MANAGER_FAILED"),
             "runtime_version": runtime_version, "content_hash": content_hash,
             "safe_message": getattr(exc, "public_message", "The source operation could not be completed."),
             "internal_traceback": _redact("".join(traceback.format_exception(type(exc), exc, exc.__traceback__))),
             "timestamp": datetime.now(timezone.utc).isoformat(), "actor": actor}
    target = operation_error_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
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
