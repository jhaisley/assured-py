"""Tax entity models."""

from __future__ import annotations

from pydantic import BaseModel


class TaxEntity(BaseModel):
    id: str | None = None
    legal_name: str | None = None
    dba: str | None = None
    tax_id: str | None = None
    npi: str | None = None
    incorporation_state: str | None = None
    client: str | None = None


class TaxEntityCreate(BaseModel):
    """Payload for creating a tax entity.

    Both specs require ``client``, ``legal_name``, ``tax_id``, ``npi`` and ``incorporation_state``.
    The v2 spec additionally requires ``contact_title``, ``contact_name``, ``contact_email`` and
    ``contract_signatory_name``; they stay optional here.
    """

    client: str
    legal_name: str
    tax_id: str
    npi: str
    incorporation_state: str
    dba: str | None = None
    contact_title: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None
    contract_signatory_name: str | None = None


class TaxEntityListParams(BaseModel):
    limit: int | None = None
    offset: int | None = None
    search: str | None = None
    ordering: str | None = None
