from src.feature_flags import EvidenceFeatureFlags


def test_feature_dependencies_fail_closed_without_affecting_shadow():
    flags = EvidenceFeatureFlags(practical_concept_layer=True, evidence_shadow_mode=True)
    assert flags.dependency_errors() == ["PRACTICAL_CONCEPT_REQUIRES_BUILDABLE_CONCEPT"]


def test_production_ocr_requires_provider():
    flags = EvidenceFeatureFlags(production_ocr=True)
    assert "PRODUCTION_OCR_PROVIDER_UNAVAILABLE" in flags.dependency_errors()
