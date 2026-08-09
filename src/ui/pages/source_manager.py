from __future__ import annotations

from pathlib import Path
import os
import re
from urllib.parse import urlsplit
from uuid import uuid4

import pandas as pd
import streamlit as st

from src.current_property_state import build_property_question_context, load_current_property_state
from src.schemas.source_manager import ManagedRegulatorySource, SourceManagerRole, SourceStatus
from src.source_manager.errors import human_friendly_error
from src.source_manager.permissions import SourceManagerIdentity, app_surface, auth_diagnostic, capability_names, resolve_current_user
from src.source_manager.service import SourceManagerService


STATUS_ACTIONS = {
    "Draft": "Start Processing", "Processing": "Not available",
    "Needs Review": "Edit Metadata · Reprocess",
    "Ready for Testing": "Not available",
    "Active": "Deactivate",
    "Superseded": "Restore Previous Version", "Inactive": "Restore",
    "Failed": "Retry Processing",
}


def _safe(operation, *, operation_type="source_manager_operation", stage="unknown", source_id=None, runtime_version=None, content_hash=None):
    try:
        return operation()
    except Exception as exc:
        message, reference = human_friendly_error(
            exc, operation=operation_type, stage=stage, source_id=source_id,
            runtime_version=runtime_version, content_hash=content_hash,
        )
        code = getattr(exc, "code", "SOURCE_MANAGER_FAILED")
        st.error(f"{message} Error code: {code}. Error reference: {reference}")
        return None


def render_source_manager_page() -> None:
    _render_header()
    from src.runtime_environment import bootstrap_runtime_nonfatal
    runtime_status = bootstrap_runtime_nonfatal()
    try:
        user = st.user
    except Exception:
        user = None
    identity = resolve_current_user(
        authenticated_user_id=getattr(user, "sub", None),
        authenticated_email=getattr(user, "email", None),
        authenticated_display_name=getattr(user, "name", None),
    )
    if "source_manager_public_session_id" not in st.session_state:
        st.session_state.source_manager_public_session_id = uuid4().hex
    if not identity.authenticated:
        public_role = SourceManagerRole.PUBLIC_CONTRIBUTOR if app_surface() == "public_full_app" else identity.role
        identity = SourceManagerIdentity(st.session_state.source_manager_public_session_id, "Public contributor", public_role, False, identity.auth_mode)
    if identity.is_trusted_private_viewer:
        st.info("Trusted private-app operator mode")
        st.warning("An administrator must confirm that Streamlit app access remains private while trusted operator mode is enabled.")
    elif identity.role is SourceManagerRole.PUBLIC_CONTRIBUTOR:
        pass
    else:
        st.caption("Public source upload is available. Uploads remain isolated to this browser session while processing.")
        if identity.role.value == "Viewer":
            diagnostic = auth_diagnostic(identity)
            st.info(
                "Viewer access: trusted private-app mode is disabled, the environment is not production, "
                "Source Manager is disabled, or the authenticated identity is not allowlisted. "
                f"Environment: {diagnostic['Environment']}."
            )
    try:
        service = SourceManagerService()
    except Exception as exc:
        from src.runtime_environment import RuntimeBootstrapError
        if isinstance(exc, RuntimeBootstrapError):
            from src.storage_backend import StorageConfig
            config = StorageConfig.from_sources()
            _, reference = human_friendly_error(
                exc, operation="hydrate_cloud_runtime", stage="validate_runtime_objects",
                runtime_version=exc.runtime_version, source_type="cloud_runtime",
                storage_bucket=config.bucket, object_path=exc.object_path or exc.filename,
            )
            missing = f" Missing file: {exc.filename}." if exc.filename else ""
            st.error(
                "Cloud Source Store runtime could not be hydrated and validated. "
                f"Source submission is temporarily unavailable.{missing} Error reference: {reference}"
            )
            return
        raise
    privileged = identity.role in {SourceManagerRole.SOURCE_MANAGER, SourceManagerRole.SYSTEM_ADMINISTRATOR}
    diagnostics = _safe(service.repository.cloud_diagnostics) if privileged else None
    if diagnostics:
        property_state = load_current_property_state(st.session_state)
        if diagnostics["storage_mode"] == "supabase" and (
            not diagnostics["active_manifest_found"]
            or diagnostics["persisted_source_count"] == 0
            or not diagnostics["production_index_hydrated"]
        ):
            st.error("Cloud Source Store is not initialized. Run the migration/bootstrap process before production queries.")
            st.caption("Bundled canonical source metadata")
        with st.expander("Cloud runtime diagnostics"):
            visible_base = (property_state.base_zoning or {}).get("zone") if property_state else None
            qa_base = None
            if property_state:
                try:
                    qa_base = build_property_question_context(property_state).base_zone
                except ValueError:
                    qa_base = "synchronization_error"
            st.json({
                **diagnostics,
                "current_role": identity.role.value,
                "capabilities": list(capability_names(identity)),
                "deployed_commit_sha": os.environ.get("COMMIT_SHA") or os.environ.get("GIT_COMMIT") or "unavailable",
                "current_property_state_present": property_state is not None,
                "normalized_address": property_state.normalized_address if property_state else None,
                "visible_base_zone": visible_base,
                "qa_context_base_zone": qa_base,
                "lookup_ready": bool(property_state and property_state.lookup_ready),
                "rules_ready": bool(property_state and property_state.rules_ready),
                "feasibility_ready": bool(property_state and property_state.feasibility_ready),
                "applicable_document_ids": [
                    item.get("document_id") for item in (property_state.applicable_documents if property_state else [])
                    if item.get("document_id")
                ],
                "active_index_path_exists": bool(
                    diagnostics.get("active_index_path")
                    and Path(diagnostics["active_index_path"]).is_file()
                ),
            })
    if not runtime_status.production_publication_ready:
        suffix = f" Error reference: {runtime_status.safe_error_reference}." if runtime_status.safe_error_reference else ""
        st.warning(
            "The production source runtime is temporarily being restored. "
            "New submissions can be saved and processed, but activation may be delayed." + suffix
        )
    if not runtime_status.source_submission_ready:
        suffix = f" Error reference: {runtime_status.safe_error_reference}." if runtime_status.safe_error_reference else ""
        st.warning("Source submission is temporarily unavailable. Property Analysis remains available." + suffix)
    _render_source_manager_workspace(service, identity, submission_ready=runtime_status.source_submission_ready)


