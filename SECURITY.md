# DeepVision CRM security status

This document records the security controls observed in this repository, fixes made during the security implementation phases, and deployment work that still requires infrastructure or broader implementation. It is not a certification that the application is fully secure.

## 1. Implemented security features

- Database-backed workforce accounts use Argon2 password hashes. MFA is required, MFA secrets are encrypted, and recovery codes are stored as hashes.
- Session tokens are opaque, stored as hashes, expire, and can be revoked. Session cookies are `HttpOnly` and `SameSite=Lax`. The API now refuses to start in production-like environments unless `SESSION_COOKIE_SECURE=true`; cookie creation and deletion use the same validated setting.
- Backend authorization checks role and permission requirements. Record and team scoping is enforced in workforce routes.
- Login and MFA endpoints have rate limits. Sensitive authentication and administrative actions are recorded in database audit logs.
- API input models validate request data. SQLAlchemy is used for database queries; no raw user-built SQL was identified in the reviewed paths.
- CORS uses an explicit origin allow-list. Cookie-authenticated state-changing routes perform origin checks.
- Private file uploads are stored outside the static frontend and have size, type, and basic signature checks. Downloads require authentication and authorization.
- CSV exports now prefix text cells with an apostrophe when formula markers (`=`, `+`, `-`, or `@`) follow leading whitespace/control characters. This protects task titles and other exported user-controlled text from spreadsheet formula execution.
- API responses now include `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, and a restrictive API-resource Content Security Policy. HTTPS requests receive HSTS.
- Unsafe HTTP methods are rejected when Fetch Metadata identifies a cross-site request or a supplied `Origin` is not in the CORS allow-list. Requests without browser origin metadata remain available for trusted non-browser clients; this is defense-in-depth and not a complete CSRF-token solution.
- Production startup now requires a PostgreSQL `DATABASE_URL` with `sslmode=verify-full`; development and tests retain support for SQLite.
- Legacy demo API routes remain disabled unless explicitly enabled with `ENABLE_LEGACY_DEMO_API=true`.

## 2. Pending security work

- Review the API CSP and ensure HSTS is also configured at the HTTPS ingress. Browser CSP for the separately hosted frontend must be configured and tested at that frontend's serving layer.
- Enforce HTTPS at the ingress and verify trusted-proxy/host configuration. The application setting protects cookie flags; it does not itself provide TLS.
- Configure and verify the PostgreSQL CA certificate used by `sslmode=verify-full`, least-privilege database credentials, encryption-at-rest policy, and restricted network access in the actual deployment.
- Add malware scanning or content disarm for uploaded files. Current checks are not a substitute for scanning.
- Establish and test automated encrypted backups and restore procedures; backup orchestration is not present in the repository.
- Forward audit/authentication events to protected external logging and add alerting for suspicious activity. Database audit records alone do not provide operational monitoring.
- Implement or formally assess a CSRF-token strategy for cookie-authenticated mutations. Fetch Metadata and Origin checks plus `SameSite=Lax` are defense-in-depth, not a complete CSRF-token solution.
- Verify whether the existing rate limits meet operational requirements and define a durable account-lockout policy; rate limiting is not equivalent to account lockout.
- Add automated dependency vulnerability scanning, secret scanning, and SBOM generation for Python and npm dependencies.
- Add deployment-specific port/firewall and service-hardening review. No production network or ingress configuration was available in this repository.
- An SEO-specific role is not present in the reviewed role model. Webhook verification is not applicable until a webhook endpoint is introduced.

## 3. Configuration

For local HTTP development, use:

```dotenv
APP_ENV=development
SESSION_COOKIE_SECURE=false
```

For production, provide configuration through the deployment secret/configuration manager (not committed files):

```dotenv
APP_ENV=production
SESSION_COOKIE_SECURE=true
```

The backend validates these settings at application import/startup. Production database URLs must select PostgreSQL and include `sslmode=verify-full`; ensure the database CA certificate is available to libpq/psycopg. Keep `DATABASE_URL`, `MFA_ENCRYPTION_KEY`, and other credentials private; use a least-privilege database account and rotate credentials through the deployment secret manager. Set `CORS_ORIGINS` to only the deployed frontend origins. Put the API behind HTTPS and configure the frontend to use its HTTPS URL.

## 4. Security testing results

The following checks were run for the implemented security changes:

- `backend/tests/test_workforce_auth.py`: **27 passed**. Includes formula-prefix cases, exported task CSV, secure production cookie output, response headers, HTTPS HSTS, and cross-site request rejection.
- `backend/tests/test_database.py`: production rejects missing/SQLite/unverified-TLS database configurations and development preserves SQLite support.
- Full backend test suite (`backend/tests`): **42 passed**.
- Production-mode import with `SESSION_COOKIE_SECURE` missing or set to `false`: **rejected**, as expected.
- Production-mode configuration with `SESSION_COOKIE_SECURE=true`: **accepted**, as expected.
- Tests reported upstream pytest/Starlette/SlowAPI deprecation warnings; no test failures remained.

This is targeted verification, not a penetration test or a complete dependency/database/infrastructure assessment. Run the full backend suite and migration checks before release.

## 5. Remaining risks

- TLS, HSTS, database transport security, network exposure, and proxy behavior depend on deployment infrastructure and were not verifiable from the repository alone.
- Uploaded files are not malware-scanned.
- External security monitoring and tested backup/restore are not implemented.
- Frontend document CSP, dedicated account lockout, and comprehensive CSRF-token coverage remain unverified or pending.
- Dependency and secret scanning are not automated in the current repository.
- The changes documented here address the initial highest-ranked source-review findings and selected follow-on controls; they do not establish that no other vulnerabilities exist.

## 6. Production recommendations

1. Deploy only behind a maintained HTTPS ingress; enable HSTS there after confirming all relevant hosts support HTTPS.
2. Set `APP_ENV=production`, `SESSION_COOKIE_SECURE=true`, strong private secrets, and exact production CORS origins.
3. Use a least-privilege PostgreSQL role with verified TLS, restricted network access, and encryption-at-rest controls.
4. Add malware scanning for uploads, centralized audit logging/alerting, and encrypted backups; regularly test restore procedures.
5. Add dependency/secret scanning and SBOM generation to CI, then run the full backend suite, migration check, and deployment-specific security tests before release.
6. Keep `ENABLE_LEGACY_DEMO_API` unset or false in production.
