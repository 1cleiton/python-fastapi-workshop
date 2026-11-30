from fastapi import APIRouter

from app.api.deps import SummaryServiceDep
from app.api.errors import LLM_ERROR_RESPONSES
from app.schemas.summary import SummaryRequest, SummaryResponse

router = APIRouter(prefix="/summaries", tags=["summaries"])


@router.post(
    "",
    status_code=200,
    summary="Summarize a text",
    description=(
        "Receives a text and a word limit and returns a summary written by the "
        "configured LLM provider. The summary is never truncated: when it does "
        "not fit the limit, `justification` explains why."
    ),
    responses=LLM_ERROR_RESPONSES,
)
async def create_summary(
    body: SummaryRequest, service: SummaryServiceDep
) -> SummaryResponse:
    """Delega ao serviço; os erros do LLM viram HTTP no handler."""
    return await service.summarize(body.text, body.max_words)
