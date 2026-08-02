from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import os
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field


class SourceFingerprint(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    checksum: str
    retrieved_at: datetime
    effective_date: str | None = None


class SourceDriftResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    previous_checksum: str
    current_checksum: str
    drift_detected: bool
    finding_status: str
    review_required: bool


def fingerprint_source(document_id: str, content: bytes) -> SourceFingerprint:
    return SourceFingerprint(
        document_id=document_id,
        checksum=sha256(content).hexdigest(),
        retrieved_at=datetime.now(timezone.utc),
    )


def compare_source_fingerprint(
    previous: SourceFingerprint, current: SourceFingerprint,
) -> SourceDriftResult:
    drift = previous.checksum != current.checksum
    return SourceDriftResult(
        document_id=previous.document_id,
        previous_checksum=previous.checksum,
        current_checksum=current.checksum,
        drift_detected=drift,
        finding_status="stale" if drift else "current",
        review_required=drift,
    )


class EvidenceCache:
    """Checksum-keyed request-process cache; no stale finding reuse across checksums."""

    def __init__(self) -> None:
        self._values: dict[tuple[str, str, str], Any] = {}

    def get_or_create(
        self, *, document_id: str, checksum: str, key: str,
        factory: Callable[[], Any],
    ) -> tuple[Any, bool]:
        cache_key = (document_id, checksum, key)
        if cache_key in self._values:
            return self._values[cache_key], True
        value = factory()
        self._values[cache_key] = value
        return value, False
