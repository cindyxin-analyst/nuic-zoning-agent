import pytest

from src.model_stability import run_with_fallback


def test_timeout_uses_fallback_through_same_validator():
    def timeout():
        raise TimeoutError
    result = run_with_fallback(timeout, lambda: {"value": 5}, lambda value: [])
    assert result == {"value": 5}


def test_invalid_fallback_fails_closed():
    with pytest.raises(ValueError):
        run_with_fallback(lambda: {}, lambda: {"value": 6}, lambda value: ["bad"])
