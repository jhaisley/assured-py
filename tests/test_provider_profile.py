"""Tests for the provider profile resource."""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from typing import Any

import httpx
import pandas as pd
import pytest
import respx

from assured.client import AssuredClient
from assured.exceptions import AssuredAPIError
from assured.models.provider_profile import (
    CDSRecordCreate,
    CertificationCreate,
    DEARecordCreate,
    EducationCreate,
    EmploymentCreate,
    GapHistoryCreate,
    LicenseCreate,
    MedicaidRecordCreate,
    MedicareRecordCreate,
    ProfessionalLiabilityInsuranceCreate,
    ProfessionalTrainingCreate,
    ProviderDocumentCreate,
    ProviderPersonalInfoUpdate,
)
from assured.settings import Settings
from tests.conftest import paginated_response
from tests.helpers import assert_followed_next, two_pages

_BASE = "https://test-api.example.com"
_PERSONAL_INFO_URL = f"{_BASE}/api/v1/users/provider-personal-info/prof-1/"
_SSN_URL = f"{_BASE}/api/v1/users/retrieve-update-provider-ssn-sym-encrypted/prof-1/"
_EMPLOYMENT_URL = f"{_BASE}/api/v1/users/provider-employment-v1/"
_EDUCATION_URL = f"{_BASE}/api/v1/users/provider-education/"
_CERTS_URL = f"{_BASE}/api/v1/users/provider-certifications/"
_LICENSE_URL = f"{_BASE}/api/v1/users/provider-professional-ids-license/"
_DEA_URL = f"{_BASE}/api/v1/users/provider-professional-ids-dea/"
_CDS_URL = f"{_BASE}/api/v1/users/provider-professional-ids-cds/"
_MEDICAID_URL = f"{_BASE}/api/v1/users/provider-professional-ids-medicaid/"
_MEDICARE_URL = f"{_BASE}/api/v1/users/provider-professional-ids-medicare/"
_TRAINING_URL = f"{_BASE}/api/v1/users/provider-professional-training/"
_DOCUMENTS_URL = f"{_BASE}/api/v1/users/provider-documents/"
_GAP_URL = f"{_BASE}/api/v1/users/provider-gap-history/"
_INSURANCE_URL = f"{_BASE}/api/v1/users/provider-professional-liability-insurances/"


# ---- Personal Info ----


@pytest.mark.asyncio
async def test_get_personal_info(client, mock_api):
    mock_api.get(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "prof-1",
                "full_name": "Jane Q Doe",
                "first_name": "Jane",
                "last_name": "Doe",
                "gender": "Female",
                "birth_date": "1980-05-01",
                "height_inches": 66,
                "weight_in_lbs": 140,
                "hair_color": "BROWN",
                "eye_color": "HAZEL",
                "home_country": "USA",
                "public_email": "jane@public.example.com",
                "nucc_taxonomy_code": "207Q00000X",
                "management_type": "PROVIDER_MANAGED",
                "personal_completion_info": {"percentage": 90},
                "other_emails": ["alt@example.com"],
                "updated_at": "2026-08-01T12:00:00Z",
            },
        )
    )

    info = await client.provider_profile.get_personal_info("prof-1")
    assert info.id == "prof-1"
    assert info.full_name == "Jane Q Doe"
    assert info.height_inches == 66
    assert info.hair_color == "BROWN"
    assert info.management_type == "PROVIDER_MANAGED"
    assert info.personal_completion_info == {"percentage": 90}
    assert info.other_emails == ["alt@example.com"]
    assert info.updated_at is not None


@pytest.mark.asyncio
async def test_update_personal_info_fetch_merge(client, mock_api):
    mock_api.get(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "prof-1",
                "first_name": "Jane",
                "last_name": "Doe",
                "primary_email_address": "jane@example.com",
                "management_type": "PROVIDER_MANAGED",
                "updated_at": "2026-08-01T12:00:00Z",
                "personal_completion_info": {"percentage": 90},
            },
        )
    )
    patch_route = mock_api.patch(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(200, json={"id": "prof-1", "first_name": "Janet", "last_name": "Doe"})
    )

    result = await client.provider_profile.update_personal_info(
        "prof-1",
        ProviderPersonalInfoUpdate(first_name="Janet"),
    )
    assert result.first_name == "Janet"

    payload = json.loads(patch_route.calls.last.request.read())
    # Only the caller's change is sent, so a concurrent edit to another field
    # (or a value v2's stricter schema rejects) is never echoed back.
    assert payload == {"first_name": "Janet"}


