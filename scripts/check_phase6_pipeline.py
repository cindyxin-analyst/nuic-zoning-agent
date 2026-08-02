from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

from src.agent.question_decomposition import (
    retrieve_question_bundle,
)
from src.agent.zoning_answer_prompt import (
    build_zoning_answer_prompt,
)
from src.document_resolver import (
    get_applicable_documents,
)
from src.zoning_pipeline import (
    resolve_property_zoning,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]

# 可以把你原本 scripts/query_case_b_zoning.py
# 裡面的 Case B 地址填在這裡。
#
# 如果不想寫死地址，也可以在執行腳本時使用：
#
# python -m scripts.check_phase6_pipeline ^
#     --address "你的 Case B 地址"
#
DEFAULT_ADDRESS = "127-129 Warner Ave, Jersey City, NJ"


def record_to_dict(record: Any) -> dict[str, Any]:
    """
    Convert a Pydantic model, dataclass, dictionary,
    or ordinary Python object into a dictionary.
    """
    if record is None:
        return {}

    if isinstance(record, dict):
        return dict(record)

    if hasattr(record, "model_dump"):
        return record.model_dump()

    if is_dataclass(record):
        return asdict(record)

    if hasattr(record, "dict"):
        return record.dict()

    if hasattr(record, "__dict__"):
        return {
            key: value
            for key, value in vars(record).items()
            if not key.startswith("_")
        }

    raise TypeError(
        "Unable to convert record to dictionary. "
        f"Received type: {type(record).__name__}"
    )


def get_first_value(
    data: dict[str, Any],
    candidate_keys: list[str],
) -> Any:
    """
    Return the first non-empty value found among
    several possible field names.
    """
    for key in candidate_keys:
        value = data.get(key)

        if value is not None and value != "":
            return value

    return None


def normalize_string_list(
    value: Any,
) -> list[str]:
    """
    Normalize overlay output into list[str].

    Supported inputs:
    - None
    - one string
    - list
    - tuple
    - set
    """
    if value is None:
        return []

    if isinstance(value, str):
        stripped = value.strip()

        if not stripped:
            return []

        return [stripped]

    if isinstance(value, (list, tuple, set)):
        return [
            str(item).strip()
            for item in value
            if item is not None
            and str(item).strip()
        ]

    return [str(value).strip()]


def normalize_zoning_result(
    zoning_data: dict[str, Any],
) -> dict[str, Any]:
    """
    Convert the Phase 4 ZoningRecord into the field names
    expected by the Phase 5 document resolver.

    This function supports several possible schema names so
    that the integration script does not depend on one exact
    ZoningRecord implementation.
    """
    redevelopment_plan = get_first_value(
        zoning_data,
        [
            "redevelopment_plan",
            "redevelopment_plan_name",
            "plan_name",
        ],
    )

    base_zone = get_first_value(
        zoning_data,
        [
            "base_zone",
            "zone_code",
            "zoning_code",
        ],
    )

    overlays_value = get_first_value(
        zoning_data,
        [
            "overlays",
            "overlay_zones",
            "overlay_names",
            "overlay",
        ],
    )

    zone_name = get_first_value(
        zoning_data,
        [
            "zone_name",
            "district_name",
            "subdistrict_name",
            "subdistrict",
            "redevelopment_zone",
        ],
    )

    return {
        "redevelopment_plan": redevelopment_plan,
        "base_zone": base_zone,
        "overlays": normalize_string_list(
            overlays_value
        ),
        "zone_name": zone_name,
    }


def validate_zoning_result(
    zoning_result: dict[str, Any],
    raw_zoning_data: dict[str, Any],
) -> None:
    """
    Confirm that Phase 4 returned enough information
    for the Phase 5 document resolver.
    """
    redevelopment_plan = zoning_result.get(
        "redevelopment_plan"
    )

    base_zone = zoning_result.get(
        "base_zone"
    )

    if not redevelopment_plan and not base_zone:
        available_fields = sorted(
            raw_zoning_data.keys()
        )

        raise ValueError(
            "Phase 4 did not return a redevelopment plan "
            "or base zone.\n"
            f"Available zoning fields: {available_fields}\n"
            "Inspect RAW ZONING RECORD and update "
            "normalize_zoning_result() if your schema uses "
            "different field names."
        )


