"""LLM mode configuration: no API use unless opted in explicitly."""
from fastapi import HTTPException
from pydantic import SecretStr
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.providers.gemini import GeminiProvider, GeminiProviderConfig
from app.core.config import Settings


def get_llm_provider(settings: Settings):
    if settings.llm_mode == "fixture_test":
        if settings.environment == "production":
            raise HTTPException(status_code=503, detail="Fixture LLM cannot run in production")
        return FixtureLLMProvider()
    if settings.llm_mode == "real_model":
        if not settings.gemini_api_key:
            raise HTTPException(status_code=503, detail="Gemini API key is not configured")
        return GeminiProvider(GeminiProviderConfig(
            api_key=SecretStr(settings.gemini_api_key), model=settings.llm_model,
        ))
    raise HTTPException(status_code=503, detail="LLM disabled: configure LLM_MODE")
