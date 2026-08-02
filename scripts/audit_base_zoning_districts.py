from __future__ import annotations

from src.base_zoning_pipeline import load_base_zoning_districts
from src.retrieval_scope import resolve_retrieval_scope


def main() -> None:
    print("District | Official name | GIS aliases | District section | Uses | Bulk | Parking | Ready")
    for code, district in sorted(load_base_zoning_districts().items()):
        uses = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name=code, question_category="principal_permitted_uses")
        bulk = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name=code, question_category="building_height")
        parking = resolve_retrieval_scope(document_id="jersey_city_ldo", context_name=code, question_category="parking")
        print(
            f"{code} | {district.official_name} | {','.join(district.gis_values)} | "
            f"{','.join(district.ordinance_section_ids)} | "
            f"{not uses.scope_fallback_used} | {not bulk.scope_fallback_used} | "
            f"{not parking.scope_fallback_used} | {district.production_status.value}"
        )


if __name__ == "__main__":
    main()
