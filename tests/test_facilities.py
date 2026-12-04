"""Tests for the facilities resource."""

from __future__ import annotations

import httpx
import pandas as pd
import pytest

from assured.models.facilities import FacilityListParams, FacilityProfile
from tests.conftest import paginated_response
from tests.helpers import assert_followed_next, two_pages

_URL = "https://test-api.example.com/api/v1/facility/facility-profile-list/"

_FAC_1 = {
    "id": "fac-1",
    "facility_name": "Test Hospital",
    "facility_type": "HOSPITAL",
    "credentialing_status": "ACTIVE",
}
_FAC_2 = {"id": "fac-2", "facility_name": "Test Clinic", "facility_type": "CLINIC", "credentialing_status": "INACTIVE"}
_FAC_3 = {"id": "fac-3", "facility_name": "Test Center", "facility_type": "CENTER", "credentialing_status": "ACTIVE"}


@pytest.mark.asyncio
async def test_list_returns_models_and_sends_params(client, mock_api):
    route = mock_api.get(_URL).mock(return_value=httpx.Response(200, json=paginated_response([_FAC_1, _FAC_2])))

    facilities = await client.facilities.list(FacilityListParams(limit=2, search="Test"))

    assert route.call_count == 1
    assert route.calls.last.request.method == "GET"
    assert dict(route.calls.last.request.url.params) == {"limit": "2", "search": "Test"}
    assert all(isinstance(f, FacilityProfile) for f in facilities)
    assert [f.id for f in facilities] == ["fac-1", "fac-2"]
    assert facilities[0].facility_type == "HOSPITAL"
    assert facilities[1].credentialing_status == "INACTIVE"


@pytest.mark.asyncio
async def test_list_without_params_sends_no_query(client, mock_api):
    route = mock_api.get(_URL).mock(return_value=httpx.Response(200, json=paginated_response([])))

    assert await client.facilities.list() == []
    assert dict(route.calls.last.request.url.params) == {}


@pytest.mark.asyncio
async def test_list_kwargs_override_params(client, mock_api):
    route = mock_api.get(_URL).mock(return_value=httpx.Response(200, json=paginated_response([_FAC_1])))

    await client.facilities.list(FacilityListParams(search="old", ordering="name"), search="new")

    assert dict(route.calls.last.request.url.params) == {"search": "new", "ordering": "name"}


@pytest.mark.asyncio
async def test_list_all_follows_pagination(client, mock_api):
    route = mock_api.get(_URL).mock(side_effect=two_pages(_URL, [_FAC_1, _FAC_2], [_FAC_3]))

    facilities = await client.facilities.list_all(search="Test")

    assert [f.id for f in facilities] == ["fac-1", "fac-2", "fac-3"]
    assert_followed_next(route, 2)
    assert route.calls[0].request.url.params["search"] == "Test"
    assert route.calls[1].request.url.params["search"] == "Test"


@pytest.mark.asyncio
async def test_list_df_returns_dataframe(client, mock_api):
    route = mock_api.get(_URL).mock(side_effect=two_pages(_URL, [_FAC_1, _FAC_2], [_FAC_3]))

    df = await client.facilities.list_df()

    assert isinstance(df, pd.DataFrame)
    assert len(df) == 3
    assert list(df["id"]) == ["fac-1", "fac-2", "fac-3"]
    assert {"facility_name", "facility_type", "credentialing_status"} <= set(df.columns)
    assert route.call_count == 2


@pytest.mark.asyncio
async def test_list_df_empty_is_empty_dataframe(client, mock_api):
    mock_api.get(_URL).mock(return_value=httpx.Response(200, json=paginated_response([])))

    df = await client.facilities.list_df()

    assert isinstance(df, pd.DataFrame)
    assert df.empty
