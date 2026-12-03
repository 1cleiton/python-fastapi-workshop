"""Testes dos erros da API: mapeamento, OpenAPI e ausencia de vazamento."""
import asyncio
import json
import logging
import string
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any, get_args

import httpx
import pytest
import respx
from fastapi import FastAPI
from hypothesis import given, settings
from hypothesis import strategies as st

from app.api.deps import get_provider
from app.api.errors import ERROR_MAP
from app.core.config import Settings
from app.core.log_formatter import JsonLogFormatter
from app.main import create_app
from app.providers.base import CompletionResult, ErrorCategory, LLMError, LLMProvider
from app.providers.factory import build_provider
from app.providers.fake import FakeProvider
from app.providers.gemini import GEMINI_BASE_URL
from app.services.summary import SummaryService

CATEGORIES: tuple[ErrorCategory, ...] = get_args(ErrorCategory)

# Tabela escrita de forma independente da implementacao.
EXPECTED_STATUS: dict[str, int] = {"rate_limit": 429, "upstream": 502, "timeout": 504}

WORDS = st.text(alphabet=string.ascii_letters + string.digits, min_size=8, max_size=24)
# Prefixos distintos evitam colisao com o texto fixo de logs e mensagens.
INPUT_TEXTS = WORDS.map("zq9-{}".format)
API_KEYS = WORDS.map("kk7-{}".format)
DETAILS = WORDS.map("dd5-{}".format)


class RaisingProvider:
    """Provider que sempre falha com a categoria e o detalhe dados."""

    name = "raising"
    model = "raising"

    def __init__(self, category: ErrorCategory, detail: str = "") -> None:
        self._category = category
        self._detail = detail

    async def complete(self, text: str, max_words: int) -> CompletionResult:
        raise LLMError(self._category, self._detail, status_code=503)


class ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@contextmanager
def captured_logs() -> Iterator[list[logging.LogRecord]]:
    """Captura tudo o que chega ao logger raiz, sem a fixture `caplog` (Hypothesis)."""
    handler = ListHandler()
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        yield handler.records
    finally:
        root.removeHandler(handler)


def log_texts(records: list[logging.LogRecord]) -> list[str]:
    """Linha JSON de cada log e tambem todos os atributos do registro."""
    formatter = JsonLogFormatter("test", "test")
    return [formatter.format(r) + repr(r.__dict__) for r in records]


def build_test_app(provider: LLMProvider, **overrides: Any) -> FastAPI:
    """App com `Settings` em memoria e o provider trocado por `dependency_overrides`."""
    app = create_app(
        Settings(_env_file=None, service_name="test", environment="test", **overrides)
    )
    app.dependency_overrides[get_provider] = lambda: provider
    return app


async def post_summary(app: FastAPI, text: str) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/summaries", json={"text": text, "max_words": 10})


# --- Property 6 e mapeamento por categoria ------------------------------------


@pytest.mark.parametrize("category", CATEGORIES)
async def test_each_llm_error_category_maps_to_status_and_error_code(
    client: httpx.AsyncClient,
    use_provider: Callable[[LLMProvider], None],
    category: ErrorCategory,
) -> None:
    use_provider(FakeProvider(fail_with=category))

    response = await client.post("/summaries", json={"text": "Some text."})

    assert response.status_code == EXPECTED_STATUS[category]
    body = response.json()
    assert list(body) == ["error_code", "message"]
    assert body["error_code"] == category
    assert isinstance(body["message"], str)
    assert body["message"]


def test_error_map_covers_every_category() -> None:
    assert set(ERROR_MAP) == set(CATEGORIES)
    assert {c: spec.status_code for c, spec in ERROR_MAP.items()} == EXPECTED_STATUS


