"""Testes do FakeProvider, isolado: sem rede e sem chave."""

import asyncio
import socket
from typing import get_args

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.providers.base import CompletionResult, ErrorCategory, LLMError
from app.providers.fake import TRUNCATION_NOTE, FakeProvider

CATEGORIES = get_args(ErrorCategory)
TEXT = "one two three four five"


def test_identity() -> None:
    provider = FakeProvider()

    assert provider.name == "fake"
    assert provider.model == "fake"


async def test_text_within_limit_is_kept_without_justification() -> None:
    result = await FakeProvider().complete(TEXT, 5)

    assert result.output.summary == TEXT
    assert result.output.justification is None
    assert result.input_tokens == 5
    assert result.output_tokens == 5


async def test_text_above_limit_is_cut_with_justification() -> None:
    result = await FakeProvider().complete(TEXT, 2)

    assert result.output.summary == "one two"
    assert result.output.justification == TRUNCATION_NOTE
    assert "simulated" in TRUNCATION_NOTE.lower()
    assert "truncated" in TRUNCATION_NOTE.lower()
    assert result.input_tokens == 5
    assert result.output_tokens == 2


async def test_extra_whitespace_is_collapsed_between_words() -> None:
    result = await FakeProvider().complete("  one \n\t two   three ", 2)

    assert result.output.summary == "one two"


async def test_same_input_gives_same_result() -> None:
    provider = FakeProvider()

    assert await provider.complete(TEXT, 3) == await provider.complete(TEXT, 3)


@pytest.mark.parametrize("category", CATEGORIES)
async def test_configured_failure_raises_requested_category(
    category: ErrorCategory,
) -> None:
    with pytest.raises(LLMError) as excinfo:
        await FakeProvider(fail_with=category).complete(TEXT, 3)

    assert excinfo.value.category == category
    assert excinfo.value.detail == "simulated failure"
    assert TEXT not in repr(excinfo.value)


async def test_complete_uses_no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("FakeProvider must not open network connections")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)

    result = await FakeProvider().complete(TEXT, 2)

    assert result.output.summary == "one two"


# Property 13: FakeProvider determinístico
# Validates: Requirements 5.3, 5.4
# Palavras ASCII, para que `split()` e a junção por espaço sejam inversas.
words_text = st.lists(
    st.text(alphabet="abcdefghij", min_size=1, max_size=8), min_size=1, max_size=40
).map(" ".join)


def run_complete(provider: FakeProvider, text: str, max_words: int) -> CompletionResult:
    return asyncio.run(provider.complete(text, max_words))


@settings(max_examples=100, deadline=None)
@given(text=words_text, max_words=st.integers(min_value=1, max_value=60))
def test_fake_provider_is_deterministic_and_cuts_by_words(
    text: str, max_words: int
) -> None:
    provider = FakeProvider()

    first = run_complete(provider, text, max_words)
    second = run_complete(provider, text, max_words)

    total_words = len(text.split())
    summary_words = first.output.summary.split()
    assert first == second
    assert len(summary_words) <= max_words
    assert summary_words == text.split()[:max_words]
    assert (first.output.justification is not None) == (total_words > max_words)
    assert first.input_tokens == total_words
    assert first.output_tokens == len(summary_words)


@settings(max_examples=100, deadline=None)
@given(
    category=st.sampled_from(CATEGORIES),
    text=words_text,
    max_words=st.integers(min_value=1, max_value=60),
)
def test_fake_provider_fails_with_requested_category(
    category: ErrorCategory, text: str, max_words: int
) -> None:
    with pytest.raises(LLMError) as excinfo:
        run_complete(FakeProvider(fail_with=category), text, max_words)

    assert excinfo.value.category == category
