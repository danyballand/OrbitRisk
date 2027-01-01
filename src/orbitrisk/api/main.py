from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from orbitrisk.api.alerts import router as alerts_router
from orbitrisk.api.analogues import router as analogues_router
from orbitrisk.api.atlas import router as atlas_router
from orbitrisk.api.cadastre import router as cadastre_router
from orbitrisk.api.catalog import router as catalog_router
from orbitrisk.api.coverage import router as coverage_router
from orbitrisk.api.crop_comparison import router as crop_comparison_router
from orbitrisk.api.dated import router as dated_router
from orbitrisk.api.fields import router as fields_router
from orbitrisk.api.france import router as france_router
from orbitrisk.api.observatory import router as observatory_router
from orbitrisk.api.phenology import router as phenology_router
from orbitrisk.api.phenomena import router as phenomena_router
from orbitrisk.api.reliability import router as reliability_router
from orbitrisk.api.routes import router, v2_router
from orbitrisk.api.season import router as season_router
from orbitrisk.api.selection import router as selection_router
from orbitrisk.api.signals import router as signals_router
from orbitrisk.api.spring import router as spring_router
from orbitrisk.api.surveys import router as surveys_router
from orbitrisk.api.vineyards import router as vineyards_router
from orbitrisk.api.wine_calendar import router as wine_calendar_router
from orbitrisk.api.wine_calibration import router as wine_calibration_router
from orbitrisk.api.wine_frost import router as wine_frost_router
from orbitrisk.api.wine_fusion import router as wine_fusion_router
from orbitrisk.api.wine_local import router as wine_local_router
from orbitrisk.api.wine_models import router as wine_models_router
from orbitrisk.api.wine_network import router as wine_network_router
from orbitrisk.api.wine_risks import router as wine_risks_router
from orbitrisk.api.wine_stations import router as wine_stations_router
from orbitrisk.api.world import router as world_router

app = FastAPI(
    title="OrbitRisk API",
    version="0.1.0",
    description="Spatial and temporal data, cadastral change and agricultural risk.",
)

app.include_router(router)
app.include_router(v2_router)
app.include_router(analogues_router)
app.include_router(atlas_router)
app.include_router(season_router)
app.include_router(alerts_router)
app.include_router(reliability_router)
app.include_router(signals_router)
app.include_router(selection_router)
app.include_router(observatory_router)
app.include_router(phenology_router)
app.include_router(fields_router)
app.include_router(crop_comparison_router)
app.include_router(dated_router)
app.include_router(spring_router)
app.include_router(coverage_router)
app.include_router(vineyards_router)
app.include_router(wine_calendar_router)
app.include_router(wine_calibration_router)
app.include_router(wine_frost_router)
app.include_router(wine_fusion_router)
app.include_router(wine_local_router)
app.include_router(wine_models_router)
app.include_router(wine_network_router)
app.include_router(wine_risks_router)
app.include_router(wine_stations_router)
app.include_router(cadastre_router)
app.include_router(surveys_router)
app.include_router(phenomena_router)
app.include_router(france_router)
app.include_router(world_router)
app.include_router(catalog_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# The API remains usable from installations without a frontend build.
web_root = Path(__file__).resolve().parents[3] / "web" / "dist"
if (web_root / "index.html").is_file():
    app.mount("/map", StaticFiles(directory=web_root, html=True), name="map")

    @app.get("/", include_in_schema=False)
    def explorer() -> RedirectResponse:
        return RedirectResponse("/map/")
