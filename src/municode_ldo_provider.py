from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from src.document_resolver import load_registry
from src.schemas.municode import LdoDistrictBundle, MunicodeSection


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DISTRICTS_PATH = PROJECT_ROOT / "data" / "base_zoning_districts.json"
CHUNKS_PATH = PROJECT_ROOT / "storage" / "chunks" / "jersey_city_ldo.jsonl"


class MunicodeLdoProvider:
    """Read the versioned official Municode structured-content derivative."""

    def __init__(self, *, refresh_policy: str | None = None) -> None:
        self.refresh_policy = refresh_policy or (
            "Refresh from the Municode structured content API when code-version, "
            "ETag, Last-Modified, or content checksum changes."
        )

    def get_district_bundle(self, district: str) -> LdoDistrictBundle:
        definitions = json.loads(DISTRICTS_PATH.read_text(encoding="utf-8"))
        canonical = district.strip().upper().replace(" ", "")
        canonical = next(
            (
                code
                for code, record in definitions["districts"].items()
                if canonical
                in {
                    code.upper().replace(" ", ""),
                    *(alias.upper().replace(" ", "") for alias in record.get("aliases", [])),
                }
            ),
            None,
        )
        if canonical is None:
            raise ValueError(f"No registered Chapter 345 district matches {district!r}.")
        definition = definitions["districts"][canonical]
        rows = [
            json.loads(line)
            for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        by_section: dict[str, list[dict]] = {}
        for row in rows:
            if row.get("section_id"):
                by_section.setdefault(str(row["section_id"]), []).append(row)
        section_ids = definition["ordinance_section_ids"]
        controlling_rows = [
            row
            for item in section_ids
            for row in by_section.get(item, [])
        ]
        if not controlling_rows:
            raise RuntimeError(f"The current Municode derivative has no {canonical} section.")
        reference_ids: list[str] = []
        for row in controlling_rows:
            for reference in re.findall(r"§?\s*345-\d+(?:\.\d+)?", row["text"]):
                number = re.sub(r"[^0-9.-]", "", reference)
                match = next(
                    (
                        candidate["section_id"]
                        for candidate in rows
                        if str(candidate.get("section_number") or "").startswith(number.replace("345-", "345-"))
                    ),
                    None,
                )
                if match and match not in section_ids and match not in reference_ids:
                    reference_ids.append(match)
        entry = load_registry()["documents"]["jersey_city_ldo"]
        currency = entry.get("currency") or {}
        retrieved_at = datetime.fromisoformat(
            str(currency.get("source_retrieved_at") or datetime.now(timezone.utc).isoformat()).replace("Z", "+00:00")
        )
        code_version = currency.get("codified_through") or entry.get("version_label")

        def convert(group: list[dict]) -> MunicodeSection:
            row = group[0]
            text = "\n\n".join(str(item["text"]) for item in group)
            return MunicodeSection(
                node_id=str(row.get("source_anchor") or row["section_id"]),
                chapter="Chapter 345",
                article=(row.get("section_path") or [None])[0],
                section_identifier=row["section_id"],
                heading=str(row.get("section") or row["section_id"]),
                subsection_path=list(row.get("section_path") or []),
                full_text=text,
                official_url=str(row.get("source_page_url")),
                official_locator=", ".join(
                    value
                    for value in (
                        "Chapter 345",
                        str(row.get("section") or row["section_id"]),
                    )
                    if value
                ),
                retrieved_at=retrieved_at,
                code_version=code_version,
                amendment_history=[
                    line.strip()
                    for line in text.splitlines()
                    if "history" in line.casefold() or "ord." in line.casefold()
                ],
                cross_references=list(dict.fromkeys(re.findall(r"§?\s*345-\d+(?:\.\d+)?", text))),
            )

        controlling = [
            convert(by_section[item]) for item in section_ids if item in by_section
        ]
        references = [convert(by_section[item]) for item in reference_ids if item in by_section]
        checksum = sha256(
            "\n".join(section.full_text for section in [*controlling, *references]).encode("utf-8")
        ).hexdigest()
        return LdoDistrictBundle(
            district=canonical,
            district_name=definition["official_name"],
            controlling_sections=controlling,
            cross_referenced_sections=references,
            code_version=code_version,
            checksum=checksum,
            retrieved_at=retrieved_at,
            refresh_policy=self.refresh_policy,
        )
