"""Ponto de entrada da aplicação: monta o FastAPI e inclui as rotas."""

from fastapi import FastAPI

from app.api.routes import health, summaries
from app.core.config import Settings, get_settings
from app.core.log_setup import setup_logging
from app.core.request_id import RequestIdMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    """Cria a aplicação FastAPI com os routers da API.

    Sem argumento, usa a configuração em cache de ``get_settings()``. Testes
    passam uma ``Settings`` própria para não depender do ``.env``.
    """
    settings = settings or get_settings()
    # Antes de criar o app, para que o uvicorn já escreva em JSON.
    setup_logging(settings)

    app = FastAPI(
        title="Summary API",
        version="0.1.0",
        description="API que resume textos. Material do workshop Python + FastAPI.",
    )
    app.state.settings = settings
    app.add_middleware(RequestIdMiddleware)
    app.include_router(health.router)
    app.include_router(summaries.router)
    return app
