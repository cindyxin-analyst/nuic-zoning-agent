from __future__ import annotations

import json
import logging
from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd
import streamlit as st
from pydantic import ValidationError

from src.agent.demo_orchestrator import (
    DemoLookupError,
    analyze_property_for_demo,
    retrieve_live_zoning_context,
)
from src.agent.document_qa import (
    DocumentQAError,
    answer_document_question,
    load_document_from_pdf_url,
    resolve_applicable_document,
)
from src.property_qa import load_redevelopment_plan_preview, property_context_from_demo_result
from src.settings import get_settings
from src.document_search import (
    highlight_search_terms,
    register_document_page_artifact,
    render_highlighted_pdf_page,
    resolve_document_pdf_path,
    search_within_document,
)
from src.calculations.development_scenario_calculator import calculate_development_scenario
from src.current_property_state import (
    CURRENT_PROPERTY_STATE_KEY,
    attach_development_analysis,
    build_current_property_state,
    build_property_question_context,
    conversation_projection,
    ensure_rules_ready,
    load_current_property_state,
    PropertyStateSynchronizationError,
    store_current_property_state,
)
from src.schemas.development_scenario import (
    DevelopmentScenarioAssumptions,
    DevelopmentScenarioInputs,
    DevelopmentScenarioResult,
    ScenarioInputOrigin,
    ScenarioInputStatus,
    ScenarioNumericInput,
)
from src.services.development_risk_service import (
    HUMAN_REVIEW_MESSAGE,
    build_development_risks,
    decision_maker_risks,
)
from src.services.preliminary_envelope_summary_service import (
    build_preliminary_envelope_summary,
)
from src.ui.property_research_tools import render_property_research_tools
from src.services.development_options_service import (
    build_development_options_from_analysis,
)
from src.unified_property_question import (
    classify_property_question_intent,
)
from src.current_property_question import answer_current_property_question
from src.schemas.current_property import CurrentPropertyAnswer
from src.deployment_version import public_deployment_version
APP_TITLE = "NUIC Zoning Feasibility Agent"
SUBTITLE = "Preliminary address-based zoning context lookup for Jersey City properties."
INFO_TEXT = (
    "Enter any Jersey City property address to retrieve live zoning context. "
    "Detailed zoning-rule extraction is shown only when the applicable zoning "
    "document has already been indexed and supported by the deeper pipeline."
)
DISCLAIMER = (
    "This is a preliminary acquisition-screening tool. It is not a final zoning "
    "determination, legal opinion, architectural approval, or substitute for "
    "official municipal review."
)
DEVELOPMENT_ANALYSIS_SECTIONS = (
    "1. Applicable Zoning",
    "2. Potentially Permitted Development",
    "3. Key Development Standards",
    "4. Preliminary Envelope",
    "5. Key Risks / Human Review",
    "6. Supporting Sources",
)
LOGGER = logging.getLogger(__name__)
SCENARIO_FORM_KEY = "development_scenario_assumptions_form"
PROPERTY_CONVERSATION_STATE_KEY = "property_conversation_state"
SCENARIO_ASSUMPTIONS_STATE_KEY = "development_scenario_assumptions"
SCENARIO_RESULT_STATE_KEY = "development_scenario_result"
SCENARIO_PROPERTY_CONTEXT_KEY = "development_scenario_property_context"
DEVELOPMENT_OPTIONS_STATE_KEY = "development_options"
SCENARIO_WIDGET_KEYS = {
    "scenario_stories": "development_scenario_scenario_stories",
    "planning_efficiency_pct": "development_scenario_planning_efficiency_pct",
    "average_unit_size_sqft": "development_scenario_average_unit_size_sqft",
    "ground_floor_nonresidential_sqft": "development_scenario_ground_floor_nonresidential_sqft",
    "parking_area_sqft": "development_scenario_parking_area_sqft",
    "other_nonresidential_sqft": "development_scenario_other_nonresidential_sqft",
    "parking_spaces_per_unit": "development_scenario_parking_spaces_per_unit",
    "average_floor_to_floor_height_ft": "development_scenario_average_floor_to_floor_height_ft",
    "apply_rectangular_setback_estimate": "development_scenario_apply_rectangular_setback_estimate",
    "footprint_basis": "development_scenario_footprint_basis",
    "assumed_average_floor_plate_sqft": "development_scenario_assumed_average_floor_plate_sqft",
    "assumed_floor_plate_pct_of_lot": "development_scenario_assumed_floor_plate_pct_of_lot",
}
SCENARIO_RESULT_DISPLAY_ORDER = (
    "coverage_footprint",
    "geometry_controlled_footprint",
    "buildable_footprint",
    "story_gfa",
    "far_gfa_cap",
    "gross_floor_area",
    "residential_gross_area",
    "net_residential_area",
    "area_units",
    "density_units",
    "estimated_units",
    "required_parking",
    "scenario_parking",
    "required_open_space",
    "height_check",
)


@st.cache_resource
def _get_app_runtime_context():
    """Initialize one runtime bundle for every page and workflow."""
    from src.runtime_context import get_runtime_context
    return get_runtime_context()


def _display(value: Any, fallback: str = "Not detected") -> str:
    if value in (None, "", []):
        return fallback
    if isinstance(value, dict):
        for key in ("name", "title", "plan", "zone", "label"):
            if value.get(key):
                return str(value[key])
        public_values = [
            str(item)
            for key, item in value.items()
            if item not in (None, "", [], {}) and key not in {"document_id", "source_id"}
        ]
        return "; ".join(public_values) if public_values else fallback
    if isinstance(value, (list, tuple, set)):
        rendered = [_display(item, "") for item in value]
        return "; ".join(item for item in rendered if item) or fallback
    text = str(value)
    if text.startswith("amendment_relationship:"):
        return "An amendment relationship remains to be independently reconciled."
    return text.replace("_", " ")


def _clear_property_specific_state() -> None:
    """Explicit address-bound cleanup retained as a UI safety audit contract."""
    clear_development_scenario_state()
    st.session_state.pop("zoning_result", None)
    st.session_state.pop("document_answer", None)
    st.session_state.pop("property_answer", None)
    st.session_state.pop("development_analysis", None)
    st.session_state.pop("development_scenario_assumptions", None)
    st.session_state.pop(PROPERTY_CONVERSATION_STATE_KEY, None)
    st.session_state.pop(CURRENT_PROPERTY_STATE_KEY, None)
    st.session_state.pop("property_conversation_id", None)
    st.session_state.pop("development_scenario_result", None)
    st.session_state.pop("scenario_warnings", None)
    st.session_state.pop("scenario_calculation_details", None)
    st.session_state.pop("property_answer_mode", None)
    st.session_state.pop("relevant_excerpts", None)
    st.session_state.pop("in_memory_document_content", None)
    st.session_state.pop("in_memory_document_chunks", None)
    st.session_state.pop("document_acquisition_record", None)
    st.session_state.pop("document_preview_context_key", None)
    for key in (
        DEVELOPMENT_OPTIONS_STATE_KEY,
        "conservative_option_overrides",
        "maximum_option_overrides",
        "upside_option_overrides",
        "option_comparison",
        "preliminary_option_summary",
    ):
        st.session_state.pop(key, None)


def _build_current_property_state(
    address: str, result: dict[str, Any]
) -> dict[str, Any]:
    return build_current_property_state(address, result).model_dump(mode="json")


def clear_development_scenario_state() -> None:
    """Clear aggregate and widget-owned scenario state before new widgets exist."""
    keys = (
        SCENARIO_ASSUMPTIONS_STATE_KEY,
        SCENARIO_RESULT_STATE_KEY,
        SCENARIO_PROPERTY_CONTEXT_KEY,
        "scenario_warnings",
        "scenario_calculation_details",
        *SCENARIO_WIDGET_KEYS.values(),
    )
    for key in keys:
        st.session_state.pop(key, None)


def development_analysis_sections() -> tuple[str, ...]:
    """Stable public section order, isolated for frontend acceptance tests."""
    return DEVELOPMENT_ANALYSIS_SECTIONS


def development_finding_status_label(status: str) -> str:
    return {
        "permitted": "Potentially permitted",
        "conditional": "Potentially permitted, subject to conditions",
        "prohibited": "Prohibited by a verified provision",
        "unknown": "Unknown",
        "requires_review": "Requires review",
    }.get(status, "Unknown")


def development_standard_status_label(finding: dict[str, Any]) -> str:
    return {
        "verified": "Verified from the governing provision",
        "verified_conditional": "Rule verified; parcel-specific application conditional",
        "not_regulated": "Not regulated by this provision",
        "not_applicable": "Not applicable",
        "not_found": "No verified standard found",
        "requires_review": "Requires review",
    }.get(
        finding.get("display_status"),
        development_finding_status_label(finding["status"]),
    )


def routes_to_development_analysis(question: str) -> bool:
    """Deterministically route broad development-potential questions to Phase 16."""
    return classify_property_question_intent(question) == "development_analysis"


def _source_link(label: str, url: Any) -> None:
    if isinstance(url, str) and url.startswith(("https://", "http://")):
        st.link_button(label, url)
    else:
        st.caption("No source link was provided by this GIS match.")


def render_executive_summary(result: dict[str, Any]) -> None:
    location = result["location"]
    base = result["base_zoning"]
    plan = result["redevelopment_plan"]
    historic_or_overlay = bool(result["historic_district"] or result["overlays"])
    columns = st.columns(4)
    columns[0].metric("Address Match", "Found", f"Score {location['score']:.1f}/100")
    columns[1].metric("Base Zoning", _display(base["zone"], "None"))
    columns[2].metric("Redevelopment Plan", _display(plan["plan"], "None"))
    columns[3].metric("Historic / Overlay", "Check" if historic_or_overlay else "None detected")


def render_property_location(result: dict[str, Any]) -> None:
    location = result["location"]
    st.header("Map")
    left, right = st.columns([1, 1])
    with left:
        st.markdown(f"**Input address:** {location['input_address']}")
        st.markdown(f"**Matched address:** {location['matched_address']}")
        st.markdown(f"**Geocoding score:** {location['score']:.1f} / 100")
        st.markdown(f"**Latitude:** {location['latitude']:.6f}")
        st.markdown(f"**Longitude:** {location['longitude']:.6f}")
    with right:
        st.map(
            pd.DataFrame(
                [{"latitude": location["latitude"], "longitude": location["longitude"]}]
            ),
            latitude="latitude",
            longitude="longitude",
            zoom=15,
            use_container_width=True,
        )


def render_zoning_context(result: dict[str, Any]) -> None:
    base = result["base_zoning"]
    plan = result["redevelopment_plan"]
    st.header("Zoning Context")
    base_column, plan_column = st.columns(2)
    with base_column:
        st.subheader("Base Zoning")
        st.markdown(f"**Zone:** {_display(base['zone'])}")
        st.markdown(f"**Name:** {_display(base['name'])}")
        st.markdown(f"**Redevelopment flag:** {_display(base['replan'])}")
        _source_link("Open Base Zoning Source", base["link"])
    with plan_column:
        st.subheader("Redevelopment Plan")
        st.markdown(f"**Plan:** {_display(plan['plan'])}")
        st.markdown(f"**Internal Zone / District:** {_display(plan['internal_zone'])}")
        if plan.get("link"):
            st.caption("The official plan is loaded and previewed below when available.")

    historic_column, overlay_column = st.columns(2)
    with historic_column:
        st.subheader("Historic District")
        st.markdown(_display(result["historic_district"]))
    with overlay_column:
        st.subheader("Overlay Layers")
        if result["overlays"]:
            for overlay in result["overlays"]:
                st.markdown(f"- {overlay}")
        else:
            st.markdown("Not detected")
    for warning in result["warnings"]:
        st.warning(warning)


