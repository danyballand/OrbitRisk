CREATE TABLE IF NOT EXISTS orbitrisk.dataset (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic text NOT NULL,
    title text NOT NULL,
    source text NOT NULL,
    source_url text NOT NULL,
    license text NOT NULL,
    territory text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('vector','measurement')),
    unit text,
    start_date date NOT NULL,
    end_date date NOT NULL CHECK (end_date >= start_date),
    sha256 text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((unit IS NOT NULL) = (kind = 'measurement'))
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
FROM orbitrisk.dataset d JOIN orbitrisk.observation o ON d.id=o.dataset_id
GROUP BY d.id;
