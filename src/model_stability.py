from __future__ import annotations

from hashlib import sha256
import json
import math
import re
from typing import Any, Callable


STABILITY_ERROR_CODES = {
    "UNSUPPORTED_MODEL_CLAIM",
    "MODEL_VALUE_NOT_IN_EVIDENCE",
    "MODEL_CONDITION_DROPPED",
    "MODEL_CITATION_DRIFT",
    "MODEL_OPTION_CLASSIFICATION_DRIFT",
    "MODEL_SCHEMA_REPAIR_FAILED",
}


def _text(value: Any) -> str:
    return " ".join(str(value).split())


def _unit(value: Any) -> Any:
    normalized = _text(value).casefold()
    return {"ft": "feet", "foot": "feet", "story": "stories"}.get(normalized, normalized)


def canonicalize_model_output(value: Any) -> Any:
    if isinstance(value, dict):
        result = {key: canonicalize_model_output(item) for key, item in sorted(value.items())}
        if "unit" in result:
            result["unit"] = _unit(result["unit"])
        for key in ("conditions", "exceptions", "assumptions"):
            if isinstance(result.get(key), list):
                result[key] = sorted(_text(item) for item in result[key])
        if isinstance(result.get("citations"), list):
            result["citations"] = sorted(
                result["citations"],
                key=lambda item: (
                    item.get("document_id", ""), item.get("pdf_page_number") or -1,
                    item.get("table_title") or "", item.get("table_row") or -1,
                    item.get("table_column") or -1,
                ),
            )
        return result
    if isinstance(value, list):
        return [canonicalize_model_output(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        stripped = _text(value)
        if re.fullmatch(r"-?\d+(?:\.\d+)?", stripped):
            return float(stripped) if "." in stripped else int(stripped)
        return stripped
    return value


def validate_evidence_only_numbers(output: Any, allowed_values: set[float]) -> list[str]:
    errors: list[str] = []

    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for child_key, child in value.items():
                walk(child, child_key)
        elif isinstance(value, list):
            for child in value:
                walk(child, key)
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if not math.isfinite(float(value)) or float(value) < 0:
                errors.append("UNSUPPORTED_MODEL_CLAIM")
            elif key not in {"pdf_page_index", "pdf_page_number", "table_row", "table_column"} and float(value) not in allowed_values:
                errors.append("MODEL_VALUE_NOT_IN_EVIDENCE")

    walk(output)
    return sorted(set(errors))


def processing_fingerprint(*, document_checksum: str, evidence_bundle_hash: str, versions: dict[str, str]) -> str:
    payload = {
        "document_checksum": document_checksum,
        "evidence_bundle_hash": evidence_bundle_hash,
        "versions": dict(sorted(versions.items())),
    }
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def run_with_fallback(
    primary: Callable[[], dict[str, Any]],
    fallback: Callable[[], dict[str, Any]],
    validator: Callable[[dict[str, Any]], list[str]],
) -> dict[str, Any]:
    primary_value: dict[str, Any] | None = None
    try:
        primary_value = primary()
        if not primary_value or validator(primary_value):
            primary_value = None
    except Exception:
        primary_value = None
    if primary_value is not None:
        return primary_value
    fallback_value = fallback()
    errors = validator(fallback_value)
    if errors:
        raise ValueError(",".join(errors))
    return fallback_value


def assert_substantive_stability(first: dict[str, Any], second: dict[str, Any]) -> None:
    if canonicalize_model_output(first) != canonicalize_model_output(second):
        raise ValueError("MODEL_OPTION_CLASSIFICATION_DRIFT")