def safe_directory_name(
    value: str,
) -> str:
    """
    Convert a case name into a filesystem-safe name.
    """
    normalized = re.sub(
        r"[^A-Za-z0-9_-]+",
        "_",
        value.strip(),
    )

    return normalized.strip("_") or "phase6_case"


def save_json(
    path: Path,
    data: Any,
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
            default=str,
        )


def save_text(
    path: Path,
    text: str,
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    path.write_text(
        text,
        encoding="utf-8",
    )


def print_json_section(
    title: str,
    data: Any,
) -> None:
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)
    print(
        json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )


def print_document_package_summary(
    document_package: dict[str, Any],
) -> None:
    primary_document = document_package[
        "primary_document"
    ]

    supplemental_documents = (
        document_package.get(
            "supplemental_documents",
            [],
        )
    )

    amendments = document_package.get(
        "amendments",
        [],
    )

    print()
    print("=" * 72)
    print("PHASE 5 DOCUMENT PACKAGE")
    print("=" * 72)

    print(
        "Primary document:",
        primary_document.get(
            "document_title"
        ),
    )

    print(
        "Primary document ID:",
        primary_document.get(
            "document_id"
        ),
    )

    print(
        "Supplemental documents:",
        len(supplemental_documents),
    )

    for document in supplemental_documents:
        print(
            "  -",
            document.get("document_id"),
            "|",
            document.get("document_title"),
        )

    print(
        "Amendments:",
        len(amendments),
    )

    for amendment in amendments:
        print(
            "  -",
            amendment.get("document_id"),
            "|",
            amendment.get("document_title"),
            "| legal status:",
            amendment.get("legal_status"),
        )


def print_retrieval_summary(
    evidence_bundle: dict[str, Any],
) -> None:
    print()
    print("=" * 72)
    print("PHASE 6 RETRIEVAL RESULTS")
    print("=" * 72)

    checks = evidence_bundle.get(
        "checks",
        [],
    )

    for check in checks:
        evidence = check.get(
            "evidence",
            [],
        )

        print()
        print(
            f"{check.get('key')}: "
            f"{len(evidence)} evidence chunks"
        )

        for result in evidence[:2]:
            page_start = result.get(
                "page_start",
                result.get("page"),
            )

            page_end = result.get(
                "page_end",
                result.get("page"),
            )

            print(
    "  -",
    result.get("document"),
    "|",
    result.get("section"),
    "| pages",
    f"{page_start}-{page_end}",
    "| role:",
    result.get("source_role"),
    "| scope:",
    result.get("zone_scope"),
)

    warnings = evidence_bundle.get(
        "warnings",
        [],
    )

    if warnings:
        print()
        print("Retrieval warnings:")

        for warning in warnings:
            print(
                "  -",
                warning.get(
                    "message",
                    warning,
                ),
            )


