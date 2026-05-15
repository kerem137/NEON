"""
NEON — Async LLM Client (Google Gemini)
Forwards masked prompts to Google Gemini API and returns the raw
completion text.  Uses the official `google-genai` SDK.
"""

from __future__ import annotations

import os
import logging
import asyncio
from typing import Any, Optional

from google import genai
from google.genai import types

logger = logging.getLogger("neon.llm_client")

# ---------------------------------------------------------------------------
# Configuration (env-driven, zero hard-coded secrets)
# ---------------------------------------------------------------------------

LLM_API_KEY: str = os.getenv("NEON_LLM_API_KEY", "")
LLM_DEFAULT_MODEL: str = os.getenv("NEON_LLM_DEFAULT_MODEL", "gemini-2.5-flash")
LLM_TIMEOUT: float = float(os.getenv("NEON_LLM_TIMEOUT", "60"))
LLM_MAX_RETRIES: int = int(os.getenv("NEON_LLM_MAX_RETRIES", "2"))


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class LLMClientError(Exception):
    """Base exception for LLM client failures."""

    def __init__(self, message: str, status_code: int | None = None, body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class LLMAuthenticationError(LLMClientError):
    """Raised on 401/403 from the upstream LLM."""


class LLMRateLimitError(LLMClientError):
    """Raised on 429 from the upstream LLM."""


class LLMServerError(LLMClientError):
    """Raised on 5xx from the upstream LLM."""


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class LLMClient:
    """
    Async client for Google Gemini API via ``google-genai`` SDK.

    Usage::

        async with LLMClient() as client:
            result = await client.chat_completion(
                masked_prompt="Tell me about <PERSON_a3f1c9>",
                model="gemini-2.5-flash",
            )
    """

    def __init__(
        self,
        *,
        api_key: str = LLM_API_KEY,
        timeout: float = LLM_TIMEOUT,
        max_retries: int = LLM_MAX_RETRIES,
    ) -> None:
        self._api_key = api_key
        self._timeout = timeout
        self._max_retries = max_retries
        self._client: genai.Client | None = None

    # -- Lifecycle -----------------------------------------------------------

    async def __aenter__(self) -> "LLMClient":
        self._client = genai.Client(api_key=self._api_key)
        return self

    async def __aexit__(self, *exc: Any) -> None:
        self._client = None

    # -- Public API ----------------------------------------------------------

    async def chat_completion(
        self,
        masked_prompt: str,
        *,
        model: str | None = None,
        system_prompt: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
    ) -> dict:
        """
        Send a generate_content request to Google Gemini.

        Parameters
        ----------
        masked_prompt : str
            The pseudonymized user prompt.
        model : str | None
            Target model; falls back to ``NEON_LLM_DEFAULT_MODEL``.
        system_prompt : str | None
            Optional system instruction prepended to the request.
        temperature : float
            Sampling temperature.
        max_tokens : int | None
            Max output tokens in the completion.

        Returns
        -------
        dict
            {
                "content": str,       # raw completion text
                "model": str,         # model that served the request
                "usage": {
                    "prompt_tokens": int,
                    "completion_tokens": int,
                    "total_tokens": int,
                },
                "finish_reason": str,
            }
        """
        if self._client is None:
            raise RuntimeError(
                "LLMClient must be used as an async context manager."
            )

        model = model or LLM_DEFAULT_MODEL

        # Build Gemini configuration
        config = types.GenerateContentConfig(
            temperature=temperature,
        )
        if max_tokens is not None:
            config.max_output_tokens = max_tokens
        if system_prompt:
            config.system_instruction = system_prompt

        # Retry logic
        return await self._generate_with_retry(model, masked_prompt, config)

    # -- Internals -----------------------------------------------------------

    async def _generate_with_retry(
        self,
        model: str,
        prompt: str,
        config: types.GenerateContentConfig,
    ) -> dict:
        """Call Gemini with naive retry on transient failures."""
        last_exc: Exception | None = None

        for attempt in range(1, self._max_retries + 2):
            try:
                response = await self._client.aio.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=config,
                )

                # Parse response
                content = response.text or ""

                # Extract usage metadata
                usage_meta = response.usage_metadata
                prompt_tokens = 0
                completion_tokens = 0
                total_tokens = 0
                if usage_meta:
                    prompt_tokens = getattr(usage_meta, "prompt_token_count", 0) or 0
                    completion_tokens = getattr(usage_meta, "candidates_token_count", 0) or 0
                    total_tokens = getattr(usage_meta, "total_token_count", 0) or 0

                # Determine finish reason
                finish_reason = "stop"
                if response.candidates:
                    candidate = response.candidates[0]
                    fr = getattr(candidate, "finish_reason", None)
                    if fr is not None:
                        finish_reason = str(fr).lower().replace("finish_reason.", "")

                return {
                    "content": content,
                    "model": model,
                    "usage": {
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens,
                    },
                    "finish_reason": finish_reason,
                }

            except Exception as exc:
                last_exc = exc
                exc_str = str(exc).lower()

                # Classify error
                if "401" in exc_str or "403" in exc_str or "api key" in exc_str:
                    raise LLMAuthenticationError(
                        f"Gemini authentication failed: {exc}",
                        status_code=401,
                        body=str(exc),
                    )
                if "429" in exc_str or "resource_exhausted" in exc_str:
                    raise LLMRateLimitError(
                        f"Gemini rate limited: {exc}",
                        status_code=429,
                        body=str(exc),
                    )

                logger.warning(
                    "Gemini request attempt %d/%d failed: %s",
                    attempt,
                    self._max_retries + 1,
                    exc,
                )
                if attempt <= self._max_retries:
                    await asyncio.sleep(min(2 ** attempt, 8))
                continue

        raise LLMClientError(
            f"All {self._max_retries + 1} attempts failed.",
            body=str(last_exc),
        )
