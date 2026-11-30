"""Fixtures compartilhadas pelos testes."""

from collections.abc import AsyncIterator, Callable

import httpx
import pytest
from fastapi import FastAPI

from app.api.deps import get_provider
from app.core.config import Settings
from app.main import create_app
from app.providers.base import LLMProvider


@pytest.fixture
def settings() -> Settings:
    """Configuração de teste, sem ler o ``.env`` de quem está desenvolvendo."""
    return Settings(
        _env_file=None,
        service_name="test",
        environment="test",
        log_level="INFO",
        llm_provider="fake",
    )


@pytest.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    """Aplicação com o lifespan ativo (o ASGITransport não o executa)."""
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        yield app
    app.dependency_overrides.clear()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Cliente HTTP que fala direto com o app, sem abrir rede."""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def use_provider(app: FastAPI) -> Callable[[LLMProvider], None]:
    """Troca o provider da aplicação por um de teste."""

    def _use(provider: LLMProvider) -> None:
        app.dependency_overrides[get_provider] = lambda: provider

    return _use
