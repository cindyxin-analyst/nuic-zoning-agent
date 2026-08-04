from __future__ import annotations

import os
from collections.abc import Collection
from importlib.metadata import PackageNotFoundError, version
from time import perf_counter
from typing import Any, Protocol

from openai import OpenAI
from pydantic import ValidationError

from src.llm.structured_output_validation import (
    deduplicate_answer_citations,
    validate_structured_zoning_answer,
)
from src.schemas.phase7_pipeline import (
    Phase7LLMExecution,
    Phase7TokenUsage,
)
from src.schemas.structured_zoning_answer import (
    StructuredZoningAnswer,
)


DEFAULT_OPENAI_ZONING_MODEL = "gpt-5-mini"


STRUCTURED_ZONING_SYSTEM_PROMPT = """
You are a zoning regulatory evidence extraction engine.

Your task is to convert the supplied property context, zoning questions,
and retrieved regulatory evidence into the required structured output.

Follow these rules strictly:

1. Use only the evidence supplied in the user input.
2. Do not rely on general zoning knowledge, outside documents, memory,
   assumptions, or unstated municipal practices.
3. Do not invent zoning rules, measurements, districts, document names,
   page numbers, section names, or chunk identifiers.
4. Every evidence citation must use an exact chunk_id supplied in the input.
5. The supporting_text of each citation must be copied as one short,
   contiguous excerpt from the exact cited chunk text. Prefer the shortest
   excerpt that still directly supports the finding, normally one heading,
   sentence, or list item. Do not paraphrase, merge separated passages,
   add ellipses, or correct the source wording.
6. If the supplied evidence does not directly answer a requested topic,
   return status="not_found", an empty values list, and an empty citations list.
7. If supplied sources materially conflict, return status="conflicting"
   and cite at least two distinct supporting chunks.
8. Clearly distinguish permitted uses, prohibited uses, conditional uses,
   accessory uses, and development standards.
9. Do not treat a prohibited-use list as a permitted-use list.
10. Do not calculate buildable area, building envelope, floor area,
    dwelling-unit yield, parking totals, or other derived values.
11. Preserve qualifications, exceptions, approval conditions, and
    applicability limitations stated by the evidence.
12. If an "AUTHORITATIVE PHASE 7 REQUEST" block is present, return
    exactly one finding for every topic listed in its authoritative
    requested topics section.
13. Do not return findings for topics that are not listed in the
    authoritative requested topics section, even if the underlying
    Phase 6 material mentions or asks about additional topics.
14. At most one citation in a finding may reference the same chunk_id.
15. Keep citation excerpts concise. For a long regulatory list, cite the
    exact list heading and only the shortest contiguous item or passage
    needed to support the conclusion instead of reproducing the entire list.
16. Base confidence only on the clarity and completeness of the supplied
    evidence.
17. Do not add fields outside the required structured-output schema.
""".strip()


class ResponsesParseAPI(Protocol):
    """
    Minimal interface required from client.responses.
    """

    def parse(self, **kwargs: Any) -> Any:
        ...


class StructuredOutputClient(Protocol):
    responses: ResponsesParseAPI


class StructuredOutputLLMError(RuntimeError):
    """
    Base exception for the Phase 7 OpenAI structured-output layer.

    Diagnostic attributes are safe to persist in a failure report.
    """

    def __init__(
        self,
        message: str,
        *,
        request_id: str | None = None,
        response_id: str | None = None,
        status_code: int | None = None,
        retryable: bool | None = None,
    ) -> None:
        super().__init__(message)

        self.request_id = request_id
        self.response_id = response_id
        self.status_code = status_code
        self.retryable = retryable


class LLMConfigurationError(StructuredOutputLLMError):
    """
    Raised when required LLM configuration is missing or invalid.
    """


class LLMRequestError(StructuredOutputLLMError):
    """
    Raised when the OpenAI request cannot be completed.
    """


class LLMParsedOutputError(StructuredOutputLLMError):
    """
    Raised when the API response does not contain a parsed zoning answer.
    """


def resolve_openai_zoning_model(
    model: str | None = None,
) -> str:
    """
    Resolve the model used for zoning structured output.

    Resolution order:

        1. Explicit model argument
        2. OPENAI_ZONING_MODEL environment variable
        3. DEFAULT_OPENAI_ZONING_MODEL
    """

    resolved_model = (
        model
        or os.getenv("OPENAI_ZONING_MODEL")
        or DEFAULT_OPENAI_ZONING_MODEL
    ).strip()

    if not resolved_model:
        raise LLMConfigurationError(
            "The OpenAI zoning model cannot be empty."
        )

    return resolved_model


