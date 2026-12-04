"""Shared helpers for the resource unit tests."""

from __future__ import annotations

import httpx
import respx

from tests.conftest import paginated_response


def two_pages(url: str, first: list[dict], second: list[dict]) -> list[httpx.Response]:
    """Build a page-one (with a ``next`` URL) and a final page response pair."""
    total = len(first) + len(second)
    size = len(first)
    return [
        httpx.Response(
            200,
            json=paginated_response(first, count=total, next_url=f"{url}?limit={size}&offset={size}"),
        ),
        httpx.Response(200, json=paginated_response(second, count=total)),
    ]


def assert_followed_next(route: respx.Route, first_page_size: int) -> None:
    """Assert the SDK walked from page one to page two using the ``next`` URL."""
    assert route.call_count == 2
    first, second = (c.request.url for c in route.calls)
    assert "offset" not in first.params
    assert second.params["offset"] == str(first_page_size)
    assert second.params["limit"] == str(first_page_size)
