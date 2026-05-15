<p align="center">
  <img src="frontend/public/favicon.svg" width="80" alt="NEON Logo" />
</p>

<h1 align="center">NEON</h1>
<p align="center">
  <strong>Enterprise AI Proxy &amp; PII Gateway</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11-blue?logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=white" alt="React" />
  <img src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" />
</p>

<p align="center">
  Intercepts prompts · Masks PII via NLP · Forwards to LLMs · Unmasks responses · Maintains GDPR/KVKK audit trail
</p>

---

## 🔍 What is NEON?

**NEON** is an enterprise-grade AI proxy that sits between your applications and external LLM providers (Google Gemini, OpenAI, Anthropic). It automatically detects and masks Personally Identifiable Information (PII) in prompts before they reach the LLM, then restores the original values in the response — all while maintaining a complete, GDPR/KVKK-compliant audit trail.

### Key Features

| Feature | Description |
|---------|-------------|
| 🛡️ **PII Masking** | Regex-based detection of Turkish IDs, IBANs, emails, phone numbers, names |
| 🔄 **Transparent Proxy** | Mask → Forward → Unmask pipeline, invisible to end users |
| ⚡ **Response Caching** | SHA-256 keyed semantic cache reduces cost & latency |
| 📊 **Audit Trail** | Immutable, append-only PostgreSQL logs (never stores raw PII) |
| 📈 **Usage Analytics** | Per-tenant monthly metrics (API calls, tokens, bytes) |
| 🔐 **Multi-Tenant Auth** | API key → tenant isolation with Redis rate limiting |
| 📄 **CSV Sanitization** | Bulk PII masking via file upload (Gemini/OpenAI/Anthropic) |
| 🖥️ **Dashboard** | React SPA with real-time usage metrics & audit viewer |
| 🐳 **Docker Ready** | One-command deployment with Docker Compose |

---

## 🏗️ Architecture

```
Client → Nginx (SPA + Proxy) → FastAPI Backend
                                    │
                        ┌───────────┼───────────┐
                        ▼           ▼           ▼
                     Masker      Cache       LLM Client
                    (Regex)    (Redis)      (Gemini API)
                        │           │           │
                        ▼           ▼           ▼
                     Unmasker   Sessions    Background
                        │       (Redis)      Tasks
                        │                      │
                        └──────────┬───────────┘
                                   ▼
                              PostgreSQL
                          (Audit + Usage)
```

> See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system design.

---

