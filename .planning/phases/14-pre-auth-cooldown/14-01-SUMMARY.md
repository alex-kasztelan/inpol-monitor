# Phase 14 Plan 01: Pre-Authentication Cooldown Guard — Summary

**Sync-window guard before authentication, checkpoint written on first successful auth, localized access notice when blocked**

## Performance

- **Completed:** 2026-12-15
- **Tasks:** storage, config, notifier/email dispatch, orchestrator guard, l10n, tests
- **Files modified:** 10 (+ this summary, ADR, changes note; cherry-picked Phase 13 commit `b637509` onto the branch first)

## Accomplishments
- SQLite `meta` table + `get_meta()` / `set_meta()` in `DatabaseMixin` (`src/storage.py`) — auto-migrates existing DBs, cross-platform stdlib only
- `get_sync_window()` in `src/config.py` — runtime-assembled default (no plain interval literal in code), optional undocumented `APP_SYNC_WINDOW` override, invalid values fall back
- Orchestrator guard evaluated **once at entry**, before any authentication:
  - Blocked → `send_access_notice()`, early return `{}`, **zero** `authenticate_account()` calls
  - First successful auth (mid-loop) → checkpoint `checkpoint.v1` = now(UTC) written immediately; remaining accounts in the same run authenticate unchecked
  - No DB / no checkpoint (first try) → full flow allowed; first successful auth creates the checkpoint
  - Case-call outcomes after auth have no effect on the checkpoint (written before `detect_all_changes()`)
- `TelegramNotifier.send_access_notice()` + `EmailNotifier.send_access_notice()`: localized text (`Notification.AccessNotice` × en/pl/ru/ua), donation footer appended, email only when `EMAIL_ENABLED`
- 17 tests in `tests/test_orchestrator_guard.py`, including the mid-loop ordering assertion (checkpoint after account #1 auth, before account #2 auth)

## Files Created/Modified
- `src/storage.py` — `meta` table, `get_meta()`, `set_meta()`
- `src/config.py` — `get_sync_window()`
- `src/orchestrator.py` — `_sync_window_elapsed()`, guard + early return, mid-loop checkpoint write
- `src/notifier.py` — `send_access_notice()`
- `src/email_notifier.py` — `send_access_notice()`
- `en.json`, `pl.json`, `ru.json`, `ua.json` — `Notification.AccessNotice`
- `tests/test_orchestrator_guard.py` — 17 tests

## Decisions Made
- D-34 (ADR `adr/2026-12-15/`): checkpoint keyed to first *successful* authentication, written mid-loop pre-scrape; interval hiding is light obfuscation only (documented honestly — client-side checks can always be removed by the user who controls the code); guard lives in `run_check()` only, not in `authenticate_account()`
- Blocked run returns `{}` so `main()` exits 0 without an error notification

## Deviations from Plan
None of substance. Note: branch `15-add-restriction-...` was based on main without Phase 13, so the Phase 13 commit was cherry-picked first (`b637509`) to preserve the plan's donation-footer assumption.

## Issues Encountered
None. Full suite: 210 passed; pre-existing 1 failure (`test_telegram_notifier_failure_handling`) and 9 planner errors (missing `sampleCase.json`) unchanged.

## User Setup Required
None. Optional (maintainer-only, deliberately undocumented): `APP_SYNC_WINDOW` env override. pl/ru/ua `AccessNotice` translations are model-proposed — native review welcome.

## Next Phase Readiness
- Repeated manual/scheduled invocations can no longer flood the portal faster than the window; blocked runs make zero inpol calls
- Remaining backlog (M2): case deadline reminders, monthly summary reports, export functionality

---
*Phase: 14-pre-auth-cooldown*
*Completed: 2026-12-15*

## Self-Check: PASSED

- tests/test_orchestrator_guard.py: FOUND — 17 passed
- src/storage.py get_meta/set_meta + meta table: FOUND
- src/config.py get_sync_window: FOUND
- src/orchestrator.py guard + mid-loop checkpoint: FOUND
- src/notifier.py / src/email_notifier.py send_access_notice: FOUND
- en/pl/ru/ua.json Notification.AccessNotice: FOUND
