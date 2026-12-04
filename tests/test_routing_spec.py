"""Every endpoint the SDK calls routes to a host that actually serves it.

The SDK's endpoints are found by reading the resource modules' source (AST),
so a new endpoint is checked the moment it is added, with no list to keep in
sync. They are compared with a snapshot of the new Assured platform's OpenAPI
spec (``tests/data/assured-platform-v2.openapi.json``, fetched from
``https://app.withassured.com/api/v1/openapi.json``):

* an endpoint the new platform does not serve must route to the legacy host
  (Assured Core) by default, or it would 404 once ``legacy_base_url`` is set;
* an endpoint the new platform does serve must route there, unless its area is
  on the short allow-list of deliberate exceptions below.

Refresh the snapshot when Assured moves another area, then adjust
``DEFAULT_LEGACY_AREAS`` until this passes.
"""

from __future__ import annotations

import ast
import json
import re
from functools import cache
from pathlib import Path
from urllib.parse import urlsplit

import pytest

import assured.resources
from assured.routing import DEFAULT_LEGACY_AREAS, area_for

SPEC = Path(__file__).parent / "data" / "assured-platform-v2.openapi.json"
RESOURCES = Path(assured.resources.__file__).parent

# On the new platform, but kept on Assured Core on purpose: the SDK
# authenticates them with a JWT from Core's login (removed on the new
# platform) and, for documents, links an s3:// object from Core's files/handle.
LEGACY_ON_PURPOSE = frozenset({"documents", "ssn"})

_CLIENT_HELPERS = {
    "_get": "GET",
    "_get_page": "GET",
    "_get_all_pages": "GET",
    "_post": "POST",
    "_patch": "PATCH",
    "_delete": "DELETE",
}
_DIRECT_HTTP = {"get": "GET", "post": "POST", "patch": "PATCH", "put": "PUT", "delete": "DELETE"}

Endpoint = tuple[str, str]  # (METHOD, normalised path)


def _norm(path: str) -> str:
    """``/api/v1/users/x/{id}/?q=1`` -> ``/users/x/{id}``."""
    path = path.split("?", 1)[0].removeprefix("/api/v1").rstrip("/")
    return re.sub(r"\{[^}]*\}", "{id}", path)


def _route_path(path: str) -> str:
    """A concrete request path for a normalised template."""
    return "/api/v1" + path.replace("{id}", "x") + "/"


@cache
def spec_endpoints() -> frozenset[Endpoint]:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    methods = {"get", "post", "put", "patch", "delete"}
    return frozenset((m.upper(), _norm(p)) for p, ops in spec["paths"].items() for m in ops if m in methods)


class _Resolver:
    """Turns a call's path argument back into its ``/api/v1/...`` template."""

    def __init__(self, consts: dict[str, str | list[str]], func: ast.AST) -> None:
        self.consts = consts
        self.assigns = sorted(
            (node.lineno, node.targets[0].id, node.value)
            for node in ast.walk(func)
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
        )

    def resolve(self, node: ast.AST, line: int) -> str | list[str] | None:
        """A path template, or every value of a module-level dict of them."""
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in self.consts:
                return self.consts[node.id]
            earlier = [value for lineno, name, value in self.assigns if name == node.id and lineno < line]
            return self.resolve(earlier[-1], line) if earlier else None
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
            return self.consts.get(node.value.id)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
            return self.resolve(node.func.value, line)
        if isinstance(node, ast.JoinedStr):
            parts = [v.value if isinstance(v, ast.Constant) else "{id}" for v in node.values]
            return "".join(str(p) for p in parts)
        return None


def _is_client_helper(call: ast.Call) -> bool:
    f = call.func
    return (
        isinstance(f, ast.Attribute)
        and f.attr in _CLIENT_HELPERS
        and isinstance(f.value, ast.Attribute)
        and f.value.attr == "_client"
    )


