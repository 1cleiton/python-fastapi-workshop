"""Testes do ``RequestIdMiddleware`` e do ``request_id_var``."""

import asyncio
import json
import logging
import re
from collections.abc import Iterator

import httpx
import pytest
from fastapi import FastAPI
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.log_formatter import JsonLogFormatter
from app.core.request_id import HEADER_NAME, RequestIdMiddleware, request_id_var

# Regra de validade escrita de forma independente da implementação.
VALID = re.compile(r"[A-Za-z0-9._-]{1,64}")
GENERATED = re.compile(r"[0-9a-f]{32}")

logger = logging.getLogger("test.request_id")


class ListHandler(logging.Handler):
    """Guarda as linhas já formatadas no momento do ``emit``."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[dict[str, str]] = []
        self.setFormatter(JsonLogFormatter("svc", "test"))

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(json.loads(self.format(record)))


def build_app() -> FastAPI:
    """App mínimo com o middleware, uma rota que ecoa o id e registra um log."""
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/echo")
    async def echo() -> dict[str, str]:
        # Cede o controle para as requisições concorrentes se intercalarem.
        await asyncio.sleep(0)
        current = request_id_var.get()
        await asyncio.sleep(0)
        logger.info("echo")
        return {"request_id": current, "after": request_id_var.get()}

    return app


APP = build_app()


@pytest.fixture
def log_lines() -> Iterator[list[dict[str, str]]]:
    handler = ListHandler()
    logger.addHandler(handler)
    previous = logger.level
    logger.setLevel(logging.INFO)
    try:
        yield handler.lines
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous)


def make_client(app: FastAPI = APP) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


async def get_echo(value: bytes | None) -> httpx.Response:
    headers = [] if value is None else [(HEADER_NAME.encode(), value)]
    async with make_client() as client:
        return await client.get("/echo", headers=headers)


def test_valid_header_is_reused_and_returned() -> None:
    response = asyncio.run(get_echo(b"abc-123_X.y"))

    assert response.headers[HEADER_NAME] == "abc-123_X.y"
    assert response.json() == {"request_id": "abc-123_X.y", "after": "abc-123_X.y"}


def test_missing_header_generates_hex_id() -> None:
    response = asyncio.run(get_echo(None))

    generated = response.headers[HEADER_NAME]
    assert GENERATED.fullmatch(generated)
    assert response.json()["request_id"] == generated


@pytest.mark.parametrize(
    "invalid",
    [b"", b"has space", b"a" * 65, b"bad\x00id", b"com/barra", b"a\xe7a\xed"],
)
def test_invalid_header_is_replaced(invalid: bytes) -> None:
    response = asyncio.run(get_echo(invalid))

    generated = response.headers[HEADER_NAME]
    assert GENERATED.fullmatch(generated)
    assert response.json()["request_id"] == generated


def test_request_id_var_is_restored_after_request() -> None:
    before = request_id_var.get()

    asyncio.run(get_echo(b"temp-id"))

    assert request_id_var.get() == before


def test_request_id_var_is_restored_when_app_raises() -> None:
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("erro de teste")

    async def call() -> None:
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            await c.get("/boom", headers={HEADER_NAME: "temp-id"})

    before = request_id_var.get()
    asyncio.run(call())

    assert request_id_var.get() == before


async def test_non_http_scope_passes_through() -> None:
    seen: list[str] = []

    async def inner(scope: dict[str, str], receive: object, send: object) -> None:
        seen.append(scope["type"])

    middleware = RequestIdMiddleware(inner)  # type: ignore[arg-type]
    await middleware({"type": "lifespan"}, None, None)  # type: ignore[arg-type]

    assert seen == ["lifespan"]


async def test_request_log_carries_the_request_id(
    log_lines: list[dict[str, str]],
) -> None:
    async with make_client() as client:
        await client.get("/echo", headers={HEADER_NAME: "log-id-1"})

    assert [line["request_id"] for line in log_lines] == ["log-id-1"]


async def test_concurrent_requests_keep_their_own_id(
    log_lines: list[dict[str, str]],
) -> None:
    sent = [f"id-{n}" for n in range(30)]

    async with make_client() as client:
        # Metade com id próprio e metade sem, todas ao mesmo tempo.
        responses = await asyncio.gather(
            *(
                client.get("/echo", headers={HEADER_NAME: value})
                for value in sent[:15]
            ),
            *(client.get("/echo") for _ in range(15)),
        )

    for value, response in zip(sent[:15], responses[:15], strict=True):
        assert response.headers[HEADER_NAME] == value
        assert response.json() == {"request_id": value, "after": value}
    generated = [r.headers[HEADER_NAME] for r in responses[15:]]
    assert len(set(generated)) == 15
    for response in responses[15:]:
        body = response.json()
        assert body["request_id"] == body["after"] == response.headers[HEADER_NAME]
    # Cada linha de log carrega o id da sua própria requisição.
    assert sorted(line["request_id"] for line in log_lines) == sorted(
        [*sent[:15], *generated]
    )


# Property 12: Escopo e propagação do `request_id`
# Validates: Requirement 7.10
@settings(max_examples=100, deadline=None)
@given(
    value=st.one_of(
        st.from_regex(VALID, fullmatch=True),
        st.text(alphabet=st.characters(codec="latin-1")),
    )
)
def test_header_value_is_reused_only_when_valid(value: str) -> None:
    before = request_id_var.get()

    response = asyncio.run(get_echo(value.encode("latin-1")))

    returned = response.headers[HEADER_NAME]
    assert response.json()["request_id"] == returned
    if VALID.fullmatch(value):
        assert returned == value
    else:
        assert GENERATED.fullmatch(returned)
        if value:
            # Compara com os ids devolvidos (cabecalho e corpo), nao com o texto
            # inteiro: o JSON do eco pode conter o mesmo caractere (ex.: ",").
            assert value not in returned
            assert value not in response.json()["after"]
    # Fora da requisição, a variável volta ao valor anterior.
    assert request_id_var.get() == before
