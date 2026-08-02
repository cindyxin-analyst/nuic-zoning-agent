from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any
import pymupdf

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.evidence_retrieval import Topic
from src.registry_paths import resolve_registered_path


class OfficialDocumentFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixture_id: str
    document_id: str
    document_version: str
    official_source_url: str
    local_filename: str
    expected_checksum: str | None = None
    source_type: str
    redistribution_status: str = "not_committed"
    human_review_status: str = "pending"
    required_pages: list[int] = Field(default_factory=list)
    byte_size: int | None = None
    registered_page_count: int | None = None
    registered_at: str | None = None
    relative_path: str | None = None
    fixture_status: str | None = None
    registration_history: list[dict[str, str | None]] = Field(default_factory=list)


class GoldAnnotation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    annotation_id: str
    document_id: str
    document_version: str
    zone_id: str
    subdistrict_id: str | None = None
    pdf_page_index: int = Field(ge=0)
    pdf_page_number: int = Field(ge=1)
    printed_page_label: str | None = None
    section_identifier: str
    table_title: str | None = None
    table_row: int | None = None
    table_column: int | None = None
    topic: Topic
    value: Any
    unit: str | None = None
    conditions: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    expected_excerpt: str
    authority_status: str
    human_reviewed: bool = False

    @model_validator(mode="after")
    def page_number_is_unambiguous(self) -> "GoldAnnotation":
        if self.pdf_page_number != self.pdf_page_index + 1:
            raise ValueError("pdf_page_number must equal pdf_page_index + 1")
        return self


class OfficialFixtureManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = "official-fixture-manifest-v1"
    documents: list[OfficialDocumentFixture]


class OfficialFixtureLoader:
    def __init__(self, fixture_root: str | Path) -> None:
        self.root = Path(fixture_root)
        self.manifest = OfficialFixtureManifest.model_validate_json(
            (self.root / "manifest.json").read_text(encoding="utf-8")
        )

    def fixture(self, fixture_id: str) -> OfficialDocumentFixture:
        return next(item for item in self.manifest.documents if item.fixture_id == fixture_id)

    def local_path(self, fixture_id: str) -> Path:
        item = self.fixture(fixture_id)
        path = (self.root / item.local_filename).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("Fixture path escapes fixture root.")
        return path

    def registered_path(self, fixture_id: str, project_root: str | Path) -> Path:
        item = self.fixture(fixture_id)
        if not item.relative_path:
            return self.local_path(fixture_id)
        return resolve_registered_path(item.relative_path, project_root)

    def availability_reason(self, fixture_id: str) -> str | None:
        item = self.fixture(fixture_id)
        path = self.local_path(fixture_id)
        if not path.is_file():
            return (
                f"Official fixture {item.document_id} is missing: place the reviewed "
                f"document at {path}."
            )
        if item.expected_checksum:
            actual = sha256(path.read_bytes()).hexdigest()
            if actual != item.expected_checksum:
                return f"Official fixture checksum mismatch for {item.document_id}."
        return None

    def validate_fixture(self, fixture_id: str) -> dict[str, Any]:
        item = self.fixture(fixture_id)
        path = self.local_path(fixture_id)
        reason = self.availability_reason(fixture_id)
        if reason:
            raise ValueError(reason)
        data = path.read_bytes()
        if not data.startswith(b"%PDF-"):
            raise ValueError(f"Official fixture is not a PDF: {item.document_id}.")
        if item.byte_size is not None and len(data) != item.byte_size:
            raise ValueError(f"Official fixture byte size mismatch: {item.document_id}.")
        try:
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                if pdf.needs_pass or pdf.page_count <= 0:
                    raise ValueError(f"Official fixture is unreadable: {item.document_id}.")
                page_count = pdf.page_count
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"Official fixture is corrupt: {item.document_id}.") from exc
        if item.registered_page_count is not None and page_count != item.registered_page_count:
            raise ValueError(f"Official fixture page count mismatch: {item.document_id}.")
        return {
            "document_id": item.document_id,
            "relative_path": item.relative_path or item.local_filename,
            "checksum": sha256(data).hexdigest(),
            "byte_size": len(data),
            "page_count": page_count,
            "source_type": item.source_type,
            "fixture_status": item.fixture_status,
        }

    def load_annotations(self, fixture_id: str) -> list[GoldAnnotation]:
        path = self.root.parent / "gold_annotations" / f"{fixture_id}.json"
        if not path.is_file():
            return []
        payload = json.loads(path.read_text(encoding="utf-8"))
        return [GoldAnnotation.model_validate(item) for item in payload["annotations"]]
