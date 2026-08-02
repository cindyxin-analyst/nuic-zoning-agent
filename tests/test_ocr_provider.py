import pytest

from src.ocr_provider import (
    DisabledOcrProvider, OcrPageResult, OcrSettings, OcrWordResult,
    TestOcrProvider, provider_from_settings, run_ocr_pipeline,
)


def _page(text, confidence=0.99):
    return OcrPageResult(
        page_number=1, text=text, provider_name="test",
        words=[OcrWordResult(
            text=text, bounding_box=(0, 0, 10, 10), confidence=confidence
        )],
    )


def test_disabled_provider_is_fail_closed_and_does_not_load_dependency():
    provider = provider_from_settings(OcrSettings())
    assert isinstance(provider, DisabledOcrProvider)
    assert provider.extract_page(b"x", page_number=1).status == "disabled"


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("15 feet", "45 feet"),
        ("3 stories", "8 stories"),
        ("FAR 0.5", "FAR 5"),
        ("50%", "80%"),
        ("25 ft", "2.5 ft"),
        ("Section 345-1", "Section 345-7"),
    ],
)
def test_numeric_second_read_mismatch_requires_review(first, second):
    provider = TestOcrProvider({1: _page(first), 2: _page(second)})
    calls = iter([_page(first), _page(second)])

    class Sequential:
        def extract_page(self, *args, **kwargs):
            return next(calls)

    result = run_ocr_pipeline(
        b"full", page_number=1, provider=Sequential(),
        settings=OcrSettings(
            provider="test", enabled=True, enable_numeric_second_read=True
        ),
        numeric_crop_bytes=b"crop",
    )
    assert result.status == "requires_human_review"
    assert "numeric_second_read_mismatch" in result.review_reasons


def test_low_confidence_critical_number_never_completes_verified():
    result = run_ocr_pipeline(
        b"image", page_number=1,
        provider=TestOcrProvider({1: _page("45 feet", 0.91)}),
        settings=OcrSettings(provider="test", enabled=True),
    )
    assert result.status == "requires_human_review"
    assert result.review_reasons == ["low_confidence_token:45 feet"]
