# Changes Summary — Fixed Donation URL

**Date:** 2026-12-21
**Change type:** Configuration behavior

## Summary

Removed `DONATION_URL` from `.env.example` and stopped reading it from the
environment. The application now uses one internal URL value shared by web,
Telegram, and email donation links; localized footer templates retain only a
`{url}` placeholder. Users cannot override it through `.env`.

## Files changed

- `.env.example` — removed the donation URL setting.
- `src/config.py` — made the donation URL application-owned rather than
  environment-configurable.
- `src/web/__init__.py` — uses the shared donation URL accessor.
- `src/notifier.py`, `src/email_notifier.py` — use the shared URL accessor and
  clarified documentation.
- `en.json`, `pl.json`, `ru.json`, `ua.json` — use the internal URL placeholder.
- `tests/test_donation.py` — verifies that an environment override is ignored.
- `adr/2026-12-21/D-35-fixed-donation-url.md` — recorded the decision.

## Validation

`pytest tests/test_donation.py tests/test_web.py -q` — 16 passed.
