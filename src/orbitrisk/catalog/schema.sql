CREATE TABLE IF NOT EXISTS orbitrisk.dataset (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic text NOT NULL,
    title text NOT NULL,
    source text NOT NULL,
    source_url text NOT NULL,
    license text NOT NULL,
    territory text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('vector','measurement','raster')),
    unit text,
    start_date date NOT NULL,
    end_date date NOT NULL CHECK (end_date >= start_date),
    sha256 text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((unit IS NOT NULL) = (kind <> 'vector'))
);
-- Upgrade the two checks from the phase 6 schema without changing existing IDs.
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_constraint WHERE conrelid='orbitrisk.dataset'::regclass
            AND conname='dataset_kind_check' AND pg_get_constraintdef(oid) NOT LIKE '%raster%') THEN
        ALTER TABLE orbitrisk.dataset DROP CONSTRAINT dataset_kind_check,
            DROP CONSTRAINT dataset_check1;
        ALTER TABLE orbitrisk.dataset ADD CONSTRAINT dataset_kind_check
            CHECK (kind IN ('vector','measurement','raster')),
            ADD CONSTRAINT dataset_check1 CHECK ((unit IS NOT NULL) = (kind <> 'vector'));
    END IF;
END $$;
CREATE TABLE IF NOT EXISTS orbitrisk.raster_frame (
    dataset_id bigint REFERENCES orbitrisk.dataset(id),
    observed_on date,
    geotiff bytea NOT NULL,
    footprint geometry(Polygon,4326) NOT NULL,
    PRIMARY KEY (dataset_id,observed_on)
);
CREATE TABLE IF NOT EXISTS orbitrisk.observation (
    dataset_id bigint REFERENCES orbitrisk.dataset(id),
    ordinal integer,
    observed_on date,
    value double precision,
    properties jsonb NOT NULL,
    geom geometry(Geometry,4326) NOT NULL,
    PRIMARY KEY (dataset_id, ordinal),
    CHECK ((observed_on IS NULL) = (value IS NULL)),
    CHECK (NOT ST_IsEmpty(geom) AND ST_IsValid(geom)
       AND ST_CoveredBy(geom, ST_MakeEnvelope(-180,-90,180,90,4326)))
);
CREATE INDEX IF NOT EXISTS observation_geometry ON orbitrisk.observation USING gist(geom);
CREATE INDEX IF NOT EXISTS observation_date ON orbitrisk.observation(dataset_id,observed_on);

-- Keep the existing, independently versioned cadastral tables authoritative.
CREATE OR REPLACE VIEW orbitrisk.catalog AS
SELECT 'cadastre-' || id AS key, layer AS topic,
    CASE layer WHEN 'batiments' THEN 'Bâtiments' WHEN 'parcelles' THEN 'Parcelles'
        ELSE 'Limites communales' END AS title,
    source, source_url, license, commune AS territory, 'vector' AS kind,
    NULL::text AS unit, edition AS start_date, edition AS end_date, sha256,
    feature_count AS records
FROM orbitrisk.source_release
UNION ALL
SELECT 'dataset-' || d.id, topic, title, source, source_url, license, territory, kind,
    unit, start_date, end_date, sha256, count(o.ordinal)
FROM orbitrisk.dataset d LEFT JOIN orbitrisk.observation o ON d.id=o.dataset_id
GROUP BY d.id;

CREATE TABLE IF NOT EXISTS orbitrisk.detection_scene (
    dataset_id bigint REFERENCES orbitrisk.dataset(id),
    block text,
    metadata jsonb NOT NULL,
    preview bytea NOT NULL,
    PRIMARY KEY (dataset_id,block)
);

CREATE TABLE IF NOT EXISTS orbitrisk.municipal_survey (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    boundary_id bigint NOT NULL REFERENCES orbitrisk.dataset(id),
    code text NOT NULL,
    sha256 text NOT NULL UNIQUE,
    summary jsonb NOT NULL,
    result jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS survey_by_commune ON orbitrisk.municipal_survey(code,id DESC);
