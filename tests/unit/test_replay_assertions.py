"""Numerical portability must not conceal structural or decision changes."""

import math

import pytest
from replay_assertions import assert_forest_probability, assert_replay


def test_replay_preserves_structure_and_discrete_values():
    expected = {"scores": [0.25, 1, True, None]}
    assert_replay({"scores": [math.nextafter(0.25, 1), 1, True, None]}, expected)
    for wrong in (
        {"scores": [0.25001, 1, True, None]},
        {"scores": [0.25, True, 1, None]},
        {"scores": [0.25, 1, True]},
        {"scores": [0.25, 1, True, 0]},
        {"other": expected["scores"]},
    ):
        with pytest.raises(AssertionError):
            assert_replay(wrong, expected)


def test_refit_requires_a_small_shift_and_the_same_decision():
    assert_forest_probability(0.65207164888739, 0.6599585536492948)
    for probability, reference in ((0.4999, 0.5), (0.42, 0.40), (1.001, 1.0)):
        with pytest.raises(AssertionError):
            assert_forest_probability(probability, reference)
