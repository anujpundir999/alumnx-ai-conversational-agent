# Alumnx AI Labs — FDE Conversational Agent & Analytics Platform

A production-grade, WhatsApp-style conversational AI assistant built for **Alumnx AI Labs** combining:

1. **Zero-Hallucination Grounded KB Q&A** — Embedded ChromaDB vector search + in-memory BM25 fused with Reciprocal Rank Fusion (RRF), strict relevance refusal gate, and clickable bracketed section citations.
2. **Privacy-First Resume Analysis & Job Matching** — Strictly in-memory PDF/DOCX parsing (`io.BytesIO`, zero disk persistence), deterministic regex PII redaction, structured skill extraction, allowlisted Alumnx MCP job search (`post_job` hard-blocked), and two-stage LLM reranking with skill-gap Alumnx program recommendations.
3. **Stage-Wise Telemetry & Dual Sentiment Analytics** — Every LLM call is tracked in **USD & INR** (`1 USD = ₹86`) per LangGraph stage, paired with an executive `/dashboard` strictly separating **Human Provided** feedback from **AI Evaluated** sentiment and highlighting **Silent Dissatisfaction**.

---

## Architecture Overview

```mermaid
flowchart TD
    UI["Next.js + Tailwind + Recharts\n(WhatsApp Chat UI + /dashboard)"] --> API["FastAPI Gateway\n(JWT Test Login, slowapi Rate Limit, CORS)"]
    API --> PII["In-Memory Parser & Regex PII Redactor\n(pypdf / python-docx, zero disk writes)"]
    API --> DB[("PostgreSQL\n(Users, Chats, Telemetry, Feedback)")]
    API --> Router["LangGraph Intent Router\n(gemini-3.1-flash-lite)"]

    Router -->|"kb_rag"| RAG["Hybrid RAG (ChromaDB + BM25 + RRF)\nStrict Relevance Gate"]
    RAG -->|"Score < Threshold"| Refusal["Exact Refusal Fallback\n(0 synthesis tokens)"]
    RAG -->|"Score >= Threshold"| Synth["Grounded Synthesis\n[Section Title] Citations"]

    Router -->|"resume_jobs / job_keyword"| MCP["Allowlisted Alumnx MCP Wrapper\nALLOWED: search_jobs_by_resume, search_jobs_by_keyword\nBLOCKED: post_job"]
    MCP --> Rerank["Job Reranker & Skill-Gap Analyzer\nTop 3-5 Cards + Alumnx Program Upsell"]

    Router -->|"followup"| Followup["History-Backed Follow-up Synthesizer"]

    Synth --> Out["Response Delivery + Stage-Wise Telemetry Badge"]
    Refusal --> Out
    Rerank --> Out
    Followup --> Out
    Out --> BG["FastAPI BackgroundTask\nAsync Sentiment & Query Category"]
    BG --> DB
```

---

## The Three Pillars

1. **LLM — 100% Standardized on `gemini-3.1-flash-lite`**
   - Modeled at `$0.10 / 1M` input tokens and `$0.40 / 1M` output tokens (`1 USD = ₹86`).
   - Standard KB Query (~1,500 in / ~300 out): **`~$0.00027` (`~₹0.023 / query`)**.
   - Resume Upload & Job Reranking (~3,000 in / ~550 out): **`~$0.00052` (`~₹0.045 / query`)**.
   - Supports **1,500+ mixed queries** on a ₹50 credit budget.
2. **System Prompt — Strict Grounding & Safety Rules**
   - Answers strictly from `<knowledge_base_context>` with exact `[Section Title]` citations.
   - Short-circuits out-of-scope queries with the exact approved refusal message.
   - Never attempts to invoke or claim access to `post_job`.
3. **Allowlisted Agent Tools**
   - `search_knowledge_base` (internal Hybrid RAG)
   - `parse_and_redact_resume` (internal deterministic Python)
   - `search_jobs_by_resume` (Alumnx Jobs MCP)
   - `search_jobs_by_keyword` (Alumnx Jobs MCP)
   - **`post_job` is hard-blocked** at the MCP client wrapper layer (`ToolNotAllowedError`).

