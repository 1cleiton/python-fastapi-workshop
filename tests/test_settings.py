"""Testes do ``Settings``: campos da Step 2 e campos de LLM da Step 3."""

from pathlib import Path

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.core.config import Settings, get_settings

# Variáveis que o ambiente de quem desenvolve pode ter definido.
_VARS = (
    "SERVICE_NAME",
    "ENV",
    "ENVIRONMENT",
    "LOG_LEVEL",
    "LLM_PROVIDER",
    "API_KEY",
    "MODEL",
    "GEMINI_API_KEY",
    "GEMINI_MODEL",
    "LLM_TIMEOUT_SECONDS",
    "GROQ_API_KEY",
    "GROQ_MODEL",
)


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


# --- Step 3: campos de LLM -------------------------------------------------


def test_llm_defaults_without_env_file() -> None:
    settings_obj = Settings(_env_file=None)

    assert settings_obj.llm_provider == "fake"
    assert settings_obj.api_key.get_secret_value() == ""
    assert settings_obj.model == ""
    assert settings_obj.llm_timeout_seconds == 10.0


def test_legacy_gemini_fields_no_longer_exist() -> None:
    settings_obj = Settings(_env_file=None)

    assert not hasattr(settings_obj, "gemini_api_key")
    assert not hasattr(settings_obj, "gemini_model")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("fake", "fake"),
        ("  FAKE ", "fake"),
        ("Gemini", "gemini"),
        ("flow", "flow"),
        ("  FLOW ", "flow"),
        ("Flow", "flow"),
    ],
)
def test_llm_provider_is_normalized(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: str
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", raw)
    monkeypatch.setenv("API_KEY", "key-for-normalization-test")
    monkeypatch.setenv("MODEL", "model-for-normalization-test")

    assert Settings(_env_file=None).llm_provider == expected


def test_invalid_llm_provider_fails_without_echoing_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "groq-unknown-xyz")

    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)

    message = str(excinfo.value)
    assert "llm_provider" in message
    assert "groq-unknown-xyz" not in message


@pytest.mark.parametrize("provider", ["gemini", "flow"])
@pytest.mark.parametrize("raw_key", [None, "", "   "])
def test_real_provider_without_api_key_fails_citing_only_the_variable_name(
    monkeypatch: pytest.MonkeyPatch, provider: str, raw_key: str | None
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("MODEL", "some-model")
    if raw_key is not None:
        monkeypatch.setenv("API_KEY", raw_key)

    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)

    message = str(excinfo.value)
    assert "API_KEY" in message
    assert "GEMINI_API_KEY" not in message


@pytest.mark.parametrize("provider", ["gemini", "flow"])
@pytest.mark.parametrize("raw_model", [None, "", "   "])
def test_real_provider_without_model_fails_citing_only_the_variable_name(
    monkeypatch: pytest.MonkeyPatch, provider: str, raw_model: str | None
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("API_KEY", "key-abc-123")
    if raw_model is not None:
        monkeypatch.setenv("MODEL", raw_model)

    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)

    message = str(excinfo.value)
    assert "MODEL" in message
    assert "GEMINI_MODEL" not in message
    assert "key-abc-123" not in message


def test_fake_provider_accepts_empty_api_key_and_model() -> None:
    settings_obj = Settings(_env_file=None, llm_provider="fake")

    assert settings_obj.llm_provider == "fake"
    assert settings_obj.api_key.get_secret_value() == ""
    assert settings_obj.model == ""


@pytest.mark.parametrize("provider", ["gemini", "flow"])
def test_real_provider_with_api_key_and_model_is_accepted(
    monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("API_KEY", "key-abc-123")
    monkeypatch.setenv("MODEL", "custom-model")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "2.5")

    settings_obj = Settings(_env_file=None)

    assert settings_obj.llm_provider == provider
    assert settings_obj.api_key.get_secret_value() == "key-abc-123"
    assert settings_obj.model == "custom-model"
    assert settings_obj.llm_timeout_seconds == 2.5


