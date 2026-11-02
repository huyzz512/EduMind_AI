from app.core.config import Settings
from app.services.llm_provider import get_llm_provider


def test_real_learning_provider_uses_learning_model_and_resilient_retries():
    settings = Settings(
        _env_file=None,
        llm_mode="real_model",
        gemini_api_key="test-key",
        llm_model="identity-model",
        learning_llm_model="available-learning-model",
    )

    provider = get_llm_provider(settings)

    assert provider.config.model == "available-learning-model"
    assert provider.config.timeout_seconds == 120.0
    assert provider.config.max_retries == 5
    assert provider.config.max_backoff_seconds == 60.0


def test_real_learning_provider_falls_back_to_default_model():
    settings = Settings(
        _env_file=None,
        llm_mode="real_model",
        gemini_api_key="test-key",
        llm_model="default-model",
        learning_llm_model=None,
    )

    assert get_llm_provider(settings).config.model == "default-model"
