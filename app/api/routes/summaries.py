from fastapi import APIRouter

from app.schemas.summary import SummaryRequest, SummaryResponse

router = APIRouter(prefix="/summaries", tags=["summaries"])

# Resumo fixo da Step 1. A Step 3 troca esta constante pelo SummaryService.
FIXED_SUMMARY = "This is a fixed summary."


@router.post(
    "",
    status_code=200,
    summary="Summarize a text",
    description=(
        "Receives a text and a word limit. In this step the summary is fixed, "
        "so the response only shows the API contract."
    ),
)
async def create_summary(body: SummaryRequest) -> SummaryResponse:
    """Devolve uma resposta fixa com os campos do contrato."""
    return SummaryResponse(
        text=body.text,
        summary=FIXED_SUMMARY,
        max_words=body.max_words,
        word_count=len(FIXED_SUMMARY.split()),
        provider="fixed",
        justification=None,
    )
