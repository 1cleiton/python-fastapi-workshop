"""Corpo de erro devolvido pela API quando o provider de LLM falha."""

from pydantic import BaseModel, ConfigDict, Field


class ErrorResponse(BaseModel):
    error_code: str = Field(
        description="Stable error code: rate_limit, upstream or timeout."
    )
    message: str = Field(description="Human-readable message in English.")

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "error_code": "timeout",
                    "message": "The LLM provider did not respond in time.",
                }
            ]
        }
    )
