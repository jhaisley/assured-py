"""Tests for the tasks resource."""

from __future__ import annotations

import json

import httpx
import pandas as pd
import pytest

from assured.models.tasks import ExpirableListParams, ExpirableUpdate, TaskCreate, TaskListParams
from tests.conftest import paginated_response
from tests.helpers import assert_followed_next, two_pages

_EXPIRABLES_URL = "https://test-api.example.com/api/v1/task-management/expirables/"
_EXPIRABLE_DETAIL_URL = "https://test-api.example.com/api/v1/task-management/expirables/exp-1/"
_TASKS_URL = "https://test-api.example.com/api/v1/task-management/tasks/"
_TASK_DETAIL_URL = "https://test-api.example.com/api/v1/task-management/tasks/task-1/"
_TASK_TIMELINE_URL = "https://test-api.example.com/api/v1/task-management/task-timelines/task-1/"


@pytest.mark.asyncio
async def test_list_expirables(client, mock_api):
    mock_api.get(_EXPIRABLES_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {"id": "exp-1", "name": "License Renewal", "archived": False},
                ]
            ),
        )
    )

    tasks = await client.tasks.list_expirables()
    assert len(tasks) == 1
    assert tasks[0].name == "License Renewal"


@pytest.mark.asyncio
async def test_get_expirable(client, mock_api):
    mock_api.get(_EXPIRABLE_DETAIL_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "exp-1",
                "name": "License Renewal",
                "archived": False,
                "assignee_name": "Jane Doe",
                "client_details": {"id": "client-1", "name": "Acme Health"},
            },
        )
    )

    task = await client.tasks.get_expirable("exp-1")
    assert task.id == "exp-1"
    assert task.archived is False
    assert task.assignee_name == "Jane Doe"


@pytest.mark.asyncio
async def test_update_expirable(client, mock_api):
    route = mock_api.patch(_EXPIRABLE_DETAIL_URL).mock(
        return_value=httpx.Response(
            200,
            json={"id": "exp-1", "name": "License Renewal", "archived": True},
        )
    )

    task = await client.tasks.update_expirable("exp-1", ExpirableUpdate(archived=True))
    assert task.archived is True
    assert route.calls.last.request.content == b'{"archived":true}'


@pytest.mark.asyncio
async def test_list_tasks(client, mock_api):
    mock_api.get(_TASKS_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {"id": "task-1", "name": "Follow up", "status": "OPEN"},
                ]
            ),
        )
    )

    tasks = await client.tasks.list_tasks()
    assert len(tasks) == 1
    assert tasks[0].status == "OPEN"


@pytest.mark.asyncio
async def test_create_task(client, mock_api):
    mock_api.post(_TASKS_URL).mock(
        return_value=httpx.Response(
            201,
            json={"id": "new-task", "name": "New Task", "status": "OPEN"},
        )
    )

    result = await client.tasks.create_task(TaskCreate(name="New Task"))
    assert result["id"] == "new-task"


@pytest.mark.asyncio
async def test_get_task(client, mock_api):
    mock_api.get(_TASK_DETAIL_URL).mock(
        return_value=httpx.Response(
            200,
            json={"id": "task-1", "name": "Follow up", "status": "OPEN"},
        )
    )

    task = await client.tasks.get_task("task-1")
    assert task.id == "task-1"


@pytest.mark.asyncio
async def test_list_expirables_df(client, mock_api):
    mock_api.get(_EXPIRABLES_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {"id": "exp-1", "name": "License Renewal"},
                ]
            ),
        )
    )

    df = await client.tasks.list_expirables_df()
    assert len(df) == 1
    assert "name" in df.columns


def _exp(exp_id: str) -> dict:
    return {"id": exp_id, "name": f"License Renewal {exp_id}"}


def _task(task_id: str) -> dict:
    return {"id": task_id, "name": f"Follow up {task_id}", "status": "OPEN"}


# ---- Expirables ----


@pytest.mark.asyncio
async def test_list_expirables_sends_params(client, mock_api):
    route = mock_api.get(_EXPIRABLES_URL).mock(return_value=httpx.Response(200, json=paginated_response([_exp("e1")])))

    result = await client.tasks.list_expirables(ExpirableListParams(archived=False, limit=1), assignee="user-1")

    assert dict(route.calls.last.request.url.params) == {"archived": "false", "limit": "1", "assignee": "user-1"}
    assert result[0].id == "e1"


