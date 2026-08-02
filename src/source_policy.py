from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SourceTier(str, Enum):
    TIER_1_CONTROLLING = "tier_1_controlling"
    TIER_2_OFFICIAL_NONCONTROLLING = "tier_2_official_noncontrolling"
    DISCOVERY_ONLY = "discovery_only"
    PROHIBITED_AS_CONTROLLING = "prohibited_as_controlling"


TIER_1_DOMAINS = (
    "jerseycitynj.gov", "data.jerseycitynj.gov", "library.municode.com",
    "nj.gov", "dep.nj.gov", "fema.gov",
)


class SourceAuthorityRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    domain: str
    source_tier: SourceTier
    retrieved_at: datetime
    effective_date: date | None = None
    checksum: str
    controlling: bool


def classify_source_domain(domain: str, *, official_arcgis: bool = False) -> SourceTier:
    normalized = domain.casefold().split(":", 1)[0].strip(".")
    if official_arcgis or any(
        normalized == allowed or normalized.endswith("." + allowed)
        for allowed in TIER_1_DOMAINS
    ):
        return SourceTier.TIER_1_CONTROLLING
    return SourceTier.DISCOVERY_ONLY


class AuthorityType(str, Enum):
    BASE_ORDINANCE = "base_ordinance"
    REDEVELOPMENT_PLAN = "redevelopment_plan"
    ADOPTED_AMENDMENT = "adopted_amendment"
    CONSOLIDATED_PLAN = "consolidated_plan"
    DEFINITION_ONLY_AMENDMENT = "definition_only_amendment"
    SITE_SPECIFIC_APPROVAL = "site_specific_approval"
    PROPOSED_AMENDMENT = "proposed_amendment"
    REPEALED_DOCUMENT = "repealed_document"


class AdoptionStatus(str, Enum):
    ADOPTED = "adopted"
    PROPOSED = "proposed"
    REPEALED = "repealed"
    UNKNOWN = "unknown"


class AuthorityRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_id: str
    authority_rank: int = Field(ge=1)
    authority_type: AuthorityType
    adoption_status: AdoptionStatus
    effective_date: date | None = None
    adoption_identifier: str | None = None
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: str | None = None
    amended_document_id: str | None = None
    amendment_scope: list[str] = Field(default_factory=list)
    zone_ids: list[str] = Field(default_factory=list)
    subdistrict_ids: list[str] = Field(default_factory=list)
    block_lots: list[str] = Field(default_factory=list)
    consolidated_amendment_ids: list[str] = Field(default_factory=list)
    currency_verified: bool = False
    currency_verified_at: datetime | None = None


class AuthorityContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topic: str
    zone_id: str | None = None
    subdistrict_id: str | None = None
    block_lot: str | None = None


class AuthorityDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    controlling_document_ids: list[str] = Field(default_factory=list)
    rejected_document_reasons: dict[str, list[str]] = Field(default_factory=dict)
    status: str
    human_review_required: bool = False


BULK_TOPICS = frozenset({
    "max_stories", "max_height", "height_tiers", "front_setback",
    "side_setback", "rear_setback", "lot_coverage", "density", "far",
})


def resolve_controlling_authority(
    records: list[AuthorityRecord | dict[str, Any]],
    context: AuthorityContext | dict[str, Any],
) -> AuthorityDecision:
    items = [
        item if isinstance(item, AuthorityRecord) else AuthorityRecord.model_validate(item)
        for item in records
    ]
    context = (
        context if isinstance(context, AuthorityContext)
        else AuthorityContext.model_validate(context)
    )
    accepted: list[AuthorityRecord] = []
    rejected: dict[str, list[str]] = {}
    consolidated_ids = {
        amendment_id
        for item in items if item.authority_type is AuthorityType.CONSOLIDATED_PLAN
        for amendment_id in item.consolidated_amendment_ids
    }
    for item in items:
        reasons: list[str] = []
        if item.adoption_status is AdoptionStatus.PROPOSED:
            reasons.append("proposed_not_controlling")
        if item.adoption_status is AdoptionStatus.REPEALED:
            reasons.append("repealed_not_controlling")
        if item.adoption_status is AdoptionStatus.UNKNOWN:
            reasons.append("currentness_unknown")
        if item.superseded_by:
            reasons.append("superseded_source")
        if item.document_id in consolidated_ids:
            reasons.append("already_in_consolidated_plan")
        if item.zone_ids and context.zone_id not in item.zone_ids:
            reasons.append("wrong_zone")
        if item.subdistrict_ids and context.subdistrict_id not in item.subdistrict_ids:
            reasons.append("wrong_subdistrict")
        if item.block_lots and context.block_lot not in item.block_lots:
            reasons.append("wrong_block_lot")
        if (
            item.authority_type is AuthorityType.DEFINITION_ONLY_AMENDMENT
            and context.topic in BULK_TOPICS
        ):
            reasons.append("definition_amendment_out_of_scope")
        if (
            item.authority_type is AuthorityType.ADOPTED_AMENDMENT
            and item.amendment_scope
            and context.topic not in item.amendment_scope
        ):
            reasons.append("amendment_topic_out_of_scope")
        if not item.currency_verified:
            reasons.append("currency_not_verified")
        if reasons:
            rejected[item.document_id] = reasons
        else:
            accepted.append(item)
    if not accepted:
        review = any(
            "currentness_unknown" in reasons or "currency_not_verified" in reasons
            for reasons in rejected.values()
        )
        return AuthorityDecision(
            rejected_document_reasons=rejected,
            status="requires_human_review" if review else "unresolved",
            human_review_required=review,
        )
    best_rank = min(item.authority_rank for item in accepted)
    best = [item for item in accepted if item.authority_rank == best_rank]
    # Same-rank adopted sources that do not explicitly consolidate/supersede one
    # another are a legal conflict, not a date tie-break.
    if len(best) > 1:
        ids = {item.document_id for item in best}
        explicitly_related = all(
            item.amended_document_id in ids
            or bool(set(item.supersedes) & ids)
            or item.authority_type is AuthorityType.CONSOLIDATED_PLAN
            for item in best
        )
        if not explicitly_related:
            return AuthorityDecision(
                controlling_document_ids=sorted(ids),
                rejected_document_reasons=rejected,
                status="conflicting_sources",
                human_review_required=True,
            )
    return AuthorityDecision(
        controlling_document_ids=[item.document_id for item in best],
        rejected_document_reasons=rejected,
        status="verified",
    )
