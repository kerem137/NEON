# NEON — API Reference

## Base URL

```
http://localhost:8000    (development)
http://localhost         (Docker Compose — via Nginx proxy)
```

## Authentication

All endpoints (except `/health`) require an API key in the `X-API-Key` header:

```bash
curl -H "X-API-Key: your-api-key-here" http://localhost:8000/v1/usage
```

---

## Endpoints

### System

#### `GET /health`

Liveness probe. No authentication required.

**Response** `200 OK`:
```json
{
  "status": "ok",
  "service": "neon"
}
```

---

### Proxy

#### `POST /v1/chat`

Proxy a chat prompt through NEON's PII masking pipeline.

**Headers:**
| Header | Required | Description |
|--------|----------|-------------|
| `X-API-Key` | Yes | Valid NEON API key |

**Request Body:**
```json
{
  "prompt": "Müşterimiz Ahmet Yılmaz'ın TC Kimlik numarası 12345678901...",
  "user_id": "user-001",
  "model": "gemini-2.0-flash",
  "temperature": 0.7,
  "max_tokens": 4096,
  "system_prompt": "You are a helpful assistant.",
  "session_id": null
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `prompt` | string | Yes | User prompt (1–32,000 chars) |
| `user_id` | string | Yes | Requesting user identifier |
| `model` | string | No | LLM model (default: server config) |
| `temperature` | float | No | Sampling temperature (0.0–2.0, default: 0.7) |
| `max_tokens` | integer | No | Max output tokens (1–128,000) |
| `system_prompt` | string | No | System instruction (max 16,000 chars) |
| `session_id` | string | No | Optional session ID for mapping continuity |

**Response** `200 OK`:
```json
{
  "session_id": "a1b2c3d4e5f6...",
  "response": "Müşterimiz Ahmet Yılmaz'ın bilgileri güncellendi...",
  "model": "gemini-2.0-flash",
  "usage": {
    "prompt_tokens": 150,
    "completion_tokens": 85,
    "total_tokens": 235
  },
  "entities_detected": 4,
  "replacements_made": 5
}
```

**Error Responses:**
| Status | Description |
|--------|-------------|
| `401` | Invalid or missing API key |
| `429` | Rate limit exceeded |
| `502` | LLM upstream error |
| `503` | Session mapping expired |

---

### CSV Sanitization

#### `POST /v1/sanitize/csv`

Upload a CSV file and receive a sanitized version with PII masked.

**Headers:**
| Header | Required | Description |
|--------|----------|-------------|
| `X-AI-Provider` | Yes | LLM provider: `gemini`, `openai`, or `anthropic` |
| `X-API-Key` | Yes | Provider API key |

**Request:** `multipart/form-data` with a `.csv` file (UTF-8 encoded).

**Response:** `200 OK` — Returns a downloadable `.sanitized.csv` file.

---

### Audit Logs

#### `GET /v1/audit`

Retrieve paginated audit logs for the authenticated tenant.

**Headers:**
| Header | Required | Description |
|--------|----------|-------------|
| `X-API-Key` | Yes | Valid NEON API key |

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | integer | 1 | Page number (1-indexed) |
| `page_size` | integer | 50 | Items per page (1–200) |
| `status` | string | — | Filter: `success`, `error`, `rate_limited` |
| `user_id` | string | — | Filter by user ID |
| `start_date` | datetime | — | Filter from this UTC datetime |
| `end_date` | datetime | — | Filter up to this UTC datetime |

**Response** `200 OK`:
```json
{
  "items": [
    {
      "id": "uuid-here",
      "user_id": "user-001",
      "session_id": "a1b2c3d4...",
      "timestamp": "2026-03-18T13:10:12Z",
      "endpoint": "/v1/chat",
      "method": "POST",
      "status_code": 200,
      "status": "success",
      "entity_count": 4,
      "llm_model": "gemini-2.0-flash",
      "latency_ms": 1250.5,
      "error_detail": null
    }
  ],
  "total": 150,
  "page": 1,
  "page_size": 50,
  "total_pages": 3
}
```

---

### Usage Metrics

#### `GET /v1/usage`

Retrieve usage metrics for the authenticated tenant.

**Headers:**
| Header | Required | Description |
|--------|----------|-------------|
| `X-API-Key` | Yes | Valid NEON API key |

**Query Parameters:**
| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `billing_month` | string | — | Specific month (YYYY-MM format) |
| `limit` | integer | 12 | Number of recent months (1–60) |

**Response** `200 OK`:
```json
{
  "tenant_id": "tenant-default",
  "records": [
    {
      "tenant_id": "tenant-default",
      "billing_month": "2026-03",
      "api_calls": 1250,
      "bytes_processed": 524288,
      "prompt_tokens": 45000,
      "completion_tokens": 22000,
      "total_tokens": 67000,
      "pii_entities_masked": 3800,
      "created_at": "2026-03-01T00:00:00Z",
      "updated_at": "2026-03-18T13:10:12Z"
    }
  ],
  "total_api_calls": 1250,
  "total_bytes_processed": 524288,
  "total_tokens": 67000
}
```

---

## Interactive Documentation

NEON auto-generates interactive API docs:

- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`
- **OpenAPI JSON**: `http://localhost:8000/openapi.json`
