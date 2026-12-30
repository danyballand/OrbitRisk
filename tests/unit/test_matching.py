"""Independent geometric examples with expected correspondence labels."""

import pytest

geo = pytest.importorskip("shapely")

from orbitrisk.cadastre.matching import Node, transitions  # noqa: E402


def evaluate(left, right, source_id=None):
    def nodes(items, release):
        return [
            Node.create(release, i, source_id, geo.box(x, 0, y, 10), str(release))
            for i, (x, y) in enumerate(items, 1)
        ]

    return list(transitions(nodes(left, 1), nodes(right, 2), geo.box(-10, -10, 100, 100)))


@pytest.mark.parametrize(
    ("right", "label"),
    [
        ((0, 10), "stable"),
        ((0, 13), "expanded"),
        ((2, 10), "reduced"),
        ((1, 11), "reshaped"),
        ((5, 15), "review"),
        ((-12, 10), "unknown"),
    ],
)
def test_one_to_one(right, label):
    (event,) = evaluate([(0, 10)], [right])
    assert event.kind == label
    assert (event.parents[0].entity == event.children[0].entity) == (
        label not in {"review", "unknown"}
    )


def test_same_reference_needs_overlap():
    (event,) = evaluate([(0, 10)], [(3, 13)], "ref")
    assert event.reason == "parcel_id_and_overlap"
    (event,) = evaluate([(0, 10)], [(8, 18)], "ref")
    assert event.kind == "review"


def test_partitions_and_complex_overlaps():
    whole = [(0, 30)]
    parts = [(0, 5), (5, 13), (13, 30)]
    for left, right, label in [
        (whole, parts, "split"),
        (parts, whole, "merged"),
        (whole, whole * 2, "review"),
        (parts, [(0, 10), (10, 30)], "review"),
    ]:
        (e,) = evaluate(left, right)
        assert e.kind == label
        assert e.gain == e.loss == 0
        assert len({n.entity for n in e.parents + e.children}) == len(left) + len(right)


def test_absence_coverage_and_nearby_small_objects():
    assert [e.kind for e in evaluate([(0, 10)], [(60, 70)])] == ["absent_after", "absent_before"]
    assert evaluate([], [(99, 101)])[0].kind == "unknown"
    (e,) = evaluate([(0, 1)], [(1.1, 2.1)])
    assert e.kind == "review"
    assert e.candidates[0]["distance_m"] == pytest.approx(1.1)
