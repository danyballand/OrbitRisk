"""Model and feedback regression tests with synthetic chips only."""

import numpy as np
import pytest
from pydantic import ValidationError

pytest.importorskip("sklearn")
pytest.importorskip("psycopg")
from orbitrisk.detection import review  # noqa: E402

SHA = "a" * 64
KEY = "2021-2024-1"
SURVEY = {
    "code": "33524",
    "threshold": 0.75,
    "comparisons": [
        {
            "features": [
                {"id": KEY, "properties": {"before": [{"properties": {"score": 0.8}}], "after": []}}
            ]
        }
    ],
}


def labels(*values):
    return review.Review.model_validate(
        dict(schema="orbitrisk.review.v1", target="pool", sha256=SHA, labels={KEY: values})
    )


def test_review_contract():
    for invalid in [("no", None), ("visible",), ("visible", "covered", "unsure")]:
        with pytest.raises(ValidationError):
            labels(*invalid)
    example = labels("visible", None)
    with pytest.raises(ValueError, match="targets differ"):
        review.validate(SURVEY, example.model_copy(update={"target": "solar_panel"}))
    with pytest.raises(ValueError, match="unknown track"):
        review.validate(SURVEY, example.model_copy(update={"labels": {"other": (None, None)}}))


def test_disjoint_scoring_and_provenance(monkeypatch):
    chip = np.zeros((3, 192, 384), dtype=np.uint8)
    chip[:, 75:117, 83:109] = 180
    monkeypatch.setattr(review, "crops_for", lambda *args: chip)
    monkeypatch.setattr(review, "load", lambda *args: SURVEY)
    record = labels("covered", "absent")
    model, info = review.fit(None, [record])
    assert info["samples"] == {"covered": 1, "absent": 1}
    with pytest.raises(ValueError, match="disjoint"):
        review.score(model, info, SURVEY)
    with pytest.raises(ValueError, match="one review"):
        review.fit(None, [record, record])
    with pytest.raises(ValueError, match="both"):
        review.fit(None, [labels("unsure", "visible")])
    result = review.score(model, info, {**SURVEY, "code": "33148"})
    assert len(result["scores"][KEY]) == 2
    assert review.fit(None, [labels("partial", "absent")])[1]["model_id"] != info["model_id"]


def test_metrics_compare_at_same_location():
    check = dict(scores={KEY: [0.3, 0.6]}, threshold=0.6)
    result = review.metrics(SURVEY, check, labels("absent", "covered"))
    assert result["baseline"]["fp"] == result["baseline"]["fn"] == 1
    assert result["review"]["tn"] == result["review"]["tp"] == 1
    assert result["review"]["covered_positive"] == 1
    assert not any(review.metrics(SURVEY, check, labels("unsure", None)).values())


def test_targets_cannot_be_mixed():
    pool = labels("visible", "absent")
    solar = pool.model_copy(update={"target": "solar_panel"})
    review.validate({**SURVEY, "target": "solar_panel"}, solar)
    with pytest.raises(ValueError, match="one object class"):
        review.fit(None, [pool, solar])
