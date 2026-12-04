"""Tests for the practice locations resource."""

from __future__ import annotations

import json

import httpx
import pandas as pd
import pytest

from assured.models.practice_locations import (
    PracticeLocationCreate,
    PracticeLocationListParams,
    PracticeLocationProviderListParams,
    ProviderPracticeLocationsBulkCreate,
)
from assured.models.providers import PracticeLocationProvidersCreate
from tests.conftest import paginated_response
from tests.helpers import assert_followed_next, two_pages

_LOCATIONS_URL = "https://test-api.example.com/api/v1/clients/practice-locations/"
_LOCATION_DETAIL_URL = "https://test-api.example.com/api/v1/clients/practice-locations/loc-1/"
_PROVIDER_LIST_URL = "https://test-api.example.com/api/v1/users/practice-location-provider/"
_PROVIDER_DETAIL_URL = "https://test-api.example.com/api/v1/users/practice-location-provider/assoc-1/"
_PROVIDER_CREATE_URL = "https://test-api.example.com/api/v1/users/practice-location-providers/"
_PROVIDER_BULK_URL = "https://test-api.example.com/api/v1/users/provider-practice-locations-bulk/"
_MARK_PRIMARY_URL = "https://test-api.example.com/api/v1/users/mark-primary-practice-location/assoc-1/"


@pytest.mark.asyncio
async def test_list_practice_locations_is_archived_filter(client, mock_api):
    route = mock_api.get(_LOCATIONS_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {"id": "loc-1", "name": "Main Clinic", "mailing_state": "CA"},
                ]
            ),
        )
    )

    locations = await client.practice_locations.list(is_archived=False)
    assert len(locations) == 1
    assert locations[0].name == "Main Clinic"
    assert locations[0].mailing_state == "CA"
    assert "is_archived=false" in str(route.calls.last.request.url).lower()


@pytest.mark.asyncio
async def test_get_practice_location_new_fields(client, mock_api):
    mock_api.get(_LOCATION_DETAIL_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "loc-1",
                "name": "Main Clinic",
                "archived_at": "2026-01-15T10:30:00Z",
                "mailing_state": "TX",
            },
        )
    )

    location = await client.practice_locations.get("loc-1")
    assert location.id == "loc-1"
    assert location.archived_at is not None
    assert location.archived_at.year == 2026
    assert location.mailing_state == "TX"


@pytest.mark.asyncio
async def test_list_providers(client, mock_api):
    mock_api.get(_PROVIDER_LIST_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {
                        "id": "assoc-1",
                        "practice_location": "loc-1",
                        "provider": "prov-1",
                        "provider_name": "Dr. Smith",
                        "practice_location_name": "Main Clinic",
                        "is_primary_location": True,
                    },
                ]
            ),
        )
    )

    associations = await client.practice_locations.list_providers(PracticeLocationProviderListParams(provider="prov-1"))
    assert len(associations) == 1
    assert associations[0].provider_name == "Dr. Smith"
    assert associations[0].is_primary_location is True


@pytest.mark.asyncio
async def test_get_provider(client, mock_api):
    mock_api.get(_PROVIDER_DETAIL_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "assoc-1",
                "practice_location": "loc-1",
                "provider": "prov-1",
                "state": "CA",
                "npi": "1234567890",
                "archived_at": None,
            },
        )
    )

    association = await client.practice_locations.get_provider("assoc-1")
    assert association.id == "assoc-1"
    assert association.npi == "1234567890"
    assert association.archived_at is None


@pytest.mark.asyncio
async def test_delete_provider(client, mock_api):
    mock_api.delete(_PROVIDER_DETAIL_URL).mock(return_value=httpx.Response(204))

    result = await client.practice_locations.delete_provider("assoc-1")
    assert result is None


