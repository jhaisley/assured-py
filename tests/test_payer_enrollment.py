"""Tests for the payer enrollment resource."""

from __future__ import annotations

import json

import httpx
import pandas as pd
import pytest

from assured.models.payer_enrollment import (
    ActiveEnrollmentListParams,
    BulkOaAssignment,
    EnrollmentListParams,
    EnrollmentRequestStatusUpdate,
    EnrollmentTimelineEntry,
    EnrollmentTimelineParams,
    ExistingGroupEnrollment,
    ExistingGroupEnrollmentCreate,
    ExistingProviderEnrollmentCreate,
    GroupEnrollmentRequestCreate,
    ProviderEnrollmentRequestCreate,
)
from tests.conftest import paginated_response
from tests.helpers import assert_followed_next, two_pages

_BASE = "https://test-api.example.com/api/v1/payer-enrollment"
_DETAIL_URL = f"{_BASE}/enrollment-request-detail/req-1/"
_UPDATE_STATUS_URL = f"{_BASE}/enrollment-request-update-status/req-1/"
_TIMELINE_URL = f"{_BASE}/enrollment-request-timeline/"
_ADD_GROUP_URL = f"{_BASE}/add-existing-group-enrollment/"
_ADD_PROVIDER_URL = f"{_BASE}/add-existing-provider-enrollment/"
_BULK_OA_URL = f"{_BASE}/self-serve/bulk-oa-assignment/"
_GROUP_ENROLL_URL = f"{_BASE}/group-enrollment-request/"
_PROVIDER_ENROLL_URL = f"{_BASE}/provider-enrollment-request/"
_HEALTH_PLAN_URL = f"{_BASE}/health-plan/"
_ENROLLMENT_LIST_URL = f"{_BASE}/enrollment-request-list/"
_ACTIVE_URL = f"{_BASE}/active-enrollment-list/"
_SELECTABLE_OA_URL = f"{_BASE}/payer-enrollment-request-reassignment-selectable-oa-users-list/"


@pytest.mark.asyncio
async def test_get_request_detail(client, mock_api):
    mock_api.get(_DETAIL_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "req-1",
                "request_id": "PE-0001",
                "enrollment_type": "PROVIDER",
                "status": "SUBMITTED",
                "created_at": "2026-07-16T11:36:10.167Z",
                "health_plan_name": "Acme Health",
                "state": "MD",
                "retrigger_attempts": 2,
                "group_providers": [{"id": "prov-1", "full_name": "Doc Test"}],
                "oa_actions_available": {"can_update": True, "can_view": True},
                "billing_enabled": True,
            },
        )
    )

    detail = await client.payer_enrollment.get_request_detail("req-1")
    assert detail.id == "req-1"
    assert detail.status == "SUBMITTED"
    assert detail.created_at.year == 2026
    assert detail.group_providers[0].full_name == "Doc Test"
    assert detail.oa_actions_available["can_update"] is True


@pytest.mark.asyncio
async def test_update_request_status(client, mock_api):
    route = mock_api.patch(_UPDATE_STATUS_URL).mock(
        return_value=httpx.Response(
            200,
            json={"status": "CANCELLED", "proof_of_documents": []},
        )
    )

    result = await client.payer_enrollment.update_request_status(
        "req-1",
        EnrollmentRequestStatusUpdate(status="CANCELLED", status_reason="DUPLICATE_REQUEST"),
    )
    assert result["status"] == "CANCELLED"
    sent = json.loads(route.calls.last.request.content)
    assert sent == {"status": "CANCELLED", "status_reason": "DUPLICATE_REQUEST"}


@pytest.mark.asyncio
async def test_list_enrollment_timeline(client, mock_api):
    mock_api.get(_TIMELINE_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {
                        "id": "tl-1",
                        "enrollment_request": "req-1",
                        "change_type": "STATUS_CHANGE",
                        "status": "SUBMITTED",
                        "created_at": "2026-07-16T11:36:10.167Z",
                        "updated_by_full_name": "Ops Analyst",
                        "proof_of_documents": ["doc-1"],
                    },
                ]
            ),
        )
    )

    entries = await client.payer_enrollment.list_enrollment_timeline(
        EnrollmentTimelineParams(enrollment_request="req-1")
    )
    assert len(entries) == 1
    assert entries[0].change_type == "STATUS_CHANGE"
    assert entries[0].updated_by_full_name == "Ops Analyst"


