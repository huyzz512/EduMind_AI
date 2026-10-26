from app.core.config import Settings


def test_debug_setting_ignores_ambiguous_host_debug_variable(monkeypatch):
    monkeypatch.setenv("DEBUG", "release")
    monkeypatch.setenv("APP_DEBUG", "false")

    settings = Settings(_env_file=None)

    assert settings.debug is False


def test_debug_setting_reads_namespaced_environment_variable(monkeypatch):
    monkeypatch.setenv("APP_DEBUG", "true")

    assert Settings(_env_file=None).debug is True
