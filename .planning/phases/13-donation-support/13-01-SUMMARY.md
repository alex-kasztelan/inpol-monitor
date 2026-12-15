# Phase 13 Plan 01: Donation Support — Summary

**Donation URL setting, localized donation footer on notifications, and Donate button in the web UI**

## Performance

- **Duration:** ~20 min (planning + implementation + tests)
- **Completed:** 2026-12-13
- **Tasks:** 6
- **Files modified:** 12

## Accomplishments
- `DONATION_URL` environment setting with default `https://buycoffee.to/inpol-monitor/`
- Donation localization keys (`Donation.Button`, `Donation.Footer`) added to en.json, pl.json, ru.json, ua.json — fully localized including the link text; `{url}` placeholder substituted at runtime
- Web UI renders a "Donate" button in the navbar (visible only when `DONATION_URL` is set)
- Every Telegram message builder appends a donation footer whose language follows `NOTIFICATION_LANGUAGE`
- Every email formatter (change + error) appends a donation footer whose language follows `NOTIFICATION_LANGUAGE`
- Covered by 10 tests in `tests/test_donation.py`

## Task Commits

Each task implemented in order:
1. **Task 1:** Add `DONATION_URL` configuration (`.env.example`, `src/config.py` `get_donation_url()`)
2. **Task 2:** Add `Donation` l10n keys to en/pl/ru/ua.json
3. **Task 3:** Web UI — inject `donation_url` context (`src/web/__init__.py`) + Donate button (`src/web/templates/base.html`)
4. **Task 4:** Telegram footer — `_get_donation_footer` / `_append_donation_footer` (`src/notifier.py`), wired into `_build_single_message`, `_build_change_message`, `_build_error_message`
5. **Task 5:** Email footer — `_get_donation_footer_html` (`src/email_notifier.py`), wired into `_format_change_email` and `_format_error_email`
6. **Task 6:** Tests — `tests/test_donation.py` (10 tests)

## Files Created/Modified
- `.env.example` — `DONATION_URL=https://buycoffee.to/inpol-monitor/` section
- `src/config.py` — `get_donation_url()` helper
- `src/web/__init__.py` — `donation_url` in template context
- `src/web/templates/base.html` — Donate navbar button
- `src/notifier.py` — footer helpers + wired into 3 builders
- `src/email_notifier.py` — footer helpers + wired into 2 formatters
- `en.json`, `pl.json`, `ru.json`, `ua.json` — `Donation.Button` / `Donation.Footer`
- `tests/test_donation.py` — 10 tests (config, l10n, Telegram, email)

## Decisions Made
- Donation footer text is fully localized per notification language, including the link text ("Ofiarować" pl, "Сделайте пожертвование" ru, "Зробіть пожертвування" ua) — see D-33
- `{url}` placeholder substituted at runtime from `DONATION_URL` so the link target stays in settings, not l10n
- Combined email path reuses `_build_single_message`, so its footer is covered by Task 4; change/error email formatters get their own footer

## Deviations from Plan

None — plan executed as written.

## Issues Encountered
- One initial test failure: pl.json link text is localized ("Ofiarować"), so the l10n test now validates anchor structure (`<a href=` … `</a>` + `{url}`) instead of English wording — no code change needed.

## User Setup Required
None. Optional: set `DONATION_URL` in `.env` to override the default `https://buycoffee.to/inpol-monitor/`. Optionally review the pl/ru/ua translations (proposed, verify with native speaker).

## Next Phase Readiness
- Donation support complete; notifications and web UI carry a donation link in all supported languages
- Remaining backlog (M2): case deadline reminders, monthly summary reports, export functionality

---
*Phase: 13-donation-support*
*Completed: 2026-12-13*

## Self-Check: PASSED

- tests/test_donation.py: FOUND — 10 passed
- src/config.py get_donation_url: FOUND
- src/web/templates/base.html Donate button: FOUND
- en/pl/ru/ua.json Donation keys: FOUND
- src/notifier.py footer: FOUND
- src/email_notifier.py footer: FOUND