@pytest.mark.asyncio
async def test_list_enrollment_timeline_df(client, mock_api):
    mock_api.get(_TIMELINE_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {"id": "tl-1", "enrollment_request": "req-1", "change_type": "NEW_FOLLOWUP"},
                ]
            ),
        )
    )

    df = await client.payer_enrollment.list_enrollment_timeline_df()
    assert len(df) == 1
    assert "change_type" in df.columns


@pytest.mark.asyncio
async def test_add_existing_group_enrollment(client, mock_api):
    mock_api.post(_ADD_GROUP_URL).mock(
        return_value=httpx.Response(
            201,
            json={
                "id": "ge-1",
                "tax_entity": "te-1",
                "state": "MD",
                "health_plan": "hp-1",
                "primary_practice_location": "loc-1",
                "par_status": "PAR",
                "client": "client-1",
                "effective_date": "2026-01-01",
            },
        )
    )

    result = await client.payer_enrollment.add_existing_group_enrollment(
        ExistingGroupEnrollmentCreate(
            tax_entity="te-1",
            state="MD",
            health_plan="hp-1",
            primary_practice_location="loc-1",
            par_status="PAR",
            client="client-1",
        )
    )
    assert result.id == "ge-1"
    assert result.state == "MD"


@pytest.mark.asyncio
async def test_add_existing_provider_enrollment(client, mock_api):
    mock_api.post(_ADD_PROVIDER_URL).mock(
        return_value=httpx.Response(
            201,
            json={
                "id": "pe-1",
                "provider": "prov-1",
                "tax_entity": "te-1",
                "state": "MD",
                "health_plan": "hp-1",
                "primary_practice_location": "loc-1",
                "par_status": "PAR",
                "client": "client-1",
            },
        )
    )

    result = await client.payer_enrollment.add_existing_provider_enrollment(
        ExistingProviderEnrollmentCreate(
            provider="prov-1",
            tax_entity="te-1",
            state="MD",
            health_plan="hp-1",
            primary_practice_location="loc-1",
            par_status="PAR",
            client="client-1",
        )
    )
    assert result.id == "pe-1"
    assert result.client == "client-1"


@pytest.mark.asyncio
async def test_bulk_oa_assignment(client, mock_api):
    route = mock_api.post(_BULK_OA_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "message": "2 requests assigned",
                "assigned_oas_data": [{"id": "oa-1", "count": 2, "first_name": "Ops"}],
            },
        )
    )

    result = await client.payer_enrollment.bulk_oa_assignment(
        BulkOaAssignment(
            oas_to_assign=["oa-1"],
            request_phase=["SUBMISSION_PHASE"],
            states=["MD"],
        )
    )
    assert result["message"] == "2 requests assigned"
    sent = json.loads(route.calls.last.request.content)
    assert sent["oas_to_assign"] == ["oa-1"]
    assert sent["request_phase"] == ["SUBMISSION_PHASE"]
    assert sent["states"] == ["MD"]
    # unset id lists are omitted rather than sent as null
    assert "health_plan_ids" not in sent
    assert "enrollment_request_ids" not in sent


def test_v2_array_shapes_validate():
    group = ExistingGroupEnrollment.model_validate(
        {"id": "g-1", "lobs": ["Commercial"], "welcome_letters": [], "contract_files": [], "fee_structures": []}
    )
    assert group.lobs == ["Commercial"]
    assert group.welcome_letters == []
    entry = EnrollmentTimelineEntry.model_validate({"id": "tl-1", "contracting_status_files": []})
    assert entry.contracting_status_files == []


@pytest.mark.asyncio
async def test_list_reassignment_selectable_oa_users(client, mock_api):
    route = mock_api.get(_SELECTABLE_OA_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {"id": "oa-1", "oa_full_name": "Ops Analyst"},
                ]
            ),
        )
    )

    users = await client.payer_enrollment.list_reassignment_selectable_oa_users("req-1", search="Ops")
    assert len(users) == 1
    assert users[0].oa_full_name == "Ops Analyst"
    sent_url = route.calls.last.request.url
    assert sent_url.params["enrollment_request"] == "req-1"
    assert sent_url.params["search"] == "Ops"


# ---- Create requests ----


