"""Fixtures compartilhadas pelos testes."""

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def settings() -> Settings:
    """Configuração de teste, sem ler o ``.env`` de quem está desenvolvendo."""
    return Settings(
        _env_file=None,
        service_name="test",
        environment="test",
        log_level="INFO",
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    """Aplicação criada com a configuração de teste."""
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Cliente HTTP que fala direto com o app, sem abrir rede."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
