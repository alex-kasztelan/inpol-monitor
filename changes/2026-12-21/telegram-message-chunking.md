# Changes Summary — Telegram Message Chunking

**Date:** 2026-12-21
**Change type:** Telegram notification behavior

## Summary

Telegram change notifications are now split into sequential messages using a
4,000 rendered-text UTF-16-unit target. Summary entries remain whole; large
case detail blocks split only between complete change entries, with the case
heading and metadata repeated. The donation footer stays intact and moves to
its own final message when it cannot fit. Email continues to receive one full
message with every case and the footer.

## Files changed

- `src/notifier.py` — added rendered-text counting and Telegram-only chunking;
  retained the full combined email renderer.
- `tests/test_notifier.py` — added coverage for summary/detail chunking, footer
  placement, HTML/entity length counting, oversized change handling, and
  unchanged email delivery.
- `tests/planner/test_telegram_fail.py` — corrected the test setup to configure
  the three recipients its assertion describes.
- `.planning/PROJECT.md`, `.planning/ROADMAP.md`,
  `.planning/STATE.md`, and
  `.planning/phases/05-telegram-notifications/05-CONTEXT.md` — recorded the
  requirement and phase update.
- `adr/2026-12-21/D-36-telegram-message-chunking.md` — recorded the decision.

## Validation

- `pytest tests/test_notifier.py tests/test_email_notifier.py tests/test_donation.py tests/planner/test_telegram_fail.py -q` — 41 passed.
- `pytest -q` — 223 passed, 2 failed, 9 errors. The remaining failures are
  existing orchestration cooldown/run-counter assertions; the planner errors
  are due to missing `sampleCase.json` fixtures.
