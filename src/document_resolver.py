from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import re
import sqlite3
from typing import Any, Iterable

from src.schemas.documents import (
    ApplicableDocument,
    ApplicableDocumentResolution,
    BaseZoningDocumentContext,
    DocumentType,
    RedevelopmentPlanDocumentContext,
)
from src.schemas.property import PropertyRecord, ZoningRecord
from src.schemas.regulatory_currency import RegulatoryCurrencyRecord


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY_PATH = PROJECT_ROOT / "data" / "zoning_registry.json"

REQUIRED_DOCUMENT_FIELDS = {
    "document_title",
    "document_type",
    "source_type",
    "document_url",
    "status",
    "legal_status",
    "last_verified",
    "amendment_ids",
}


class RegistryError(Exception):
    """Base exception for zoning registry errors."""


class RegistryValidationError(RegistryError):
    """Raised when the registry structure is invalid."""


class RegistryLookupError(RegistryError):
    """Raised when a zoning value cannot be found in the registry."""


class ApplicableDocumentResolutionError(RegistryLookupError):
    """Base error for deterministic applicable-document resolution."""


class IncompleteZoningContextError(ApplicableDocumentResolutionError):
    """Raised when no regulatory context can identify a document."""


class UnknownRedevelopmentPlanError(ApplicableDocumentResolutionError):
    """Raised when an asserted redevelopment plan has no registry binding."""


def normalize_lookup_key(value: str | None) -> str | None:
    """Normalize zoning names before registry lookup."""
    if value is None:
        return None

    normalized = value.strip().casefold()
    normalized = normalized.replace("â€“", "-").replace("â€”", "-")
    return re.sub(r"\s+", " ", normalized)


def load_registry(
    registry_path: str | Path | None = None,
) -> dict[str, Any]:
    """Load and validate zoning_registry.json."""
    if registry_path is not None:
        path = Path(registry_path)
    else:
        from src.runtime_environment import runtime_project_root
        path = runtime_project_root() / "data" / "zoning_registry.json"

    if not path.exists():
        raise RegistryError(f"Registry file does not exist: {path}")

    try:
        with path.open("r", encoding="utf-8") as file:
            registry = json.load(file)
    except json.JSONDecodeError as exc:
        raise RegistryValidationError(
            f"Registry contains invalid JSON: {exc}"
        ) from exc

    validate_registry(registry)
    return registry


def validate_document_source(
    document_id: str,
    document: dict[str, Any],
) -> None:
    """Confirm that a PDF document has a usable ingestion source."""
    download_url = document.get("download_url")
    dataset_id = document.get("portal_dataset_id")
    local_path_value = document.get("local_path")
    local_file_exists = False

    if local_path_value:
        local_path = Path(local_path_value)
        if not local_path.is_absolute():
            local_path = PROJECT_ROOT / local_path
        local_file_exists = local_path.exists() and local_path.is_file()

    if document.get("ingestion_type", "pdf") != "pdf":
        return

    if document.get("activation_mode") == "provisional_supplemental" and document.get("automated_test_status") == "passed":
        return

    # Managed non-production records must remain persistable so processing
    # failures can be reviewed and corrected without weakening Active sources.
    if document.get("activation_status") and document.get("activation_status") != "Active":
        return

    if not any([download_url, dataset_id, local_file_exists]):
        raise RegistryValidationError(
            f"Document '{document_id}' has no usable PDF source. Provide "
            "download_url, portal_dataset_id, or an existing local file."
        )