@pytest.mark.asyncio
async def test_update_personal_info_carries_citizenship(client, mock_api):
    """The endpoint rejects a PATCH that leaves citizenship unset."""
    mock_api.get(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "prof-1",
                "first_name": "Jane",
                "us_citizen": False,
                "citizenship_country": "Canada",
                "visa_number": "V0000000",
                "visa_status": None,
            },
        )
    )
    patch_route = mock_api.patch(_PERSONAL_INFO_URL).mock(return_value=httpx.Response(200, json={"id": "prof-1"}))

    await client.provider_profile.update_personal_info("prof-1", ProviderPersonalInfoUpdate(first_name="Janet"))

    payload = json.loads(patch_route.calls.last.request.read())
    assert payload == {
        "first_name": "Janet",
        "us_citizen": False,
        "citizenship_country": "Canada",
        "visa_number": "V0000000",
    }


@pytest.mark.asyncio
async def test_update_personal_info_on_empty_profile(client, mock_api):
    """A profile fresh from create-providers is almost entirely null.

    Echoing those nulls back made the first PATCH after a create fail with 23
    simultaneous "This field may not be null." errors, so the create → populate
    flow could never complete. Only the caller's fields may be sent.
    """
    mock_api.get(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "prof-1",
                "first_name": None,
                "last_name": None,
                "individual_npi": None,
                "gender": None,
                "primary_email_address": None,
                "management_type": "ADMIN_MANAGED",
                "updated_at": "2026-08-20T17:47:44Z",
            },
        )
    )
    patch_route = mock_api.patch(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(200, json={"id": "prof-1", "individual_npi": "1234567893"})
    )

    result = await client.provider_profile.update_personal_info(
        "prof-1",
        ProviderPersonalInfoUpdate(
            individual_npi="1234567893",
            us_citizen=True,
            citizenship_country="United States",
        ),
    )
    assert result.individual_npi == "1234567893"

    payload = json.loads(patch_route.calls.last.request.read())
    assert payload == {
        "individual_npi": "1234567893",
        "us_citizen": True,
        "citizenship_country": "United States",
    }


@pytest.mark.asyncio
async def test_update_personal_info_explicit_none_clears_field(client, mock_api):
    """Dropping fetched nulls must not break clearing a field on purpose."""
    mock_api.get(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(
            200,
            json={"id": "prof-1", "first_name": "Jane", "caqh_id": "12345"},
        )
    )
    patch_route = mock_api.patch(_PERSONAL_INFO_URL).mock(
        return_value=httpx.Response(200, json={"id": "prof-1", "first_name": "Jane"})
    )

    await client.provider_profile.update_personal_info(
        "prof-1",
        ProviderPersonalInfoUpdate(caqh_id=None),
    )

    payload = json.loads(patch_route.calls.last.request.read())
    assert "caqh_id" in payload
    assert payload["caqh_id"] is None


# ---- Encrypted SSN ----


@pytest.mark.asyncio
async def test_get_ssn(client, mock_api):
    route = mock_api.get(_SSN_URL).mock(
        return_value=httpx.Response(200, json={"id": "prof-1", "ssn": "b64-ciphertext"})
    )

    result = await client.provider_profile.get_ssn("prof-1", jwt="test-jwt")
    assert result == {"id": "prof-1", "ssn": "b64-ciphertext"}
    assert route.calls.last.request.headers["Authorization"] == "Bearer test-jwt"


