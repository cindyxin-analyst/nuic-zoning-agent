from datetime import date, timedelta

import src.external_sources.service as service
from src.external_sources.registry import get_external_source_registry


def test_review_overdue_is_detected_without_disabling_link():
    source = get_external_source_registry()[0].model_copy(update={
        "last_verified_on": date.today() - timedelta(days=181),
        "review_interval_days": 180,
    })
    assert source.lifecycle_status() == "review_required"
    assert source.enabled


def test_disabled_and_deprecated_sources_do_not_enter_ui_payload(monkeypatch):
    items = list(get_external_source_registry())
    items[0] = items[0].model_copy(update={
        "enabled": False, "lifecycle": "disabled",
        "deprecation_reason": "Portal retired.",
    })
    items[1] = items[1].model_copy(update={
        "lifecycle": "deprecated", "deprecation_reason": "Migration pending.",
    })
    monkeypatch.setattr(service, "get_external_source_registry", lambda: tuple(items))
    payload = service.get_property_research_links()
    ids = {item.source_id for item in payload.links}
    assert items[0].source_id not in ids
    assert items[1].source_id not in ids
    assert len(ids) == 6
