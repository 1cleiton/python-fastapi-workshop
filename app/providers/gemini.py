"""Provider Gemini: chama a API REST `generateContent` e valida a saída do modelo.

Toda falha vira `LLMError` com `raise ... from exc`, que preserva a causa original
para depuração. É seguro porque `detail` nunca leva a chave nem o texto de entrada.
A chave só é revelada no cabeçalho `x-goog-api-key`, nunca na URL.
"""

import httpx
from pydantic import SecretStr, ValidationError

from app.core.security import redact_secrets
from app.providers.base import CompletionResult, ErrorCategory, LLMError
from app.providers.gemini_wire import GenerateContentResponse, GoogleErrorBody
from app.providers.prompts import build_system_prompt
from app.schemas.llm import LLM_RESPONSE_SCHEMA, LLMOutput

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

MAX_DETAIL_CHARS = 300


class GeminiProvider:
    name = "gemini"

    def __init__(
        self, client: httpx.AsyncClient, api_key: SecretStr, model: str
    ) -> None:
        self._client = client
        self.model = model
        # Único uso de get_secret_value(). A chave só existe neste cabeçalho,
        # e as mensagens de erro são limpas com os valores dele.
        self._headers = {"x-goog-api-key": api_key.get_secret_value()}

    async def complete(self, text: str, max_words: int) -> CompletionResult:
        body = await self._generate(text, max_words)
        output_json = body.text
        if output_json is None:
            raise self._translate_failure(body)
        try:
            output = LLMOutput.model_validate_json(output_json)
        except ValidationError as exc:
            raise self._translate_failure(exc) from exc
        usage = body.usage_metadata
        return CompletionResult(
            output=output,
            input_tokens=usage.prompt_token_count if usage else None,
            output_tokens=usage.candidates_token_count if usage else None,
        )

    async def _generate(self, text: str, max_words: int) -> GenerateContentResponse:
        """Envia a requisição e devolve o corpo 2xx já validado."""
        payload = {
            "systemInstruction": {"parts": [{"text": build_system_prompt(max_words)}]},
            "contents": [{"role": "user", "parts": [{"text": text}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": LLM_RESPONSE_SCHEMA,
            },
        }
        url = f"{GEMINI_BASE_URL}/models/{self.model}:generateContent"
        try:
            response = await self._client.post(url, json=payload, headers=self._headers)
        except httpx.HTTPError as exc:
            raise self._translate_failure(exc) from exc
        if response.is_error:
            raise self._translate_failure(response)
        try:
            return GenerateContentResponse.model_validate_json(response.content)
        except ValidationError as exc:
            raise self._translate_failure(exc) from exc

    def _translate_failure(
        self,
        failure: (
            httpx.HTTPError | httpx.Response | ValidationError | GenerateContentResponse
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
                detail = self._google_error(failure)
            case httpx.Response():
                category = "upstream"
                status_code = failure.status_code
                detail = self._google_error(failure)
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
            case GenerateContentResponse():
                category = "upstream"
                feedback = failure.prompt_feedback
                block_reason = feedback.block_reason if feedback else None
                candidates = failure.candidates
                finish_reason = candidates[0].finish_reason if candidates else None
                detail = (
                    f"response without text; candidates={len(candidates)}; "
                    f"blockReason={block_reason}; finishReason={finish_reason}"
                )
        # Remove a chave antes de cortar, para não deixar um pedaço dela.
        detail = redact_secrets(detail, self._headers.values())[:MAX_DETAIL_CHARS]
        return LLMError(category, detail, status_code=status_code)

    @staticmethod
    def _google_error(response: httpx.Response) -> str:
        """Resume o corpo de erro do Google: `status` e `message`."""
        try:
            error = GoogleErrorBody.model_validate_json(response.content).error
        except ValidationError:
            return "error body missing or not in the expected format"
        return f"{error.status}: {error.message}"
