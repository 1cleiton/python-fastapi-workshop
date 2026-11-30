"""Testes do GeminiProvider e do prompt, com `respx` e sem rede."""

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import pytest
import respx
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import SecretStr

from app.providers.base import CompletionResult, LLMError
from app.providers.gemini import GEMINI_BASE_URL, MAX_DETAIL_CHARS, GeminiProvider
from app.providers.prompts import build_system_prompt
from app.schemas.llm import LLM_RESPONSE_SCHEMA, LLMOutput
from app.schemas.summary import SummaryResponse

API_KEY = "test-key-123"
MODEL = "test-model"
URL = f"{GEMINI_BASE_URL}/models/{MODEL}:generateContent"
INPUT_TEXT = "texto-de-entrada-unico-xyz"


def candidate_body(text: str | None, **extra: Any) -> dict[str, Any]:
    """Corpo 2xx do Gemini com um candidato; `text=None` omite os candidatos."""
    body: dict[str, Any] = {}
    if text is not None:
        body["candidates"] = [
            {"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}
        ]
    body.update(extra)
    return body


def llm_text(
    summary: str = "A short summary.", justification: str | None = None
) -> str:
    return json.dumps({"summary": summary, "justification": justification})


@pytest.fixture
def gemini_api() -> Iterator[respx.Route]:
    """Rota simulada do `generateContent`; nenhuma chamada sai para a rede."""
    with respx.mock() as mock:
        yield mock.post(URL)


@pytest.fixture
async def provider() -> AsyncIterator[GeminiProvider]:
    async with httpx.AsyncClient() as client:
        yield GeminiProvider(client, SecretStr(API_KEY), MODEL)


# --- Sucesso -----------------------------------------------------------------


async def test_success_returns_output_and_tokens(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    body = candidate_body(
        llm_text("Resumo curto.", "Limite apertado."),
        usageMetadata={"promptTokenCount": 12, "candidatesTokenCount": 5},
    )
    gemini_api.respond(200, json=body)

    result = await provider.complete(INPUT_TEXT, 20)

    assert result == CompletionResult(
        output=LLMOutput(summary="Resumo curto.", justification="Limite apertado."),
        input_tokens=12,
        output_tokens=5,
    )
    assert provider.name == "gemini"
    assert provider.model == MODEL


async def test_success_with_null_justification_and_no_usage(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    gemini_api.respond(200, json=candidate_body(llm_text()))

    result = await provider.complete(INPUT_TEXT, 20)

    assert result.output.justification is None
    assert result.input_tokens is None
    assert result.output_tokens is None


# --- Payload e chave ---------------------------------------------------------


async def test_payload_requests_structured_json_output(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    gemini_api.respond(200, json=candidate_body(llm_text()))

    await provider.complete(INPUT_TEXT, 37)

    payload = json.loads(gemini_api.calls.last.request.content)
    config = payload["generationConfig"]
    assert config["responseMimeType"] == "application/json"
    assert config["responseSchema"] == LLM_RESPONSE_SCHEMA
    system_text = payload["systemInstruction"]["parts"][0]["text"]
    assert system_text == build_system_prompt(37)
    assert payload["contents"][0]["role"] == "user"
    assert payload["contents"][0]["parts"][0]["text"] == INPUT_TEXT
    # O texto do usuario vai so em `contents`, nunca no prompt de sistema.
    assert INPUT_TEXT not in system_text


async def test_api_key_is_only_in_header(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    gemini_api.respond(200, json=candidate_body(llm_text()))

    await provider.complete(INPUT_TEXT, 20)

    request = gemini_api.calls.last.request
    assert request.headers["x-goog-api-key"] == API_KEY
    assert API_KEY not in str(request.url)
    assert API_KEY not in request.content.decode()
    assert request.url.query == b""


# --- Falhas HTTP -------------------------------------------------------------


async def test_429_becomes_rate_limit(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    error = {"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota"}}
    gemini_api.respond(429, json=error)

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "rate_limit"
    assert info.value.status_code == 429
    assert "RESOURCE_EXHAUSTED" in info.value.detail


@pytest.mark.parametrize("status", [400, 401, 403, 404, 500, 502, 503])
async def test_other_error_statuses_become_upstream(
    gemini_api: respx.Route, provider: GeminiProvider, status: int
) -> None:
    error = {"error": {"status": "INVALID_ARGUMENT", "message": "bad request"}}
    gemini_api.respond(status, json=error)

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "upstream"
    assert info.value.status_code == status


async def test_error_body_that_is_not_json_becomes_upstream(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    gemini_api.respond(502, content=b"<html>bad gateway</html>")

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "upstream"
    assert info.value.status_code == 502


async def test_api_key_echoed_by_google_is_redacted_and_detail_is_capped(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    message = f"invalid key {API_KEY} " + "x" * 1000
    gemini_api.respond(400, json={"error": {"status": "BAD", "message": message}})

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert API_KEY not in info.value.detail
    assert len(info.value.detail) <= MAX_DETAIL_CHARS


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectTimeout])
async def test_timeout_becomes_timeout(
    gemini_api: respx.Route, provider: GeminiProvider, error: type[Exception]
) -> None:
    gemini_api.mock(side_effect=error("too slow"))

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "timeout"
    assert info.value.status_code is None
    assert isinstance(info.value.__cause__, error)


async def test_connection_error_becomes_upstream(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    gemini_api.mock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "upstream"


# --- Corpo 2xx invalido ------------------------------------------------------


async def test_2xx_body_that_is_not_json_becomes_upstream(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    gemini_api.respond(200, content=b"not json at all")

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "upstream"


async def test_candidate_text_that_is_not_json_becomes_upstream(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    gemini_api.respond(200, json=candidate_body("this is plain prose"))

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "upstream"


@pytest.mark.parametrize(
    "candidate_text",
    [
        "{}",
        '{"justification": null}',
        '{"summary": 123, "justification": null}',
        '{"summary": "", "justification": null}',
        '{"summary": "ok", "justification": ["a"]}',
        "[]",
        "null",
    ],
)
async def test_json_outside_the_schema_becomes_upstream(
    gemini_api: respx.Route, provider: GeminiProvider, candidate_text: str
) -> None:
    gemini_api.respond(200, json=candidate_body(candidate_text))

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "upstream"


async def test_validation_detail_does_not_include_the_received_value(
    gemini_api: respx.Route, provider: GeminiProvider
) -> None:
    leaked = "valor-sensivel-do-resumo"
    text = json.dumps({"summary": 123, "justification": leaked})
    gemini_api.respond(200, json=candidate_body(text))

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert leaked not in info.value.detail
    assert "summary" in info.value.detail


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"candidates": []},
        {"promptFeedback": {"blockReason": "SAFETY"}},
        {"candidates": [{"finishReason": "SAFETY"}]},
        {"candidates": [{"content": {"parts": []}, "finishReason": "MAX_TOKENS"}]},
    ],
)
async def test_response_without_candidate_text_becomes_upstream(
    gemini_api: respx.Route, provider: GeminiProvider, body: dict[str, Any]
) -> None:
    gemini_api.respond(200, json=body)

    with pytest.raises(LLMError) as info:
        await provider.complete(INPUT_TEXT, 20)

    assert info.value.category == "upstream"


# --- Prompt (Requirement 4.4 / 3.3) ------------------------------------------


@pytest.mark.parametrize("max_words", [5, 40, 200])
def test_system_prompt_has_limit_and_justification_rules(max_words: int) -> None:
    prompt = build_system_prompt(max_words)

    assert str(max_words) in prompt
    assert "justification" in prompt
    assert "null" in prompt


def test_system_prompt_asks_for_complete_sentence_and_limited_justification() -> None:
    prompt = build_system_prompt(10)

    assert "frase completa" in prompt
    assert "títulos" in prompt
    assert "palavras-chave" in prompt
    assert "nunca o ultrapasse" in prompt
    assert "pontos principais" in prompt
    assert "ficar de fora" in prompt


# Property 7: Robustez do parser do Gemini
# Validates: Requirements 4.3, 4.4
json_values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text(max_size=20),
    lambda children: st.lists(children, max_size=3)
    | st.dictionaries(st.text(max_size=8), children, max_size=3),
    max_leaves=10,
)
llm_like = st.fixed_dictionaries(
    {"summary": json_values | st.text(min_size=1, max_size=20)},
    optional={"justification": json_values | st.none() | st.text(max_size=20)},
)
candidate_texts = st.one_of(
    json_values.map(json.dumps),
    llm_like.map(json.dumps),
    st.text(max_size=40),
)
body_contents = st.one_of(
    json_values.map(lambda value: json.dumps(value).encode()),
    st.binary(max_size=60),
    candidate_texts.map(lambda text: json.dumps(candidate_body(text)).encode()),
    st.builds(
        lambda candidates, usage: json.dumps(
            {"candidates": candidates, "usageMetadata": usage}
        ).encode(),
        json_values,
        json_values,
    ),
)


@settings(max_examples=100, deadline=None)
@given(content=body_contents, status=st.sampled_from([200, 201, 202]))
def test_arbitrary_2xx_body_yields_valid_output_or_upstream_error(
    content: bytes, status: int
) -> None:
    async def call() -> CompletionResult | LLMError:
        async with httpx.AsyncClient() as client:
            provider = GeminiProvider(client, SecretStr(API_KEY), MODEL)
            try:
                return await provider.complete(INPUT_TEXT, 20)
            except LLMError as exc:
                return exc

    # respx.mock dentro do corpo evita fixtures com escopo de funcao no Hypothesis.
    with respx.mock() as mock:
        mock.post(URL).respond(status, content=content)
        outcome = asyncio.run(call())

    if isinstance(outcome, LLMError):
        assert outcome.category == "upstream"
    else:
        assert isinstance(outcome.output, LLMOutput)
        assert outcome.output.summary
        assert outcome.input_tokens is None or isinstance(outcome.input_tokens, int)
        assert outcome.output_tokens is None or isinstance(outcome.output_tokens, int)


# Property 8: Schema do Gemini, `LLMOutput` e `SummaryResponse` em sincronia
# Validates: Requirement 4.2
def test_response_schema_matches_llm_output_fields() -> None:
    properties = LLM_RESPONSE_SCHEMA["properties"]
    output_fields = list(LLMOutput.model_fields)

    assert set(properties) == set(output_fields)
    assert set(LLM_RESPONSE_SCHEMA["required"]) == set(output_fields)
    assert LLM_RESPONSE_SCHEMA["propertyOrdering"] == output_fields
    assert LLM_RESPONSE_SCHEMA["type"] == "OBJECT"


def test_response_schema_types_and_nullability_match_llm_output() -> None:
    properties = LLM_RESPONSE_SCHEMA["properties"]
    fields = LLMOutput.model_fields

    assert fields["summary"].annotation is str
    assert properties["summary"] == {"type": "STRING"}
    assert fields["justification"].annotation == (str | None)
    assert properties["justification"] == {"type": "STRING", "nullable": True}


def test_response_schema_fields_exist_in_summary_response() -> None:
    schema_fields = set(LLM_RESPONSE_SCHEMA["properties"])

    assert schema_fields <= set(SummaryResponse.model_fields)
    # O schema nao pede campos que a aplicacao preenche sozinha.
    assert schema_fields.isdisjoint({"text", "max_words", "word_count", "provider"})


@settings(max_examples=100)
@given(
    summary=st.text(min_size=1, max_size=40),
    justification=st.none() | st.text(max_size=40),
)
def test_dumped_llm_output_has_every_required_schema_key(
    summary: str, justification: str | None
) -> None:
    dumped = LLMOutput(summary=summary, justification=justification).model_dump()

    assert set(LLM_RESPONSE_SCHEMA["required"]) <= set(dumped)
    assert set(dumped) == set(LLM_RESPONSE_SCHEMA["properties"])
