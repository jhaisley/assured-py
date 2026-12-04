"""Per-area host routing between the new Assured platform and Assured Core."""

from __future__ import annotations

import httpx
import pytest
import respx

from assured.client import AssuredClient
from assured.routing import DEFAULT_LEGACY_AREAS, KNOWN_AREAS, PLATFORM_AREA, REQUIRED_LEGACY_AREAS, area_for
from assured.settings import Settings

NEW = "https://new.example.com"
CORE = "https://core.example.com"

EMPTY_PAGE = {"count": 0, "next": None, "previous": None, "results": []}


def _settings(**overrides) -> Settings:
    return Settings(base_url=NEW, api_key="k", legacy_base_url=CORE, **overrides)


@pytest.mark.parametrize(
    ("path", "area"),
    [
        ("/api/v1/credentialing/request-list/", "credentialing"),
        ("/api/v1/credentialing/monitoring-packet-events-list/", "credentialing"),
        ("/api/v1/clients/credentialing-send-approval-letter/", "credentialing"),
        ("/api/v1/facility/facility-profile-list/", "facilities"),
        ("/api/v1/task-management/expirables/", "expirables"),
        ("/api/v1/task-management/expirables/abc/", "expirables"),
        ("/api/v1/task-management/tasks/", "tasks"),
        ("/api/v1/users/login/", "auth"),
        ("/api/v1/files/handle/", "files"),
        ("/api/v1/users/retrieve-update-provider-ssn-sym-encrypted/x/", "ssn"),
        ("/api/v1/users/provider-documents/", "documents"),
        ("/api/v1/users/invite-providers/", "core_only"),
        ("/api/v1/users/provider-professional-ids-medicaid/", "medicaid"),
        ("/api/v1/users/provider-professional-ids-license/", "licenses"),
        ("/api/v1/users/provider-personal-info/x/", "provider_profile"),
        ("/api/v1/users/provider-certifications/", "provider_profile"),
        ("/api/v1/users/providers-list/", "providers"),
        ("/api/v1/users/logged-in-user-details/", "providers"),
        ("/api/v1/payer-enrollment/health-plan/", "payer_enrollment"),
        ("/api/v1/clients/practice-locations/x/", "practice_locations"),
        ("/api/v1/clients/tax-entities/", "tax_entities"),
        ("/api/v1/tasks/", PLATFORM_AREA),
        ("https://core.example.com/api/v1/facility/facility-profile-list/?offset=50", "facilities"),
    ],
)
def test_area_for(path: str, area: str) -> None:
    assert area_for(path) == area


def test_guide_areas_are_legacy_by_default() -> None:
    s = _settings()
    assert {"credentialing", "facilities", "expirables"} <= s.legacy_areas
    assert s.legacy_areas == DEFAULT_LEGACY_AREAS
    assert s.base_url_for("/api/v1/credentialing/request-list/") == CORE
    assert s.base_url_for("/api/v1/facility/facility-profile-list/") == CORE
    assert s.base_url_for("/api/v1/task-management/expirables/") == CORE
    assert s.base_url_for("/api/v1/users/providers-list/") == NEW
    assert s.base_url_for("/api/v1/users/provider-professional-ids-medicaid/") == NEW


def test_unset_legacy_sends_everything_to_base() -> None:
    s = Settings(base_url=NEW + "/", api_key="k")
    assert s.legacy_base_url is None
    assert s.url_for("/api/v1/credentialing/request-list/") == NEW + "/api/v1/credentialing/request-list/"


def test_blank_legacy_url_counts_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASSURED_LEGACY_BASE_URL", "  ")
    assert Settings(base_url=NEW, api_key="k").legacy_base_url is None


def test_env_areas_are_comma_separated_and_add_to_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASSURED_LEGACY_BASE_URL", CORE + "/")
    monkeypatch.setenv("ASSURED_LEGACY_AREAS", " Credentialing, facilities ,expirables,medicaid,")
    s = Settings(api_key="k")
    assert s.legacy_areas == DEFAULT_LEGACY_AREAS | {"medicaid"}
    assert s.base_url_for("/api/v1/users/provider-professional-ids-medicaid/") == CORE
    assert s.base_url_for("/api/v1/task-management/tasks/") == CORE


@pytest.mark.parametrize("value", ["", "  ", "medicaid", "files,ssn,documents", "auth"])
def test_area_lists_never_drop_the_required_areas(value: str) -> None:
    s = _settings(legacy_areas=value)
    assert s.legacy_areas >= REQUIRED_LEGACY_AREAS
    for path in ("/api/v1/users/login/", "/api/v1/files/handle/", "/api/v1/credentialing/request-list/"):
        assert s.base_url_for(path) == CORE


def test_blank_env_areas_mean_the_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASSURED_LEGACY_BASE_URL", CORE)
    monkeypatch.setenv("ASSURED_LEGACY_AREAS", "")
    assert Settings(api_key="k").legacy_areas == DEFAULT_LEGACY_AREAS


@pytest.mark.parametrize("value", ["credentialing,medicad", '["medicaid"]', "monitoring"])
def test_unknown_areas_are_logged_not_raised(value: str, caplog: pytest.LogCaptureFixture) -> None:
    s = _settings(legacy_areas=value)
    assert s.legacy_areas == DEFAULT_LEGACY_AREAS
    assert "Ignoring unknown Assured area" in caplog.text


def test_assignment_is_validated() -> None:
    s = _settings()
    s.legacy_areas = "Medicaid"  # type: ignore[assignment]
    assert s.legacy_areas == DEFAULT_LEGACY_AREAS | {"medicaid"}
    with pytest.raises(ValueError, match="https"):
        s.legacy_base_url = "core.example.com"


