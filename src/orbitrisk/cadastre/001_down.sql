-- Only roll back an empty schema. Loaded snapshots must be preserved.
DO $$
BEGIN
    LOCK TABLE orbitrisk.source_release IN ACCESS EXCLUSIVE MODE;
    IF EXISTS (SELECT FROM orbitrisk.source_release) THEN
        RAISE EXCEPTION 'Refusing to remove imported releases';
    END IF;
END $$;
DROP VIEW orbitrisk.release_inventory;
DROP FUNCTION orbitrisk.normalize_polygon(jsonb);
DROP TABLE orbitrisk.feature_version;
DROP TABLE orbitrisk.source_release;
DROP SCHEMA orbitrisk;
