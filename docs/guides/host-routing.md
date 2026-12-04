# Host Routing (new platform vs. Assured Core)

Assured is moving its API from Assured Core (`https://prod-backend.withassured.com`)
to the new Assured platform (`https://app.withassured.com`) one area at a time.
Paths, payloads and the API key are the same on both hosts, so the SDK only has
to decide which host each request goes to.

## Configuration

```properties
ASSURED_BASE_URL=https://app.withassured.com
ASSURED_LEGACY_BASE_URL=https://prod-backend.withassured.com
# Optional: extra areas to hold on Assured Core, added to the defaults below.
ASSURED_LEGACY_AREAS=medicaid
```

- Every request path maps to an **area** (`assured.routing.AREA_PREFIXES`).
- The default legacy areas, plus any listed in `ASSURED_LEGACY_AREAS`, go to
  `ASSURED_LEGACY_BASE_URL`; the rest go to `ASSURED_BASE_URL`. The defaults
  can't be removed by configuration: they are missing from the new platform or
  use Assured Core's login. A blank `ASSURED_LEGACY_AREAS` means the defaults.
- Every JWT-authenticated request goes to the host whose login minted the JWT
  (Assured Core when it is set), whatever its path.
- Without `ASSURED_LEGACY_BASE_URL`, everything goes to `ASSURED_BASE_URL`, so
  single-host setups (demo, staging) are unchanged. Passing `base_url` to
  `Settings(...)` without `legacy_base_url` also pins everything to that host.
- Both URLs must be `https://` hosts without a path (no `/api/v1`).
- An unknown area name is logged as a warning and ignored, so a bad value
  can't take the host program down; check the logs after changing the list.

To hold an area back on Assured Core (for example while its data is still
migrating), add it. When Assured moves a default area, that is an SDK change:
refresh `tests/data/assured-platform-v2.openapi.json`, update
`DEFAULT_LEGACY_AREAS`, and run the spec test. `ssn` and `documents` also need
code changes first, since the new platform takes a plaintext SSN with the API
key and per-record document uploads.

## Areas

| Area | Paths | Default |
|---|---|---|
| `credentialing` | `/credentialing/…` (including monitoring), `/clients/credentialing-…` | legacy |
| `facilities` | `/facility/…` | legacy |
| `expirables` | `/task-management/expirables/…` | legacy |
| `tasks` | `/task-management/…` (the old task API; the new platform's is read-only at `/tasks/`) | legacy |
| `auth` | `login`, `password-reset`, `change-password` (removed on the new platform) | legacy |
| `files` | `/files/…` (JWT) | legacy |
| `ssn` | `retrieve-update-provider-ssn-sym-encrypted` (JWT) and the plaintext `retrieve-update-provider-ssn` read | legacy |
| `documents` | `provider-documents` (the SDK sends a Core JWT and a Core `s3://` object) | legacy |
| `core_only` | `invite-providers`, `providers-not-in-practice-loc`, `external-users-list`, OA assignment | legacy |
| `medicaid`, `medicare`, `licenses`, `dea`, `cds` | the matching `provider-professional-ids-*` endpoints | new |
| `practice_locations` | `/clients/practice-locations/…` and the `users/` practice-location provider, bulk and mark-primary calls | new |
| `provider_profile` | other `users/provider-*` record endpoints and personal info | new |
| `providers` | other `users/…` endpoints (`providers-list`, `logged-in-user-details`, …) | new |
| `payer_enrollment`, `tax_entities` | their `/payer-enrollment/` and `/clients/` paths | new |
| `platform` | anything else | always new |

The JWT areas (`auth`, `files`, `ssn`, `documents`) always stay together on
Assured Core: the JWT comes from its login.

## Checking a route

```python
from assured.settings import Settings

s = Settings()
s.base_url_for("/api/v1/users/provider-professional-ids-medicaid/")
```
