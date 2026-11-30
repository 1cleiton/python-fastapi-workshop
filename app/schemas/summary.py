"""Contrato de entrada e saída de ``POST /summaries``.

O FastAPI usa estes modelos para validar a entrada (422 automático) e para
gerar a documentação em ``/docs``.
"""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# O Pydantic remove os espaços antes de aplicar os limites de tamanho.
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)
]


class SummaryRequest(BaseModel):
    text: Text = Field(
        description="Text to summarize. Leading and trailing spaces are removed."
    )
    max_words: int = Field(
        default=40,
        ge=5,
        le=200,
        description="Maximum number of words in the summary.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "text": "FastAPI is a modern web framework for building APIs.",
                    "max_words": 40,
                }
            ]
        }
    )


class SummaryResponse(BaseModel):
    """Os campos seguem a ordem do contrato da API."""

    text: str = Field(description="Text received, without leading and trailing spaces.")
    summary: str = Field(description="Generated summary. It is never truncated.")
    max_words: int = Field(description="Word limit requested for the summary.")
    word_count: int = Field(
        ge=0, description="Words in the summary, counted by the API."
    )
    provider: str = Field(description="Provider that produced the summary.")
    justification: str | None = Field(
        description="Why the summary may be limited. Null when it is adequate."
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "text": "FastAPI is a modern web framework for building APIs.",
                    "summary": "FastAPI is a modern framework for building APIs.",
                    "max_words": 40,
                    "word_count": 8,
                    "provider": "fake",
                    "justification": None,
                }
            ]
        }
    )
