"""Period and territory selection across the supported observation sources."""

import json
from collections import Counter
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Query as FastQuery
from pydantic import BaseModel, ConfigDict, Field
from shapely.geometry import mapping, shape

from orbitrisk.api.auth import require_api_key
from orbitrisk.api.catalog import connection
from orbitrisk.cadastre.comparison import ComparisonRequest, CoverageError, compare
from orbitrisk.catalog import transitions
from orbitrisk.catalog.territories import BOUNDARY, CACHE
from orbitrisk.config import get_settings
from orbitrisk.detection.cover_change import CLASSES, editions, measure
from orbitrisk.detection.landcover import YEARS
from orbitrisk.geo.aoi import geometry_from_feature
from orbitrisk.schemas.request import GeoJSONFeature
from orbitrisk.timeseries import climate, timeline
from orbitrisk.timeseries import territories as territory

router = APIRouter(prefix="/v2/phenomena", dependencies=[Depends(require_api_key)])
Topic = Literal["water", "trees", "vegetation", "built", "buildings", "solar_panel", "pool"]


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern="^33[0-9]{3}$")
    topic: Topic
    start: int = Field(ge=1900, le=2100)
    end: int = Field(ge=1900, le=2100)
    area: GeoJSONFeature | None = None


def available(db: Any) -> dict[str, Any]:
    towns = db.execute("""SELECT properties->>'code' AS code, properties->>'nom' AS name,
       ST_Y(ST_PointOnSurface(geom)) AS lat, ST_X(ST_PointOnSurface(geom)) AS lon
       FROM orbitrisk.observation WHERE dataset_id=(SELECT max(id) FROM orbitrisk.dataset
       WHERE topic='contours_communaux' AND territory='33') ORDER BY name""").fetchall()
    buildings = db.execute("""SELECT commune AS code,array_agg(edition ORDER BY edition) AS dates
       FROM orbitrisk.source_release WHERE layer='batiments' GROUP BY commune""").fetchall()
    surveys = db.execute("""SELECT id,code,COALESCE(result->>'target','pool') AS topic,
        summary->'comparisons' AS pairs FROM orbitrisk.municipal_survey
          ORDER BY id DESC""").fetchall()
    codes = [t["code"] for t in towns if climate.cell(t.pop("lat"), t.pop("lon")).is_file()]
    return dict(
        towns=towns,
        buildings=buildings,
        surveys=surveys,
        years=editions(),
        climate=codes,
        climateYears=climate.YEARS,
    )


