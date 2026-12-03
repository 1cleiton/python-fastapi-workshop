"""Provider Flow: chama a API de chat do Flow (formato OpenAI/LiteLLM) e valida a saída.

Toda falha vira `LLMError` com `raise ... from exc`, que preserva a causa original
para depuração. É seguro porque `detail` nunca leva a chave nem o texto de entrada.
A chave só é revelada no cabeçalho `Authorization`, nunca na URL nem no corpo.
"""

import httpx
from pydantic import SecretStr, ValidationError

from app.core.security import redact_secrets
from app.providers.base import CompletionResult, ErrorCategory, LLMError
from app.providers.flow_wire import ChatCompletionResponse, FlowErrorBody
from app.providers.prompts import build_system_prompt
from app.schemas.llm import LLMOutput

FLOW_ENDPOINT = "https://flow.ciandt.com/flow-litellm/v1/chat/completions"
FLOW_TENANT = "CIT"
MAX_TOKENS = 3000

MAX_DETAIL_CHARS = 300


class FlowProvider:
    name = "flow"

    def __init__(
        self, client: httpx.AsyncClient, api_key: SecretStr, model: str
    ) -> None:
        self._client = client
        self.model = model
        # Único uso de get_secret_value(). A chave só existe no cabeçalho
        # `Authorization`, e as mensagens de erro são limpas com os valores dela.
        raw_key = api_key.get_secret_value()
        self._auth = f"Bearer {raw_key}"
        # O tenant (`CIT`) fica de fora: é curto e poderia apagar texto legítimo.
        self._secrets = [self._auth, raw_key]
        self._headers = {
            "Authorization": self._auth,
            "FlowTenant": FLOW_TENANT,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def complete(self, text: str, max_words: int) -> CompletionResult:
        body = await self._chat(text, max_words)
        output_json = body.text
        if output_json is None:
            raise self._translate_failure(body)
        try:
            output = LLMOutput.model_validate_json(output_json)
        except ValidationError as exc:
            raise self._translate_failure(exc) from exc
        usage = body.usage
        return CompletionResult(
            output=output,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
        )

    async def _chat(self, text: str, max_words: int) -> ChatCompletionResponse:
        """Envia a requisição e devolve o corpo 2xx já validado."""
        payload = {
            "stream": False,
            "max_tokens": MAX_TOKENS,
            "model": self.model,
            "messages": [
                {"role": "system", "content": build_system_prompt(max_words)},
                {"role": "user", "content": text},
            ],
        }
        try:
            response = await self._client.post(
                FLOW_ENDPOINT, json=payload, headers=self._headers
            )
        except httpx.HTTPError as exc:
            raise self._translate_failure(exc) from exc
        if response.is_error:
            raise self._translate_failure(response)
        try:
            return ChatCompletionResponse.model_validate_json(response.content)
        except ValidationError as exc:
            raise self._translate_failure(exc) from exc

    def _translate_failure(
        self,
        failure: (
            httpx.HTTPError | httpx.Response | ValidationError | ChatCompletionResponse
        ),
    ) -> LLMError:
        """Converte qualquer falha da chamada em `LLMError`, sem texto de entrada."""
        category: ErrorCategory
        status_code: int | None = None
        match failure:
            case httpx.TimeoutException():
                category = "timeout"
                detail = type(failure).__name__
            case httpx.HTTPError():
                category = "upstream"
                detail = type(failure).__name__
            case httpx.Response(status_code=429):
                category = "rate_limit"
                status_code = failure.status_code
                detail = self._flow_error(failure)
            case httpx.Response():
                category = "upstream"
                status_code = failure.status_code
                detail = self._flow_error(failure)
            case ValidationError():
                # `title` diz qual modelo falhou. Os erros levam só caminho e tipo,
                # nunca o valor recebido (`input`), que poderia conter o resumo.
                category = "upstream"
                problems = "; ".join(
                    f"{'.'.join(map(str, error['loc'])) or '(root)'}: {error['type']}"
                    for error in failure.errors(
                        include_input=False, include_url=False, include_context=False
                    )
                )
                detail = f"invalid {failure.title}: {problems}"
            case ChatCompletionResponse():
                category = "upstream"
                choices = failure.choices
                finish_reason = choices[0].finish_reason if choices else None
                detail = (
                    f"response without text; choices={len(choices)}; "
                    f"finish_reason={finish_reason}"
                )
        # Remove a chave antes de cortar, para não deixar um pedaço dela.
        detail = redact_secrets(detail, self._secrets)[:MAX_DETAIL_CHARS]
        return LLMError(category, detail, status_code=status_code)

    @staticmethod
    def _flow_error(response: httpx.Response) -> str:
        """Resume o corpo de erro do Flow: o texto de `error.message`."""
        try:
            error = FlowErrorBody.model_validate_json(response.content).error
        except ValidationError:
            return "error body missing or not in the expected format"
        return error.message or "error body without message"