@pytest.mark.asyncio
async def test_update_ssn_encrypts_payload(client, mock_api):
    from cryptography.hazmat.backends import default_backend
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    route = mock_api.patch(_SSN_URL).mock(return_value=httpx.Response(200, json={"id": "prof-1", "ssn": "ok"}))

    jwt = "test-jwt-token"
    result = await client.provider_profile.update_ssn("prof-1", ssn="123-45-6789", jwt=jwt)
    assert result["id"] == "prof-1"

    request = route.calls.last.request
    assert request.headers["Authorization"] == f"Bearer {jwt}"

    # Decrypt the payload and verify AES-256-CTR round trip (key = SHA256(jwt), IV prefixed)
    payload = json.loads(request.read())
    blob = base64.b64decode(payload["ssn"])
    iv, ciphertext = blob[:16], blob[16:]
    key = hashlib.sha256(jwt.encode("utf-8")).digest()
    decryptor = Cipher(algorithms.AES(key), modes.CTR(iv), backend=default_backend()).decryptor()
    assert decryptor.update(ciphertext) + decryptor.finalize() == b"123456789"


# ---- Employment (v1) ----


@pytest.mark.asyncio
async def test_list_employments(client, mock_api):
    mock_api.get(_EMPLOYMENT_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {
                        "id": "emp-1",
                        "employer_name": "General Hospital",
                        "currently_employed": True,
                        "start_date": "2020-01-01",
                        "gap_explanation": "n/a",
                        "document": "s3://bucket/emp.pdf",
                        "provider": "prof-1",
                    },
                ]
            ),
        )
    )

    employments = await client.provider_profile.list_employments(provider="prof-1")
    assert len(employments) == 1
    assert employments[0].employer_name == "General Hospital"
    assert employments[0].currently_employed is True
    assert employments[0].document == "s3://bucket/emp.pdf"


@pytest.mark.asyncio
async def test_create_employment(client, mock_api):
    route = mock_api.post(_EMPLOYMENT_URL).mock(
        return_value=httpx.Response(201, json={"id": "emp-new", "employer_name": "Clinic"})
    )

    result = await client.provider_profile.create_employment(
        EmploymentCreate(
            provider="prof-1",
            employer_name="Clinic",
            currently_employed=False,
            reason_for_discontinuance="Relocated",
            document="s3://bucket/emp.pdf",
        )
    )
    assert result["id"] == "emp-new"

    payload = json.loads(route.calls.last.request.read())
    assert payload["currently_employed"] is False
    assert payload["reason_for_discontinuance"] == "Relocated"
    assert payload["document"] == "s3://bucket/emp.pdf"


# ---- Education ----


@pytest.mark.asyncio
async def test_create_education_with_document(client, mock_api):
    route = mock_api.post(_EDUCATION_URL).mock(
        return_value=httpx.Response(201, json={"id": "edu-1", "document": "s3://bucket/diploma.pdf"})
    )

    result = await client.provider_profile.create_education(
        EducationCreate(
            provider="prof-1",
            name="State University",
            degree="MD (Doctor of Medicine)",
            document="s3://bucket/diploma.pdf",
        )
    )
    assert result["id"] == "edu-1"

    payload = json.loads(route.calls.last.request.read())
    assert payload["document"] == "s3://bucket/diploma.pdf"
    assert payload["degree"] == "MD (Doctor of Medicine)"


# ---- Certifications ----


@pytest.mark.asyncio
async def test_create_certification_with_maintenance_of_certification(client, mock_api):
    route = mock_api.post(_CERTS_URL).mock(
        return_value=httpx.Response(201, json={"id": "cert-1", "maintenance_of_certification": True})
    )

    result = await client.provider_profile.create_certification(
        CertificationCreate(
            provider="prof-1",
            speciality="Family Medicine",
            speciality_level="PRIMARY",
            maintenance_of_certification=True,
        )
    )
    assert result["id"] == "cert-1"

    payload = json.loads(route.calls.last.request.read())
    assert payload["maintenance_of_certification"] is True
    assert payload["speciality_level"] == "PRIMARY"


# ---- Professional IDs ----


@pytest.mark.asyncio
async def test_create_license_with_document(client, mock_api):
    route = mock_api.post(_LICENSE_URL).mock(return_value=httpx.Response(201, json={"id": "lic-1"}))

    await client.provider_profile.create_license(
        LicenseCreate(provider="prof-1", state="CA", number="A12345", document="s3://bucket/license.pdf")
    )
    payload = json.loads(route.calls.last.request.read())
    assert payload["document"] == "s3://bucket/license.pdf"


