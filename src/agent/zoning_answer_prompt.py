from __future__ import annotations

import json
from typing import Any


def build_zoning_answer_prompt(
    zoning_result: dict[str, Any],
    evidence_bundle: dict[str, Any],
) -> str:
    evidence_json = json.dumps(
        evidence_bundle,
        ensure_ascii=False,
        indent=2,
    )

    zoning_json = json.dumps(
        zoning_result,
        ensure_ascii=False,
        indent=2,
    )

    return f"""
You are a zoning regulation evidence analyst.

Analyze the property using only the provided zoning result
and retrieved regulatory evidence.

Rules:

1. Do not use outside knowledge.
2. Do not infer that a use or development standard is allowed
   merely because the documents are silent.
3. Treat an adopted controlling amendment as higher priority
   than the parent plan where the amendment explicitly changes
   a provision.
4. Treat the primary redevelopment plan as controlling.
5. Use supplemental documents only where the primary plan
   incorporates them or is silent.
6. Do not combine standards belonging to different zones.
7. Every factual or numerical conclusion must include:
   - document title
   - section
   - page number
8. If evidence is missing, state "Not found in retrieved evidence."
9. If sources conflict, describe the conflict instead of silently
   choosing one.
10. Distinguish:
    - explicitly permitted
    - conditional
    - prohibited
    - not found
11. Do not present the result as final legal approval.

Return JSON in this structure:

{{
  "permitted_uses": {{
    "finding": "",
    "status": "found | not_found | conflict",
    "citations": [],
    "uncertainty": ""
  }},
  "maximum_height": {{}},
  "maximum_stories": {{}},
  "building_coverage": {{}},
  "setbacks": {{}},
  "parking": {{}},
  "lot_size_thresholds": {{}},
  "frontage": {{}},
  "affordable_housing": {{}},
  "bonuses_exceptions": {{}},
  "overall_warnings": []
}}

ZONING RESULT:

{zoning_json}

RETRIEVED EVIDENCE:

{evidence_json}
""".strip()