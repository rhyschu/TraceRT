# TraceRT

An evidence-first technical support workspace. RT stands for Roundtable: questions, sources and human decisions meet in one place.

## Local development

Requirements: Node.js 20.19+ or 22.12+, Python 3.11+. A model credential is optional; without one, answers return relevant source excerpts.

```ps
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm install
cd ..
.\scripts\dev.ps1 start
```

Open http://127.0.0.1:5178. API documentation: http://127.0.0.1:8018/docs.

```ps
.\scripts\dev.ps1 status
.\scripts\dev.ps1 stop
```

The launcher starts both services without terminal windows. Logs, the local database and process records live in the ignored `data/` directory. Development servers bind to loopback only.

## Features

- Import Markdown/plain text and search a persistent SQLite FTS5 index. Short paragraphs can share a passage. Paragraphs that exceed 1,600 characters are split with 160 characters of overlap at each forced cut.
- Organize documents by knowledge base and numeric version. Each question searches exactly one base, with its newest version selected by default; optionally search All versions within that base.
- Follow a LangGraph plan/retrieve/respond workflow through live server-sent events.
- Read rendered Markdown answers with source citations, evidence excerpts and execution history. Raw HTML is disabled.
- Escalate an answer into a ticket and move it through open, in-progress and resolved states.
- Revisit persisted runs, evidence and timings after restarting the service.
- Delete documents and their search entries atomically; historical runs retain their original evidence.

Example runbooks are seeded into an empty local workspace on startup. These are demonstration content, such as a guide to Redis connection timeouts.

## Knowledge bases and versions

The initial knowledge base is **default**. Existing installations rename the original General base while retaining its ID, documents and versions.

Ask has separate **Base** and **Version** selectors. Base has no All option: queries never combine different bases. Version defaults to `1.0 (newest)` or the highest available version. Choose an older version such as `0.65`, or **All** to search every version of the selected base. Numeric components determine order: `1.10` follows `1.9`. Changing the base selects its newest version and clears the prior answer.

Knowledge lists documents with separate Base and Version labels. Uploads require a base, which can also be created in the upload dialog. Version is optional: leaving it empty uses that base's newest version, or `1.0` for an empty base. Enter another numeric version to create it. Each version groups independent files; it does not inherit documents from earlier versions.

Completed runs retain their resolved base, version and evidence. Deleting a document removes it from future retrieval without changing historical run snapshots.

## Model configuration

OpenAI is the default provider. For a new installation:

```ps
Copy-Item .env.example .env.local
```

Keep an existing configured `.env.local`. Edit the file locally:

```dotenv
MODEL_PROVIDER=openai
OPENAI_API_KEY=your-openai-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-5.4-mini
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

Choose a Chat Completions model available to your account in `OPENAI_MODEL`. To use DeepSeek instead, set `MODEL_PROVIDER=deepseek` and fill `DEEPSEEK_API_KEY`. Both credential sets can coexist; only the selected provider's key is used. Legacy `TRACERT_MODEL_API_KEY`, `TRACERT_MODEL_BASE_URL` and `TRACERT_MODEL_NAME` are DeepSeek-only fallbacks.

Restart after editing:

```ps
.\scripts\dev.ps1 stop
.\scripts\dev.ps1 start
```

The Windows launcher loads `.env.local` into the backend process. When running Uvicorn directly, export the variables yourself. `/api/health` exposes the selected provider, model and whether configuration is present; it never exposes keys. Answers marked **AI-assisted** use a model response. Timeouts, provider errors, or missing or invalid citation IDs fall back to **Source excerpts**.

Requests flow from browser to backend to provider. The model receives a system prompt and a JSON payload with the current question and retrieved passages from the selected base/version. The prompt requires citations next to claims and steps, treats retrieved text as untrusted, and asks the model to disclose missing or conflicting evidence. The backend checks citation IDs. Verifying that a passage supports a particular claim still requires review.

## Structure

```text
backend/app/main.py       HTTP contracts and request validation
backend/app/store.py      Document, search, run and ticket persistence
backend/app/agent.py      LangGraph workflow and model adapter
backend/app/model_config.py  Provider selection and credentials
frontend/src/            React workspace, knowledge, tickets and activity
samples/                 Example knowledge documents
docs/architecture.md     Architecture and implementation boundaries
scripts/dev.ps1          Windows development service lifecycle
```

## Deployment scope

The current release is a local workspace. The workspace header scopes data but does not authenticate users. Public hosting requires authenticated workspace membership, gateway upload limits, rate limits and a production deployment configuration.

Retrieval uses BM25 full-text search. Dense embeddings, hybrid fusion, reranking and autonomous retrieval/replanning are future extensions.

## Private configuration

Root `.env.local` stores real keys and is ignored by Git. Only the blank `.env.example` template is published. Keys remain in the local file during commits; no temporary deletion or restoration is required. Keep credentials out of frontend code and `VITE_*` variables. The entire `data/` directory is also ignored.
