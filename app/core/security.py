"""Remoção de segredos: ``SecretStr`` cobre o ``repr``, esta função o texto livre."""

from collections.abc import Iterable

REDACTED = "[REDACTED]"


def redact_secrets(text: str, secrets: Iterable[str]) -> str:
    """Troca cada segredo por ``[REDACTED]``. Vazios são ignorados."""
    # Maiores primeiro: um segredo contido em outro não deixa sobra do maior.
    candidates = sorted({s for s in secrets if s and s.strip()}, key=len, reverse=True)
    for secret in candidates:
        text = text.replace(secret, REDACTED)
    return text
