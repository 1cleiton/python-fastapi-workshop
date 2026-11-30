"""Saída do LLM: o modelo que valida a resposta e o schema pedido ao Gemini."""

from typing import Any

from pydantic import BaseModel, Field


class LLMOutput(BaseModel):
    summary: str = Field(min_length=1, description="Summary written by the model.")
    justification: str | None = Field(
        default=None,
        description="Why the summary may be limited, or null.",
    )


# Escrito à mão: o `anyOf` e o `title` do Pydantic podem ser rejeitados pelo Gemini.
# Um teste o mantém em sincronia com LLMOutput.
LLM_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "summary": {"type": "STRING"},
        "justification": {"type": "STRING", "nullable": True},
    },
    # Exigir `justification` faz o modelo sempre emitir a chave, com null.
    "required": ["summary", "justification"],
    "propertyOrdering": ["summary", "justification"],
}
