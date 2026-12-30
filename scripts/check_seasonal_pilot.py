"""Recompute the ten V2 pilot quotes with live Sentinel-2 scenes."""

import argparse
from datetime import date
from pathlib import Path

from orbitrisk.batch.manifest import load_aoi_batch_manifest
from orbitrisk.batch.requests import risk_request_payload_from_manifest_entry
from orbitrisk.config import get_settings
from orbitrisk.providers.planetary_computer_client import PlanetaryComputerProvider
from orbitrisk.risk_engine import RiskEngine
from orbitrisk.schemas.request import SeasonalRequest
from orbitrisk.timeseries.seasonal import seasonal_result

MANIFEST = Path("examples/rpg_2023_vineyard_candidate_manifest.json")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", choices=["bordeaux", "languedoc"])
    parser.add_argument("--output", type=Path, default=Path("reports/seasonal-v2"))
    parser.add_argument("--parcel", help="Run a single manifest ID, e.g. after a timeout")
    args = parser.parse_args()
    settings = get_settings()
    manifest = load_aoi_batch_manifest(MANIFEST)
    engine = RiskEngine(
        PlanetaryComputerProvider(settings),
        provider_name="planetary-computer",
        collection=settings.planetary_computer_collection,
    )
    args.output.mkdir(parents=True, exist_ok=True)
    entries = [
        e
        for e in manifest.aois
        if (not args.region or e.region == args.region)
        and (not args.parcel or e.aoi_id == args.parcel)
    ]
    if not entries:
        parser.error("No matching parcel in the pilot")
    failures = []
    for entry in entries:
        data = risk_request_payload_from_manifest_entry(
            manifest,
            entry,
            base_dir=MANIFEST.parent,
            date_start=date(2019, 6, 1),
            date_end=date(2022, 8, 31),
        )
        data.update(indices=["ndmi"], target={"start": "2022-07-01", "end": "2022-08-31"})
        request = SeasonalRequest.model_validate(data)
        try:
            quote = engine.quote(request, max_items=40)
        except Exception as exc:
            failures.append(entry.aoi_id)
            print(entry.aoi_id, type(exc).__name__, flush=True)
            continue
        result = seasonal_result(request, quote)
        path = args.output / f"{entry.aoi_id}.json"
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        print(entry.aoi_id, quote.status, quote.risk_signal.trigger_candidate, flush=True)
    if failures:
        raise SystemExit("Failed parcels: " + ", ".join(failures))


if __name__ == "__main__":
    main()
