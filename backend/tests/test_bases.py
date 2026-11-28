import sqlite3
from fastapi.testclient import TestClient
from app.main import create_app
from app.store import Store, chunk_document


def test_forced_cuts_overlap_and_packed_chunks_stay_within_limit():
    paragraph = 'a' * 1440 + 'b' * 160 + 'c' * 1280 + 'd' * 160 + 'e' * 560
    chunks = chunk_document(paragraph)
    assert chunks == [paragraph[:1600], paragraph[1440:3040], paragraph[2880:]]
    assert chunks[0][-160:] == chunks[1][:160]
    assert chunks[1][-160:] == chunks[2][:160]
    assert chunk_document('x' * 1600) == ['x' * 1600]
    assert chunk_document('x' * 800 + '\n\n' + 'y' * 800) == ['x' * 800, 'y' * 800]
    assert chunk_document('x' * 799 + '\n\n' + 'y' * 799) == ['x' * 799 + '\n\n' + 'y' * 799]


def test_long_legacy_document_is_reindexed_without_changing_run_history(tmp_path):
    store = Store(tmp_path / 'legacy-chunks.db')
    store.initialize()
    title = 'Boundary note'
    paragraph = 'a' * 1590 + ' boundarytoken ' + 'b' * 200
    doc = store.add_document('roundtable', title, paragraph, '1.0', '')
    run = store.start_run('roundtable', 'Boundary check')
    snapshot = {'evidence': [{'chunk_id': 'legacy-first', 'content': paragraph[:1600]}]}
    store.finish_run('roundtable', run, snapshot)
    with store.db() as db:
        db.execute('DELETE FROM chunk_search')
        db.execute('DELETE FROM chunks')
        for i, chunk_id in enumerate(('legacy-first', 'legacy-second')):
            old_text = paragraph[i * 1600:(i + 1) * 1600]
            db.execute('INSERT INTO chunks VALUES (?,?,?,?,?)', (chunk_id, doc['id'], 'roundtable', i, old_text))
            db.execute('INSERT INTO chunk_search VALUES (?,?)', (chunk_id, title + '\n' + old_text))
        db.execute('PRAGMA user_version = 0')
    assert store.retrieve('roundtable', 'boundarytoken') == []
    store.initialize()
    first = store.retrieve('roundtable', 'boundarytoken')
    assert len(first) == 1 and first[0]['document_id'] == doc['id']
    assert first[0]['position'] == 1
    store.initialize()
    assert store.retrieve('roundtable', 'boundarytoken') == first
    assert store.runs('roundtable')[0]['result'] == snapshot


def test_base_isolation_latest_all_and_optional_upload_version(tmp_path, monkeypatch):
    monkeypatch.delenv('TRACERT_MODEL_API_KEY',raising=False)
    with TestClient(create_app(tmp_path/'scope.db',seed=False)) as c:
        a=c.post('/api/bases',json={'name':'Product A'}).json()['id']
        b=c.post('/api/bases',json={'name':'Product B'}).json()['id']
        for base,version,value in [(a,'0.65','old'),(a,'1.9','nine'),(a,'1.10','ten'),(b,'9.0','other base')]:
            r=c.post('/api/documents',json={'base_id':base,'version':version,'title':'Timeout settings','content':f'Redis timeout {value}'})
            assert r.status_code==201
        scopes=c.get('/api/bases').json()
        assert next(x for x in scopes if x['id']==a)['latest_version']=='1.10'
        latest=c.post('/api/ask',json={'base_id':a,'question':'Redis timeout'}).json()
        assert latest['version']=='1.10'
        assert {e['base_id'] for e in latest['evidence']}=={a}
        assert {e['version'] for e in latest['evidence']}=={'1.10'}
        all_versions=c.post('/api/ask',json={'base_id':a,'version':'all','question':'Redis timeout'}).json()
        assert {e['base_id'] for e in all_versions['evidence']}=={a}
        assert {e['version'] for e in all_versions['evidence']}=={'0.65','1.9','1.10'}
        old=c.post('/api/ask',json={'base_id':a,'version':'0.65','question':'Redis timeout'}).json()
        assert {e['version'] for e in old['evidence']}=={'0.65'}
        uploaded=c.post('/api/documents',json={'base_id':a,'title':'New note','content':'Latest timeout instructions'}).json()
        assert uploaded['version']=='1.10'
        assert c.post('/api/documents',json={'title':'No base','content':'No base specified'}).status_code==422
        assert c.post('/api/ask',json={'base_id':'all','question':'Redis timeout'}).status_code==404
        assert c.post('/api/ask',headers={'X-Workspace-ID':'private'},json={'base_id':a,'question':'Redis timeout'}).status_code==404
        assert c.post('/api/bases',json={'name':'All'}).status_code==422
        empty=c.post('/api/bases',json={'name':'Empty'}).json()['id']
        fresh=c.post('/api/documents',json={'base_id':empty,'title':'First','content':'First document'}).json()
        assert fresh['version']=='1.0'
        assert c.post('/api/documents',json={'base_id':empty,'version':'all','title':'Bad','content':'No reserved labels'}).status_code==422


def test_existing_database_migration_keeps_documents_and_index(tmp_path):
    path=tmp_path/'old.db'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE documents (id TEXT PRIMARY KEY, workspace TEXT NOT NULL, title TEXT NOT NULL, content TEXT NOT NULL, version TEXT NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL)')
        db.execute("INSERT INTO documents VALUES ('old','roundtable','Old document','Preserved content','0.65','','2026-10-01')")
    s=Store(path);s.initialize();s.initialize()
    docs=s.documents('roundtable')
    assert len(docs)==1 and docs[0]['base_name']=='default'
    assert s.document('roundtable','old')['content']=='Preserved content'
    assert s.bases('roundtable')[0]['versions']==['0.65']


def test_general_rename_preserves_ids_documents_and_search(tmp_path):
    store = Store(tmp_path / 'rename.db')
    store.initialize()
    base = store.create_base('roundtable', 'General')
    document = store.add_document('roundtable', 'Redis settings', 'Redis timeout instructions', '0.65', '', base['id'])
    store.initialize()
    store.initialize()
    assert store.bases('roundtable') == [dict(id=base['id'], name='default', versions=['0.65'], latest_version='0.65')]
    assert store.document('roundtable', document['id'])['base_id'] == base['id']
    assert store.retrieve('roundtable', 'Redis timeout')[0]['document_id'] == document['id']
