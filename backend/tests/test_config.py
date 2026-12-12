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
    assert settings.llm_mode == "real_model"
    assert settings.llm_model == settings.learning_llm_model == settings.review_llm_model == settings.extraction_model == "gpt-4o-mini"
    assert settings.ai_pipeline_v2_enabled and settings.ai_v2_queue_enabled
    assert settings.ai_v2_preparation_enabled and settings.ai_v2_generation_enabled
    assert not settings.openai_api_key
    assert not settings.jwt_secret_key


def test_upload_root_is_stable_for_api_workers_and_root_tools(monkeypatch, tmp_path):
    from app.core.config import BACKEND_DIR
    monkeypatch.chdir(tmp_path)
    relative = Settings(_env_file=None, upload_dir="backend/uploads")
    assert relative.upload_dir == BACKEND_DIR / "uploads"
    assert Settings(_env_file=None).upload_dir == relative.upload_dir
    assert Settings(_env_file=None, upload_dir=tmp_path).upload_dir == tmp_path
