# Security checklist (Phase 30)

Living evidence for the Phase 30 security pass. Each item states the control,
where it lives, how it is verified, and the current result. Re-run the commands
below before a demo or deploy.

Last verified: **2026-12-07** (backend 151 tests, frontend 56 tests, migrations at
`d1b7c3e5f9a2`).

## Automated gates

```powershell
# Backend: lint, types, tests (includes the executable checklist below)
.\.venv\Scripts\ruff.exe check backend
.\.venv\Scripts\mypy.exe
.\.venv\Scripts\pytest.exe backend/tests -q
# Frontend
cd frontend
npx tsc --noEmit
npx eslint src tests
npm run test
npm run build
```

Result: ruff clean, mypy clean (58 files), backend **151 passed**, tsc/eslint
clean, frontend **56 passed**, production build succeeds.

| Control | Where | Verification | Result |
|---|---|---|---|
| Uniform error envelope `{detail, code}` | `app/core/errors.py` | `tests/test_hardening.py::test_error_envelope_on_auth_404_and_405`, `::test_conflict_and_forbidden_use_the_envelope` | ✅ 401/403/404/405/409 all carry a stable `code` |
| No stack traces or submitted values echoed | `app/core/errors.py` | `::test_validation_errors_are_422_and_do_not_echo_input`, `::test_health_degrades_when_database_is_unreachable` | ✅ 422 lists `{loc,msg,type}` only; unhandled errors log server-side and return a generic 500 |
| Every data route requires a user (org scoping) | `app/core/deps.py` | `::test_every_protected_route_requires_current_user` flattens included routers and asserts `get_current_user` on every non-public route | ✅ ≥20 routes checked; public set is `/auth/register`, `/auth/login`, `/auth/refresh`, `/health` |
| No raw SQL / string interpolation | `app/` | `::test_no_raw_sql_or_string_interpolated_queries` scans for `text(...)` imports and f-string `execute(...)` | ✅ no offenders |
| Secrets only from env; `.env.example` complete | `app/core/config.py`, `.env.example` | `::test_env_example_complete_and_no_live_secrets_tracked` | ✅ required keys present; `.env` gitignored; no `re_`/`gsk_`/`sk-` live-key patterns in tracked source |
| CORS restricted | `app/main.py` | `::test_cors_is_restricted_to_the_configured_origin` | ✅ single configured origin, no `*` |
| File access checks | `app/api/documents.py`, `app/api/evidence.py` | route audit + org-scoped lookups (404 across orgs); 25 MB / 10 MB caps and MIME allowlists | ✅ downloads resolve through the org, filenames sanitized |
| Password hashing cost | `app/core/security.py` | `::test_password_hashing_uses_adequate_bcrypt_cost` | ✅ bcrypt cost 12 |
| Access-token expiry | `app/core/security.py` | `::test_expired_access_token_is_unauthorized` | ✅ expired JWT → 401 `unauthorized` |
| Refresh rotation | `app/api/auth.py`, `users.refresh_token_version` | `::test_refresh_rotation_retires_the_presented_token` | ✅ old token replay → 401; rotated token continues the chain |
| Auth throttling | `app/core/rate_limit.py` | `::test_auth_rate_limit_returns_429` | ✅ 429 `rate_limited` + `Retry-After` |
| Health check includes the DB | `app/main.py` | `::test_health_checks_database`, `::test_health_degrades_when_database_is_unreachable` | ✅ `{status: ok, database: ok}` / 503 `service_unavailable` |
| Frontend rotates the refresh token | `frontend/src/api/client.ts` | manual + Vitest | ✅ a 401 triggers one refresh and stores the rotated pair |

## Input validation audit (30.2)

- Every request body, query parameter and path parameter is a Pydantic model or
  typed FastAPI parameter (`extra="forbid"` on request schemas); unknown fields
  are rejected rather than silently accepted.
- Uploads: `MAX_UPLOAD_BYTES` 25 MB (documents) and `MAX_EVIDENCE_BYTES` 10 MB
  (evidence); MIME allowlists (`SUPPORTED_MIME`, `SUPPORTED_EVIDENCE_MIME`);
  client filenames sanitized in `app/core/storage.py`.
- Date ranges are bounded: calendar and obligation/task filters reject
  `from > to`, and calendar ranges wider than 90 days are rejected (Phase 24).
- Auth payloads cap password length at 128 and require 8+ characters on
  registration.

## Auth throttling details

- Sliding window keyed by `(scope, client IP)`; scopes are `register`, `login`,
  `refresh`, so a flood on one route cannot lock out another.
- `AUTH_RATE_LIMIT_PER_MINUTE` (default 10, `0` disables) and
  `AUTH_RATE_LIMIT_WINDOW_SECONDS` (default 60).
- Window state is in-process memory and clears on restart — acceptable for the
  single-instance free tier; multi-worker deploys would need Redis or a
  gateway-level limit.

## Graceful degradation (30.5)

- **LLM down:** `app/pipeline/extract.py` retries with a timeout and raises
  `ExtractionFailedError`; the document is marked `failed` and can be
  re-extracted, never crashing the request or the queue.
- **Email down:** `app/services/email.py` marks the notification `failed`
  instead of raising; the next scan retries it.
- **Database down:** `/health` returns 503; startup still fails fast if the DB
  is unreachable at boot.

## Live smoke evidence (2026-12-07)

Run against a fresh SQLite DB with `AUTH_RATE_LIMIT_PER_MINUTE=5`:

```json
{
  "health": { "status": "ok", "database": "ok" },
  "unauth": { "status": 401, "body": { "detail": "Not authenticated", "code": "unauthorized" } },
  "validation": { "status": 422, "code": "validation_error", "echoes_password": false },
  "refresh": { "refresh_changed": true, "replay_status": 401, "replay_code": "unauthorized", "rotated_access_works": 200 },
  "login_attempts": [401, 401, 401, 401, 401, 429],
  "retry_after": "60"
}
```

Browser check: replacing the stored access token with a tampered value issued a
401 → `/auth/refresh` 200 → retried requests 200, and localStorage held a new
access **and** refresh token.

## Residual risks / accepted for v1

| Risk | Why accepted | Mitigation if it matters |
|---|---|---|
| No account lockout after repeated failures | Per-process throttle caps the rate; lockout needs shared state and a reset flow | Add a Redis-backed counter and an admin unlock, or move to the identity provider |
| Tokens in `localStorage` | SPA on a separate origin from the API; no server-rendered cookie session in v1 | Move to httpOnly, `SameSite` cookies with CSRF protection |
| Throttle is per-process | Free-tier single instance (Render) | Redis / gateway limits when scaling past one worker |
| No CSP / security headers | Vite dev + static Vercel preview; not configured | Add headers in Vercel/Render config or a middleware |
| `gitleaks` not installed locally | Manual regex scan + `.gitignore` + env-only secrets | Run `gitleaks detect` in CI |
| Dependency scanning not automated | Time-boxed capstone | Enable Dependabot + `pip-audit` / `npm audit` in CI |
| Error envelope is additive | Clients that only read `detail` keep working | Nothing to change; `code` is the stable field for branching |

## Notes for the demo

- Set a real `JWT_SECRET_KEY` and a strong `DATABASE_URL` password; never reuse
  the example values.
- Keep `AUTH_RATE_LIMIT_PER_MINUTE` at 10 or lower in production; `0` is for
  local tooling only.
- Confirm `/health` before demoing so the Render/Neon cold start is visible and
  not mistaken for a bug.
