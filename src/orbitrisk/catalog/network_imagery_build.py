"""Recompute the supplementary vineyard observations from local raw windows."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZipFile

import numpy as np

from orbitrisk.catalog import (
    dated_assets,
    frost_extra_build,
    network_imagery,
    parcel_imagery,
    parcel_rpg,
    season_metrics,
    vine_masks,
    world_imagery,
)
from orbitrisk.catalog import network_collect as collector
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast

Data = dict[str, Any]


def _window(code: str, year: int, archive: ZipFile, sources: Data) -> Data:
    grid = collector.grid(code)
    folder = collector.folder(code, year)
    raw_rpg = collector.read(folder / "rpg.json.gz")
    rpg, parcels = raw_rpg["source"], raw_rpg["parcels"]
    if (
        len(parcels) != rpg["selected"]
        or len({p["id"] for p in parcels}) != len(parcels)
        or any(parcel_rpg.CODES[p["code"]][0] != p["crop"] for p in parcels)
    ):
        raise ValueError("Parcelles du réseau viticole incompatibles.")
    mask, count = vine_masks._interiors(parcels, grid)
    mask_key = f"masks/{code}-{year}"
    packed = np.packbits(mask).tobytes()
    save(archive, mask_key, packed)
    transform = [20, 0, grid["transform"][2], 0, -20, grid["transform"][5]]
    ranking = [
        dict(
            scene_id=item["id"],
            date=item["properties"]["datetime"][:10],
            cloud_cover=item["properties"]["eo:cloud_cover"],
        )
        for item in collector.candidates(code, year)
    ]
    row = dict(
        candidates=ranking,
        year=year,
        mask_year=year - 2,
        mask_key=mask_key,
        mask_sha256=hashlib.sha256(packed).hexdigest(),
        crs=grid["crs"],
        transform=transform,
        position=0,
        pixels=int(mask.sum()),
        parcels=count,
        rpg=rpg,
        catalog_sha256=hashlib.sha256((folder / "items.json.gz").read_bytes()).hexdigest(),
        shots=[],
    )
    network_imagery._check_zone(code, row, year)
    if row["pixels"] < season_metrics.MIN_VALID:
        return row
    for (_, half), item in sorted(collector.select(code, year).items()):
        path = folder / (item["id"] + ".npz")
        day = parcel_imagery._check(item, season=True)
        with np.load(path, allow_pickle=False) as arrays:
            proof = json.loads(str(arrays["proof"].item()))
            source = dated_assets._version(item, proof)
            source.update(
                cloud_cover=item["properties"]["eo:cloud_cover"],
                processing_baseline=item["properties"]["s2:processing_baseline"],
                boa_offset_applied=item["properties"].get("earthsearch:boa_offset_applied"),
                calibration={
                    k: world_imagery._calibration(item, k) for k in dated_assets.BANDS if k != "scl"
                },
            )
            if not source["available"] or sources.setdefault(item["id"], source) != source:
                raise ValueError("Bandes manquantes ou versions différentes pour une même scène.")
            # Some 2018 COGs store SCL as unsigned 16-bit. Preserve the digest
            # of the published samples and narrow only verified class codes.
            samples = {"0-" + k: arrays["0-" + k] for k in dated_assets.BANDS}
            scl = samples["0-scl"]
            if np.any(scl > 11):
                raise ValueError("Classe SCL inconnue.")
            if scl.dtype == np.uint16:
                samples["0-scl"] = scl.astype(np.uint8)
            bands, hashes = frost_extra_build._calibrate(samples, item, 0)
            hashes["scl"] = hashlib.sha256(scl.tobytes()).hexdigest()
        obs, pixels = season_metrics.measure_maps(mask, **bands)
        key = f"network/{code}-{year}-5-{half}"
        raw = pixels.tobytes()
        save(archive, key, raw)
        row["shots"].append(
            dict(
                **obs,
                key=key,
                scene_id=item["id"],
                date=day.isoformat(),
                available=source["available"],
                position=0,
                transform=transform,
                month=5,
                half=half,
                bands_sha256=hashes,
                sha256=hashlib.sha256(raw).hexdigest(),
            )
        )
    return row


def build(output: Path = network_imagery.SNAPSHOT, *, verify: bool = False) -> None:
    sources: Data = {}
    sites: list[Data] = []
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ZipFile(path, "w") as archive:
            for code, (name, lon, lat) in collector.SITES.items():
                years = [_window(code, y, archive, sources) for y in collector.YEARS]
                sites.append(dict(code=code, name=name, lon=lon, lat=lat, years=years))
            rows = [r for s in sites for r in s["years"]]
            shots = [t for r in rows for t in r["shots"]]
            clear = [t for t in shots if t["status"] == "ok"]
            summary = dict(
                departments=len(sites),
                windows=len(rows),
                scenes=len(sources),
                shots=len(shots),
                clear=len(clear),
                timely=sum(t["available"] < t["date"][:4] + "-07-01" for t in clear),
                sparse=sum(r["pixels"] < season_metrics.MIN_VALID for r in rows),
                with_clear=sum(any(t["status"] == "ok" for t in r["shots"]) for r in rows),
                with_timely=sum(
                    any(
                        t["status"] == "ok" and t["available"] < f"{r['year']}-07-01"
                        for t in r["shots"]
                    )
                    for r in rows
                ),
            )
            proof = forecast._json(sources)
            save(archive, "sources.json", proof)
            report = dict(
                schema=1,
                years=list(collector.YEARS),
                sites=sites,
                summary=summary,
                sources_sha256=hashlib.sha256(proof).hexdigest(),
            )
            save(archive, "report.json", forecast._json(report))
        if verify:
            with ZipFile(path) as new, ZipFile(output) as old:
                if new.namelist() != old.namelist() or any(
                    old.read(k) != new.read(k) for k in new.namelist()
                ):
                    raise ValueError("Écart avec les observations du réseau de mai.")
        else:
            path.replace(output)
            network_imagery.report.cache_clear()
    print(summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--verify", action="store_true", help="Recalculer sans modifier les fichiers.")
    build(verify=cli.parse_args().verify)
