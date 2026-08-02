from __future__ import annotations

from collections import Counter

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from src.schemas.structured_zoning_answer import ZoningTopic


class EvidencePackageSchema(BaseModel):
    """
    Base model for deterministic Phase 6 evidence-package objects.

    These objects are created by application code rather than by the LLM.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class EvidenceChunk(EvidencePackageSchema):
    """
    One exact evidence chunk supplied to the zoning LLM.

    The chunk metadata is the authoritative source used when validating
    citations returned by the model.
    """

    chunk_id: str = Field(
        min_length=1,
        description="Unique internal identifier for the evidence chunk.",
    )

    document_id: str = Field(
        min_length=1,
        description="Internal identifier of the source document.",
    )

    document_title: str = Field(
        min_length=1,
        description="Human-readable title of the source document.",
    )

    section_title: str | None = Field(
        default=None,
        description="Section heading associated with the chunk.",
    )

    page_number: int | None = Field(
        default=None,
        ge=1,
        description="One-based PDF page number associated with the chunk.",
    )

    text: str = Field(
        min_length=1,
        description="Exact regulatory text supplied to the LLM.",
    )


class EvidencePackage(EvidencePackageSchema):
    """
    Complete evidence input for one structured zoning-answer request.

    The evidence_prompt is the formatted Phase 6 prompt sent to the LLM.
    The chunks collection is the authoritative manifest used for
    deterministic citation validation.
    """

    address: str = Field(
        min_length=1,
        description="Property address being analyzed.",
    )

    evidence_prompt: str = Field(
        min_length=1,
        description="Complete Phase 6 evidence-grounded LLM prompt.",
    )

    requested_topics: list[ZoningTopic] = Field(
        min_length=1,
        description="Zoning topics the LLM must answer.",
    )

    chunks: list[EvidenceChunk] = Field(
        min_length=1,
        description="Exact evidence chunks represented in the prompt.",
    )

    @model_validator(mode="after")
    def validate_unique_package_values(self) -> EvidencePackage:
        """
        Prevent ambiguous evidence and duplicate question definitions.
        """

        chunk_ids = [
            chunk.chunk_id
            for chunk in self.chunks
        ]

        duplicate_chunk_ids = sorted(
            chunk_id
            for chunk_id, count in Counter(chunk_ids).items()
            if count > 1
        )

        if duplicate_chunk_ids:
            raise ValueError(
                "Duplicate evidence chunk IDs are not allowed: "
                f"{duplicate_chunk_ids}"
            )

        topic_values = [
            topic.value
            for topic in self.requested_topics
        ]

        duplicate_topics = sorted(
            topic
            for topic, count in Counter(topic_values).items()
            if count > 1
        )

        if duplicate_topics:
            raise ValueError(
                "Duplicate requested topics are not allowed: "
                f"{duplicate_topics}"
            )

        return self

    @property
    def allowed_chunk_ids(self) -> frozenset[str]:
        """
        Exact set of chunk IDs that the LLM may cite.
        """

        return frozenset(
            chunk.chunk_id
            for chunk in self.chunks
        )

    @property
    def chunk_map(self) -> dict[str, EvidenceChunk]:
        """
        Map chunk IDs to their authoritative evidence records.
        """

        return {
            chunk.chunk_id: chunk
            for chunk in self.chunks
        }