def _render_header() -> None:
    st.title("Source Manager")
    st.caption("View public sources and submit an official document for automated review.")
    st.info("Public source submissions are quarantined, processed, tested, and made available to the Agent only after all automated checks pass.")


def _render_source_manager_workspace(service: SourceManagerService, identity: SourceManagerIdentity, *, submission_ready: bool = True) -> None:
    public_only = identity.role in {SourceManagerRole.VIEWER, SourceManagerRole.PUBLIC_CONTRIBUTOR}
    labels = ["Source Library", "Add New Source", "Submission Status"] if identity.role is SourceManagerRole.PUBLIC_CONTRIBUTOR else ["Source Library"] if public_only else ["Source Library", "Add New Source", "Review Queue", "Verification & Testing", "Version History & Audit Log"]
    tabs = st.tabs(labels)
    with tabs[0]:
        _library(service, identity)
    if identity.role is not SourceManagerRole.VIEWER:
        with tabs[1]:
            if submission_ready:
                _add_source(service, identity)
            else:
                _add_source(service, identity, submission_ready=False)
    if identity.role is SourceManagerRole.PUBLIC_CONTRIBUTOR:
        with tabs[2]:
            if submission_ready:
                _submission_status(service)
            else:
                _submission_status(service, retry_enabled=False)
    if not public_only:
        with tabs[2]: _review(service, identity)
        with tabs[3]: _verification(service, identity)
        with tabs[4]: _history(service)


