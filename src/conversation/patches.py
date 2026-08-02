from __future__ import annotations
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from src.conversation.policies import EDITABLE_ASSUMPTION_FIELDS, VERIFIED_FACT_FIELDS
from src.schemas.conversation import AssumptionPatch, DevelopmentAssumptions
from src.settings import get_settings


def _get(payload, path):
    current = payload
    for part in path.split("."):
        if current is None: return None
        current = current.get(part) if isinstance(current, dict) else None
    return current


def _set(payload, path, value):
    parts = path.split(".")
    current = payload
    for part in parts[:-1]:
        if current.get(part) is None: current[part] = {}
        current = current[part]
    if parts[-1] == "residential_rent_by_unit_type" and isinstance(value, dict):
        current[parts[-1]] = {**current.get(parts[-1], {}), **value}
    else:
        current[parts[-1]] = value


def validate_development_assumptions(assumptions: DevelopmentAssumptions, *, available_gfa=None) -> list[str]:
    errors = []
    if assumptions.planning_efficiency is not None and not Decimal("0") < assumptions.planning_efficiency <= Decimal("1"):
        errors.append("planning_efficiency must be greater than 0 and at most 1")
    if assumptions.average_unit_size_sqft is not None and assumptions.average_unit_size_sqft <= 0:
        errors.append("average_unit_size_sqft must be greater than 0")
    if assumptions.unit_mix_percent:
        if any(item < 0 for item in assumptions.unit_mix_percent.values()):
            errors.append("unit mix values cannot be negative")
        tolerance = get_settings().unit_mix_tolerance
        if abs(sum(assumptions.unit_mix_percent.values(), Decimal(0)) - Decimal(1)) > tolerance:
            errors.append("unit mix must total 1 within configured tolerance; it was not normalized")
    if assumptions.explicit_unit_counts is not None:
        if any(not isinstance(item, int) or item < 0 for item in assumptions.explicit_unit_counts.values()):
            errors.append("explicit unit counts must be nonnegative integers")
        if assumptions.unit_mix_percent:
            errors.append("explicit unit counts conflict with unit mix percentages")
    for name in ("parking_spaces_per_unit", "ground_floor_retail_sqft", "commercial_area_sqft"):
        item = getattr(assumptions, name)
        if item is not None and item < 0: errors.append(f"{name} cannot be negative")
    for name in (
        "courtyard_area_sqft", "courtyard_width_ft", "open_space_allocation_sqft",
        "preferred_building_depth_ft", "preferred_ground_footprint_sqft",
        "accessory_structure_area_sqft",
    ):
        item = getattr(assumptions, name)
        if item is not None and item < 0:
            errors.append(f"{name} cannot be negative")
    if assumptions.preferred_story_count is not None and assumptions.preferred_story_count < 1:
        errors.append("preferred_story_count must be at least 1")
    commercial = assumptions.commercial_area_sqft or assumptions.ground_floor_retail_sqft
    if available_gfa is not None and commercial is not None and commercial > Decimal(str(available_gfa)):
        errors.append("commercial area cannot exceed available scenario GFA")
    if assumptions.target_yield is not None and not Decimal(0) < assumptions.target_yield <= get_settings().max_target_yield:
        errors.append("target yield is outside the configured range")
    return errors


def apply_assumption_patch(current: DevelopmentAssumptions, requested_changes: dict[str, Any], *, source_message_id=None, available_gfa=None):
    rejected, accepted, errors = {}, {}, []
    current_payload = current.model_dump()
    updated_payload = deepcopy(current_payload)
    previous = {}
    if len(requested_changes) > get_settings().max_changes_per_message:
        errors.append("MAX_CHANGES_PER_MESSAGE exceeded")
    else:
        financial_change = any(
            field.startswith(("market_assumptions.", "cost_assumptions."))
            for field in requested_changes
        )
        if financial_change:
            updated_payload.setdefault("market_assumptions", None)
            updated_payload.setdefault("cost_assumptions", None)
            if updated_payload["market_assumptions"] is None:
                updated_payload["market_assumptions"] = {
                    "assumption_set_id": f"{current.assumption_set_id}:user-market",
                    "source_type": "User-Provided Assumption",
                }
            if updated_payload["cost_assumptions"] is None:
                updated_payload["cost_assumptions"] = {
                    "assumption_set_id": f"{current.assumption_set_id}:user-cost",
                    "source_type": "User-Provided Assumption",
                }
        for field, value in requested_changes.items():
            root = field.split(".")[0]
            if field in VERIFIED_FACT_FIELDS or root in VERIFIED_FACT_FIELDS:
                rejected[field] = "VERIFIED_FACT_EDIT_REJECTED"
            elif field not in EDITABLE_ASSUMPTION_FIELDS:
                rejected[field] = "INVALID_ASSUMPTION_FIELD"
            else:
                previous[field] = _get(current_payload, field)
                _set(updated_payload, field, value)
                accepted[field] = value
    candidate = None
    if not errors and accepted:
        try:
            updated_payload["version"] = current.version + 1
            updated_payload["updated_at"] = datetime.now(timezone.utc)
            updated_payload["source_type"] = "User-Provided Planning Assumption"
            candidate = DevelopmentAssumptions.model_validate(updated_payload)
            errors.extend(validate_development_assumptions(candidate, available_gfa=available_gfa))
        except ValidationError as exc:
            errors.extend(error["msg"] for error in exc.errors())
    if errors:
        candidate = None
        accepted = {}
    status = "Valid" if candidate is not None and not rejected else "Partially Valid" if candidate is not None else "Invalid"
    patch = AssumptionPatch(
        patch_id=uuid4().hex, requested_changes=requested_changes,
        accepted_changes=accepted, rejected_changes=rejected,
        previous_values=previous,
        updated_values={field: _get(candidate.model_dump(), field) for field in accepted} if candidate else {},
        validation_status=status,
        validation_errors=[*errors, *[f"{field}: {reason}" for field, reason in rejected.items()]],
        affected_calculators=[], requires_full_reanalysis=False,
        source_message_id=source_message_id,
    )
    return patch, candidate
