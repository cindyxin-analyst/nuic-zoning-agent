from __future__ import annotations

from pathlib import Path
import sys
from time import perf_counter

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.evidence_retrieval import Topic, plan_question, retrieve_evidence_bundle
from src.ocr_provider import OcrPageResult, OcrSettings, TestOcrProvider, run_ocr_pipeline
from src.source_drift import EvidenceCache


def timed(callable_, iterations: int = 100) -> float:
    started = perf_counter()
    for _ in range(iterations):
        callable_()
    return (perf_counter() - started) * 1000 / iterations


def main() -> None:
    cache = EvidenceCache()

    def cache_cold():
        local = EvidenceCache()
        local.get_or_create(
            document_id="plan", checksum="a", key="zone1",
            factory=lambda: {"evidence": 1},
        )

    cache.get_or_create(
        document_id="plan", checksum="a", key="zone1",
        factory=lambda: {"evidence": 1},
    )

    def cache_warm():
        cache.get_or_create(
            document_id="plan", checksum="a", key="zone1",
            factory=lambda: {"unexpected": True},
        )

    provider = TestOcrProvider({
        1: OcrPageResult(
            page_number=1, text="45 feet", provider_name="benchmark"
        )
    })

    def ocr_case():
        run_ocr_pipeline(
            b"image", page_number=1, provider=provider,
            settings=OcrSettings(provider="test", enabled=True),
        )

    plan = plan_question("How many stories are allowed?")

    def second_pass():
        retrieve_evidence_bundle(
            {"controlling_document_ids": ["plan"], "zone_id": "Zone 1"},
            plan,
            retriever=lambda stage, topic, query, context: (
                [{
                    "chunk_id": "p12", "document_id": "plan", "zone_id": "Zone 1",
                    "text": "5 stories", "page": 12,
                }]
                if stage == "second_pass_table" and topic is Topic.MAX_STORIES
                else []
            ),
        )

    values = {
        "cold_cache_ms": timed(cache_cold),
        "warm_cache_ms": timed(cache_warm),
        "ocr_adapter_ms": timed(ocr_case),
        "second_pass_bundle_ms": timed(second_pass, iterations=20),
        "ordinary_question_plan_ms": timed(
            lambda: plan_question("Are there parking requirements?")
        ),
        "buildable_question_plan_ms": timed(
            lambda: plan_question("What can I build here?")
        ),
    }
    for name, value in values.items():
        print(f"{name}={value:.4f}")


if __name__ == "__main__":
    main()
