from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.schemas.development_analysis import DevelopmentAnalysis, DevelopmentSource
from src.schemas.property_qa import UnifiedPropertyQuestionResponse
from src.schemas.regulatory_routing import BaseZoningNarrativeResponse
from src.property_question_topics import PropertyQuestionTopic


QuestionResponseType = Literal[
    "general_property_qa",
    "development_analysis",
    "base_zoning_analysis",
    "regulatory_route_unresolved",
]


class PropertyQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    address: str = Field(min_length=1)
    question: str = Field(min_length=1)
    intent_override: QuestionResponseType | None = None
    zoning_context: dict[str, Any] | None = None


class PropertyQuestionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response_type: QuestionResponseType
    question: str = ""
    normalized_question: str = ""
    address: str = ""
    classified_topics: list[PropertyQuestionTopic] = Field(default_factory=list)
    answer: str | None = None
    general_property_qa: UnifiedPropertyQuestionResponse | None = None
    development_analysis: DevelopmentAnalysis | None = None
    base_zoning_analysis: BaseZoningNarrativeResponse | None = None
    route_diagnostic: str | None = None
    supporting_sources: list[DevelopmentSource] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_mode_payload(self) -> "PropertyQuestionResponse":
        if self.response_type == "development_analysis":
            if (
                self.development_analysis is None
                or self.general_property_qa is not None
                or self.base_zoning_analysis is not None
            ):
                raise ValueError("development_analysis mode requires only a structured analysis.")
        elif self.response_type == "base_zoning_analysis":
            if (
                self.base_zoning_analysis is None
                or self.development_analysis is not None
                or self.general_property_qa is not None
            ):
                raise ValueError("base_zoning_analysis mode requires only a base-zoning narrative.")
        elif self.response_type == "regulatory_route_unresolved":
            if not self.route_diagnostic:
                raise ValueError("The unresolved route requires a diagnostic.")
        elif self.general_property_qa is None or self.development_analysis is not None:
            raise ValueError("general_property_qa mode requires only the Phase 15 response.")
        return self
