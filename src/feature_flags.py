from __future__ import annotations

import os

from pydantic import BaseModel, ConfigDict


class EvidenceFeatureFlags(BaseModel):
    model_config = ConfigDict(extra="forbid")
    buildable_concept_v1: bool = False
    evidence_shadow_mode: bool = False
    production_ocr: bool = False
    source_drift_check: bool = False
    golden_evaluation_gate: bool = False
    practical_concept_layer: bool = False

    @classmethod
    def from_environment(cls) -> "EvidenceFeatureFlags":
        return cls(
            buildable_concept_v1=_on("NUIC_ENABLE_BUILDABLE_CONCEPT_V1"),
            evidence_shadow_mode=_on("NUIC_ENABLE_EVIDENCE_SHADOW_MODE"),
            production_ocr=_on("NUIC_ENABLE_PRODUCTION_OCR"),
            source_drift_check=_on("NUIC_ENABLE_SOURCE_DRIFT_CHECK"),
            golden_evaluation_gate=_on("NUIC_ENABLE_GOLDEN_EVALUATION_GATE"),
            practical_concept_layer=_on("NUIC_ENABLE_PRACTICAL_CONCEPT_LAYER"),
        )

    def dependency_errors(
        self, *, environment: str | None = None, ocr_provider_available: bool = False
    ) -> list[str]:
        environment = (environment or os.getenv("NUIC_ENVIRONMENT", "development")).casefold()
        errors: list[str] = []
        if self.practical_concept_layer and not self.buildable_concept_v1:
            errors.append("PRACTICAL_CONCEPT_REQUIRES_BUILDABLE_CONCEPT")
        if environment == "production" and self.buildable_concept_v1 and not self.golden_evaluation_gate:
            errors.append("PRODUCTION_CONCEPT_REQUIRES_GOLDEN_GATE")
        if self.production_ocr and not ocr_provider_available:
            errors.append("PRODUCTION_OCR_PROVIDER_UNAVAILABLE")
        return errors


def _on(name: str) -> bool:
    return os.getenv(name, "0").strip().casefold() in {"1", "true", "yes", "on"}
