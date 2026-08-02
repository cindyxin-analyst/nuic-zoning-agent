import json
import os
import subprocess
import sys
from datetime import date, timedelta

import pytest

from src.external_sources.audit import (
    audit_external_sources, external_tool_telemetry_event,
)
from src.external_sources.registry import get_external_source_registry


def test_static_audit_is_offline_and_reports_governance(monkeypatch):
    monkeypatch.setattr(
        "src.external_sources.audit.httpx.get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network called")),
    )
    sources = list(get_external_source_registry())
    sources[0] = sources[0].model_copy(update={
        "last_verified_on": date.today() - timedelta(days=181),
        "review_interval_days": 180,
    })
    report = audit_external_sources(tuple(sources))
    assert report.static_valid
    assert report.live_audit_run is False
    assert report.sources[0].review_overdue
    rendered = report.model_dump_json()
    assert "district=0901" not in rendered
    assert "ms_user=ctb09" not in rendered


def test_live_audit_requires_explicit_environment(monkeypatch):
    monkeypatch.delenv("RUN_EXTERNAL_LINK_AUDIT", raising=False)
    with pytest.raises(RuntimeError, match="RUN_EXTERNAL_LINK_AUDIT"):
        audit_external_sources(get_external_source_registry(), live=True)


def test_cli_default_static_audit():
    environment = dict(os.environ)
    environment.pop("RUN_EXTERNAL_LINK_AUDIT", None)
    result = subprocess.run(
        [sys.executable, "-m", "scripts.audit_external_source_registry"],
        cwd=".", capture_output=True, text=True, env=environment, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["static_valid"] is True
    assert payload["live_audit_run"] is False


def test_telemetry_payload_cannot_contain_property_data():
    event = external_tool_telemetry_event(get_external_source_registry()[0])
    assert set(event) == {"event", "source_id", "category"}
    rendered = str(event).casefold()
    assert not any(item in rendered for item in (
        "address", "block", "lot", "latitude", "longitude",
        "coordinate", "cookie", "token", "session",
    ))