@pytest.mark.asyncio
async def test_create_group_enrollment(client, mock_api):
    route = mock_api.post(_GROUP_ENROLL_URL).mock(return_value=httpx.Response(201, json={"id": "req-9"}))

    result = await client.payer_enrollment.create_group_enrollment(
        GroupEnrollmentRequestCreate(
            tax_entity="te-1",
            state="MD",
            health_plan="hp-1",
            lobs=["Commercial"],
            type_2_npi="1234567893",
            enroll_providers=True,
            group_providers=["prov-1", "prov-2"],
            primary_practice_location="loc-1",
        )
    )

    assert result == {"id": "req-9"}
    assert route.calls.last.request.method == "POST"
    sent = json.loads(route.calls.last.request.content)
    assert sent["tax_entity"] == "te-1"
    assert sent["group_providers"] == ["prov-1", "prov-2"]
    assert sent["enroll_providers"] is True
    # exclude_none=True: unset optionals are omitted, never sent as null
    assert sent["lobs"] == ["Commercial"]
    assert sent["type_2_npi"] == "1234567893"
    assert "notes" not in sent
    assert "other_practice_locations" not in sent
    assert None not in sent.values()


@pytest.mark.asyncio
async def test_create_provider_enrollment(client, mock_api):
    route = mock_api.post(_PROVIDER_ENROLL_URL).mock(return_value=httpx.Response(201, json={"id": "req-10"}))

    result = await client.payer_enrollment.create_provider_enrollment(
        ProviderEnrollmentRequestCreate(
            provider="prov-1",
            tax_entity="te-1",
            state="MD",
            health_plan="hp-1",
            lobs=["Medicaid"],
            primary_practice_location="loc-1",
            request_type="NEW",
        )
    )

    assert result == {"id": "req-10"}
    assert route.calls.last.request.method == "POST"
    sent = json.loads(route.calls.last.request.content)
    assert sent["provider"] == "prov-1"
    assert sent["request_type"] == "NEW"
    assert "effective_date" not in sent
    assert None not in sent.values()


# ---- Health plans ----

_PLAN_1 = {"id": "hp-1", "name": "Acme Gold", "state": ["MD"], "lob": ["Commercial"]}
_PLAN_2 = {"id": "hp-2", "name": "Acme Silver", "state": ["MD"], "lob": ["Commercial"]}
_PLAN_3 = {"id": "hp-3", "name": "Beta Basic", "state": ["VA"], "lob": ["Medicaid"]}


@pytest.mark.asyncio
async def test_list_health_plans_sends_only_given_params(client, mock_api):
    route = mock_api.get(_HEALTH_PLAN_URL).mock(
        return_value=httpx.Response(200, json=paginated_response([_PLAN_1, _PLAN_2]))
    )

    plans = await client.payer_enrollment.list_health_plans(limit=2, offset=4, search="Acme")

    assert dict(route.calls.last.request.url.params) == {"limit": "2", "offset": "4", "search": "Acme"}
    assert [p.id for p in plans] == ["hp-1", "hp-2"]
    assert plans[0].state == ["MD"]


@pytest.mark.asyncio
async def test_list_health_plans_no_params(client, mock_api):
    route = mock_api.get(_HEALTH_PLAN_URL).mock(return_value=httpx.Response(200, json=paginated_response([_PLAN_1])))

    await client.payer_enrollment.list_health_plans()

    assert dict(route.calls.last.request.url.params) == {}


@pytest.mark.asyncio
async def test_list_health_plans_all_follows_pagination(client, mock_api):
    route = mock_api.get(_HEALTH_PLAN_URL).mock(side_effect=two_pages(_HEALTH_PLAN_URL, [_PLAN_1, _PLAN_2], [_PLAN_3]))

    plans = await client.payer_enrollment.list_health_plans_all(search="a")

    assert [p.id for p in plans] == ["hp-1", "hp-2", "hp-3"]
    assert_followed_next(route, 2)
    assert all(c.request.url.params["search"] == "a" for c in route.calls)


@pytest.mark.asyncio
async def test_list_health_plans_all_without_search(client, mock_api):
    route = mock_api.get(_HEALTH_PLAN_URL).mock(return_value=httpx.Response(200, json=paginated_response([_PLAN_1])))

    plans = await client.payer_enrollment.list_health_plans_all()

    assert len(plans) == 1
    assert "search" not in route.calls.last.request.url.params