@pytest.mark.asyncio
async def test_create_dea_with_new_fields(client, mock_api):
    route = mock_api.post(_DEA_URL).mock(return_value=httpx.Response(201, json={"id": "dea-1"}))

    await client.provider_profile.create_dea(
        DEARecordCreate(provider="prof-1", state="NY", number="BD1234567", is_available=True, document="s3://d.pdf")
    )
    payload = json.loads(route.calls.last.request.read())
    assert payload["is_available"] is True
    assert payload["document"] == "s3://d.pdf"


@pytest.mark.asyncio
async def test_create_cds_with_new_fields(client, mock_api):
    route = mock_api.post(_CDS_URL).mock(return_value=httpx.Response(201, json={"id": "cds-1"}))

    await client.provider_profile.create_cds(
        CDSRecordCreate(provider="prof-1", state="TX", license_unlimited=True, document="s3://c.pdf")
    )
    payload = json.loads(route.calls.last.request.read())
    assert payload["license_unlimited"] is True
    assert payload["document"] == "s3://c.pdf"


@pytest.mark.asyncio
async def test_create_medicaid_with_document(client, mock_api):
    route = mock_api.post(_MEDICAID_URL).mock(return_value=httpx.Response(201, json={"id": "mcd-1"}))

    await client.provider_profile.create_medicaid(
        MedicaidRecordCreate(provider="prof-1", state="WA", number="M-1", document="s3://m.pdf")
    )
    payload = json.loads(route.calls.last.request.read())
    assert payload["document"] == "s3://m.pdf"


@pytest.mark.asyncio
async def test_create_medicare_with_document(client, mock_api):
    route = mock_api.post(_MEDICARE_URL).mock(return_value=httpx.Response(201, json={"id": "mcr-1"}))

    await client.provider_profile.create_medicare(
        MedicareRecordCreate(provider="prof-1", state="WA", number="M-2", document="s3://m2.pdf")
    )
    payload = json.loads(route.calls.last.request.read())
    assert payload["document"] == "s3://m2.pdf"


# ---- Professional Training ----


@pytest.mark.asyncio
async def test_create_training_with_new_fields(client, mock_api):
    route = mock_api.post(_TRAINING_URL).mock(return_value=httpx.Response(201, json={"id": "tr-1"}))

    await client.provider_profile.create_training(
        ProfessionalTrainingCreate(
            provider="prof-1",
            institution_name="Teaching Hospital",
            training_type="Residency",
            speciality="Internal Medicine",
            is_program_successfully_completed=True,
            document="s3://bucket/training.pdf",
        )
    )
    payload = json.loads(route.calls.last.request.read())
    assert payload["training_type"] == "Residency"
    assert payload["speciality"] == "Internal Medicine"
    assert payload["is_program_successfully_completed"] is True
    assert payload["document"] == "s3://bucket/training.pdf"


# ---- Documents ----


@pytest.mark.asyncio
async def test_list_documents(client, mock_api):
    client._jwt_cache = "mock-jwt"  # skip the lazy login (endpoint is JWT-only in production)
    mock_api.get(_DOCUMENTS_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {
                        "id": "doc-1",
                        "provider": "prof-1",
                        "document_name": "License scan",
                        "document_type": "STATE_LICENSE",
                        "document_url": "s3://bucket/lic.pdf",
                        "file_checksum": "abc123",
                        "uploaded_date": "2026-08-01",
                        "expiration_date": "2027-08-01",
                        "state": "CA",
                    },
                ]
            ),
        )
    )

    docs = await client.provider_profile.list_documents(provider="prof-1")
    assert len(docs) == 1
    assert docs[0].id == "doc-1"
    assert docs[0].file_checksum == "abc123"
    assert docs[0].state == "CA"


@pytest.mark.asyncio
async def test_list_documents_df(client, mock_api):
    client._jwt_cache = "mock-jwt"  # skip the lazy login (endpoint is JWT-only in production)
    mock_api.get(_DOCUMENTS_URL).mock(
        return_value=httpx.Response(
            200,
            json=paginated_response(
                [
                    {"id": "doc-1", "provider": "prof-1", "document_name": "W-9", "document_type": "TAX_FORM"},
                ]
            ),
        )
    )

    df = await client.provider_profile.list_documents_df(provider="prof-1")
    assert "document_name" in df.columns
    assert len(df) == 1


