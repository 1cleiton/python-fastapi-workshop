"""Dependências da API, encadeadas: Settings -> HttpClient -> Provider -> Service.

As rotas só declaram o alias (como `SummaryServiceDep`); o FastAPI resolve o resto.
Nos testes, `dependency_overrides[get_provider]` troca o provider.
"""

from typing import Annotated, cast

import httpx
from fastapi import Depends, Request

from app.core.config import Settings
from app.providers.base import LLMProvider
from app.providers.factory import build_provider
from app.services.summary import SummaryService


def get_app_settings(request: Request) -> Settings:
    """Devolve a Settings guardada em `app.state` por `create_app`."""
    return cast(Settings, request.app.state.settings)


SettingsDep = Annotated[Settings, Depends(get_app_settings)]


def get_http_client(request: Request) -> httpx.AsyncClient:
    """Devolve o cliente HTTP compartilhado, criado e fechado pelo `lifespan`."""
    return cast(httpx.AsyncClient, request.app.state.http_client)


HttpClientDep = Annotated[httpx.AsyncClient, Depends(get_http_client)]


def get_provider(settings: SettingsDep, client: HttpClientDep) -> LLMProvider:
    return build_provider(settings, client)


ProviderDep = Annotated[LLMProvider, Depends(get_provider)]


def get_summary_service(provider: ProviderDep) -> SummaryService:
    return SummaryService(provider)


SummaryServiceDep = Annotated[SummaryService, Depends(get_summary_service)]