## 🚀 Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) & [Docker Compose](https://docs.docker.com/compose/install/)
- A Google Gemini API key ([Get one here](https://aistudio.google.com/apikey))

### 1. Clone & Configure

```bash
git clone https://github.com/your-username/neon.git
cd neon
cp .env.example .env
```

Edit `.env` and set your credentials:

```env
NEON_DB_PASSWORD=your_secure_password
NEON_LLM_API_KEY=your_gemini_api_key
NEON_API_KEYS={"your-api-key":"tenant-default"}
```

### 2. Launch

```bash
docker compose up -d --build
```

This starts all 4 services:

| Service | Port | URL |
|---------|------|-----|
| **Dashboard** | `80` | http://localhost |
| **API** | `8000` | http://localhost:8000 |
| **Swagger Docs** | `8000` | http://localhost:8000/docs |
| **PostgreSQL** | `5432` | — |
| **Redis** | `6379` | — |

### 3. Test

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "prompt": "Müşterimiz Ahmet Yılmaz'\''ın TC Kimlik numarası 12345678901.",
    "user_id": "demo-user"
  }'
```

---

## 🛠️ Development Setup

### Backend (Python)

```bash
# Create virtual environment
python -m venv .venv

# Activate (Windows)
.venv\Scripts\activate

# Activate (macOS/Linux)
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run the backend (requires PostgreSQL & Redis)
uvicorn app.main:app --reload --port 8000
```

### Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

### Run Tests

```bash
# E2E masking pipeline test (no external services needed)
python -m pytest tests/ -v
```

---

## 📁 Project Structure

```
neon/
├── app/                          # Backend source code
│   ├── api/
│   │   ├── middleware/
│   │   │   ├── auth.py           # API key auth → tenant resolution
│   │   │   └── rate_limit.py     # Redis fixed-window rate limiter
│   │   └── routes/
│   │       ├── proxy.py          # POST /v1/chat — main pipeline
│   │       ├── sanitize.py       # POST /v1/sanitize/csv
│   │       ├── audit.py          # GET  /v1/audit
│   │       └── usage.py          # GET  /v1/usage
│   ├── core/
│   │   ├── masker.py             # PII detection & pseudonymization
│   │   ├── unmasker.py           # Pseudonym → original restoration
│   │   ├── llm_client.py         # Async Gemini API client
│   │   ├── cache.py              # Semantic response cache
│   │   └── tasks.py              # Background audit/usage logging
│   ├── db/
│   │   └── session.py            # Async SQLAlchemy engine & sessions
│   ├── models/
│   │   ├── audit.py              # AuditLog ORM model
│   │   └── usage.py              # UsageRecord ORM model
│   ├── schemas/
│   │   └── chat.py               # Pydantic v2 request/response models
│   └── main.py                   # FastAPI app factory & lifecycle
├── frontend/                     # React 19 + TypeScript + Vite 8
│   ├── src/
│   │   ├── components/
│   │   │   ├── AuditTable.tsx    # Audit log viewer
│   │   │   └── UsageMetrics.tsx  # Usage analytics dashboard
│   │   ├── services/
│   │   │   └── api.ts            # API client (Axios)
│   │   └── App.tsx               # Main application
│   ├── nginx.conf                # Production reverse proxy config
│   └── Dockerfile                # Multi-stage: Node build → Nginx serve
├── tests/
│   └── test_e2e.py               # E2E masking pipeline test
├── docs/
│   ├── ARCHITECTURE.md           # System design documentation
│   └── API.md                    # API endpoint reference
├── docker-compose.yml            # Full-stack orchestration
├── Dockerfile                    # Backend multi-stage build
├── requirements.txt              # Python dependencies
├── .env.example                  # Environment variable template
├── .gitignore                    # Git ignore rules
└── LICENSE                       # MIT License
```

---

## ⚙️ Configuration

All configuration is via environment variables (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `NEON_DB_PASSWORD` | `neon` | PostgreSQL password |
| `NEON_LLM_API_KEY` | — | Google Gemini API key |
| `NEON_LLM_DEFAULT_MODEL` | `gemini-2.0-flash` | Default LLM model |
| `NEON_API_KEYS` | `{}` | JSON map of API key → tenant ID |
| `NEON_RATE_LIMIT_MAX` | `50` | Max requests per window |
| `NEON_RATE_LIMIT_WINDOW` | `60` | Rate limit window (seconds) |
| `NEON_CACHE_TTL` | `86400` | Response cache TTL (seconds) |
| `NEON_CACHE_ENABLED` | `true` | Enable/disable response caching |
| `NEON_LOG_LEVEL` | `INFO` | Logging level |

---

## 📡 API Reference

See [docs/API.md](docs/API.md) for the complete API documentation.

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Liveness probe |
| `POST` | `/v1/chat` | PII-masked LLM proxy |
| `POST` | `/v1/sanitize/csv` | Bulk CSV PII sanitization |
| `GET` | `/v1/audit` | Paginated audit logs |
| `GET` | `/v1/usage` | Tenant usage metrics |
| `GET` | `/docs` | Swagger UI |
| `GET` | `/redoc` | ReDoc |

---

## 🔒 Security

- **Zero PII in Logs** — Only pseudonyms and entity types are stored in audit records
- **Session Scoped** — Redis mappings auto-expire after 10 minutes
- **Non-Root Containers** — Both API and web containers run as unprivileged users
- **Rate Limiting** — Per-tenant fixed-window counters prevent abuse
- **API Key Auth** — Every request requires a valid bearer token

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).
