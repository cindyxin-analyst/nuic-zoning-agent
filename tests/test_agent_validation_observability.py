from __future__ import annotations

import json

from src.agent.feasibility_orchestrator import sanitize_error_message, summarize_tool_value
from src.agent.schemas import Coordinates, GetParcelToolInput


def test_observability_redacts_secrets_and_summarizes_geometry() -> None:
    message = sanitize_error_message("https://example.test?q=1&api_key=secret&token=abc")
    assert "secret" not in message and "abc" not in message
    value = GetParcelToolInput(coordinates=Coordinates(latitude=40.71234567, longitude=-74.01234567), normalized_address="1 Test")
    summary = summarize_tool_value(value)
    assert summary["coordinates"] == {"latitude": 40.71235, "longitude": -74.01235}
    assert "geometry" not in json.dumps(summary)
