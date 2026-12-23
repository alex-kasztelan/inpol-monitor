# D-38: Add Developer Contact to Notification Footers

**Date:** 2026-12-22
**Status:** Accepted

## Context

Combined email footers redundantly listed the Inpol accounts already shown in
the notification summary. Users also need a direct way to contact the developer.

## Decision

- Remove the account login list from combined email footers.
- Add `inpol.monitor@gmail.com` below the channel-specific donation footer.
- Use a `mailto:` link in email footers and a plain address in Telegram footers.
- Retain the existing `account_logins` method argument for compatibility even
  though it is no longer rendered.

## Consequences

- Combined email notifications no longer repeat account information.
- Email and Telegram footers provide a consistent developer contact address.
