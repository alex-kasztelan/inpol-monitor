# D-36: Chunk Telegram Change Notifications by Rendered Length

**Date:** 2026-12-21
**Status:** Accepted
**Phase:** 05 — Telegram Notifications (post-completion enhancement)

## Context

The notifier builds one combined change notification for Telegram. As the
number of tracked cases or the length of change descriptions grows, that
message can exceed Telegram's `sendMessage` text limit. Email notifications
must remain a single message with all cases and the donation footer.

## Decision

1. Build Telegram change notifications as sequential chunks with a target of
   4,000 rendered-text UTF-16 units per message. Count text after HTML entity
   parsing; formatting tags and link targets do not count. UTF-16 counting is
   conservative for supplementary Unicode characters.
2. Keep every summary entry intact. Keep each case's detail block intact when
   it fits; if it is too large, split only between complete change entries and
   repeat the case heading and metadata in continuation messages.
3. Keep the donation footer intact. Append it to the last chunk when it fits;
   otherwise send it as a separate final message.
4. If a single indivisible component cannot fit Telegram's 4,096-character
   hard limit, log the failure without truncating content. Continue to send
   the unchanged full email when email notifications are enabled.
5. Keep the existing full-message renderer for email. Chunking applies only
   to Telegram change notifications.

## Consequences

- Large Telegram change notifications may arrive as multiple consecutive
  messages.
- A single component larger than Telegram's hard limit cannot be delivered
  through `sendMessage`; the failure is logged and the email remains complete.
- Email content and its one-message delivery behavior remain unchanged.
