from typing import Any

import httpx
import pytest

SIX_FIELDS = ["text", "summary", "max_words", "word_count", "provider", "justification"]


async def test_summary_returns_fixed_response_with_six_fields(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/summaries", json={"text": "  Some text to summarize.  ", "max_words": 10}
    )

    assert response.status_code == 200
    body = response.json()
    assert list(body) == SIX_FIELDS
    assert body["text"] == "Some text to summarize."
    assert body["max_words"] == 10
    assert body["word_count"] == len(body["summary"].split())
    assert body["provider"] == "fixed"
    assert body["justification"] is None


async def test_summary_uses_default_max_words(client: httpx.AsyncClient) -> None:
    response = await client.post("/summaries", json={"text": "Some text."})

    assert response.status_code == 200
    assert response.json()["max_words"] == 40


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"text": ""}, id="empty-text"),
        pytest.param({"text": "   \n\t "}, id="whitespace-only-text"),
        pytest.param({"text": "x" * 5001}, id="text-too-long"),
        pytest.param({"text": "ok", "max_words": 4}, id="max-words-below-limit"),
        pytest.param({"text": "ok", "max_words": 201}, id="max-words-above-limit"),
        pytest.param({"max_words": 10}, id="missing-text"),
    ],
)
async def test_summary_rejects_invalid_input(
    client: httpx.AsyncClient, payload: dict[str, Any]
) -> None:
    response = await client.post("/summaries", json=payload)

    assert response.status_code == 422
