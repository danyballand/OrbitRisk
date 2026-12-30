"""Warm full-commune comparisons before opening the pilot explorer."""

from itertools import combinations
from pathlib import Path

import psycopg

from orbitrisk.cadastre.comparison import ComparisonRequest, compare
from orbitrisk.config import get_settings
from orbitrisk.schemas.releases import ReleaseManifest


def main() -> None:
    pilot = ReleaseManifest.model_validate_json(
        Path("examples/cadastre_boundaries.json").read_bytes()
    )
    with psycopg.connect("", autocommit=True) as db:
        for code in sorted({r.commune for r in pilot.releases}, reverse=True):
            for start, end in combinations(
                sorted(r.edition for r in pilot.releases if r.commune == code), 2
            ):
                for layer in ("batiments", "parcelles"):
                    req = ComparisonRequest(commune=code, before=start, after=end, layer=layer)
                    with db.transaction():
                        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                        data = compare(db, req, cache_dir=get_settings().cache_dir / "map")
                    print(code, layer, start, end, len(data["features"]), flush=True)


if __name__ == "__main__":
    main()
