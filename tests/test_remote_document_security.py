import socket

import pytest

from src.remote_document_security import RemoteDocumentSecurityError, validate_remote_url


def _resolver(address):
    return lambda *_args, **_kwargs: [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))
    ]


@pytest.mark.parametrize("url", [
    "http://jerseycitynj.gov/file.pdf", "file:///etc/passwd",
    "https://user:pass@jerseycitynj.gov/file.pdf",
    "https://example.com/file.pdf",
])
def test_unsafe_urls_are_rejected(url):
    with pytest.raises(RemoteDocumentSecurityError):
        validate_remote_url(url, resolver=_resolver("8.8.8.8"))


def test_dns_rebinding_to_private_ip_is_rejected():
    with pytest.raises(RemoteDocumentSecurityError):
        validate_remote_url(
            "https://data.jerseycitynj.gov/file.pdf", resolver=_resolver("127.0.0.1")
        )
