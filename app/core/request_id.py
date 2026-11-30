"""``request_id`` da requisição em andamento, guardado em uma ``ContextVar``."""

import re
from contextvars import ContextVar
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# "" é o valor fora de uma requisição (logs de inicialização, por exemplo).
request_id_var: ContextVar[str] = ContextVar("request_id", default="")

HEADER_NAME = "X-Request-ID"

# Só aceita um id vindo do cliente se for curto e sem caracteres de controle,
# para não injetar lixo no log nem no cabeçalho da resposta.
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _incoming_request_id(scope: Scope) -> str | None:
    """Devolve o ``X-Request-ID`` recebido, se existir e for válido."""
    wanted = HEADER_NAME.lower().encode("latin-1")
    for name, value in scope["headers"]:
        if name == wanted:
            candidate = value.decode("latin-1")
            return candidate if _VALID_ID.fullmatch(candidate) else None
    return None


class RequestIdMiddleware:
    """Define um ``request_id`` por requisição HTTP e o devolve no cabeçalho.

    É ASGI puro, e não ``BaseHTTPMiddleware``: o ``reset`` roda na mesma task
    do ``set``, e um id nunca vaza para outra requisição concorrente.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or uuid4().hex
        token = request_id_var.set(request_id)

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[HEADER_NAME] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            # reset (e não um novo set) restaura exatamente o valor anterior.
            request_id_var.reset(token)
