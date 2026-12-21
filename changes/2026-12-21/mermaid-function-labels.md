# Changes Summary — Mermaid Localization Diagram

**Date:** 2026-12-21  
**Change type:** Documentation fix

## Summary

Quoted Mermaid node labels containing function-call parentheses in sections 8
and 10 of the system-interactions documentation. Also assigned a valid node ID
to the JSON mappings destination in section 8; it had been plain text after an
edge, causing another Mermaid parse error.

## Files changed

- `docs/en/system-interactions/SYSTEM_INTERACTIONS.md`
- `docs/pl/system-interactions/SYSTEM_INTERACTIONS.md`
- `docs/ru/system-interactions/SYSTEM_INTERACTIONS.md`
- `docs/ua/system-interactions/SYSTEM_INTERACTIONS.md`

## Validation

Confirmed the function-call labels are quoted and the JSON mappings edge has a
valid destination node in all four localized documents. `git diff --check`
passes.