@router.get("/climate")
def weather(
    code: Annotated[str, FastQuery(pattern="^33[0-9]{3}$")], start: int = 2016, end: int = 2025
) -> dict[str, Any]:
    with connection() as db:
        town = db.execute(
            """SELECT properties->>'nom' AS name,ST_AsGeoJSON(geom,12)::json AS geom,
            ST_Y(ST_PointOnSurface(geom)) AS lat, ST_X(ST_PointOnSurface(geom)) AS lon,
            d.sha256 FROM orbitrisk.observation JOIN orbitrisk.dataset d ON dataset_id=d.id
            WHERE topic='contours_communaux' AND d.territory='33' AND properties->>'code'=%s
            ORDER BY d.id DESC LIMIT 1""",
            (code,),
        ).fetchone()
    if not town:
        raise HTTPException(404, "Unknown municipality")
    try:
        result = climate.report(
            shape(town["geom"]), climate.cell(town["lat"], town["lon"]), start, end
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return dict(**result, code=code, name=town["name"], boundary_sha256=town["sha256"])


@router.get("")
def options() -> dict[str, Any]:
    with connection() as db:
        return available(db)


def solar_review(row: dict[str, Any], pair: dict[str, Any]) -> dict[str, Any]:
    """Only apply a visual audit to the exact run reviewed, including the original two years."""
    path = Path("examples/solar_reviews") / f"{row['result']['code']}.json"
    if not path.exists():
        return {}
    review = json.loads(path.read_bytes())
    if review["sha256"] != row["sha256"] or review["target"] != "solar_panel":
        return {}
    labels = review["labels"]
    if set(labels) != {f["id"] for f in pair["features"]}:
        return {}
    codes = {
        ("visible", "visible"): "stable",
        ("visible", "absent"): "loss",
        ("absent", "visible"): "gain",
        ("absent", "absent"): "rejected",
    }
    counts: Counter[str] = Counter()
    for f in pair["features"]:
        marks = tuple(labels[f["id"]])
        kind = codes.get(marks, "uncertain")
        f["properties"].update(visual_labels=marks, kind=kind)
        counts[kind] += 1
    return dict(
        reviewed=True,
        raw_counts=pair["counts"],
        gain=counts["gain"],
        loss=counts["loss"],
        series=[
            dict(year=year, value=sum(m[i] == "visible" for m in labels.values()))
            for i, year in enumerate((pair["start"], pair["end"]))
        ],
        counts=dict(counts),
        unit="sites probables",
    )


def objects(db: Any, q: Query) -> dict[str, Any]:
    row = db.execute(
        """SELECT id,sha256,result FROM orbitrisk.municipal_survey
      WHERE code=%s AND COALESCE(result->>'target','pool')=%s
      AND summary->'comparisons' @> jsonb_build_array(
          jsonb_build_object('start',%s::int,'end',%s::int))
      ORDER BY id DESC LIMIT 1""",
        (q.code, q.topic, q.start, q.end),
    ).fetchone()
    if not row:
        raise HTTPException(409, "Survey unavailable")
    r = row["result"]
    pair = next(p for p in r["comparisons"] if p["start"] == q.start and p["end"] == q.end)
    series = [
        dict(year=e["year"], value=e["count"])
        for e in r["editions"]
        if q.start <= e["year"] <= q.end
    ]
    for f in pair["features"]:
        f["properties"]["kind"] = {
            "appeared": "gain",
            "disappeared": "loss",
            "persistent": "stable",
            "uncertain": "uncertain",
        }[f["properties"]["status"]]
    result = dict(
        type="FeatureCollection",
        features=pair["features"],
        metadata=dict(
            survey_id=row["id"],
            sha256=row["sha256"],
            source=r["source"],
            method=r["method"],
            threshold=r["threshold"],
            training=r["training"],
            license=r["license"],
            series=series,
            compared_m2=r["covered_m2"],
            excluded_m2=r["area_m2"] - r["covered_m2"],
            unit="candidats",
            gain=pair["counts"]["appeared"],
            loss=pair["counts"]["disappeared"],
            counts=pair["counts"],
            boundary=r["boundary"],
            coverage=r["coverage"],
        ),
    )

    if q.topic == "solar_panel":
        result["metadata"].update(solar_review(row, pair))
    return result


@router.post("")
def analyze(q: Query) -> dict[str, Any]:
    if q.start >= q.end:
        raise HTTPException(422, "Expected chronological years")
    with connection() as db:
        town = db.execute(
            """SELECT properties->>'nom' AS name,ST_AsGeoJSON(geom,12)::json AS geom,
            d.sha256 FROM orbitrisk.observation JOIN orbitrisk.dataset d ON dataset_id=d.id
            WHERE topic='contours_communaux' AND d.territory='33' AND properties->>'code'=%s
            ORDER BY d.id DESC LIMIT 1""",
            (q.code,),
        ).fetchone()
        if not town:
            raise HTTPException(404, "Unknown municipality")
        try:
            if q.topic in CLASSES:
                zone = shape(town["geom"])
                if q.area:
                    zone = zone.intersection(geometry_from_feature(q.area.model_dump()))
                if not zone.area:
                    raise ValueError("Empty footprint")
                result = measure(zone, q.topic, q.start, q.end)
                result["metadata"].update(boundary=mapping(zone), boundary_sha256=town["sha256"])
            elif q.topic == "buildings":
                dates = [
                    r["edition"]
                    for r in db.execute(
                        """SELECT edition FROM orbitrisk.source_release
                 WHERE layer='batiments' AND commune=%s AND extract(year FROM edition) IN (%s,%s)
                 ORDER BY edition""",
                        (q.code, q.start, q.end),
                    )
                ]
                if len(dates) != 2 or dates[0].year != q.start or dates[1].year != q.end:
                    raise HTTPException(409, "Missing or ambiguous editions")
                db.execute("SET LOCAL statement_timeout = '120s'")
                result = compare(
                    db,
                    ComparisonRequest(commune=q.code, before=dates[0], after=dates[1], area=q.area),
                    cache_dir=get_settings().cache_dir / "map",
                )
                meta = result["metadata"]
                meta.update(
                    boundary=q.area.geometry.model_dump() if q.area else town["geom"],
                    unit="m²",
                    series=[
                        dict(year=q.start, value=meta["before_m2"]),
                        dict(year=q.end, value=meta["after_m2"]),
                    ],
                    gain=meta["gain_m2"],
                    loss=meta["loss_m2"],
                )
            else:
                if q.area:
                    raise HTTPException(422, "Object surveys require a whole municipality")
                result = objects(db, q)
        except (ValueError, CoverageError) as exc:
            raise HTTPException(422, str(exc)) from exc
    result["metadata"].update(code=q.code, name=town["name"], topic=q.topic)
    return result


@router.get("/territories")
def territories(
    x: territory.Primary = "built",
    y: territory.Secondary = "vegetation",
    start: int = 2017,
    end: int = 2023,
    relative: bool = True,
) -> dict[str, Any]:
    if x == y or start >= end:
        raise HTTPException(422, "Select distinct indicators and chronological years")
    cache: dict[str, Any] = {}
    if x == "pool":
        if (start, end) != (2021, 2024) or y in CLASSES or relative:
            raise HTTPException(422, "Pool counts require the 2021–2024 climate comparison")
    else:
        if start not in YEARS or end not in YEARS:
            raise HTTPException(422, "Outside land cover years")
        if not CACHE.is_file():
            raise HTTPException(503, "Build municipal totals first")
        cache = json.loads(CACHE.read_bytes())
    with connection() as db:
        towns = map_towns(db, cache, 2154)
        surveys = pool_surveys(db) if x == "pool" else {}
    return dict(
        **territory.compare(towns, cache.get("rows", {}), surveys, x, y, start, end, relative),
        boundary=towns[0]["sha256"],
        assets=cache.get("assets", {}),
        x=x,
        y=y,
        start=start,
        end=end,
        relative=relative,
    )


def map_towns(db: Any, cache: dict[str, Any], srid: Literal[2154, 32630]) -> list[dict[str, Any]]:
    towns = db.execute(f"""SELECT properties->>'code' AS code, properties->>'nom' AS name,
        ST_Y(ST_PointOnSurface(geom)) AS lat, ST_X(ST_PointOnSurface(geom)) AS lon,
        ST_AsSVG(ST_SimplifyPreserveTopology(ST_Transform(geom,{srid}),60),0,0) AS path,
        ST_X(ST_Transform(ST_PointOnSurface(geom),{srid})) AS x,
        ST_Y(ST_Transform(ST_PointOnSurface(geom),{srid})) AS y,
        d.sha256 FROM orbitrisk.observation JOIN orbitrisk.dataset d ON dataset_id=d.id
        WHERE dataset_id=({BOUNDARY}) ORDER BY code""").fetchall()
    if not towns:
        raise HTTPException(404, "Missing municipal boundaries")
    if cache and cache["boundary"] != towns[0]["sha256"]:
        raise HTTPException(409, "Rebuild municipal totals after boundary update")
    return list(towns)


def pool_surveys(db: Any) -> dict[str, Any]:
    return {
        r["code"]: r
        for r in db.execute("""SELECT DISTINCT ON (code)
                id,code,summary FROM orbitrisk.municipal_survey
                WHERE COALESCE(result->>'target','pool')='pool'
                AND summary->'comparisons' @> '[{"start":2021,"end":2024}]'::jsonb
                AND summary->>'threshold'='0.75'
                AND summary->>'covered_m2'=summary->>'area_m2'
                ORDER BY code,id DESC""")
    }


@router.get("/timeline")
def playback() -> dict[str, Any]:
    cache = json.loads(CACHE.read_bytes()) if CACHE.is_file() else {}
    with connection() as db:
        towns = map_towns(db, cache, 32630)
        surveys = pool_surveys(db)
    grid = None
    if cache and transitions.CACHE.is_file():
        candidate = json.loads(transitions.CACHE.read_bytes())
        if all(candidate[k] == cache[k] for k in ("boundary", "assets")):
            grid = {k: v for k, v in candidate.items() if k not in ("boundary", "assets")}
    return timeline.series(towns, cache, surveys, grid)
