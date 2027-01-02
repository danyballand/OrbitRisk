"""Cross-platform checks for numerical replays of frozen JSON reports."""

import math

import pytest


def assert_replay(actual, expected, path="$"):
    """Permit roundoff in numerical outputs only, preserving order and discrete decisions."""
    if isinstance(expected, dict):
        assert isinstance(actual, dict) and actual.keys() == expected.keys(), path
        for key, value in expected.items():
            assert_replay(actual[key], value, f"{path}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), path
        for i, (left, right) in enumerate(zip(actual, expected, strict=True)):
            assert_replay(left, right, f"{path}[{i}]")
    elif isinstance(expected, float):
        assert isinstance(actual, float) and math.isfinite(actual), path
        assert actual == pytest.approx(expected, rel=1e-12, abs=1e-12), path
    else:
        assert type(actual) is type(expected) and actual == expected, path


def assert_forest_probability(actual, expected):
    # A fresh fit may resolve near-tied splits differently across compiled sklearn
    # builds. Bound the total shift by the weight of one of the 96 trees, and
    # never accept a different classification at the published decision threshold.
    assert 0 <= actual <= 1
    assert (actual >= 0.5) == (expected >= 0.5)
    assert actual == pytest.approx(expected, abs=1 / 96)
