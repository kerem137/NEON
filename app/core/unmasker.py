"""
NEON — PII Unmasking Engine
Retrieves the pseudonym↔original mapping from Redis and restores
the original values in the LLM response text.
"""

from __future__ import annotations

import json
import re
from typing import Optional

import redis.asyncio as aioredis


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class SessionExpiredError(Exception):
    """Raised when the Redis mapping for a session has expired or is missing."""


class UnmaskingError(Exception):
    """Raised when the unmasking process encounters a critical failure."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def unmask_response(
    masked_text: str,
    session_id: str,
    redis: aioredis.Redis,
    *,
    strict: bool = False,
) -> dict:
    """
    Replace every pseudonym token in *masked_text* with the original PII
    value using the mapping stored in Redis.

    Parameters
    ----------
    masked_text : str
        LLM response that may contain pseudonym tokens
        (e.g. ``<PERSON_a3f1c9>``).
    session_id : str
        The session id returned by :func:`masker.mask_prompt`.
    redis : aioredis.Redis
        Async Redis connection.
    strict : bool
        If ``True``, raise :class:`SessionExpiredError` when the mapping
        is missing.  If ``False`` (default), return the text unchanged.

    Returns
    -------
    dict
        {
            "session_id": str,
            "unmasked_text": str,
            "replacements_made": int,
            "residual_tokens": list[str],
        }
    """
    redis_key = f"neon:session:{session_id}:mapping"

    # --- 1. Retrieve mapping ------------------------------------------------
    raw = await redis.get(redis_key)

    if raw is None:
        if strict:
            raise SessionExpiredError(
                f"Mapping for session '{session_id}' not found or expired."
            )
        return {
            "session_id": session_id,
            "unmasked_text": masked_text,
            "replacements_made": 0,
            "residual_tokens": _find_pseudonym_tokens(masked_text),
        }

    mapping: dict[str, str] = json.loads(raw)

    # --- 2. Replace pseudonyms with originals --------------------------------
    restored_text = masked_text
    replacements_made = 0

    # Sort by longest pseudonym first to avoid partial-match issues
    for pseudonym, original in sorted(
        mapping.items(), key=lambda kv: len(kv[0]), reverse=True
    ):
        if pseudonym in restored_text:
            count = restored_text.count(pseudonym)
            restored_text = restored_text.replace(pseudonym, original)
            replacements_made += count

    # --- 3. Check for residual (un-replaced) tokens -------------------------
    residual = _find_pseudonym_tokens(restored_text)

    return {
        "session_id": session_id,
        "unmasked_text": restored_text,
        "replacements_made": replacements_made,
        "residual_tokens": residual,
    }


async def delete_session(
    session_id: str,
    redis: aioredis.Redis,
) -> bool:
    """
    Explicitly delete a session mapping from Redis.

    Useful for immediate cleanup after the proxy cycle completes,
    rather than waiting for TTL expiry.

    Returns ``True`` if the key existed and was deleted.
    """
    redis_key = f"neon:session:{session_id}:mapping"
    result = await redis.delete(redis_key)
    return result > 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Matches tokens like <PERSON_a3f1c9>, <TR_ID_b2c4e6>, etc.
_PSEUDONYM_RE = re.compile(r"<[A-Z_]+_[0-9a-f]{6}>")


def _find_pseudonym_tokens(text: str) -> list[str]:
    """Return all pseudonym-shaped tokens still present in *text*."""
    return _PSEUDONYM_RE.findall(text)
