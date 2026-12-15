# Changes Summary — Pre-Authentication Cooldown Guard (Phase 14)

**Date:** 2026-12-15
**Change type:** Feature addition (run-rate protection for the portal)

## Summary

The checker can no longer authenticate against `inpol.mazowieckie.pl` more
often than a short minimum window after the previous *successful*
authentication:

- The guard runs **once at entry** to `run_check()`, before any
  authentication call. Blocked runs send a localized access notice
  ("Something is wrong with accessing the Inpol resource, please try in
  10 minutes again") over the enabled channels (Telegram and/or email) and
  exit without touching the portal.
- The checkpoint (`checkpoint.v1`, UTC ISO-8601) is written to the SQLite
  `meta` table **immediately after the first successful authentication**,
  mid-loop. Remaining accounts in the same run authenticate freely (no
  per-account re-check).
- First-ever try (no DB yet / no checkpoint) → full flow allowed.
- Case-fetch outcomes do not affect the window; failed authentication does
  not write a checkpoint.
- The interval default is assembled at runtime in `get_sync_window()`
  (no plain literal in source, undocumented `APP_SYNC_WINDOW` override) —
  light obfuscation only, see ADR D-34.
- Cross-platform: stdlib SQLite + UTC datetime only (Windows/Linux/macOS).

Note: the Phase 13 donation commit was cherry-picked onto this branch first
(`b637509`) because the branch was based on main without it.

## Files changed

| File | Change |
|------|--------|
| `src/storage.py` | `meta` table in `_init_db()`; `get_meta()` / `set_meta()` |
| `src/config.py` | `get_sync_window()` helper |
| `src/orchestrator.py` | `_sync_window_elapsed()`; entry guard + early return; mid-loop checkpoint write on first successful auth |
| `src/notifier.py` | `send_access_notice()` (Telegram + enabled-email dispatch, donation footer) |
| `src/email_notifier.py` | `send_access_notice()` plain sender via `_send_email()` |
| `en.json`, `pl.json`, `ru.json`, `ua.json` | `Notification.AccessNotice` key ×4 |
| `tests/test_orchestrator_guard.py` | **New** — 17 tests |

## Tests

```
tests/test_orchestrator_guard.py — 17 passed
Full suite: 210 passed, 1 failed, 9 errors (pre-existing: test_telegram_notifier_failure_handling + 9 planner fixtures missing sampleCase.json — unchanged)
```
