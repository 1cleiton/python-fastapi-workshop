"""Testes do SummaryService com um provider stub, sem rede."""

import asyncio
import logging
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.log_formatter import EXTRA_LOG_FIELDS
from app.providers.base import CompletionResult, ErrorCategory, LLMError
from app.schemas.llm import LLMOutput
from app.schemas.summary import SummaryResponse
from app.services.summary import SummaryService

SERVICE_LOGGER = "app.services.summary"
INPUT_TEXT = "secret-input-text about bicycles and gardens"
SUMMARY_TEXT = "secret-summary-text about bikes"


class StubProvider:
    """Provider mínimo: devolve um resultado fixo ou levanta o erro dado."""

    name = "stub"
    model = "stub-model"

    def __init__(
        self,
        summary: str = SUMMARY_TEXT,
        justification: str | None = None,
        error: LLMError | None = None,
    ) -> None:
        self._result = CompletionResult(
            output=LLMOutput(summary=summary, justification=justification),
            input_tokens=7,
            output_tokens=3,
        )
        self._error = error
        self.calls: list[tuple[str, int]] = []

    async def complete(self, text: str, max_words: int) -> CompletionResult:
        self.calls.append((text, max_words))
        if self._error is not None:
            raise self._error
        return self._result


class ListHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@contextmanager
def captured_logs() -> Iterator[list[logging.LogRecord]]:
    """Captura os logs do serviço sem a fixture `caplog` (função), para Hypothesis."""
    handler = ListHandler()
    target = logging.getLogger(SERVICE_LOGGER)
    previous_level = target.level
    target.setLevel(logging.DEBUG)
    target.addHandler(handler)
    try:
        yield handler.records
    finally:
        target.removeHandler(handler)
        target.setLevel(previous_level)


def summarize(provider: StubProvider, text: str, max_words: int) -> SummaryResponse:
    return asyncio.run(SummaryService(provider).summarize(text, max_words))


def by_level(records: list[logging.LogRecord], level: int) -> list[logging.LogRecord]:
    return [record for record in records if record.levelno == level]


def extras(record: logging.LogRecord) -> dict[str, object]:
    """Campos passados em `extra`: tudo que não é atributo padrão do LogRecord."""
    standard = set(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}
    return {key: value for key, value in record.__dict__.items() if key not in standard}


def rendered(records: list[logging.LogRecord]) -> str:
    """Mensagem e campos extras de todos os registros, para buscar vazamentos."""
    return " ".join(f"{record.getMessage()} {extras(record)}" for record in records)


def assert_only_allowed_extras(records: list[logging.LogRecord]) -> None:
    for record in records:
        assert set(extras(record)) <= set(EXTRA_LOG_FIELDS)


# Palavras ASCII, para que `split()` e a junção por espaço sejam inversas.
words = st.text(alphabet="abcdefghij", min_size=1, max_size=8)
padding = st.text(alphabet=" \t\n", max_size=3)
# Texto com pelo menos um caractere visível, sem espaços nas pontas.
trimmed = (
    st.text(alphabet="klmnop ", min_size=1, max_size=40).map(str.strip).filter(bool)
)


# Property 3: O resumo nunca é truncado
# Validates: Requirements 2.4, 2.5, 3.2
@settings(max_examples=100, deadline=None)
@given(
    summary_words=st.lists(words, min_size=1, max_size=80),
    left=padding,
    right=padding,
    max_words=st.integers(min_value=5, max_value=200),
    text=trimmed,
)
def test_summary_is_never_truncated(
    summary_words: list[str], left: str, right: str, max_words: int, text: str
) -> None:
    raw_summary = left + " ".join(summary_words) + right
    provider = StubProvider(summary=raw_summary)

    response = summarize(provider, text, max_words)

    assert response.summary == raw_summary.strip()
    assert response.word_count == len(response.summary.split())
    assert response.word_count == len(summary_words)
    assert response.text == text
    assert response.max_words == max_words
    assert response.provider == provider.name
    assert provider.calls == [(text, max_words)]


