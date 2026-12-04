"""providers.get must return the requested provider or fail, never another one."""

from __future__ import annotations

import httpx
import pytest

from assured.exceptions import AssuredNotFoundError

URL = "https://test-api.example.com/api/v1/users/providers-list/"


def _page(*ids: str) -> dict:
    results = [{"id": i, "provider_profile_id": f"prof-{i}"} for i in ids]
    return {"count": len(results), "next": None, "previous": None, "results": results}


@pytest.mark.parametrize("bad", [None, "", "   "])
async def test_empty_id_is_rejected_before_any_request(client, mock_api, bad) -> None:
    route = mock_api.get(URL)
    with pytest.raises(ValueError, match="non-empty"):
        await client.providers.get_profile_id(bad)
    assert route.call_count == 0


async def test_a_different_provider_is_not_returned(client, mock_api) -> None:
    mock_api.get(URL).mock(return_value=httpx.Response(200, json=_page("other")))
    with pytest.raises(AssuredNotFoundError):
        await client.providers.get("p1")


async def test_the_matching_provider_is_returned(client, mock_api) -> None:
    mock_api.get(URL).mock(return_value=httpx.Response(200, json=_page("other", "p1")))
    assert await client.providers.get_profile_id("p1") == "prof-p1"
