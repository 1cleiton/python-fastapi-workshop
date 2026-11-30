"""Configuração da aplicação, lida de variáveis de ambiente e do arquivo ``.env``."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import AliasChoices, BeforeValidator, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


def _normalize_upper(value: object) -> object:
    """Remove espaços e põe em maiúsculas, então ``" info "`` vira ``"INFO"``."""
    return value.strip().upper() if isinstance(value, str) else value


class Settings(BaseSettings):
    """Configuração tipada da Summary_API.

    Cada campo é procurado, sem diferenciar maiúsculas de minúsculas, primeiro
    nas variáveis de ambiente e depois no ``.env``. Exemplo: ``log_level`` é
    preenchido por ``LOG_LEVEL``.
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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devolve a mesma instância de ``Settings`` em todas as chamadas.

    O cache evita reler o ``.env`` a cada uso. Em testes, chame
    ``get_settings.cache_clear()`` depois de mudar variáveis de ambiente.
    """
    return Settings()
