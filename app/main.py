"""Ponto de entrada da aplicação: monta o FastAPI e inclui as rotas."""

from fastapi import FastAPI

from app.api.errors import register_exception_handlers
from app.api.routes import health, summaries
from app.core.config import Settings, get_settings
from app.core.log_setup import setup_logging
from app.core.request_id import RequestIdMiddleware
from app.lifespan import lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    """Cria a aplicação. Sem argumento usa ``get_settings()``; testes passam a sua."""
    settings = settings or get_settings()
    # Antes de criar o app, para que o uvicorn já escreva em JSON.
    setup_logging(settings)

    app = FastAPI(
        title="Summary API",
        version="0.1.0",
        description="API que resume textos. Material do workshop Python + FastAPI.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(summaries.router)
    return app
