# Smiley — Free-First AI Architecture

Smiley is built with a **free-first, provider-agnostic AI architecture** so it requires zero recurring AI spend and no paid billing setup.

## 1. Provider Abstraction (`backend/app/ai/`)

All AI features call the abstract `AIProvider` interface (`app/ai/base.py`), never a vendor SDK directly:

- `UnconfiguredProvider` (`AI_PROVIDER=none`, default): Explicitly reports `configured=False` and raises `AIProviderNotConfiguredError` on generation. Never pretends to be operational.
- `GeminiFreeProvider` (`AI_PROVIDER=gemini`): Uses the official Google Gemini REST API (`generateContent`) with a server-side `GEMINI_API_KEY`. Defaults to `gemini-2.5-flash`.
- `OllamaProvider` (`AI_PROVIDER=ollama`): Optional 100% local inference via Ollama (`http://localhost:11434/api/chat`), with zero cloud cost and full local data privacy.
- Future providers (OpenAI, Claude, etc.) can be added as new classes implementing `AIProvider` and registered in `app/ai/factory.py` without changing any application logic.

## 2. How to Connect Google Gemini Free Tier (When Ready)

1. Sign in to [Google AI Studio](https://aistudio.google.com/apikey) with a Google account (no billing card required for the Free Tier).
2. Create an API key.
3. Add the following to `backend/.env` (**never** commit `.env` or expose keys in `frontend/`):
   ```env
   AI_PROVIDER=gemini
   GEMINI_API_KEY=your-gemini-free-tier-key
   GEMINI_MODEL=gemini-2.5-flash
   ```
4. Restart the backend and verify via `GET /api/v1/ai/status` (authenticated; makes **zero** external API calls).

## 3. How to Use Ollama Locally (Optional)

1. Install Ollama from [ollama.com](https://ollama.com) and pull a model (e.g. `ollama pull llama3.2`).
2. Set in `backend/.env`:
   ```env
   AI_PROVIDER=ollama
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=llama3.2
   ```

## 4. Memory, RAG, Tool Calling & Privacy

- **Persistent Memory & RAG (`app/ai/memory.py`):** Defines `MemoryRecord` and `MemoryRetriever` for Supabase-backed retrieval in M2 (no model training or fine-tuning).
- **Privacy Safeguards:** `sanitize_for_external_provider()` redacts email addresses and phone numbers before sending context to external cloud providers. Sensitive Gmail/client records are never sent without explicit safeguards.
- **Controlled Tool Calling:** Tools are declared via `AIToolDefinition` and executed only through authenticated, approval-gated backend services.
- **Token Usage Tracking (`app/ai/usage.py`):** Captures `prompt_tokens`, `completion_tokens`, and `total_tokens` per provider, model, and feature.
