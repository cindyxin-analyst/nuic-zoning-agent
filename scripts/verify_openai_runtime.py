from __future__ import annotations

import argparse
import os

from src.openai_runtime import classify_openai_error, create_configured_openai_client, key_fingerprint
from src.settings import get_settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely verify NUIC OpenAI runtime configuration.")
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    print(f"OpenAI enabled: {str(settings.openai_enabled).lower()}")
    print(f"API key configured: {str(bool(settings.openai_api_key)).lower()}")
    print(f"Key fingerprint: {key_fingerprint(settings) or 'not configured'}")
    print(f"Primary model: {'configured' if settings.openai_primary_model else 'not configured'}")
    print(f"Fallback model: {'configured' if settings.openai_fallback_model else 'not configured'}")
    try:
        client = create_configured_openai_client(settings)
    except Exception as exc:
        print(f"Local verification: {str(exc)}")
        return 1
    if not args.live:
        print("Live verification: not requested")
        return 0
    if os.environ.get("RUN_LIVE_OPENAI_TESTS") != "1":
        print("Live verification: blocked; set RUN_LIVE_OPENAI_TESTS=1")
        return 2
    try:
        response = client.responses.create(model=settings.openai_primary_model, input="Reply with OK.", max_output_tokens=8)
        if not getattr(response, "id", None):
            raise RuntimeError("OpenAI response schema did not contain an id")
        print("Live verification: successful")
        return 0
    except Exception as exc:
        print(f"Live verification: {classify_openai_error(exc)}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
