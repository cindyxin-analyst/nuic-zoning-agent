# Source Maintenance Testing Guide

Each source must pass five gates: metadata and authority validation, extraction review, isolated test-index build, source-specific tests, and applicable reviewed Golden Cases.

Test an applicable address and a negative address where the source must not be selected. For overlays or redevelopment plans, include an address inside and outside the area. For replacements, compare the previous active version. For amendments, verify base + active amendments − superseded provisions.

Questions should cover What can I build here, height, stories, setbacks, permitted uses, parking, and board/variance procedure. Confirm the document ID, current version, page/section citation, supporting-source title and authority, and that Draft, Failed, Inactive, or Superseded sources never appear.

Test indexes are isolated. A failed test or Golden Case must leave production unchanged. Record warnings separately from blocking failures; never mark a Golden Case passed without a reviewed expected answer.

After activation, run production smoke checks and retain the previous index pointer. For rollback, verify the prior document and index are intact before confirmation.