---

## Tech Stack

| Layer | Technology |
| ----- | ---------- |
| Frontend | Next.js 15 (App Router), TypeScript, Tailwind CSS, Recharts |
| Backend | FastAPI, LangGraph, `google-genai`, Python MCP SDK, `slowapi` |
| Retrieval | Embedded ChromaDB (`all-MiniLM-L6-v2` ONNX) + `rank-bm25` + RRF |
| Database | PostgreSQL (Neon/Supabase) via async SQLAlchemy + Alembic |
| Parsing | `pypdf`, `python-docx` (strictly in-memory `io.BytesIO`) |
| Deploy | Vercel (frontend), Render Docker (backend), Neon (PostgreSQL) |

---

## Local Setup

### 1. Environment Variables

Copy `.env.example` to `.env` at the repository root and fill in your credentials:

```bash
cp .env.example .env
```

Required secrets (never commit `.env`):
- `GEMINI_API_KEY` — Google Gemini API key with `gemini-3.1-flash-lite` access
- `ALUMNX_MCP_URL` — Alumnx Jobs Streamable HTTP MCP endpoint
- `DATABASE_URL` — PostgreSQL URL (`postgresql://...` with Neon SSL is normalized automatically for `asyncpg`)

### 2. Backend

```bash
cd backend
uv venv --python 3.11 .venv
source .venv/bin/activate
uv pip install -r requirements.txt

# Run PostgreSQL migrations
alembic upgrade head

# (Optional) Pre-index Knowledge Base PDF into embedded ChromaDB
python -m app.rag.ingestion

# Run tests
pytest -v

# Start FastAPI dev server
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000` (click **Continue as Evaluator Demo** or enter any test email/name) and visit `http://localhost:3000/dashboard` for analytics.

---

## Key API Endpoints

| Method | Path | Purpose |
| ------ | ---- | ------- |
| `GET` | `/health` | Service health & PostgreSQL connectivity check |
| `POST` | `/auth/login` | Lightweight evaluator/test-user JWT session |
| `GET` | `/conversations` | Persistent sidebar conversations with token/cost totals |
| `GET` | `/conversations/{id}/messages` | History, citations, job cards, feedback, and telemetry |
| `POST` | `/chat` | Text chat → LangGraph router → grounded reply + async sentiment |
| `POST` | `/chat/resume` | In-memory PDF/DOCX upload → PII redaction → MCP job cards |
| `POST` | `/feedback` | Explicit `HUMAN` sentiment (`HAPPY`, `NEUTRAL`, `NOT_HAPPY`) |
| `GET` | `/analytics/summary` | KPIs, categories, Human vs AI sentiment, Silent Dissatisfaction, stage costs |
| `GET` | `/analytics/conversations` | Paginated, searchable conversation-level analytics |

---

## Security & Privacy Highlights

- **Zero Disk Storage for Resumes:** Uploaded PDF/DOCX files are read into `io.BytesIO`, stripped of emails/phones/addresses via regex, and dropped immediately.
- **Hard-Coded MCP Allowlist:** Only `search_jobs_by_resume` and `search_jobs_by_keyword` pass `assert_tool_allowed()`; `post_job` raises `ToolNotAllowedError` before any network call.
- **Rate Limiting:** Per-IP `slowapi` limits on `/chat` and `/chat/resume` protect Gemini credits.
- **No Secrets in Git:** `.gitignore` excludes `.env`, `resume/`, and local planning docs.

---

## Deployment

- **Backend (Render):** Use [`render.yaml`](./render.yaml) (Blueprint deploy from repo root). Configure `GEMINI_API_KEY`, `ALUMNX_MCP_URL`, `DATABASE_URL`, and `CORS_ORIGINS` (your Vercel URL). Migrations run automatically on container startup, and the Knowledge Base PDF indexes cleanly into embedded ChromaDB on first boot.
- **Frontend (Vercel):** Import the repository with Root Directory set to `frontend` and set `NEXT_PUBLIC_API_URL` to your Render backend URL.
