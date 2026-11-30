"""Testes do ``JsonLogFormatter``: linha JSON, traceback e campos extras."""

import json
import logging
import math
import sys
from collections.abc import Iterator
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.log_formatter import EXTRA_LOG_FIELDS, JsonLogFormatter
from app.core.request_id import request_id_var

FIXED_FIELDS = {
    "timestamp",
    "level",
    "logger",
    "message",
    "service",
    "environment",
    "request_id",
}


def make_record(
    msg: str = "hello",
    args: tuple[Any, ...] = (),
    extra: dict[str, Any] | None = None,
    exc_info: Any = None,
    level: int = logging.INFO,
) -> logging.LogRecord:
    """Cria um ``LogRecord`` com campos extras, como ``logger.info(extra=...)``."""
    return logging.getLogger("test.logger").makeRecord(
        "test.logger", level, __file__, 1, msg, args, exc_info, extra=extra
    )


def render(record: logging.LogRecord) -> str:
    return JsonLogFormatter("svc", "test").format(record)


def _reject_constant(name: str) -> None:
    raise AssertionError(f"invalid JSON constant: {name}")


def parse(line: str) -> dict[str, Any]:
    """Lê a linha rejeitando NaN e infinito, que não existem em JSON válido."""
    parsed: dict[str, Any] = json.loads(line, parse_constant=_reject_constant)
    return parsed


@pytest.fixture
def request_id() -> Iterator[None]:
    token = request_id_var.set("req-123")
    try:
        yield
    finally:
        request_id_var.reset(token)


extras_strategy = st.fixed_dictionaries(
    {},
    optional={
        name: st.one_of(
            st.text(),
            st.integers(min_value=-(2**53), max_value=2**53),
            st.floats(allow_nan=True, allow_infinity=True),
            st.booleans(),
        )
        for name in EXTRA_LOG_FIELDS
    },
)


# Property 11: Formato do log
# Validates: Requirement 9.7
@settings(max_examples=100)
@given(
    message=st.text(),
    argument=st.text(),
    extra=extras_strategy,
    level=st.sampled_from([logging.DEBUG, logging.INFO, logging.ERROR]),
)
def test_format_is_one_valid_json_line(
    message: str, argument: str, extra: dict[str, Any], level: int
) -> None:
    # Escapa "%" da mensagem aleatória e usa o argumento no lugar de "%s".
    safe = message.replace("%", "%%") + " %s"
    line = render(make_record(safe, (argument,), extra, level=level))

    assert "\n" not in line
    assert "\r" not in line
    parsed = parse(line)
    assert parsed.keys() >= FIXED_FIELDS
    assert parsed["message"] == message + " " + argument
    assert parsed["service"] == "svc"
    assert parsed["environment"] == "test"
    assert set(parsed) <= FIXED_FIELDS | {*EXTRA_LOG_FIELDS}
    for name, value in extra.items():
        is_finite = not (isinstance(value, float) and not math.isfinite(value))
        assert (name in parsed) == is_finite


def test_fixed_fields_and_timestamp() -> None:
    parsed = parse(render(make_record("ol\u00e1 %s", ("mundo",))))

    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "test.logger"
    assert parsed["message"] == "ol\u00e1 mundo"
    assert parsed["service"] == "svc"
    assert parsed["environment"] == "test"
    assert parsed["timestamp"].endswith("+00:00")


def test_request_id_defaults_outside_request() -> None:
    assert parse(render(make_record()))["request_id"] == ""


@pytest.mark.usefixtures("request_id")
def test_request_id_comes_from_context_var() -> None:
    assert parse(render(make_record()))["request_id"] == "req-123"


def test_allowed_extras_are_written() -> None:
    extra = {"provider": "fake", "latency_ms": 12.5, "input_tokens": 7}

    parsed = parse(render(make_record(extra=extra)))

    assert parsed["provider"] == "fake"
    assert parsed["latency_ms"] == 12.5
    assert parsed["input_tokens"] == 7


def test_extras_outside_the_list_are_ignored() -> None:
    extra = {"text": "conte\u00fado privado", "api_key": "segredo", "provider": "fake"}

    line = render(make_record(extra=extra))

    parsed = parse(line)
    assert "text" not in parsed
    assert "api_key" not in parsed
    assert "segredo" not in line
    assert parsed["provider"] == "fake"


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_non_finite_floats_are_omitted(value: float) -> None:
    line = render(make_record(extra={"latency_ms": value, "model": "m"}))

    parsed = parse(line)
    assert "latency_ms" not in parsed
    assert parsed["model"] == "m"


def test_output_is_ascii_only() -> None:
    record = make_record("a\u00e7\u00e3o \u2713", extra={"error_detail": "n\u00e3o"})
    line = render(record)

    assert line.isascii()
    assert parse(line)["message"] == "a\u00e7\u00e3o \u2713"
    assert parse(line)["error_detail"] == "n\u00e3o"


def test_exception_traceback_is_written() -> None:
    try:
        raise ValueError("falhou aqui")
    except ValueError:
        record = make_record("boom", exc_info=sys.exc_info(), level=logging.ERROR)

    parsed = parse(render(record))

    assert "Traceback (most recent call last)" in parsed["exception"]
    assert "ValueError: falhou aqui" in parsed["exception"]


def test_no_exception_field_without_exc_info() -> None:
    assert "exception" not in parse(render(make_record()))


def test_no_trace_or_span_ids() -> None:
    parsed = parse(render(make_record()))

    assert "trace_id" not in parsed
    assert "span_id" not in parsed