@pytest.mark.asyncio
async def test_create_document_requires_jwt():
    settings = Settings(
        base_url="https://api.assured.test",
        api_key="test-api-key",
        user="dev@test.com",
        **{"assured_pass": "password123"},
    )
    async with AssuredClient(settings=settings) as client:
        with respx.mock(assert_all_called=True) as mocker:
            mocker.post("https://api.assured.test/api/v1/users/login/").mock(
                return_value=httpx.Response(200, json={"data": {"jwt": {"access": "mock-jwt"}}})
            )
            route = mocker.post("https://api.assured.test/api/v1/users/provider-documents/").mock(
                return_value=httpx.Response(
                    201,
                    json={
                        "id": "doc-new",
                        "provider": "prof-1",
                        "document_name": "License scan",
                        "file_checksum": "abc123",
                        "state": "CA",
                    },
                )
            )

            doc = await client.provider_profile.create_document(
                ProviderDocumentCreate(
                    provider="prof-1",
                    document_name="License scan",
                    document_type="STATE_LICENSE",
                    document_url="s3://bucket/lic.pdf",
                    file_checksum="abc123",
                    state="CA",
                )
            )
            assert doc.id == "doc-new"
            assert doc.file_checksum == "abc123"

            request = route.calls.last.request
            assert request.headers["Authorization"] == "Bearer mock-jwt"
            payload = json.loads(request.read())
            assert payload["file_checksum"] == "abc123"
            assert payload["state"] == "CA"


@pytest.mark.asyncio
async def test_upload_and_associate_document():
    settings = Settings(
        base_url="https://api.assured.test",
        api_key="test-api-key",
        user="dev@test.com",
        **{"assured_pass": "password123"},
    )
    async with AssuredClient(settings=settings) as client:
        with respx.mock(assert_all_called=True) as mocker:
            mocker.post("https://api.assured.test/api/v1/users/login/").mock(
                return_value=httpx.Response(200, json={"data": {"jwt": {"access": "mock-jwt"}}})
            )
            mocker.post("https://api.assured.test/api/v1/files/handle/").mock(
                return_value=httpx.Response(
                    201,
                    json={"id": "file-1", "file_url": "s3://assured-bots/mock.pdf", "name": "random.pdf"},
                )
            )
            doc_route = mocker.post("https://api.assured.test/api/v1/users/provider-documents/").mock(
                return_value=httpx.Response(
                    201,
                    json={"id": "doc-1", "provider": "prof-1", "document_url": "s3://assured-bots/mock.pdf"},
                )
            )

            doc = await client.provider_profile.upload_and_associate_document(
                provider_id="prof-1",
                file_content=b"fake-pdf-content",
                filename="mock.pdf",
                document_name="License scan",
                document_type="STATE_LICENSE",
            )
            assert doc.id == "doc-1"
            assert doc.document_url == "s3://assured-bots/mock.pdf"

            payload = json.loads(doc_route.calls.last.request.read())
            assert payload["provider"] == "prof-1"
            assert payload["document_url"] == "s3://assured-bots/mock.pdf"


# ---- Provider-scoped record families (list / list_all / list_df / create) ----
#
# Every family follows the same pattern, so these tests are parametrized.
# create_kwargs are extra fields on the create model; sent_checks are the
# JSON values we expect to see in the POST body.


@dataclass(frozen=True)
class Family:
    key: str
    url: str
    suffix: str  # list_<suffix>, list_<suffix>_all, list_<suffix>_df
    create_name: str
    create_model: type
    create_kwargs: dict[str, Any]
    sent_checks: dict[str, Any]
    extra_record: dict[str, Any]

    def record(self, rec_id: str) -> dict[str, Any]:
        return {"id": rec_id, "provider": "prof-1", **self.extra_record}


