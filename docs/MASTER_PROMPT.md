# FinPilot AI — Antigravity Master Prompt & Architecture Specification

## MANDATORY AI PROVIDER CONFIGURATION – GOOGLE GEMINI API

Google Gemini API must be the primary AI provider for FinPilot AI.
All AI-powered features must use the centralized Gemini integration layer (`finpilot.ai.client.GeminiService`).

### 1. Gemini Integration
- Uses the official Google Gen AI SDK for Python (`google-genai` >= 3.8.0) via the Interactions API (`client.interactions.create`).
- Centralized `GeminiService` handles:
  - API authentication (`GEMINI_API_KEY` for Google AI Studio, or ADC/IAM when `AI_PROVIDER_MODE=vertex_ai`)
  - Model selection by task complexity
  - Request management & context minimization
  - Structured JSON outputs (`response_format` + Pydantic validation)
  - Function calling with strict schema validation and authorization checks
  - Token usage tracking (global and per-agent)
  - Error handling, timeouts, exponential backoff retries, rate-limit handling, and cost monitoring
- Environment variables:
  - `GEMINI_API_KEY`
  - `GEMINI_MODEL`
  - `GEMINI_FALLBACK_MODEL`
  - `GEMINI_REASONING_MODEL`
  - `GEMINI_FAST_MODEL`
  - `GEMINI_DOCUMENT_MODEL`
  - `GEMINI_SUMMARIZATION_MODEL`
- Never hardcode API keys or model names in source code, never expose credentials in frontend JavaScript, and never commit `.env` or keys to version control.

### 2. Financial Calculation Rules
- Gemini is **never** the source of truth for financial calculations.
- Deterministic Python and validated SQL/ORM queries (`finpilot.tools.financial_engine`) compute:
  - Totals, tax calculations, P&L, balance sheet, financial ratios, reconciliation, cash flow, duplicate invoice detection, and forecast metrics.
- Gemini interprets and explains the deterministic results.

### 3. Google Technology Stack & Evolution Path
- **Primary AI:** Google Gemini API (`google-genai` SDK) -> seamless switch to Vertex AI (`AI_PROVIDER_MODE=vertex_ai`) without rewriting agents.
- **Agent Orchestration:** FinPilot Specialist Agent framework + Google ADK bridge (`to_adk_agent()`).
- **Backend:** Python + FastAPI.
- **Database:** PostgreSQL / Cloud SQL (SQLite fallback for local development).
- **Analytics / Storage / Document Processing / Hosting:** BigQuery, Google Cloud Storage, Gemini Document Intelligence + optional Document AI, Cloud Run.
