"""Modelos Pydantic do corpo da API de chat do Flow (formato OpenAI/LiteLLM).

É o FlowAdapter: declara só os campos que o provider lê e converte a resposta
em texto pronto para validar como `LLMOutput`. Campos desconhecidos são
ignorados e os nomes já vêm em snake_case, sem `alias_generator`.
"""

import re

from pydantic import BaseModel

# Texto inteiro dentro de uma cerca Markdown, com ou sem a marcação `json`.
_FENCE_PATTERN = re.compile(
    r"\A\s*```(?:json)?\s*(.*?)\s*```\s*\Z",
    re.DOTALL | re.IGNORECASE,
)


def strip_markdown_fence(text: str) -> str:
    """Remove a cerca de código Markdown que envolve o texto inteiro.

    Texto sem cerca volta inalterado.
    """
    match = _FENCE_PATTERN.match(text)
    return match.group(1) if match else text


class ChatMessage(BaseModel):
    content: str | None = None


class ChatChoice(BaseModel):
    message: ChatMessage = ChatMessage()
    finish_reason: str | None = None


class ChatUsage(BaseModel):
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


class ChatCompletionResponse(BaseModel):
    choices: list[ChatChoice] = []
    model: str | None = None
    usage: ChatUsage | None = None

    @property
    def text(self) -> str | None:
        """Conteúdo do primeiro choice sem cerca Markdown, ou None se vazio."""
        if not self.choices:
            return None
        content = self.choices[0].message.content
        if not content:
            return None
        return strip_markdown_fence(content) or None


class FlowErrorDetail(BaseModel):
    message: str = ""


class FlowErrorBody(BaseModel):
    error: FlowErrorDetail = FlowErrorDetail()
