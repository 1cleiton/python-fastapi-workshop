"""Regras de negócio do resumo: medição, contagem de palavras e logs da chamada.
Este módulo emite todos os logs da chamada ao LLM. Eles carregam só metadados;
o texto de entrada e o resumo nunca vão para o log.
"""

import logging
import time

from app.providers.base import LLMError, LLMProvider
from app.schemas.summary import SummaryResponse

logger = logging.getLogger(__name__)


class SummaryService:
    def __init__(self, provider: LLMProvider) -> None:
        self._provider = provider

    async def summarize(self, text: str, max_words: int) -> SummaryResponse:
        provider = self._provider
        started = time.perf_counter()
        try:
            result = await provider.complete(text, max_words)
        except LLMError as exc:
            logger.error(
                "LLM call failed",
                extra={
                    "provider": provider.name,
                    "model": provider.model,
                    "latency_ms": _elapsed_ms(started),
                    "error_category": exc.category,
                    "upstream_status": exc.status_code,
                    "error_detail": exc.detail,
                },
            )
            raise
        latency_ms = _elapsed_ms(started)

        # O resumo nunca é cortado: o limite é um pedido ao LLM, não uma regra.
        summary = result.output.summary.strip()
        word_count = len(summary.split())
        justification = (result.output.justification or "").strip() or None

        if word_count > max_words:
            logger.warning(
                "Summary exceeded the word limit",
                extra={
                    "provider": provider.name,
                    "model": provider.model,
                    "word_count": word_count,
                    "max_words": max_words,
                },
            )
        logger.info(
            "LLM call completed",
            extra={
                "provider": provider.name,
                "model": provider.model,
                "latency_ms": latency_ms,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "word_count": word_count,
            },
        )
        return SummaryResponse(
            text=text,
            summary=summary,
            max_words=max_words,
            word_count=word_count,
            provider=provider.name,
            justification=justification,
        )


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)
