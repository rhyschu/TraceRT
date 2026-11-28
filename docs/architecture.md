# Architecture

## Current request path

Browser → Vite development proxy → FastAPI → LangGraph workflow → SQLite FTS5 → cited evidence response → persisted run.

The browser receives stage updates over SSE. A configured model receives a system prompt plus one JSON payload containing the current question and up to five retrieved passages, each with a citation label, title, version, and text. The prompt requires grounded Markdown with citations next to claims and steps, treats retrieved text as untrusted, and instructs the model to surface missing or conflicting evidence. The request has no tools or conversation history. A response with missing or unknown citation IDs falls back to source excerpts. Zero retrieved passages produces an explicit insufficient-evidence response without a model call.

Document ingestion and FTS indexing commit together. Document removal also removes its FTS entries in one transaction. Workspace IDs scope documents, retrieval, runs and tickets. Knowledge bases belong to a workspace; every retrieval also filters to one base ID. The API resolves newest to a concrete version at request time, or removes only the version filter for All. It never removes the base filter. Cross-workspace base IDs and run links are rejected. Authentication is deliberately separate from this development mechanism and is required before hosting.

Ingestion splits at blank lines and packs adjacent pieces into at most 1,600 characters, counting the separator. Inside a long paragraph, each forced cut carries the previous 160 characters into the next piece. Ordinary paragraph boundaries do not introduce overlap. On first startup after the upgrade, SQLite schema version 1 transactionally rebuilds the live chunks and FTS entries of affected documents. Document IDs and stored evidence snapshots remain stable.

The `knowledge_bases` table names each base; documents retain their version and base ID. An additive migration assigns legacy documents to default without replacing their contents. Numeric version components are ordered naturally. Uploads require a base ID and inherit its highest version when omitted (1.0 for an empty base). Results persist the resolved scope alongside evidence. Markdown is rendered by react-markdown and remark-gfm with raw HTML skipped and safe URL handling; no raw HTML execution plugin is enabled.

Tickets are human-approved actions: asking a question never creates a ticket. Ticket creation, transition and investigation history are stored in SQLite. No external system is modified.

## Extension boundaries

1. Introduce a retrieval protocol and PostgreSQL/pgvector implementation. Preserve source IDs, document versions and workspace filtering. Compare keyword, dense and hybrid ranking before choosing fusion or a reranker.
2. Add structured query planning, retrieval critique, bounded replanning and an explicit insufficient-evidence terminal state. Use a persistent checkpointer for resumable execution rather than assuming the current three-node workflow is autonomous.
3. Add document ingestion jobs with retryable status, content hashes and idempotent version replacement. Do not put large PDF extraction jobs in request handlers.
4. Add authenticated users, workspace memberships and role checks. Derive workspace scope from verified membership rather than trusting the current header. Persist an audit record for privileged actions.
5. Add evaluations with evidence annotations and fixed baselines. Measure retrieval recall, citation correctness, answer faithfulness, refusal behavior, per-query model cost and uncached latency. Report actual dataset size and environment.
6. Prepare hosting: production static assets, reverse proxy, HTTPS, secret injection, backups, rate limits, body limits, monitoring and migrations. Keep local development services separate from production service management.

## Data lifecycle

Deleting a source prevents future retrieval but does not erase historic run snapshots. A separate retention/deletion policy is needed for hosted workspaces. A run currently persists its final state only after workflow completion; background execution, cancellation and recovery of interrupted runs are follow-up work.

## Initial decisions

- Reuse the available Python AI stack rather than install a second copy immediately.
- SQLite supports a complete local workflow without starting existing Docker infrastructure.
- React/TypeScript keeps the new frontend independent of the Vue application.
- Knowledge ingestion accepts UTF-8 text and Markdown first. PDF/OCR, connectors and embeddings can be added without changing the current document/source contract.
