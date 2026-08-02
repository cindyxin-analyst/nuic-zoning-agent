---
name: nuic-golden-case-validation
description: >
  Create, update, or run source-backed golden-case tests for representative
  NUIC zoning properties. Use for end-to-end property, zoning, source, rule,
  calculation, scenario, approval, and answer validation. Do not hardcode
  expected production answers by street address.
---

# Validate golden cases

Use existing fixtures or repeatable mocked official responses. Verify property
identity, zoning/RDP scope, document versions, assertions and locators,
calculation inputs/outputs, scenario differences, approval path, fail-closed
cases, and absence of unsupported final claims. Separate live from offline
tests and avoid transient page state. Never encode address-to-answer production
logic. Run targeted and full suites, report evidence and deviations, then stop.
