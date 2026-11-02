# TraceRT

An evidence-first technical support workspace. RT stands for Roundtable: questions, sources and human decisions meet in one place.

## Local development

Requirements: Node.js 20.19+ or 22.12+, Python 3.11+. No Docker service or model credential is required for the first release.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm install
cd ..
.\scripts\dev.ps1 start
```

The Windows launcher also recognizes the existing sibling `Discovify/.venv` when a project-local Python environment is absent. It does not alter that environment. The frontend uses its own dependency directory and lockfile.

Open http://127.0.0.1:5178. API documentation: http://127.0.0.1:8018/docs.

```powershell
.\scripts\dev.ps1 status
.\scripts\dev.ps1 stop
```

The launcher starts both services without terminal windows. Logs, the local database and process records live in the ignored `data/` directory. Development servers bind to loopback only.

## What works

- Import Markdown/plain text, split it into passages, and search a persistent SQLite FTS5 index.
- Organize documents by knowledge base and numeric version. Each question searches exactly one base, with its newest version selected by default; optionally search All versions within that base.
- Follow a LangGraph plan/retrieve/respond workflow through live server-sent events.
- Render answers as Markdown (headings, lists, tables and code blocks), with raw HTML disabled. Return evidence excerpts without a model, or use a configured model with citation-ID validation and evidence fallback.
- Explicitly escalate an answer into a ticket and move it through open, in-progress and resolved states.
- Revisit persisted execution runs, evidence and timings after restarting the service.
- Delete documents and their search entries atomically; historical runs retain their original evidence.

Example runbooks are seeded into an empty local workspace on startup. They are demonstration content, not records of real incidents. Test with “How do I troubleshoot a Redis connection timeout?”

## Knowledge bases and versions

Ask has separate **Base** and **Version** selectors. Base has no All option: queries never combine different bases. Version defaults to `1.0 (newest)` or the highest version available in the selected base. Choose an older version such as `0.65`, or **All** to search every version of that one base. New versions use numeric components (`1.10` sorts after `1.9`, not as a decimal). Changing the selected base resets the version to newest and clears the prior answer.

Knowledge lists documents for the selected base, with separate Base and Version labels. When uploading, explicitly choose a base, or create one in the upload dialog. Version is optional: an empty version joins that base's newest version; a base with no documents starts at `1.0`. Enter a different numeric version to create it. Version labels group independent files; a new version does not automatically inherit the old version's documents.

Existing databases migrate their documents to **General**, preserving their original content and versions. Completed runs record their resolved base and version so history remains interpretable. Deleting documents removes future retrieval entries but retains prior run snapshots. An empty General workspace receives the bundled sample runbooks on startup.

## Configure a model API key

DeepSeek is configured through its OpenAI-compatible chat endpoint. See the [provider documentation](https://api-docs.deepseek.com/) for available models. The locally verified configuration uses `deepseek-chat`:

```powershell
Copy-Item .env.example .env.local
```

Edit `.env.local` locally, replacing the placeholder with your own key:

```dotenv
MODEL_PROVIDER=deepseek
DEEPSEEK_API_KEY=your-deepseek-key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-5.4-mini
```

To use OpenAI, set `MODEL_PROVIDER=openai`, fill `OPENAI_API_KEY`, and choose an enabled Chat Completions model in `OPENAI_MODEL`. Both credential sets can coexist; changing provider does not replace the other provider's key. A missing OpenAI key never sends a DeepSeek key to OpenAI. Legacy `TRACERT_MODEL_API_KEY`, `TRACERT_MODEL_BASE_URL`, and `TRACERT_MODEL_NAME` remain DeepSeek-only fallbacks. See the [OpenAI API reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) for model-specific capabilities. The OpenAI adapter is verified with a mock transport; live usage needs your own OpenAI key. Restart after editing:

```powershell
.\scripts\dev.ps1 stop
.\scripts\dev.ps1 start
```

The Windows launcher loads `.env.local` into the backend process. If running Uvicorn directly, export these environment variables yourself. Check `http://127.0.0.1:8018/api/health`: `model_configured: true` means a key and model name are present, not that credentials were verified. A successful answer marked **AI-assisted** confirms an actual model response. Provider errors/timeouts or invalid citation IDs produce a **Source excerpts** fallback.

`.env.local` and the entire `data/` directory are ignored by Git. Never put keys in frontend code or `VITE_*` variables, upload them to GitHub, or paste them into documents. Requests go browser → backend → model provider. Only the question and evidence retrieved from the selected base/version are sent to that provider. Leave the key empty for evidence-only mode; tests and retrieval evaluation do not require credentials.

Citation-ID validation checks that references belong to the supplied evidence. It does not prove factual faithfulness; that needs evaluation and human review.

## Structure

```text
backend/app/main.py       HTTP contracts and request validation
backend/app/store.py      Document, search, run and ticket persistence
backend/app/agent.py      LangGraph workflow and model adapter
backend/tests/           API-level regression tests
evals/                   Fixed source-retrieval development evaluation
frontend/src/            React workspace, knowledge, tickets and activity
samples/                 Example knowledge documents
docs/architecture.md     Boundaries and next implementation stages
scripts/dev.ps1          Windows development service lifecycle
```

## Validation

```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest tests -q
cd ..
cd frontend
npm run build
```

When using the existing Discovify environment, run `..\..\Discovify\.venv\Scripts\python.exe -m pytest tests -q` from `backend` instead. Tests use temporary databases and do not invoke paid models.

Backend tests cover base/workspace isolation, newest and All version selection, optional upload version, input validation, migration, deletion, history, explicit ticket actions, model failure fallback, and SSE events. Run `evals/evaluate_retrieval.py` with the backend environment from the project root to reproduce the source-ranking development evaluation. The frontend production build runs TypeScript checks before bundling.

## Release scope

This is a local functional foundation, not an internet-ready hosted service. The default workspace header is development scoping, not authentication or authorization. It must not be exposed publicly before authenticated workspace membership, upload limits at the HTTP gateway, rate limits and a production deployment configuration are implemented.

The initial retrieval method is BM25 full-text search. A [small source-retrieval development evaluation](evals/README.md) records 29/30 labeled sources ranked first across 10 runbooks. It measures source ranking, not answer quality. Dense embeddings, hybrid fusion, reranking, autonomous retrieval/replanning and an independent answer-quality benchmark remain follow-up work. There is no claim of production traffic.

## Private configuration and commits

The API key file is `.env.local` at the project root. It is ignored by Git and never staged. `.env.example` has the same provider fields with empty API keys and is the only key-configuration template published. Credentials remain in place during commits; there is no deletion/restoration window. Both TraceRT and Discovify use this same file structure and provider variable names.
