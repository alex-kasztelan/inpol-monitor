# Changes Summary — Telegram-Compatible Donation Footer

**Date:** 2026-12-21
**Change type:** Notification formatting

## Summary

Replaced the donation image markup in all localized notification footers with
plain hyperlinks. Each link keeps the text from its former localized `alt`
attribute, so Telegram HTML parsing can accept the notification while retaining
the intended donation call to action.

## Files changed

- `en.json`, `pl.json`, `ru.json`, `ua.json` — use plain anchor links with the
  former image alt text as visible link text.
- `tests/test_donation.py` — verify all footers avoid image, target, and style
  markup and preserve localized link text.

## Validation

`pytest -q tests/test_donation.py tests/test_notifier.py` — 21 passed.
