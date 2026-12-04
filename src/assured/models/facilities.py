"""Facility models."""

from __future__ import annotations

from pydantic import BaseModel


class FacilityProfile(BaseModel):
    id: str | None = None
    facility_name: str | None = None
    facility_type: str | None = None
    npi: str | None = None
    licensed_states: list[str] | None = None
    credentialing_status: str | None = None
    is_active: bool | None = None


class FacilityListParams(BaseModel):
    limit: int | None = None
    offset: int | None = None
    search: str | None = None
    ordering: str | None = None
