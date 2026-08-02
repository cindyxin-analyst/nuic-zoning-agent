from __future__ import annotations

from contextvars import ContextVar
import os
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field


SHADOW_FLAG = "NUIC_ENABLE_EVIDENCE_SHADOW_MODE"


class EvidenceShadowDifference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    legacy_status: str
    new_status: str
    topic_differences: list[Any] = Field(default_factory=list)
    value_differences: list[Any] = Field(default_factory=list)
    unit_differences: list[Any] = Field(default_factory=list)
    condition_differences: list[Any] = Field(default_factory=list)
    citation_differences: list[Any] = Field(default_factory=list)
    missing_slot_differences: list[Any] = Field(default_factory=list)
    confidence_differences: list[Any] = Field(default_factory=list)
    source_conflicts: list[str] = Field(default_factory=list)
    cross_zone_contamination_detected: bool = False
    new_engine_error: str | None = None


_LAST_SHADOW: ContextVar[EvidenceShadowDifference | None] = ContextVar(
    "last_evidence_shadow", default=None
)


def shadow_mode_enabled() -> bool:
    return os.getenv(SHADOW_FLAG, "0").casefold() in {"1", "true", "yes", "on"}


def get_last_shadow_difference() -> EvidenceShadowDifference | None:
    return _LAST_SHADOW.get()


def reset_shadow_difference() -> None:
    _LAST_SHADOW.set(None)


def run_shadow_comparison(
    *,
    legacy_status: str,
    legacy_topics: dict[str, Any],
    new_engine: Callable[[], Any],
) -> EvidenceShadowDifference:
    try:
        bundle = new_engine()
        new_topics = {
            slot.topic.value: {
                "status": slot.status.value,
                "values": [item.text for item in slot.evidence],
                "citations": [
                    (item.document_id, item.page, item.table)
                    for item in slot.evidence
                ],
            }
            for slot in bundle.slots
        }
        legacy_keys, new_keys = set(legacy_topics), set(new_topics)
        topic_differences = sorted(legacy_keys ^ new_keys)
        value_differences = [
            {"topic": topic, "legacy": legacy_topics.get(topic), "new": new_topics.get(topic)}
            for topic in sorted(legacy_keys & new_keys)
            if legacy_topics.get(topic) != new_topics.get(topic)
        ]
        missing = sorted(
            slot.topic.value for slot in bundle.slots if slot.status.value == "unresolved"
        )
        cross_zone = any(
            len({item.zone_id for item in slot.evidence if item.zone_id}) > 1
            for slot in bundle.slots
        )
        result = EvidenceShadowDifference(
            legacy_status=legacy_status,
            new_status=(
                "verified" if bundle.completeness >= bundle.plan.completeness_threshold
                else "partially_answered"
            ),
            topic_differences=topic_differences,
            value_differences=value_differences,
            missing_slot_differences=missing,
            cross_zone_contamination_detected=cross_zone,
        )
    except Exception as exc:
        result = EvidenceShadowDifference(
            legacy_status=legacy_status,
            new_status="error",
            new_engine_error=f"{type(exc).__name__}: {exc}",
        )
    _LAST_SHADOW.set(result)
    return result
