"""Tests for the tax entities resource."""

from __future__ import annotations

import json

import httpx
import pandas as pd
import pytest

from assured.exceptions import AssuredNotFoundError
from assured.models.tax_entities import TaxEntity, TaxEntityCreate, TaxEntityListParams
from tests.conftest import paginated_response
from tests.helpers import assert_followed_next, two_pages

_LIST_URL = "https://test-api.example.com/api/v1/clients/tax-entities/"
_DETAIL_URL = "https://test-api.example.com/api/v1/clients/tax-entities/te-1/"

_TE_1 = {"id": "te-1", "legal_name": "Test Group LLC", "tax_id": "00-0000001", "npi": "1234567893"}
_TE_2 = {"id": "te-2", "legal_name": "Test Practice PC", "tax_id": "00-0000002", "npi": None}
_TE_3 = {"id": "te-3", "legal_name": "Test Clinic Inc", "tax_id": "00-0000003", "npi": None}


@pytest.mark.asyncio
async def test_list(client, mock_api):
    route = mock_api.get(_LIST_URL).mock(return_value=httpx.Response(200, json=paginated_response([_TE_1, _TE_2])))

    entities = await client.tax_entities.list(TaxEntityListParams(limit=2, ordering="name"))

    assert route.calls.last.request.method == "GET"
    assert dict(route.calls.last.request.url.params) == {"limit": "2", "ordering": "name"}
    assert all(isinstance(e, TaxEntity) for e in entities)
    assert [e.id for e in entities] == ["te-1", "te-2"]
    assert entities[0].npi == "1234567893"
    assert entities[1].npi is None


@pytest.mark.asyncio
async def test_list_kwargs_override_params(client, mock_api):
    route = mock_api.get(_LIST_URL).mock(return_value=httpx.Response(200, json=paginated_response([_TE_1])))

    await client.tax_entities.list(TaxEntityListParams(search="old"), search="new", offset=5)

    assert dict(route.calls.last.request.url.params) == {"search": "new", "offset": "5"}


@pytest.mark.asyncio
async def test_list_all_follows_pagination(client, mock_api):
    route = mock_api.get(_LIST_URL).mock(side_effect=two_pages(_LIST_URL, [_TE_1, _TE_2], [_TE_3]))

    entities = await client.tax_entities.list_all(TaxEntityListParams(search="Test"))

    assert [e.id for e in entities] == ["te-1", "te-2", "te-3"]
    assert_followed_next(route, 2)
    assert route.calls[1].request.url.params["search"] == "Test"


@pytest.mark.asyncio
async def test_list_df(client, mock_api):
    route = mock_api.get(_LIST_URL).mock(side_effect=two_pages(_LIST_URL, [_TE_1, _TE_2], [_TE_3]))

    df = await client.tax_entities.list_df()

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["te-1", "te-2", "te-3"]
    assert {"legal_name", "tax_id", "npi"} <= set(df.columns)
    assert route.call_count == 2


@pytest.mark.asyncio
async def test_get(client, mock_api):
    route = mock_api.get(_DETAIL_URL).mock(return_value=httpx.Response(200, json=_TE_1))

    entity = await client.tax_entities.get("te-1")

    assert route.call_count == 1
    assert isinstance(entity, TaxEntity)
    assert entity.legal_name == "Test Group LLC"
    assert entity.tax_id == "00-0000001"


@pytest.mark.asyncio
async def test_get_not_found_raises(client, mock_api):
    mock_api.get(_DETAIL_URL).mock(return_value=httpx.Response(404, json={"detail": "Not found."}))

    with pytest.raises(AssuredNotFoundError):
        await client.tax_entities.get("te-1")


@pytest.mark.asyncio
async def test_create_sends_full_body(client, mock_api):
    route = mock_api.post(_LIST_URL).mock(
        return_value=httpx.Response(201, json={"id": "te-9", "legal_name": "New Entity"})
    )

    result = await client.tax_entities.create(
        TaxEntityCreate(
            client="cl-1", legal_name="New Entity", tax_id="00-0000009", npi="1234567893", incorporation_state="MD"
        )
    )

    assert result == {"id": "te-9", "legal_name": "New Entity"}
    assert route.calls.last.request.method == "POST"
    # exclude_none=True: unset optional fields are omitted, never sent as null
    assert json.loads(route.calls.last.request.content) == {
        "client": "cl-1",
        "legal_name": "New Entity",
        "tax_id": "00-0000009",
        "npi": "1234567893",
        "incorporation_state": "MD",
    }
