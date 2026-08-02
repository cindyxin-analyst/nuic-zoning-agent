import pytest

from src.model_stability import assert_substantive_stability, canonicalize_model_output


def test_non_substantive_normalization_is_stable():
    first = {"value": "5", "unit": "ft", "conditions": ["  lot area >= 5000 "]}
    second = {"conditions": ["lot area >= 5000"], "unit": "feet", "value": 5}
    assert canonicalize_model_output(first) == canonicalize_model_output(second)


def test_substantive_numeric_drift_fails():
    with pytest.raises(ValueError):
        assert_substantive_stability({"stories": 5}, {"stories": 6})
