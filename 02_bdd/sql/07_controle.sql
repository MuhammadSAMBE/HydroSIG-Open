-- Outils du contrôle qualité : MNT de référence, mise en forme des messages,
-- vue des anomalies pour QGIS.

CREATE EXTENSION IF NOT EXISTS postgis_raster;

CREATE TABLE ref.mnt (
    id_dalle integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rast raster NOT NULL
);
COMMENT ON TABLE ref.mnt IS 'MNT RGE ALTI 1 m du secteur (NGF-IGN69), en dalles de 100 x 100 pixels, pour comparer les cotes terrain';
COMMENT ON COLUMN ref.mnt.id_dalle IS 'Identifiant de la dalle';
COMMENT ON COLUMN ref.mnt.rast IS 'Dalle raster, Lambert 93';
CREATE INDEX mnt_emprise_idx ON ref.mnt USING gist (ST_ConvexHull(rast));

-- Altitude du MNT en un point, interpolée entre les quatre pixels voisins.
CREATE OR REPLACE FUNCTION ref.altitude_mnt(p geometry)
RETURNS double precision
LANGUAGE sql STABLE
AS $$
    SELECT ST_Value(rast, 1, p, true, 'bilinear')
    FROM ref.mnt
    WHERE ST_Intersects(rast, p)
    LIMIT 1
$$;
COMMENT ON FUNCTION ref.altitude_mnt(geometry) IS 'Altitude du MNT de référence au point (interpolation bilinéaire), NULL hors emprise';

-- Nombre à la française pour les messages d'anomalie : 0,35 plutôt que 0.35.
CREATE OR REPLACE FUNCTION controle.fr(valeur numeric, decimales integer DEFAULT 2)
RETURNS text
LANGUAGE sql IMMUTABLE
AS $$
    SELECT replace(round(valeur, decimales)::text, '.', ',')
$$;
COMMENT ON FUNCTION controle.fr(numeric, integer) IS 'Nombre arrondi avec une virgule décimale, pour les messages';

CREATE VIEW controle.v_anomalie AS
SELECT a.id_anomalie, a.id_execution, a.code_regle, r.famille, r.libelle, r.gravite,
       r.element_iso19157, a.table_objet, a.id_objet, a.code_objet, a.code_lie, a.message, a.valeur,
       a.statut, a.date_detection, a.verification_terrain, a.commentaire_terrain,
       a.date_verification, a.geom
FROM controle.anomalie a
JOIN controle.regle r ON r.code = a.code_regle;
COMMENT ON VIEW controle.v_anomalie IS 'Anomalies avec le libellé, la famille et la gravité de leur règle (couche QGIS)';
