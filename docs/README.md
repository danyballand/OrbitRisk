# Documentation

## Results

- [International yield comparisons](INTERNATIONAL.md) combine [national yields](GLOBAL_HARVEST.md), [regional crop calendars](GLOBAL_CALENDAR.md) and [geographic tests](GLOBAL_TRANSFER.md) across five crops.
- [Spring yields across five crops](SEASON_YIELDS.md) compares [satellite soil moisture](SEASON_SOIL.md), [local weather anomalies](SEASON_CLIMATE.md) and [nonlinear models](SEASON_MODELS.md) on matched harvests.
- [Pre-harvest wine yields](PREHARVEST.md) estimates wine yields from dated inputs and compares three issue dates on matched harvests.
- [Agricultural potential](LAND_POTENTIAL.md) combines soil, slope, water deficits and climate, compares the results with Landsat cropland cover and evaluates historical yields in France.
- [Climate territories](CLIMATE_TERRITORIES.md) maps [persistent changes](EARTH_SHIFT.md) on a [fixed global climate grid](EARTH_GRID.md) and checks how the results vary across products and spatial scales.
- [Agricultural observatory](OBSERVATORY.md) brings together [climate suitability](CLIMATE_SHIFT.md), [field changes](PARCEL_CHANGE.md) and [forecast stability](CROP_ROBUSTNESS.md) in one dashboard with an offline edition.
- [Crop comparison](CROP_COMPARISON.md) maps July yield risks for five crops over seven seasons, with [model calibration and tree ensembles](CROP_MODELS.md) and [weather, vegetation and soil observations](CROP_OBSERVATIONS.md).
- [Expanded vineyard network](WINE_NETWORK.md) tests July forecasts on 35 departments and compares them with the original ten-site network on the same harvests.
- [Vineyard imagery and soil water](WINE_FUSION.md) compares dated Sentinel-2 images, regional vegetation and soil indicators on matched weather backtests.
- [Multirisk vineyard forecasts](WINE_RISKS.md) compares frost, dry spells, heat and heavy rain on matched harvests at four issue dates.
- [Local stations and satellite coverage](WINE_STATIONS.md) compares frost observations and paired vineyard images across four data combinations.
- [Vineyards before and after frost](WINE_FROST.md) pairs Sentinel-2 images, annual parcel interiors and frost reports with seasonal comparisons and dated harvest tests.
- [Nearby vineyard forecasts](WINE_LOCAL.md) evaluates local risk rankings, frost episodes and retrospective soil and satellite measurements on matched department pairs.
- [Wine risk calibration](WINE_CALIBRATION.md) compares local weather forecasts with estimates from the rest of the network using only earlier, published harvests.
- [Vineyard alerts and models](WINE_MODELS.md) evaluates four methods and 15 thresholds on matched harvests and maps the results by year.
- [Four vineyard forecast dates](WINE_CALENDAR.md) compares matched harvests, training histories and updated vineyard footprints from May to August.
- [Vineyards and local spring anomalies](VINEYARDS.md) compares historical vineyard footprints with full Sentinel-2 windows and checks local weather departures against past harvests.
- [Metropolitan weather network](COVERAGE.md) tests vineyard yield forecasts on 289 harvests and checks the effect of departments sharing weather stations.
- [Spring weather and satellite trajectories](SPRING.md) compares July forecasts for vineyard yield declines with historical frequencies on matched harvests.
- [Forecasts with version cutoffs](DATED.md) replays July 1 from 2022 to 2025 using dated Sentinel-2 and SYNOP observations, with an independent check of crop rotation.
- [Sentinel-2 by crop](FIELDS.md) compares whole sites and annual parcel masks on identical dates for five crops, with georeferenced imagery and an offline report.
- [Crop calendars and early warnings](PHENOLOGY.md) evaluates thermal time, vegetation trajectories and three surveillance budgets from 2019 to 2025.
- [Yield model selection](SELECTION.md) compares historical selection, abstention and first alerts on held-out regions.
- [Agricultural signals](SIGNALS.md) compares the predictive value of soil water, weather extremes, MODIS anomalies and Sentinel-2 observations on cropped parcels.
- [Yield alerts on unseen regions](RELIABILITY.md) compares two false alarm limits and explains individual predictions across five crops.
- [Early yield alerts](ALERTS.md) replays the national comparison at four dates.
- [2022 drought validation report](2022_DROUGHT_VALIDATION_REPORT.md): readout across all 10 parcels
- [Bordeaux batch](BORDEAUX_2022_BATCH_VALIDATION.md) and [Languedoc batch](LANGUEDOC_2022_BATCH_VALIDATION.md): per-region detail
- [First real crop-mask benchmark](FIRST_REAL_MASK_BENCHMARK.md): RPG outline vs raw parcel average

## Method

- [Architecture](ARCHITECTURE.md): pipeline from parcel polygon to verdict
- [2022 validation protocol](VALIDATION_2022_DROUGHT.md): regions, indices, baseline and acceptance rules, written before the run
- [NDMI trigger calibration](NDMI_TRIGGER_CALIBRATION.md): why the thresholds are what they are
- [Architecture decision records](adr/): the choices that shaped the engine

## Using the code

- [Development guide and CLI reference](DEVELOPMENT.md)
- [API contract](API_CONTRACT.md)
- [AOI batch manifest format](AOI_BATCH_MANIFEST.md)
- [Artifact storage](ARTIFACT_STORAGE.md)

## History

- [archive/](archive/): the original POC plan, status log and roadmap (April-May 2026), kept for context

## Geospatial platform preview

- [Phase 1 seasonal continuity audit](TEMPORAL_AUDIT.md)
- [V2 seasonal endpoint](API_CONTRACT.md#post-v2riskquotelive)
- [Data sources and release inventory](SOURCE_INVENTORY.md)
- [Versioned spatial observations](adr/0006-versioned-geospatial-observations.md)

- [Phase 2 PostGIS pilot and spatial queries](CADASTRE.md)
- [Phase 3 coverage changes, API and exports](CADASTRE_CHANGES.md)
- [Phase 4 interactive map and browser tests](MAP.md)
