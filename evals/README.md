# Source retrieval evaluation

Run from the project root with the backend environment:

```powershell
..\Discovify\.venv\Scripts\python.exe evals\evaluate_retrieval.py
```

The fixture contains 30 manually authored queries with one labeled relevant source per query. The corpus contains the three bundled sample runbooks and seven additional evaluation-only runbooks. The script uses the real SQLite FTS5/BM25 retrieval implementation in a temporary database and records the top three source documents. No provider calls, persistent user-data changes, or production traffic are involved.

The current run ranked the labeled document first for **29 of 30 queries (96.7% Hit@1)**; all 30 labels appeared within the first three returned passages. These are source-document retrieval results, not generated-answer accuracy. This is a small development set authored with knowledge of the corpus, not an independent generalization benchmark. Do not describe it as a user study or claim an improvement over a baseline that was not measured.

`retrieval_results.json` contains every query, expected source, ranked results, measured lookup timing, environment, and hashes of the corpus, fixture, and retrieval implementation. The resume reports only Hit@1 and the query count. The lookup timings are not end-to-end or model-generation latency, and are not used as a performance claim.

No retrieval parameters were changed to improve the measured score. Re-running overwrites the report with a new timestamp and timings; rankings should remain unchanged with the same fixture and source hashes.
