"""Recompute the portable alert archive offline with the forecast extra."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, get_args
from zipfile import ZipFile

from orbitrisk.catalog import alerts, harvest, season
from orbitrisk.catalog.parcel_scenes import save
from orbitrisk.timeseries import alert_models, forecast, training
from orbitrisk.timeseries import alerts as replay


def write(archive: ZipFile, crop: harvest.Crop, inputs: dict[str, Any]) -> None:
    if inputs["crop"] != crop:
        raise ValueError("Culture inattendue.")
    pilot = season.report(crop) if crop in ("wheat", "wine") else None
    data = replay.evaluate(inputs, pilot)
    files = {
        "sources.json": forecast._json(inputs["sources"]),
        "folds.json": forecast._json(inputs["folds"]),
        "history.csv": training._csv(sorted(inputs["rows"][0]), inputs["rows"]),
    }
    data["files"] = {name: hashlib.sha256(body).hexdigest() for name, body in files.items()}
    for name, body in files.items():
        save(archive, f"{crop}/{name}", body)
    save(archive, f"{crop}.json", forecast._json(data))


def build(output: Path = alerts.SNAPSHOT, *, verify: bool = False) -> None:
    with TemporaryDirectory(dir=output.parent) as tmp:
        path = Path(tmp) / "alerts.zip"
        with ZipFile(path, "w") as archive:
            for crop in get_args(harvest.Crop):
                write(archive, crop, alert_models.evaluate(crop))
                print(crop, flush=True)
        if verify:
            with ZipFile(output) as old, ZipFile(path) as new:
                if set(new.namelist()) != set(old.namelist()):
                    raise ValueError("Liste de fichiers différente.")
                for name in new.namelist():
                    if new.read(name) != old.read(name):
                        raise ValueError(
                            f"Résultats différents pour {name}. Vérifier les versions."
                        )
        else:
            path.replace(output)
            alerts.report.cache_clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Rejouer sans remplacer l’archive.")
    build(verify=parser.parse_args().verify)