def create_openai_client(
    *,
    api_key: str | None = None,
    timeout_seconds: float = 120.0,
    max_retries: int = 2,
) -> OpenAI:
    """
    Create the production OpenAI client.
    """

    from src.settings import get_settings
    settings = get_settings()
    resolved_api_key = (api_key or (settings.openai_api_key.get_secret_value() if settings.openai_api_key else "")).strip()

    if not resolved_api_key:
        raise LLMConfigurationError(
            "OPENAI_API_KEY is not configured. "
            "Add it to the project .env file or pass api_key explicitly."
        )

    if timeout_seconds <= 0:
        raise LLMConfigurationError(
            "timeout_seconds must be greater than zero."
        )

    if max_retries < 0:
        raise LLMConfigurationError(
            "max_retries cannot be negative."
        )

    kwargs: dict[str, Any] = {
        "api_key": resolved_api_key,
        "timeout": timeout_seconds if timeout_seconds != 120.0 else settings.openai_timeout_seconds,
        "max_retries": max_retries if max_retries != 2 else settings.openai_max_retries,
    }
    if settings.openai_project_id:
        kwargs["project"] = settings.openai_project_id
    if settings.openai_organization_id:
        kwargs["organization"] = settings.openai_organization_id
    return OpenAI(**kwargs)


def _safe_int(
    value: Any,
) -> int | None:
    if value is None:
        return None

    try:
        resolved = int(value)
    except (
        TypeError,
        ValueError,
    ):
        return None

    if resolved < 0:
        return None

    return resolved


def _openai_sdk_version() -> str | None:
    try:
        return version("openai")
    except PackageNotFoundError:
        return None


def _extract_token_usage(
    response: Any,
) -> Phase7TokenUsage:
    usage = getattr(
        response,
        "usage",
        None,
    )

    if usage is None:
        return Phase7TokenUsage()

    input_details = getattr(
        usage,
        "input_tokens_details",
        None,
    )

    output_details = getattr(
        usage,
        "output_tokens_details",
        None,
    )

    return Phase7TokenUsage(
        input_tokens=_safe_int(
            getattr(
                usage,
                "input_tokens",
                None,
            )
        ),
        output_tokens=_safe_int(
            getattr(
                usage,
                "output_tokens",
                None,
            )
        ),
        total_tokens=_safe_int(
            getattr(
                usage,
                "total_tokens",
                None,
            )
        ),
        cached_input_tokens=_safe_int(
            getattr(
                input_details,
                "cached_tokens",
                None,
            )
        ),
        reasoning_output_tokens=_safe_int(
            getattr(
                output_details,
                "reasoning_tokens",
                None,
            )
        ),
    )


def _is_retryable_error(
    exc: Exception,
) -> bool | None:
    error_type = type(exc).__name__

    if error_type in {
        "APIConnectionError",
        "APITimeoutError",
        "RateLimitError",
        "InternalServerError",
    }:
        return True

    status_code = _safe_int(
        getattr(
            exc,
            "status_code",
            None,
        )
    )

    if status_code is None:
        return None

    if status_code in {
        408,
        409,
        429,
    }:
        return True

    if status_code >= 500:
        return True

    return False


def _validate_generation_inputs(
    evidence_prompt: str,
    allowed_chunk_ids: Collection[str],
) -> tuple[str, set[str]]:
    normalized_prompt = evidence_prompt.strip()

    if not normalized_prompt:
        raise LLMConfigurationError(
            "The Phase 6 evidence prompt cannot be empty."
        )

    if isinstance(allowed_chunk_ids, str):
        raise LLMConfigurationError(
            "allowed_chunk_ids must be a collection of chunk IDs, "
            "not one string."
        )

    normalized_chunk_ids = {
        chunk_id.strip()
        for chunk_id in allowed_chunk_ids
        if chunk_id and chunk_id.strip()
    }

    if not normalized_chunk_ids:
        raise LLMConfigurationError(
            "At least one allowed evidence chunk ID is required."
        )

    return (
        normalized_prompt,
        normalized_chunk_ids,
    )


