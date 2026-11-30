"""Tradução de LLMError em resposta HTTP.

`ERROR_MAP` é a única tabela categoria -> (status, mensagem), usada também no
OpenAPI. O cliente só vê isso: `detail` e `status_code` ficam no log do serviço.
"""

from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.providers.base import ErrorCategory, LLMError
from app.schemas.errors import ErrorResponse


@dataclass(frozen=True, slots=True)
class ErrorSpec:
    """Status HTTP e mensagem pública de uma categoria de erro."""

    status_code: int
    message: str


ERROR_MAP: dict[ErrorCategory, ErrorSpec] = {
    "rate_limit": ErrorSpec(
        429, "The LLM provider rate limit was reached. Try again in a few seconds."
    ),
    "upstream": ErrorSpec(502, "The LLM provider returned an invalid response."),
    "timeout": ErrorSpec(504, "The LLM provider did not respond in time."),
}

LLM_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    spec.status_code: {
        "model": ErrorResponse,
        "description": f"{category}: {spec.message}",
    }
    for category, spec in ERROR_MAP.items()
}


async def handle_llm_error(request: Request, exc: Exception) -> JSONResponse:
    """Converte LLMError em ErrorResponse, usando só a categoria."""
    assert isinstance(exc, LLMError)  # o FastAPI só chama para LLMError
    spec = ERROR_MAP[exc.category]
    body = ErrorResponse(error_code=exc.category, message=spec.message)
    return JSONResponse(status_code=spec.status_code, content=body.model_dump())


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LLMError, handle_llm_error)
