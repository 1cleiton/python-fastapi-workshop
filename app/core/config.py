"""Configuração da aplicação, lida de variáveis de ambiente e do arquivo ``.env``."""

from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import AliasChoices, BeforeValidator, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
LLMProviderName = Literal["gemini", "flow", "fake"]


def _normalize_upper(value: object) -> object:
    """Remove espaços e põe em maiúsculas, então ``" info "`` vira ``"INFO"``."""
    return value.strip().upper() if isinstance(value, str) else value


def _normalize_lower(value: object) -> object:
    """Remove espaços e põe em minúsculas, então ``" Gemini "`` vira ``"gemini"``."""
    return value.strip().lower() if isinstance(value, str) else value


def _strip_text(value: object) -> object:
    """Remove espaços das pontas, então um valor só com espaços fica vazio."""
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
        description="LLM provider: gemini, flow or fake. Case is ignored.",
    )
    api_key: Annotated[SecretStr, BeforeValidator(_strip_text)] = Field(
        default=SecretStr(""),
        description="LLM API key. Required when llm_provider is gemini or flow.",
    )
    model: Annotated[str, BeforeValidator(_strip_text)] = Field(
        default="",
        description="LLM model name. Required when llm_provider is gemini or flow.",
    )
    llm_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        description="Timeout in seconds for each call to the LLM provider.",
    )

    @model_validator(mode="after")
    def _require_api_key_and_model_for_real_providers(self) -> Self:
        # Com provider real, chave e modelo são obrigatórios; com fake, podem
        # ser vazios. As mensagens citam só os nomes das variáveis e o provider,
        # nunca o valor recebido.
        if self.llm_provider in ("gemini", "flow"):
            if len(self.api_key) == 0:
                raise ValueError(
                    f"API_KEY is required when LLM_PROVIDER is {self.llm_provider}"
                )
            if not self.model:
                raise ValueError(
                    f"MODEL is required when LLM_PROVIDER is {self.llm_provider}"
                )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devolve a mesma instância de ``Settings`` em todas as chamadas.

    O cache evita reler o ``.env`` a cada uso. Em testes, chame
    ``get_settings.cache_clear()`` depois de mudar variáveis de ambiente.
    """
    return Settings()
