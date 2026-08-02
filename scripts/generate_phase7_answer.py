from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.llm.openai_structured_output import (
    StructuredOutputLLMError,
    resolve_openai_zoning_model,
)
from src.llm.phase6_artifact_adapter import (
    Phase6ArtifactAdapterError,
    load_evidence_package_from_phase6_files,
)
from src.llm.zoning_answer_service import (
    generate_answer_from_evidence_package,
)


DEFAULT_PHASE6_DIR = Path(
    "evidence/case_B/phase6"
)

DEFAULT_PHASE7_DIR = Path(
    "evidence/case_B/phase7"
)


def _write_json_atomic(
    path: Path,
    payload: Any,
) -> None:
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = path.with_name(
        f".{path.name}.tmp"
    )

    temporary_path.write_text(
        json.dumps(
            payload,
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    temporary_path.replace(path)


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Convert Phase 6 Jackson Hill evidence artifacts into an "
            "EvidencePackage and generate a validated structured "
            "zoning answer."
        )
    )

    parser.add_argument(
        "--phase6-dir",
        type=Path,
        default=DEFAULT_PHASE6_DIR,
        help=(
            "Directory containing normalized_zoning_result.json, "
            "evidence_bundle.json, and zoning_answer_prompt.txt."
        ),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_PHASE7_DIR,
        help="Directory for Phase 7 output artifacts.",
    )

    parser.add_argument(
        "--prompt",
        type=Path,
        default=None,
        help="Optional explicit zoning_answer_prompt.txt path.",
    )

    parser.add_argument(
        "--bundle",
        type=Path,
        default=None,
        help="Optional explicit evidence_bundle.json path.",
    )

    parser.add_argument(
        "--normalized-result",
        type=Path,
        default=None,
        help=(
            "Optional explicit normalized_zoning_result.json path."
        ),
    )

    parser.add_argument(
        "--address",
        type=str,
        default=None,
        help=(
            "Explicit property address override when the address cannot "
            "be extracted from Phase 6 artifacts."
        ),
    )

    parser.add_argument(
        "--topics",
        nargs="+",
        default=None,
        help=(
            "Explicit topic override, for example: "
            "--topics zonescope permitted_uses building_coverage"
        ),
    )

    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help=(
            "Optional OpenAI model override. Otherwise "
            "OPENAI_ZONING_MODEL is used."
        ),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Build and save evidence_package.json without calling "
            "the OpenAI API."
        ),
    )

    parser.add_argument(
        "--document-title",
        nargs=2,
        action="append",
        metavar=("DOCUMENT_ID", "DOCUMENT_TITLE"),
        default=None,
        help=(
            "Explicit document-title mapping. May be supplied more than once. "
            "Example: --document-title jackson_hill_rdp "
            "\"Jackson Hill Redevelopment Plan\""
    ),
)
    parser.add_argument(
    "--skip-supporting-text-validation",
    action="store_true",
    help=(
        "Validate citation IDs and metadata, but temporarily skip "
        "exact supporting_text containment validation."
    ),
)

    return parser


def main() -> int:
    parser = _build_argument_parser()
    args = parser.parse_args()

    prompt_path = (
        args.prompt
        or args.phase6_dir / "zoning_answer_prompt.txt"
    )

    bundle_path = (
        args.bundle
        or args.phase6_dir / "evidence_bundle.json"
    )

    normalized_result_path = (
        args.normalized_result
        or args.phase6_dir / "normalized_zoning_result.json"
    )

    # The normalized result is optional when the address exists in
    # evidence_bundle.json or was supplied with --address.
    if not normalized_result_path.exists():
        normalized_result_path = None
    document_title_overrides = {
        document_id: document_title
        for document_id, document_title in (
            args.document_title or []
        )
    }
    try:
        package = load_evidence_package_from_phase6_files(
            prompt_path=prompt_path,
            evidence_bundle_path=bundle_path,
            normalized_result_path=normalized_result_path,
            address=args.address,
            topics=args.topics,
            document_title_overrides=document_title_overrides,
      )

        package_path = (
            args.output_dir / "evidence_package.json"
        )

        _write_json_atomic(
            package_path,
            package.model_dump(mode="json"),
        )

        print("=" * 72)
        print("PHASE 7 EVIDENCE PACKAGE")
        print("=" * 72)
        print(f"Address: {package.address}")
        print(f"Prompt:  {prompt_path}")
        print(f"Bundle:  {bundle_path}")
        print(f"Chunks:  {len(package.chunks)}")
        print(
            "Topics:  "
            + ", ".join(
                topic.value
                for topic in package.requested_topics
            )
        )
        print(f"Saved:   {package_path}")

        if args.dry_run:
            print()
            print("Dry run complete. No OpenAI request was made.")
            return 0

        resolved_model = resolve_openai_zoning_model(
            args.model
        )

        print()
        print("=" * 72)
        print("GENERATING STRUCTURED ZONING ANSWER")
        print("=" * 72)
        print(f"Model: {resolved_model}")

        answer = generate_answer_from_evidence_package(
           package,
           model=resolved_model,
           verify_supporting_text=(
               not args.skip_supporting_text_validation
            ),
      )

        answer_path = (
            args.output_dir
            / "structured_zoning_answer.json"
        )

        _write_json_atomic(
            answer_path,
            answer.model_dump(mode="json"),
        )

        if args.skip_supporting_text_validation:
            print(
                "Citation validation: metadata only "
                "(supporting_text containment skipped)"
      )
        else:
           print("Citation validation: strict")

        metadata_path = (
            args.output_dir / "run_metadata.json"
        )

        _write_json_atomic(
            metadata_path,
            {
                "generated_at_utc": datetime.now(
                    timezone.utc
                ).isoformat(),
                "model": resolved_model,
                "address": package.address,
                "requested_topics": [
                    topic.value
                    for topic in package.requested_topics
                ],
                "evidence_chunk_count": len(
                    package.chunks
                ),
                "input_artifacts": {
                    "prompt": str(prompt_path),
                    "evidence_bundle": str(bundle_path),
                    "normalized_zoning_result": (
                        str(normalized_result_path)
                        if normalized_result_path is not None
                        else None
                    ),
                },
                "output_artifacts": {
                    "evidence_package": str(package_path),
                    "structured_zoning_answer": str(
                        answer_path
                    ),
                },
            },
        )

        print(f"Answer:   {answer_path}")
        print(f"Metadata: {metadata_path}")
        print(
            "Overall confidence: "
            f"{answer.overall_confidence.value}"
        )
        print(f"Findings: {len(answer.findings)}")
        print()
        print("PHASE 7.5 COMPLETE")

        return 0

    except (
        Phase6ArtifactAdapterError,
        StructuredOutputLLMError,
        OSError,
        ValueError,
    ) as exc:
        print(
            f"[ERROR] {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(main())