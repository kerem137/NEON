"""
NEON — Self-Contained E2E Masking Pipeline Test
Runs entirely in-process using fakeredis (no external Redis/PG needed).

Tests the full cycle:
  1. Detect & mask PII in a Turkish prompt
  2. Simulate LLM echoing the masked text
  3. Unmask pseudonyms back to originals
  4. Print detected entities as audit data

Usage:
    python test_e2e.py
"""

import asyncio
import json
import os
import sys

import fakeredis.aioredis

# ---------------------------------------------------------------------------
# Ensure the project root is importable
# ---------------------------------------------------------------------------
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.core.masker import mask_prompt
from app.core.unmasker import unmask_response, delete_session


PROMPT = (
    "Müşterimiz Ahmet Yılmaz'ın TC Kimlik numarası 12345678901, "
    "kendisine ait TR123456789012345678901234 IBAN numaralı hesaba "
    "50.000 TL yatırılacak. E-posta adresi ahmet.yilmaz@example.com. "
    "Bu metni düzelt."
)


async def run_e2e() -> None:
    print("=" * 70)
    print("NEON E2E MASKING PIPELINE TEST (in-process)")
    print("=" * 70)

    # ── Fake Redis ─────────────────────────────────────────────────────
    redis = fakeredis.aioredis.FakeRedis(decode_responses=True)

    # ── Step 1: Mask ───────────────────────────────────────────────────
    print("\n[1/4] MASKING — Detecting PII entities in prompt...\n")
    print(f"  📤 Original Prompt:\n     {PROMPT}\n")

    mask_result = await mask_prompt(text=PROMPT, redis=redis)

    session_id = mask_result["session_id"]
    masked_text = mask_result["masked_text"]
    entity_count = mask_result["entity_count"]
    entities = mask_result["entities_detected"]

    print(f"  ✅ Session ID:  {session_id}")
    print(f"  🔒 Masked Text:\n     {masked_text}\n")
    print(f"  🔍 Entities Detected: {entity_count}")
    for ent in entities:
        print(f"     • {ent['type']:<15} (score: {ent['score']})  →  {ent['pseudonym']}")

    # ── Step 2: Simulate LLM Forward ───────────────────────────────────
    print("\n" + "-" * 70)
    print("[2/4] LLM FORWARD — Simulating external LLM response...\n")

    # Simulate LLM echoing back masked text (as it would in a real call)
    simulated_llm_response = (
        f"İşte düzeltilmiş metin: {masked_text} "
        f"Hesap sahibi {entities[0]['pseudonym']} olarak doğrulanmıştır."
        if entities
        else masked_text
    )
    print(f"  🤖 LLM Response (still masked):\n     {simulated_llm_response[:200]}...")

    # ── Step 3: Unmask ─────────────────────────────────────────────────
    print("\n" + "-" * 70)
    print("[3/4] UNMASKING — Restoring original PII values...\n")

    unmask_result = await unmask_response(
        masked_text=simulated_llm_response,
        session_id=session_id,
        redis=redis,
    )

    final_text = unmask_result["unmasked_text"]
    replacements = unmask_result["replacements_made"]
    residual = unmask_result["residual_tokens"]

    print(f"  ✅ Replacements Made: {replacements}")
    print(f"  📥 Final Unmasked Response:\n     {final_text}\n")
    if residual:
        print(f"  ⚠️  Residual tokens (un-replaced): {residual}")

    # ── Step 4: Cleanup + Audit Summary ────────────────────────────────
    deleted = await delete_session(session_id, redis)
    print("-" * 70)
    print("[4/4] CLEANUP & AUDIT SUMMARY\n")
    print(f"  🗑️  Session deleted from Redis: {deleted}")

    audit_record = {
        "session_id": session_id,
        "endpoint": "/v1/chat",
        "status": "success",
        "entity_count": entity_count,
        "entities_detected": [
            {"type": e["type"], "score": e["score"], "pseudonym": e["pseudonym"]}
            for e in entities
        ],
        "replacements_made": replacements,
    }
    print(f"\n  📋 Audit Log Entry (JSON):")
    print(json.dumps(audit_record, indent=4, ensure_ascii=False))

    # ── Assertions ─────────────────────────────────────────────────────
    print("\n" + "=" * 70)
    assert entity_count >= 3, f"Expected ≥3 entities, got {entity_count}"
    entity_types = {e["type"] for e in entities}
    assert "PERSON" in entity_types, "PERSON not detected"
    assert "TR_ID" in entity_types, "TR_ID not detected"
    assert "IBAN_CODE" in entity_types, "IBAN_CODE not detected"
    assert replacements >= 3, f"Expected ≥3 replacements, got {replacements}"
    assert "Ahmet Yılmaz" in final_text, "Person name not restored"
    assert "12345678901" in final_text, "TC Kimlik not restored"

    print("✅ ALL ASSERTIONS PASSED — Pipeline is working correctly.")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(run_e2e())
