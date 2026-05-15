"""
NEON — Chat Schemas
Pydantic v2 models for the /v1/chat proxy endpoint.
"""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------


class PromptRequest(BaseModel):
    """Inbound chat request from the client application."""

    prompt: str = Field(
        ...,
        min_length=1,
        max_length=32_000,
        description="User prompt text to be proxied through NEON.",
    )
    user_id: str = Field(
        ...,
        min_length=1,
        max_length=128,
        description="Unique identifier of the requesting user.",
    )
    model: Optional[str] = Field(
        default=None,
        max_length=64,
        description="Target LLM model identifier. Defaults to server-configured model.",
    )
    temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=2.0,
        description="Sampling temperature for the LLM.",
    )
    max_tokens: Optional[int] = Field(
        default=None,
        ge=1,
        le=128_000,
        description="Maximum tokens in the LLM response.",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Optional session ID for mapping continuity.",
    )
    system_prompt: Optional[str] = Field(
        default=None,
        max_length=16_000,
        description="Optional system-level instruction for the LLM.",
    )


# ---------------------------------------------------------------------------
# Response Models
# ---------------------------------------------------------------------------


class EntityInfo(BaseModel):
    """Metadata about a single detected PII entity (for audit purposes)."""

    type: str
    score: float
    pseudonym: str


class PromptResponse(BaseModel):
    """Outbound response returned to the client."""

    session_id: str = Field(
        ...,
        description="Session ID used for the masking/unmasking cycle.",
    )
    response: str = Field(
        ...,
        description="Final unmasked LLM response.",
    )
    model: str = Field(
        ...,
        description="LLM model that generated the response.",
    )
    usage: Optional[LLMUsage] = Field(
        default=None,
        description="Token usage statistics from the LLM.",
    )
    entities_detected: int = Field(
        default=0,
        description="Number of PII entities detected and masked.",
    )
    replacements_made: int = Field(
        default=0,
        description="Number of pseudonym replacements restored in the response.",
    )


class LLMUsage(BaseModel):
    """Token usage statistics returned by the upstream LLM."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


# --- Fix forward-reference: LLMUsage is defined after PromptResponse ------
PromptResponse.model_rebuild()


class ErrorResponse(BaseModel):
    """Standard error envelope."""

    error: str
    detail: Optional[str] = None
    session_id: Optional[str] = None
