# D-37: Use Channel-Specific Donation Footers

**Date:** 2026-12-22
**Status:** Accepted

## Context

Telegram rejects the BuyCoffee image-based donation footer. Email can render
that badge, and the original image-linked footer should remain available there.

## Decision

- Keep `Donation.Footer` as a localized text hyperlink for Telegram.
- Add `Donation.EmailFooter` as a localized image hyperlink for email.
- Combined email messages must not reuse the Telegram footer; `EmailNotifier`
  appends the email-specific footer.

## Consequences

- Telegram messages remain deliverable with a text-only donation hyperlink.
- Email notifications retain the localized BuyCoffee image badge linked to the
  fixed donation URL.
- Each supported language bundle maintains both footer variants.
