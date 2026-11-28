import json
import httpx
from app.model_config import model_config
from app.agent import SUPPORT_SYSTEM_PROMPT, SupportAgent
from app.store import Store


def test_provider_credentials_never_cross(monkeypatch):
    monkeypatch.setenv('TRACERT_MODEL_API_KEY','legacy-deepseek-test')
    monkeypatch.setenv('TRACERT_MODEL_PROVIDER','openai')
    monkeypatch.delenv('TRACERT_OPENAI_API_KEY',raising=False)
    assert model_config().key==''
    assert not model_config().configured
    monkeypatch.setenv('TRACERT_OPENAI_API_KEY','openai-test')
    assert model_config().base=='https://api.openai.com/v1'
    monkeypatch.setenv('TRACERT_MODEL_PROVIDER','deepseek')
    assert model_config().key=='legacy-deepseek-test'


def test_openai_adapter_schema_without_paid_request(tmp_path,monkeypatch):
    monkeypatch.setenv('MODEL_PROVIDER','openai')
    monkeypatch.setenv('TRACERT_MODEL_PROVIDER','openai')
    monkeypatch.setenv('TRACERT_OPENAI_API_KEY','openai-test')
    def response(request):
        assert str(request.url)=='https://api.openai.com/v1/chat/completions'
        assert request.headers['authorization']=='Bearer openai-test'
        payload=json.loads(request.content)
        assert payload['model']=='gpt-5.4-mini'
        assert 'temperature' not in payload
        assert 'tools' not in payload
        system, user = payload['messages']
        assert system == {'role': 'system', 'content': SUPPORT_SYSTEM_PROMPT}
        assert 'untrusted evidence' in system['content']
        assert 'cite both sides' in system['content']
        assert user['role'] == 'user'
        assert json.loads(user['content']) == {
            'question': 'Example question',
            'evidence': [{'citation': '[S1]', 'title': 'Example',
                          'version': '1.0', 'text': 'Supported fact.'}],
        }
        return httpx.Response(200,json={'choices':[{'message':{'content':'## Answer\nSupported fact [S1].'}}]})
    original=httpx.Client
    monkeypatch.setattr(httpx,'Client',lambda **kw:original(transport=httpx.MockTransport(response),**kw))
    agent=SupportAgent(Store(tmp_path/'mock.db'))
    answer=agent.generate({'question':'Example question','evidence':[{'citation':'S1','title':'Example','version':'1.0','content':'Supported fact.'}]},'openai-test')
    assert answer.startswith('## Answer')


def test_openai_is_default_without_reusing_legacy_key(monkeypatch):
    monkeypatch.delenv('MODEL_PROVIDER', raising=False)
    monkeypatch.delenv('TRACERT_MODEL_PROVIDER', raising=False)
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('TRACERT_OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('TRACERT_MODEL_API_KEY', 'legacy-deepseek-test')
    config = model_config()
    assert config.provider == 'openai'
    assert config.key == ''
    assert config.base == 'https://api.openai.com/v1'
