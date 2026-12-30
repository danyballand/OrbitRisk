-- Keep revisions distinct. Count intersecting polygons and measure their union.
WITH area AS (
    SELECT ST_Transform(ST_GeomFromGeoJSON(%s::jsonb),2154) AS geom
)
SELECT r.id, r.edition, r.layer, r.sha256,
       count(f.ordinal) AS intersections,
       count(*) FILTER (WHERE ST_Area(ST_Intersection(f.geom,a.geom)) >= 100) AS overlap_100m2,
       round(ST_Area(ST_Union(ST_Intersection(f.geom,a.geom)))::numeric,2) AS covered_m2
FROM orbitrisk.source_release r
CROSS JOIN area a
LEFT JOIN orbitrisk.feature_version f ON f.release_id=r.id AND ST_Intersects(f.geom,a.geom)
WHERE r.commune=%s
GROUP BY r.id ORDER BY r.edition,r.layer,r.id
