"""
NEON — API Key Authentication
FastAPI Security dependency that validates bearer API keys
and resolves them to a tenant context.
"""

from __future__ import annotations

import os
import json
import logging
from dataclasses import dataclass
from typing import Optional

from fastapi import Security, HTTPException, status
from fastapi.security import APIKeyHeader

logger = logging.getLogger("neon.auth")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# API keys are stored as a JSON map: {"<key>": "<tenant_id>", ...}
# In production, replace with a secrets manager or database lookup.
_RAW_KEYS: str = os.getenv("NEON_API_KEYS", "{}")

_API_KEY_MAP: dict[str, str] = {}


def _load_api_keys() -> dict[str, str]:
    """Parse the NEON_API_KEYS env var into a key→tenant_id map."""
    global _API_KEY_MAP
    try:
        _API_KEY_MAP = json.loads(_RAW_KEYS)
    except json.JSONDecodeError:
        logger.error(
            "NEON_API_KEYS env var is not valid JSON. No keys registered."
        )
        _API_KEY_MAP = {}
    logger.info("Loaded %d API key(s).", len(_API_KEY_MAP))
    return _API_KEY_MAP


# Load on module import
_load_api_keys()


# ---------------------------------------------------------------------------
# Tenant Context
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Resolved identity attached to every authenticated request."""

    tenant_id: str
    api_key_prefix: str  # first 8 chars for safe logging


# ---------------------------------------------------------------------------
# FastAPI Security Scheme
# ---------------------------------------------------------------------------

_api_key_header = APIKeyHeader(
    name="X-API-Key",
    scheme_name="NEON API Key",
    description="Provide your NEON API key in the X-API-Key header.",
    auto_error=False,
)


async def require_api_key(
    api_key: Optional[str] = Security(_api_key_header),
) -> TenantContext:
    """
    FastAPI dependency that validates the ``X-API-Key`` header.

    Returns
    -------
    TenantContext
        Resolved tenant identity if the key is valid.

    Raises
    ------
    HTTPException 401
        If the key is missing or not recognised.
    """
    if api_key is None:
        logger.warning("Request missing X-API-Key header.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Supply a valid key in the X-API-Key header.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    tenant_id = _API_KEY_MAP.get(api_key)
    if tenant_id is None:
        prefix = api_key[:8] if len(api_key) >= 8 else api_key
        logger.warning("Invalid API key presented: %s***", prefix)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    ctx = TenantContext(
        tenant_id=tenant_id,
        api_key_prefix=api_key[:8],
    )
    logger.debug("Authenticated tenant=%s key=%s***", ctx.tenant_id, ctx.api_key_prefix)
    return ctx


def reload_api_keys() -> int:
    """
    Hot-reload API keys from the environment variable.
    Returns the number of keys loaded.
    Useful for admin endpoints or signals-based config refresh.
    """
    global _RAW_KEYS
    _RAW_KEYS = os.getenv("NEON_API_KEYS", "{}")
    _load_api_keys()
    return len(_API_KEY_MAP)