def _library(service, identity):
    st.subheader("Source Library")
    if st.session_state.pop("source_manager_deactivation_success", None):
        st.success("Source deactivated successfully. Deactivate is a reversible soft delete; artifacts and audit history were retained.")
    show_inactive = st.toggle("Show inactive sources", value=False, key="source_manager_show_inactive")
    rows = service.library()
    if not show_inactive:
        rows = [item for item in rows if item.get("display_status") not in {"Inactive", "Superseded"}]
    if not rows:
        st.info("No sources are currently registered. Add a new source from the Add New Source page.")
        return
    table = [{
        "Document Name": item.get("document_title") or "Not provided", "Document Type": item.get("document_type") or "Unclassified",
        "Authority": item.get("authority") or item.get("publisher") or "Not available",
        "Effective Date": item.get("effective_date") or "Not verified", "Valid Through": item.get("valid_through") or "—",
        "Applicable Area": ", ".join(item.get("applicable_zones", []) + item.get("applicable_overlays", []) + item.get("applicable_redevelopment_areas", [])) or "Legacy binding",
        "Version": item.get("version") or item.get("version_label") or "Not provided", "Relationship": item.get("relationship_type") or "Legacy",
        "Authority Mode": item.get("authority_level") or "Not yet classified",
        "Metadata Completeness": item.get("metadata_completeness_status") or "Legacy",
        "Status": ("Active — Full Regulatory" if item.get("activation_mode") == "full_regulatory" else "Active — Provisional Supplemental" if item.get("activation_mode") == "provisional_supplemental" else item["display_status"]),
        "Processing Status": item.get("ingestion_status") or "Legacy",
        "Automated Test Status": item.get("automated_test_status") or "Not run",
        "Activation Mode": item.get("activation_mode") or "Not active",
        "Warnings": ", ".join((item.get("automated_test_result") or {}).get("warnings", [])) or "Not available",
        "Last Updated": item.get("updated_at") or item.get("last_verified") or "Not available",
        "Uploaded By": item.get("uploaded_by") or "Legacy registry", "Used by Agent": "Yes" if item["used_by_agent"] else "No",
        "Source Origin": "Runtime managed" if item.get("source_origin") == "runtime_managed" else "Bundled canonical",
        "Retrieval Status": ("Used in production retrieval" if item.get("retrieval_contributor") else "Not currently used in production retrieval"),
        "Duplicate": "Duplicate content" if item.get("duplicate_content") else "Unique content",
        "Deactivated At": item.get("deactivated_at") or "—",
        "Deactivation Reason": item.get("deactivation_reason") or "—",
        "Deactivated By": item.get("deactivated_by") or "—",
        "Previous Runtime": item.get("previous_runtime_version") or "—",
        "Actions": STATUS_ACTIONS[item["display_status"]],
    } for item in rows]
    if identity.role in {SourceManagerRole.VIEWER, SourceManagerRole.PUBLIC_CONTRIBUTOR}:
        public_columns = (
            "Document Name", "Document Type", "Authority", "Effective Date",
            "Applicable Area", "Status", "Processing Status",
            "Automated Test Status", "Used by Agent",
        )
        table = [{key: row[key] for key in public_columns} for row in table]
    st.dataframe(pd.DataFrame(table), hide_index=True, use_container_width=True)
    st.caption("Sources with incomplete legacy metadata remain available but are marked for administrator follow-up.")
    if identity.role in {SourceManagerRole.VIEWER, SourceManagerRole.PUBLIC_CONTRIBUTOR}:
        return
    usage = _safe(service.repository.storage_usage)
    if usage:
        total_mb = usage["total_bytes"] / 1024 / 1024
        st.caption(
            f"Storage: {total_mb:.1f} MB · {usage['object_count']} objects · "
            f"{usage['source_count']} persisted source records"
        )
        if total_mb >= 800:
            st.warning("Storage is approaching the conservative free-tier planning threshold. Review the Supabase dashboard before adding more sources.")
    managed = [item for item in rows if item.get("source_origin") == "runtime_managed"]
    if managed:
        labels = {
            item["document_id"]: (
                f"{item.get('document_title') or item['document_id']} · "
                + ("Duplicate content · " if item.get("duplicate_content") else "")
                + ("Used in production retrieval" if item.get("retrieval_contributor") else "Not currently used in production retrieval")
            ) for item in managed
        }
        selected = st.selectbox("Manage source", list(labels), format_func=labels.get, key="library_manage_source")
        source = next(item for item in managed if item["document_id"] == selected)
        if source["display_status"] == "Active":
            reason = st.selectbox("Deactivation reason", ["Incorrect document", "Wrong jurisdiction", "Outdated", "Duplicate", "Incorrect zoning binding", "Parsing error", "Legal status uncertain", "Other"])
            confirmed = st.checkbox("I confirm this source should leave production retrieval", key="deactivate_confirmation")
            if st.button("Deactivate", disabled=not confirmed):
                result = _safe(
                    lambda: service.deactivate_source(selected, user=identity.user_id, role=identity.role, reason=reason),
                    operation_type="deactivate_source", stage="deactivation_transaction", source_id=selected,
                    runtime_version=(service.repository.load().get("source_manager", {}).get("production_index", {}).get("version")),
                    content_hash=source.get("current_content_hash") or source.get("content_hash"),
                )
                if result:
                    st.session_state.source_manager_deactivation_success = result.get("message") or True
                    st.rerun()
        if source["display_status"] in {"Inactive", "Superseded"}:
            confirmed = st.checkbox("I confirm restoration of this previous version", key="restore_confirmation")
            if st.button("Restore Previous Version", disabled=not confirmed):
                if _safe(lambda: service.restore(selected, user=identity.user_id, role=identity.role, confirmed=confirmed)): st.rerun()