# Property 6: Mapeamento de erros
# Validates: Requirements 8.2, 8.4
@settings(max_examples=100, deadline=None)
@given(
    category=st.sampled_from(CATEGORIES),
    text=INPUT_TEXTS,
    key=API_KEYS,
    detail=DETAILS,
)
def test_llm_error_is_mapped_without_leaking_input_key_or_detail(
    category: ErrorCategory, text: str, key: str, detail: str
) -> None:
    # O detalhe e um segredo proposital: a resposta nunca deve le-lo.
    leaky_detail = f"{detail} {text} {key}"
    app = build_test_app(RaisingProvider(category, leaky_detail), api_key=key)

    async def scenario() -> httpx.Response:
        async with app.router.lifespan_context(app):
            return await post_summary(app, text)

    response = asyncio.run(scenario())

    assert response.status_code == ERROR_MAP[category].status_code
    assert response.status_code == EXPECTED_STATUS[category]
    body = response.json()
    assert body["error_code"] == category
    assert isinstance(body["message"], str)
    assert body["message"]
    for forbidden in (text, key, detail):
        assert forbidden not in response.text


# --- OpenAPI ------------------------------------------------------------------


async def test_openapi_documents_success_and_error_responses(
    client: httpx.AsyncClient,
) -> None:
    schema = (await client.get("/openapi.json")).json()
    responses = schema["paths"]["/summaries"]["post"]["responses"]

    assert {"200", "422", "429", "502", "504"} <= set(responses)

    def model_name(status: str) -> str:
        content = responses[status]["content"]["application/json"]
        return str(content["schema"]["$ref"]).rsplit("/", 1)[-1]

    assert model_name("200") == "SummaryResponse"
    assert model_name("422") == "HTTPValidationError"
    for status in ("429", "502", "504"):
        assert model_name(status) == "ErrorResponse"


# --- Property 10 --------------------------------------------------------------

SCENARIOS = ("ok", *CATEGORIES)


def configure_gemini(route: respx.Route, scenario: str, key: str) -> None:
    """Simula a API do Gemini; os erros do Google chegam a ecoar a chave."""
    google_error = {"error": {"status": "BROKEN", "message": f"bad key {key}"}}
    if scenario == "ok":
        output = json.dumps({"summary": "A short summary.", "justification": None})
        route.respond(
            200,
            json={"candidates": [{"content": {"parts": [{"text": output}]}}]},
        )
    elif scenario == "rate_limit":
        route.respond(429, json=google_error)
    elif scenario == "upstream":
        route.respond(500, json=google_error)
    else:
        route.mock(side_effect=httpx.ReadTimeout("read timed out"))


# Property 10: Ausencia de vazamento em logs, respostas e `repr`
# Validates: Requirements 8.4, 12.8, 13.2, 13.4
@settings(max_examples=100, deadline=None)
@given(scenario=st.sampled_from(SCENARIOS), text=INPUT_TEXTS, key=API_KEYS)
def test_no_log_response_or_repr_contains_the_input_text_or_the_key(
    scenario: str, text: str, key: str
) -> None:
    app_settings = Settings(
        _env_file=None,
        service_name="test",
        environment="test",
        llm_provider="gemini",
        api_key=key,
        model="gemini-test-model",
    )
    url = f"{GEMINI_BASE_URL}/models/{app_settings.model}:generateContent"
    reprs: list[str] = [repr(app_settings), str(app_settings)]

    async def run() -> httpx.Response:
        app = create_app(app_settings)
        async with app.router.lifespan_context(app):
            response = await post_summary(app, text)
            # Mesma chamada direto no provider, para inspecionar resultado ou erro.
            provider = build_provider(app_settings, app.state.http_client)
            reprs.extend([repr(provider), repr(SummaryService(provider))])
            try:
                result = await provider.complete(text, 10)
            except LLMError as exc:
                trace = "".join(traceback.format_exception(exc))
                reprs.extend([repr(exc), str(exc), trace])
            else:
                assert isinstance(result, CompletionResult)
                reprs.append(repr(result))
        return response

    with captured_logs() as records, respx.mock() as mock:
        configure_gemini(mock.post(url), scenario, key)
        response = asyncio.run(run())

    if scenario == "ok":
        assert response.status_code == 200
    else:
        assert response.status_code == EXPECTED_STATUS[scenario]
        assert text not in response.text
        # Sem isto, o teste passaria mesmo se nada fosse registrado.
        errors = [r for r in records if r.levelno == logging.ERROR]
        assert [getattr(r, "error_category", None) for r in errors] == [scenario]

    outputs = [
        response.text,
        json.dumps(dict(response.headers)),
        *reprs,
        *log_texts(records),
    ]
    for output in outputs:
        assert key not in output
    for output in [*reprs, *log_texts(records)]:
        assert text not in output
