import httpx


async def test_health_returns_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_docs_and_openapi_are_served(client: httpx.AsyncClient) -> None:
    assert (await client.get("/docs")).status_code == 200

    response = await client.get("/openapi.json")

    assert response.status_code == 200
    assert {"/health", "/summaries"} <= set(response.json()["paths"])
