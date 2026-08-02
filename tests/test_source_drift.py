from src.source_drift import (
    EvidenceCache, compare_source_fingerprint, fingerprint_source,
)


def test_checksum_change_marks_findings_stale():
    old = fingerprint_source("plan", b"old")
    new = fingerprint_source("plan", b"new")
    result = compare_source_fingerprint(old, new)
    assert result.drift_detected
    assert result.finding_status == "stale"
    assert result.review_required


def test_cache_is_checksum_scoped():
    cache = EvidenceCache()
    calls = []
    first, hit1 = cache.get_or_create(
        document_id="plan", checksum="a", key="zone1",
        factory=lambda: calls.append("a") or 1,
    )
    second, hit2 = cache.get_or_create(
        document_id="plan", checksum="a", key="zone1",
        factory=lambda: calls.append("duplicate") or 2,
    )
    third, hit3 = cache.get_or_create(
        document_id="plan", checksum="b", key="zone1",
        factory=lambda: calls.append("b") or 3,
    )
    assert (first, second, third) == (1, 1, 3)
    assert (hit1, hit2, hit3) == (False, True, False)
    assert calls == ["a", "b"]