FAMILIES = [
    Family(
        "certifications",
        _CERTS_URL,
        "certifications",
        "create_certification",
        CertificationCreate,
        {"speciality": "Psychiatry", "initial_date": "2024-01-01"},
        {"speciality": "Psychiatry", "initial_date": "2024-01-01"},
        {"speciality": "Psychiatry"},
    ),
    Family(
        "licenses",
        _LICENSE_URL,
        "licenses",
        "create_license",
        LicenseCreate,
        {"state": "MD", "number": "LIC-1", "expiration_date": "2027-01-01"},
        {"state": "MD", "number": "LIC-1", "expiration_date": "2027-01-01"},
        {"state": "MD", "number": "LIC-1"},
    ),
    Family(
        "dea",
        _DEA_URL,
        "dea",
        "create_dea",
        DEARecordCreate,
        {"state": "MD", "number": "AB1234563", "license_unlimited": False},
        {"state": "MD", "number": "AB1234563", "license_unlimited": False},
        {"state": "MD", "number": "AB1234563"},
    ),
    Family(
        "cds",
        _CDS_URL,
        "cds",
        "create_cds",
        CDSRecordCreate,
        {"state": "MD", "number": "CDS-1"},
        {"state": "MD", "number": "CDS-1"},
        {"state": "MD", "number": "CDS-1"},
    ),
    Family(
        "medicaid",
        _MEDICAID_URL,
        "medicaid",
        "create_medicaid",
        MedicaidRecordCreate,
        {"state": "MD", "number": "MA-1"},
        {"state": "MD", "number": "MA-1"},
        {"state": "MD", "number": "MA-1"},
    ),
    Family(
        "medicare",
        _MEDICARE_URL,
        "medicare",
        "create_medicare",
        MedicareRecordCreate,
        {"state": "MD", "number": "MC-1"},
        {"state": "MD", "number": "MC-1"},
        {"state": "MD", "number": "MC-1"},
    ),
    Family(
        "employments",
        _EMPLOYMENT_URL,
        "employments",
        "create_employment",
        EmploymentCreate,
        {"employer_name": "Test Employer", "currently_employed": True},
        {"employer_name": "Test Employer", "currently_employed": True},
        {"employer_name": "Test Employer"},
    ),
    Family(
        "gap_history",
        _GAP_URL,
        "gap_history",
        "create_gap_history",
        GapHistoryCreate,
        {"start_date": "2020-01-01", "gap_explanation": "Parental leave"},
        {"start_date": "2020-01-01", "gap_explanation": "Parental leave"},
        {"gap_explanation": "Parental leave"},
    ),
    Family(
        "education",
        _EDUCATION_URL,
        "education",
        "create_education",
        EducationCreate,
        {"name": "Test University", "degree": "MD"},
        {"name": "Test University", "degree": "MD"},
        {"name": "Test University"},
    ),
    Family(
        "training",
        _TRAINING_URL,
        "training",
        "create_training",
        ProfessionalTrainingCreate,
        {"training_type": "Residency", "speciality": "Pediatrics"},
        {"training_type": "Residency", "speciality": "Pediatrics"},
        {"training_type": "Residency"},
    ),
    Family(
        "insurance",
        _INSURANCE_URL,
        "insurance",
        "create_insurance",
        ProfessionalLiabilityInsuranceCreate,
        {"policy_number": "POL-1", "name": "Test Mutual", "per_occurence_limit": 1000000.0},
        {"policy_number": "POL-1", "name": "Test Mutual", "per_occurence_limit": 1000000.0},
        {"policy_number": "POL-1"},
    ),
]

by_family = pytest.mark.parametrize("fam", FAMILIES, ids=[f.key for f in FAMILIES])


