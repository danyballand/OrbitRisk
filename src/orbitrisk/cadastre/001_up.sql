CREATE SCHEMA IF NOT EXISTS orbitrisk;
CREATE TABLE IF NOT EXISTS orbitrisk.source_release (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source text NOT NULL,
    license text NOT NULL,
    commune text NOT NULL,
    layer text NOT NULL CHECK (layer IN ('batiments','parcelles')),
    edition date NOT NULL,
    source_url text NOT NULL,
    sha256 text NOT NULL,
    source_srid integer NOT NULL DEFAULT 4326 CHECK (source_srid = 4326),
    feature_count integer NOT NULL CHECK (feature_count >= 0),
    imported_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (source, commune, layer, edition, sha256)
);

CREATE TABLE IF NOT EXISTS orbitrisk.feature_version (
    release_id bigint NOT NULL REFERENCES orbitrisk.source_release(id),
    ordinal integer NOT NULL CHECK (ordinal > 0),
    raw_feature jsonb NOT NULL,
    source_id text GENERATED ALWAYS AS
        (coalesce(raw_feature->>'id', raw_feature #>> '{properties,id}')) STORED,
    geom geometry(MultiPolygon,2154),
    quality text NOT NULL CHECK (quality IN ('valid','repaired','quarantined')),
    reason text,
    PRIMARY KEY (release_id, ordinal),
    CHECK ((geom IS NULL) = (quality = 'quarantined')),
    CHECK ((reason IS NULL) = (quality = 'valid')),
    CHECK (geom IS NULL OR (ST_IsValid(geom) AND ST_Area(geom) > 0))
);
CREATE INDEX IF NOT EXISTS feature_geom ON orbitrisk.feature_version USING gist(geom);
CREATE INDEX IF NOT EXISTS feature_source_id ON orbitrisk.feature_version(source_id)
    WHERE source_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS release_lookup ON orbitrisk.source_release(commune, layer, edition);

-- Return one row for every input, including malformed and collapsed shapes.
CREATE OR REPLACE FUNCTION orbitrisk.normalize_polygon(doc jsonb,
    OUT geom geometry, OUT quality text, OUT reason text)
LANGUAGE plpgsql AS $$
DECLARE
    shape geometry;
BEGIN
    quality := 'quarantined';
    IF doc IS NULL OR coalesce(doc->>'type','') NOT IN ('Polygon','MultiPolygon') THEN
        reason := 'missing_or_non_polygon';
        RETURN;
    END IF;
    BEGIN
        shape := ST_Force2D(ST_GeomFromGeoJSON(doc));
    EXCEPTION WHEN data_exception OR internal_error THEN
        reason := 'invalid_geojson';
        RETURN;
    END;
    IF shape IS NULL OR ST_IsEmpty(shape) OR ST_SRID(shape) <> 4326
       OR NOT (shape @ ST_MakeEnvelope(-6,41,10,52,4326)) THEN
        reason := 'outside_metropolitan_pilot_or_empty';
        RETURN;
    END IF;
    shape := ST_Transform(shape,2154);
    IF NOT ST_IsValid(shape,0) THEN
        reason := ST_IsValidReason(shape);
        shape := ST_CollectionExtract(ST_MakeValid(shape),3);
    END IF;
    IF ST_IsEmpty(shape) OR ST_Area(shape) <= 0 OR NOT ST_IsValid(shape,0) THEN
        reason := coalesce(reason,'no_valid_polygon');
        RETURN;
    END IF;
    geom := ST_Multi(shape);
    quality := CASE WHEN reason IS NULL THEN 'valid' ELSE 'repaired' END;
END $$;

CREATE OR REPLACE VIEW orbitrisk.release_inventory AS
SELECT r.id, r.source, r.commune, r.layer, r.edition, r.sha256, r.feature_count,
       count(f.ordinal) AS loaded,
       count(*) FILTER (WHERE f.quality = 'valid') AS valid,
       count(*) FILTER (WHERE f.quality = 'repaired') AS repaired,
       count(*) FILTER (WHERE f.quality = 'quarantined') AS quarantined
FROM orbitrisk.source_release r
LEFT JOIN orbitrisk.feature_version f ON f.release_id = r.id
GROUP BY r.id;