def test_explicit_base_url_ignores_env_legacy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ASSURED_LEGACY_BASE_URL", CORE)
    s = Settings(base_url=NEW, api_key="k")
    assert s.legacy_base_url is None
    assert s.url_for("/api/v1/users/login/") == NEW + "/api/v1/users/login/"
    # Passing both still splits.
    assert Settings(base_url=NEW, legacy_base_url=CORE).base_url_for("/api/v1/users/login/") == CORE


@pytest.mark.parametrize(
    ("value", "match"),
    [
        ("core.example.com", "absolute https"),
        ("http://core.example.com", "https"),
        ("https://core.example.com/api/v1", "host only"),
    ],
)
def test_bad_base_urls_are_rejected(value: str, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        Settings(base_url=NEW, legacy_base_url=value)
    with pytest.raises(ValueError, match=match):
        Settings(base_url=value)


def test_url_for_adds_a_leading_slash_and_keeps_absolute_urls() -> None:
    s = _settings()
    assert s.url_for("api/v1/users/providers-list/") == NEW + "/api/v1/users/providers-list/"
    assert s.url_for("https://elsewhere.example.com/x") == "https://elsewhere.example.com/x"
    assert area_for("/api/v1/users/x?next=https://core.example.com/api/v1/facility/") == "providers"


def test_jwt_requests_go_to_the_host_that_minted_the_token() -> None:
    s = _settings()
    assert s.url_for("/api/v1/users/logged-in-user-details/", requires_jwt=True).startswith(CORE)
    assert s.url_for("/api/v1/users/logged-in-user-details/").startswith(NEW)


async def test_client_sends_jwt_reads_to_core() -> None:
    settings = _settings(user="someone@example.com", password="not-a-real-password")
    with respx.mock(assert_all_called=True, assert_all_mocked=True) as mock:
        mock.post(f"{CORE}/api/v1/users/login/").mock(
            return_value=httpx.Response(200, json={"data": {"jwt": {"access": "core-jwt"}}})
        )
        me = mock.get(f"{CORE}/api/v1/users/logged-in-user-details/").mock(
            return_value=httpx.Response(200, json={"id": "u1"})
        )
        async with AssuredClient(settings=settings) as client:
            await client.users.get_logged_in_user(requires_jwt=True)
    assert me.calls[0].request.headers["Authorization"] == "Bearer core-jwt"


def test_practice_location_calls_share_one_area() -> None:
    for path in (
        "/api/v1/clients/practice-locations/x/",
        "/api/v1/users/practice-location-provider/x/",
        "/api/v1/users/practice-location-providers/",
        "/api/v1/users/provider-practice-locations-bulk/",
        "/api/v1/users/mark-primary-practice-location/x/",
    ):
        assert area_for(path) == "practice_locations", path


def test_plaintext_ssn_read_routes_with_the_ssn_write() -> None:
    assert area_for("/api/v1/users/retrieve-update-provider-ssn/x/") == "ssn"


def test_bom_env_file_is_read(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_bytes(b"\xef\xbb\xbfASSURED_BASE_URL=https://bom.example.com\n")
    for key in ("ASSURED_BASE_URL", "ASSURED_LEGACY_BASE_URL"):
        monkeypatch.delenv(key, raising=False)
    assert Settings(_env_file=env).base_url == "https://bom.example.com"


def test_defaults_are_known_areas() -> None:
    assert DEFAULT_LEGACY_AREAS <= KNOWN_AREAS


async def test_client_routes_each_request_to_its_host() -> None:
    settings = _settings(legacy_areas="medicaid")
    with respx.mock(assert_all_called=True, assert_all_mocked=True) as mock:
        core_fac = mock.get(f"{CORE}/api/v1/facility/facility-profile-list/").mock(
            return_value=httpx.Response(200, json=EMPTY_PAGE)
        )
        core_medicaid = mock.get(f"{CORE}/api/v1/users/provider-professional-ids-medicaid/").mock(
            return_value=httpx.Response(200, json=EMPTY_PAGE)
        )
        new_license = mock.get(f"{NEW}/api/v1/users/provider-professional-ids-license/").mock(
            return_value=httpx.Response(200, json=EMPTY_PAGE)
        )
        async with AssuredClient(settings=settings) as client:
            await client._get("/api/v1/facility/facility-profile-list/")
            await client.provider_profile.list_medicaid_all(provider="p1")
            await client.provider_profile.list_licenses_all(provider="p1")
        assert core_fac.call_count == 1
        assert core_medicaid.call_count == 1
        assert new_license.call_count == 1
        assert core_medicaid.calls[0].request.headers["x-api-key"] == "k"


async def test_pagination_stays_on_the_legacy_host() -> None:
    settings = _settings()
    path = "/api/v1/credentialing/request-list/"
    first = {"count": 2, "next": f"{CORE}{path}?limit=1&offset=1", "previous": None, "results": [{"id": "a"}]}
    second = {"count": 2, "next": None, "previous": None, "results": [{"id": "b"}]}
    with respx.mock(assert_all_mocked=True) as mock:
        route = mock.get(f"{CORE}{path}").mock(
            side_effect=[httpx.Response(200, json=first), httpx.Response(200, json=second)]
        )
        async with AssuredClient(settings=settings) as client:
            rows = await client._get_all_pages(path)
    assert [r["id"] for r in rows] == ["a", "b"]
    assert route.call_count == 2


def test_password_keyword_is_honored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ASSURED_PASS", raising=False)
    assert Settings(base_url=NEW, password="not-a-real-password", _env_file=None).password == "not-a-real-password"
    monkeypatch.setenv("ASSURED_PASS", "from-env")
    assert Settings(base_url=NEW, _env_file=None).password == "from-env"
