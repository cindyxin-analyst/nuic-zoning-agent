---
name: nuic-add-regulatory-source
description: >
  Add or update an official zoning ordinance, redevelopment plan, amendment,
  overlay, historic document, map, or regulatory website in the NUIC source
  registry and ingestion pipeline. Use when adding or updating a regulatory
  source. Do not use for extraction bugs affecting registered sources.
---

# Add a regulatory source

Inspect the existing registry and document model. Establish jurisdiction,
authority, document type, title, official URL, effective/adoption dates, and
amendment relationships. Bind scope to the relevant zone, RDP, overlay,
historic district, or map condition. Use the existing ingestion pipeline and
respect storage policy. Handle HTML, text PDFs, and scanned PDFs through their
existing paths. Validate scope, excerpts, pages/sections, and applicability.
Add fixtures plus registry, ingestion, applicability, and Q&A tests. Run
targeted and complete tests. Report the source and coverage, then stop.

Fail closed: never promote a non-official source, invent an effective date,
replace a consolidated document with an amendment, or verify a claim whose
geographic scope is unresolved.
