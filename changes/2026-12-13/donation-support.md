# Changes Summary — Donation Support (Phase 13)

**Date:** 2026-12-13
**Change type:** Feature addition (M2 Enhancements — first item)

## Summary

Added donation support to Inpol Monitor:

1. **Web UI** — a "Donate" button in the navbar linking to `DONATION_URL`.
2. **Notifications** — a donation hyperlink appended at the bottom of every Telegram message and every email, with the message text chosen according to the `NOTIFICATION_LANGUAGE` setting.

## Files changed

| File | Change |
|------|--------|
| `.env.example` | Added `DONATION_URL=https://buycoffee.to/inpol-monitor/` section |
| `src/config.py` | Added `get_donation_url()` (env var with buycoffee default) |
| `src/web/__init__.py` | Context processor injects `donation_url` |
| `src/web/templates/base.html` | Donate button (rendered only when `donation_url` set), localized via `Donation.Button` |
| `src/notifier.py` | `_get_donation_footer` / `_append_donation_footer`; wired into `_build_single_message`, `_build_change_message`, `_build_error_message` |
| `src/email_notifier.py` | `_get_donation_footer_html`; wired into `_format_change_email` and `_format_error_email` |
| `en.json` | `Donation.Button` = "Donate"; `Donation.Footer` English text with `{url}` |
| `pl.json` | `Donation.Button` = "Darowizna"; `Donation.Footer` Polish |
| `ru.json` | `Donation.Button` = "Пожертвовать"; `Donation.Footer` Russian |
| `ua.json` | `Donation.Button` = "Підтримати"; `Donation.Footer` Ukrainian |
| `tests/test_donation.py` | **New** — 10 tests (config, l10n, Telegram footer, email footer) |

## Localization behavior

- Notification footer language is driven by `NOTIFICATION_LANGUAGE` (existing mechanism via `_tn()` in notifier and `t(..., language=)` in email notifier).
- The link text itself is localized per language (e.g. pl "Ofiarować", ru "Сделайте пожертвование", ua "Зробіть пожертвування") — see ADR `adr/2026-12-13/D-33-donation-footer-localization.md`.
- The `Donation.Footer` string contains a `{url}` placeholder; the actual `DONATION_URL` is substituted at runtime, keeping the URL in settings (`.env`) rather than in the l10n files.

## Tests

```
tests/test_donation.py — 10 passed
Full suite: 193 passed, 1 failed, 9 errors (pre-existing: test_telegram_notifier_failure_handling + 9 planner fixtures missing sampleCase.json — unchanged by this work)
```
