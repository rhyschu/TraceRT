"""Evaluate source retrieval against a fixed, labeled local development set."""
from __future__ import annotations

import hashlib
import json
import platform
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.store import Store


def main():
    fixture = Path(__file__).with_name('retrieval_cases.json')
    dataset = json.loads(fixture.read_text(encoding='utf-8'))
    documents = list(dataset['documents'])
    for path in sorted((ROOT / 'samples').glob('*.md')):
        documents.append({'id': path.stem, 'title': path.stem.replace('-', ' ').title(),
                          'content': path.read_text(encoding='utf-8')})
    rows = []
    with tempfile.TemporaryDirectory(prefix='tracert-retrieval-') as temp:
        store = Store(Path(temp) / 'eval.db')
        store.initialize()
        reverse = {}
        for doc in documents:
            added = store.add_document('evaluation', doc['title'], doc['content'], '1.0', '')
            reverse[added['id']] = doc['id']
        for case in dataset['queries']:
            started = time.perf_counter()
            hits = store.retrieve('evaluation', case['question'], limit=3)
            elapsed = (time.perf_counter() - started) * 1000
            ranked = list(dict.fromkeys(reverse[item['document_id']] for item in hits))
            rank = ranked.index(case['source']) + 1 if case['source'] in ranked else None
            rows.append({**case, 'retrieved_sources': ranked, 'rank': rank, 'retrieval_ms': round(elapsed, 3)})
    count = len(rows)
    result = {
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'scope': 'Manually authored development set; source retrieval only, no model calls or answer-quality measurement. Not an independent test set or user study.',
        'environment': {'python': platform.python_version(), 'os': platform.platform()},
        'fixture_sha256': hashlib.sha256(fixture.read_bytes()).hexdigest(),
        'store_sha256': hashlib.sha256((ROOT / 'backend/app/store.py').read_bytes()).hexdigest(),
        'corpus_sha256': hashlib.sha256(json.dumps(documents, sort_keys=True).encode()).hexdigest(),
        'documents': len(documents), 'queries': count,
        'hit_at_1': sum(row['rank'] == 1 for row in rows) / count,
        'hit_at_3': sum(row['rank'] is not None for row in rows) / count,
        'mrr_at_3': sum(1 / row['rank'] if row['rank'] else 0 for row in rows) / count,
        'results': rows,
    }
    output = ROOT / 'evals/retrieval_results.json'
    output.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ['documents', 'queries', 'hit_at_1', 'hit_at_3', 'mrr_at_3']}))
    print(output)


if __name__ == '__main__':
    main()