@pytest.mark.asyncio
async def test_list_expirables_all_follows_pagination(client, mock_api):
    route = mock_api.get(_EXPIRABLES_URL).mock(
        side_effect=two_pages(_EXPIRABLES_URL, [_exp("e1"), _exp("e2")], [_exp("e3")])
    )

    result = await client.tasks.list_expirables_all(ExpirableListParams(archived=False))

    assert [e.id for e in result] == ["e1", "e2", "e3"]
    assert_followed_next(route, 2)
    assert all(c.request.url.params["archived"] == "false" for c in route.calls)


@pytest.mark.asyncio
async def test_update_expirable_sends_only_set_fields(client, mock_api):
    route = mock_api.patch(_EXPIRABLE_DETAIL_URL).mock(
        return_value=httpx.Response(200, json={"id": "exp-1", "name": "License Renewal"})
    )

    updated = await client.tasks.update_expirable("exp-1", ExpirableUpdate())

    assert updated.id == "exp-1"
    assert route.calls.last.request.method == "PATCH"
    assert json.loads(route.calls.last.request.content) == {}


# ---- Tasks ----


@pytest.mark.asyncio
async def test_list_tasks_sends_params(client, mock_api):
    route = mock_api.get(_TASKS_URL).mock(return_value=httpx.Response(200, json=paginated_response([_task("t1")])))

    result = await client.tasks.list_tasks(TaskListParams(assignee="user-1"), limit=1)

    assert dict(route.calls.last.request.url.params) == {"assignee": "user-1", "limit": "1"}
    assert result[0].status == "OPEN"


@pytest.mark.asyncio
async def test_list_tasks_all_follows_pagination(client, mock_api):
    route = mock_api.get(_TASKS_URL).mock(side_effect=two_pages(_TASKS_URL, [_task("t1"), _task("t2")], [_task("t3")]))

    result = await client.tasks.list_tasks_all(TaskListParams(assignee="user-1"))

    assert [t.id for t in result] == ["t1", "t2", "t3"]
    assert_followed_next(route, 2)
    assert all(c.request.url.params["assignee"] == "user-1" for c in route.calls)


@pytest.mark.asyncio
async def test_list_tasks_df(client, mock_api):
    route = mock_api.get(_TASKS_URL).mock(side_effect=two_pages(_TASKS_URL, [_task("t1"), _task("t2")], [_task("t3")]))

    df = await client.tasks.list_tasks_df()

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["t1", "t2", "t3"]
    assert "status" in df.columns
    assert route.call_count == 2


@pytest.mark.asyncio
async def test_create_task_sends_body(client, mock_api):
    route = mock_api.post(_TASKS_URL).mock(return_value=httpx.Response(201, json={"id": "new-task"}))

    await client.tasks.create_task(TaskCreate(name="Call payer", status="OPEN", assignee="user-1"))

    assert route.calls.last.request.method == "POST"
    sent = json.loads(route.calls.last.request.content)
    assert sent["name"] == "Call payer"
    assert sent["status"] == "OPEN"
    assert sent["assignee"] == "user-1"
    assert "description" not in sent
    assert None not in sent.values()


# ---- Timeline ----

_TIMELINE = [
    {"id": "tl-1", "action": "CREATED", "log_type": "TASK"},
    {"id": "tl-2", "action": "UPDATED", "log_type": "TASK"},
]


@pytest.mark.asyncio
async def test_get_timeline_from_bare_list(client, mock_api):
    route = mock_api.get(_TASK_TIMELINE_URL).mock(return_value=httpx.Response(200, json=_TIMELINE))

    entries = await client.tasks.get_timeline("task-1")

    assert route.call_count == 1
    assert [e.id for e in entries] == ["tl-1", "tl-2"]
    assert entries[1].action == "UPDATED"


@pytest.mark.asyncio
async def test_get_timeline_from_paginated_results(client, mock_api):
    mock_api.get(_TASK_TIMELINE_URL).mock(return_value=httpx.Response(200, json=paginated_response(_TIMELINE)))

    entries = await client.tasks.get_timeline("task-1")

    assert [e.id for e in entries] == ["tl-1", "tl-2"]


@pytest.mark.asyncio
async def test_get_timeline_empty_object_yields_empty_list(client, mock_api):
    mock_api.get(_TASK_TIMELINE_URL).mock(return_value=httpx.Response(200, json={}))

    assert await client.tasks.get_timeline("task-1") == []