def validate_registry(registry: dict[str, Any]) -> None:
    """Validate registry structure and cross-references."""
    required_top_level = {
        "registry_metadata",
        "documents",
        "bindings",
        "aliases",
    }
    missing_top_level = required_top_level - registry.keys()

    if missing_top_level:
        raise RegistryValidationError(
            f"Missing top-level registry keys: {sorted(missing_top_level)}"
        )

    documents = registry["documents"]
    if not isinstance(documents, dict) or not documents:
        raise RegistryValidationError(
            "'documents' must be a non-empty object."
        )

    for document_id, document in documents.items():
        missing_fields = REQUIRED_DOCUMENT_FIELDS - document.keys()
        if missing_fields:
            raise RegistryValidationError(
                f"Document '{document_id}' is missing fields: "
                f"{sorted(missing_fields)}"
            )

        if document["source_type"] not in {"official", "supplemental"}:
            raise RegistryValidationError(
                f"Document '{document_id}' has an unsupported source type."
            )

        validate_document_source(document_id=document_id, document=document)
        currency = document.get("currency")
        if currency is not None:
            try:
                RegulatoryCurrencyRecord.model_validate(currency)
            except ValueError as exc:
                raise RegistryValidationError(
                    f"Document '{document_id}' has invalid currency metadata: {exc}"
                ) from exc
        classification = document.get("classification")
        if classification and classification.get("classification") == "consolidated":
            if not classification.get("source_locators") or not classification.get("basis"):
                raise RegistryValidationError(
                    f"Consolidated document '{document_id}' lacks classification evidence."
                )

        if document.get("document_type") == "redevelopment_plan_amendment":
            relationship = document.get("amendment_relationship_status")
            parent = document.get("amends_document_id") or document.get("parent_document_id")
            if not parent and relationship != "unresolved":
                raise RegistryValidationError(
                    f"Amendment '{document_id}' requires amends_document_id or an unresolved relationship."
                )
            if parent and parent not in documents:
                raise RegistryValidationError(
                    f"Amendment '{document_id}' references unknown parent '{parent}'."
                )

        for amendment_id in document.get("amendment_ids", []):
            if amendment_id not in documents:
                raise RegistryValidationError(
                    f"Document '{document_id}' references unknown "
                    f"amendment '{amendment_id}'."
                )

    bindings = registry["bindings"]
    for binding_type in (
        "redevelopment_plans",
        "base_zones",
        "overlays",
        "historic_districts",
        "official_maps",
    ):
        binding_group = bindings.get(binding_type)
        if not isinstance(binding_group, dict):
            raise RegistryValidationError(
                f"bindings.{binding_type} must be an object."
            )

        for zoning_name, binding in binding_group.items():
            referenced_ids = [
                binding.get("primary_document_id"),
                *binding.get("supplemental_document_ids", []),
                *binding.get("amendment_ids", []),
            ]
            for document_id in referenced_ids:
                if document_id and document_id not in documents:
                    raise RegistryValidationError(
                        f"Binding '{binding_type}.{zoning_name}' references "
                        f"unknown document '{document_id}'."
                    )


def get_binding(
    registry: dict[str, Any],
    binding_type: str,
    zoning_value: str,
) -> dict[str, Any]:
    """Resolve aliases and return a registry binding."""
    normalized_value = normalize_lookup_key(zoning_value)
    aliases = registry["aliases"].get(binding_type, {})
    canonical_value = aliases.get(normalized_value, normalized_value)
    bindings = registry["bindings"].get(binding_type, {})
    binding = bindings.get(canonical_value)

    if binding is None:
        raise RegistryLookupError(
            f"No registry binding found for {binding_type}='{zoning_value}'. "
            f"Normalized value: '{canonical_value}'."
        )

    return binding


def _get_optional_binding(
    registry: dict[str, Any], binding_type: str, value: str
) -> tuple[str, dict[str, Any]] | None:
    normalized = normalize_lookup_key(value)
    aliases = registry["aliases"].get(binding_type, {})
    canonical = aliases.get(normalized, normalized)
    binding = registry["bindings"].get(binding_type, {}).get(canonical)
    return (canonical, binding) if binding is not None else None


def _document_type(value: str, role: str) -> DocumentType:
    if value in {"land_development_ordinance", "base_zoning_ordinance"} and role != "overlay":
        return DocumentType.BASE_ZONING_ORDINANCE
    if value == "official_map":
        return DocumentType.OFFICIAL_MAP
    if role == "overlay":
        return DocumentType.OVERLAY_REGULATION
    if role == "historic":
        return DocumentType.HISTORIC_DISTRICT_REGULATION
    if role == "map":
        return DocumentType.OFFICIAL_MAP
    if value == "redevelopment_plan_amendment":
        return DocumentType.REDEVELOPMENT_PLAN_AMENDMENT
    return DocumentType.REDEVELOPMENT_PLAN