@pytest.mark.asyncio
async def test_list_health_plans_df(client, mock_api):
    route = mock_api.get(_HEALTH_PLAN_URL).mock(side_effect=two_pages(_HEALTH_PLAN_URL, [_PLAN_1, _PLAN_2], [_PLAN_3]))

    df = await client.payer_enrollment.list_health_plans_df(search="a")

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["hp-1", "hp-2", "hp-3"]
    assert route.call_count == 2
    assert route.calls[0].request.url.params["search"] == "a"


@pytest.mark.asyncio
async def test_list_health_plans_df_without_search(client, mock_api):
    route = mock_api.get(_HEALTH_PLAN_URL).mock(return_value=httpx.Response(200, json=paginated_response([_PLAN_1])))

    df = await client.payer_enrollment.list_health_plans_df()

    assert len(df) == 1
    assert "search" not in route.calls.last.request.url.params


# ---- Enrollment requests list ----

_REQ_1 = {
    "id": "req-1",
    "status": "SUBMITTED",
    "enrollment_type": "PROVIDER",
    "provider_full_name": "Test Provider",
    "health_plan_id": "hp-1",
    "created_at": "2026-07-16T11:36:10.167Z",
}
_REQ_2 = {"id": "req-2", "status": "CANCELLED", "enrollment_type": "GROUP", "health_plan_id": "hp-2"}
_REQ_3 = {"id": "req-3", "status": "SUBMITTED", "enrollment_type": "GROUP", "health_plan_id": "hp-3"}


@pytest.mark.asyncio
async def test_list_enrollment_requests(client, mock_api):
    route = mock_api.get(_ENROLLMENT_LIST_URL).mock(
        return_value=httpx.Response(200, json=paginated_response([_REQ_1, _REQ_2]))
    )

    requests = await client.payer_enrollment.list_enrollment_requests(
        EnrollmentListParams(status="SUBMITTED", limit=2), search="Acme"
    )

    assert dict(route.calls.last.request.url.params) == {"status": "SUBMITTED", "limit": "2", "search": "Acme"}
    assert [r.id for r in requests] == ["req-1", "req-2"]
    assert requests[0].provider_full_name == "Test Provider"
    assert requests[0].created_at.year == 2026


@pytest.mark.asyncio
async def test_list_enrollment_requests_all_follows_pagination(client, mock_api):
    route = mock_api.get(_ENROLLMENT_LIST_URL).mock(
        side_effect=two_pages(_ENROLLMENT_LIST_URL, [_REQ_1, _REQ_2], [_REQ_3])
    )

    requests = await client.payer_enrollment.list_enrollment_requests_all(EnrollmentListParams(status="SUBMITTED"))

    assert [r.id for r in requests] == ["req-1", "req-2", "req-3"]
    assert_followed_next(route, 2)
    assert all(c.request.url.params["status"] == "SUBMITTED" for c in route.calls)


@pytest.mark.asyncio
async def test_list_enrollment_requests_df(client, mock_api):
    route = mock_api.get(_ENROLLMENT_LIST_URL).mock(
        side_effect=two_pages(_ENROLLMENT_LIST_URL, [_REQ_1, _REQ_2], [_REQ_3])
    )

    df = await client.payer_enrollment.list_enrollment_requests_df()

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["req-1", "req-2", "req-3"]
    assert "status" in df.columns
    assert route.call_count == 2


# ---- Timeline (all) ----


@pytest.mark.asyncio
async def test_list_enrollment_timeline_all_follows_pagination(client, mock_api):
    first = [
        {"id": "tl-1", "enrollment_request": "req-1", "change_type": "STATUS_CHANGE"},
        {"id": "tl-2", "enrollment_request": "req-1", "change_type": "NEW_FOLLOWUP"},
    ]
    second = [{"id": "tl-3", "enrollment_request": "req-1", "change_type": "STATUS_CHANGE"}]
    route = mock_api.get(_TIMELINE_URL).mock(side_effect=two_pages(_TIMELINE_URL, first, second))

    entries = await client.payer_enrollment.list_enrollment_timeline_all(
        EnrollmentTimelineParams(enrollment_request="req-1")
    )

    assert [e.id for e in entries] == ["tl-1", "tl-2", "tl-3"]
    assert_followed_next(route, 2)
    assert all(c.request.url.params["enrollment_request"] == "req-1" for c in route.calls)


