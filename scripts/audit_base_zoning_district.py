from __future__ import annotations

import sys

from src.base_zoning_pipeline import canonicalize_base_zone, load_base_zoning_districts
from src.retrieval_scope import resolve_retrieval_scope


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.audit_base_zoning_district ZONE")
    districts = load_base_zoning_districts()
    code = canonicalize_base_zone(sys.argv[1], districts)
    district = districts[code]
    print("canonical code:", code)
    print("official name:", district.official_name)
    print("gis values:", ",".join(district.gis_values))
    print("ordinance sections:", ",".join(district.ordinance_section_ids))
    print("production status:", district.production_status.value)
    for topic in ["principal_permitted_uses", "building_height", "parking", "accessory_structures", "procedures"]:
        scope = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name=code, question_category=topic)
        print(f"{topic}:", ",".join(scope.allowed_section_ids), "fallback=", scope.scope_fallback_used)


if __name__ == "__main__":
    main()
