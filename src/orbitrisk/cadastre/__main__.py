"""Use libpq environment variables to select a dedicated PostGIS database."""

import argparse
import json
from pathlib import Path

import psycopg

from orbitrisk.cadastre.loader import load_release, migrate
from orbitrisk.geo.aoi import geometry_from_feature
from orbitrisk.schemas.releases import ReleaseManifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("inventory")
    coverage = commands.add_parser("coverage")
    coverage.add_argument("--commune", required=True)
    coverage.add_argument("area", type=Path, help="WGS84 GeoJSON polygon feature")
    load = commands.add_parser("load")
    load.add_argument("--manifest", type=Path, default=Path("examples/cadastre_pilot.json"))
    load.add_argument("--root", type=Path, default=Path("data/raw/cadastre"))
    load.add_argument("--commune")
    load.add_argument("--layer", choices=["batiments", "parcelles"])
    load.add_argument("--edition", action="append")
    args = parser.parse_args()
    with psycopg.connect("", autocommit=True) as conn:
        if args.command == "init":
            migrate(conn)
        elif args.command == "coverage":
            feature = json.loads(args.area.read_bytes())
            geometry_from_feature(feature)
            query = Path(__file__).with_name("coverage.sql").read_text()
            rows = conn.execute(query, (json.dumps(feature["geometry"]), args.commune)).fetchall()
            if not rows:
                parser.error("No releases loaded for this commune")
            print("id edition layer sha256 intersections overlap_100m2 covered_m2")
            for row in rows:
                print(*row)
        elif args.command == "inventory":
            print("commune layer edition id loaded valid repaired quarantined")
            for row in conn.execute(
                """SELECT commune,layer,edition,id,loaded,valid,repaired,quarantined
                   FROM orbitrisk.release_inventory ORDER BY commune,layer,edition,id"""
            ):
                print(*row)
        else:
            manifest = ReleaseManifest.model_validate_json(args.manifest.read_bytes())
            selected = [
                r
                for r in manifest.releases
                if (not args.commune or r.commune == args.commune)
                and (not args.layer or r.layer == args.layer)
                and (not args.edition or str(r.edition) in args.edition)
            ]
            if not selected:
                parser.error("No matching release")
            for release in selected:
                key, created = load_release(conn, manifest, release, args.root)
                print(
                    release.commune,
                    release.layer,
                    release.edition,
                    key,
                    "loaded" if created else "verified",
                    release.feature_count,
                    flush=True,
                )


if __name__ == "__main__":
    main()
