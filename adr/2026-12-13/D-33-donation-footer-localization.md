# D-33: Donation Footer Text Localized per NOTIFICATION_LANGUAGE

**Date:** 2026-12-13
**Status:** Accepted (implemented Phase 13)
**Phase:** 13 — Donation Support

## Context

Phase 13 appends a donation hyperlink ("If you find the tool useful, please consider
contributing to its further improvement. I welcome any ideas or suggestions for enhancing
the solution. Your support for the development of this tool is greatly appreciated —
Make a donation") to the bottom of every Telegram and email notification, plus a
"Donate" button in the web UI.

The project already has a `NOTIFICATION_LANGUAGE` setting that drives the language of
notifications separately from the web UI `LANGUAGE`. The donation footer must follow
the same setting so the footer language always matches the rest of the notification.

## Decision

1. **Store the donation text in l10n bundles** (`en.json`, `pl.json`, `ru.json`,
   `ua.json`) under a `Donation` object:
   - `Donation.Button` — short label for the web UI button
   - `Donation.Footer` — full footer text containing a `{url}` placeholder
2. **URL stays in settings, not l10n.** The footer string contains `{url}`; code
   substitutes it at runtime with `get_donation_url()` (`DONATION_URL` env var,
   default `https://buycoffee.to/inpol-monitor/`). This allows changing the URL
   without touching language files.
3. **Link text is fully localized.** The anchor text ("Make a donation" en,
   "Ofiarować" pl, "Сделайте пожертвование" ru, "Зробіть пожертвування" ua) is part of
   the translated string, not a separate English literal in code.
4. **Resolution uses the existing notification-language mechanism:**
   - Telegram: `_tn("Donation.Footer", ...)` in `src/notifier.py`
   - Email: `t("Donation.Footer", ..., language=NOTIFICATION_LANGUAGE)` in
     `src/email_notifier.py`
   - Web button: session-language `t("Donation.Button", "Donate")` in `base.html`

## Consequences

- One l10n key drives all notification channels; adding a language = adding the bundle.
- The `{url}` placeholder convention means translators must preserve `{url}` verbatim.
- If `NOTIFICATION_LANGUAGE` points at a missing key, the English default in the
  `t()` call is used as fallback (same pattern as existing status labels).

## Alternatives Considered

- **Hardcode English text in each builder** — rejected: footer language would diverge
  from the rest of the notification.
- **Put the URL inside the l10n strings** — rejected: URL is deployment configuration
  (D-07 pattern: credentials/config in `.env`), not content.
