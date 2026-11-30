"""Provider simulado: determinístico, sem rede e sem chave.

Serve aos testes e à demonstração sem custo. Resume cortando o texto nas
primeiras `max_words` palavras e pode ser configurado para falhar.
"""

from app.providers.base import CompletionResult, ErrorCategory, LLMError
from app.schemas.llm import LLMOutput

TRUNCATION_NOTE = "Simulated summary, truncated to the word limit."


class FakeProvider:
    name = "fake"
    model = "fake"

    def __init__(self, fail_with: ErrorCategory | None = None) -> None:
        self._fail_with = fail_with

    async def complete(self, text: str, max_words: int) -> CompletionResult:
        if self._fail_with is not None:
            raise LLMError(self._fail_with, detail="simulated failure")
        words = text.split()
        kept = words[:max_words]
        truncated = len(kept) < len(words)
        return CompletionResult(
            output=LLMOutput(
                summary=" ".join(kept),
                justification=TRUNCATION_NOTE if truncated else None,
            ),
            input_tokens=len(words),
            output_tokens=len(kept),
        )
