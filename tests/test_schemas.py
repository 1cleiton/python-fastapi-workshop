import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from app.schemas.summary import SummaryRequest

# Espaços que o strip do Pydantic e o str.strip do Python tratam do mesmo jeito.
BLANK = st.text(alphabet=" \t\n\r", max_size=20)

# Texto sem espaços nas pontas e com pelo menos um caractere visível.
VISIBLE_OR_SPACE = st.characters(categories=("L", "N", "P")) | st.just(" ")
CORE_TEXT = st.text(alphabet=VISIBLE_OR_SPACE, max_size=300).map(str.strip).filter(bool)

MAX_WORDS = st.integers(min_value=5, max_value=200)


# Property 1: Round-trip de SummaryRequest
@settings(max_examples=100)
@given(text=CORE_TEXT, max_words=MAX_WORDS)
def test_summary_request_round_trip(text: str, max_words: int) -> None:
    request = SummaryRequest(text=text, max_words=max_words)

    assert SummaryRequest.model_validate(request.model_dump()) == request


# Property 2: Validação do texto de entrada
@settings(max_examples=100)
@given(text=BLANK)
def test_blank_text_is_rejected(text: str) -> None:
    with pytest.raises(ValidationError):
        SummaryRequest(text=text)


# Property 2: Validação do texto de entrada
@settings(max_examples=100)
@given(core=CORE_TEXT, left=BLANK, right=BLANK)
def test_text_is_stripped_when_it_has_visible_characters(
    core: str, left: str, right: str
) -> None:
    request = SummaryRequest(text=f"{left}{core}{right}")

    assert request.text == core


def test_text_limit_is_applied_after_strip() -> None:
    assert len(SummaryRequest(text="  " + "x" * 5000 + "  ").text) == 5000

    with pytest.raises(ValidationError):
        SummaryRequest(text="x" * 5001)
