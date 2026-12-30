"""Measure parcel reference agreement without using those IDs for matching."""

from collections import Counter

import psycopg

from orbitrisk.cadastre import lineage
from orbitrisk.cadastre.matching import transitions


def main() -> None:
    with psycopg.connect("") as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        catalog = lineage.releases(db, "parcelles")
        # Restrict the check to Saint-Julien, outside the Mérignac examples.
        catalog = {key: value for key, value in catalog.items() if key[0] == "33423"}
        before, mask = lineage.snapshot(db, "parcelles", lineage.EDITIONS[0], catalog)
        counts: Counter[str] = Counter()
        for edition in lineage.EDITIONS[1:]:
            after, other = lineage.snapshot(db, "parcelles", edition, catalog)
            refs = {(n.release, n.ordinal): n.source_id for n in before + after}
            for node in before + after:
                node.source_id = None
            for event in transitions(before, after, mask.intersection(other)):
                counts["groups"] += 1
                if event.kind not in {"stable", "expanded", "reduced", "reshaped"}:
                    counts[event.kind] += 1
                    continue
                a, b = (refs[n.release, n.ordinal] for n in event.parents + event.children)
                if not a or not b:
                    counts["missing_reference"] += 1
                else:
                    counts["agree" if a == b else "differ"] += 1
            for node in after:
                node.source_id = refs[node.release, node.ordinal]
            before, mask = after, other
        print(dict(counts))


if __name__ == "__main__":
    main()
