"""Retry policy: writes are not repeated on 5xx, and Retry-After is honored."""

from __future__ import annotations

import httpx
import pytest

import assured.client as client_mod
from assured.exceptions import AssuredAPIError, AssuredRateLimitError

URL = "https://test-api.example.com/api/v1/users/providers-list/"


@pytest.fixture()
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(client_mod.asyncio, "sleep", fake_sleep)
    return waits


async def test_get_retries_on_5xx(client, mock_api, sleeps) -> None:
    route = mock_api.get(URL).mock(side_effect=[httpx.Response(502), httpx.Response(200, json={"ok": True})])
    assert await client._get("/api/v1/users/providers-list/") == {"ok": True}
    assert route.call_count == 2
    assert sleeps == [0.5]


@pytest.mark.parametrize("method", ["POST", "PATCH"])
async def test_writes_are_not_retried_on_5xx(client, mock_api, sleeps, method: str) -> None:
    route = mock_api.route(method=method, url=URL).mock(return_value=httpx.Response(504))
    with pytest.raises(AssuredAPIError):
        if method == "POST":
            await client._post("/api/v1/users/providers-list/", json={})
        else:
            await client._patch("/api/v1/users/providers-list/", json={})
    assert route.call_count == 1
    assert sleeps == []


async def test_writes_retry_on_429_with_retry_after(client, mock_api, sleeps) -> None:
    route = mock_api.post(URL).mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(201, json={"id": "x"})]
    )
    assert await client._post("/api/v1/users/providers-list/", json={}) == {"id": "x"}
    assert route.call_count == 2
    assert sleeps == [7.0]


async def test_long_retry_after_is_not_slept_through(client, mock_api, sleeps) -> None:
    route = mock_api.get(URL).mock(return_value=httpx.Response(429, headers={"Retry-After": "3600"}))
    with pytest.raises(AssuredRateLimitError):
        await client._get("/api/v1/users/providers-list/")
    assert route.call_count == 1
    assert sleeps == []