def render_deep_analysis(result: dict[str, Any], address: str) -> None:
    st.header("Deep Feasibility Analysis")
    deep_result = analyze_property_for_demo(address=address, zoning_context=result)
    if deep_result is None:
        st.warning(
            "Live zoning context was retrieved successfully. Detailed zoning-rule "
            "extraction is not shown for this address yet. Next step: connect this "
            "zoning context to the Phase 6–10 document retrieval and structured-output pipeline."
        )
    else:
        status = deep_result.get("status", "available")
        st.success(f"Source-grounded deeper analysis is available. Status: {status}")
        report = deep_result.get("report_payload")
        if report:
            st.json(report, expanded=False)

def render_raw_matches(result: dict[str, Any]) -> None:
    with st.expander("Show raw GIS layer matches"):
        rows = [
            {
                "Layer": row["Layer"],
                "Matched": row["Matched"],
                "Attributes": json.dumps(row["Attributes"], ensure_ascii=False, default=str),
            }
            for row in result["layer_matches"]
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


@st.cache_data(ttl=3600, show_spinner=False)
def _resolve_document_cached(
    plan: Any,
    plan_link: Any,
    base_zone: Any,
    base_link: Any,
) -> dict[str, Any]:
    context = {
        "redevelopment_plan": {"plan": plan, "link": plan_link},
        "base_zoning": {"zone": base_zone, "link": base_link},
    }
    return resolve_applicable_document(context)


@st.cache_data(ttl=3600, show_spinner=False)
def _load_document_cached(
    title: str,
    source_url: str | None,
    pdf_url: str,
) -> dict[str, Any]:
    return load_document_from_pdf_url(
        title=title,
        source_url=source_url,
        pdf_url=pdf_url,
    )


def _render_document_answer(answer: dict[str, Any]) -> None:
    if answer.get("insufficient_evidence"):
        st.warning(answer["answer"])
    else:
        st.success(answer["answer"])
    if answer.get("warning"):
        st.caption(answer["warning"])
    mode = answer.get("mode")
    if mode == "extractive":
        st.caption("Answer mode: document passage retrieval (no model inference).")
    elif mode == "grounded_llm":
        st.caption("Answer mode: source-grounded narrative with validated PDF citations.")
    for index, citation in enumerate(answer.get("citations", []), start=1):
        with st.expander(
            f"Supporting source {index} — PDF page {citation['page_number']}",
            expanded=index == 1,
        ):
            st.write(citation["supporting_text"])


def render_document_preview(document: dict[str, Any]) -> None:
    """Render one extracted PDF page at a time for readable source review."""
    pages = document.get("pages", [])
    if not pages:
        st.caption("No extracted PDF pages are available for preview.")
        return
    with st.expander("Preview extracted PDF content", expanded=True):
        page_numbers = [int(page["page_number"]) for page in pages]
        selected_page = st.selectbox(
            "PDF page",
            page_numbers,
            key="document_preview_page",
            format_func=lambda number: f"Page {number}",
        )
        page = next(item for item in pages if item["page_number"] == selected_page)
        st.text_area(
            f"Extracted text — PDF page {selected_page}",
            value=page["text"] or "No searchable text was extracted from this page.",
            height=320,
            disabled=True,
        )
        st.caption(
            "Preview text is extracted from the in-memory PDF and may preserve "
            "line breaks or spacing from the original document."
        )


def render_document_qa(result: dict[str, Any]) -> None:
    """Load the applicable official PDF in memory and render document Q&A."""
    st.header("Legacy Document Passage QA")
    plan = result["redevelopment_plan"]
    base = result["base_zoning"]
    try:
        with st.spinner("Locating the applicable official regulation document..."):
            descriptor = _resolve_document_cached(
                plan.get("plan"),
                plan.get("link"),
                base.get("zone"),
                base.get("link"),
            )
    except DocumentQAError as exc:
        st.warning(str(exc))
        return
    if not descriptor["available"]:
        st.warning(descriptor["message"])
        if descriptor.get("source_url"):
            _source_link("Open Current Regulation Source", descriptor["source_url"])
        return

    try:
        with st.spinner("Reading the official PDF in memory..."):
            document = _load_document_cached(
                descriptor["title"],
                descriptor.get("source_url"),
                descriptor["pdf_url"],
            )
    except DocumentQAError as exc:
        st.error(f"The regulation document could not be prepared for questions: {exc}")
        return

    metrics = st.columns(3)
    metrics[0].metric("Document", document["title"])
    metrics[1].metric("PDF Pages", document["page_count"])
    metrics[2].metric("Searchable Text", f"{document['character_count']:,} characters")
    st.caption("The PDF was downloaded and extracted in memory; it was not saved locally.")
    if document.get("source_url"):
        _source_link("Open Official Document Source", document["source_url"])
    render_document_preview(document)

    with st.form("document_question_form"):
        question = st.text_input(
            "Ask a question about this document",
            placeholder="Example: What uses are permitted in this district?",
        )
        submitted = st.form_submit_button(
            "Answer from Document", type="primary", use_container_width=True
        )
    if submitted:
        if not question.strip():
            st.error("Enter a document question first.")
        else:
            with st.spinner("Finding and validating supporting document passages..."):
                st.session_state["document_answer"] = answer_document_question(
                    document, question
                )
    if st.session_state.get("document_answer"):
        _render_document_answer(st.session_state["document_answer"])


def render_supporting_sources(answer: dict[str, Any]) -> None:
    """Render source metadata and bounded excerpts once in the normal UI."""
    st.subheader("Supporting Sources")
    if not answer["supporting_sources"]:
        st.caption("No supporting source could be displayed for this answer.")
        return

    excerpts_by_citation: dict[int, list[str]] = {}
    seen_excerpt_keys: set[tuple[str, str, str]] = set()
    sources_by_citation = {
        source["citation_number"]: source for source in answer["supporting_sources"]
    }
    for excerpt in answer.get("relevant_excerpts", []):
        citation_number = excerpt.get("citation_number")
        source = sources_by_citation.get(citation_number)
        text = " ".join(str(excerpt.get("excerpt") or "").split())[:700].rstrip()
        if not source or not text:
            continue
        locator = str(
            source.get("page_number")
            or source.get("source_anchor")
            or excerpt.get("page_label")
            or excerpt.get("section_title")
            or ""
        )
        key = (str(source.get("document_id") or ""), locator, text.casefold())
        if key in seen_excerpt_keys:
            continue
        seen_excerpt_keys.add(key)
        excerpts_by_citation.setdefault(citation_number, []).append(text)

    for source in answer["supporting_sources"]:
        label = f"[{source['citation_number']}] {source['display_locator']}"
        with st.expander(label, expanded=source["citation_number"] == 1):
            st.markdown(f"**Document:** {source['document_title']}")
            st.markdown(f"**Locator:** {source['display_locator']}")
            st.markdown(f"**Source role:** {_display(source.get('source_role_label'))}")
            if source.get("page_number"):
                st.markdown(f"**PDF page:** {source['page_number']}")
            excerpts = excerpts_by_citation.get(source["citation_number"], [])
            if excerpts:
                st.markdown("**Relevant excerpt:**")
                for excerpt_text in excerpts:
                    st.write(f'“{excerpt_text}”')


def render_property_qa(result: dict[str, Any]) -> None:
    """Render the unified Phase 15 property Q&A panel."""
    st.header("Ask About This Property")
    current = load_current_property_state(st.session_state)
    if not current or not current.lookup_ready:
        st.warning("Analyze a property first")
        st.button("Ask", disabled=True, use_container_width=True, key="property_qa_disabled")
        return
    try:
        qa_context = build_property_question_context(current)
        result = qa_context.as_demo_result()
    except PropertyStateSynchronizationError:
        LOGGER.exception("Current property state synchronization invariant failed.")
        st.error("Internal property-state synchronization error")
        return
    visible_base = (current.base_zoning or {}).get("zone")
    qa_base = qa_context.base_zone
    if visible_base != qa_base:
        LOGGER.error("Current property state synchronization invariant failed [base_zoning].")
        st.error("Internal property state synchronization error. Run Analyze Property again.")
        return
    st.caption(
        "Ask one zoning question. The app automatically selects applicable base zoning, "
        "redevelopment plan, overlay, and historic sources from the resolved property context."
    )
    _render_applicable_document_preview(result)
    examples = [
        "What can I build here?",
        "How many stories are allowed?",
        "What uses are permitted?",
        "Are there parking requirements?",
        "Are there overlay or historic restrictions?",
        "Would a variance be required?",
    ]
    chip_columns = st.columns(3)
    for index, example in enumerate(examples):
        if chip_columns[index % 3].button(example, key=f"property_qa_example_{index}"):
            st.session_state["property_question_input"] = example
            if index == 0:
                st.session_state["property_question_auto_submit"] = True

    with st.form("property_question_form"):
        question = st.text_input(
            "Question",
            key="property_question_input",
            placeholder="Example: What can I build here?",
        )
        submitted = st.form_submit_button(
            "Ask", type="primary", use_container_width=True
        )
    submitted = submitted or bool(
        st.session_state.pop("property_question_auto_submit", False)
    )
    if submitted:
        if not question.strip():
            st.error("Enter a property question first.")
        else:
            try:
                intent_override = st.session_state.pop(
                    "property_question_intent_override", None
                )
                with st.spinner(
                    "Resolving applicable sources and preparing the property answer..."
                ):
                    # The override is retained for old test/session compatibility;
                    # production questions always use the canonical intent-first service.
                    if intent_override is None:
                        response = answer_current_property_question(question, current)
                    else:
                        from src.unified_property_question import answer_unified_property_question
                        response = answer_unified_property_question(
                            address=result["location"]["input_address"],
                            zoning_context=result,
                            question=question,
                            intent_override=intent_override,
                            development_analysis=current.development_analysis,
                        )
                    if isinstance(response, CurrentPropertyAnswer):
                        st.session_state["property_answer_mode"] = "current_property_answer"
                        st.session_state["property_answer"] = response.model_dump(mode="json")
                        st.session_state.pop("development_analysis", None)
                        st.session_state.pop("base_zoning_analysis", None)
                        response = None
                    if response is None:
                        pass
                    else:
                        st.session_state["property_answer_mode"] = response.response_type
                    if response is not None and response.response_type == "development_analysis":
                        st.session_state["development_analysis"] = (
                            response.development_analysis.model_dump(mode="json")
                        )
                        attach_development_analysis(
                            st.session_state, st.session_state["development_analysis"]
                        )
                        st.session_state.pop("property_answer", None)
                        st.session_state.pop("base_zoning_analysis", None)
                    elif response is not None and response.response_type == "regulatory_route_unresolved":
                        st.session_state["property_answer"] = {
                            "answer": response.route_diagnostic,
                            "answer_status": "unresolved",
                            "supporting_sources": [],
                            "important_notes": [response.route_diagnostic],
                            "audit_metadata": {},
                            "topic_results": [],
                        }
                        st.session_state.pop("development_analysis", None)
                        st.session_state.pop("base_zoning_analysis", None)
                    elif response is not None:
                        st.session_state["property_answer"] = (
                            response.general_property_qa.model_dump(mode="json")
                        )
                        st.session_state.pop("development_analysis", None)
                        st.session_state.pop("base_zoning_analysis", None)
            except Exception as exc:
                st.error(f"The property question could not be answered: {exc}")

    answer_mode = st.session_state.get("property_answer_mode")
    analysis = st.session_state.get("development_analysis")
    answer = st.session_state.get("property_answer")
    if answer_mode == "current_property_answer" and answer:
        st.subheader("Answer")
        st.markdown(answer["direct_answer"])
        for label, key in (
            ("Verified Facts", "verified_facts"),
            ("Missing / Requires Verification", "missing_inputs"),
            ("Risks / Human Review", "risks"),
            ("Supporting Sources", "supporting_sources"),
        ):
            if answer.get(key):
                st.markdown(f"**{label}**")
                for item in answer[key]:
                    st.markdown(f"- {item}")
        return
    if answer_mode == "development_analysis" and analysis:
        st.subheader("Answer")
        render_development_analysis(analysis)
        return
    if answer_mode == "regulatory_route_unresolved" and answer:
        st.subheader("Answer")
        st.error(answer["answer"])
        return
    if answer_mode != "general_property_qa" or not answer:
        return
    st.subheader("Answer")
    status_only_fragments = (
        "The question is partially answered from scoped applicable sources.",
        "The applicable zoning documents contain scoped evidence for this question.",
    )
    if any(fragment in answer["answer"] for fragment in status_only_fragments) and not answer.get("answer_claims"):
        answer["answer"] = (
            "The applicable sources were found, but no source-supported answer claims "
            "could be composed for this question."
        )
    if answer["answer_status"] == "answered":
        st.success(answer["answer"])
    else:
        st.warning(answer["answer"])

    if answer.get("rdp_development_rules"):
        st.subheader("Development Standards")
        labels={
            "maximum_building_height":"Maximum height", "maximum_stories":"Maximum stories",
            "minimum_front_yard":"Front setback", "minimum_side_yard":"Side setback",
            "minimum_rear_yard":"Rear setback", "maximum_building_coverage":"Building coverage",
            "maximum_lot_coverage":"Lot coverage", "floor_area_ratio":"Floor area ratio",
            "residential_density":"Residential density", "minimum_lot_area":"Minimum lot area",
            "minimum_lot_width":"Minimum lot width",
        }
        grouped={}
        for rule in answer["rdp_development_rules"]:
            if rule["topic"] in labels and rule.get("value"):
                grouped.setdefault(rule["topic"],[]).append(rule)
        for topic,rules in grouped.items():
            st.markdown(f"**{labels[topic]}**")
            for rule in rules:
                conditions=f' — {"; ".join(rule.get("conditions",[]))}' if rule.get("conditions") else ""
                st.markdown(f'- {rule["value"]}{conditions} (PDF page {rule["page_number"]})')

    render_supporting_sources(answer)

    st.subheader("Important Notes")
    for note in answer["important_notes"]:
        st.markdown(f"- {note}")

def render_development_analysis(analysis: dict[str, Any]) -> None:
    from src.conversation.streamlit_adapter import (
        ASSUMPTION_PROFILE_STATUS_KEY,
        ASSUMPTION_PROFILE_UNAVAILABLE,
        ensure_property_conversation_state,
    )

    # Initial analysis is the only entry point that creates a property conversation.
    # Reruns reuse the canonical state and never rerun parcel/zoning retrieval.
    ensure_property_conversation_state(analysis, st.session_state)
    if st.session_state.get(ASSUMPTION_PROFILE_STATUS_KEY) == ASSUMPTION_PROFILE_UNAVAILABLE:
        st.warning(
            "The analysis could not be fully initialized because a required runtime "
            "component is unavailable.\n\n"
            "The verified property analysis has been preserved. "
            "Please contact the system administrator."
        )
    geometry = analysis.get("buildable_envelope")
    if geometry:
        st.markdown("### Preliminary GIS Envelope")
        st.caption(
            "GIS-based preliminary screening. Not a boundary or topographic survey, "
            "architectural drawing, permit, or approval determination."
        )
        cols = st.columns(3)
        cols[0].metric("Geometry status", geometry.get("calculation_status", "Requires Review"))
        cols[1].metric("Ground footprint", f"{geometry['estimated_ground_footprint_sqft']:,.0f} sq ft" if geometry.get("estimated_ground_footprint_sqft") is not None else "Not Calculable")
        cols[2].metric("Gross envelope", f"{geometry['estimated_total_gross_envelope_sqft']:,.0f} sq ft" if geometry.get("estimated_total_gross_envelope_sqft") is not None else "Not Calculable")
        try:
            from src.geometry.visualization import build_plotly_figure
            from src.schemas.geometry import BuildableEnvelopeResult
            st.plotly_chart(
                build_plotly_figure(BuildableEnvelopeResult.model_validate(geometry)),
                use_container_width=True,
            )
        except Exception:
            st.caption("2D geometry preview unavailable; the analysis results remain available.")
        with st.expander("Geometry assumptions and applied controls"):
            for item in geometry.get("applied_rules", []):
                st.markdown(f"- {item.get('rule_type')}: {item.get('value')} {item.get('unit')}")
            for warning in geometry.get("warnings", []):
                st.caption(warning)
    st.subheader(analysis["analysis_title"])
    left, right = st.columns(2)
    left.metric("Overall Confidence", analysis["overall_confidence"].title())
    right.metric("Status", analysis["analysis_status"].title())
    assessment = analysis.get("confidence_assessment")
    if assessment and assessment.get("public_reasons"):
        st.markdown("**Why this confidence:**")
        for reason in assessment["public_reasons"]:
            st.markdown(f"- {reason}")

    st.markdown(f"### {DEVELOPMENT_ANALYSIS_SECTIONS[0]}")
    zoning = analysis["applicable_zoning"]
    for label, key in (
        ("Base Zoning", "base_zoning"),
        ("Redevelopment Plan", "redevelopment_plan"),
        ("Subdistrict", "subdistrict"),
        ("Historic District", "historic_district"),
        ("Overlay", "overlay"),
        ("Applicable Amendments", "applicable_amendments"),
        ("Unresolved Document Issues", "unresolved_document_issues"),
    ):
        st.markdown(f"**{label}:** {_display(zoning.get(key), 'Unknown')}")
    st.markdown(
        f"**Applicable Land-Use Area:** {_display(analysis.get('selected_land_use_area'), 'Unknown')}"
    )
    st.markdown(
        f"**Land-Use Area Resolution:** {_display(analysis.get('land_use_area_resolution'), 'Unresolved').replace('_', ' ').title()}"
    )

    st.markdown(f"### {DEVELOPMENT_ANALYSIS_SECTIONS[1]}")
    for finding in analysis["potential_development"]:
        st.markdown(
            f"- **{development_finding_status_label(finding['status'])}:** {finding['finding']}"
        )

    st.markdown(f"### {DEVELOPMENT_ANALYSIS_SECTIONS[2]}")
    for finding in analysis["development_standards"]:
        value = finding.get("value")
        if isinstance(value, (list, tuple, set)):
            st.markdown(f"- **{finding['category'].replace('_', ' ').title()}:**")
            for item in value:
                st.markdown(f"  - {_display(item)}")
            st.caption(finding["finding"])
            continue
        display = (
            f"{value} {finding.get('unit') or ''}".strip()
            if value is not None
            else development_standard_status_label(finding)
        )
        st.markdown(f"- **{finding['category'].replace('_', ' ').title()}:** {display}")
        st.caption(finding["finding"])
        for condition in finding.get("conditions", []):
            st.caption(f"Condition: {condition}")

    st.markdown(f"### {DEVELOPMENT_ANALYSIS_SECTIONS[3]}")
    options_payload = analysis.get("development_options")
    options = (
        options_payload
        if isinstance(options_payload, dict)
        else build_development_options_from_analysis(analysis).model_dump(mode="json")
    )
    st.session_state[DEVELOPMENT_OPTIONS_STATE_KEY] = options
    final_scenario = render_development_options(options)
    render_preliminary_envelope_summary(
        scenario=final_scenario,
        legacy_envelope=None,
    )

    st.markdown(f"### {DEVELOPMENT_ANALYSIS_SECTIONS[4]}")
    runtime_status = analysis.get("deep_feasibility_runtime_status") or {}
    environmental = analysis.get("environmental_constraints")
    st.markdown("### Site and Environmental Constraints")
    if not environmental or not environmental.get("findings"):
        environmental_status = runtime_status.get("environmental_status", "Not Queried")
        st.caption(f"Environmental source status: {environmental_status}.")
        if environmental_status == "Not Queried":
            st.caption("Environmental sources were not queried for this analysis.")
        elif environmental_status == "Source Disabled":
            st.caption("Environmental source access is disabled by configuration.")
        elif environmental_status in {"Query Failed", "Source Unavailable"}:
            st.warning("Environmental source query did not complete; this is not a verified absence.")
    else:
        order = {
            "FEMA flood": 1, "Flood Hazard Area": 1, "Wetlands": 2,
            "Wetlands Transition Area": 2, "Waterfront Development Area": 3,
            "Coastal Regulated Area": 3, "Stormwater Review Trigger": 4,
            "Known Contaminated Sites": 5, "Local Historic District": 6,
            "Local Landmark": 6, "State Register": 6, "National Register": 6,
            "Eligible Historic Resource": 6,
        }
        for finding in sorted(
            environmental["findings"],
            key=lambda item: (order.get(item["constraint_type"], 8), item["constraint_type"]),
        ):
            st.markdown(f"**{finding['constraint_type']} — {finding['status']}**")
            st.caption(f"Finding: {finding['finding']}")
            st.caption(f"Development implication: {finding['development_implication']}")
            st.caption(f"Required confirmation: {finding['required_confirmation']}")
        if environmental.get("agency_reviews_required"):
            st.markdown("**Required agency review**")
            for review in environmental["agency_reviews_required"]:
                st.caption(review)
        for note in environmental.get("data_quality_notes", []):
            st.caption(f"Data limitation: {note}")
    st.markdown("### Comparable Planning Precedents")
    precedents = analysis.get("planning_precedents") or []
    if not precedents:
        precedent_status = runtime_status.get("precedent_status", "Not Queried")
        if precedent_status == "Configured But Empty":
            st.caption(
                "Planning precedent source is configured, but no validated "
                "precedent cases have been ingested yet."
            )
        elif precedent_status == "Verified No Match":
            st.caption("No verified comparable planning precedents matched the current filters.")
        else:
            st.caption(f"Planning precedent status: {precedent_status}.")
    else:
        summary = analysis.get("precedent_summary") or {}
        cols = st.columns(3)
        cols[0].metric("Comparable cases", summary.get("verified_comparable_cases", len(precedents)))
        cols[1].metric("Approved", summary.get("approved_cases", 0))
        cols[2].metric("Denied", summary.get("denied_cases", 0))
        for match in precedents:
            case = match["precedent_case"]
            with st.expander(
                f"{case.get('case_number') or case['case_id']} — "
                f"{case.get('address') or 'Address not verified'}"
            ):
                st.markdown(f"**Board:** {_display(case.get('board_type'))}")
                st.markdown(f"**Application type:** {_display(case.get('application_type'))}")
                st.markdown(f"**Zoning / RDP:** {_display(case.get('zoning_district'))} / {_display(case.get('redevelopment_plan'))}")
                st.markdown(f"**Final decision:** {case['final_decision_status']}")
                st.markdown(f"**Why comparable:** {_display(match.get('similarity_reasons'))}")
                st.markdown(f"**Material differences:** {_display(match.get('material_differences'))}")
                if case.get("approval_conditions"):
                    st.markdown("**Approval conditions**")
                    for condition in case["approval_conditions"]:
                        st.caption(condition["condition_text"])
    st.markdown("### Approval and Implementation Path")
    approval = analysis.get("approval_path")
    if not approval:
        st.caption(runtime_status.get(
            "approval_status",
            "Approval route cannot be finalized because required project inputs are missing.",
        ))
    else:
        st.markdown(f"**Likely project route:** {_display(approval.get('project_path_type'))}")
        if approval.get("board_route"):
            st.markdown(f"**Board route:** {approval['board_route']}")
        utility = analysis.get("utility_review") or {}
        st.caption(f"Utility review: {_display(utility.get('overall_status'))}")
        code = analysis.get("building_code_screening") or {}
        if code:
            st.warning(code.get("overall_conclusion", "Preliminary building-code review requires confirmation."))
        professionals = analysis.get("required_professionals") or []
        if professionals:
            st.markdown("**Required / likely professionals:** " + ", ".join(professionals))
        missing = analysis.get("missing_project_information") or []
        if missing:
            st.markdown("**Missing information**")
            for item in missing:
                st.caption(f"- {item}")
        for step in approval.get("steps", []):
            with st.expander(f"{step['sequence']}. {step['title']} — {step['status']}"):
                st.caption(step["description"])
                if step.get("prerequisites"):
                    st.caption("Prerequisites: " + ", ".join(step["prerequisites"]))
    st.markdown("### Financial Feasibility")
    financial = analysis.get("financial_feasibility")
    if not financial:
        st.caption("Financial assumptions not yet provided.")
        st.markdown("**Available planning metrics:** Units, GFA, approval complexity, unpriced risks")
        st.markdown("**Required inputs:**")
        required_financial_inputs = [
            item for item in runtime_status.get("missing_inputs", [])
            if item in {
                "Residential rents", "Hard cost", "Soft cost", "Vacancy",
                "Operating expenses", "Acquisition cost",
            }
        ]
        for item in required_financial_inputs:
            st.caption(f"- {item}")
        st.caption("Regional public benchmarks do not replace project rent or cost assumptions.")
    else:
        st.markdown(f"**Status:** {financial['calculation_status']}")
        st.caption(
            f"Market assumptions: {_display(financial.get('market_assumption_set_id'))} · "
            f"Cost assumptions: {_display(financial.get('cost_assumption_set_id'))}"
        )
        cols = st.columns(3)
        cols[0].metric("NOI", f"${financial['net_operating_income']:,.0f}" if financial.get("net_operating_income") is not None else "Not Calculable")
        cols[1].metric("Total development cost", f"${financial['total_development_cost']:,.0f}" if financial.get("total_development_cost") is not None else "Not Calculable")
        cols[2].metric("Yield on cost", f"{financial['yield_on_cost'] * 100:.2f}%" if financial.get("yield_on_cost") is not None else "Not Calculable")
        if financial.get("financial_risk_items"):
            st.markdown("**Financial risk items**")
            for risk in financial["financial_risk_items"]:
                st.caption(f"{risk['risk_type']}: {risk['cost_status']} — {risk['description']}")
        if financial.get("missing_inputs"):
            st.markdown("**Missing inputs**")
            for item in financial["missing_inputs"]:
                st.caption(f"- {item}")
        for warning in financial.get("warnings", []):
            st.caption(warning)
    if get_settings().admin_api_enabled:
        from src.external_sources.runtime_audit import audit_external_source_runtime

        with st.expander("External Source Diagnostics"):
            diagnostics = audit_external_source_runtime(live=False)
            st.dataframe(
                [
                    {
                        "Source": item.source_id,
                        "Configured": item.overall_status == "Configured",
                        "Enabled": item.enabled,
                        "Credential configured": item.credential_configured,
                        "Metadata reachable": item.metadata_endpoint_reachable,
                        "Mapping valid": item.field_mapping_valid,
                        "Last successful query": item.last_success,
                        "Current runtime status": item.overall_status,
                    }
                    for item in diagnostics
                ],
                hide_index=True,
                use_container_width=True,
            )
    st.markdown("### Planning Assumptions")
    conversation_state = st.session_state.get(PROPERTY_CONVERSATION_STATE_KEY)
    if conversation_state:
        from src.conversation.assumption_profiles import (
            assess_assumption_readiness,
            load_active_assumption_profile,
        )
        from src.conversation.streamlit_adapter import apply_panel_assumption_changes
        from src.schemas.conversation import DevelopmentAssumptions

        st.caption(f"Current Version: {conversation_state.get('current_version_id')}")
        st.caption(f"Baseline Version: {conversation_state.get('baseline_version_id')}")
        versions = conversation_state.get("scenario_versions") or []
        if versions:
            st.caption(f"Last Change: {versions[-1].get('change_summary', 'Baseline assumptions')}")
        current_assumptions = conversation_state.get("current_assumptions") or {}
        assumptions_model = DevelopmentAssumptions.model_validate(current_assumptions)
        try:
            active_profile, profile_errors = load_active_assumption_profile()
        except Exception as exc:
            from src.conversation.assumption_profiles import AssumptionProfileError

            if not isinstance(exc, AssumptionProfileError):
                raise
            active_profile, profile_errors = None, [
                "Planning assumption defaults are temporarily unavailable. "
                "The verified property and zoning analysis is still available. "
                "No financial or planning values have been inferred."
            ]
        readiness = assess_assumption_readiness(
            assumptions_model,
            active_profile_id=active_profile.get("assumption_set_id") if active_profile else None,
            profile_errors=profile_errors,
        )
        st.markdown(f"**Readiness:** {readiness.status}")
        if active_profile is None:
            st.caption("No completed NUIC planning assumption profile is configured.")
        else:
            from src.conversation.streamlit_adapter import apply_admin_assumption_profile

            if st.button("Load NUIC Planning Defaults"):
                patch, diff, version = apply_admin_assumption_profile(
                    st.session_state, active_profile
                )
                if version is None:
                    st.error("; ".join(patch.validation_errors))
                else:
                    st.session_state["planning_assumption_last_diff"] = diff.model_dump(mode="json")
                    st.rerun()
        for warning in readiness.warnings:
            st.warning(warning)

        st.markdown("#### Verified / Derived Property Facts")
        facts = {
            "Parcel area": (analysis.get("property_summary") or {}).get("lot_area_sqft"),
            "Lot width": (analysis.get("property_summary") or {}).get("lot_width_ft"),
            "Lot depth": (analysis.get("property_summary") or {}).get("lot_depth_ft"),
            "Zoning": (analysis.get("applicable_zoning") or {}).get("base_zoning"),
            "Maximum stories": (analysis.get("canonical_standards") or {}).get("max_stories"),
            "Maximum height": (analysis.get("canonical_standards") or {}).get("max_height_ft"),
            "Buildable footprint": (
                (analysis.get("buildable_envelope") or {}).get("estimated_ground_footprint_sqft")
            ),
            "Current GFA": (
                (analysis.get("buildable_envelope") or {}).get("estimated_total_gross_envelope_sqft")
            ),
            "Current approval path": (
                (analysis.get("approval_path") or {}).get("project_path_type")
            ),
        }
        fact_columns = st.columns(3)
        for index, (label, value) in enumerate(facts.items()):
            fact_columns[index % 3].metric(
                label,
                "Not provided" if value is None else str(value),
            )
        st.caption("Verified and derived facts are read-only and cannot be changed here.")

        def text_value(value):
            return "" if value is None else str(value)

        market = current_assumptions.get("market_assumptions") or {}
        costs = current_assumptions.get("cost_assumptions") or {}
        unit_mix = current_assumptions.get("unit_mix_percent") or {}
        with st.form("planning_assumptions_input_form"):
            st.markdown("#### Editable Planning Assumptions")
            st.caption(
                f"Source: {current_assumptions.get('source_type', 'Not provided')} · "
                f"last changed version: {current_assumptions.get('version', 1)}"
            )
            st.markdown("**Planning Program**")
            planning_efficiency = st.text_input(
                "Planning efficiency (%) — required",
                value=text_value(
                    float(current_assumptions["planning_efficiency"]) * 100
                    if current_assumptions.get("planning_efficiency") is not None else None
                ),
                help="Required for unit estimates. Enter a percentage greater than 0 and at most 100.",
            )
            average_unit_size = st.text_input(
                "Average unit size (sq ft/unit) — required",
                value=text_value(current_assumptions.get("average_unit_size_sqft")),
            )
            retail_area = st.text_input(
                "Ground-floor retail (sq ft) — optional",
                value=text_value(current_assumptions.get("ground_floor_retail_sqft")),
            )
            parking_ratio = st.text_input(
                "Parking spaces per unit — optional",
                value=text_value(current_assumptions.get("parking_spaces_per_unit")),
            )
            st.markdown("**Unit Mix (%) — required for NOI**")
            mix_columns = st.columns(4)
            mix_inputs = {
                kind: mix_columns[index].text_input(
                    label,
                    value=text_value(float(unit_mix.get(kind)) * 100 if unit_mix.get(kind) is not None else None),
                )
                for index, (kind, label) in enumerate((
                    ("studio", "Studio"),
                    ("one_bedroom", "1 bedroom"),
                    ("two_bedroom", "2 bedroom"),
                    ("three_bedroom", "3 bedroom"),
                ))
            }
            st.markdown("**Market Assumptions**")
            rent_columns = st.columns(4)
            current_rents = market.get("residential_rent_by_unit_type") or {}
            rent_inputs = {
                kind: rent_columns[index].text_input(
                    f"{label} monthly rent ($)",
                    value=text_value(current_rents.get(kind)),
                )
                for index, (kind, label) in enumerate((
                    ("studio", "Studio"),
                    ("one_bedroom", "1 bedroom"),
                    ("two_bedroom", "2 bedroom"),
                    ("three_bedroom", "3 bedroom"),
                ))
            }
            commercial_rent = st.text_input(
                "Commercial rent ($/sq ft/year) — optional",
                value=text_value(market.get("commercial_rent_per_sqft_annual")),
            )
            vacancy = st.text_input(
                "Residential vacancy (%) — required",
                value=text_value(
                    float(market["residential_vacancy_rate"]) * 100
                    if market.get("residential_vacancy_rate") is not None else None
                ),
            )
            operating_expenses = st.text_input(
                "Operating expense ratio (%) — required",
                value=text_value(
                    float(market["operating_expense_ratio"]) * 100
                    if market.get("operating_expense_ratio") is not None else None
                ),
            )
            st.markdown("**Cost Assumptions**")
            hard_cost = st.text_input(
                "Hard cost ($/gross sq ft) — required",
                value=text_value(costs.get("hard_cost_per_gross_sqft")),
            )
            soft_cost = st.text_input(
                "Soft cost (%) — required",
                value=text_value(float(costs["soft_cost_rate"]) * 100 if costs.get("soft_cost_rate") is not None else None),
            )
            contingency = st.text_input(
                "Contingency (%) — required",
                value=text_value(float(costs["contingency_rate"]) * 100 if costs.get("contingency_rate") is not None else None),
            )
            acquisition_cost = st.text_input(
                "Acquisition cost ($) — required",
                value=text_value(costs.get("acquisition_cost")),
            )
            st.markdown("**Target**")
            target_yield = st.text_input(
                "Target yield (%) — optional",
                value=text_value(
                    float(current_assumptions["target_yield"]) * 100
                    if current_assumptions.get("target_yield") is not None else None
                ),
            )
            save_assumptions = st.form_submit_button(
                "Save Assumptions and Recalculate",
                type="primary",
            )

        if save_assumptions:
            from decimal import Decimal

            def decimal_or_none(value, *, percent=False):
                cleaned = value.strip().replace(",", "")
                if not cleaned:
                    return None
                parsed = Decimal(cleaned)
                return parsed / Decimal(100) if percent else parsed

            changes = {
                "planning_efficiency": decimal_or_none(planning_efficiency, percent=True),
                "average_unit_size_sqft": decimal_or_none(average_unit_size),
                "ground_floor_retail_sqft": decimal_or_none(retail_area),
                "parking_spaces_per_unit": decimal_or_none(parking_ratio),
                "market_assumptions.commercial_rent_per_sqft_annual": decimal_or_none(commercial_rent),
                "market_assumptions.residential_vacancy_rate": decimal_or_none(vacancy, percent=True),
                "market_assumptions.operating_expense_ratio": decimal_or_none(operating_expenses, percent=True),
                "cost_assumptions.hard_cost_per_gross_sqft": decimal_or_none(hard_cost),
                "cost_assumptions.soft_cost_rate": decimal_or_none(soft_cost, percent=True),
                "cost_assumptions.contingency_rate": decimal_or_none(contingency, percent=True),
                "cost_assumptions.acquisition_cost": decimal_or_none(acquisition_cost),
                "target_yield": decimal_or_none(target_yield, percent=True),
            }
            parsed_mix = {
                kind: decimal_or_none(value, percent=True)
                for kind, value in mix_inputs.items() if value.strip()
            }
            parsed_rents = {
                kind: decimal_or_none(value)
                for kind, value in rent_inputs.items() if value.strip()
            }
            if parsed_mix:
                changes["unit_mix_percent"] = parsed_mix
            if parsed_rents:
                changes["market_assumptions.residential_rent_by_unit_type"] = parsed_rents
            changes = {
                field: value for field, value in changes.items()
                if value is not None or _display(current_assumptions).find(field) >= 0
            }
            patch, diff, version = apply_panel_assumption_changes(
                st.session_state, changes
            )
            if version is None:
                st.error("; ".join(patch.validation_errors))
            else:
                st.session_state["planning_assumption_last_diff"] = diff.model_dump(mode="json")
                st.rerun()

        st.markdown("#### Minimum Inputs Needed")
        labels = {
            "planning_efficiency": "planning efficiency",
            "average_unit_size_sqft": "average unit size",
            "unit_mix_percent": "unit mix",
            "market_assumptions.residential_rent_by_unit_type": "rents by unit type",
            "market_assumptions.residential_vacancy_rate": "vacancy",
            "market_assumptions.operating_expense_ratio": "operating expenses",
            "cost_assumptions.hard_cost_per_gross_sqft": "hard cost",
            "cost_assumptions.soft_cost_rate": "soft cost",
            "cost_assumptions.contingency_rate": "contingency",
            "cost_assumptions.acquisition_cost": "acquisition cost",
        }
        groups = (
            ("To estimate units", {"planning_efficiency", "average_unit_size_sqft"}),
            ("To estimate NOI", {
                "unit_mix_percent", "market_assumptions.residential_rent_by_unit_type",
                "market_assumptions.residential_vacancy_rate",
                "market_assumptions.operating_expense_ratio",
            }),
            ("To estimate TDC", {
                "cost_assumptions.hard_cost_per_gross_sqft",
                "cost_assumptions.soft_cost_rate",
                "cost_assumptions.contingency_rate",
                "cost_assumptions.acquisition_cost",
            }),
        )
        for heading, fields in groups:
            missing = [labels[field] for field in readiness.required_missing_fields if field in fields]
            if missing:
                st.markdown(f"**{heading}:** " + ", ".join(missing))
        st.markdown("#### Inputs Requiring Professional Confirmation")
        st.caption(
            "Utility capacity · final construction type · design-grade GFA · "
            "contractor estimate · broker/appraisal rent · environmental allowance"
        )
        last_diff = st.session_state.get("planning_assumption_last_diff")
        if last_diff:
            with st.expander("Before / After"):
                for field, values in last_diff.get("changed_assumptions", {}).items():
                    st.caption(
                        f"{field}: {values.get('before', 'Not provided')} → "
                        f"{values.get('after', 'Not provided')}"
                    )
        if get_settings().admin_api_enabled:
            with st.expander("Developer Details"):
                st.json(current_assumptions)
        st.caption("Chat and panel changes use the same apply_assumption_patch pipeline.")
        history_columns = st.columns(2)
        if history_columns[0].button("Undo Last Change", key="conversation_undo"):
            from src.conversation.service import undo_last_assumption_change
            from src.schemas.conversation import PropertyConversationState
            restored = undo_last_assumption_change(PropertyConversationState.model_validate(conversation_state))
            st.session_state[PROPERTY_CONVERSATION_STATE_KEY] = restored.model_dump(mode="json")
            st.rerun()
        if history_columns[1].button("Reset to Baseline", key="conversation_reset"):
            from src.conversation.service import reset_to_baseline_assumptions
            from src.schemas.conversation import PropertyConversationState
            restored = reset_to_baseline_assumptions(PropertyConversationState.model_validate(conversation_state))
            st.session_state[PROPERTY_CONVERSATION_STATE_KEY] = restored.model_dump(mode="json")
            st.rerun()
        with st.expander("Version History"):
            for version in versions:
                st.caption(f"Version {version.get('version_number')}: {version.get('change_summary')}")
    else:
        st.caption("A canonical property conversation state will be created for conversational assumption editing.")
    render_development_risks(
        analysis=analysis,
        scenario=final_scenario,
    )

    st.markdown(f"### {DEVELOPMENT_ANALYSIS_SECTIONS[5]}")
    if analysis["sources"]:
        _render_development_supporting_sources(analysis["sources"])
    else:
        st.caption("No verified supporting source is currently available.")
    st.warning(analysis["disclaimer"])


def _render_development_supporting_sources(sources: list[dict[str, Any]]) -> None:
    """Render web sections fully while preserving standard source citations."""
    web_sources = [
        source
        for source in sources
        if source.get("display_mode") == "Full Applicable Web Section"
    ]
    standard_sources = [
        source
        for source in sources
        if source.get("display_mode") != "Full Applicable Web Section"
    ]

    if web_sources:
        _render_non_rdp_full_supporting_sources(web_sources)

    for source in standard_sources:
        label = source["document"]
        if source.get("section"):
            label += f" — {source['section']}"
        if source.get("page"):
            label += f" — page {source['page']}"
        st.markdown(f"- {label}")
        supporting_excerpt = (
            source.get("normalized_table_excerpt") or source.get("excerpt")
        )
        if supporting_excerpt:
            st.caption(supporting_excerpt)


def _render_non_rdp_full_supporting_sources(sources: list[dict[str, Any]]) -> None:
    """Render offline reconstructed web text as plain, non-linking content."""
    current_group = None
    for index, source in enumerate(sources):
        group = source.get("source_group")
        if group and group != current_group:
            st.markdown(f"#### {group}")
            current_group = group
        title = str(source.get("document") or "Official source")
        section_title = source.get("section_title") or source.get("section")
        with st.expander(str(section_title or title), expanded=index == 0):
            st.write(title)
            for heading, value in (
                ("Publisher", source.get("publisher")),
                ("Authority", source.get("authority_role")),
                ("Chapter", source.get("chapter")),
                ("Article", source.get("article")),
                ("Section", section_title),
                ("Valid as of", source.get("valid_as_of")),
                ("Verification Status", source.get("verification_status")),
            ):
                if value:
                    st.markdown(f"**{heading}:**")
                    st.write(str(value))
            if source.get("supports"):
                st.markdown("**Supports:**")
                st.write(", ".join(source["supports"]))
            st.markdown("**Applicable Source Content:**")
            st.text(source.get("full_applicable_content") or "Source content is unavailable.")


LOOKUP_FOLLOWUP_SUGGESTIONS = (
    "What is the base zoning?",
    "Which regulatory documents apply?",
    "Does a redevelopment plan apply?",
    "Are there unresolved overlay or historic checks?",
)
RULE_FOLLOWUP_SUGGESTIONS = (
    "How many stories are allowed?",
    "What uses are permitted?",
    "What parking rules apply?",
    "Would a variance likely be required?",
)
FEASIBILITY_FOLLOWUP_SUGGESTIONS = (
    "How can I build more units here?",
    "Can I use the Affordable Housing Overlay?",
    "Would I have to go to the Planning Board?",
    "Would a variance be required?",
    "What if I include affordable units?",
    "How much parking would be required?",
    "Which option gives the best value?",
)


def render_property_conversation_section(analysis: dict[str, Any] | None) -> None:
    """Render one inline conversation between sources and deep feasibility."""
    from src.conversation.streamlit_adapter import (
        ERROR_KEY, PROCESSING_KEY, ensure_property_conversation_state,
        handle_property_followup_submission, load_canonical_state,
        validate_conversation_state_readiness,
    )

    current_property = load_current_property_state(st.session_state)
    conversation_analysis = analysis or (
        conversation_projection(current_property) if current_property and current_property.lookup_ready else None
    )
    if conversation_analysis:
        ensure_property_conversation_state(conversation_analysis, st.session_state)
    with st.container(key="property_conversation_inline_container"):
        st.header("Inquire About This Property")
        st.caption("Ask a follow-up about the current property or change a planning assumption.")
        columns = st.columns(3)
        selected_prompt = None
        suggestions = list(LOOKUP_FOLLOWUP_SUGGESTIONS)
        if current_property and current_property.rules_ready:
            suggestions.extend(RULE_FOLLOWUP_SUGGESTIONS)
        if current_property and current_property.feasibility_ready:
            suggestions.extend(FEASIBILITY_FOLLOWUP_SUGGESTIONS)
        for index, suggestion in enumerate(suggestions):
            if columns[index % 3].button(
                suggestion, key=f"property_followup_suggestion_{index}"
            ):
                selected_prompt = suggestion

        state = load_canonical_state(st.session_state)
        readiness = validate_conversation_state_readiness(state)
        conversation_ready = bool(current_property and current_property.lookup_ready)
        if current_property and not current_property.rules_ready:
            st.info("Property lookup is ready; detailed regulatory rule extraction is still pending.")
        if not conversation_ready:
            st.warning("Property lookup is not ready. Analyze an address with at least one zoning or historic context result.")
        with st.form("property_followup_inline_form", clear_on_submit=True):
            manual_prompt = st.text_input(
                "Ask a follow-up or change a planning assumption",
                key="property_followup_inline_input",
                disabled=not conversation_ready or st.session_state.get(PROCESSING_KEY, False),
            )
            submitted = st.form_submit_button("Send", disabled=not conversation_ready)
        prompt = selected_prompt or (manual_prompt if submitted else None)
        if prompt:
            try:
                with st.spinner("Analyzing this property follow-up..."):
                    handle_property_followup_submission(prompt, st.session_state)
            except Exception:
                LOGGER.exception("Property follow-up failed")

        if st.session_state.get(ERROR_KEY):
            st.error(st.session_state[ERROR_KEY])
        state = load_canonical_state(st.session_state)
        history = state.chat_history if state else []
        latest = history[-2:] if len(history) >= 2 else history
        for item in latest:
            with st.chat_message(item.get("role", "assistant")):
                st.markdown(item.get("content", ""))
        previous = history[:-2] if len(history) >= 2 else []
        if previous:
            with st.expander("Previous questions and answers"):
                for item in previous:
                    st.markdown(f"**{item.get('role', 'assistant').title()}:** {item.get('content', '')}")


def _scenario_assumption(value: float, units: str, note: str) -> ScenarioNumericInput:
    return ScenarioNumericInput(
        value=Decimal(str(value)),
        units=units,
        status=ScenarioInputStatus.USER_ASSUMPTION,
        origin=ScenarioInputOrigin.USER_ASSUMPTION,
        note=note,
    )


def default_development_scenario_assumptions() -> DevelopmentScenarioAssumptions:
    """UI-only editable defaults; the service and calculator have no hidden defaults."""
    return DevelopmentScenarioAssumptions(
        planning_efficiency_pct=_scenario_assumption(80, "%", "UI planning default."),
        average_unit_size_sqft=_scenario_assumption(750, "sqft/unit", "UI planning default."),
        ground_floor_nonresidential_sqft=_scenario_assumption(0, "sqft", "UI planning default."),
        parking_area_sqft=_scenario_assumption(0, "sqft", "UI planning default."),
        other_nonresidential_sqft=_scenario_assumption(0, "sqft", "UI planning default."),
        parking_spaces_per_unit=_scenario_assumption(1, "spaces/unit", "UI planning default."),
        average_floor_to_floor_height_ft=_scenario_assumption(10, "ft/story", "UI planning default."),
        apply_rectangular_setback_estimate=False,
        assumed_average_floor_plate_sqft=None,
        assumed_floor_plate_pct_of_lot=None,
    )


def development_scenario_property_context_id(analysis: dict[str, Any]) -> str:
    summary = analysis.get("property_summary") or {}
    document_ids = sorted({
        str(item["document_id"])
        for item in analysis.get("sources", [])
        if item.get("document_id")
    })
    return "|".join((
        str(summary.get("normalized_address") or ""),
        str(summary.get("block") or ""),
        str(summary.get("lot") or ""),
        ",".join(document_ids),
    ))


def initialize_development_scenario_state(
    *, defaults: DevelopmentScenarioAssumptions, property_context_id: str
) -> None:
    """Initialize aggregate and widget state before any scenario widget is created."""
    if st.session_state.get(SCENARIO_PROPERTY_CONTEXT_KEY) != property_context_id:
        clear_development_scenario_state()
        st.session_state[SCENARIO_PROPERTY_CONTEXT_KEY] = property_context_id
    st.session_state.setdefault(
        SCENARIO_ASSUMPTIONS_STATE_KEY, defaults.model_dump(mode="json")
    )
    widget_defaults = {
        "scenario_stories": None,
        "planning_efficiency_pct": 80.0,
        "average_unit_size_sqft": 750.0,
        "ground_floor_nonresidential_sqft": 0.0,
        "parking_area_sqft": 0.0,
        "other_nonresidential_sqft": 0.0,
        "parking_spaces_per_unit": 1.0,
        "average_floor_to_floor_height_ft": 10.0,
        "apply_rectangular_setback_estimate": False,
        "footprint_basis": "Use verified envelope when available",
        "assumed_average_floor_plate_sqft": None,
        "assumed_floor_plate_pct_of_lot": None,
    }
    for name, value in widget_defaults.items():
        st.session_state.setdefault(SCENARIO_WIDGET_KEYS[name], value)


def render_scenario_eligibility(
    scenario: dict[str, Any], *, target: Any = None
) -> None:
    """Render the calculator's typed checks without recreating eligibility logic."""
    target = target or st
    eligibility = scenario.get("lot_eligibility") or {}
    checks = eligibility.get("checks") or {}
    if not checks:
        return

    def display_value(value: Any, units: str | None, missing: str) -> str:
        if value is None:
            return missing
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            numeric = f"{value:,.2f}".rstrip("0").rstrip(".")
            return f"{numeric} {units or ''}".strip()
        try:
            numeric = Decimal(str(value))
            rendered = f"{numeric:,.2f}".rstrip("0").rstrip(".")
            return f"{rendered} {units or ''}".strip()
        except (InvalidOperation, TypeError, ValueError):
            return str(value)

    rows = []
    for check in checks.values():
        units = check.get("units")
        actual = display_value(
            check.get("actual_value"), units, "Requires review"
        )
        required = display_value(
            check.get("required_value"), units, "Requires review"
        )
        actual_sources = [
            item.get("source_index") or item.get("document_id")
            for item in check.get("actual_source_refs", [])
        ]
        rule_sources = [
            item.get("source_index") or item.get("document_id")
            for item in check.get("requirement_source_refs", [])
        ]
        provenance = []
        if actual_sources:
            provenance.append("Actual source: " + ", ".join(actual_sources))
        if rule_sources:
            provenance.append("Rule source: " + ", ".join(rule_sources))
        rows.append({
            "Requirement": check["name"],
            "Actual / Scenario": actual,
            "Required Standard": required,
            "Result": check["status"].replace("_", " ").title(),
            "Notes": " ".join(
                item for item in [check.get("reason"), *provenance] if item
            ),
        })
    target.dataframe(
        pd.DataFrame(rows), hide_index=True, use_container_width=True
    )


def render_development_risks(
    *, analysis: dict[str, Any], scenario: dict[str, Any] | None
) -> None:
    """Render only decision-relevant risks from the final canonical scenario."""
    st.markdown("#### Key Risks")
    st.info(HUMAN_REVIEW_MESSAGE)
    template_payload = analysis.get("scenario_inputs")
    if not template_payload:
        st.warning(
            "Canonical parcel and regulatory inputs are not available for a "
            "decision-grade risk review."
        )
        return
    inputs = DevelopmentScenarioInputs.model_validate(template_payload)
    final_result = (
        DevelopmentScenarioResult.model_validate(scenario) if scenario else None
    )
    risks = decision_maker_risks(
        build_development_risks(
            inputs=inputs,
            result=final_result,
            geospatial_status=analysis.get("geospatial_verification"),
        )
    )
    if not risks:
        st.success(
            "No additional decision-level blockers were identified from the final "
            "scenario state. Required professional and municipal review still applies."
        )
        return
    for risk in risks:
        st.markdown(f"**{risk.title}**")
        st.write(risk.message)
        st.caption(f"Resolution: {risk.resolution}")
        if risk.affected_outputs:
            st.caption("Affected outputs: " + ", ".join(risk.affected_outputs))


def resolve_current_scenario_id(
    conversation_state: dict[str, Any] | None,
    development_analysis: dict[str, Any],
) -> str:
    """Resolve the canonical scenario without relying on a presentation widget."""
    available = {"conservative", "maximum_by_right", "upside"}
    candidates = (
        (conversation_state or {}).get("current_scenario_id"),
        development_analysis.get("selected_option_id"),
        (development_analysis.get("comparison") or {}).get("recommended_option_id"),
        "conservative",
    )
    return next(value for value in candidates if value in available)


def render_development_options(
    options: dict[str, Any],
) -> dict[str, Any] | None:
    st.markdown("#### Development Options")
    st.warning(
        "These are preliminary planning scenarios, not municipal development rights."
    )
    st.caption(
        "Estimated unit counts depend on the verified rules and assumptions shown. "
        "Architect, planner, engineering, zoning, legal, and municipal review are "
        "required before acquisition or design decisions."
    )
    option_keys = ("conservative", "maximum_by_right", "upside")
    by_id = {options[key]["option_id"]: options[key] for key in option_keys}
    selected_id = resolve_current_scenario_id(
        st.session_state.get(PROPERTY_CONVERSATION_STATE_KEY),
        options,
    )
    tabs = st.tabs([by_id[option_id]["title"] for option_id in by_id])
    for tab, option_id in zip(tabs, by_id):
        option = by_id[option_id]
        with tab:
            st.markdown(f"##### {option['title']}")
            st.markdown(
                f"**Status:** {option['status'].replace('_', ' ').title()}"
            )
            st.markdown(
                f"**Approval risk:** {option['approval_risk'].replace('_', ' ').title()}"
            )
            st.markdown(
                f"**Recommended:** {'Yes' if option['recommended'] else 'No'}"
            )
            story_range = option.get("story_range")
            st.markdown(
                f"- **Stories:** "
                f"{story_range[0]}–{story_range[1]}" if story_range
                else "- **Stories:** Not calculable"
            )
            representative = option.get("representative_result") or {}
            calculations = representative.get("calculations") or {}
            footprint = calculations.get("buildable_footprint") or {}
            height = calculations.get("height_check") or {}
            open_space = calculations.get("required_open_space") or {}
            st.markdown(
                f"- **Estimated height:** "
                f"{height.get('value')} {height.get('units') or ''}".strip()
                if height.get("value") is not None
                else "- **Estimated height:** Not calculable"
            )
            st.markdown(
                f"- **Footprint basis:** "
                f"{footprint.get('basis') or 'Requires verification'}"
            )
            for label, key, units in (
                ("Footprint range", "footprint_range_sqft", "sq ft"),
                ("Gross floor area range", "gross_floor_area_range_sqft", "sq ft"),
                ("Net residential area range", "net_residential_area_range_sqft", "sq ft"),
                ("Estimated unit range", "unit_range", "units"),
                ("Required parking range", "parking_range", "spaces"),
            ):
                value = option.get(key)
                display = (
                    f"{float(value[0]):,.0f}–{float(value[1]):,.0f} {units}"
                    if value else "Not calculable"
                )
                st.markdown(f"- **{label}:** {display}")
            st.markdown(
                f"- **Open-space status:** "
                f"{open_space.get('status', 'requires_review').replace('_', ' ').title()}"
            )
            if option.get("controlling_constraints"):
                st.markdown(
                    "- **Controlling constraints:** "
                    + "; ".join(option["controlling_constraints"])
                )
            if option.get("unresolved_items"):
                st.markdown(
                    "- **Missing verification:** "
                    + "; ".join(option["unresolved_items"])
                )
            option_risks = [
                *option.get("exceeds_verified_limits", []),
                *option.get("unresolved_items", []),
            ]
            st.markdown(
                "- **Option-specific risks:** "
                + (
                    "; ".join(dict.fromkeys(option_risks))
                    if option_risks
                    else "None identified"
                )
            )
            with st.expander("Assumptions used", expanded=False):
                for assumption in option.get("assumptions_used", []):
                    st.markdown(f"- {assumption}")
                st.caption(
                    "Every value above is a planning assumption, not a zoning rule."
                )
            with st.expander("Required reviews and supporting sources", expanded=False):
                for review in option.get("required_reviews", []):
                    st.markdown(f"- {review}")
                for source in option.get("source_refs", []):
                    locator = "Applicable regulatory source"
                    if source.get("section_id"):
                        locator += f" — {source['section_id']}"
                    if source.get("page_number"):
                        locator += f" — page {source['page_number']}"
                    st.caption(locator)
            if option_id == "upside":
                st.warning(
                    "The upside scenario must not be interpreted as permitted unless "
                    "the identified approval, bonus, or variance pathway is "
                    "independently verified."
                )
                if option["status"] == "unsupported_not_recommended":
                    st.info(
                        "No source-supported bonus, conditional tier, variance "
                        "pathway, or other legal mechanism has been identified for "
                        "additional development intensity."
                    )
    selected = by_id[selected_id]
    st.session_state["option_comparison"] = options["comparison"]
    st.session_state["preliminary_option_summary"] = {
        "option_id": selected_id,
        "status": selected["status"],
    }
    return selected.get("representative_result")


def render_preliminary_envelope_summary(
    *,
    scenario: dict[str, Any] | None,
    legacy_envelope: dict[str, Any] | None,
) -> None:
    summary = build_preliminary_envelope_summary(
        scenario_result=scenario,
        legacy_envelope=legacy_envelope,
    )
    st.markdown("#### Current Preliminary Envelope")
    selected = st.session_state.get("preliminary_option_summary") or {}
    if selected:
        st.markdown(
            f"**Selected scenario:** "
            f"{selected.get('option_id', '').replace('_', ' ').title()}"
        )
        st.markdown(
            f"**Status:** {selected.get('status', '').replace('_', ' ').title()}"
        )
    assumption_based = summary.footprint_status == "assumption_based_estimate"
    footprint_label = "Planning footprint" if assumption_based else "Buildable footprint"
    footprint_value = (
        f"{summary.footprint_value_sqft:,.0f} sq ft"
        if summary.footprint_value_sqft is not None
        else summary.footprint_status.replace("_", " ").title()
    )
    st.markdown(f"- **{footprint_label}:** {footprint_value}")
    if summary.footprint_basis:
        st.caption(f"Basis: {summary.footprint_basis}")
    gfa_value = (
        f"{summary.gross_floor_area_sqft:,.0f} sq ft"
        if summary.gross_floor_area_sqft is not None
        else summary.gross_floor_area_status.replace("_", " ").title()
    )
    st.markdown(f"- **Potential gross floor area:** {gfa_value}")
    if summary.gross_floor_area_basis:
        st.caption(f"Basis: {summary.gross_floor_area_basis}")
    unit_value = (
        f"{summary.estimated_units:,} units"
        if summary.estimated_units is not None
        else "Requires review"
    )
    st.markdown(f"- **Estimated unit capacity:** {unit_value}")
    if summary.estimated_units_basis:
        st.caption(f"Basis: {summary.estimated_units_basis}")
    if summary.scenario_height_ft is not None:
        st.markdown(
            f"- **Estimated scenario height:** "
            f"{summary.scenario_height_ft:,.0f} ft"
        )
        if summary.height_status:
            st.caption(
                "Within verified maximum"
                if summary.height_status == "pass"
                else summary.height_status.replace("_", " ").title()
            )
    if assumption_based:
        st.warning(
            "This scenario uses a user-assumed floor plate and is not a verified "
            "by-right development envelope."
        )
    st.caption("This is a planning estimate, not an approved unit count.")


def render_development_scenario_calculator(
    analysis: dict[str, Any],
) -> dict[str, Any] | None:
    """Recalculate from the existing verified input template without retrieval."""
    st.markdown("#### Development Scenario Calculator")
    st.caption(
        "Adjust planning assumptions below. These controls recalculate locally from "
        "the verified parcel and rule inputs already shown; they do not rerun retrieval."
    )
    verified_facts_container = st.container()
    verified_rules_container = st.container()
    eligibility_container = st.container()
    assumptions_container = st.container()
    results_container = st.container()
    review_container = st.container()
    verified_facts_container.markdown("##### Verified Parcel Facts")
    verified_rules_container.markdown("##### Verified Regulatory Standards")
    eligibility_container.markdown("##### Eligibility and Constraints")
    assumptions_container.markdown("##### Planning assumptions")
    results_container.markdown("##### Scenario Results")
    review_container.markdown("##### Disclaimer / Review Items")
    review_container.warning(
        "This is a planning estimate, not an approved unit count. Missing or unresolved "
        "requirements may reduce actual development capacity."
    )
    review_container.caption(
        "Final development capacity may be affected by site plan review, design "
        "requirements, fire and building codes, accessibility, circulation, utilities, "
        "environmental conditions, agency approvals, and other property-specific constraints."
    )
    template_payload = analysis.get("scenario_inputs")
    if not template_payload:
        verified_facts_container.info(
            "Verified scenario inputs are not available for this analysis."
        )
        results_container.info("Scenario Results: Blocked")
        review_container.warning(
            "This is a planning estimate, not an approved unit count."
        )
        return

    template = DevelopmentScenarioInputs.model_validate(template_payload)
    initialize_development_scenario_state(
        defaults=default_development_scenario_assumptions(),
        property_context_id=development_scenario_property_context_id(analysis),
    )
    verified_items = {
        "Lot area": template.parcel.lot_area_sqft,
        "Lot width": template.parcel.lot_width_ft,
        "Lot depth": template.parcel.lot_depth_ft,
    }
    for label, item in verified_items.items():
        value = (
            f"{item.value} {item.units or ''}".strip()
            if item.value is not None
            else item.status.value.replace("_", " ").title()
        )
        origin = (
            "Verified regulation"
            if item.origin is ScenarioInputOrigin.REGULATORY_RULE
            and item.status is ScenarioInputStatus.VERIFIED
            else "Verified parcel fact"
            if item.origin is ScenarioInputOrigin.PARCEL_FACT
            and item.status is ScenarioInputStatus.VERIFIED
            else item.status.value.replace("_", " ").title()
        )
        verified_facts_container.markdown(f"- **{label}:** {value} — {origin}")
        for ref in item.source_refs:
            locator = ref.document_id
            if ref.section_id:
                locator += f", section {ref.section_id}"
            if ref.page_number:
                locator += f", page {ref.page_number}"
            verified_facts_container.caption(f"Source: {locator}")

    regulatory_items = {
        "Minimum lot area": template.rules.minimum_lot_area_sqft,
        "Minimum lot width": template.rules.minimum_lot_width_ft,
        "Minimum lot depth": template.rules.minimum_lot_depth_ft,
        "Maximum lot coverage": template.rules.max_lot_coverage_pct,
        "Maximum stories": template.rules.max_stories,
        "Maximum height": template.rules.max_height_ft,
        "FAR": template.rules.far,
    }
    for label, item in regulatory_items.items():
        value = (
            f"{item.value} {item.units or ''}".strip()
            if item.value is not None
            else "Not regulated by the governing provision"
            if item.status is ScenarioInputStatus.NOT_APPLICABLE
            else item.status.value.replace("_", " ").title()
        )
        verified_rules_container.markdown(f"- **{label}:** {value} — Verified regulation")
        for ref in item.source_refs:
            locator = ref.document_id
            if ref.section_id:
                locator += f", section {ref.section_id}"
            if ref.page_number:
                locator += f", page {ref.page_number}"
            verified_rules_container.caption(f"Source: {locator}")
    density = template.rules.density_limit
    density_value = (
        "Not regulated by the governing provision"
        if density.status is ScenarioInputStatus.NOT_APPLICABLE
        else f"{density.rate} ({density.basis})"
        if density.rate is not None
        else density.status.value.replace("_", " ").title()
    )
    verified_rules_container.markdown(f"- **Density:** {density_value}")
    building = template.rules.building_type
    building_value = (
        building.value
        if building.status is ScenarioInputStatus.VERIFIED
        else building.status.value.replace("_", " ").title()
    )
    verified_rules_container.markdown(f"- **Building Type / Form:** {building_value}")
    verified_geometry_available = (
        template.parcel.parcel_shape_status == "rectangular"
        and template.parcel.lot_width_ft.status is ScenarioInputStatus.VERIFIED
        and template.parcel.lot_depth_ft.status is ScenarioInputStatus.VERIFIED
        and all(
            item.status is ScenarioInputStatus.VERIFIED
            for item in (
                template.rules.setbacks.front_ft,
                template.rules.setbacks.rear_ft,
                template.rules.setbacks.side_left_ft,
                template.rules.setbacks.side_right_ft,
            )
        )
    )
    if (
        template.rules.max_lot_coverage_pct.status
        is ScenarioInputStatus.NOT_APPLICABLE
        and not verified_geometry_available
    ):
        assumptions_container.info(
            "A verified geometry-based footprint is not yet available. Enter a "
            "planning floor-plate assumption to calculate a preliminary scenario."
        )

    with assumptions_container.form(key=SCENARIO_FORM_KEY, clear_on_submit=False):
        scenario_stories = st.number_input(
            "Scenario stories — user assumption",
            min_value=1, step=1,
            placeholder="Leave blank to derive from verified maximum stories",
            key=SCENARIO_WIDGET_KEYS["scenario_stories"],
        )
        efficiency = st.number_input(
            "Planning efficiency (%) — user assumption",
            min_value=1.0, max_value=100.0, step=1.0,
            placeholder="Required; for example, 80",
            key=SCENARIO_WIDGET_KEYS["planning_efficiency_pct"],
        )
        unit_size = st.number_input(
            "Average unit size (sq ft/unit) — user assumption",
            min_value=1.0, step=25.0,
            placeholder="Required; for example, 750",
            key=SCENARIO_WIDGET_KEYS["average_unit_size_sqft"],
        )
        nonresidential = st.number_input(
            "Ground-floor nonresidential area (sq ft) — user assumption",
            min_value=0.0, step=100.0,
            placeholder="Required; enter 0 when none is assumed",
            key=SCENARIO_WIDGET_KEYS["ground_floor_nonresidential_sqft"],
        )
        parking_area = st.number_input(
            "Parking / mechanical deduction (sq ft) — user assumption",
            min_value=0.0, step=100.0,
            key=SCENARIO_WIDGET_KEYS["parking_area_sqft"],
        )
        other_nonresidential = st.number_input(
            "Other nonresidential deduction (sq ft) — user assumption",
            min_value=0.0, step=100.0,
            key=SCENARIO_WIDGET_KEYS["other_nonresidential_sqft"],
        )
        parking_per_unit = st.number_input(
            "Scenario parking spaces per unit — user assumption",
            min_value=0.0, step=0.1,
            key=SCENARIO_WIDGET_KEYS["parking_spaces_per_unit"],
        )
        floor_height = st.number_input(
            "Average floor-to-floor height (ft) — user assumption",
            min_value=0.1, step=0.5,
            help="Leave blank to omit the planning height estimate.",
            key=SCENARIO_WIDGET_KEYS["average_floor_to_floor_height_ft"],
        )
        apply_setbacks = st.checkbox(
            "Apply rectangular setback estimate when all geometry safeguards pass",
            key=SCENARIO_WIDGET_KEYS["apply_rectangular_setback_estimate"],
        )
        footprint_basis = st.selectbox(
            "Footprint basis",
            (
                "Use verified envelope when available",
                "Enter assumed average floor plate",
                "Enter assumed floor plate percentage",
            ),
            key=SCENARIO_WIDGET_KEYS["footprint_basis"],
        )
        assumed_floor_plate = st.number_input(
            "Assumed average floor plate (sq ft) — user planning assumption",
            min_value=1.0,
            step=100.0,
            value=None,
            disabled=footprint_basis != "Enter assumed average floor plate",
            help=(
                "Use this only for preliminary planning when a verified geometry-based "
                "building envelope is not yet available. This is not a zoning entitlement."
            ),
            key=SCENARIO_WIDGET_KEYS["assumed_average_floor_plate_sqft"],
        )
        assumed_floor_plate_pct = st.number_input(
            "Assumed average floor plate (% of lot) — user planning assumption",
            min_value=0.01,
            max_value=100.0,
            step=1.0,
            value=None,
            disabled=footprint_basis != "Enter assumed floor plate percentage",
            help=(
                "Use this only for preliminary planning when a verified geometry-based "
                "building envelope is not yet available. This is not a zoning entitlement."
            ),
            key=SCENARIO_WIDGET_KEYS["assumed_floor_plate_pct_of_lot"],
        )
        submitted = st.form_submit_button("Recalculate scenario")

    result_to_render = None
    if submitted:
        if efficiency is None or unit_size is None or nonresidential is None:
            assumptions_container.error(
                "Planning efficiency, average unit size, and ground-floor "
                "nonresidential area are required user assumptions."
            )
            return
        try:
            assumptions = DevelopmentScenarioAssumptions(
                planning_efficiency_pct=_scenario_assumption(
                    efficiency, "%", "User-entered planning efficiency."
                ),
                average_unit_size_sqft=_scenario_assumption(
                    unit_size, "sqft/unit", "User-entered average unit size."
                ),
                ground_floor_nonresidential_sqft=_scenario_assumption(
                    nonresidential, "sqft", "User-entered ground-floor deduction."
                ),
                scenario_stories=(
                    _scenario_assumption(
                        scenario_stories, "stories", "User-entered scenario stories."
                    )
                    if scenario_stories is not None
                    else None
                ),
                parking_area_sqft=_scenario_assumption(
                    parking_area, "sqft", "User-entered parking/mechanical deduction."
                ),
                other_nonresidential_sqft=_scenario_assumption(
                    other_nonresidential, "sqft", "User-entered other deduction."
                ),
                parking_spaces_per_unit=_scenario_assumption(
                    parking_per_unit, "spaces/unit", "User-entered parking scenario."
                ),
                average_floor_to_floor_height_ft=_scenario_assumption(
                    floor_height, "ft/story", "User-entered planning floor height."
                ),
                apply_rectangular_setback_estimate=apply_setbacks,
                assumed_average_floor_plate_sqft=(
                    _scenario_assumption(
                        assumed_floor_plate, "sqft",
                        "User-entered planning floor plate; requires verification."
                    )
                    if footprint_basis == "Enter assumed average floor plate"
                    and assumed_floor_plate is not None
                    else None
                ),
                assumed_floor_plate_pct_of_lot=(
                    _scenario_assumption(
                        assumed_floor_plate_pct, "%",
                        "User-entered planning floor-plate percentage; requires verification."
                    )
                    if footprint_basis == "Enter assumed floor plate percentage"
                    and assumed_floor_plate_pct is not None
                    else None
                ),
            )
            scenario_inputs = template.model_copy(update={"assumptions": assumptions})
            result = calculate_development_scenario(scenario_inputs)
        except (ValidationError, ValueError) as exc:
            assumptions_container.error(
                "Please review the planning assumptions and correct the highlighted values."
            )
            with assumptions_container.expander("Validation details"):
                assumptions_container.json(
                    exc.errors()
                    if isinstance(exc, ValidationError)
                    else {"message": str(exc)}
                )
            return
        st.session_state[SCENARIO_ASSUMPTIONS_STATE_KEY] = assumptions.model_dump(
            mode="json"
        )
        st.session_state[SCENARIO_RESULT_STATE_KEY] = result.model_dump(mode="json")
        result_to_render = result.model_dump(mode="json")
        st.session_state["scenario_warnings"] = result.warnings
        st.session_state["scenario_calculation_details"] = {
            key: item.model_dump(mode="json")
            for key, item in result.calculations.items()
        }

    scenario = result_to_render or st.session_state.get(SCENARIO_RESULT_STATE_KEY) or analysis.get(
        "development_scenario"
    )
    if not scenario:
        saved_assumptions = DevelopmentScenarioAssumptions.model_validate(
            st.session_state[SCENARIO_ASSUMPTIONS_STATE_KEY]
        )
        scenario = calculate_development_scenario(
            template.model_copy(update={"assumptions": saved_assumptions})
        ).model_dump(mode="json")
    if not scenario:
        return None
    render_scenario_eligibility(scenario, target=eligibility_container)
    calculations = scenario.get("calculations", {})
    results_container.markdown(
        f"- **Footprint Mode:** "
        f"{scenario.get('footprint_calculation_mode', 'unresolved').replace('_', ' ').title()}"
    )
    for result_key in SCENARIO_RESULT_DISPLAY_ORDER:
        calculation = calculations.get(result_key) or {
            "name": result_key.replace("_", " ").title(),
            "status": "blocked",
            "value": None,
        }
        value = calculation.get("value")
        if value is None:
            display = calculation["status"].replace("_", " ").title()
        else:
            display = f"{value} {calculation.get('units') or ''}".strip()
        results_container.markdown(f"- **{calculation['name']}:** {display}")
        if calculation.get("formula"):
            results_container.caption(f"Formula: {calculation['formula']}")
        if calculation.get("controlling_constraint"):
            results_container.caption(
                f"Controlling constraint: {calculation['controlling_constraint']}"
            )
        if calculation.get("rounding_method"):
            results_container.caption(f"Rounding: {calculation['rounding_method']}")
        origins = calculation.get("input_origins") or {}
        if origins:
            results_container.caption(
                "Input provenance: "
                + ", ".join(f"{key}={value}" for key, value in origins.items())
            )
        if calculation.get("basis"):
            results_container.caption(f"Basis: {calculation['basis']}")
        if calculation.get("verification_needed"):
            results_container.caption("Verification needed: Yes")
    for warning in scenario.get("warnings", []):
        review_container.warning(warning)
    review_container.warning(scenario["disclaimer"])
    review_container.caption(scenario["limitations"])
    review_container.caption(scenario["site_specific_limitations"])
    return scenario


def _render_applicable_document_preview(result: dict[str, Any]) -> None:
    plan = result.get("redevelopment_plan", {})
    if not plan.get("plan"):
        return
    context_key = f'{result["location"].get("input_address")}:{plan.get("plan")}:{plan.get("internal_zone")}'
    preview = st.session_state.get("in_memory_document_content")
    if st.session_state.get("document_preview_context_key") != context_key:
        preview = None
    if preview is None:
        try:
            property_record, zoning_record = property_context_from_demo_result(
                result, address=result["location"]["input_address"]
            )
            with st.spinner("Loading the applicable Redevelopment Plan into memory..."):
                content = load_redevelopment_plan_preview(
                    property_record=property_record, zoning_record=zoning_record
                )
            preview = content.model_dump(mode="json") if content else None
            st.session_state["in_memory_document_content"] = preview
            st.session_state["document_preview_context_key"] = context_key
        except Exception as exc:
            st.warning(
                "The applicable Redevelopment Plan was identified, but its official "
                "document content could not be loaded at this time."
            )
            st.caption(f"Official source temporarily unavailable: {type(exc).__name__}")
            return
    if not preview:
        return
    parts = [item for item in preview.get("pages_or_sections", []) if item.get("text")]
    document_id = str(preview["document_id"])
    register_document_page_artifact(document_id, parts)
    st.subheader("Applicable Document Preview")
    st.caption(
        f'{preview["document_title"]} · {preview["document_type"]} · '
        f'{len(parts)} pages/sections · loaded in memory · not saved locally · '
        f'internal zone: {plan.get("internal_zone") or "unresolved"}'
    )
    selected_document_id = st.selectbox(
        "Document",
        options=[document_id],
        format_func=lambda _document_id: preview["document_title"],
        key="document_search_document_id",
    )
    with st.form("document_search_form"):
        search_query = st.text_input(
            "Search within this document",
            key="document_search_query",
            help="Search within document",
        )
        search_submitted = st.form_submit_button("Search")

    if search_submitted and search_query.strip():
        search_result = search_within_document(
            selected_document_id,
            search_query,
            limit=100,
        )
        st.session_state["document_search_result"] = search_result.model_dump(mode="json")
        st.session_state["document_search_result_document_id"] = selected_document_id
        if search_result.page_hits:
            st.session_state["document_search_preview_page"] = search_result.page_hits[0].page_number
    elif search_submitted:
        st.session_state.pop("document_search_result", None)

    stored_result = st.session_state.get("document_search_result")
    if st.session_state.get("document_search_result_document_id") != selected_document_id:
        stored_result = None
    page_hits = stored_result.get("page_hits", []) if stored_result else []
    matched_pages = stored_result.get("matched_pages", []) if stored_result else []
    if stored_result:
        status = stored_result["search_status"]
        st.markdown(f"**{status}**")
        if status in {"Results Found", "Partial Results"}:
            st.write(f"Showing {len(page_hits)} matching pages")
            st.write(f'{stored_result["total_matches"]} total matches')
            st.caption("Pages: " + ", ".join(str(page) for page in matched_pages))
        elif status == "No Matches":
            st.caption("No matches were found in the indexed document.")
        for warning in stored_result.get("warnings", []):
            st.warning(warning)
        for hit in page_hits:
            st.markdown(f'**Page {hit["page_number"]} — {hit["match_count"]} matches**')
            st.markdown(
                highlight_search_terms(hit["snippet"], hit["matched_terms"]),
                unsafe_allow_html=True,
            )
            if st.button(
                f'Open Page {hit["page_number"]}',
                key=f'document_search_open_{document_id}_{hit["page_number"]}',
            ):
                st.session_state["document_search_preview_page"] = hit["page_number"]
                st.rerun()

    all_page_numbers = [
        int(item.get("page_number") or index + 1)
        for index, item in enumerate(parts)
    ]
    requested_page = st.session_state.get("document_search_preview_page", all_page_numbers[0])
    if requested_page not in all_page_numbers:
        requested_page = all_page_numbers[0]
        st.session_state["document_search_preview_page"] = requested_page
    selected_page_number = st.selectbox(
        "Preview page",
        options=all_page_numbers,
        index=all_page_numbers.index(requested_page),
        key="document_search_preview_page_selector",
    )
    st.session_state["document_search_preview_page"] = selected_page_number

    if matched_pages:
        match_index = matched_pages.index(selected_page_number) if selected_page_number in matched_pages else 0
        previous_column, next_column = st.columns(2)
        if previous_column.button("Previous match", disabled=match_index == 0):
            st.session_state["document_search_preview_page"] = matched_pages[match_index - 1]
            st.rerun()
        if next_column.button("Next match", disabled=match_index >= len(matched_pages) - 1):
            st.session_state["document_search_preview_page"] = matched_pages[match_index + 1]
            st.rerun()

    page_index = all_page_numbers.index(selected_page_number)
    page = parts[page_index]
    matched_terms = next(
        (hit["matched_terms"] for hit in page_hits if hit["page_number"] == selected_page_number),
        [],
    )
    st.markdown(f'**{page.get("source_locator") or "Extracted page"}**')
    st.markdown(
        '<div style="max-height:320px;overflow:auto;white-space:pre-wrap;'
        'border:1px solid #ddd;padding:0.75rem">'
        + highlight_search_terms(page["text"][:12000], matched_terms)
        + "</div>",
        unsafe_allow_html=True,
    )
    st.caption("Highlighted extracted text")

    pdf_path = resolve_document_pdf_path(document_id)
    if pdf_path and matched_terms:
        image, visual_warning = render_highlighted_pdf_page(
            pdf_path,
            selected_page_number,
            matched_terms,
        )
        if image:
            st.image(image, caption=f"Highlighted PDF page {selected_page_number}")
        elif visual_warning:
            st.caption(visual_warning)


def main() -> None:
    st.title(APP_TITLE)
    st.caption(SUBTITLE)
    deployment = public_deployment_version()
    st.caption(
        f"Deployed commit SHA: {deployment['deployed_commit_sha']} · "
        f"Active runtime version: {deployment['active_runtime_version']}"
    )
    st.info(INFO_TEXT)

    st.subheader("Analyze a Property")
    address = st.text_input("Property Address", value="")
    analyze = st.button("Analyze Property", type="primary", use_container_width=True)
    if analyze:
        if not address.strip():
            st.error("Enter a Jersey City property address before starting the analysis.")
        else:
            try:
                with st.spinner("Matching the address and checking Jersey City GIS layers..."):
                    result = retrieve_live_zoning_context(address)
            except (DemoLookupError, ValueError) as exc:
                st.error(str(exc))
            except Exception:
                st.error(
                    "The live zoning lookup could not be completed right now. "
                    "Please try again later."
                )
            else:
                normalized_address = (
                    (result.get("location") or {}).get("matched_address") or address
                )
                previous = load_current_property_state(st.session_state)
                if previous and previous.normalized_address != normalized_address:
                    _clear_property_specific_state()
                st.session_state["analyzed_address"] = normalized_address
                store_current_property_state(
                    st.session_state, build_current_property_state(address, result)
                )
                # Rule extraction is best-effort: failures remain visible as
                # unresolved checks while the successful lookup is preserved.
                ensure_rules_ready(st.session_state)

    current_property = load_current_property_state(st.session_state)
    result = current_property.zoning_context if current_property else None
    if result:
        analyzed_address = st.session_state.get(
            "analyzed_address", result["location"]["input_address"]
        )
        render_executive_summary(result)
        render_property_location(result)
        render_zoning_context(result)
        render_property_qa(result)
        render_property_conversation_section(
            current_property.development_analysis
        )
        render_deep_analysis(result, analyzed_address)
        render_raw_matches(result)

    # This is intentionally outside the property-result conditional and outside
    # every feasibility expander/container/tab/column. It is a top-level peer of
    # Deep Feasibility Analysis and never enters the Supporting Sources graph.
    st.divider()
    render_property_research_tools(st, result)

    st.divider()
    st.warning(DISCLAIMER)


def run_navigation() -> None:
    from src.ui.pages.source_manager import render_source_manager_page

    st.set_page_config(page_title=APP_TITLE, layout="wide")
    try:
        runtime = _get_app_runtime_context()
        if not runtime.hydrated:
            st.error("Runtime bootstrap error: the active regulatory index is not hydrated.")
    except Exception as exc:
        st.error(f"Runtime bootstrap error: {exc}")
    navigation = st.navigation(
        [
            st.Page(main, title="Property Analysis", url_path="property-analysis", default=True),
            st.Page(render_source_manager_page, title="Source Manager", url_path="source-manager"),
        ],
        position="sidebar",
    )
    navigation.run()


if __name__ == "__main__":
    run_navigation()