def reset_source_manager_mode_state(previous_mode: str | None, new_mode: str) -> None:
    if not previous_mode or previous_mode == new_mode:
        return
    prefixes = ("sm_url_",) if new_mode == "Upload PDF" else ("sm_pdf_",)
    for key in list(st.session_state):
        if key.startswith(prefixes):
            del st.session_state[key]
    st.session_state.pop("sm_last_operation_result", None)


def _render_upload_result(service, identity, result):
    if result.get("already_exists"):
        st.success(result.get("message") or "This exact source is already active. No duplicate source was created.")
        st.write(f"Source ID: {result['document_id']}")
        st.write(f"Status: {result.get('activation_status')}")
        st.write(f"Used by Agent: {'Yes' if result.get('available_to_agent') else 'No'}")
        return
    st.success("Source uploaded successfully.")
    st.info("Automatic processing started...")
    try:
        processed = service.run_public_submission_pipeline(result["document_id"])
    except Exception as exc:
        _, reference = human_friendly_error(exc)
        st.error("Automatic processing could not be completed. The uploaded source has been preserved. " f"Error reference: {reference}")
    else:
        if processed.get("processing_status") == "awaiting_runtime_publication":
            st.info("Processing completed. Activation is temporarily delayed.")
            st.write("Status: Awaiting Runtime Publication")
            return
        if processed.get("activation_status") in {"Failed", "Needs Review"}:
            failure = processed.get("processing_result") or {}
            if failure.get("error_code") == "IMAGE_OR_SCANNED_PDF":
                st.warning("The PDF appears to be image-based and requires OCR or manual review.")
            st.error("Automatic processing could not be completed. The uploaded source has been preserved. "
                     f"Error reference: {failure.get('error_reference', 'unavailable')}")
            return
        st.write(f"Detected content: {processed.get('detected_remote_content_type') or ('PDF' if str(processed.get('local_path', '')).casefold().endswith('.pdf') else 'Uploaded document')}")
        st.write(f"Automatic processing: {processed.get('ingestion_status')}")
        st.write(f"Automated test status: {processed.get('automated_test_status')}")
        st.write(f"Status: {processed.get('activation_status')}")
        st.write(f"Activation mode: {processed.get('activation_mode')}")
        st.write(f"Used by Agent: {'Yes' if processed.get('available_to_agent') else 'Pending Runtime Refresh'}")


