# D-35: Keep Donation URL Out of User Configuration

**Date:** 2026-12-21
**Status:** Accepted

## Context

The donation URL was configurable through `DONATION_URL` in `.env`, although
the application has one intended donation destination. This exposed an
application-owned link as a user-editable setting.

## Decision

Keep the donation URL as an internal constant in `src/config.py`. Continue
using `get_donation_url()` as the shared access point for web, Telegram, and
email links. Localized footer strings use a `{url}` placeholder so they do not
store a separate copy of the destination. Do not read `DONATION_URL` from the
environment or list it in `.env.example`.

## Consequences

- Users can no longer change the donation destination through `.env`.
- All donation surfaces continue using the same URL.
- Changing the destination requires a source-code change.

This supersedes the URL configuration details in D-33; localization behavior
and localized donation text remain unchanged.
