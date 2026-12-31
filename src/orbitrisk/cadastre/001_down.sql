-- Only roll back an empty schema. Loaded snapshots must be preserved.
DO $$
BEGIN
    LOCK TABLE orbitrisk.source_release IN ACCESS EXCLUSIVE MODE;
    IF EXISTS (SELECT FROM orbitrisk.source_release) THEN
        RAISE EXCEPTION 'Refusing to remove imported releases';
    END IF;
    IF to_regclass('orbitrisk.dataset') IS NOT NULL THEN
        LOCK TABLE orbitrisk.dataset IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT FROM orbitrisk.dataset) THEN
            RAISE EXCEPTION 'Refusing to remove imported datasets';
        END IF;
    END IF;
END $$;
DROP VIEW IF EXISTS orbitrisk.catalog;
DROP TABLE IF EXISTS orbitrisk.municipal_survey, orbitrisk.detection_scene, orbitrisk.raster_frame, orbitrisk.observation, orbitrisk.dataset;
DROP TABLE IF EXISTS orbitrisk.lineage_node, orbitrisk.lineage_event, orbitrisk.lineage_run;
DROP VIEW orbitrisk.release_inventory;
DROP FUNCTION orbitrisk.normalize_polygon(jsonb);
DROP TABLE orbitrisk.feature_version;
DROP TABLE orbitrisk.source_release;
DROP SCHEMA orbitrisk;
