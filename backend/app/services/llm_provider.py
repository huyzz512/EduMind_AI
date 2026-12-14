"""LLM mode configuration: no API use unless opted in explicitly."""
from fastapi import HTTPException
from pydantic import SecretStr
from edumind_ai_core.providers.fixture import FixtureLLMProvider
from edumind_ai_core.providers.openai import OpenAIProvider, OpenAIProviderConfig
from app.core.config import Settings
from app.services.compact_prompt import compact_knowledge_request
from app.services.context_budget import token_upper_bound
from edumind_ai_core.contracts.errors import fail


class RoutedLLMProvider:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.config = OpenAIProviderConfig(api_key=SecretStr(settings.openai_api_key),
            model=settings.learning_llm_model or settings.llm_model, base_url=settings.openai_base_url,
            timeout_seconds=120.0, max_retries=5, backoff_seconds=2.0, max_backoff_seconds=60.0, store=False)

    def generate(self, request):
        settings = self.settings
        task = request.task
        fast = task in {"knowledge_extract", "topic_suggestions"}
        if task == "quality_semantic_review":
            model = settings.review_llm_model or settings.learning_llm_model or settings.llm_model
        else:
            model = settings.extraction_model if fast else (settings.learning_llm_model or settings.llm_model)
        request = compact_knowledge_request(request, settings.max_context_tokens)
        if token_upper_bound(request.user_data) > settings.max_context_tokens:
            raise fail("context_budget_exceeded", "Request data exceeds backend context cap", "provider_config")
        return OpenAIProvider(self.config.model_copy(update={"model": model})).generate(request)


def get_llm_provider(settings: Settings):
    if settings.llm_mode == "fixture_test":
        if settings.environment == "production":
            raise HTTPException(status_code=503, detail="Fixture LLM cannot run in production")
        return FixtureLLMProvider()
    if settings.llm_mode == "real_model":
        if not settings.openai_api_key:
            raise HTTPException(status_code=503, detail="OpenAI API key is not configured")
        return RoutedLLMProvider(settings)
    raise HTTPException(status_code=503, detail="LLM disabled: configure LLM_MODE")
