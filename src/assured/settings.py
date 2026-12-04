"""Configuration loaded from environment / .env file."""

from __future__ import annotations

import logging
from typing import Annotated, Any

import httpx
from dotenv import find_dotenv
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from assured.routing import DEFAULT_LEGACY_AREAS, area_for, parse_areas

logger = logging.getLogger("assured")

_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _check_base_url(value: str, name: str) -> str:
    """An https origin with no path (http only for localhost), no trailing slash."""
    url = httpx.URL(value.strip())
    if url.scheme not in ("https", "http") or not url.host:
        msg = f"{name} must be an absolute https URL such as https://app.withassured.com, got {value!r}"
        raise ValueError(msg)
    if url.scheme == "http" and url.host not in _LOCAL_HOSTS:
        msg = f"{name} must use https (the API key and password travel on it), got {value!r}"
        raise ValueError(msg)
    if url.path not in ("", "/") or url.query:
        msg = f"{name} must be the host only, without a path such as /api/v1, got {value!r}"
        raise ValueError(msg)
    return value.strip().rstrip("/")


class Settings(BaseSettings):
    """Assured API configuration.

    Reads from environment variables or a ``.env`` file located in the
    current working directory (or any parent). The ``.env`` file is read into
    these settings only; it is never copied into ``os.environ``.

    Passing ``base_url`` explicitly pins every request to that host unless
    ``legacy_base_url`` is passed too, so an ``ASSURED_LEGACY_BASE_URL`` in the
    environment cannot redirect a caller that chose its host.

    Required variables
    ------------------
    ASSURED_BASE_URL : str
        Base URL of the Assured backend (e.g. ``https://demo-backend.withassured.com``).
        In production this is the new Assured platform, ``https://app.withassured.com``.
    ASSURED_API_KEY : str
        Secret API key sent via the ``x-api-key`` header.
    ASSURED_USER : str
        Email used for JWT-based undocumented endpoints.
    ASSURED_PASS : str
        Password used for JWT-based undocumented endpoints.

    Optional variables
    ------------------
    ASSURED_LEGACY_BASE_URL : str
        Assured Core, ``https://prod-backend.withassured.com``. When set,
        requests in the legacy areas go here instead of ``base_url``. Unset
        means every request goes to ``base_url`` (single-host setups).
    ASSURED_LEGACY_AREAS : str
        Comma-separated areas to send to ``legacy_base_url`` in addition to the
        defaults (see ``assured.routing``), e.g. ``medicaid`` to hold it back
        during a piecemeal move. The defaults always stay on Assured Core.
        Blank means the defaults; unknown names are logged and ignored.
    """

    model_config = SettingsConfigDict(
        env_prefix="ASSURED_",
        env_file=find_dotenv(usecwd=True) or ".env",
        # utf-8-sig: a BOM must not turn the first key into "﻿ASSURED_...".
        env_file_encoding="utf-8-sig",
        extra="ignore",
        validate_assignment=True,
        # Settings(password=...) must work too; the field reads ASSURED_PASS.
        populate_by_name=True,
    )

    def __init__(self, **values: Any) -> None:
        if "base_url" in values and "legacy_base_url" not in values:
            values["legacy_base_url"] = None
        super().__init__(**values)

    base_url: str = "https://demo-backend.withassured.com"
    api_key: str = ""
    user: str = ""
    password: str = Field(default="", validation_alias="assured_pass")
    legacy_base_url: str | None = None
    # NoDecode: the env form is "a,b,c", not JSON.
    legacy_areas: Annotated[frozenset[str], NoDecode] = DEFAULT_LEGACY_AREAS

    @field_validator("legacy_areas", mode="before")
    @classmethod
    def _parse_legacy_areas(cls, value: object) -> frozenset[str]:
        return parse_areas(value)

    @field_validator("legacy_base_url", mode="before")
    @classmethod
    def _check_legacy_base_url(cls, value: object) -> object:
        # ASSURED_LEGACY_BASE_URL= (empty) must mean "unset", not host "".
        if isinstance(value, str):
            return _check_base_url(value, "ASSURED_LEGACY_BASE_URL") if value.strip() else None
        return value

    @field_validator("base_url", mode="before")
    @classmethod
    def _check_main_base_url(cls, value: object) -> object:
        return _check_base_url(value, "ASSURED_BASE_URL") if isinstance(value, str) else value

    @property
    def jwt_base_url(self) -> str:
        """The host whose login mints the session JWT (Assured Core when set).

        Every JWT-authenticated request goes here, whatever its path, so the
        token never reaches a host that did not issue it.
        """
        return (self.legacy_base_url or self.base_url).rstrip("/")

    def base_url_for(self, path: str) -> str:
        """The host (no trailing slash) that should serve ``path``."""
        if self.legacy_base_url and area_for(path) in self.legacy_areas:
            return self.legacy_base_url.rstrip("/")
        return self.base_url.rstrip("/")

    def url_for(self, path: str, *, requires_jwt: bool = False) -> str:
        """The absolute URL for an API path such as ``/api/v1/users/...``.

        An absolute http(s) URL is returned unchanged; a path without a leading
        slash gets one, as httpx's base_url joining did.
        """
        if path.startswith(("http://", "https://")):
            return path
        if not path.startswith("/"):
            path = "/" + path
        host = self.jwt_base_url if requires_jwt else self.base_url_for(path)
        return host + path
