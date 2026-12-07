# Accessibility pass (Phase 33)

Scope: WCAG 2.1 AA hygiene for the verification-heavy UI — contrast, keyboard
operation, visible focus, labels, and a screen-reader sanity check. This is a
pragmatic pass for a capstone, not a full WCAG audit; the residual risks below
are deliberate and documented.

## 33.1 Colour contrast

All UI text uses Tailwind's default slate/amber/green/blue/red scales on white
or tinted-note backgrounds. The audit checked every custom usage and removed
the remaining low-contrast `text-slate-400` labels, which are below AA for
normal text on white (~2.6:1):

| Location | Before | After |
|---|---|---|
| `ReviewCompletePanel` — status suffix | `text-slate-400` | `text-slate-500` |
| `TasksPage` — "Standalone" recurrence label | `text-slate-400` | `text-slate-500` |
| `ObligationsPage` — member-visible convert cell | `text-slate-400` | `text-slate-500` |

`text-slate-500` on white is ~4.76:1, which clears the 4.5:1 AA threshold for
normal text. Status badges pair a tinted background with a dark foreground
(`bg-amber-100 text-amber-900`, `bg-green-100 text-green-800`,
`bg-blue-100 text-blue-800`, `bg-red-100 text-red-800`) and exceed AA. No
product text is conveyed by colour alone: every badge and status also has a
text label, and the low-confidence flag pairs its amber rule with the words
"Low confidence".

## 33.2 Keyboard navigation

The verification workspace is usable without a mouse:

- **Clause selection** — each clause card has a `Show source` button
  (`aria-pressed` reflects selection, `data-testid="select-<id>"`). Cards no
  longer rely on a clickable `<div>` alone.
- **DOCX text highlights** — `<mark>` elements are `role="button"`,
  `tabIndex={0}`, and respond to Enter/Space, with an `aria-label` naming the
  clause.
- **Accept / Edit / Reject** — already real `<button>`s; every dialog field is
  a labelled input/select.
- **Scrollable regions** — the clause list (`aside`) and both viewers
  (`DocumentViewer`, `TextViewer`) are focusable `role="region"`s with an
  `aria-label`, so keyboard users can scroll them.
- **Upload drop zone** — `role="button"`, `tabIndex={0}`, Enter/Space opens the
  file picker; the hidden file input remains reachable by its label.
- **Convert-to-task dialog** — autofocuses the title field and closes on
  Escape.
- **Skip link** — "Skip to main content" is the first focusable element and
  jumps to `main#main-content` (`tabIndex={-1}`).
- **Visible focus** — a global `:focus-visible` rule in `index.css` draws a
  2 px slate-700 outline with a 2 px offset, overriding `focus:outline-none`
  used for mouse styling. WCAG 2.4.7.

## 33.3 Labels, icons, and ARIA

- Decorative glyphs are `aria-hidden` (`NotificationBell` bell, audit timeline
  dot, spinners).
- Icon-only controls carry `aria-label` (notification bell, evidence file
  input, rejection confirmation).
- Every form control has an associated `<label htmlFor>`; where a visible
  label would break the layout (snooze date in a table row) a `sr-only` label
  is used.
- The user menu exposes `aria-haspopup="menu"` and `aria-expanded`.
- The disclaimer banner is `role="note"` and appears on every authenticated
  page.

## 33.4 Screen-reader sanity check

- A polite live region (`data-testid="clause-announcement"`) announces the
  selected clause: type, page (or "text location"), and the plain-language
  summary. Visual highlight changes are therefore not silent.
- Document extraction status (`data-testid="status-<id>"` on the documents
  page) is an `aria-live="polite"` region, so "queued → processing →
  completed" is announced.
- Clause review progress (`aria-label="Clause review progress"`) and the
  confirmed-obligations panel expose counts as text, not just bars/colours.
- Manual check performed with the DOM accessibility tree and keyboard-only
  traversal in Chromium/Vite; no screen-reader vendor (NVDA/VoiceOver) was
  available in the build environment, so this remains a structural check
  rather than a recorded assistive-technology session.

## 33.5 Verification

- New Vitest case in `frontend/tests/verification.test.tsx` focuses
  `select-c1`, presses Enter, and asserts the card becomes selected and the
  live region reads "Selected clause: Renewal, page 1".
- Existing suite (57 tests), `tsc --noEmit`, ESLint, production build, and the
  key-free Playwright E2E flow were re-run green after these changes.

## Residual risks (accepted)

- **No focus trap** in the convert-to-task dialog: Tab can move behind the
  overlay. It is a small modal over a single page; Escape and autofocus cover
  the common path. A trap is a later-phase polish item.
- **PDF canvas content is not exposed to screen readers.** The text layer is
  not reconstructed from the rendered canvas; accessibility is provided by the
  clause cards and the DOCX/`TextViewer` path, whose text is real DOM text.
- **No automated accessibility CI.** There is no axe/pa11y gate and no
  computed-contrast assertion in CI; contrast was checked by scale
  inspection, so a future theme change could regress it silently.
- **No recorded manual screen-reader session** (see 33.4).
