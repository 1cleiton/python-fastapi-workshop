"""Testes de ``redact_secrets``."""

from hypothesis import given, settings
from hypothesis import strategies as st

from app.core.security import REDACTED, redact_secrets

# Segredos reais são chaves longas. Letras minúsculas e dígitos nunca formam
# parte do marcador (só maiúsculas e colchetes), então o marcador não cria
# uma nova ocorrência de segredo.
secret_strategy = st.text(alphabet="abcdef0123456789", min_size=1, max_size=12)
text_strategy = st.text(alphabet="abcdef0123456789 _-[]REDACT", max_size=80)


# Property 9: Redação de segredos
# Validates: Requirements 13.2, 13.3
@settings(max_examples=100)
@given(
    text=text_strategy,
    secrets=st.lists(secret_strategy, max_size=4),
)
def test_redacted_text_has_no_secret_and_is_idempotent(
    text: str, secrets: list[str]
) -> None:
    # Garante que cada segredo apareça pelo menos uma vez no texto.
    full = text + " ".join(secrets)
    once = redact_secrets(full, secrets)
    for secret in secrets:
        assert secret not in once
    assert redact_secrets(once, secrets) == once


def test_replaces_secret_with_marker() -> None:
    assert redact_secrets("key=abc123 ok", ["abc123"]) == f"key={REDACTED} ok"


def test_ignores_empty_and_blank_secrets() -> None:
    assert redact_secrets("texto", ["", "  "]) == "texto"


def test_longest_secret_is_removed_first() -> None:
    # "abc" está contido em "abcdef"; remover "abc" antes deixaria "def".
    assert redact_secrets("x abcdef y", ["abc", "abcdef"]) == f"x {REDACTED} y"