def _add_source(service, identity, *, submission_ready: bool = True):
    st.subheader("Add New Source")
    if not submission_ready:
        st.info("Source submission is temporarily unavailable while the regulatory runtime is being repaired.")
        return
    mode = st.radio("Step 1 — Select Source Type", ["Upload PDF", "Add Website URL"], horizontal=True, key="source_manager_input_mode")
    previous = st.session_state.get("sm_previous_input_mode")
    reset_source_manager_mode_state(previous, mode)
    st.session_state.sm_previous_input_mode = mode
    result = None
    if mode == "Upload PDF":
        uploaded = st.file_uploader("Public source file", type=["pdf"], key="sm_pdf_upload")
        name = st.text_input("Document Name", help="Optional for Draft.", key="sm_pdf_document_name")
        if uploaded is not None:
            st.markdown("#### Step 3 — Confirm Upload")
            st.write(f"File: {uploaded.name}")
            st.write(f"Document Name: {name.strip() or 'Automatically derived'}")
            if st.button("Create Draft Source", type="primary", key="sm_pdf_submit"):
                uploaded.seek(0); file_bytes = uploaded.getvalue()
                title = name.strip() or Path(uploaded.name).stem
                document_id = (re.sub(r"[^a-z0-9]+", "_", title.casefold()).strip("_") or "source") + "_" + uuid4().hex[:8]
                model = ManagedRegulatorySource(document_id=document_id, document_title=name.strip() or None, document_type=None,
                    uploaded_by=identity.user_id, uploader_session_id=identity.user_id)
                result = _safe(lambda: service.create_draft_source(model, filename=uploaded.name, data=file_bytes, content_type=uploaded.type, role=identity.role),
                               operation_type="create_draft_source", stage="persist_draft", source_id=document_id)
    else:
        url = st.text_input("Official website URL", key="sm_url_input")
        name = st.text_input("Document Name", help="Optional for Draft.", key="sm_url_document_name")
        if url.strip():
            st.markdown("#### Step 3 — Confirm Upload")
            st.write(f"URL: {url}")
            st.write(f"Document Name: {name.strip() or 'Automatically derived'}")
            if st.button("Create Draft Source", type="primary", key="sm_url_submit"):
                title = name.strip() or (urlsplit(url).hostname or "source")
                document_id = (re.sub(r"[^a-z0-9]+", "_", title.casefold()).strip("_") or "source") + "_" + uuid4().hex[:8]
                model = ManagedRegulatorySource(document_id=document_id, document_title=name.strip() or None, document_type=None,
                    source_url=url, uploaded_by=identity.user_id, uploader_session_id=identity.user_id)
                result = _safe(lambda: service.create_draft_source(model, role=identity.role),
                               operation_type="create_draft_source", stage="persist_draft", source_id=document_id)
    if result:
        if result.get("submission_token"):
            st.session_state.setdefault("source_submission_tokens", {})[result["document_id"]] = result["submission_token"]
        st.session_state.sm_last_operation_result = result
        _render_upload_result(service, identity, result)


def _submission_status(service, *, retry_enabled: bool = True):
    st.subheader("Submission Status")
    tokens = st.session_state.get("source_submission_tokens", {})
    if not tokens:
        st.info("No submissions are linked to this browser session.")
        return
    selected = st.selectbox("Submission", list(tokens), key="public_submission_status_id")
    status = _safe(lambda: service.public_submission_status(selected, tokens[selected]),
                   operation_type="view_submission_status", stage="token_authorization", source_id=selected)
    if not status:
        return
    st.json(status)
    if retry_enabled and status["activation_status"] in {"Draft", "Needs Review", "Failed"}:
        if st.button("Retry Processing", key="public_retry_processing"):
            retried = _safe(lambda: service.retry_public_submission(selected, tokens[selected]),
                            operation_type="retry_public_submission", stage="token_authorization", source_id=selected)
            if retried:
                st.rerun()


