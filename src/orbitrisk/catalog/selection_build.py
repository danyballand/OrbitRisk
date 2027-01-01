"""Recompute historical selection scores or replay decisions from archived scores."""

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args
from zipfile import ZipFile

from orbitrisk.catalog import harvest, selection, signals
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import forecast, selection_history
from orbitrisk.timeseries import selection as experiment
from orbitrisk.timeseries.alert_models import MONTHS


def write(archive: ZipFile, crop: harvest.Crop, inputs: list[dict[str, Any]]) -> None:
    outer = signals.report(crop)
    data = experiment.evaluate(inputs, outer)
    files = {"history.json": forecast._json(inputs)}
    with ZipFile(signals.SNAPSHOT) as source:
        for name in ("sources.json", "folds.json"):
            body = source.read(f"{crop}/{name}")
            if hashlib.sha256(body).hexdigest() != outer["files"][name]:
                raise ValueError(f"Archive Signaux modifiée pour {name}.")
            files[name] = body
    data["files"] = {name: hashlib.sha256(body).hexdigest() for name, body in files.items()}
    for name, body in files.items():
        save(archive, f"{crop}/{name}", body)
    save(archive, f"{crop}.json", forecast._json(data))


def build(
    output: Path = selection.SNAPSHOT,
    *,
    verify: bool = False,
    replay: bool = False,
    workers: int = 1,
) -> None:
    if not 1 <= workers <= len(MONTHS):
        raise ValueError("Nombre de processus attendu entre 1 et 4.")
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / output.name
        with ProcessPoolExecutor(max_workers=workers) as pool, ZipFile(path, "w") as archive:
            for crop in get_args(harvest.Crop):
                if replay:
                    with ZipFile(output) as old:
                        inputs = json.loads(old.read(f"{crop}/history.json"))
                else:
                    inputs = list(pool.map(selection_history.evaluate_month, repeat(crop), MONTHS))
                write(archive, crop, inputs)
                print(crop, flush=True)
        if verify or replay:
            with ZipFile(output) as old, ZipFile(path) as new:
                if new.namelist() != old.namelist():
                    raise ValueError("Liste de fichiers différente.")
                for name in new.namelist():
                    if new.read(name) != old.read(name):
                        raise ValueError(f"Écart pour {name}. Vérifier les versions.")
        else:
            path.replace(output)
            selection.report.cache_clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="Réentraîner et comparer à l’archive.")
    mode.add_argument(
        "--replay", action="store_true", help="Rejouer les décisions sans réentraîner."
    )
    parser.add_argument("--workers", type=int, default=1, choices=range(1, len(MONTHS) + 1))
    args = parser.parse_args()
    build(verify=args.verify, replay=args.replay, workers=args.workers)
