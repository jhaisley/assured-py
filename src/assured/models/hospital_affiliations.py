"""Hospital affiliation models."""

from __future__ import annotations

from pydantic import BaseModel

# ---- Admitting Arrangements ----


class AdmittingArrangement(BaseModel):
    id: str | None = None
    provider: str | None = None
    hospital_name: str | None = None
    admitting_arrangement_status: str | None = None
    state: str | None = None
    country: str | None = None
    city: str | None = None
    admitter: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class AdmittingArrangementCreate(BaseModel):
    """Payload for creating an admitting arrangement (required fields per both specs)."""

    provider: str
    hospital_name: str
    admitting_arrangement_status: str
    admitter: str
    state: str
    country: str
    city: str
    zip_code: str
    street_1: str | None = None
    street_2: str | None = None
    phone_number: str | None = None
    fax_number: str | None = None
    start_date: str | None = None
    end_date: str | None = None


# ---- Admitting Privileges ----


class AdmittingPrivilege(BaseModel):
    id: str | None = None
    provider: str | None = None
    hospital_name: str | None = None
    admitting_privilege_type: str | None = None
    privilege_status: str | None = None
    state: str | None = None
    city: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class AdmittingPrivilegeCreate(BaseModel):
    """Payload for creating an admitting privilege (required fields per both specs)."""

    provider: str
    hospital_name: str
    privilege_status: str
    state: str
    street_1: str
    city: str
    zip_code: str
    phone_number: str
    country: str | None = None
    street_2: str | None = None
    fax_number: str | None = None
    admitting_privilege_type: str | None = None
    start_date: str | None = None
    end_date: str | None = None


# ---- Non-Admitting Affiliations ----


class NonAdmittingAffiliation(BaseModel):
    id: str | None = None
    provider: str | None = None
    hospital_name: str | None = None
    non_admitting_affiliation_status: str | None = None
    description: str | None = None
    state: str | None = None
    country: str | None = None
    city: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class NonAdmittingAffiliationCreate(BaseModel):
    """Payload for creating a non-admitting affiliation (required fields per both specs)."""

    provider: str
    hospital_name: str
    non_admitting_affiliation_status: str
    description: str
    state: str
    country: str
    street_1: str
    city: str
    zip_code: str
    street_2: str | None = None
    phone_number: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class HospitalAffiliationListParams(BaseModel):
    limit: int | None = None
    offset: int | None = None
    provider: str | None = None
