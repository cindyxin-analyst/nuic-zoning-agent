import pytest

from src.remote_document_security import (
    RemoteDocumentLimits, RemoteDocumentSecurityError,
    validate_ocr_request, validate_pdf_response,
)


def test_pdf_content_and_size_limits():
    limits = RemoteDocumentLimits(max_bytes=4)
    with pytest.raises(RemoteDocumentSecurityError):
        validate_pdf_response(content_type="application/pdf", data=b"%PDFx", limits=limits)
    with pytest.raises(RemoteDocumentSecurityError):
        validate_pdf_response(content_type="text/html", data=b"%PDF", limits=RemoteDocumentLimits())


def test_ocr_page_and_pixel_limits():
    limits = RemoteDocumentLimits(max_ocr_pages=1, max_page_image_pixels=100)
    with pytest.raises(RemoteDocumentSecurityError):
        validate_ocr_request(page_count=2, width=10, height=10, limits=limits)
    with pytest.raises(RemoteDocumentSecurityError):
        validate_ocr_request(page_count=1, width=11, height=10, limits=limits)
