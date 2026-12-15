# D-34: Pre-Authentication Cooldown Keyed to First Successful Authentication

**Date:** 2026-12-15
**Status:** Accepted (implemented Phase 14)
**Phase:** 14 — Pre-Authentication Cooldown Guard

## Context

`run_check()` could be invoked repeatedly (manual CLI or scheduler), each time
authenticating against `inpol.mazowieckie.pl` and scraping all cases. Beyond
honest use (a few checks per day) this becomes a flood/load on a government
resource. The requirement: prevent re-authentication within a short window
(~5 minutes), without making OS-specific assumptions (Windows/Linux/macOS),
and without leaving the interval value plainly greppable in the source.

## Decision

1. **Guard placement: once at entry, before authentication.**
   `run_check()` evaluates the sync window before the auth loop. If blocked,
   no `authenticate_account()` call happens at all; a localized access notice
   is sent instead of the standard result notification.
2. **Checkpoint semantics: first successful authentication wins.**
   The timestamp is stored immediately after the first account yields a
   `logged_in` session, mid-loop, before remaining accounts authenticate and
   before any case fetching. Remaining accounts in the same run are not
   re-checked. Consequences:
   - Case-fetch outcomes (success/failure/crash) never affect the window.
   - If no account authenticates, no checkpoint is written (no lockout on
     portal outage / bad credentials).
   - "First successful" rather than literally "first configured account":
     if account #1 fails and #2 succeeds, the checkpoint follows #2 — the
     server was hit either way.
3. **Storage: SQLite `meta` table** (`checkpoint.v1` → UTC ISO-8601), created
   via `CREATE TABLE IF NOT EXISTS` in the existing `snapshots.db`.
   No DB / no checkpoint row = first try = full flow allowed.
4. **Interval hiding: light obfuscation.** No plain literal, neutral naming
   (`get_sync_window`, `checkpoint.v1`), undocumented `APP_SYNC_WINDOW`
   override for maintainers. **This is obfuscation only**: the user controls
   the code and can always remove the guard. The goal is preventing
   accidental/casual misuse, not a security boundary. Stronger schemes
   (encryption, secret-derived windows) were rejected — brittle and pointless
   against a user who can simply delete the `if`.
5. **Out of scope:** guarding `authenticate_account()` /
   `authenticate_all_accounts()` in `src/auth.py` directly — documented entry
   points funnel through `run_check()`, and a per-call guard would break
   multi-account sequential auth (D-04).

## Consequences

- Honest scheduled use (3×/day) is unaffected; manual burst runs are skipped
  with an explanatory notice on the enabled channels (Telegram and/or email).
- Known accepted bypasses: deleting `snapshots.db`/the meta row, editing the
  code, or setting the env override. Concurrent runs can both pass the entry
  guard before either writes its checkpoint (race window ≈ time to first
  successful auth) — acceptable for a single-user scheduled tool.
- Cross-platform by construction: stdlib `sqlite3` + UTC `datetime` only.
