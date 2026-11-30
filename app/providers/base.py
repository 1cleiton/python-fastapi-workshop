"""Contrato dos providers de LLM: o erro, o resultado e o Protocol."""

from dataclasses import dataclass
from typing import Literal, Protocol

from app.schemas.llm import LLMOutput

# Categorias de falha. A camada HTTP as traduz em status e `error_code`.
ErrorCategory = Literal["rate_limit", "upstream", "timeout"]


class LLMError(Exception):
    """Falha do provider, já classificada.

    `detail` é texto livre de log, sem segredo, texto de entrada ou resumo.
    """

    def __init__(
        self,
        category: ErrorCategory,
        detail: str = "",
        *,
        status_code: int | None = None,
    ) -> None:
        super().__init__(category, detail)
        self.category = category
        self.detail = detail
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class CompletionResult:
    """Resultado imutável de uma chamada ao provider."""

    output: LLMOutput
    # None quando o provider não informa o uso de tokens.
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(Protocol):
    """Qualquer provider de LLM: basta ter estes atributos e este método."""

    name: str
    model: str

    async def complete(self, text: str, max_words: int) -> CompletionResult: ...