def _review(service, identity):
    st.subheader("Review Queue")
    sources = [item for item in service.library() if item["display_status"] in {"Draft", "Needs Review", "Failed"}]
    if not sources: st.caption("No sources are waiting for review."); return
    selected = st.selectbox("Source", [item["document_id"] for item in sources], format_func=lambda key: next(item["document_title"] for item in sources if item["document_id"] == key), key="review_source")
    source = next(item for item in sources if item["document_id"] == selected)
    st.json({key: source.get(key) for key in ("document_title", "authority", "effective_date", "page_count", "ocr_required", "relationship_type", "processing_result")})
    if source["display_status"] in {"Draft", "Needs Review", "Failed"} and st.button("Retry Processing" if source["display_status"] != "Draft" else "Start Processing"):
        if _safe(lambda: service.process(selected, user=identity.user_id, role=identity.role)): st.rerun()
    for candidate in source.get("candidate_rules", []):
        with st.expander(f"{candidate.get('rule_type')} — page {candidate.get('page') or 'unavailable'}"):
            st.write(candidate.get("excerpt")); st.json(candidate)
            decision = st.selectbox("Decision", ["Confirm", "Correct", "Exclude"], key=f"decision_{candidate['candidate_id']}")
            correction = st.text_input("Corrected value", key=f"correction_{candidate['candidate_id']}", disabled=decision != "Correct")
            note = st.text_input("Review note / exclusion reason", key=f"note_{candidate['candidate_id']}")
            if st.button("Save Review Decision", key=f"save_{candidate['candidate_id']}"):
                from src.schemas.source_manager import CandidateRuleDecision
                mapping = {"Confirm": CandidateRuleDecision.CONFIRMED, "Correct": CandidateRuleDecision.CORRECTED, "Exclude": CandidateRuleDecision.EXCLUDED}
                if _safe(lambda: service.review_candidate(selected, candidate["candidate_id"], mapping[decision], user=identity.user_id, role=identity.role, note=note, corrected_value=correction or None)): st.rerun()
    if source["display_status"] == "Needs Review" and st.button("Mark Ready for Testing"):
        if _safe(lambda: service.mark_ready_for_testing(selected, user=identity.user_id, role=identity.role)): st.rerun()


def _verification(service, identity):
    st.subheader("Verification & Testing")
    sources = [item for item in service.library() if item["display_status"] in {"Ready for Testing", "Active"}]
    if not sources: st.caption("No sources are ready for testing."); return
    labels = {item["document_id"]: f"{item.get('document_title') or item['document_id']} · {str(item.get('current_content_hash') or item.get('content_hash') or '')[:12]} · {item.get('version') or 'current'}" for item in sources}
    selected = st.selectbox("Source for testing", list(labels), format_func=labels.get, key="selected_test_source_id")
    source = next(item for item in sources if item["document_id"] == selected)
    st.session_state.selected_test_content_hash = source.get("current_content_hash") or source.get("content_hash")
    cols = st.columns(3)
    if cols[0].button("Validate Source", key="sm_validate_source"):
        with st.spinner("Validating source..."):
            result = _safe(lambda: service.validate_source_candidate(selected, user=identity.user_id, role=identity.role))
        if result: st.session_state.last_validation_result = result
    if cols[1].button("Build Test Index", key="sm_build_test_index"):
        with st.spinner("Building candidate test index..."):
            result = _safe(lambda: service.build_source_test_index(selected, user=identity.user_id, role=identity.role))
        if result: st.session_state.last_test_index_result = result
    if cols[2].button("Run Source Tests", key="sm_run_source_tests"):
        with st.spinner("Running automated source tests..."):
            result = _safe(lambda: service.run_source_automated_tests(selected, user=identity.user_id, role=identity.role))
        if result: st.session_state.last_source_test_result = result
    if st.session_state.get("last_validation_result", {}).get("source_id") == selected:
        st.markdown("#### Source Validation")
        st.json(st.session_state.last_validation_result)
    if st.session_state.get("last_test_index_result", {}).get("source_id") == selected:
        st.markdown("#### Candidate/Test Index")
        st.json({key: value for key, value in st.session_state.last_test_index_result.items() if key != "index_version"})
    if st.session_state.get("last_source_test_result", {}).get("source_id") == selected:
        st.markdown("#### Automated Source Tests")
        st.json(st.session_state.last_source_test_result)
    st.caption(f"Automatic Activation Status: {source.get('activation_status') or source.get('display_status') or 'Pending'}")
    st.caption("Production Index: Updated automatically after successful activation")


def _history(service):
    st.subheader("Version History & Audit Log")
    events = service.list_all_audit_events()
    st.dataframe(pd.DataFrame(events), hide_index=True, use_container_width=True)
    st.caption("Deactivate is a soft delete. Audit history and source artifacts are retained. Permanent Delete is not available.")
