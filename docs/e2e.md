# End-to-end tests (Playwright)

Phase 32 adds one Playwright scenario that exercises the full product path
against real services locally, with no API keys:

1. register → log out → log in;
2. upload a synthetic PDF → run extraction → review every clause
   (accept / edit / reject) → acknowledge the confirmed obligations;
3. convert an obligation → create a task → assign a member → attach evidence →
   mark the task done → check the audit trail;
4. confirm the task appears on the calendar, then trigger the notification scan
   and confirm the in-app alert (email dispatch is exercised through the
   console provider and verified out-of-band).

The suite lives in `frontend/e2e/contract-flow.spec.ts`.

## What `npm run e2e` starts

Playwright owns both processes, so no terminals need to be open:

| Process | Port | Configuration |
|---|---|---|
| Backend (uvicorn) | `127.0.0.1:8010` | `e2e/start-backend.mjs` deletes `e2e_backend.db` + `e2e_uploads/`, applies Alembic migrations, then starts the API |
| Frontend (Vite dev) | `localhost:5180` | Set `VITE_API_BASE_URL=http://127.0.0.1:8010` |

The backend environment is deliberately isolated:

```text
DATABASE_URL=sqlite:///<repo>/e2e_backend.db
LLM_PROVIDER=mock              # deterministic keyword rules, no network/key
SCHEDULER_ENABLED=false        # the test calls POST /notifications/scan itself
EMAIL_PROVIDER=console         # logs instead of calling Resend
FRONTEND_ORIGIN=http://localhost:5180
STORAGE_PATH=<repo>/e2e_uploads
AUTH_RATE_LIMIT_PER_MINUTE=10000
```

Ports **8010/5180** are intentionally different from the dev defaults
(8000/5173), so a running dev server is never reused. Both artifacts are
gitignored; every run starts from an empty database.

> `LLM_PROVIDER=mock` is a deterministic keyword-based provider for local
> development and tests only. It is **not** a model and its output is **not** an
> accuracy measurement — see `docs/accuracy-report.md` for the Phase 31 eval.

## Prerequisites

- Python virtualenv at `.venv` with `backend/requirements.txt` installed.
- `frontend/node_modules` installed (`npm install`).
- Chromium for Playwright (one-time, ~120 MB):

```powershell
cd frontend
npm run e2e:install
```

## Run

```powershell
cd frontend
npm run e2e
```

Useful variants:

```powershell
npx playwright test --headed          # watch the browser
npx playwright test --debug           # step through with the inspector
npx playwright test -g "32.2"         # run one named step
npm run e2e:report                    # open the last HTML report
```

Failures keep a screenshot, video and trace under `frontend/test-results/`;
open a trace with `npx playwright show-trace <path-to-trace.zip>`.

## CI (optional)

The suite is not wired into `.github/workflows/ci.yml` yet. It is deterministic
and key-free, but adds a ~120 MB browser download and two servers to every run;
the project rule is to run it locally before each demo/milestone (32.5 stays
open as optional). To enable it later:

```yaml
- run: npm ci
  working-directory: frontend
- run: npx playwright install --with-deps chromium
  working-directory: frontend
- run: npm run e2e
  working-directory: frontend
```

The backend job also needs the Python venv at the repo root (the launcher
expects `.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on Linux).
