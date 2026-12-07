# Demo runbook and rehearsal (Phase 35)

The demo path is: **register → upload → extract → review every clause →
convert to task → evidence → calendar → notification → audit**. It is exercised
end-to-end by the key-free Playwright suite (`frontend/e2e/contract-flow.spec.ts`),
which is the local rehearsal gate until the deployed stack exists.

## Rehearsal status (2026-12-07)

| Item | Status | Evidence |
|---|---|---|
| 35.2 Rehearse the script with timing | **Done locally** | `cd frontend && npx playwright test` → 1 passed in ~33 s (backend startup + migrations ~10 s, flow ~16–17 s). Three consecutive clean-DB runs succeeded during Phases 32–33. |
| 35.3 Fallback plan per failure | **Done** | Table below. |
| 35.1 Pre-demo checklist | **Blocked** on accounts/keys | Render/Neon/Groq/Gemini/Resend are not provisioned, so wake-ups, quota checks, and real-email checks cannot be performed. |
| 35.4 Final deploy + smoke test | **Blocked** | Needs Neon URL, Render, Vercel, and the API keys. Runbook: `docs/deployment.md`. |
| 35.5 Tag `v1.0-demo` | **Blocked** | Tag only after 35.4 is green; tagging a non-deployed build would misrepresent it. |

## Timed rehearsal script

1. **0:00 — Register** a fresh organization (one email + password). Land on Documents.
2. **0:20 — Upload** the synthetic PDF, start extraction. Keep talking while it
   runs; the UI polls. Expected: `queued → processing → completed` in seconds
   locally (Groq latency is the variable in production).
3. **1:00 — Review**: accept two clauses, edit one, reject the rest. Point out
   low-confidence flags and the source highlight. Finish with the confirmed
   obligations panel and acknowledgement.
4. **2:00 — Tasks**: convert an obligation, assign an owner, set a due date,
   attach evidence, mark done. Open Change history.
5. **3:00 — Calendar**: show the task and overdue digest. Go to Notifications,
   trigger the scan (or show the scheduled alert), then mark read/snooze.
6. **3:30 — Close** on the disclaimer: descriptive summaries, human verification,
   natural-language audit trail.

Keep one already-uploaded, already-verified document open in a second tab so a
slow upload never stalls the narrative.

## Fallback plan

| Failure | Detect | Response |
|---|---|---|
| Backend cold start (Render) | First request takes seconds / times out | Open the backend `/health` URL 15 minutes before; mention the free-tier spin-down; if still cold, use the second-tab pre-verified document and keep talking. |
| Neon scale-to-zero | First query slow | The same warm-up query covers it; show the retry succeeding rather than hiding it. |
| Groq 429 / daily cap | Extraction stays `processing`, logs show 429 | Switch `LLM_PROVIDER=gemini` (documented fallback) or run the pre-extracted sample; never invent numbers. |
| Live extraction returns weak clauses | Review step looks thin | That is the product working: reject/edit in front of the audience and explain that nothing is trusted blindly. |
| Email in spam / not sent | Notification centre shows the row but inbox is empty | Show the in-app alert and the `failed`/console log; explain the dispatcher retry and the pre-demo spam check. |
| Frontend build/deploy issue | Blank page | Fall back to the local Vite frontend against the deployed backend, or run the whole demo locally with `LLM_PROVIDER=mock` and state clearly that it is a deterministic demo mode, not the accuracy path. |
| Wrong/expired credentials | 401 on login | Re-register a temporary org; data is synthetic, so no cleanup risk. |

## Pre-demo checklist to run once accounts exist

- [ ] Open Render backend `/health` to wake it.
- [ ] Run one query against Neon.
- [ ] Check Groq usage vs. the daily cap.
- [ ] Confirm Gemini fallback credentials.
- [ ] Keep a pre-uploaded, pre-verified sample document ready.
- [ ] Send a test alert and confirm arrival (check spam).
- [ ] Confirm `FRONTEND_ORIGIN` matches the deployed frontend and CORS passes.
- [ ] Confirm `/health` reports the database as reachable.
- [ ] Re-run `npx playwright test` locally after any last-minute change.

## Honest gaps

- The rehearsal proves the local flow, not the deployed cold-start behaviour.
- Live LLM accuracy numbers are still pending a key; do not present simulated
  output as measured accuracy.
- The release tag is intentionally absent until the deployed stack is smoke-tested.
