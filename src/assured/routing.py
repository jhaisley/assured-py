"""Which Assured host serves which endpoint.

Assured is moving its API from Assured Core (``prod-backend.withassured.com``)
to the new Assured platform (``app.withassured.com``) one area at a time. Paths,
payloads and the API key are the same on both, so the only per-request question
is which host to call. This module answers it.

Every request path maps to an *area* through ``AREA_PREFIXES`` (first matching
prefix wins). Paths that match no prefix belong to the ``"platform"`` area,
which never routes to legacy. An area listed in ``Settings.legacy_areas`` goes
to ``Settings.legacy_base_url``; everything else goes to ``Settings.base_url``.
When ``legacy_base_url`` is unset, every request goes to ``base_url``, which
keeps single-host setups (demo, staging) working unchanged.

``ASSURED_LEGACY_AREAS`` is additive: it can hold more areas back on Assured
Core (for example ``medicaid`` while its data is still migrating), but the
defaults always stay there, because they are not served by the new platform or
depend on Assured Core's login (``REQUIRED_LEGACY_AREAS``). Moving a default
area to the new platform is a code change: refresh the spec snapshot in
``tests/data`` and update ``DEFAULT_LEGACY_AREAS`` until the spec test passes.
``ssn`` and ``documents`` also need payload and auth changes before they move.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("assured")

# Ordered (area, path prefix) pairs. Put more specific prefixes first.
AREA_PREFIXES: tuple[tuple[str, str], ...] = (
    # --- Not on the new platform (per Assured's migration guide) ---
    ("credentialing", "/api/v1/credentialing/"),
    ("credentialing", "/api/v1/clients/credentialing-"),
    ("facilities", "/api/v1/facility/"),
    ("expirables", "/api/v1/task-management/expirables/"),
    # The old task API. The new platform has a different, read-only one at
    # /api/v1/tasks/, which this SDK does not wrap yet.
    ("tasks", "/api/v1/task-management/"),
    # Login, password reset and change password are removed on the new
    # platform; the JWT they mint is an Assured Core session.
    ("auth", "/api/v1/users/login/"),
    ("auth", "/api/v1/users/password-reset/"),
    ("auth", "/api/v1/users/change-password/"),
    # JWT-authenticated endpoints, so they must reach the host that minted it.
    ("files", "/api/v1/files/"),
    # The encrypted write and the plaintext read used to verify it.
    ("ssn", "/api/v1/users/retrieve-update-provider-ssn"),
    # On the new platform too, but this SDK sends a Core JWT and links an
    # s3:// object from Core's files/handle; the new platform's upload flow
    # (per-record /document routes, 4.5 MB cap) is not wrapped yet.
    ("documents", "/api/v1/users/provider-documents/"),
    # Wrapped by this SDK but absent from the new platform's spec.
    ("core_only", "/api/v1/users/invite-providers/"),
    ("core_only", "/api/v1/users/providers-not-in-practice-loc/"),
    ("core_only", "/api/v1/users/external-users-list/"),
    ("core_only", "/api/v1/payer-enrollment/self-serve/bulk-oa-assignment/"),
    ("core_only", "/api/v1/payer-enrollment/payer-enrollment-request-reassignment-selectable-oa-users-list/"),
    # --- On the new platform, named so they can be held back individually ---
    ("medicaid", "/api/v1/users/provider-professional-ids-medicaid/"),
    ("medicare", "/api/v1/users/provider-professional-ids-medicare/"),
    ("licenses", "/api/v1/users/provider-professional-ids-license/"),
    ("dea", "/api/v1/users/provider-professional-ids-dea/"),
    ("cds", "/api/v1/users/provider-professional-ids-cds/"),
    # One resource, one area: every practice-location call moves together.
    ("practice_locations", "/api/v1/clients/practice-locations/"),
    ("practice_locations", "/api/v1/users/practice-location-provider"),
    ("practice_locations", "/api/v1/users/provider-practice-locations-bulk/"),
    ("practice_locations", "/api/v1/users/mark-primary-practice-location/"),
    ("provider_profile", "/api/v1/users/provider-"),
    ("providers", "/api/v1/users/"),
    ("payer_enrollment", "/api/v1/payer-enrollment/"),
    ("tax_entities", "/api/v1/clients/tax-entities/"),
)

# The catch-all area for paths no prefix matches.
PLATFORM_AREA = "platform"

KNOWN_AREAS: frozenset[str] = frozenset(area for area, _ in AREA_PREFIXES)

# Assured's guide: credentialing, monitoring (under /credentialing/), facilities
# and expirables stay on Assured Core; the rest below exist only there, or (ssn,
# documents) are wrapped here in their Assured Core form.
DEFAULT_LEGACY_AREAS: frozenset[str] = frozenset(
    {"credentialing", "facilities", "expirables", "tasks", "auth", "files", "ssn", "documents", "core_only"}
)

# Areas that always route to Assured Core when it is configured: everything in
# the defaults is either missing from the new platform or authenticated with a
# JWT that only Assured Core's login mints. Settings can add areas, never drop
# these, so the JWT areas (auth, files, ssn, documents) cannot be split.
REQUIRED_LEGACY_AREAS: frozenset[str] = DEFAULT_LEGACY_AREAS
JWT_AREAS: frozenset[str] = frozenset({"auth", "files", "ssn", "documents"})


def area_for(path: str) -> str:
    """The area a request path belongs to.

    Accepts a relative path (``/api/v1/...``) or an absolute http(s) URL; only
    the path part is matched.
    """
    if path.startswith(("http://", "https://")):
        path = "/" + path.split("://", 1)[1].split("/", 1)[-1]
    for area, prefix in AREA_PREFIXES:
        if path.startswith(prefix):
            return area
    return PLATFORM_AREA


def parse_areas(value: object) -> frozenset[str]:
    """Normalise a legacy-areas setting: the required areas plus any extras.

    Accepts a comma-separated string (the env-var form) or any iterable of
    names. Blank means the defaults. An unknown name is logged and ignored
    rather than raised, so a bad env value cannot take down the host program;
    the required areas stay on Assured Core regardless.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return REQUIRED_LEGACY_AREAS
    if isinstance(value, str):
        names = [part.strip().lower() for part in value.split(",")]
    else:
        try:
            names = [str(part).strip().lower() for part in value]  # type: ignore[union-attr]
        except TypeError:
            logger.warning("Ignoring ASSURED_LEGACY_AREAS of type %s; using the defaults.", type(value).__name__)
            return REQUIRED_LEGACY_AREAS
    areas = frozenset(name for name in names if name)
    unknown = areas - KNOWN_AREAS
    if unknown:
        logger.warning("Ignoring unknown Assured area(s) %s; known areas: %s", sorted(unknown), sorted(KNOWN_AREAS))
    return REQUIRED_LEGACY_AREAS | (areas & KNOWN_AREAS)
