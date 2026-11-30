"""Ciclo de vida da aplicação: cria e fecha o cliente HTTP compartilhado."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app.core.config import Settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Abre um único `httpx.AsyncClient` ao iniciar e o fecha ao encerrar."""
    settings: Settings = app.state.settings
    # `async with` fecha o cliente mesmo se o encerramento vier por erro.
    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
        app.state.http_client = client
        yield