@cache
def sdk_endpoints() -> dict[Endpoint, frozenset[str]]:
    """(method, path) -> the resource functions that call it."""
    found: dict[Endpoint, set[str]] = {}
    for module in sorted(RESOURCES.glob("*.py")):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        consts = {
            node.targets[0].id: node.value.value
            for node in tree.body
            if isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
            and node.value.value.startswith("/api/v1/")
        }
        # Module-level dicts of path templates, e.g. a record-type -> route map.
        consts.update(
            {
                node.targets[0].id: [v.value for v in node.value.values]
                for node in tree.body
                if isinstance(node, ast.Assign)
                and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Dict)
                and node.value.values
                and all(
                    isinstance(v, ast.Constant) and isinstance(v.value, str) and v.value.startswith("/api/v1/")
                    for v in node.value.values
                )
            }
        )
        for func in ast.walk(tree):
            if not isinstance(func, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            where = f"{module.stem}.{func.name}"
            resolver = _Resolver(consts, func)
            calls = [n for n in ast.walk(func) if isinstance(n, ast.Call)]
            # Requests made through the client's helpers.
            for call in calls:
                if _is_client_helper(call):
                    template = resolver.resolve(call.args[0], call.lineno) if call.args else None
                    assert template, f"{where}: cannot resolve the path of a client call on line {call.lineno}"
                    for one in [template] if isinstance(template, str) else template:
                        found.setdefault((_CLIENT_HELPERS[call.func.attr], _norm(one)), set()).add(where)
            # Requests made with a bare httpx client against settings.url_for(path).
            url_for = [c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == "url_for"]
            for uf in url_for:
                template = resolver.resolve(uf.args[0], uf.lineno)
                assert isinstance(template, str), f"{where}: cannot resolve the url_for path on line {uf.lineno}"
                for call in calls:
                    f = call.func
                    if (
                        isinstance(f, ast.Attribute)
                        and f.attr in _DIRECT_HTTP
                        and isinstance(f.value, ast.Name)
                        and call.lineno > uf.lineno
                    ):
                        found.setdefault((_DIRECT_HTTP[f.attr], _norm(template)), set()).add(where)
    return {k: frozenset(v) for k, v in found.items()}


def _path_literals() -> set[str]:
    """Every ``/api/v1/...`` string in the resource modules."""
    out: set[str] = set()
    for module in RESOURCES.glob("*.py"):
        for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("/api/v1/"):
                out.add(_norm(node.value))
    return out


def test_spec_snapshot_is_the_new_platform() -> None:
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    server = urlsplit(spec["servers"][0]["url"])
    assert (server.scheme, server.hostname) == ("https", "app.withassured.com")
    assert len(spec_endpoints()) > 50


def test_discovery_sees_every_path_in_the_sdk() -> None:
    """Guards the AST walk itself: a path string it could not trace to a
    request would otherwise escape the routing checks below."""
    discovered = {path for _, path in sdk_endpoints()}
    missed = _path_literals() - discovered
    assert not missed, f"path literals with no discovered request: {sorted(missed)}"


def test_endpoints_missing_from_the_new_platform_route_legacy() -> None:
    wrong = sorted(
        f"{method} {path} (area {area_for(_route_path(path))}, used by {sorted(users)})"
        for (method, path), users in sdk_endpoints().items()
        if (method, path) not in spec_endpoints() and area_for(_route_path(path)) not in DEFAULT_LEGACY_AREAS
    )
    assert not wrong, "not served by the new platform but routed there:\n" + "\n".join(wrong)


def test_endpoints_on_the_new_platform_route_there() -> None:
    wrong = sorted(
        f"{method} {path} (area {area_for(_route_path(path))})"
        for (method, path) in sdk_endpoints()
        if (method, path) in spec_endpoints()
        and area_for(_route_path(path)) in DEFAULT_LEGACY_AREAS - LEGACY_ON_PURPOSE
    )
    assert not wrong, "served by the new platform but routed to legacy:\n" + "\n".join(wrong)


@pytest.mark.parametrize("area", sorted(LEGACY_ON_PURPOSE))
def test_deliberate_exceptions_are_still_needed(area: str) -> None:
    """Drop an area from LEGACY_ON_PURPOSE once nothing uses it."""
    assert area in DEFAULT_LEGACY_AREAS
    assert any(area_for(_route_path(path)) == area for _, path in sdk_endpoints())
