"""LLM mode configuration: no API use unless opted in explicitly."""
from fastapi import HTTPException
from pydantic import SecretStr
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.providers.openai import OpenAIProvider, OpenAIProviderConfig
from app.core.config import Settings


def get_llm_provider(settings: Settings):
    if settings.llm_mode == "fixture_test":
        if settings.environment == "production":
            raise HTTPException(status_code=503, detail="Fixture LLM cannot run in production")
        return FixtureLLMProvider()
    if settings.llm_mode == "real_model":
        if not settings.openai_api_key:
            raise HTTPException(status_code=503, detail="OpenAI API key is not configured")
        return OpenAIProvider(OpenAIProviderConfig(
            api_key=SecretStr(settings.openai_api_key),
            model=settings.learning_llm_model or settings.llm_model,
            base_url=settings.openai_base_url,
            timeout_seconds=120.0,
            max_retries=5,
            backoff_seconds=2.0,
            max_backoff_seconds=60.0,
            store=False,
        ))
    raise HTTPException(status_code=503, detail="LLM disabled: configure LLM_MODE")