@pytest.mark.asyncio
async def test_create_provider(client, mock_api):
    route = mock_api.post(_PROVIDER_CREATE_URL).mock(
        return_value=httpx.Response(
            200,
            json={"providers": ["prov-1", "prov-2"], "practice_location": "loc-1"},
        )
    )

    result = await client.practice_locations.create_provider(
        PracticeLocationProvidersCreate(providers=["prov-1", "prov-2"], practice_location="loc-1")
    )
    assert result["practice_location"] == "loc-1"
    assert result["providers"] == ["prov-1", "prov-2"]
    assert route.called


@pytest.mark.asyncio
async def test_create_provider_locations_bulk(client, mock_api):
    mock_api.post(_PROVIDER_BULK_URL).mock(
        return_value=httpx.Response(
            201,
            json={"message": "Created", "created_count": 2, "skipped_count": 1},
        )
    )

    result = await client.practice_locations.create_provider_locations_bulk(
        ProviderPracticeLocationsBulkCreate(provider="prov-1", practice_locations=["loc-1", "loc-2", "loc-3"])
    )
    assert result["created_count"] == 2
    assert result["skipped_count"] == 1


@pytest.mark.asyncio
async def test_mark_primary(client, mock_api):
    route = mock_api.patch(_MARK_PRIMARY_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "assoc-1",
                "practice_location": "loc-1",
                "provider": "prov-1",
                "is_primary_location": True,
            },
        )
    )

    association = await client.practice_locations.mark_primary("assoc-1")
    assert association.id == "assoc-1"
    assert association.is_primary_location is True
    assert route.calls.last.request.content == b'{"is_primary_location":true}'


def _loc(loc_id: str) -> dict:
    return {"id": loc_id, "name": f"Test Clinic {loc_id}", "mailing_city": "Testville", "mailing_state": "MD"}


def _assoc(assoc_id: str) -> dict:
    return {
        "id": assoc_id,
        "practice_location": "loc-1",
        "provider": f"prov-{assoc_id}",
        "provider_name": f"Test Provider {assoc_id}",
    }


# ---- Practice locations ----


@pytest.mark.asyncio
async def test_list_sends_params(client, mock_api):
    route = mock_api.get(_LOCATIONS_URL).mock(
        return_value=httpx.Response(200, json=paginated_response([_loc("loc-1")]))
    )

    locations = await client.practice_locations.list(
        PracticeLocationListParams(search="Test", limit=1), ordering="name"
    )

    assert dict(route.calls.last.request.url.params) == {"search": "Test", "limit": "1", "ordering": "name"}
    assert locations[0].id == "loc-1"
    assert locations[0].mailing_city == "Testville"


@pytest.mark.asyncio
async def test_list_all_follows_pagination(client, mock_api):
    route = mock_api.get(_LOCATIONS_URL).mock(
        side_effect=two_pages(_LOCATIONS_URL, [_loc("loc-1"), _loc("loc-2")], [_loc("loc-3")])
    )

    locations = await client.practice_locations.list_all(PracticeLocationListParams(is_archived=False))

    assert [loc.id for loc in locations] == ["loc-1", "loc-2", "loc-3"]
    assert_followed_next(route, 2)
    assert all(c.request.url.params["is_archived"] == "false" for c in route.calls)


@pytest.mark.asyncio
async def test_list_df(client, mock_api):
    route = mock_api.get(_LOCATIONS_URL).mock(
        side_effect=two_pages(_LOCATIONS_URL, [_loc("loc-1"), _loc("loc-2")], [_loc("loc-3")])
    )

    df = await client.practice_locations.list_df()

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["loc-1", "loc-2", "loc-3"]
    assert {"name", "mailing_city", "mailing_state"} <= set(df.columns)
    assert route.call_count == 2


