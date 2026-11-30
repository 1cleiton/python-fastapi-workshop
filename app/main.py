"""Ponto de entrada da aplicação: monta o FastAPI e inclui as rotas."""

from fastapi import FastAPI

from app.api.routes import health, summaries


def create_app() -> FastAPI:
    """Cria a aplicação FastAPI com os routers da API."""
    app = FastAPI(
        title="Summary API",
        version="0.1.0",
        description="API que resume textos. Material do workshop Python + FastAPI.",
    )
    app.include_router(health.router)
    app.include_router(summaries.router)
    return app
