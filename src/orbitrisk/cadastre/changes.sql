-- Compute in Lambert-93. Only the final display polygons are reprojected.
WITH boundaries AS MATERIALIZED (
    SELECT release_id, ST_Union(geom) AS geom
    FROM orbitrisk.feature_version
    WHERE release_id IN (%(mask_a)s, %(mask_b)s)
    GROUP BY release_id
), limits AS (
    SELECT ST_Intersection(a.geom,b.geom) AS common,
           COALESCE(ST_Transform(ST_GeomFromGeoJSON(%(aoi)s::text),2154),
                    ST_Union(a.geom,b.geom)) AS requested
    FROM boundaries a, boundaries b
    WHERE a.release_id=%(mask_a)s AND b.release_id=%(mask_b)s
), zone AS MATERIALIZED (
    SELECT requested, ST_CollectionExtract(ST_Intersection(common,requested),3) AS geom
    FROM limits
), footprints AS MATERIALIZED (
    -- Clip the dissolved footprint once per date. Intersection distributes
    -- over union and the spatial index prunes features outside the zone.
    SELECT dates.id, COALESCE(
        ST_CollectionExtract(ST_Intersection(z.geom,merged.geom),3),
        ST_GeomFromText('POLYGON EMPTY',2154)) AS geom
    FROM (VALUES (%(a)s::bigint),(%(b)s::bigint)) AS dates(id)
    CROSS JOIN zone z
    CROSS JOIN LATERAL (
        SELECT ST_Union(f.geom ORDER BY f.ordinal) AS geom
        FROM orbitrisk.feature_version f
        WHERE f.release_id=dates.id AND f.geom && z.geom
    ) merged
), changes AS MATERIALIZED (
    SELECT ST_Area(z.requested) AS requested_m2, ST_Area(z.geom) AS compared_m2,
           ST_Area(a.geom) AS before_m2, ST_Area(b.geom) AS after_m2,
           ST_Difference(b.geom,a.geom) AS gain, ST_Difference(a.geom,b.geom) AS loss,
           ST_Difference(z.requested,z.geom) AS excluded
    FROM footprints a, footprints b, zone z
    WHERE a.id=%(a)s AND b.id=%(b)s
), pieces AS (
    SELECT kind, d.path, ST_Area(d.geom) AS area_m2,
           ST_AsGeoJSON(ST_ForcePolygonCCW(ST_Transform(d.geom,4326)),15,0)::json AS geometry
    FROM changes c
    CROSS JOIN LATERAL (VALUES ('gain',c.gain),('loss',c.loss),('excluded',c.excluded)) v(kind,g)
    CROSS JOIN LATERAL ST_Dump(ST_CollectionExtract(g,3)) d
    WHERE ST_Area(d.geom)>0
)
SELECT requested_m2, compared_m2, before_m2, after_m2, ST_Area(gain) AS gain_m2,
       ST_Area(loss) AS loss_m2, ST_Area(excluded) AS excluded_m2,
       (SELECT coalesce(json_agg(json_build_object(
            'type','Feature','geometry',geometry,'properties',
            json_build_object('kind',kind,'area_m2',area_m2))
            ORDER BY kind, area_m2 DESC, path),'[]'::json) FROM pieces) AS features
FROM changes