@pytest.mark.asyncio
async def test_create_posts_payload(client, mock_api):
    route = mock_api.post(_LOCATIONS_URL).mock(return_value=httpx.Response(201, json={"id": "loc-new"}))

    result = await client.practice_locations.create(
        PracticeLocationCreate(
            name="New Clinic",
            client="cl-1",
            tax_entity="te-1",
            mailing_city="Testville",
            mailing_state="MD",
            mailing_zip_code="21201",
        )
    )

    assert result == {"id": "loc-new"}
    assert route.calls.last.request.method == "POST"
    sent = json.loads(route.calls.last.request.content)
    assert sent["name"] == "New Clinic"
    assert sent["mailing_zip_code"] == "21201"
    assert sent["client"] == "cl-1"
    # exclude_none=True: unset optionals are omitted, never sent as null
    assert "mailing_street_address_2" not in sent
    assert None not in sent.values()


# ---- Provider associations ----


@pytest.mark.asyncio
async def test_list_providers_all_follows_pagination(client, mock_api):
    route = mock_api.get(_PROVIDER_LIST_URL).mock(
        side_effect=two_pages(_PROVIDER_LIST_URL, [_assoc("a1"), _assoc("a2")], [_assoc("a3")])
    )

    associations = await client.practice_locations.list_providers_all(
        PracticeLocationProviderListParams(practice_location="loc-1")
    )

    assert [a.id for a in associations] == ["a1", "a2", "a3"]
    assert associations[2].provider_name == "Test Provider a3"
    assert_followed_next(route, 2)
    assert all(c.request.url.params["practice_location"] == "loc-1" for c in route.calls)


@pytest.mark.asyncio
async def test_list_providers_df(client, mock_api):
    route = mock_api.get(_PROVIDER_LIST_URL).mock(
        side_effect=two_pages(_PROVIDER_LIST_URL, [_assoc("a1"), _assoc("a2")], [_assoc("a3")])
    )

    df = await client.practice_locations.list_providers_df(provider="prov-a1")

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["a1", "a2", "a3"]
    assert route.call_count == 2
    assert route.calls[0].request.url.params["provider"] == "prov-a1"


@pytest.mark.asyncio
async def test_delete_provider_returns_body_when_present(client, mock_api):
    route = mock_api.delete(_PROVIDER_DETAIL_URL).mock(return_value=httpx.Response(200, json={"detail": "deleted"}))

    result = await client.practice_locations.delete_provider("assoc-1")

    assert result == {"detail": "deleted"}
    assert route.calls.last.request.method == "DELETE"


@pytest.mark.asyncio
async def test_create_provider_sends_body(client, mock_api):
    route = mock_api.post(_PROVIDER_CREATE_URL).mock(return_value=httpx.Response(201, json={"providers": ["prov-1"]}))

    await client.practice_locations.create_provider(
        PracticeLocationProvidersCreate(providers=["prov-1"], practice_location="loc-1")
    )

    assert json.loads(route.calls.last.request.content) == {"providers": ["prov-1"], "practice_location": "loc-1"}


@pytest.mark.asyncio
async def test_create_provider_locations_bulk_sends_body(client, mock_api):
    route = mock_api.post(_PROVIDER_BULK_URL).mock(return_value=httpx.Response(201, json={"created_count": 2}))

    await client.practice_locations.create_provider_locations_bulk(
        ProviderPracticeLocationsBulkCreate(provider="prov-1", practice_locations=["loc-1", "loc-2"])
    )

    assert json.loads(route.calls.last.request.content) == {
        "provider": "prov-1",
        "practice_locations": ["loc-1", "loc-2"],
    }


@pytest.mark.asyncio
async def test_mark_primary_false_sends_false(client, mock_api):
    route = mock_api.patch(_MARK_PRIMARY_URL).mock(
        return_value=httpx.Response(200, json={"id": "assoc-1", "is_primary_location": False})
    )

    association = await client.practice_locations.mark_primary("assoc-1", is_primary_location=False)

    assert association.is_primary_location is False
    assert json.loads(route.calls.last.request.content) == {"is_primary_location": False}
