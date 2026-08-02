from src.feature_flags import EvidenceFeatureFlags


def test_all_hardening_flags_default_off(monkeypatch):
    names = (
        "NUIC_ENABLE_BUILDABLE_CONCEPT_V1",
        "NUIC_ENABLE_EVIDENCE_SHADOW_MODE",
        "NUIC_ENABLE_PRODUCTION_OCR",
        "NUIC_ENABLE_SOURCE_DRIFT_CHECK",
        "NUIC_ENABLE_GOLDEN_EVALUATION_GATE",
        "NUIC_ENABLE_PRACTICAL_CONCEPT_LAYER",
    )
    for name in names:
        monkeypatch.delenv(name, raising=False)
    assert not any(EvidenceFeatureFlags.from_environment().model_dump().values())


def test_flags_are_independent(monkeypatch):
    monkeypatch.setenv("NUIC_ENABLE_EVIDENCE_SHADOW_MODE", "1")
    flags = EvidenceFeatureFlags.from_environment()
    assert flags.evidence_shadow_mode
    assert not flags.production_ocr
    assert not flags.practical_concept_layer
