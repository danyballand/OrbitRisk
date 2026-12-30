"""Fixed-area cadastral comparisons shared by the API and command line."""

import csv
import hashlib
import io
import json
import tempfile
from datetime import date
from math import isclose
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from shapely.errors import GEOSException
from shapely.geometry import mapping

from orbitrisk.geo.aoi import geometry_from_feature
from orbitrisk.schemas.request import GeoJSONFeature

if TYPE_CHECKING:
    from psycopg import Connection

Layer = Literal["batiments", "parcelles"]
METHOD = "orbitrisk.cadastral_coverage.v1"
LIMIT = "Mapped coverage only. Edition dates do not date physical works."


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    commune: str = Field(pattern=r"^[0-9A-Z]{5}$")
    layer: Layer = "batiments"
    before: date
    after: date
    area: GeoJSONFeature | None = None
    min_area_m2: float = Field(default=0.0, ge=0, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_request(self) -> Self:
        if self.before >= self.after:
            raise ValueError("before must precede after")
        if self.area is not None:
            try:
                shape = geometry_from_feature(self.area.model_dump())
                west, south, east, north = shape.bounds
            except (GEOSException, ValueError, TypeError, IndexError, KeyError) as exc:
                raise ValueError("Invalid GeoJSON polygon") from exc
            if (
                shape.has_z
                or not (-6 <= west < east <= 10 and 41 <= south < north <= 52)
                or "crs" in self.area.model_dump()
                or "crs" in self.area.geometry.model_dump()
            ):
                raise ValueError("Expected a 2D WGS84 polygon in metropolitan France")
        return self


class CoverageError(ValueError):
    """No defensible comparison is possible for the requested releases."""


def compare(
    conn: "Connection[Any]", request: ComparisonRequest, *, cache_dir: Path | None = None
) -> dict[str, Any]:
    from psycopg.rows import dict_row

    ids = {}
    sources = []
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """SELECT r.id,r.layer,r.edition,r.source,r.license,r.source_url,r.sha256,
                      r.feature_count, count(f.ordinal) AS loaded,
                      count(*) FILTER(WHERE f.quality='quarantined') AS quarantined,
                      count(*) FILTER(WHERE f.quality='repaired') AS repaired
               FROM orbitrisk.source_release r
               LEFT JOIN orbitrisk.feature_version f ON f.release_id=r.id
               WHERE r.commune=%s AND r.edition IN (%s,%s) AND r.layer IN (%s,'communes')
               GROUP BY r.id ORDER BY r.edition,r.layer""",
            (request.commune, request.before, request.after, request.layer),
        )
        for row in cursor:
            suffix = "a" if row["edition"] == request.before else "b"
            key = "mask_" + suffix if row["layer"] == "communes" else suffix
            if key in ids:
                raise CoverageError("Multiple revisions for one layer and date")
            if row["quarantined"] or not row["loaded"] or row["loaded"] != row["feature_count"]:
                raise CoverageError("Incomplete or quarantined release")
            ids[key] = row.pop("id")
            row["edition"] = row["edition"].isoformat()
            sources.append(row)
        if len(ids) != 4:
            raise CoverageError("Missing edition, layer or dated municipal boundary")
        if len({s["source"] for s in sources}) != 1:
            raise CoverageError("Incompatible sources")
        cache_file = None
        if cache_dir and request.area is None and not request.min_area_m2:
            # Cache only the bounded set of full-municipality comparisons.
            fingerprint = json.dumps(
                [METHOD, request.model_dump(mode="json"), sources], sort_keys=True
            ).encode()
            cache_file = cache_dir / (hashlib.sha256(fingerprint).hexdigest() + ".json")
            if cache_file.exists():
                with cache_file.open() as stream:
                    cached: dict[str, Any] = json.load(stream)
                return cached
        area = mapping(geometry_from_feature(request.area.model_dump())) if request.area else None
        cursor.execute(
            Path(__file__).with_name("changes.sql").read_text(),
            {**ids, "aoi": json.dumps(area) if area else None},
        )
        result = cursor.fetchone()
    if not result or not result["compared_m2"]:
        raise CoverageError("No common coverage for the requested area")
    features = result.pop("features")
    net = result["after_m2"] - result["before_m2"]
    if not isclose(net, result["gain_m2"] - result["loss_m2"], abs_tol=1e-4):
        raise ArithmeticError("Area conservation failed")
    result["net_m2"] = net
    visible = []
    for feature in features:
        props = feature["properties"]
        if props["kind"] == "excluded" or props["area_m2"] >= request.min_area_m2:
            visible.append(feature)
    collection = {
        "type": "FeatureCollection",
        "features": visible,
        "metadata": {
            "method": METHOD,
            "measurement_crs": "EPSG:2154",
            "limitation": LIMIT,
            "commune": request.commune,
            "layer": request.layer,
            "before": request.before.isoformat(),
            "after": request.after.isoformat(),
            "min_area_m2": request.min_area_m2,
            "hidden_parts": len(features) - len(visible),
            "area": area,
            "sources": sources,
            **result,
        },
    }

    if cache_file:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache_file.parent, delete=False, mode="w") as tmp:
            json.dump(collection, tmp)
        Path(tmp.name).replace(cache_file)
    return collection


def summary_csv(collection: dict[str, Any]) -> str:
    fields = collection["metadata"].copy()
    for key in ("sources", "area"):
        fields[key] = json.dumps(fields[key], separators=(",", ":"))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(fields))
    writer.writeheader()
    writer.writerow(fields)
    return output.getvalue()