def _text_retrieval_available(document: dict[str, Any]) -> bool:
    if document.get("ingestion_status") != "ready":
        return False
    local_path = document.get("local_path")
    if not local_path:
        return False
    path = Path(local_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.exists():
        return False
    document_id = document.get("document_id")
    if not document_id:
        return True
    extracted = PROJECT_ROOT / "storage" / "extracted" / f"{document_id}.json"
    chunks = PROJECT_ROOT / "storage" / "chunks" / f"{document_id}.jsonl"
    if not extracted.exists() or not chunks.exists():
        return False
    from src.runtime_context import get_runtime_context
    from src.zoning_retrieval import DEFAULT_INDEX_PATH

    active_index = get_runtime_context().active_index_path
    candidates = [Path(active_index)] if active_index else []
    if DEFAULT_INDEX_PATH not in candidates:
        candidates.append(DEFAULT_INDEX_PATH)
    for index in candidates:
        if not index.is_file():
            continue
        connection: sqlite3.Connection | None = None
        try:
            connection = sqlite3.connect(f"file:{index.as_posix()}?mode=ro", uri=True)
            count = connection.execute(
                "SELECT COUNT(*) FROM zoning_chunks WHERE document_id = ?",
                (document_id,),
            ).fetchone()[0]
            if count > 0:
                return True
        except sqlite3.Error:
            continue
        finally:
            if connection is not None:
                connection.close()
    return False


def _candidate(
    registry: dict[str, Any],
    document_id: str,
    *,
    role: str,
    reason: str,
    rank: int,
    applicable_sections: list[str] | None = None,
) -> tuple[int, ApplicableDocument]:
    record = _materialize_document(registry, document_id)
    return rank, ApplicableDocument(
        document_id=document_id,
        document_type=_document_type(str(record["document_type"]), role),
        title=str(record["document_title"]),
        applicability=reason,
        priority=1,
        source_role=("primary" if rank == 10 else role),
        text_retrieval_available=_text_retrieval_available(record),
        source_url=record.get("download_url") or record.get("document_url") or record.get("structured_source_url"),
        source_format=record.get("ingestion_type"),
        local_path=record.get("local_path"),
        applicable_sections=list(applicable_sections or []),
        status=record.get("status"),
        legal_status=record.get("legal_status"),
        amends_document_id=(record.get("amends_document_id") or record.get("parent_document_id")),
        amendment_relationship_status=record.get("amendment_relationship_status"),
        affected_sections=list(record.get("affected_sections") or []),
        affected_zones=list(record.get("affected_zones") or []),
        currency=dict(record.get("currency") or {}),
        classification=dict(record.get("classification") or {}),
    )


def _finalize_candidates(
    candidates: list[tuple[int, ApplicableDocument]],
) -> list[ApplicableDocument]:
    ordered = sorted(candidates, key=lambda item: (item[0], item[1].document_id))
    deduplicated: dict[str, ApplicableDocument] = {}
    reasons: dict[str, list[str]] = {}
    for _, document in ordered:
        reasons.setdefault(document.document_id, [])
        if document.applicability not in reasons[document.document_id]:
            reasons[document.document_id].append(document.applicability)
        if document.document_id not in deduplicated:
            deduplicated[document.document_id] = document
    return [
        document.model_copy(
            update={
                "priority": priority,
                "applicability": " | ".join(reasons[document.document_id]),
            }
        )
        for priority, document in enumerate(deduplicated.values(), start=1)
    ]


def resolve_applicable_documents(
    *,
    property_record: PropertyRecord,
    zoning_record: ZoningRecord,
    registry: dict[str, Any] | None = None,
) -> ApplicableDocumentResolution:
    """Resolve all applicable documents from structured zoning context only."""
    registry = deepcopy(registry) if registry is not None else load_registry()
    validate_registry(registry)
    plan = zoning_record.redevelopment_plan
    base_zone = zoning_record.base_zone
    overlays = sorted(dict.fromkeys(zoning_record.overlay_zones), key=str.casefold)
    historic = zoning_record.historic_district
    candidates: list[tuple[int, ApplicableDocument]] = []
    unresolved: list[str] = []
    canonical_plan: str | None = None
    canonical_subdistrict = zoning_record.subdistrict

    if plan:
        resolved_plan = _get_optional_binding(registry, "redevelopment_plans", plan)
        if resolved_plan is None:
            raise UnknownRedevelopmentPlanError(
                f"Unresolved redevelopment plan identity: {plan!r}."
            )
        canonical_plan, binding = resolved_plan
        sub_aliases = binding.get("subdistrict_aliases", {})
        if canonical_subdistrict:
            normalized_subdistrict = normalize_lookup_key(canonical_subdistrict)
            canonical_subdistrict = sub_aliases.get(normalized_subdistrict, canonical_subdistrict)
        reason = f"Primary governing redevelopment plan for {canonical_plan.title()}"
        if canonical_subdistrict:
            reason += f", {canonical_subdistrict}"
        candidates.append(_candidate(
            registry, binding["primary_document_id"], role="redevelopment",
            reason=reason, rank=10,
            applicable_sections=binding.get("applicable_sections", []),
        ))
        for document_id in binding.get("amendment_ids", []):
            amendment = registry["documents"][document_id]
            parent = amendment.get("amends_document_id") or amendment.get("parent_document_id")
            if parent != binding["primary_document_id"] or amendment.get("amendment_relationship_status") != "verified":
                unresolved.append(f"amendment_relationship:{document_id}")
            candidates.append(_candidate(
                registry, document_id, role="amendment",
                reason=f"Registered amendment associated with {canonical_plan.title()}", rank=15,
            ))
        for document_id in binding.get("supplemental_document_ids", []):
            candidates.append(_candidate(
                registry, document_id, role="supplemental",
                reason=f"Supplemental general provisions for {canonical_plan.title()}; does not replace the redevelopment plan",
                rank=20,
            ))
    elif base_zone:
        resolved_base = _get_optional_binding(registry, "base_zones", base_zone)
        binding = (
            resolved_base[1]
            if resolved_base is not None
            else registry["bindings"].get("base_zones", {}).get("*")
        )
        if binding is None:
            raise ApplicableDocumentResolutionError(
                f"No base-zoning document binding for {base_zone!r}."
            )
        candidates.append(_candidate(
            registry, binding["primary_document_id"], role="base",
            reason=f"Base zoning rules for {base_zone} district", rank=10,
            applicable_sections=binding.get("applicable_sections", []),
        ))
    elif not overlays and not historic:
        raise IncompleteZoningContextError(
            "No base zone, redevelopment plan, overlay, or historic district was provided."
        )

    for overlay in overlays:
        resolved = _get_optional_binding(registry, "overlays", overlay)
        if resolved is None:
            unresolved.append(f"overlay:{overlay}")
            continue
        _, binding = resolved
        candidates.append(_candidate(
            registry, binding["primary_document_id"], role="overlay",
            reason=f"Additional rules applicable within the {overlay} overlay", rank=30,
            applicable_sections=binding.get("applicable_sections", []),
        ))

    if historic:
        resolved = _get_optional_binding(registry, "historic_districts", historic)
        if resolved is None:
            unresolved.append(f"historic_district:{historic}")
        else:
            _, binding = resolved
            candidates.append(_candidate(
                registry, binding["primary_document_id"], role="historic",
                reason=f"Additional historic preservation rules applicable within the {historic}", rank=40,
                applicable_sections=binding.get("applicable_sections", []),
            ))

    map_binding = registry["bindings"].get("official_maps", {}).get("zoning")
    if map_binding:
        candidates.append(_candidate(
            registry, map_binding["primary_document_id"], role="map",
            reason="Zoning district identification", rank=50,
        ))
    documents = _finalize_candidates(candidates)
    if not documents:
        raise ApplicableDocumentResolutionError(
            "The zoning context did not resolve to any registered document."
        )
    return ApplicableDocumentResolution(
        address=property_record.normalized_address,
        base_zoning=BaseZoningDocumentContext(zone=base_zone) if base_zone else None,
        redevelopment_plan=(
            RedevelopmentPlanDocumentContext(
                name=canonical_plan or plan, internal_zone=canonical_subdistrict
            ) if plan else None
        ),
        historic_district=historic,
        overlays=overlays,
        applicable_documents=documents,
        unresolved_contexts=unresolved,
        unavailable_for_text_retrieval=[
            item.document_id for item in documents if not item.text_retrieval_available
        ],
    )


def _deduplicate(values: Iterable[str]) -> list[str]:
    """Remove duplicates while preserving order."""
    return list(dict.fromkeys(values))


def _materialize_document(
    registry: dict[str, Any],
    document_id: str,
) -> dict[str, Any]:
    """Return a document record with its document_id included."""
    documents = registry["documents"]

    if document_id not in documents:
        raise RegistryLookupError(
            f"Unknown document_id: '{document_id}'."
        )

    document = deepcopy(documents[document_id])
    document["document_id"] = document_id
    if "activation_status" in document:
        from src.source_manager.eligibility import production_eligible

        if not production_eligible(document, registry):
            raise RegistryLookupError(
                f"Document '{document_id}' is not eligible for production retrieval."
            )
    return document


def get_applicable_documents(
    redevelopment_plan: str | None,
    base_zone: str | None,
    overlays: list[str] | None,
) -> dict[str, Any]:
    """
    Resolve a zoning result into its applicable regulation package.

    Precedence:
    1. Redevelopment plan, when present.
    2. Base zoning document, when no redevelopment plan exists.
    3. Explicit supplemental documents from the registry.
    4. Overlay documents.
    5. Registered amendments.
    """
    registry = load_registry()
    overlays = overlays or []

    if redevelopment_plan:
        primary_binding = get_binding(
            registry,
            "redevelopment_plans",
            redevelopment_plan,
        )
    elif base_zone:
        primary_binding = get_binding(
            registry,
            "base_zones",
            base_zone,
        )
    else:
        raise RegistryLookupError(
            "Cannot resolve documents because both "
            "redevelopment_plan and base_zone are missing."
        )

    primary_document_id = primary_binding["primary_document_id"]

    supplemental_ids = list(
        primary_binding.get("supplemental_document_ids", [])
    )

    amendment_ids = list(
        primary_binding.get("amendment_ids", [])
    )

    for overlay in overlays:
        overlay_binding = get_binding(
            registry,
            "overlays",
            overlay,
        )

        overlay_primary_id = overlay_binding.get(
            "primary_document_id"
        )

        if overlay_primary_id:
            supplemental_ids.append(overlay_primary_id)

        supplemental_ids.extend(
            overlay_binding.get("supplemental_document_ids", [])
        )

        amendment_ids.extend(
            overlay_binding.get("amendment_ids", [])
        )

    supplemental_ids = _deduplicate(
        document_id
        for document_id in supplemental_ids
        if document_id != primary_document_id
    )

    amendment_ids = _deduplicate(amendment_ids)

    primary_document = _materialize_document(
        registry,
        primary_document_id,
    )

    primary_document["applicable_sections"] = deepcopy(
        primary_binding.get("applicable_sections", [])
    )

    primary_document["precedence_note"] = (
        primary_binding.get("precedence_note")
    )

    supplemental_documents = [
        _materialize_document(registry, document_id)
        for document_id in supplemental_ids
    ]

    amendments = [
        _materialize_document(registry, document_id)
        for document_id in amendment_ids
    ]

    return {
        "primary_document": primary_document,
        "supplemental_documents": supplemental_documents,
        "amendments": amendments,
    }

def resolve_documents_for_zoning_result(
    zoning_result: dict[str, Any],
) -> dict[str, Any]:
    """
    Convert a Phase 4 zoning result into a Phase 5 document package.

    Expected Phase 4 fields:
        redevelopment_plan
        base_zone
        overlays
        zone_name

    Returns:
        A document package containing:
        - zoning_context
        - primary_document
        - supplemental_documents
        - amendments
    """
    if not isinstance(zoning_result, dict):
        raise TypeError(
            "zoning_result must be a dictionary."
        )

    redevelopment_plan = zoning_result.get(
        "redevelopment_plan"
    )

    base_zone = zoning_result.get("base_zone")

    zone_name = zoning_result.get("zone_name")

    overlays = zoning_result.get("overlays", [])

    # Normalize overlays.
    if overlays is None:
        overlays = []

    if isinstance(overlays, str):
        overlays = [overlays]

    if not isinstance(overlays, list):
        raise TypeError(
            "zoning_result['overlays'] must be a list, "
            "a string, or None."
        )

    document_package = get_applicable_documents(
        redevelopment_plan=redevelopment_plan,
        base_zone=base_zone,
        overlays=overlays,
    )

    zoning_context = {
        "redevelopment_plan": redevelopment_plan,
        "base_zone": base_zone,
        "overlays": overlays,
        "zone_name": zone_name,
    }

    return {
        "zoning_context": zoning_context,
        **document_package,
    }
