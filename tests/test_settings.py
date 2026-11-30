"""Testes do ``Settings`` da Step 2: service_name, environment e log_level."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings

# Variáveis que o ambiente de quem desenvolve pode ter definido.
_VARS = ("SERVICE_NAME", "ENV", "ENVIRONMENT", "LOG_LEVEL", "GROQ_API_KEY")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove variáveis do ambiente real para o teste ser reproduzível."""
    for name in _VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_without_env_file() -> None:
    settings = Settings(_env_file=None)

    assert settings.service_name == "summary-api"
    assert settings.environment == "dev"
    assert settings.log_level == "INFO"


def test_environment_read_from_env_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV", "prod")

    assert Settings(_env_file=None).environment == "prod"


def test_environment_read_from_environment_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ENVIRONMENT", "staging")

    assert Settings(_env_file=None).environment == "staging"


def test_environment_accepted_by_field_name() -> None:
    assert Settings(_env_file=None, environment="test").environment == "test"


def test_service_name_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SERVICE_NAME", "outra-api")

    assert Settings(_env_file=None).service_name == "outra-api"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("info", "INFO"),
        ("  debug  ", "DEBUG"),
        ("Warning", "WARNING"),
        ("ERROR", "ERROR"),
    ],
)
def test_log_level_is_normalized(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: str
) -> None:
    monkeypatch.setenv("LOG_LEVEL", raw)

    assert Settings(_env_file=None).log_level == expected


def test_invalid_log_level_fails_without_echoing_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bad_value = "chatty-level-xyz"
    monkeypatch.setenv("LOG_LEVEL", bad_value)

    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)

    message = str(excinfo.value)
    assert "log_level" in message
    assert bad_value not in message
    assert bad_value.upper() not in message


def test_unknown_variables_are_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk-leftover")

    settings = Settings(_env_file=None)

    assert not hasattr(settings, "groq_api_key")


def test_env_file_is_ignored_when_disabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Um .env no diretório atual não pode influenciar Settings(_env_file=None).
    (tmp_path / ".env").write_text("LOG_LEVEL=DEBUG\nENV=from-file\n")
    monkeypatch.chdir(tmp_path)

    settings = Settings(_env_file=None)

    assert settings.log_level == "INFO"
    assert settings.environment == "dev"


def test_get_settings_is_cached(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Diretório vazio: get_settings() não encontra o .env de quem desenvolve.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    get_settings.cache_clear()
    try:
        assert get_settings() is get_settings()
    finally:
        get_settings.cache_clear()
