from config.settings import AppSettings


def test_default_settings() -> None:
    settings = AppSettings(app_env="test")

    assert settings.app_name == "trading-backend"
    assert settings.providers.storage == "memory"
    assert settings.api.port == 8000