@by_family
@pytest.mark.asyncio
async def test_family_list_sends_filters_and_parses(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(
        return_value=httpx.Response(200, json=paginated_response([fam.record("rec-1"), fam.record("rec-2")]))
    )

    result = await getattr(client.provider_profile, f"list_{fam.suffix}")(provider="prof-1", limit=2, offset=4)

    assert route.call_count == 1
    assert route.calls.last.request.method == "GET"
    assert dict(route.calls.last.request.url.params) == {"provider": "prof-1", "limit": "2", "offset": "4"}
    assert [r.id for r in result] == ["rec-1", "rec-2"]
    assert all(r.provider == "prof-1" for r in result)


@by_family
@pytest.mark.asyncio
async def test_family_list_without_filters_sends_no_query(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(return_value=httpx.Response(200, json=paginated_response([])))

    assert await getattr(client.provider_profile, f"list_{fam.suffix}")() == []
    assert dict(route.calls.last.request.url.params) == {}


@by_family
@pytest.mark.asyncio
async def test_family_list_all_follows_pagination(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(
        side_effect=two_pages(fam.url, [fam.record("rec-1"), fam.record("rec-2")], [fam.record("rec-3")])
    )

    result = await getattr(client.provider_profile, f"list_{fam.suffix}_all")(provider="prof-1")

    assert [r.id for r in result] == ["rec-1", "rec-2", "rec-3"]
    assert_followed_next(route, 2)
    assert all(c.request.url.params["provider"] == "prof-1" for c in route.calls)


@by_family
@pytest.mark.asyncio
async def test_family_list_df(client, mock_api, fam):
    route = mock_api.get(fam.url).mock(
        side_effect=two_pages(fam.url, [fam.record("rec-1"), fam.record("rec-2")], [fam.record("rec-3")])
    )

    df = await getattr(client.provider_profile, f"list_{fam.suffix}_df")(provider="prof-1")

    assert isinstance(df, pd.DataFrame)
    assert list(df["id"]) == ["rec-1", "rec-2", "rec-3"]
    assert route.call_count == 2
    assert route.calls[0].request.url.params["provider"] == "prof-1"


@by_family
@pytest.mark.asyncio
async def test_family_create_posts_payload(client, mock_api, fam):
    route = mock_api.post(fam.url).mock(return_value=httpx.Response(201, json={"id": "rec-new"}))

    result = await getattr(client.provider_profile, fam.create_name)(
        fam.create_model(provider="prof-1", **fam.create_kwargs)
    )

    assert result == {"id": "rec-new"}
    assert route.calls.last.request.method == "POST"
    sent = json.loads(route.calls.last.request.content)
    assert sent["provider"] == "prof-1"
    for key, value in fam.sent_checks.items():
        assert sent[key] == value, key


# ---- Documents (JWT-only endpoint) ----


@pytest.mark.asyncio
async def test_list_documents_sends_filters(client, mock_api):
    client._jwt_cache = "mock-jwt"
    route = mock_api.get(_DOCUMENTS_URL).mock(return_value=httpx.Response(200, json=paginated_response([])))

    await client.provider_profile.list_documents(provider="prof-1", limit=5, offset=10)

    request = route.calls.last.request
    assert dict(request.url.params) == {"provider": "prof-1", "limit": "5", "offset": "10"}
    assert request.headers["Authorization"] == "Bearer mock-jwt"


@pytest.mark.asyncio
async def test_list_documents_all_follows_pagination_with_jwt(client, mock_api):
    client._jwt_cache = "mock-jwt"
    docs = [{"id": f"doc-{i}", "provider": "prof-1", "document_name": f"Doc {i}"} for i in (1, 2, 3)]
    route = mock_api.get(_DOCUMENTS_URL).mock(side_effect=two_pages(_DOCUMENTS_URL, docs[:2], docs[2:]))

    result = await client.provider_profile.list_documents_all(provider="prof-1")

    assert [d.id for d in result] == ["doc-1", "doc-2", "doc-3"]
    assert_followed_next(route, 2)
    assert all(c.request.headers["Authorization"] == "Bearer mock-jwt" for c in route.calls)


# ---- upload_and_associate_document error paths ----


@pytest.mark.asyncio
async def test_upload_and_associate_document_rejects_unsupported_extension(client, mock_api):
    # No routes are registered: respx would fail the test on any HTTP call.
    with pytest.raises(ValueError, match=r"Unsupported file format: '\.docx'"):
        await client.provider_profile.upload_and_associate_document(
            provider_id="prof-1",
            file_content=b"x",
            filename="notes.docx",
            document_name="Notes",
            document_type="OTHER",
        )


@pytest.mark.asyncio
async def test_upload_and_associate_document_extension_check_is_case_insensitive(client, mock_api):
    client._jwt_cache = "mock-jwt"
    mock_api.post(f"{_BASE}/api/v1/files/handle/").mock(
        return_value=httpx.Response(201, json={"id": "file-1", "file_url": "s3://bucket/a.pdf"})
    )
    doc_route = mock_api.post(_DOCUMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": "doc-1", "document_url": "s3://bucket/a.pdf"})
    )

    doc = await client.provider_profile.upload_and_associate_document(
        provider_id="prof-1",
        file_content=b"x",
        filename="SCAN.PDF",
        document_name="Scan",
        document_type="OTHER",
    )

    assert doc.id == "doc-1"
    assert json.loads(doc_route.calls.last.request.content)["document_name"] == "Scan"


@pytest.mark.asyncio
async def test_upload_and_associate_document_missing_file_url_raises(client, mock_api):
    client._jwt_cache = "mock-jwt"
    mock_api.post(f"{_BASE}/api/v1/files/handle/").mock(return_value=httpx.Response(201, json={"id": "file-1"}))
    doc_route = mock_api.post(_DOCUMENTS_URL).mock(return_value=httpx.Response(201, json={"id": "doc-1"}))

    with pytest.raises(AssuredAPIError) as excinfo:
        await client.provider_profile.upload_and_associate_document(
            provider_id="prof-1",
            file_content=b"x",
            filename="a.png",
            document_name="Scan",
            document_type="OTHER",
        )

    assert excinfo.value.status_code == 500
    assert "file_url" in str(excinfo.value)
    assert not doc_route.called


# ---- Record documents on the new platform ----

_NEW = "https://new.example.com"
_CORE = "https://core.example.com"


@pytest.fixture()
async def split_client():
    from assured.client import AssuredClient
    from assured.settings import Settings

    async with AssuredClient(settings=Settings(base_url=_NEW, legacy_base_url=_CORE, api_key="k")) as c:
        yield c


@pytest.mark.asyncio
async def test_file_uri_on_a_new_platform_create_is_refused(split_client, mock_api):
    from assured.models.provider_profile import LicenseCreate

    route = mock_api.post(f"{_NEW}/api/v1/users/provider-professional-ids-license/")
    data = LicenseCreate.model_construct(provider="prof-1", document="s3://bucket/key.pdf")
    with pytest.raises(ValueError, match="attach_document"):
        await split_client.provider_profile.create_license(data)
    assert route.call_count == 0


@pytest.mark.asyncio
async def test_document_uuid_on_a_new_platform_create_is_sent(split_client, mock_api):
    from assured.models.provider_profile import LicenseCreate

    route = mock_api.post(f"{_NEW}/api/v1/users/provider-professional-ids-license/").mock(
        return_value=httpx.Response(201, json={"id": "lic-1"})
    )
    doc_id = "7f6eb9ea-2704-43ef-a120-0dbe01deed80"
    await split_client.provider_profile.create_license(
        LicenseCreate.model_construct(provider="prof-1", document=doc_id)
    )
    assert json.loads(route.calls.last.request.read())["document"] == doc_id


@pytest.mark.asyncio
async def test_file_uri_is_still_sent_on_a_single_host(client, mock_api):
    from assured.models.provider_profile import LicenseCreate

    route = mock_api.post("https://test-api.example.com/api/v1/users/provider-professional-ids-license/").mock(
        return_value=httpx.Response(201, json={"id": "lic-1"})
    )
    await client.provider_profile.create_license(LicenseCreate.model_construct(provider="prof-1", document="s3://b/k"))
    assert json.loads(route.calls.last.request.read())["document"] == "s3://b/k"


@pytest.mark.asyncio
async def test_attach_document_posts_multipart_to_the_record(split_client, mock_api):
    route = mock_api.post(f"{_NEW}/api/v1/users/provider-professional-ids-license/lic-1/document").mock(
        return_value=httpx.Response(201, json={"id": "doc-1"})
    )
    assert await split_client.provider_profile.attach_document("license", "lic-1", b"%PDF", "license.pdf") == {
        "id": "doc-1"
    }
    body = route.calls.last.request.read()
    assert b'name="document_name"' in body
    assert b'name="document_file"; filename="license.pdf"' in body
    assert "authorization" not in route.calls.last.request.headers


@pytest.mark.asyncio
async def test_attach_document_rejects_an_unknown_record_type(client):
    with pytest.raises(ValueError, match="record_type"):
        await client.provider_profile.attach_document("gap_history", "x", b"", "x.pdf")
