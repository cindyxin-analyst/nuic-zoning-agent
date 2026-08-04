from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field


class _Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LookupAnswerPayload(_Payload):
    mode: Literal["lookup"] = "lookup"
    conclusion: str
    verified_facts: list[str] = Field(default_factory=list)
    unresolved_checks: list[str] = Field(default_factory=list)
    supporting_sources: list[str] = Field(default_factory=list)


class RulesAnswerPayload(_Payload):
    mode: Literal["rules"] = "rules"
    answer: str
    applicable_standards: list[str] = Field(default_factory=list)
    missing_standards: list[str] = Field(default_factory=list)
    supporting_sources: list[str] = Field(default_factory=list)


class DevelopmentAnalysisAnswerPayload(_Payload):
    mode: Literal["development_analysis"] = "development_analysis"
    analysis: dict[str, Any]


class FeasibilityAnswerPayload(_Payload):
    mode: Literal["feasibility"] = "feasibility"
    current_capacity: str
    conservative_option: str | None = None
    maximum_by_right_option: str | None = None
    upside_option: str | None = None
    recommendation: str | None = None
    approval_risks: list[str] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    supporting_sources: list[str] = Field(default_factory=list)


PropertyAnswerPayload = Annotated[
    Union[
        LookupAnswerPayload,
        RulesAnswerPayload,
        DevelopmentAnalysisAnswerPayload,
        FeasibilityAnswerPayload,
    ],
    Field(discriminator="mode"),
]
