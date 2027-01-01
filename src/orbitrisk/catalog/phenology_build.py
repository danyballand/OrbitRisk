"""Recompute the crop calendar experiments offline from the pinned snapshots."""

import argparse
import hashlib
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args
from zipfile import ZipFile

from orbitrisk.catalog import harvest, phenology
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, phenology_models
from orbitrisk.timeseries import phenology as experiment
from orbitrisk.timeseries.alert_models import MONTHS


def write(archive: ZipFile, crop: harvest.Crop, inputs: list[dict[str, Any]]) -> None:
    data = experiment.evaluate(inputs)
    if data["crop"] != crop:
        raise ValueError("Culture inattendue.")
    files = {
        "sources.json": forecast._json(inputs[0]["sources"]),
        "folds.json": forecast._json([f for batch in inputs for f in batch["folds"]]),
    }
    data["files"] = {name: hashlib.sha256(body).hexdigest() for name, body in files.items()}
    for name, body in files.items():
        save(archive, f"{crop}/{name}", body)
    save(archive, f"{crop}.json", forecast._json(data))


def build(output: Path = phenology.SNAPSHOT, *, verify: bool = False, workers: int = 1) -> None:
    if not 1 <= workers <= len(MONTHS):
        raise ValueError("Nombre de processus attendu entre 1 et 4.")
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ProcessPoolExecutor(max_workers=workers) as pool, ZipFile(path, "w") as archive:
            for crop in get_args(harvest.Crop):
                inputs = list(pool.map(phenology_models.evaluate_month, repeat(crop), MONTHS))
                write(archive, crop, inputs)
                print(crop, flush=True)
        if verify:
            with ZipFile(output) as old, ZipFile(path) as new:
                if new.namelist() != old.namelist():
                    raise ValueError("Liste de fichiers différente.")
                for name in new.namelist():
                    if new.read(name) != old.read(name):
                        raise ValueError(f"Écart pour {name}. Vérifier les versions.")
        else:
            path.replace(output)
            phenology.report.cache_clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Comparer sans remplacer l’archive.")
    parser.add_argument("--workers", type=int, default=1, choices=range(1, len(MONTHS) + 1))
    args = parser.parse_args()
    build(verify=args.verify, workers=args.workers)
