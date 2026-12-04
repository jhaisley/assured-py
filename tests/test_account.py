"""Tests for the account resource."""

from __future__ import annotations

import json

import httpx
import pytest

from assured.exceptions import AssuredValidationError

_URL = "https://test-api.example.com/api/v1/users/change-password/"


@pytest.mark.asyncio
async def test_change_password_posts_both_passwords(client, mock_api):
    route = mock_api.post(_URL).mock(return_value=httpx.Response(200, json={"detail": "Password changed."}))

    result = await client.account.change_password(old_password="old-secret", new_password="new-secret")

    assert result == {"detail": "Password changed."}
    assert route.call_count == 1
    assert route.calls.last.request.method == "POST"
    assert json.loads(route.calls.last.request.content) == {
        "old_password": "old-secret",
        "new_password": "new-secret",
    }


@pytest.mark.asyncio
async def test_change_password_rejected_raises_validation_error(client, mock_api):
    mock_api.post(_URL).mock(return_value=httpx.Response(400, json={"old_password": ["Wrong password."]}))

    with pytest.raises(AssuredValidationError):
        await client.account.change_password(old_password="bad", new_password="new-secret")
