---
name: nuic-implement-phase
description: >
  Implement a specifically requested NUIC project phase with minimal,
  test-driven, backward-compatible changes. Use only when the user explicitly
  requests a numbered phase or bounded milestone. Do not use for isolated bugs.
---

# Implement a Phase

Confirm the last accepted Phase and read the requested scope. Identify allowed
and prohibited changes. Run baseline tests. List model and API effects. Add
acceptance fixtures/tests, then domain logic, service/orchestrator integration,
and UI changes last. Preserve schema compatibility. Run Phase, complete
offline, and required live tests. Produce the requested acceptance report.
Stop without starting another Phase.
