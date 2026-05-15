"""
NEON — PII Masking Engine
High-performance regex + heuristic NLP pipeline for KVKK/GDPR entities.
Stores original↔pseudonym mappings in Redis with session-scoped TTL.

NOTE: This module uses a standalone regex engine instead of Presidio/spaCy
to avoid the Python 3.14 + Pydantic v2 + confection compatibility issue.
When the ecosystem stabilises, swap in AnalyzerEngine for richer NER.
"""

from __future__ import annotations

import re
import uuid
import json
import hashlib
import asyncio
from typing import Optional
from dataclasses import dataclass

import redis.asyncio as aioredis

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

REDIS_MAPPING_TTL: int = 600  # 10 minutes

STRICT_DLP_ALLOWED_ENTITIES: set[str] = {
    "TR_ID",
    "IBAN_CODE",
    "PHONE_NUMBER",
    "PERSON",
}

_NON_PERSON_PHRASES: set[str] = {
    "flashing lights",
    "overwhelmingly positive",
}

_NON_PERSON_TOKENS: set[str] = {
    "game",
    "games",
    "title",
    "product",
    "edition",
    "deluxe",
    "ultimate",
    "remastered",
    "review",
    "reviews",
    "score",
    "rating",
    "status",
    "positive",
    "negative",
    "mixed",
}

# ---------------------------------------------------------------------------
# Entity Detection — Regex Patterns for KVKK Entities
# ---------------------------------------------------------------------------

# Order matters: more specific patterns first to prevent partial matches.
_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
    # Turkish IBAN (TR + 24 digits, with optional spaces)
    (
        "IBAN_CODE",
        re.compile(
            r"\bTR\s?\d{2}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{2}\b"
        ),
        0.95,
    ),
    # Credit Card (13-19 digits with optional separators)
    (
        "CREDIT_CARD",
        re.compile(
            r"\b(?:\d[ -]*?){13,19}\b"
        ),
        0.80,
    ),
    # Email Address
    (
        "EMAIL_ADDRESS",
        re.compile(
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,7}\b"
        ),
        0.95,
    ),
    # Turkish National ID (TC Kimlik No — exactly 11 digits, starts with non-zero)
    (
        "TR_ID",
        re.compile(
            r"\b[1-9]\d{10}\b"
        ),
        0.85,
    ),
    # Phone Numbers (international / Turkish formats)
    (
        "PHONE_NUMBER",
        re.compile(
            r"(?:\+90|0)[\s.-]?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{2}[\s.-]?\d{2}\b"
        ),
        0.85,
    ),
    # Person detection — Turkish name heuristic:
    #   2-4 consecutive Capitalised words (≥2 chars each), allowing Turkish chars
    (
        "PERSON",
        re.compile(
            r"\b(?:[A-ZÇĞİÖŞÜ][a-zçğıöşü]{1,20}(?:\s+|')){1,3}[A-ZÇĞİÖŞÜ][a-zçğıöşü]{1,20}\b"
        ),
        0.60,
    ),
]


@dataclass(frozen=True, slots=True)
class DetectedEntity:
    entity_type: str
    start: int
    end: int
    score: float
    value: str


def _is_real_person_candidate(value: str) -> bool:
    s = value.strip()
    s_lower = s.lower()

    if s_lower in _NON_PERSON_PHRASES:
        return False

    if any(ch.isdigit() for ch in s):
        return False

    tokens = re.split(r"[\s']+", s)
    tokens = [t for t in tokens if t]
    if len(tokens) < 2 or len(tokens) > 4:
        return False

    if any(t.lower() in _NON_PERSON_TOKENS for t in tokens):
        return False

    return True