# ---- Selectable OA users ----


@pytest.mark.asyncio
async def test_list_reassignment_selectable_oa_users_paging_params(client, mock_api):
    route = mock_api.get(_SELECTABLE_OA_URL).mock(return_value=httpx.Response(200, json=paginated_response([])))

    users = await client.payer_enrollment.list_reassignment_selectable_oa_users("req-1", limit=10, offset=20)

    assert users == []
    assert dict(route.calls.last.request.url.params) == {"enrollment_request": "req-1", "limit": "10", "offset": "20"}


@pytest.mark.asyncio
async def test_list_reassignment_selectable_oa_users_all(client, mock_api):
    route = mock_api.get(_SELECTABLE_OA_URL).mock(
        side_effect=two_pages(
            _SELECTABLE_OA_URL,
            [{"id": "oa-1", "oa_full_name": "Ops One"}, {"id": "oa-2", "oa_full_name": "Ops Two"}],
            [{"id": "oa-3", "oa_full_name": "Ops Three"}],
        )
    )

    users = await client.payer_enrollment.list_reassignment_selectable_oa_users_all("req-1", search="Ops")

    assert [u.id for u in users] == ["oa-1", "oa-2", "oa-3"]
    assert users[2].oa_full_name == "Ops Three"
    assert_followed_next(route, 2)
    for call in route.calls:
        assert call.request.url.params["enrollment_request"] == "req-1"
        assert call.request.url.params["search"] == "Ops"


@pytest.mark.asyncio
async def test_list_reassignment_selectable_oa_users_all_without_search(client, mock_api):
    route = mock_api.get(_SELECTABLE_OA_URL).mock(
        return_value=httpx.Response(200, json=paginated_response([{"id": "oa-1"}]))
    )

    users = await client.payer_enrollment.list_reassignment_selectable_oa_users_all("req-1")

    assert len(users) == 1
    assert dict(route.calls.last.request.url.params) == {"enrollment_request": "req-1"}


# ---- Active enrollments ----

_ACTIVE_1 = {
    "id": "ae-1",
    "provider_full_name": "Test Provider",
    "health_plan_name": "Acme Gold",
    "participation_status": "ACTIVE",
}
_ACTIVE_2 = {
    "id": "ae-2",
    "provider_full_name": "Test Provider Two",
    "health_plan_name": "Acme Silver",
    "participation_status": "ACTIVE",
}
_ACTIVE_3 = {
    "id": "ae-3",
    "provider_full_name": "Test Provider Three",
    "health_plan_name": "Beta Basic",
    "participation_status": "ENDED",
}


@pytest.mark.asyncio
async def test_list_active_enrollments(client, mock_api):
    route = mock_api.get(_ACTIVE_URL).mock(return_value=httpx.Response(200, json=paginated_response([_ACTIVE_1])))

    active = await client.payer_enrollment.list_active_enrollments(ActiveEnrollmentListParams(limit=1, ordering="id"))

    assert dict(route.calls.last.request.url.params) == {"limit": "1", "ordering": "id"}
    assert active[0].id == "ae-1"
    assert active[0].health_plan_name == "Acme Gold"


@pytest.mark.asyncio
async def test_list_active_enrollments_all_follows_pagination(client, mock_api):
    route = mock_api.get(_ACTIVE_URL).mock(side_effect=two_pages(_ACTIVE_URL, [_ACTIVE_1, _ACTIVE_2], [_ACTIVE_3]))

    active = await client.payer_enrollment.list_active_enrollments_all(search="Test")

    assert [a.id for a in active] == ["ae-1", "ae-2", "ae-3"]
    assert active[2].participation_status == "ENDED"
    assert_followed_next(route, 2)


@pytest.mark.asyncio
async def test_list_active_enrollments_df(client, mock_api):
    route = mock_api.get(_ACTIVE_URL).mock(side_effect=two_pages(_ACTIVE_URL, [_ACTIVE_1, _ACTIVE_2], [_ACTIVE_3]))

    df = await client.payer_enrollment.list_active_enrollments_df()

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["ae-1", "ae-2", "ae-3"]
    assert route.call_count == 2
