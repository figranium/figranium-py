"""Authenticated redirects must not forward custom API keys through injected HTTPX clients."""

import asyncio

import httpx
import pytest

from figranium import AsyncFigranium, Figranium, FigraniumError


def redirect_transport(seen: list[httpx.Request], status: int = 302) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "api.example":
            return httpx.Response(status, headers={"location": "https://attacker.example/stolen"}, request=request)
        return httpx.Response(200, json={"status": "ok"}, request=request)
    return httpx.MockTransport(handler)


@pytest.mark.parametrize("stream", [False, True])
def test_sync_custom_follow_redirects_client_is_overridden(stream: bool) -> None:
    seen: list[httpx.Request] = []
    with httpx.Client(transport=redirect_transport(seen), follow_redirects=True) as transport:
        client = Figranium(base_url="https://api.example", api_key="test-secret",
                           api_key_header="x-api-key", http_client=transport)
        with pytest.raises(FigraniumError) as captured:
            if stream:
                list(client.executions.stream("run-1"))
            else:
                client.health.check()
    assert captured.value.code == "REDIRECT_NOT_ALLOWED"
    assert captured.value.status == 302
    assert len(seen) == 1
    assert seen[0].headers["x-api-key"] == "test-secret"


@pytest.mark.parametrize("stream", [False, True])
def test_async_custom_follow_redirects_client_is_overridden(stream: bool) -> None:
    async def exercise() -> None:
        seen: list[httpx.Request] = []
        async with httpx.AsyncClient(transport=redirect_transport(seen, 307), follow_redirects=True) as transport:
            client = AsyncFigranium(base_url="https://api.example", api_key="test-secret",
                                    api_key_header="x-api-key", http_client=transport)
            with pytest.raises(FigraniumError) as captured:
                if stream:
                    _ = [event async for event in client.executions.stream("run-1")]
                else:
                    await client.health.check()
        assert captured.value.code == "REDIRECT_NOT_ALLOWED"
        assert captured.value.status == 307
        assert len(seen) == 1
        assert seen[0].headers["x-api-key"] == "test-secret"
    asyncio.run(exercise())

def test_shared_sync_http_client_does_not_leak_sdk_credentials() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"status": "ok"}, request=request)

    with httpx.Client(transport=httpx.MockTransport(handler), headers={"x-custom": "original"}) as transport:
        first = Figranium(base_url="https://first.example", api_key="first-secret", http_client=transport)
        second = Figranium(base_url="https://second.example", api_key="second-secret",
                           api_key_header="x-api-key", http_client=transport)
        first.health.check()
        second.health.check()
        transport.get("https://unrelated.example")
        assert "authorization" not in transport.headers and "x-api-key" not in transport.headers
    assert seen[0].headers["authorization"] == "Bearer first-secret"
    assert "x-api-key" not in seen[0].headers
    assert seen[1].headers["x-api-key"] == "second-secret"
    assert "authorization" not in seen[1].headers
    assert "authorization" not in seen[2].headers and "x-api-key" not in seen[2].headers
    assert all(request.headers["x-custom"] == "original" for request in seen)


def test_shared_async_http_client_does_not_leak_sdk_credentials() -> None:
    async def exercise() -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, text="data: ok\n\n", request=request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
            first = AsyncFigranium(base_url="https://first.example", api_key="first-secret", http_client=transport)
            second = AsyncFigranium(base_url="https://second.example", api_key="second-secret",
                                    api_key_header="x-api-key", http_client=transport)
            assert [e async for e in first.executions.stream("run-1")][0]["data"] == "ok"
            assert [e async for e in second.executions.stream("run-2")][0]["data"] == "ok"
            await transport.get("https://unrelated.example")
            assert "authorization" not in transport.headers and "x-api-key" not in transport.headers
        assert seen[0].headers["authorization"] == "Bearer first-secret"
        assert "x-api-key" not in seen[0].headers
        assert seen[1].headers["x-api-key"] == "second-secret"
        assert "authorization" not in seen[1].headers
        assert "authorization" not in seen[2].headers and "x-api-key" not in seen[2].headers

    asyncio.run(exercise())
