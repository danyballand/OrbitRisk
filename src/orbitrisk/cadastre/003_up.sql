CREATE TABLE IF NOT EXISTS orbitrisk.lineage_run (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    method text NOT NULL,
    releases bigint[] NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (method,releases)
);
CREATE TABLE IF NOT EXISTS orbitrisk.lineage_event (
    run_id bigint REFERENCES orbitrisk.lineage_run(id),
    event_id integer,
    kind text NOT NULL,
    reason text NOT NULL,
    iou double precision,
    gain_m2 double precision,
    loss_m2 double precision,
    candidates jsonb NOT NULL,
    PRIMARY KEY (run_id,event_id)
);
CREATE TABLE IF NOT EXISTS orbitrisk.lineage_node (
    run_id bigint REFERENCES orbitrisk.lineage_run(id),
    release_id bigint,
    ordinal integer,
    entity_id uuid NOT NULL,
    previous_event integer,
    next_event integer,
    PRIMARY KEY(run_id,release_id,ordinal),
    FOREIGN KEY(release_id,ordinal) REFERENCES orbitrisk.feature_version(release_id,ordinal),
    FOREIGN KEY(run_id,previous_event) REFERENCES orbitrisk.lineage_event(run_id,event_id),
    FOREIGN KEY(run_id,next_event) REFERENCES orbitrisk.lineage_event(run_id,event_id)
);
CREATE INDEX IF NOT EXISTS lineage_prev ON orbitrisk.lineage_node(run_id,previous_event);
CREATE INDEX IF NOT EXISTS lineage_next ON orbitrisk.lineage_node(run_id,next_event);
CREATE INDEX IF NOT EXISTS lineage_entity ON orbitrisk.lineage_node(run_id,entity_id);