def test_api_key_and_model_are_stripped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEY", "  key-abc-123\t")
    monkeypatch.setenv("MODEL", "  custom-model ")

    settings_obj = Settings(_env_file=None)

    assert settings_obj.api_key.get_secret_value() == "key-abc-123"
    assert settings_obj.model == "custom-model"


def test_legacy_gemini_variables_are_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "legacy-key-value")
    monkeypatch.setenv("GEMINI_MODEL", "legacy-model")

    settings_obj = Settings(_env_file=None)

    assert settings_obj.api_key.get_secret_value() == ""
    assert settings_obj.model == ""


@pytest.mark.parametrize("provider", ["gemini", "flow"])
def test_legacy_gemini_variables_do_not_satisfy_real_provider(
    monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv("GEMINI_API_KEY", "legacy-key-value")
    monkeypatch.setenv("GEMINI_MODEL", "legacy-model")

    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)

    message = str(excinfo.value)
    assert "API_KEY" in message
    assert "legacy-key-value" not in message


@pytest.mark.parametrize("raw", ["0", "-1", "-0.5"])
def test_non_positive_timeout_fails(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", raw)

    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)

    assert "llm_timeout_seconds" in str(excinfo.value)


def test_old_env_file_with_groq_variables_does_not_fail(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "LLM_PROVIDER=fake\nGROQ_API_KEY=gsk-leftover\nGROQ_MODEL=old-model\n"
    )

    settings_obj = Settings(_env_file=env_file)

    assert settings_obj.llm_provider == "fake"
    assert not hasattr(settings_obj, "groq_api_key")
    assert not hasattr(settings_obj, "groq_model")


def test_repr_and_str_hide_the_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "key-super-secret-987"
    monkeypatch.setenv("LLM_PROVIDER", "flow")
    monkeypatch.setenv("API_KEY", secret)
    monkeypatch.setenv("MODEL", "some-model")

    settings_obj = Settings(_env_file=None)

    assert secret not in repr(settings_obj)
    assert secret not in str(settings_obj)
    assert secret not in repr(settings_obj.model_dump())


def test_validation_error_does_not_contain_the_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "key-super-secret-987"
    monkeypatch.setenv("API_KEY", secret)
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "-1")

    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None)

    assert secret not in str(excinfo.value)


# Property 14: Validação do Settings
# Validates: Requirements 9.1, 9.2, 9.4, 9.5
_VALID_PROVIDERS = {"gemini", "flow", "fake"}
_VALID_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_PADDING = st.text(alphabet=" \t", max_size=3)
# Chave com prefixo "sk-" e 12 ou mais caracteres: não coincide com nenhum
# texto fixo da mensagem de erro.
_API_KEY = st.from_regex(r"sk-[a-z0-9]{12,24}", fullmatch=True)


@settings(max_examples=100)
@given(
    raw=st.text(
        alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0-_", max_size=12
    ),
    padding=_PADDING,
    api_key=_API_KEY,
)
def test_invalid_llm_provider_always_fails_without_api_key_in_message(
    raw: str, padding: str, api_key: str
) -> None:
    assume(raw.strip().lower() not in _VALID_PROVIDERS)
    env = {"LLM_PROVIDER": f"{padding}{raw}{padding}", "API_KEY": api_key}

    with pytest.MonkeyPatch.context() as mp:
        for name, value in env.items():
            mp.setenv(name, value)
        with pytest.raises(ValidationError) as excinfo:
            Settings(_env_file=None)

    assert api_key not in str(excinfo.value)


@settings(max_examples=100)
@given(
    raw=st.text(
        alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0-_", max_size=12
    ),
    padding=_PADDING,
    api_key=_API_KEY,
)
def test_invalid_log_level_always_fails_without_api_key_in_message(
    raw: str, padding: str, api_key: str
) -> None:
    assume(raw.strip().upper() not in _VALID_LEVELS)
    env = {"LOG_LEVEL": f"{padding}{raw}{padding}", "API_KEY": api_key}

    with pytest.MonkeyPatch.context() as mp:
        for name, value in env.items():
            mp.setenv(name, value)
        with pytest.raises(ValidationError) as excinfo:
            Settings(_env_file=None)

    assert api_key not in str(excinfo.value)
