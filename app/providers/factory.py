"""Fábrica de providers: escolhe a implementação a partir da configuração.

O mapa é o único lugar, fora dos próprios providers, que cita as classes concretas.
"""

from collections.abc import Callable

import httpx

from app.core.config import LLMProviderName, Settings
from app.providers.base import LLMProvider
from app.providers.fake import FakeProvider
from app.providers.flow import FlowProvider
from app.providers.gemini import GeminiProvider


def build_provider(settings: Settings, client: httpx.AsyncClient) -> LLMProvider:
    """Cria o provider indicado em `settings.llm_provider`."""
    return _BUILDERS[settings.llm_provider](settings, client)


_BUILDERS: dict[
    LLMProviderName, Callable[[Settings, httpx.AsyncClient], LLMProvider]
] = {
    "gemini": lambda s, c: GeminiProvider(c, s.api_key, s.model),
    "flow": lambda s, c: FlowProvider(c, s.api_key, s.model),
    "fake": lambda s, c: FakeProvider(),
}
