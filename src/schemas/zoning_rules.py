from __future__ import annotations

import re
from enum import Enum
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    field_validator,
    model_validator,
)


PositiveFloat = Annotated[StrictFloat, Field(gt=0)]
NonNegativeFloat = Annotated[StrictFloat, Field(ge=0)]
PercentageFloat = Annotated[StrictFloat, Field(ge=0, le=100)]
PositiveInt = Annotated[StrictInt, Field(gt=0)]
NonNegativeInt = Annotated[StrictInt, Field(ge=0)]


class ZoningRulesBaseModel(BaseModel):
    """Strict base configuration for LLM-produced zoning rules."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_assignment=True,
        allow_inf_nan=False,
    )


class ApprovalPath(str, Enum):
    BY_RIGHT = "permitted_by_right"
    CONDITIONAL = "conditional"
    BONUS_BASED = "bonus_based"
    VARIANCE_DEPENDENT = "variance_dependent"
    UNKNOWN = "unknown"


class RuleField(str, Enum):
    PERMITTED_USES = "permitted_uses"
    CONDITIONAL_USES = "conditional_uses"
    BONUS_BASED_RULES = "bonus_based_rules"
    VARIANCE_DEPENDENT_RULES = "variance_dependent_rules"
    UNKNOWN_RULES = "unknown_rules"
    MAX_STORIES = "max_stories"
    MAX_HEIGHT_FT = "max_height_ft"
    MAX_LOT_COVERAGE_PCT = "max_lot_coverage_pct"
    MIN_FRONT_SETBACK_FT = "min_front_setback_ft"
    MIN_REAR_SETBACK_FT = "min_rear_setback_ft"
    MIN_SIDE_SETBACK_FT = "min_side_setback_ft"
    PARKING_RULES = "parking_rules"
    LOT_SIZE_CONDITIONS = "lot_size_conditions"
    STORY_LIMIT_TIERS = "story_limit_tiers"
    FRONTAGE_CONDITIONS = "frontage_conditions"
    AFFORDABLE_HOUSING_RULES = "affordable_housing_rules"
    UNCERTAINTIES = "uncertainties"


class LotSizeCondition(ZoningRulesBaseModel):
    condition: str = Field(min_length=1)
    requirement: str = Field(min_length=1)
    min_lot_area_sq_ft: PositiveFloat | None
    max_lot_area_sq_ft: PositiveFloat | None
    approval_path: ApprovalPath

    @model_validator(mode="after")
    def validate_area_range(self) -> LotSizeCondition:
        if (
            self.min_lot_area_sq_ft is not None
            and self.max_lot_area_sq_ft is not None
            and self.min_lot_area_sq_ft > self.max_lot_area_sq_ft
        ):
            raise ValueError(
                "min_lot_area_sq_ft cannot exceed max_lot_area_sq_ft."
            )
        return self


class StoryLimitTier(ZoningRulesBaseModel):
    """A calculation-ready lot-area interval and its extracted story cap."""

    description: str = Field(min_length=1)
    min_lot_area_sq_ft: PositiveFloat | None
    max_lot_area_sq_ft: PositiveFloat | None
    min_inclusive: bool
    max_inclusive: bool
    max_stories: PositiveInt
    approval_path: ApprovalPath

    @model_validator(mode="after")
    def validate_area_range(self) -> StoryLimitTier:
        minimum = self.min_lot_area_sq_ft
        maximum = self.max_lot_area_sq_ft
        if minimum is None and maximum is None:
            raise ValueError("A story-limit tier requires at least one area boundary.")
        if minimum is not None and maximum is not None:
            if minimum > maximum:
                raise ValueError(
                    "min_lot_area_sq_ft cannot exceed max_lot_area_sq_ft."
                )
            if minimum == maximum and not (
                self.min_inclusive and self.max_inclusive
            ):
                raise ValueError(
                    "Equal story-limit boundaries must both be inclusive."
                )
        return self


class FrontageCondition(ZoningRulesBaseModel):
    condition: str = Field(min_length=1)
    requirement: str = Field(min_length=1)
    min_frontage_ft: PositiveFloat | None
    max_frontage_ft: PositiveFloat | None
    approval_path: ApprovalPath

    @model_validator(mode="after")
    def validate_frontage_range(self) -> FrontageCondition:
        if (
            self.min_frontage_ft is not None
            and self.max_frontage_ft is not None
            and self.min_frontage_ft > self.max_frontage_ft
        ):
            raise ValueError(
                "min_frontage_ft cannot exceed max_frontage_ft."
            )
        return self


class EvidenceTarget(ZoningRulesBaseModel):
    field: RuleField
    item_index: NonNegativeInt | None


class SourceSection(ZoningRulesBaseModel):
    chunk_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    document_title: str = Field(min_length=1)
    section_title: str | None
    page_number: PositiveInt | None
    supporting_text: str = Field(min_length=1)
    supports: list[EvidenceTarget] = Field(min_length=1)


class ZoningRules(ZoningRulesBaseModel):
    """Evidence-covered development standards extracted from Phase 6."""

    permitted_uses: list[str]
    conditional_uses: list[str]
    bonus_based_rules: list[str]
    variance_dependent_rules: list[str]
    unknown_rules: list[str]
    max_stories: PositiveInt | None
    max_stories_approval_path: ApprovalPath | None
    max_height_ft: PositiveFloat | None
    max_lot_coverage_pct: PercentageFloat | None
    min_front_setback_ft: NonNegativeFloat | None
    min_rear_setback_ft: NonNegativeFloat | None
    min_side_setback_ft: NonNegativeFloat | None
    parking_rules: list[str]
    lot_size_conditions: list[LotSizeCondition]
    story_limit_tiers: list[StoryLimitTier]
    frontage_conditions: list[FrontageCondition]
    affordable_housing_rules: list[str]
    uncertainties: list[str]
    source_sections: list[SourceSection]

    @field_validator(
        "permitted_uses",
        "conditional_uses",
        "bonus_based_rules",
        "variance_dependent_rules",
        "unknown_rules",
        "parking_rules",
        "affordable_housing_rules",
        "uncertainties",
    )
    @classmethod
    def validate_rule_strings(
        cls,
        values: list[str],
    ) -> list[str]:
        normalized_values: set[str] = set()
        for index, value in enumerate(values):
            if not value:
                raise ValueError(f"Rule item {index} cannot be empty.")
            normalized = re.sub(r"\s+", " ", value).casefold()
            if normalized in normalized_values:
                raise ValueError(
                    f"Duplicate rule item after normalization: {value!r}."
                )
            normalized_values.add(normalized)
        return values

    @model_validator(mode="after")
    def validate_evidence_coverage(self) -> ZoningRules:
        errors: list[str] = []
        if self.max_stories is None and self.max_stories_approval_path is not None:
            errors.append(
                "max_stories_approval_path cannot be set when max_stories is null."
            )
        if self.max_stories is not None and self.max_stories_approval_path is None:
            errors.append(
                "max_stories_approval_path is required when max_stories is set."
            )
        scalar_fields = {
            RuleField.MAX_STORIES,
            RuleField.MAX_HEIGHT_FT,
            RuleField.MAX_LOT_COVERAGE_PCT,
            RuleField.MIN_FRONT_SETBACK_FT,
            RuleField.MIN_REAR_SETBACK_FT,
            RuleField.MIN_SIDE_SETBACK_FT,
        }
        material_list_fields = {
            RuleField.PERMITTED_USES,
            RuleField.CONDITIONAL_USES,
            RuleField.BONUS_BASED_RULES,
            RuleField.VARIANCE_DEPENDENT_RULES,
            RuleField.PARKING_RULES,
            RuleField.LOT_SIZE_CONDITIONS,
            RuleField.STORY_LIMIT_TIERS,
            RuleField.FRONTAGE_CONDITIONS,
            RuleField.AFFORDABLE_HOUSING_RULES,
        }
        all_list_fields = material_list_fields | {
            RuleField.UNKNOWN_RULES,
            RuleField.UNCERTAINTIES,
        }
        targets: list[EvidenceTarget] = []
        for source_index, source in enumerate(self.source_sections):
            for target_index, target in enumerate(source.supports):
                value = getattr(self, target.field.value)
                label = (
                    f"source_sections[{source_index}].supports[{target_index}]"
                )
                if target.field in scalar_fields:
                    if target.item_index is not None:
                        errors.append(f"{label}: scalar field cannot use item_index.")
                    if value is None:
                        errors.append(
                            f"{label}: cannot target null scalar {target.field.value}."
                        )
                elif target.field in all_list_fields:
                    if not value:
                        errors.append(
                            f"{label}: cannot target empty list {target.field.value}."
                        )
                    elif (
                        target.item_index is not None
                        and target.item_index >= len(value)
                    ):
                        errors.append(
                            f"{label}: item_index {target.item_index} is out of "
                            f"range for {target.field.value}."
                        )
                targets.append(target)

        for field in scalar_fields:
            if getattr(self, field.value) is not None and not any(
                target.field == field and target.item_index is None
                for target in targets
            ):
                errors.append(f"{field.value} has no scalar evidence target.")

        for field in material_list_fields:
            values = getattr(self, field.value)
            for item_index in range(len(values)):
                if not any(
                    target.field == field
                    and target.item_index in (None, item_index)
                    for target in targets
                ):
                    errors.append(
                        f"{field.value}[{item_index}] has no evidence target."
                    )

        has_material_rule = any(
            getattr(self, field.value) is not None for field in scalar_fields
        ) or any(getattr(self, field.value) for field in material_list_fields)
        if not has_material_rule and not (
            self.unknown_rules or self.uncertainties
        ):
            errors.append(
                "An output with no material rules must explain the gap in "
                "unknown_rules or uncertainties."
            )
        if self.unknown_rules and not self.uncertainties:
            errors.append(
                "uncertainties must explain every non-empty unknown_rules output."
            )
        if errors:
            raise ValueError("ZoningRules evidence validation failed:\n- " + "\n- ".join(errors))
        return self
