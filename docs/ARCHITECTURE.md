# NEON — System Architecture

## Overview

NEON is an enterprise AI proxy & gateway that intercepts prompts, masks PII (Personally Identifiable Information) using NLP-powered regex analysis, forwards sanitized prompts to external LLMs, unmasks responses, and maintains a full GDPR/KVKK-compliant audit trail.

## High-Level Architecture

```
┌─────────────┐     ┌──────────────────────────────────────────────────┐
│   Client /   │     │                   NEON Gateway                   │
│   Dashboard  │────▶│                                                  │
│  (React SPA) │◀────│  ┌──────────┐  ┌────────┐  ┌───────────────┐   │
└─────────────┘     │  │ Auth &    │─▶│ Masker │─▶│  LLM Client   │   │
      Nginx ─────────│  │ Rate Limiter│  │ (PII)  │  │ (Gemini etc.) │   │
                    │  └──────────┘  └────────┘  └───────────────┘   │
                    │       │             │              │             │
                    │       ▼             ▼              ▼             │
                    │  ┌──────────┐  ┌────────┐  ┌───────────────┐   │
                    │  │  Redis   │  │Unmasker│  │   Response    │   │
                    │  │ (Cache & │  │ (PII)  │  │   Cache       │   │
                    │  │ Sessions)│  └────────┘  └───────────────┘   │
                    │  └──────────┘       │                           │
                    │       │             ▼                           │
                    │       │       ┌──────────┐                     │
                    │       │       │  Audit & │                     │
                    │       │       │  Usage   │                     │
                    │       │       │  Logger  │                     │
                    │       │       └──────────┘                     │
                    │       │             │                           │
                    │       ▼             ▼                           │
                    │  ┌──────────────────────┐                      │
                    │  │     PostgreSQL       │                      │
                    │  │  (Audit Logs, Usage) │                      │
                    │  └──────────────────────┘                      │
                    └──────────────────────────────────────────────────┘
```

## Component Breakdown

### Backend (`app/`)

| Module | Path | Responsibility |
|--------|------|----------------|
| **Main** | `app/main.py` | FastAPI app factory, lifecycle hooks, CORS |
| **Proxy Route** | `app/api/routes/proxy.py` | `/v1/chat` — full mask→LLM→unmask pipeline |
| **Sanitize Route** | `app/api/routes/sanitize.py` | `/v1/sanitize/csv` — bulk CSV PII masking |
| **Audit Route** | `app/api/routes/audit.py` | `/v1/audit` — paginated audit log retrieval |
| **Usage Route** | `app/api/routes/usage.py` | `/v1/usage` — tenant usage metrics |
| **Auth Middleware** | `app/api/middleware/auth.py` | API key validation → tenant resolution |
| **Rate Limiter** | `app/api/middleware/rate_limit.py` | Redis-backed fixed-window rate limiting |
| **Masker** | `app/core/masker.py` | Regex-based PII detection & pseudonymization |
| **Unmasker** | `app/core/unmasker.py` | Pseudonym→original restoration from Redis |
| **LLM Client** | `app/core/llm_client.py` | Async Google Gemini SDK client with retries |
| **Cache** | `app/core/cache.py` | SHA-256 keyed semantic response cache |
| **Tasks** | `app/core/tasks.py` | Background audit + usage DB writes |
| **DB Session** | `app/db/session.py` | Async SQLAlchemy engine & session factory |
| **Audit Model** | `app/models/audit.py` | `audit_logs` ORM model (JSONB PII metadata) |
| **Usage Model** | `app/models/usage.py` | `usage_records` ORM model (monthly counters) |
| **Chat Schema** | `app/schemas/chat.py` | Pydantic v2 request/response models |

### Frontend (`frontend/`)

React 19 + TypeScript + Vite 8 SPA dashboard with:
- **UsageMetrics** — Real-time usage analytics visualization
- **AuditTable** — Paginated audit log viewer
- Tailwind CSS 4 for styling
- Nginx reverse proxy for API forwarding in production

### Infrastructure

| Service | Image | Purpose |
|---------|-------|---------|
| `db` | `postgres:16-alpine` | Primary data store (audit logs, usage records) |
| `cache` | `redis:7-alpine` | Session mappings, response cache, rate limits |
| `api` | Custom (Python 3.11) | FastAPI backend with Uvicorn |
| `web` | Custom (Nginx 1.27) | SPA hosting + API reverse proxy |

## Request Flow (POST /v1/chat)

```
1. Client sends prompt with X-API-Key header
2. Auth middleware validates key → resolves tenant
3. Rate limiter checks Redis counter for tenant
4. Masker detects PII entities (regex patterns)
5. Pseudonyms generated & mapping stored in Redis (TTL: 10min)
6. Cache checked for identical masked prompt
7. If miss → LLM Client forwards to Gemini API
8. Response cached for future hits (TTL: 24h)
9. Unmasker restores original PII from Redis mapping
10. Redis mapping deleted (immediate cleanup)
11. Background task logs audit record + upserts usage counters
12. Unmasked response returned to client
```

## PII Entity Types Detected

| Entity | Pattern | Confidence |
|--------|---------|------------|
| `IBAN_CODE` | Turkish IBAN (TR + 24 digits) | 0.95 |
| `EMAIL_ADDRESS` | RFC 5322 compliant | 0.95 |
| `TR_ID` | TC Kimlik No (11 digits, non-zero start) | 0.85 |
| `PHONE_NUMBER` | Turkish phone formats (+90/0xxx) | 0.85 |
| `CREDIT_CARD` | 13-19 digit card numbers | 0.80 |
| `PERSON` | Turkish name heuristic (2-4 capitalized words) | 0.60 |

## Security Model

- **API Key Authentication** — Bearer token in `X-API-Key` header
- **Tenant Isolation** — Each API key maps to a tenant ID
- **PII Never Logged** — Only pseudonyms and entity types stored in audit logs
- **Redis TTL** — Session mappings auto-expire after 10 minutes
- **Rate Limiting** — Per-tenant fixed-window counter (configurable)
- **Non-Root Containers** — Both API and web containers run as non-root