# Property 4: Aviso de limite excedido
# Validates: Requirement 3.5
@settings(max_examples=100, deadline=None)
@given(
    summary_words=st.lists(words, min_size=1, max_size=80),
    max_words=st.integers(min_value=5, max_value=200),
)
def test_warning_is_logged_only_above_the_limit(
    summary_words: list[str], max_words: int
) -> None:
    summary = " ".join(summary_words)
    provider = StubProvider(summary=summary)

    with captured_logs() as records:
        summarize(provider, INPUT_TEXT, max_words)

    warnings = by_level(records, logging.WARNING)
    if len(summary_words) > max_words:
        assert len(warnings) == 1
        assert warnings[0].__dict__["word_count"] == len(summary_words)
        assert warnings[0].__dict__["max_words"] == max_words
        assert summary not in rendered(warnings)
    else:
        assert warnings == []


# Property 5: Normalização de `justification`
# Validates: Requirement 3.7
@settings(max_examples=100, deadline=None)
@given(blank=st.text(alphabet=" \t\n\r", max_size=6))
def test_blank_justification_becomes_none(blank: str) -> None:
    response = summarize(StubProvider(justification=blank), INPUT_TEXT, 40)

    assert response.justification is None


@settings(max_examples=100, deadline=None)
@given(
    core=trimmed,
    left=padding,
    right=padding,
)
def test_filled_justification_is_stripped(core: str, left: str, right: str) -> None:
    provider = StubProvider(justification=left + core + right)

    response = summarize(provider, INPUT_TEXT, 40)

    assert response.justification == core


def test_response_has_the_six_contract_fields_in_order() -> None:
    response = summarize(StubProvider(), INPUT_TEXT, 40)

    assert list(response.model_dump()) == [
        "text",
        "summary",
        "max_words",
        "word_count",
        "provider",
        "justification",
    ]


async def test_summary_above_limit_is_returned_untouched_with_one_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = StubProvider(summary="one two three four five six seven")
    caplog.set_level(logging.DEBUG, logger=SERVICE_LOGGER)

    response = await SummaryService(provider).summarize(INPUT_TEXT, 5)

    assert response.summary == "one two three four five six seven"
    assert response.word_count == 7
    assert len(provider.calls) == 1
    warnings = by_level(caplog.records, logging.WARNING)
    assert len(warnings) == 1
    assert warnings[0].getMessage() == "Summary exceeded the word limit"
    assert_only_allowed_extras(warnings)
    assert "one two three" not in rendered(warnings)


async def test_success_logs_info_with_metadata_only(
    caplog: pytest.LogCaptureFixture,
) -> None:
    provider = StubProvider()
    caplog.set_level(logging.DEBUG, logger=SERVICE_LOGGER)

    await SummaryService(provider).summarize(INPUT_TEXT, 40)

    assert len(provider.calls) == 1
    assert by_level(caplog.records, logging.ERROR) == []
    assert by_level(caplog.records, logging.WARNING) == []
    (record,) = by_level(caplog.records, logging.INFO)
    assert record.name == SERVICE_LOGGER
    assert record.getMessage() == "LLM call completed"
    fields = record.__dict__
    assert fields["provider"] == "stub"
    assert fields["model"] == "stub-model"
    assert fields["input_tokens"] == 7
    assert fields["output_tokens"] == 3
    assert fields["word_count"] == 3
    assert fields["latency_ms"] >= 0
    assert_only_allowed_extras(caplog.records)
    output = rendered(caplog.records)
    assert INPUT_TEXT not in output
    assert "secret-input-text" not in output
    assert "secret-summary-text" not in output


@pytest.mark.parametrize(
    "category", ["rate_limit", "upstream", "timeout"]
)
async def test_provider_failure_logs_error_and_reraises(
    category: ErrorCategory, caplog: pytest.LogCaptureFixture
) -> None:
    error = LLMError(category, detail="upstream said no", status_code=503)
    provider = StubProvider(error=error)
    caplog.set_level(logging.DEBUG, logger=SERVICE_LOGGER)

    with pytest.raises(LLMError) as excinfo:
        await SummaryService(provider).summarize(INPUT_TEXT, 40)

    assert excinfo.value is error
    assert len(provider.calls) == 1
    assert by_level(caplog.records, logging.INFO) == []
    (record,) = by_level(caplog.records, logging.ERROR)
    assert record.getMessage() == "LLM call failed"
    fields = record.__dict__
    assert fields["provider"] == "stub"
    assert fields["model"] == "stub-model"
    assert fields["error_category"] == category
    assert fields["upstream_status"] == 503
    assert fields["error_detail"] == "upstream said no"
    assert fields["latency_ms"] >= 0
    assert_only_allowed_extras(caplog.records)
    output = rendered(caplog.records)
    assert INPUT_TEXT not in output
    assert "secret-input-text" not in output