def _detect_entities(
    text: str,
    score_threshold: float = 0.35,
    *,
    allowed_entity_types: Optional[set[str]] = None,
    strict_dlp: bool = False,
) -> list[DetectedEntity]:
    """Run all regex patterns against *text* and return non-overlapping matches."""
    raw: list[DetectedEntity] = []

    for entity_type, pattern, base_score in _PATTERNS:
        if base_score < score_threshold:
            continue
        if allowed_entity_types is not None and entity_type not in allowed_entity_types:
            continue
        for match in pattern.finditer(text):
            if strict_dlp and entity_type == "PERSON":
                if not _is_real_person_candidate(match.group()):
                    continue
            raw.append(
                DetectedEntity(
                    entity_type=entity_type,
                    start=match.start(),
                    end=match.end(),
                    score=base_score,
                    value=match.group(),
                )
            )

    # Remove overlaps: longer / higher-score match wins
    raw.sort(key=lambda e: (-len(e.value), -e.score, e.start))
    taken: list[DetectedEntity] = []
    occupied: set[int] = set()

    for ent in raw:
        span = set(range(ent.start, ent.end))
        if span & occupied:
            continue  # overlaps with a previously accepted entity
        taken.append(ent)
        occupied |= span

    taken.sort(key=lambda e: e.start)
    return taken


# ---------------------------------------------------------------------------
# Pseudonym Generator
# ---------------------------------------------------------------------------


def _pseudonym(entity_type: str, original_value: str) -> str:
    """
    Deterministic, short pseudonym derived from the entity type + value.
    Format: <ENTITY_TYPE>_<6-char-hex>
    Example: PERSON_a3f1c9
    """
    digest = hashlib.sha256(
        f"{entity_type}:{original_value}".encode()
    ).hexdigest()[:6]
    return f"<{entity_type}_{digest}>"


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


async def mask_prompt(
    text: str,
    redis: aioredis.Redis,
    *,
    language: str = "en",
    session_id: Optional[str] = None,
    score_threshold: float = 0.35,
    allowed_entity_types: Optional[set[str]] = None,
    strict_dlp: bool = False,
) -> dict:
    """
    Detect PII in *text*, replace with pseudonyms, and persist the
    reverse-mapping in Redis under a unique session key.

    Parameters
    ----------
    text : str
        Raw user prompt.
    redis : aioredis.Redis
        Async Redis connection.
    language : str
        Reserved for future Presidio integration.
    session_id : str | None
        Optional caller-supplied session id; generated if omitted.
    score_threshold : float
        Minimum confidence to treat a span as PII.

    Returns
    -------
    dict
        {
            "session_id": str,
            "masked_text": str,
            "entity_count": int,
            "entities_detected": list[dict],
        }
    """
    session_id = session_id or uuid.uuid4().hex

    # --- 1. Detect entities (CPU-bound; offload to thread) ------------------
    loop = asyncio.get_running_loop()
    results = await loop.run_in_executor(
        None,
        lambda: _detect_entities(
            text,
            score_threshold,
            allowed_entity_types=allowed_entity_types,
            strict_dlp=strict_dlp,
        ),
    )

    if not results:
        return {
            "session_id": session_id,
            "masked_text": text,
            "entity_count": 0,
            "entities_detected": [],
        }

    # --- 2. Build mapping & entity metadata ---------------------------------
    mapping: dict[str, str] = {}  # pseudonym -> original
    entities_detected: list[dict] = []

    for ent in results:
        pseudo = _pseudonym(ent.entity_type, ent.value)
        mapping[pseudo] = ent.value
        entities_detected.append(
            {
                "type": ent.entity_type,
                "score": round(ent.score, 4),
                "start": ent.start,
                "end": ent.end,
                "pseudonym": pseudo,
            }
        )

    # --- 3. Replace from end to preserve offsets ----------------------------
    anonymized_text = text
    for ent in sorted(results, key=lambda e: e.start, reverse=True):
        pseudo = _pseudonym(ent.entity_type, ent.value)
        anonymized_text = (
            anonymized_text[: ent.start]
            + pseudo
            + anonymized_text[ent.end :]
        )

    # --- 4. Persist mapping to Redis ----------------------------------------
    redis_key = f"neon:session:{session_id}:mapping"
    await redis.set(redis_key, json.dumps(mapping), ex=REDIS_MAPPING_TTL)

    return {
        "session_id": session_id,
        "masked_text": anonymized_text,
        "entity_count": len(results),
        "entities_detected": entities_detected,
    }
