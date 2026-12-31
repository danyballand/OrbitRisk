"""Stateless and authenticated geographic profile comparisons."""

import csv
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field

from orbitrisk.api.auth import require_api_key
from orbitrisk.catalog.analogues import parse_csv, stations
from orbitrisk.timeseries.analogues import Model, Parameters, compare

router = APIRouter(prefix="/v2/analogues", dependencies=[Depends(require_api_key)])


class Analysis(Parameters):
    csv_data: str | None = Field(default=None, max_length=2_000_000)
    model: Model | None = None
    sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


@router.post("")
def rank(query: Analysis) -> dict[str, Any]:
    try:
        catalog = stations() if query.csv_data is None else parse_csv(query.csv_data)
        info = catalog.describe()
        if query.sha256 and query.sha256 != info["sha256"]:
            raise HTTPException(409, "La source a changé depuis cet export.")
        model = query.model or catalog.default
        if set(catalog.metrics) != {c.key for c in model.criteria}:
            raise ValueError("Le modèle ne correspond pas aux indicateurs des données.")
        for period in (model.period, model.baseline):
            if period.start < info["start"] or period.end > info["end"]:
                raise ValueError("Période hors de la plage de données.")
        return dict(version=1, catalog=info, model=model, **compare(catalog.sites, model))
    except csv.Error as exc:
        raise HTTPException(422, "CSV illisible. Vérifiez le format des champs.") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
