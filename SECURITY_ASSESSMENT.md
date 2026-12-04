# NetPulse security assessment

Scope: existing FastAPI backend and React dashboard. This is a source review,
not a penetration test or a deployment audit.

| Area | Classification | Evidence and limits |
| --- | --- | --- |
| Authentication | **Protected in this step** | Data routes require a signed, expiring JWT and an active database user. Health, login and API documentation remain public. The optional local seed creates demo users only after passwords are configured. |
| Authorization | **Protected in this step** | Device reads, probe, alerts and analytics allow admin and viewer; device registration and status changes require admin. The current database role is checked on every request. |
| Validation | **Already protected**, within current contract | Device type, status, IPv4, nonblank names, filters and pagination are validated. Login fields are bounded, and login validation failures do not echo submitted credentials. Review input bounds for production. |
| SQL queries | **Already protected**, for inspected queries | SQLAlchemy expressions and bound values are used rather than SQL constructed from user input. Device search currently runs in Python. |
| XSS | **Already protected**, for inspected rendering | React renders profile, device and alert values as text in JSX; no raw HTML rendering is used. Review future HTML injection or external content separately. |
| Error handling | **Requires review** | Login and token failures are generic, and unexpected errors return a generic 500. Deployment infrastructure and future handlers must be reviewed separately. |
| Secrets | **Requires review** | A random local signing key is generated if not configured; `.env` and the key file are ignored. The frontend stores credentials only in memory and attaches the token to same-origin API paths. Production requires secure secret distribution, rotation and HTTPS. `.venv/` files are already tracked by Git despite the ignore rule; review tracked files and history before publishing. |
| Logging | **Requires review** | Structured logs retain request IDs and redact top-level credential fields before handlers and formatting. Redaction is not recursive; never log bodies, credentials, connection URLs or nested sensitive structures. |
| CORS | **Restricted for local use** | Explicit Vite localhost origins, methods and headers are configured. Configure the actual deployment origins; CORS is not authentication. |

The demo seed is not a general account-provisioning system. There is no MFA,
password reset, production rate limiting, individual token revocation list or
refresh token. Existing role changes, deactivation and deletion are checked on
every request. Public documentation, local HTTP and local key storage are
development choices. Review deployment access, monitoring, transport security
and account lifecycle before exposing the service to untrusted networks.

Verification used isolated SQLite databases: tests cover seed repeatability,
token failures and role checks, both local CORS origins, security headers,
redaction and a read-only probe. Browser checks exercised login, role controls,
registration, status updates, filters, logout, refresh, 401/403 handling and a
mobile viewport against a temporary backend. The live demo accounts and live
dashboard login still require locally configured passwords and seeding.
