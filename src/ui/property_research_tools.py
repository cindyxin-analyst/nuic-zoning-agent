from __future__ import annotations

from typing import Any

from src.external_sources.service import (
    get_property_research_links,
    property_context_from_analysis_dict,
)
from src.schemas.property_research import PropertyResearchLink


TITLE = "Additional Property Research Tools"
EXPANDER_LABEL = "Open additional research tools"
DESCRIPTION = (
    "Open external public-record, permit, tax, foreclosure, sales, rental, "
    "and code research tools for this property. Some websites may require a "
    "separate account or login."
)
DISCLAIMER = (
    "These websites are external research tools. Their content is not "
    "automatically treated as verified supporting evidence for this property analysis."
)
LOGIN_NOTICE = (
    "External sites handle their own login and privacy practices. The Agent "
    "does not collect or store external account credentials. These tools are "
    "provided for additional research and are not verified Supporting Sources."
)

GROUPS = (
    ("Public Records and Ownership", (
        "hudson_official_records", "hudson_county_tax_records",
    )),
    ("Permits, Lot and Zoning", (
        "jersey_city_tyler_portal", "jersey_city_code_of_ordinances",
    )),
    ("Foreclosure Research", ("hudson_county_sheriff_sales",)),
    ("Sales and Rental Comparables", (
        "hudson_county_mls", "zillow", "streeteasy_jersey_city_rentals",
    )),
)


def render_property_research_tools(
    st: Any,
    property_analysis: dict[str, Any] | None,
) -> None:
    """Render links only; never performs network access or third-party login."""
    context = property_context_from_analysis_dict(property_analysis)
    payload = get_property_research_links(context=context)
    by_id = {item.source_id: item for item in payload.links}
    # The heading is deliberately emitted outside the expander so this section
    # is a top-level peer of Deep Feasibility Analysis, not perceived as one of
    # its calculations or nested results.
    st.header(TITLE)
    with st.expander(EXPANDER_LABEL, expanded=False):
        st.caption(DESCRIPTION)
        for group_name, source_ids in GROUPS:
            available = [by_id[item] for item in source_ids if item in by_id]
            if not available:
                continue
            st.markdown(f"**{group_name}**")
            for source in available:
                try:
                    _render_source(st, source)
                except Exception:
                    # A single presentation incompatibility must not hide other tools.
                    continue
        st.caption(DISCLAIMER)
        if any(item.requires_login for item in payload.links):
            st.caption(LOGIN_NOTICE)


def _render_source(st: Any, source: PropertyResearchLink) -> None:
    st.markdown(f"**{source.name}**")
    st.caption(source.purpose)
    category = source.category.replace("_", " ").title()
    authority_label = (
        "Official public source"
        if source.authority_level == "official_research_source"
        else "Third-party research platform"
    )
    access_label = (
        "Login required" if source.requires_login
        else "Account may be required" if source.account_may_be_required
        else "Public access"
    )
    st.caption(f"Category: {category} · {authority_label} · {access_label}")
    if callable(getattr(st, "link_button", None)):
        st.link_button("Open Website ↗", source.url, use_container_width=True)
    else:
        # URL is already HTTPS/host validated by the link builder. Markdown is
        # rendered with Streamlit's safe default; HTML is deliberately disabled.
        st.markdown(f"[Open Website ↗]({source.url})", unsafe_allow_html=False)
