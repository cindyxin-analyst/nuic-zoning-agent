from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import os
import re
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field


CRITICAL_PATTERN = re.compile(
    r"(?:"
    r"\b\d+(?:\.\d+)?\s*(?:ft|feet|foot|stories?|units?/?acre)\b|"
    r"\b\d+(?:\.\d+)?\s*%|"
    r"\bFAR\s*\d+(?:\.\d+)?|"
    r"\b(?:lot\s+(?:area|width|depth)|density|parking)\D{0,20}\d+(?:\.\d+)?|"
    r"(?:§|section)\s*[A-Z0-9.-]+"
    r")",
    re.IGNORECASE,
)


class OcrWordResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    bounding_box: tuple[float, float, float, float]
    confidence: float = Field(ge=0, le=1)


class OcrPageResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int = Field(ge=1)
    text: str
    words: list[OcrWordResult] = Field(default_factory=list)
    orientation_degrees: int = 0
    preprocessing_steps: list[str] = Field(default_factory=list)
    provider_name: str
    status: str = "completed"
    review_reasons: list[str] = Field(default_factory=list)
    numeric_second_read_text: str | None = None


class OcrProvider(Protocol):
    def extract_page(
        self,
        image_bytes: bytes,
        *,
        page_number: int,
        language_hints: list[str] | None = None,
    ) -> OcrPageResult: ...


class DisabledOcrProvider:
    def extract_page(
        self, image_bytes: bytes, *, page_number: int,
        language_hints: list[str] | None = None,
    ) -> OcrPageResult:
        return OcrPageResult(
            page_number=page_number,
            text="",
            provider_name="disabled",
            status="disabled",
            review_reasons=["OCR is disabled."],
        )


class TestOcrProvider:
    __test__ = False
    def __init__(self, results: dict[int, OcrPageResult | dict[str, Any]]) -> None:
        self.results = results
        self.calls: list[int] = []

    def extract_page(
        self, image_bytes: bytes, *, page_number: int,
        language_hints: list[str] | None = None,
    ) -> OcrPageResult:
        self.calls.append(page_number)
        value = self.results[page_number]
        return value if isinstance(value, OcrPageResult) else OcrPageResult.model_validate(value)


class LocalTesseractOcrProvider:
    """Optional local adapter. pytesseract/Pillow load only when invoked."""

    def extract_page(
        self, image_bytes: bytes, *, page_number: int,
        language_hints: list[str] | None = None,
    ) -> OcrPageResult:
        try:
            import io
            from PIL import Image
            import pytesseract
        except ImportError:
            return OcrPageResult(
                page_number=page_number, text="", provider_name="local_tesseract",
                status="dependency_unavailable",
                review_reasons=["Local OCR dependencies are unavailable."],
            )
        image = Image.open(io.BytesIO(image_bytes))
        language = "+".join(language_hints or ["eng"])
        data = pytesseract.image_to_data(
            image, lang=language, output_type=pytesseract.Output.DICT
        )
        words: list[OcrWordResult] = []
        for index, raw_text in enumerate(data["text"]):
            text = str(raw_text).strip()
            if not text:
                continue
            confidence = max(0.0, min(float(data["conf"][index]) / 100.0, 1.0))
            left, top = float(data["left"][index]), float(data["top"][index])
            width, height = float(data["width"][index]), float(data["height"][index])
            words.append(OcrWordResult(
                text=text,
                bounding_box=(left, top, left + width, top + height),
                confidence=confidence,
            ))
        return OcrPageResult(
            page_number=page_number,
            text=" ".join(item.text for item in words),
            words=words,
            provider_name="local_tesseract",
        )


class ExternalOcrProviderAdapter:
    """Vendor-neutral callable boundary; credentials/config stay with the caller."""

    def __init__(self, extract: Callable[..., OcrPageResult | dict[str, Any]]) -> None:
        self._extract = extract

    def extract_page(
        self, image_bytes: bytes, *, page_number: int,
        language_hints: list[str] | None = None,
    ) -> OcrPageResult:
        value = self._extract(
            image_bytes, page_number=page_number, language_hints=language_hints
        )
        return value if isinstance(value, OcrPageResult) else OcrPageResult.model_validate(value)


class OcrSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = "disabled"
    enabled: bool = False
    critical_confidence_threshold: float = Field(default=0.92, ge=0.92, le=1)
    general_confidence_threshold: float = Field(default=0.75, ge=0, le=1)
    enable_preprocessing: bool = False
    enable_numeric_second_read: bool = False

    @classmethod
    def from_environment(cls) -> "OcrSettings":
        return cls(
            provider=os.getenv("NUIC_OCR_PROVIDER", "disabled"),
            enabled=_enabled("NUIC_OCR_ENABLED") or _enabled("NUIC_ENABLE_PRODUCTION_OCR"),
            critical_confidence_threshold=float(
                os.getenv("NUIC_OCR_CRITICAL_CONFIDENCE_THRESHOLD", "0.92")
            ),
            general_confidence_threshold=float(
                os.getenv("NUIC_OCR_GENERAL_CONFIDENCE_THRESHOLD", "0.75")
            ),
            enable_preprocessing=_enabled("NUIC_OCR_ENABLE_PREPROCESSING"),
            enable_numeric_second_read=_enabled("NUIC_OCR_ENABLE_NUMERIC_SECOND_READ"),
        )


def provider_from_settings(settings: OcrSettings) -> OcrProvider:
    if not settings.enabled or settings.provider == "disabled":
        return DisabledOcrProvider()
    if settings.provider == "local_tesseract":
        return LocalTesseractOcrProvider()
    raise ValueError(f"Unknown OCR provider: {settings.provider}")


def preprocess_page_image(image_bytes: bytes, settings: OcrSettings) -> tuple[bytes, list[str]]:
    """Optional, dependency-light boundary for orientation/deskew/denoise/contrast."""
    if not settings.enable_preprocessing:
        return image_bytes, []
    # A production deployment may register OpenCV/Pillow transforms here.
    # Until present, preserve bytes and expose the unavailable steps explicitly.
    return image_bytes, [
        "orientation_detection_unavailable",
        "deskew_unavailable",
        "denoise_unavailable",
        "contrast_enhancement_unavailable",
    ]


def verify_ocr_page(
    result: OcrPageResult,
    *,
    settings: OcrSettings,
    numeric_second_read: OcrPageResult | None = None,
) -> OcrPageResult:
    reasons = list(result.review_reasons)
    for word in result.words:
        threshold = (
            settings.critical_confidence_threshold
            if CRITICAL_PATTERN.search(word.text)
            else settings.general_confidence_threshold
        )
        if word.confidence < threshold:
            reasons.append(f"low_confidence_token:{word.text}")
    second_text = None
    if settings.enable_numeric_second_read and numeric_second_read is not None:
        first = _critical_values(result.text)
        second = _critical_values(numeric_second_read.text)
        second_text = numeric_second_read.text
        if first != second:
            reasons.append("numeric_second_read_mismatch")
    return result.model_copy(update={
        "status": "requires_human_review" if reasons else result.status,
        "review_reasons": list(dict.fromkeys(reasons)),
        "numeric_second_read_text": second_text,
    })


def run_ocr_pipeline(
    image_bytes: bytes, *, page_number: int, provider: OcrProvider,
    settings: OcrSettings, numeric_crop_bytes: bytes | None = None,
) -> OcrPageResult:
    if not settings.enabled:
        return DisabledOcrProvider().extract_page(image_bytes, page_number=page_number)
    prepared, steps = preprocess_page_image(image_bytes, settings)
    result = provider.extract_page(prepared, page_number=page_number, language_hints=["eng"])
    second = None
    if settings.enable_numeric_second_read and numeric_crop_bytes is not None:
        second = provider.extract_page(
            numeric_crop_bytes, page_number=page_number, language_hints=["eng"]
        )
    return verify_ocr_page(
        result.model_copy(update={
            "preprocessing_steps": [*result.preprocessing_steps, *steps]
        }),
        settings=settings,
        numeric_second_read=second,
    )


def _critical_values(text: str) -> list[str]:
    return [" ".join(item.group(0).casefold().split()) for item in CRITICAL_PATTERN.finditer(text)]


def _enabled(name: str) -> bool:
    return os.getenv(name, "0").strip().casefold() in {"1", "true", "yes", "on"}
