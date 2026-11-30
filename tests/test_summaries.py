"""Testes de POST /summaries (Step 3): sucesso com FakeProvider e 422 sem provider."""
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.providers.base import CompletionResult, LLMProvider
from app.providers.fake import FakeProvider

SIX_FIELDS = ["text", "summary", "max_words", "word_count", "provider", "justification"]
EIGHT_WORDS = "one two three four five six seven eight"


class SpyProvider:
    """Provider espião: registra as chamadas e delega ao FakeProvider."""

    name = "fake"
    model = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []
        self._inner = FakeProvider()

    async def complete(self, text: str, max_words: int) -> CompletionResult:
        self.calls.append((text, max_words))
        return await self._inner.complete(text, max_words)


@pytest.fixture
def spy(use_provider: Callable[[LLMProvider], None]) -> SpyProvider:
    provider = SpyProvider()
    use_provider(provider)
    return provider


async def test_summary_success_returns_the_six_fields(
    client: httpx.AsyncClient, spy: SpyProvider
) -> None:
    response = await client.post(
        "/summaries", json={"text": f"  {EIGHT_WORDS}  ", "max_words": 5}
    )

    assert response.status_code == 200
    body = response.json()
    assert list(body) == SIX_FIELDS
    assert body["text"] == EIGHT_WORDS
    assert body["summary"] == "one two three four five"
    assert body["max_words"] == 5
    assert body["word_count"] == 5
    assert body["provider"] == "fake"
    # O FakeProvider explica o corte; o texto exato da frase nao importa aqui.
    assert isinstance(body["justification"], str)
    assert body["justification"]
    assert spy.calls == [(EIGHT_WORDS, 5)]


async def test_summary_without_cut_has_null_justification(
    client: httpx.AsyncClient, spy: SpyProvider
) -> None:
    response = await client.post(
        "/summaries", json={"text": "Short text.", "max_words": 10}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["summary"] == "Short text."
    assert body["word_count"] == 2
    assert body["justification"] is None


async def test_summary_uses_default_max_words(
    client: httpx.AsyncClient, spy: SpyProvider
) -> None:
    response = await client.post("/summaries", json={"text": "Some text."})

    assert response.status_code == 200
    assert response.json()["max_words"] == 40
    assert spy.calls == [("Some text.", 40)]


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"text": ""}, id="empty-text"),
        pytest.param({"text": "   \n\t "}, id="whitespace-only-text"),
        pytest.param({"text": "x" * 5001}, id="text-too-long"),
        pytest.param({"text": "ok", "max_words": 4}, id="max-words-below-limit"),
        pytest.param({"text": "ok", "max_words": 201}, id="max-words-above-limit"),
        pytest.param({"max_words": 10}, id="missing-text"),
    ],
)
async def test_summary_rejects_invalid_input_without_calling_provider(
    client: httpx.AsyncClient, spy: SpyProvider, payload: dict[str, Any]
) -> None:
    response = await client.post("/summaries", json=payload)

    assert response.status_code == 422
    assert spy.calls == []
