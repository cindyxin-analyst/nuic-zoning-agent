from __future__ import annotations

from enum import Enum
from pydantic import BaseModel, ConfigDict, Field, model_validator


class RegulatoryCurrencyStatus(str, Enum):
    # Deprecated compatibility value. New current-law output should use
    # VERIFIED_CURRENT_AS_OF with explicit temporal metadata.
    VERIFIED_CURRENT = "verified_current"
    VERIFIED_CURRENT_AS_OF = "verified_current_as_of"
    VERIFIED_CODIFIED_SNAPSHOT = "verified_codified_snapshot"
    CURRENT_OFFICIAL_SNAPSHOT = "current_official_snapshot"
    VERIFIED_AS_OF_DATE = "verified_as_of_date"
    HISTORICAL = "historical"
    SUPERSEDED = "superseded"
    CURRENCY_UNKNOWN = "currency_unknown"
    CONFLICTING_SOURCES = "conflicting_sources"
    UNRESOLVED = "unresolved"


class CurrencyHorizon(str, Enum):
    CODIFIED_THROUGH_DATE = "codified_through_date"
    OFFICIAL_SNAPSHOT_RETRIEVAL = "official_snapshot_retrieval"
    ENACTMENTS_RECONCILED_THROUGH = "enactments_reconciled_through"
    DOCUMENT_AMENDED_THROUGH = "document_amended_through"
    HISTORICAL_AS_OF = "historical_as_of"
    UNKNOWN = "unknown"


class DocumentClassification(str, Enum):
    CONSOLIDATED = "consolidated"
    AMENDMENT_ONLY = "amendment_only"
    ORIGINAL = "original"
    AMBIGUOUS = "ambiguous"


class VerificationSource(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_title: str
    source_url: str
    source_locator: str
    content_hash: str | None = None


class RegulatoryCurrencyRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_retrieved_at: str
    source_version: str | None = None
    source_last_updated: str | None = None
    codified_through: str | None = None
    amended_through: str | None = None
    adopted_date: str | None = None
    effective_date: str | None = None
    verified_at: str | None = None
    valid_as_of: str | None = None
    currency_horizon: CurrencyHorizon | None = None
    source_snapshot_id: str | None = None
    currency_basis: str | None = None
    currency_status: RegulatoryCurrencyStatus
    verification_status: str
    verification_sources: list[VerificationSource] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_verified_status(self):
        if self.currency_status is RegulatoryCurrencyStatus.VERIFIED_CURRENT:
            if not self.currency_basis or not self.verification_sources:
                raise ValueError("verified_current requires currency_basis and verification_sources")
        if self.currency_status is RegulatoryCurrencyStatus.VERIFIED_CURRENT_AS_OF:
            missing = [
                name for name in (
                    "verified_at", "valid_as_of", "currency_horizon",
                    "source_snapshot_id", "currency_basis",
                )
                if getattr(self, name) in (None, "")
            ]
            if missing or not self.verification_sources:
                raise ValueError(
                    "verified_current_as_of requires verified_at, valid_as_of, "
                    "currency_horizon, source_snapshot_id, currency_basis, and "
                    "verification_sources"
                )
        if self.currency_status in {
            RegulatoryCurrencyStatus.CURRENT_OFFICIAL_SNAPSHOT,
            RegulatoryCurrencyStatus.VERIFIED_CODIFIED_SNAPSHOT,
            RegulatoryCurrencyStatus.VERIFIED_AS_OF_DATE,
        } and (not self.currency_basis or not self.verification_sources):
            raise ValueError("verified snapshot status requires currency_basis and verification_sources")
        return self


class SectionCurrency(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section_id: str
    currency_status: RegulatoryCurrencyStatus
    verified_as_of_date: str | None = None
    audit_as_of: str | None = None
    reconciliation_checked_at: str | None = None
    inventory_retrieved_at: str | None = None
    verified_at: str | None = None
    valid_as_of: str | None = None
    currency_horizon: CurrencyHorizon | None = None
    source_snapshot_id: str | None = None
    base_snapshot_id: str | None = None
    codified_through: str | None = None
    uncodified_inventory_snapshot_id: str | None = None
    relevant_uncodified_ordinance_ids: list[str] = Field(default_factory=list)
    unresolved_ordinance_ids: list[str] = Field(default_factory=list)
    reconciliation_complete: bool = False
    verification_basis: str | None = None
    governing_amendment_document_id: str | None = None
    source_locator: str

    @model_validator(mode="after")
    def validate_section_current_as_of(self):
        if self.currency_status in {
            RegulatoryCurrencyStatus.CURRENCY_UNKNOWN,
            RegulatoryCurrencyStatus.UNRESOLVED,
            RegulatoryCurrencyStatus.CONFLICTING_SOURCES,
        } and self.valid_as_of is not None:
            raise ValueError("valid_as_of cannot be set for unresolved or unknown section currency")
        if self.currency_status is RegulatoryCurrencyStatus.VERIFIED_CURRENT_AS_OF:
            missing = [
                name for name in (
                    "verified_at", "valid_as_of", "currency_horizon",
                    "source_snapshot_id", "verification_basis",
                )
                if getattr(self, name) in (None, "")
            ]
            if missing or not self.reconciliation_complete:
                raise ValueError(
                    "verified_current_as_of section currency requires temporal "
                    "metadata, source_snapshot_id, verification_basis, and "
                    "reconciliation_complete=True"
                )
        return self
