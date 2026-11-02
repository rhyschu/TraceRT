"""Select one provider without reusing credentials across providers."""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelConfig:
    provider: str
    key: str
    base: str
    model: str

    @property
    def configured(self):
        return bool(self.key and self.model)


def model_config():
    provider=(os.getenv('MODEL_PROVIDER') or os.getenv('TRACERT_MODEL_PROVIDER','deepseek')).strip().lower()
    if provider=='openai':
        return ModelConfig(provider,os.getenv('OPENAI_API_KEY') or os.getenv('TRACERT_OPENAI_API_KEY',''),
            (os.getenv('OPENAI_BASE_URL') or os.getenv('TRACERT_OPENAI_BASE_URL','https://api.openai.com/v1')).rstrip('/'),
            os.getenv('OPENAI_MODEL') or os.getenv('TRACERT_OPENAI_MODEL','gpt-5.4-mini'))
    if provider!='deepseek':
        raise ValueError('MODEL_PROVIDER must be deepseek or openai.')
    return ModelConfig(provider,os.getenv('DEEPSEEK_API_KEY') or os.getenv('TRACERT_DEEPSEEK_API_KEY') or os.getenv('TRACERT_MODEL_API_KEY',''),
        (os.getenv('DEEPSEEK_BASE_URL') or os.getenv('TRACERT_DEEPSEEK_BASE_URL') or os.getenv('TRACERT_MODEL_BASE_URL','https://api.deepseek.com')).rstrip('/'),
        os.getenv('DEEPSEEK_MODEL') or os.getenv('TRACERT_DEEPSEEK_MODEL') or os.getenv('TRACERT_MODEL_NAME','deepseek-chat'))
