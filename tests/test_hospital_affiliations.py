"""Tests for the hospital affiliations resource.

The three affiliation families (admitting arrangements, admitting privileges,
non-admitting affiliations) share one shape, so each test is parametrized over them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx
import pandas as pd
import pytest

from assured.models.hospital_affiliations import (
    AdmittingArrangement,
    AdmittingArrangementCreate,
    AdmittingPrivilege,
    AdmittingPrivilegeCreate,
    HospitalAffiliationListParams,
    NonAdmittingAffiliation,
    NonAdmittingAffiliationCreate,
)
from tests.conftest import paginated_response
from tests.helpers import assert_followed_next, two_pages

_BASE = "https://test-api.example.com/api/v1/users"


@dataclass(frozen=True)
class Family:
    key: str
    path: str
    model: type
    create_model: type
    list_name: str
    all_name: str
    df_name: str
    get_name: str
    create_name: str
    type_field: str

    @property
    def url(self) -> str:
        return f"{_BASE}/{self.path}/"

    @property
    def detail_url(self) -> str:
        return f"{_BASE}/{self.path}/rec-1/"

    def record(self, rec_id: str) -> dict[str, Any]:
        return {
            "id": rec_id,
            "provider": "prov-1",
            "hospital_name": f"Test Hospital {rec_id}",
            self.type_field: "TYPE_A",
            "start_date": "2026-01-01",
        }


FAMILIES = [
    Family(
        key="arrangements",
        path="provider-hospital-with-admitting-arrangements",
        model=AdmittingArrangement,
        create_model=AdmittingArrangementCreate,
        list_name="list_arrangements",
        all_name="list_arrangements_all",
        df_name="list_arrangements_df",
        get_name="get_arrangement",
        create_name="create_arrangement",
        type_field="admitting_arrangement_status",
    ),
    Family(
        key="privileges",
        path="provider-hospital-with-admitting-privileges",
        model=AdmittingPrivilege,
        create_model=AdmittingPrivilegeCreate,
        list_name="list_privileges",
        all_name="list_privileges_all",
        df_name="list_privileges_df",
        get_name="get_privilege",
        create_name="create_privilege",
        type_field="privilege_status",
    ),
    Family(
        key="non_admitting",
        path="provider-hospital-with-non-admitting-affiliations",
        model=NonAdmittingAffiliation,
        create_model=NonAdmittingAffiliationCreate,
        list_name="list_non_admitting",
        all_name="list_non_admitting_all",
        df_name="list_non_admitting_df",
        get_name="get_non_admitting",
        create_name="create_non_admitting",
        type_field="non_admitting_affiliation_status",
    ),
]

by_family = pytest.mark.parametrize("fam", FAMILIES, ids=[f.key for f in FAMILIES])


@by_family
@pytest.mark.asyncio
async def test_list(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(
        return_value=httpx.Response(200, json=paginated_response([fam.record("rec-1"), fam.record("rec-2")]))
    )

    result = await getattr(client.hospital_affiliations, fam.list_name)(
        HospitalAffiliationListParams(provider="prov-1", limit=2)
    )

    assert route.call_count == 1
    assert route.calls.last.request.method == "GET"
    assert dict(route.calls.last.request.url.params) == {"provider": "prov-1", "limit": "2"}
    assert all(isinstance(r, fam.model) for r in result)
    assert [r.id for r in result] == ["rec-1", "rec-2"]
    assert result[0].hospital_name == "Test Hospital rec-1"
    assert getattr(result[0], fam.type_field) == "TYPE_A"


@by_family
@pytest.mark.asyncio
async def test_list_kwargs_override_params(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(return_value=httpx.Response(200, json=paginated_response([])))

    await getattr(client.hospital_affiliations, fam.list_name)(
        HospitalAffiliationListParams(provider="old", limit=5), provider="prov-9"
    )

    assert dict(route.calls.last.request.url.params) == {"provider": "prov-9", "limit": "5"}


@by_family
@pytest.mark.asyncio
async def test_list_all_follows_pagination(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(
        side_effect=two_pages(fam.url, [fam.record("rec-1"), fam.record("rec-2")], [fam.record("rec-3")])
    )

    result = await getattr(client.hospital_affiliations, fam.all_name)(provider="prov-1")

    assert [r.id for r in result] == ["rec-1", "rec-2", "rec-3"]
    assert all(isinstance(r, fam.model) for r in result)
    assert_followed_next(route, 2)
    assert all(c.request.url.params["provider"] == "prov-1" for c in route.calls)


@by_family
@pytest.mark.asyncio
async def test_list_df(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(
        side_effect=two_pages(fam.url, [fam.record("rec-1"), fam.record("rec-2")], [fam.record("rec-3")])
    )

    df = await getattr(client.hospital_affiliations, fam.df_name)()

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["rec-1", "rec-2", "rec-3"]
    assert {"hospital_name", fam.type_field} <= set(df.columns)
    assert route.call_count == 2


@by_family
@pytest.mark.asyncio
async def test_get(client, mock_api, fam):
    route = mock_api.get(fam.detail_url).mock(return_value=httpx.Response(200, json=fam.record("rec-1")))

    result = await getattr(client.hospital_affiliations, fam.get_name)("rec-1")

    assert route.call_count == 1
    assert isinstance(result, fam.model)
    assert result.id == "rec-1"
    assert result.provider == "prov-1"


@by_family
@pytest.mark.asyncio
async def test_create_sends_body(client, mock_api, fam):
    route = mock_api.post(fam.url).mock(return_value=httpx.Response(201, json={"id": "rec-new"}))

    payload = fam.create_model(
        provider="prov-1",
        hospital_name="Test Hospital",
        state="MD",
        country="US",
        city="Testville",
        zip_code="21201",
        street_1="1 Test St",
        phone_number="555-0100",
        admitter="Test Admitter",
        description="Test description",
        **{fam.type_field: "TYPE_A"},
    )
    result = await getattr(client.hospital_affiliations, fam.create_name)(payload)

    assert result == {"id": "rec-new"}
    assert route.calls.last.request.method == "POST"
    sent = json.loads(route.calls.last.request.content)
    assert sent["provider"] == "prov-1"
    assert sent["hospital_name"] == "Test Hospital"
    assert sent[fam.type_field] == "TYPE_A"
    # exclude_none=True: unset optional fields are omitted, never sent as null
    assert "start_date" not in sent
    assert "end_date" not in sent
    assert None not in sent.values()
