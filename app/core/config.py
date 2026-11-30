"""Configuração da aplicação, lida de variáveis de ambiente e do arquivo ``.env``."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import AliasChoices, BeforeValidator, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LLMProviderName = Literal["gemini", "fake"]
# Modelo padrão definido pelo palestrante. Pode ser trocado por GEMINI_MODEL.
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"


def _normalize_upper(value: object) -> object:
    """Remove espaços e põe em maiúsculas, então ``" info "`` vira ``"INFO"``."""
    return value.strip().upper() if isinstance(value, str) else value


def _normalize_lower(value: object) -> object:
    """Remove espaços e põe em minúsculas, então ``" Gemini "`` vira ``"gemini"``."""
    return value.strip().lower() if isinstance(value, str) else value


def _strip_text(value: object) -> object:
    """Remove espaços das pontas, então uma chave só com espaços fica vazia."""
    return value.strip() if isinstance(value, str) else value


class Settings(BaseSettings):
    """Configuração tipada da Summary_API.

    Cada campo vem do ambiente ou do ``.env`` (``log_level`` <- ``LOG_LEVEL``),
    sem diferenciar maiúsculas de minúsculas.
    """

    # extra="ignore" aceita variáveis desconhecidas do .env sem falhar.
    # hide_input_in_errors impede que um erro de validação imprima os valores.
    model_config = SettingsConfigDict(
        env_file=".env",
        hide_input_in_errors=True,
        extra="ignore",
        populate_by_name=True,
    )

    service_name: str = Field(
        default="summary-api",
        description="Service name written in every JSON log line.",
    )
    environment: str = Field(
        default="dev",
        validation_alias=AliasChoices("ENV", "ENVIRONMENT"),
        description="Execution environment, for example dev or prod.",
    )
    log_level: Annotated[LogLevel, BeforeValidator(_normalize_upper)] = Field(
        default="INFO",
        description="Minimum log level. Case and surrounding spaces are ignored.",
    )
    llm_provider: Annotated[LLMProviderName, BeforeValidator(_normalize_lower)] = Field(
        default="fake",
        description="LLM provider used to summarize: gemini or fake. Case is ignored.",
    )
    gemini_api_key: Annotated[SecretStr, BeforeValidator(_strip_text)] = Field(
        default=SecretStr(""),
        description="Gemini API key. Required when llm_provider is gemini.",
    )
    gemini_model: str = Field(
        default=DEFAULT_GEMINI_MODEL,
        min_length=1,
        description="Gemini model name.",
    )
    llm_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        description="Timeout in seconds for each call to the LLM provider.",
    )

    @model_validator(mode="after")
    def _require_gemini_api_key(self) -> Self:
        # A mensagem cita só o nome da variável, nunca o valor recebido.
        if self.llm_provider == "gemini" and len(self.gemini_api_key) == 0:
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER is gemini")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devolve a mesma instância de ``Settings`` em todas as chamadas.

    O cache evita reler o ``.env`` a cada uso. Em testes, chame
    ``get_settings.cache_clear()`` depois de mudar variáveis de ambiente.
    """
    return Settings()