def run_pipeline(
    address: str,
    case_name: str,
    user_question: str,
) -> None:
    """
    Integration check for:

    Real address
        -> Phase 1-4 property and zoning resolution
        -> Phase 5 document resolution
        -> Phase 6 question decomposition and retrieval
        -> LLM prompt generation
    """
    output_dir = (
        PROJECT_ROOT
        / "evidence"
        / safe_directory_name(case_name)
        / "phase6"
    )

    print("=" * 72)
    print("PHASE 4-6 INTEGRATION CHECK")
    print("=" * 72)
    print("Address:", address)
    print("Case name:", case_name)
    print("Question:", user_question)

    # ---------------------------------------------------------
    # Phase 1-4:
    # Resolve the real property and zoning records.
    # ---------------------------------------------------------
    property_record, zoning_record = (
        resolve_property_zoning(address)
    )

    property_data = record_to_dict(
        property_record
    )

    zoning_data = record_to_dict(
        zoning_record
    )

    print_json_section(
        "PROPERTY RECORD",
        property_data,
    )

    print_json_section(
        "RAW ZONING RECORD",
        zoning_data,
    )

    # ---------------------------------------------------------
    # Normalize the Phase 4 output into the input expected
    # by the Phase 5 document resolver.
    # ---------------------------------------------------------
    zoning_result = normalize_zoning_result(
        zoning_data
    )

    validate_zoning_result(
        zoning_result=zoning_result,
        raw_zoning_data=zoning_data,
    )

    print_json_section(
        "NORMALIZED PHASE 4 ZONING RESULT",
        zoning_result,
    )

    # ---------------------------------------------------------
    # Phase 5:
    # Resolve the official regulation package.
    # ---------------------------------------------------------
    document_package = (
        get_applicable_documents(
            redevelopment_plan=(
                zoning_result.get(
                    "redevelopment_plan"
                )
            ),
            base_zone=zoning_result.get(
                "base_zone"
            ),
            overlays=zoning_result.get(
                "overlays",
                [],
            ),
        )
    )

    print_document_package_summary(
        document_package
    )

    # ---------------------------------------------------------
    # Phase 6:
    # Decompose the user question and retrieve evidence
    # from the indexed zoning documents.
    # ---------------------------------------------------------
    evidence_bundle = (
        retrieve_question_bundle(
            user_question=user_question,
            document_package=(
                document_package
            ),
            zone_name=zoning_result.get(
                "zone_name"
            ),
        )
    )

    print_retrieval_summary(
        evidence_bundle
    )

    # ---------------------------------------------------------
    # Build the prompt that will later be sent to the LLM.
    # This script does not call the model yet.
    # ---------------------------------------------------------
    prompt = build_zoning_answer_prompt(
        zoning_result=zoning_result,
        evidence_bundle=evidence_bundle,
    )

    # ---------------------------------------------------------
    # Save intermediate results for manual review.
    # ---------------------------------------------------------
    save_json(
        output_dir
        / "property_record.json",
        property_data,
    )

    save_json(
        output_dir
        / "raw_zoning_record.json",
        zoning_data,
    )

    save_json(
        output_dir
        / "normalized_zoning_result.json",
        zoning_result,
    )

    save_json(
        output_dir
        / "document_package.json",
        document_package,
    )

    save_json(
        output_dir
        / "evidence_bundle.json",
        evidence_bundle,
    )

    save_text(
        output_dir
        / "zoning_answer_prompt.txt",
        prompt,
    )

    print()
    print("=" * 72)
    print("PHASE 4-6 INTEGRATION COMPLETE")
    print("=" * 72)

    print(
        "Property record:",
        output_dir
        / "property_record.json",
    )

    print(
        "Raw zoning record:",
        output_dir
        / "raw_zoning_record.json",
    )

    print(
        "Normalized zoning result:",
        output_dir
        / "normalized_zoning_result.json",
    )

    print(
        "Document package:",
        output_dir
        / "document_package.json",
    )

    print(
        "Evidence bundle:",
        output_dir
        / "evidence_bundle.json",
    )

    print(
        "LLM prompt:",
        output_dir
        / "zoning_answer_prompt.txt",
    )

    print()
    print("Prompt preview:")
    print("-" * 72)
    print(prompt[:2000])

    if len(prompt) > 2000:
        print()
        print(
            "... prompt truncated in the terminal. "
            "Open zoning_answer_prompt.txt to inspect "
            "the complete prompt."
        )


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the Phase 4-6 zoning integration "
            "pipeline for a real address."
        )
    )

    parser.add_argument(
        "--address",
        default=DEFAULT_ADDRESS,
        help=(
            "Jersey City property address. "
            "You may also set DEFAULT_ADDRESS "
            "inside this script."
        ),
    )

    parser.add_argument(
        "--case-name",
        default="case_B",
        help=(
            "Name used for the evidence output directory. "
            "Default: case_B"
        ),
    )

    parser.add_argument(
        "--question",
        default="What can I build?",
        help=(
            "User zoning question. "
            "Default: What can I build?"
        ),
    )

    return parser.parse_args()


def main() -> None:
    args = parse_arguments()

    address = args.address.strip()

    if not address:
        raise ValueError(
            "No address was provided.\n\n"
            "Either set DEFAULT_ADDRESS near the top of "
            "scripts/check_phase6_pipeline.py, or run:\n\n"
            "python -m scripts.check_phase6_pipeline "
            '--address "YOUR CASE B ADDRESS"'
        )

    run_pipeline(
        address=address,
        case_name=args.case_name,
        user_question=args.question,
    )


if __name__ == "__main__":
    main()