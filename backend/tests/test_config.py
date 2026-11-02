from pathlib import Path

from app.core.config import Settings


def test_debug_setting_ignores_ambiguous_host_debug_variable(monkeypatch):
    monkeypatch.setenv("DEBUG", "release")
    monkeypatch.setenv("APP_DEBUG", "false")

    settings = Settings(_env_file=None)

    assert settings.debug is False


def test_debug_setting_reads_namespaced_environment_variable(monkeypatch):
    monkeypatch.setenv("APP_DEBUG", "true")

    assert Settings(_env_file=None).debug is True


def test_canonical_backend_env_example_parses_without_secrets():
    example = Path(__file__).resolve().parents[1] / ".env.example"

    settings = Settings(_env_file=example)

    assert settings.embedding_mode == "disabled"
    assert settings.llm_mode == "disabled"
    assert not settings.gemini_api_key
    assert not settings.jwt_secret_key
