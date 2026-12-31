<div align="center">

# Alumnx AI Labs — FDE Conversational Agent & Analytics Platform

**A production-grade, WhatsApp-style AI assistant with zero-hallucination Hybrid RAG, privacy-first resume-to-job matching via MCP, per-stage USD/INR telemetry, and dual Human vs. AI sentiment analytics.**

[![Next.js 15](https://img.shields.io/badge/Frontend-Next.js%2015-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/Agent-LangGraph-1C3C3C)](https://www.langchain.com/langgraph)
[![Gemini 3.1 Flash Lite](https://img.shields.io/badge/LLM-gemini--3.1--flash--lite-4285F4?logo=googlegemini&logoColor=white)](https://ai.google.dev/)
[![ChromaDB + BM25](https://img.shields.io/badge/RAG-ChromaDB%20%2B%20BM25%20%2B%20RRF-008069)](https://www.trychroma.com/)
[![PostgreSQL](https://img.shields.io/badge/DB-PostgreSQL%20%2B%20asyncpg-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Tests](https://img.shields.io/badge/pytest-14%20passed-16a34a)](./backend/tests)

[Product Showcase](#-product-showcase) · [Architecture](#-system-architecture) · [RAG & MCP Pipelines](#-core-pipelines) · [Cost & Telemetry](#-token-economics--the-three-pillars) · [API Reference](#-api-reference) · [Local Setup](#-local-setup)

</div>

---

## Why This Platform Stands Out

Most LLM chat demos wrap a single prompt around a vector store. This platform is engineered like a production Forward Deployed Engineering (FDE) system across **four tightly integrated pillars**:

| Capability | Engineering Implementation |
| ---------- | -------------------------- |
| **Zero-Hallucination KB Q&A** | Header-aware chunking (**20 chunks** across **6 canonical PDF sections**), embedded **ChromaDB** (`hnsw:space: cosine`) + **BM25** lexical search fused via **Reciprocal Rank Fusion (`k = 60`)**, dual-condition refusal gate, and clickable `[Section Title]` citations with source excerpts and relevance scores. |
| **Privacy-First Resume Matching** | PDF/DOCX uploads are parsed strictly in-memory (`io.BytesIO`, raw bytes dropped immediately), stripped of emails/phones/addresses via deterministic regex PII redaction, and matched against live Alumnx jobs through a **hard-allowlisted MCP client** where `post_job` raises `ToolNotAllowedError` before any network call. |
| **Two-Stage Job Reranking & Upsell** | Deduplicated MCP job results are reranked by `gemini-3.1-flash-lite` into structured match cards with fit percentages, overlapping skill highlights, concrete skill gaps, and grounded **Alumnx program recommendations**. |
| **Stage-Wise Telemetry & Dual Sentiment** | Every LangGraph node logs exact input/output tokens, latency (ms), and cost in **USD & INR** (`1 USD = ₹86`). A non-blocking `BackgroundTask` classifies query category & AI sentiment — **strictly separated** from explicit Human button feedback to surface **Silent Dissatisfaction**. |

---

## 📸 Product Showcase

> Captured live from the running application (`1440×900`) backed by Neon PostgreSQL, embedded ChromaDB, `gemini-3.1-flash-lite`, and the Alumnx Jobs MCP server.

### 1. Grounded KB Q&A & Expandable Stage-Wise Telemetry
Every Knowledge Base answer enforces inline `[Section Title]` citations, clickable source pills, message-level Human sentiment controls, and an expandable per-turn cost/latency ledger across every LangGraph stage.

![Grounded RAG Q&A with citations and expanded stage-wise telemetry](docs/screenshots/02-grounded-rag-telemetry.png)

### 2. Interactive Citation Preview & Privacy-First Resume Job Matching
<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/03-citation-preview.png" alt="Interactive Knowledge Base Citation preview modal" />
      <p align="center"><b>Knowledge Base Citation Modal</b><br/>Click any source pill to inspect the exact page range, cosine relevance score (<code>67%</code>), and verbatim PDF excerpt.</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/04-resume-job-matching.png" alt="In-memory PII-redacted resume upload and structured MCP job match cards" />
      <p align="center"><b>Resume Matching &amp; PII Redaction</b><br/>Displays the deterministic redaction badge (<code>1 email, 1 phone, 0 address</code>), <code>98%</code> / <code>95%</code> job match cards, skill-gap detection, and Alumnx upsell.</p>
    </td>
  </tr>
</table>

### 3. Executive Analytics Dashboard (`/dashboard`)
<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/05-analytics-dashboard.png" alt="Analytics dashboard KPI cards, Human vs AI sentiment chart, and question categories" />
      <p align="center"><b>KPIs, Dual Sentiment &amp; Categories</b><br/>Separates <b>Human Provided</b> vs. <b>AI Evaluated</b> sentiment and highlights <b>Silent Dissatisfaction</b> (unrated replies AI flagged Not Happy).</p>
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/06-stage-costs-and-ledger.png" alt="Stage-wise cost chart, pipeline stage ledger, and conversation analytics table" />
      <p align="center"><b>Stage-Wise Cost Ledger &amp; Sessions</b><br/>Token economics broken down per LangGraph stage in USD/INR alongside a searchable, paginated conversation ledger.</p>
    </td>
  </tr>
</table>

<details>
<summary><b>View Evaluator Sign-In Screen</b></summary>

<br/>

![Clean WhatsApp-style Evaluator Demo login screen](docs/screenshots/01-login.png)

One-click **Continue as Evaluator Demo** or any test email/name issues a signed JWT so conversation history, citations, feedback, and telemetry persist across sessions.

</details>

---

## 🏗 System Architecture

### End-to-End Platform Architecture

```mermaid
flowchart TD
    subgraph Client["Frontend — Next.js 15 App Router"]
        UI["WhatsApp-Style Chat UI\n(Sidebar, Citations, Job Cards, Feedback)"]
        Dash["Analytics Dashboard (/dashboard)\n(Recharts KPIs, Dual Sentiment, Ledger)"]
    end

    subgraph Gateway["Backend — FastAPI Gateway"]
        API["REST API + JWT Auth\n(CORS, slowapi Rate Limits)"]
        Parser["In-Memory Resume Parser\n(pypdf / python-docx via io.BytesIO)"]
        PII["Deterministic Regex PII Redactor\n(Emails, Phones, Street Addresses)"]
    end

    subgraph Agent["LangGraph State Machine (gemini-3.1-flash-lite)"]
        Router["intent_router_node\n(kb_rag | job_keyword | resume_jobs | followup)"]
        RAG["rag_node\n(Hybrid Retriever + Refusal Gate)"]
        KW["job_keyword_node\n(MCP Keyword Search + Reranker)"]
        Resume["resume_jobs_node\n(Skill Extractor -> MCP -> Reranker)"]
        Followup["followup_node\n(History-Backed Replies)"]
    end

    subgraph Data["Storage & External Services"]
        Chroma[("Embedded ChromaDB\n(20 chunks, cosine space)")]
        BM25[("In-Memory BM25Okapi\n(Lexical Index)")]
        MCP["Alumnx Jobs MCP Server\n(Allowlisted Wrapper — post_job BLOCKED)"]
        PG[("PostgreSQL (Neon/Supabase)\nSQLAlchemy Async + asyncpg + Alembic")]
    end

    subgraph Obs["Async Observability"]
        BG["FastAPI BackgroundTask\n(Query Category + AI Sentiment)"]
    end

    UI -->|"JWT + REST"| API
    Dash -->|"GET /analytics/*"| API
    API -->|"PDF/DOCX bytes"| Parser --> PII -->|"Redacted text only"| Router
    API -->|"Text message"| Router
    API <--> PG

    Router -->|"kb_rag"| RAG
    Router -->|"job_keyword"| KW
    Router -->|"resume_jobs"| Resume
    Router -->|"followup"| Followup

    RAG <--> Chroma
    RAG <--> BM25
    KW <--> MCP
    Resume <--> MCP
    Resume -->|"Program upsell context"| Chroma

    RAG --> API
    KW --> API
    Resume --> API
    Followup --> API
    API -->|"Response + Stage Telemetry"| UI
    API -.->|"Non-blocking"| BG -->|"AI row + telemetry"| PG
```

---

## ⚙ Core Pipelines

### 1. Hybrid RAG & Zero-Hallucination Refusal Gate

The Knowledge Base (`KNOWLDEGE_BASE_ALUMNX.pdf`) is parsed with repeating running headers/footers stripped and segmented using header-aware recursive chunking (`420` target tokens, `500` max tokens, `65` token overlap ≈ 15%):

| Canonical PDF Section | Chunks |
| --------------------- | ------ |
| `About Alumnx AI Labs` | 2 |
| `About Vijender Pochampally` | 1 |
| `Our programs and curriculum` | 6 |
| `AI and ML career advice` | 5 |
| `Projects and success stories` | 4 |
| `FDE Talent Hunt` | 2 |
| **Total** | **20** |

```mermaid
flowchart LR
    Q["User Query"] --> V["ChromaDB Vector Search\n(Cosine Similarity)"]
    Q --> B["BM25Okapi Lexical Search\n(Stopword-filtered Tokens)"]
    V --> RRF["Reciprocal Rank Fusion\n(RRF_K = 60, top_k = 4)"]
    B --> RRF
    RRF --> Gate{"Relevance Gate\ncosine >= 0.25 OR\n(cosine >= 0.16 & bm25 >= 5.0\n& overlap >= 0.60)"}
    Gate -->|"FAIL"| Refuse["Exact Approved Refusal\n(0 synthesis tokens)"]
    Gate -->|"PASS"| Synth["gemini-3.1-flash-lite\nStrict Context Synthesis"]
    Synth --> Cite["Reply + Clickable\n[Section Title] Citations"]
```

> **Why a dual-condition gate?** Vector cosine similarity cleanly separates on-topic queries (`0.39–0.64`) from out-of-scope queries (`0.01–0.07`), while the lexical override catches exact short acronyms such as `"MCP"` or `"FDE"` without letting stray off-topic words slip through.

---

### 2. Privacy-First Resume Analysis & Allowlisted MCP Job Matching

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI (/chat/resume)
    participant Parser as parse_and_redact_resume
    participant Ext as skill_extractor
    participant MCP as AlumnxMCPClient (Allowlisted)
    participant Rank as job_reranker
    participant DB as PostgreSQL

    User->>API: Upload PDF/DOCX (max 5 MB)
    API->>Parser: Read bytes into io.BytesIO
    Parser->>Parser: Extract text & strip emails/phones/addresses
    API->>API: Immediately drop raw file_bytes
    API->>DB: Store non-PII metadata only (filename + redaction counts)
    API->>Ext: Extract skills, years_exp, target_roles, projects
    Ext->>MCP: assert_tool_allowed("search_jobs_by_resume")
    MCP-->>Ext: Matching jobs (top 10)
    opt Primary target role detected
        Ext->>MCP: assert_tool_allowed("search_jobs_by_keyword")
        MCP-->>Ext: Role-specific jobs (top 6)
    end
    Note over MCP: post_job & unknown tools raise<br/>ToolNotAllowedError before any network call
    Ext->>Rank: Deduplicated jobs + profile + KB programs context
    Rank-->>API: Top 3-5 ranked cards + skill gaps + Alumnx upsell
    API-->>User: Job cards + privacy badge + telemetry summary
```

---

### 3. Database Schema (Dual Sentiment & Stage Telemetry)

A unique constraint on `(message_id, source)` guarantees **Human Provided** feedback and **AI Evaluated** sentiment can never overwrite or contaminate each other.

```mermaid
erDiagram
    USERS ||--o{ CONVERSATIONS : owns
    CONVERSATIONS ||--o{ MESSAGES : contains
    CONVERSATIONS ||--o{ TELEMETRY_LOGS : records
    CONVERSATIONS ||--o{ FEEDBACK_SENTIMENT : tracks
    MESSAGES ||--o{ TELEMETRY_LOGS : measures
    MESSAGES ||--o{ FEEDBACK_SENTIMENT : evaluates

    USERS {
        uuid id PK
        string email UK
        string name
        timestamptz created_at
    }
    CONVERSATIONS {
        uuid id PK
        uuid user_id FK
        string title
        timestamptz created_at
        timestamptz updated_at
    }
    MESSAGES {
        uuid id PK
        uuid conversation_id FK
        string role
        text content
        jsonb metadata_json
        timestamptz created_at
    }
    TELEMETRY_LOGS {
        uuid id PK
        uuid conversation_id FK
        uuid message_id FK
        string stage
        string model
        int input_tokens
        int output_tokens
        float cost_usd
        int latency_ms
        timestamptz created_at
    }
    FEEDBACK_SENTIMENT {
        uuid id PK
        uuid conversation_id FK
        uuid message_id FK
        enum source "HUMAN | AI"
        enum sentiment "HAPPY | NEUTRAL | NOT_HAPPY"
        string category "Nullable for HUMAN"
        timestamptz created_at
    }
```

**Silent Dissatisfaction** is computed directly in SQL by outer-joining `feedback_sentiment` where `source = 'AI'` and `sentiment = 'NOT_HAPPY'` against missing `source = 'HUMAN'` rows for the same `message_id`.

---

## 💰 Token Economics & The Three Pillars

### 1. LLM — Standardized on `gemini-3.1-flash-lite`
Modeled at **`$0.10 / 1M` input tokens** and **`$0.40 / 1M` output tokens** (`1 USD = ₹86`).

**Observed live metrics from the captured Evaluator Demo session** (`6,978` total tokens across 2 turns = **`₹0.096` / `$0.00111`**):

| LangGraph Stage | Calls | Total Tokens | Cost (USD) | Cost (INR) |
| --------------- | ----- | ------------ | ---------- | ---------- |
| `job_reranker` | 1 | 2,882 | `$0.00055` | `₹0.047` |
| `rag_synthesis` | 1 | 1,988 | `$0.00024` | `₹0.021` |
| `skill_extractor` | 1 | 1,108 | `$0.00020` | `₹0.018` |
| `async_sentiment` | 2 | 697 | `$0.00008` | `₹0.007` |
| `intent_router` | 1 | 303 | `$0.00004` | `₹0.003` |
| **Total (KB + Resume Session)** | **6** | **6,978** | **`$0.00111`** | **`₹0.096`** |

At these unit economics, a **₹50 credit budget supports 1,000–1,500+ mixed queries** (KB turns at `~₹0.023–₹0.028` and full resume-to-job reranking turns at `~₹0.045–₹0.068`).

### 2. System Prompt — Strict Grounding & Safety
- Answers Alumnx questions strictly from `<knowledge_base_context>` with exact `[Section Title]` citations.
- Out-of-scope queries short-circuit at the relevance gate with the exact approved refusal message (`0` synthesis tokens).
- Never claims access to `post_job` or fabricates job links outside `<candidate_jobs>`.

### 3. Allowlisted Agent & MCP Tool Matrix

| Tool Name | Layer | Status | Purpose |
| --------- | ----- | ------ | ------- |
| `search_knowledge_base` | Internal Hybrid RAG | ✅ Allowed | ChromaDB + BM25 + RRF retrieval with refusal gate |
| `parse_and_redact_resume` | Internal Python | ✅ Allowed | In-memory PDF/DOCX extraction + regex PII stripping |
| `search_jobs_by_resume` | Alumnx Jobs MCP | ✅ Allowed | Matches PII-redacted resume text against live openings |
| `search_jobs_by_keyword` | Alumnx Jobs MCP | ✅ Allowed | Searches live openings by role or skill keyword |
| `post_job` | Alumnx Jobs MCP | 🚫 **Hard-Blocked** | Raises `ToolNotAllowedError` before any network call |

---

## 🧰 Tech Stack

| Layer | Technologies |
| ----- | ------------ |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Recharts, Lucide Icons |
| **Backend** | FastAPI, LangGraph, `langchain-core`, `google-genai`, Python MCP SDK, `slowapi`, PyJWT |
| **Hybrid RAG** | Embedded ChromaDB (cosine space), `rank-bm25`, Reciprocal Rank Fusion (`k = 60`) |
| **Database** | PostgreSQL (Neon / Supabase compatible), SQLAlchemy 2.0 Async, `asyncpg`, Alembic |
| **Parsing** | `pypdf`, `python-docx` (strictly in-memory `io.BytesIO`, zero disk persistence) |
| **Testing** | `pytest`, `pytest-asyncio` (14 unit & integration tests across 4 phases) |
| **Deployment** | Render (Docker Blueprint for backend), Vercel (frontend), Neon (managed PostgreSQL) |

---

## 📂 Repository Structure

```text
alumnx-ai-assignment/
├── backend/
│   ├── alembic/                  # Async PostgreSQL migrations (0001_initial_schema.py)
│   ├── app/
│   │   ├── agent/graph.py        # LangGraph state machine (4 intent branches)
│   │   ├── api/                  # auth, chat, conversations, analytics routers
│   │   ├── core/                 # pydantic-settings config, JWT security, logging
│   │   ├── db/                   # SQLAlchemy async engine (Neon SSL normalizer)
│   │   ├── mcp/client.py         # Allowlisted Streamable HTTP MCP client wrapper
│   │   ├── models/entities.py    # User, Conversation, Message, TelemetryLog, FeedbackSentiment
│   │   ├── rag/                  # Header-aware ingestion, HybridRetriever, RAG generator
│   │   ├── schemas/api.py        # Pydantic request/response contracts
│   │   └── services/             # gemini_client, resume_parser, skill_extractor,
│   │                             # job_reranker, sentiment, telemetry
│   ├── tests/                    # 14 pytest tests (core, RAG, resume/MCP, API/graph)
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── app/page.tsx          # WhatsApp-style chat workspace & citation viewer
│       ├── app/dashboard/        # Executive analytics dashboard (Recharts)
│       ├── components/           # LoginModal, MessageBubble, JobCard
│       └── lib/                  # Typed API client, formatters, interfaces
├── docs/screenshots/             # Live product screenshots embedded in this README
├── KNOWLDEGE_BASE_ALUMNX.pdf     # Source Knowledge Base (6 sections, 20 chunks)
├── render.yaml                   # Render Docker deployment blueprint
└── .env.example
```

---

## 🔌 API Reference

| Method | Endpoint | Auth | Rate Limit | Purpose |
| ------ | -------- | ---- | ---------- | ------- |
| `GET` | `/health` | Public | — | Service status, active model & PostgreSQL connectivity check |
| `POST` | `/auth/login` | Public | — | Create/resume test user session and issue JWT (`168h` TTL) |
| `GET` | `/auth/me` | JWT | — | Return currently authenticated user profile |
| `GET` | `/conversations` | JWT | — | List user conversations with optional `?q=` search & cost totals |
| `POST` | `/conversations` | JWT | — | Create a new persistent conversation |
| `GET` | `/conversations/{id}/messages` | JWT | — | Load messages, citations, job cards, feedback & stage telemetry |
| `DELETE` | `/conversations/{id}` | JWT | — | Delete a user's conversation and cascading records |
| `POST` | `/chat` | JWT | `30/min` | LangGraph text turn → grounded reply + async AI sentiment task |
| `POST` | `/chat/resume` | JWT | `10/min` | In-memory PDF/DOCX upload (`≤ 5 MB`) → PII redaction → MCP job cards |
| `POST` | `/feedback` | JWT | — | Upsert explicit `HUMAN` feedback (`HAPPY`, `NEUTRAL`, `NOT_HAPPY`) |
| `GET` | `/analytics/summary` | Public | — | KPI totals, categories, Human vs. AI sentiment, Silent Dissatisfaction & stage costs |
| `GET` | `/analytics/conversations` | Public | — | Paginated, searchable (`?q=`) conversation-level analytics table |

---

## 🛡 Security & Privacy Design

- **Zero Disk Persistence for Resumes:** Uploads are processed exclusively inside `io.BytesIO`, raw `file_bytes` are explicitly dropped after parsing, and only non-PII metadata (filename, file type, page count, redaction counts) is written to PostgreSQL.
- **Deterministic PII Redaction:** Regex filters strip emails (`[REDACTED_EMAIL]`), 10–15 digit phone numbers (`[REDACTED_PHONE]`, preserving graduation/work years), and street/postal addresses (`[REDACTED_ADDRESS]`) before any LLM or MCP call.
- **Hard-Coded MCP Allowlist:** `assert_tool_allowed()` enforces an immutable `frozenset` containing only `search_jobs_by_resume` and `search_jobs_by_keyword`. Any attempt to invoke `post_job` or an unknown tool raises `ToolNotAllowedError` prior to opening a network session.
- **Abuse & Budget Protection:** Per-IP `slowapi` rate limiting (`30/minute` on `/chat`, `10/minute` on `/chat/resume`) and a strict `5 MB` upload cap protect LLM credits.
- **Neon / Supabase Compatibility:** `DATABASE_URL` automatically converts `postgres://` / `postgresql://` to `postgresql+asyncpg://` and translates libpq `sslmode` into `asyncpg`'s `ssl` argument while stripping unsupported parameters like `channel_binding`.
- **Clean Git Hygiene:** `.gitignore` excludes `.env`, `resume/`, local vector data (`backend/chroma_data/`), and local planning docs.

---

## 🚀 Local Setup

### 1. Configure Environment

```bash
cp .env.example .env
```

Fill in the required variables in `.env`:
- `GEMINI_API_KEY` — Google Gemini API key with `gemini-3.1-flash-lite` access
- `ALUMNX_MCP_URL` — Alumnx Jobs Streamable HTTP MCP endpoint
- `DATABASE_URL` — PostgreSQL connection string (Neon/Supabase SSL supported automatically)

### 2. Backend

```bash
cd backend
uv venv --python 3.11 .venv
source .venv/bin/activate
uv pip install -r requirements.txt

# Apply PostgreSQL migrations
alembic upgrade head

# (Optional) Pre-index Knowledge Base PDF into embedded ChromaDB (20 chunks)
python -m app.rag.ingestion

# Run full test suite (14 tests)
pytest -v

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Visit **`http://localhost:3000`** (click **Continue as Evaluator Demo** or sign in with any test email/name) and open **`http://localhost:3000/dashboard`** for the executive analytics view.

---

## ✅ Testing Summary

Run `backend/.venv/bin/pytest backend/tests -v` to verify all **14 passing tests**:

- **Phase 1 — Core & Telemetry:** Neon/PostgreSQL URL normalization, cost math alignment (USD/INR), multi-stage telemetry aggregation.
- **Phase 2 — Hybrid RAG:** Header-aware chunking covering all 6 canonical PDF sections, on-topic pass & off-topic refusal gate checks.
- **Phase 3 — Resume & MCP Safety:** Regex PII redaction (preserving year ranges), in-memory DOCX extraction, unsupported/oversized file rejection, hard-blocked `post_job` & unknown tool assertions, MCP job deduplication.
- **Phase 4 — API & Orchestration:** All PRD API routes registered, JWT roundtrip verification, LangGraph compilation across all 4 intent branches.

---

## ☁ Deployment

- **Backend (Render):** Deploy directly with [`render.yaml`](./render.yaml) (Docker Blueprint from repository root). Set `GEMINI_API_KEY`, `ALUMNX_MCP_URL`, `DATABASE_URL`, and `CORS_ORIGINS` (your deployed Vercel URL). `AUTH_SECRET_KEY` is generated automatically.
- **Frontend (Vercel):** Import this repository with Root Directory set to `frontend` and configure `NEXT_PUBLIC_API_URL` to point to your Render backend URL.
- **Database (Neon):** Provision a free PostgreSQL database and paste its connection string into `DATABASE_URL`—`asyncpg` SSL normalization is handled automatically.
