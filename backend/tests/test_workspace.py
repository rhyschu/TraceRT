import json
from fastapi.testclient import TestClient

from app.main import create_app


def document(client, content='Redis connection timeout requires checking the network and TLS configuration.', version='1.0', workspace='roundtable'):
    base = client.post('/api/bases', headers={'X-Workspace-ID':workspace},json={'name':'default'}).json()['id']
    response = client.post('/api/documents', headers={'X-Workspace-ID': workspace}, json={
        'title': 'Redis runbook', 'content': content, 'version': version, 'base_id':base})
    assert response.status_code == 201
    return response.json()['id']


def test_retrieval_citations_and_persistent_history(tmp_path, monkeypatch):
    monkeypatch.delenv('TRACERT_MODEL_API_KEY', raising=False)
    path = tmp_path / 'workspace.db'
    with TestClient(create_app(path, seed=False)) as client:
        doc_id = document(client)
        result = client.post('/api/ask', json={'question': 'Redis connection timeout'}).json()
        assert result['mode'] == 'evidence'
        assert '[S1]' in result['answer']
        assert result['evidence'][0]['document_id'] == doc_id
        assert [s['stage'] for s in result['trace']] == ['plan', 'retrieve', 'respond']
    with TestClient(create_app(path, seed=False)) as restarted:
        assert restarted.get('/api/runs').json()[0]['result']['id'] == result['id']


def test_workspace_isolation_and_index_deletion(tmp_path):
    with TestClient(create_app(tmp_path / 'test.db', seed=False)) as client:
        doc_id = document(client, workspace='private')
        assert client.get(f'/api/documents/{doc_id}').status_code == 404
        assert client.post('/api/ask', json={'question': 'Redis timeout'}).json()['evidence'] == []
        assert client.delete(f'/api/documents/{doc_id}').status_code == 404
        assert client.delete(f'/api/documents/{doc_id}', headers={'X-Workspace-ID': 'private'}).status_code == 204
        result = client.post('/api/ask', headers={'X-Workspace-ID': 'private'}, json={'question': 'Redis timeout'}).json()
        assert result['mode'] == 'insufficient_evidence'


def test_version_filters_and_no_evidence_response(tmp_path):
    with TestClient(create_app(tmp_path / 'test.db', seed=False)) as client:
        document(client, content='Redis timeout is five seconds in this release.', version='1.0')
        newer = document(client, content='Redis timeout is ten seconds in this release.', version='2.0')
        result = client.post('/api/ask', json={'question': 'Redis timeout', 'version': '2.0'}).json()
        assert {e['document_id'] for e in result['evidence']} == {newer}
        assert client.post('/api/ask', json={'question': 'Redis timeout', 'version': '3.0'}).status_code == 404


def test_ticket_explicit_action_and_cross_workspace_reference(tmp_path):
    with TestClient(create_app(tmp_path / 'test.db', seed=False)) as client:
        document(client)
        run = client.post('/api/ask', json={'question': 'Redis timeout'}).json()
        assert client.get('/api/tickets').json() == []
        payload = {'title': 'Investigate timeout', 'description': 'Review TLS settings.', 'run_id': run['id']}
        assert client.post('/api/tickets', headers={'X-Workspace-ID': 'elsewhere'}, json=payload).status_code == 404
        response = client.post('/api/tickets', json=payload)
        assert response.status_code == 201
        ticket_id = response.json()['id']
        assert client.patch(f'/api/tickets/{ticket_id}', json={'status': 'resolved'}).status_code == 200
        assert client.get('/api/tickets').json()[0]['status'] == 'resolved'
        assert client.patch(f'/api/tickets/{ticket_id}', json={'status': 'invalid'}).status_code == 422


def test_stream_has_trace_and_final_result(tmp_path, monkeypatch):
    monkeypatch.delenv('TRACERT_MODEL_API_KEY', raising=False)
    with TestClient(create_app(tmp_path / 'test.db', seed=False)) as client:
        document(client)
        response = client.post('/api/ask/stream', json={'question': 'Redis timeout'})
        assert response.status_code == 200
        assert response.headers['content-type'].startswith('text/event-stream')
        events = [block for block in response.text.split('\n\n') if block]
        assert len(events) == 4
        assert events[-1].startswith('event: result\n')
        result = json.loads(events[-1].split('data: ', 1)[1])
        assert result['evidence']


def test_model_failure_falls_back_to_evidence(tmp_path, monkeypatch):
    from app.agent import SupportAgent

    def fail(*args):
        raise ValueError('Invalid citation identifiers.')

    monkeypatch.setenv('MODEL_PROVIDER', 'deepseek')
    monkeypatch.setenv('TRACERT_MODEL_API_KEY', 'test-key')
    monkeypatch.setattr(SupportAgent, 'generate', fail)
    with TestClient(create_app(tmp_path / 'test.db', seed=False)) as client:
        document(client)
        result = client.post('/api/ask', json={'question': 'Redis timeout'}).json()
        assert result['mode'] == 'evidence_fallback'
        assert '[S1]' in result['answer']


def test_blank_documents_and_fts_query_syntax_are_safe(tmp_path):
    with TestClient(create_app(tmp_path / 'test.db', seed=False)) as client:
        assert client.post('/api/documents', json={'title': ' ', 'content': ' '}).status_code == 422
        document(client)
        assert client.post('/api/ask', json={'question': 'Redis " OR * - NOT ; --'}).status_code == 200
