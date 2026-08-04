"""Agent request, tool and response contracts."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ConversationMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AgentRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    context: dict[str, Any] = Field(default_factory=dict)
    history: list[ConversationMessage] = Field(default_factory=list, max_length=12)


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | list[Any] | None = None


class AgentResponse(BaseModel):
    answer: str
    answer_type: Literal[
        "historical",
        "predictive",
        "simulation",
        "explanation",
        "clarification",
        "refusal",
    ]
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    tool_calls: list[ToolCall] = Field(default_factory=list)
    model_version: str | None = None
    uncertainty: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    out_of_distribution: bool = False
    request_id: str
