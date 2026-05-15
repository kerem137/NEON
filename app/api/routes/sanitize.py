"""
NEON — /v1/sanitize CSV Route
Accepts a CSV file upload, masks PII in each cell, and returns sanitized CSV.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
from pathlib import Path

from anthropic import Anthropic
from fastapi import APIRouter, File, Header, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from google import genai
from openai import OpenAI

router = APIRouter(prefix="/v1", tags=["sanitize"])

STRICT_DLP_INSTRUCTIONS = (
    "You are a strict DLP engine. Mask ONLY Turkish National IDs (TR_ID), "
    "IBANs (IBAN_CODE), Turkish phone numbers (PHONE_NUMBER), and real human names (PERSON). "
    "Do NOT mask product names, game titles, review scores/statuses, or general text. "
    "Keep CSV structure identical."
)

GEMINI_MODEL = "gemini-2.5-flash"
OPENAI_MODEL = "gpt-4.1-mini"
ANTHROPIC_MODEL = "claude-3-5-haiku-latest"


def _build_user_prompt(column_name: str, cell_value: str, row_data: dict[str, str]) -> str:
    return (
        "Sanitize ONLY the target CSV cell with strict DLP rules.\\n"
        "Return ONLY sanitized cell text. No markdown, no explanations, no extra tokens.\\n"
        f"Target column: {column_name}\\n"
        f"Target cell value: {cell_value}\\n"
        f"CSV row JSON: {json.dumps(row_data, ensure_ascii=False)}"
    )


def _sanitize_with_gemini(api_key: str, system_prompt: str, user_prompt: str) -> str:
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=user_prompt,
        config={"system_instruction": system_prompt, "temperature": 0},
    )
    return (response.text or "").strip()


def _sanitize_with_openai(api_key: str, system_prompt: str, user_prompt: str) -> str:
    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=OPENAI_MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    )
    content = response.choices[0].message.content if response.choices else ""
    return (content or "").strip()


def _sanitize_with_anthropic(api_key: str, system_prompt: str, user_prompt: str) -> str:
    client = Anthropic(api_key=api_key)
    response = client.messages.create(
        model=ANTHROPIC_MODEL,
        max_tokens=512,
        temperature=0,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    text_parts: list[str] = []
    for block in response.content:
        if getattr(block, "type", "") == "text":
            text_parts.append(getattr(block, "text", ""))
    return "".join(text_parts).strip()


async def _sanitize_cell(
    provider: str,
    api_key: str,
    *,
    column_name: str,
    cell_value: str,
    row_data: dict[str, str],
) -> str:
    user_prompt = _build_user_prompt(column_name, cell_value, row_data)

    if provider == "gemini":
        return await asyncio.to_thread(
            _sanitize_with_gemini, api_key, STRICT_DLP_INSTRUCTIONS, user_prompt
        )
    if provider == "openai":
        return await asyncio.to_thread(
            _sanitize_with_openai, api_key, STRICT_DLP_INSTRUCTIONS, user_prompt
        )
    if provider == "anthropic":
        return await asyncio.to_thread(
            _sanitize_with_anthropic, api_key, STRICT_DLP_INSTRUCTIONS, user_prompt
        )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported provider. Use Gemini, OpenAI, or Anthropic.",
    )


@router.post(
    "/sanitize/csv",
    summary="Sanitize uploaded CSV by masking detected PII",
)
async def sanitize_csv(
    file: UploadFile = File(...),
    ai_provider: str | None = Header(default=None, alias="X-AI-Provider"),
    ai_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> StreamingResponse:
    if not ai_provider or not ai_provider.strip() or not ai_api_key or not ai_api_key.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing X-AI-Provider or X-API-Key header.",
        )

    provider = ai_provider.strip().lower()

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are accepted.",
        )

    try:
        raw = await file.read()
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must be UTF-8 encoded.",
        )

    reader = csv.DictReader(io.StringIO(decoded))
    if reader.fieldnames is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must contain a header row.",
        )

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=reader.fieldnames)
    writer.writeheader()

    for row in reader:
        sanitized_row: dict[str, str] = {}
        for key, value in row.items():
            cell = value or ""
            if not cell.strip():
                sanitized_row[key] = cell
                continue

            sanitized_text = await _sanitize_cell(
                provider,
                ai_api_key.strip(),
                column_name=key,
                cell_value=cell,
                row_data={k: (v or "") for k, v in row.items()},
            )
            sanitized_row[key] = sanitized_text if sanitized_text else cell

        writer.writerow(sanitized_row)

    base = Path(file.filename).stem
    out_name = f"{base}.sanitized.csv"

    csv_bytes = io.BytesIO(output.getvalue().encode("utf-8"))
    headers = {"Content-Disposition": f'attachment; filename="{out_name}"'}

    return StreamingResponse(csv_bytes, media_type="text/csv", headers=headers)
