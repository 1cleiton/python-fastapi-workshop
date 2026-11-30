"""Modelos Pydantic do corpo da API REST do Gemini (resposta e erro).

Declaram só os campos que o provider lê. Campos desconhecidos são ignorados e
os nomes em camelCase da API viram snake_case por `alias_generator`.
"""

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class WireModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Part(WireModel):
    text: str | None = None


class Content(WireModel):
    parts: list[Part] = []


class Candidate(WireModel):
    content: Content | None = None
    finish_reason: str | None = None


class PromptFeedback(WireModel):
    block_reason: str | None = None


class UsageMetadata(WireModel):
    prompt_token_count: int | None = None
    candidates_token_count: int | None = None


class GenerateContentResponse(WireModel):
    candidates: list[Candidate] = []
    prompt_feedback: PromptFeedback | None = None
    usage_metadata: UsageMetadata | None = None

    @property
    def text(self) -> str | None:
        """Texto do primeiro candidato, ou None quando a API não trouxe texto."""
        if not self.candidates or self.candidates[0].content is None:
            return None
        text = "".join(part.text or "" for part in self.candidates[0].content.parts)
        return text or None


class GoogleErrorDetail(WireModel):
    status: str = ""
    message: str = ""


class GoogleErrorBody(WireModel):
    error: GoogleErrorDetail = GoogleErrorDetail()