def generate_structured_zoning_answer_with_metadata(
    evidence_prompt: str,
    *,
    allowed_chunk_ids: Collection[str],
    client: StructuredOutputClient | None = None,
    model: str | None = None,
) -> tuple[
    StructuredZoningAnswer,
    Phase7LLMExecution,
]:
    """
    Generate one structured answer and return safe API observability metadata.
    """

    normalized_prompt, normalized_chunk_ids = (
        _validate_generation_inputs(
            evidence_prompt,
            allowed_chunk_ids,
        )
    )

    resolved_model = resolve_openai_zoning_model(
        model
    )

    resolved_client = (
        client
        if client is not None
        else create_openai_client()
    )

    request_started_at = perf_counter()

    try:
        response = resolved_client.responses.parse(
            model=resolved_model,
            input=[
                {
                    "role": "system",
                    "content": STRUCTURED_ZONING_SYSTEM_PROMPT,
                },
                {
                    "role": "user",
                    "content": normalized_prompt,
                },
            ],
            text_format=StructuredZoningAnswer,
        )
    except Exception as exc:
        request_id = getattr(
            exc,
            "request_id",
            None,
        )

        status_code = _safe_int(
            getattr(
                exc,
                "status_code",
                None,
            )
        )

        retryable = _is_retryable_error(
            exc
        )

        detail_parts = [
            "The OpenAI structured-output request failed.",
            f"Error type: {type(exc).__name__}.",
        ]

        if status_code is not None:
            detail_parts.append(
                f"Status code: {status_code}."
            )

        if request_id:
            detail_parts.append(
                f"Request ID: {request_id}."
            )

        raise LLMRequestError(
            " ".join(detail_parts),
            request_id=request_id,
            status_code=status_code,
            retryable=retryable,
        ) from exc

    request_duration_ms = max(
        0,
        round(
            (
                perf_counter()
                - request_started_at
            )
            * 1000
        ),
    )

    request_id = getattr(
        response,
        "_request_id",
        None,
    )

    response_id = getattr(
        response,
        "id",
        None,
    )

    response_status = getattr(
        response,
        "status",
        None,
    )

    returned_model = getattr(
        response,
        "model",
        None,
    )

    metadata = Phase7LLMExecution(
        requested_model=resolved_model,
        returned_model=(
            str(returned_model)
            if returned_model is not None
            else None
        ),
        response_id=(
            str(response_id)
            if response_id is not None
            else None
        ),
        request_id=(
            str(request_id)
            if request_id is not None
            else None
        ),
        response_status=(
            str(response_status)
            if response_status is not None
            else None
        ),
        duration_ms=request_duration_ms,
        prompt_char_count=len(
            normalized_prompt
        ),
        openai_sdk_version=_openai_sdk_version(),
        usage=_extract_token_usage(
            response
        ),
    )

    parsed_answer = getattr(
        response,
        "output_parsed",
        None,
    )

    if parsed_answer is None:
        incomplete_details = getattr(
            response,
            "incomplete_details",
            None,
        )

        details_suffix = ""

        if incomplete_details is not None:
            details_suffix = (
                f" Incomplete details: {incomplete_details!s}."
            )

        raise LLMParsedOutputError(
            "OpenAI returned no parsed StructuredZoningAnswer. "
            f"Response status: {response_status or 'unknown'}."
            f"{details_suffix}",
            request_id=metadata.request_id,
            response_id=metadata.response_id,
            retryable=False,
        )

    if not isinstance(
        parsed_answer,
        StructuredZoningAnswer,
    ):
        try:
            parsed_answer = StructuredZoningAnswer.model_validate(
                parsed_answer
            )
        except ValidationError as exc:
            raise LLMParsedOutputError(
                "OpenAI returned output_parsed, but it could not be "
                "validated as StructuredZoningAnswer.",
                request_id=metadata.request_id,
                response_id=metadata.response_id,
                retryable=False,
            ) from exc

    parsed_answer = deduplicate_answer_citations(
        parsed_answer
    )

    validate_structured_zoning_answer(
        parsed_answer,
        allowed_chunk_ids=normalized_chunk_ids,
    )

    return (
        parsed_answer,
        metadata,
    )


def generate_structured_zoning_answer(
    evidence_prompt: str,
    *,
    allowed_chunk_ids: Collection[str],
    client: StructuredOutputClient | None = None,
    model: str | None = None,
) -> StructuredZoningAnswer:
    """
    Backward-compatible wrapper returning only the structured answer.
    """

    answer, _ = generate_structured_zoning_answer_with_metadata(
        evidence_prompt,
        allowed_chunk_ids=allowed_chunk_ids,
        client=client,
        model=model,
    )

    return answer
