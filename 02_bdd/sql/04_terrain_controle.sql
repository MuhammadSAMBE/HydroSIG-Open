-- Données terrain brutes et suivi du contrôle qualité.
-- Les relevés restent stockés tels qu'ils ont été reçus : le patrimoine n'est
-- mis à jour qu'après appariement, ce qui garde la trace de chaque correction.

CREATE TABLE terrain.lot_import (
    id_lot bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type_fichier text NOT NULL CHECK (type_fichier IN ('CSV', 'DXF', 'RASTER', 'GPKG')),
    nom_fichier text NOT NULL,
    empreinte_sha256 text NOT NULL UNIQUE CHECK (length(empreinte_sha256) = 64),
    date_import timestamptz NOT NULL DEFAULT now(),
    nb_lus integer NOT NULL DEFAULT 0,
    nb_integres integer NOT NULL DEFAULT 0,
    nb_rejetes integer NOT NULL DEFAULT 0
);
COMMENT ON TABLE terrain.lot_import IS 'Fichier reçu et intégré ; l''empreinte empêche d''intégrer deux fois le même fichier';
COMMENT ON COLUMN terrain.lot_import.type_fichier IS 'CSV (relevés), DXF (récolement), RASTER (plan scanné) ou GPKG (saisies QField)';
COMMENT ON COLUMN terrain.lot_import.nom_fichier IS 'Nom du fichier reçu';
COMMENT ON COLUMN terrain.lot_import.empreinte_sha256 IS 'Empreinte SHA-256 du contenu';
COMMENT ON COLUMN terrain.lot_import.date_import IS 'Date d''intégration';
COMMENT ON COLUMN terrain.lot_import.nb_lus IS 'Objets lus';
COMMENT ON COLUMN terrain.lot_import.nb_integres IS 'Objets intégrés';
COMMENT ON COLUMN terrain.lot_import.nb_rejetes IS 'Objets rejetés';

CREATE TABLE terrain.releve (
    id_releve bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_lot bigint NOT NULL REFERENCES terrain.lot_import ON DELETE CASCADE,
    matricule text NOT NULL,
    code_objet text,
    x numeric(10, 3) NOT NULL,
    y numeric(11, 3) NOT NULL,
    z numeric(7, 3),
    profondeur_m numeric(5, 2),
    precision_xy_m numeric(5, 3),
    precision_z_m numeric(5, 3),
    date_leve date,
    id_noeud bigint REFERENCES reseau.noeud ON DELETE SET NULL,
    distance_appariement_m numeric(7, 3),
    methode_appariement text CHECK (methode_appariement IN ('CODE', 'PROXIMITE')),
    ecart_xy_m numeric(7, 3),
    ecart_z_tn_m numeric(7, 3),
    ecart_radier_m numeric(7, 3),
    incertitude_xy_avant_m numeric(5, 2),
    incertitude_z_avant_m numeric(5, 2),
    statut text NOT NULL DEFAULT 'NON_APPARIE'
        CHECK (statut IN ('APPARIE', 'NON_APPARIE', 'REJETE')),
    motif text,
    geom geometry(Point, 2154) NOT NULL
);
COMMENT ON TABLE terrain.releve IS 'Point levé sur le terrain (tampon de regard, ouvrage), avant appariement';
COMMENT ON COLUMN terrain.releve.id_lot IS 'Lot d''import d''origine';
COMMENT ON COLUMN terrain.releve.matricule IS 'Numéro du point dans le carnet du topographe';
COMMENT ON COLUMN terrain.releve.code_objet IS 'Code de l''objet levé, quand le topographe l''a renseigné';
COMMENT ON COLUMN terrain.releve.x IS 'X Lambert 93 (m)';
COMMENT ON COLUMN terrain.releve.y IS 'Y Lambert 93 (m)';
COMMENT ON COLUMN terrain.releve.z IS 'Altitude du tampon (m, NGF-IGN69)';
COMMENT ON COLUMN terrain.releve.profondeur_m IS 'Profondeur mesurée du radier sous le tampon (m)';
COMMENT ON COLUMN terrain.releve.precision_xy_m IS 'Précision planimétrique annoncée par l''appareil (m)';
COMMENT ON COLUMN terrain.releve.precision_z_m IS 'Précision altimétrique annoncée (m)';
COMMENT ON COLUMN terrain.releve.date_leve IS 'Date du levé';
COMMENT ON COLUMN terrain.releve.id_noeud IS 'Nœud du patrimoine apparié';
COMMENT ON COLUMN terrain.releve.distance_appariement_m IS 'Distance entre le point levé et le nœud apparié (m)';
COMMENT ON COLUMN terrain.releve.methode_appariement IS 'CODE (numéro de regard noté) ou PROXIMITE (regard le plus proche sans ambiguïté)';
COMMENT ON COLUMN terrain.releve.ecart_xy_m IS 'Écart planimétrique entre la position en base avant intégration et le levé (m)';
COMMENT ON COLUMN terrain.releve.ecart_z_tn_m IS 'Cote tampon levée moins cote terrain en base avant intégration (m)';
COMMENT ON COLUMN terrain.releve.ecart_radier_m IS 'Cote radier levée moins cote radier en base avant intégration (m)';
COMMENT ON COLUMN terrain.releve.incertitude_xy_avant_m IS 'Incertitude XY déclarée en base avant intégration (m)';
COMMENT ON COLUMN terrain.releve.incertitude_z_avant_m IS 'Incertitude Z déclarée en base avant intégration (m)';
COMMENT ON COLUMN terrain.releve.statut IS 'APPARIE, NON_APPARIE ou REJETE';
COMMENT ON COLUMN terrain.releve.motif IS 'Motif du rejet ou du non-appariement';
COMMENT ON COLUMN terrain.releve.geom IS 'Position levée, Lambert 93';

CREATE TABLE terrain.objet_recolement (
    id_objet bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_lot bigint NOT NULL REFERENCES terrain.lot_import ON DELETE CASCADE,
    calque text NOT NULL,
    type_entite text NOT NULL,
    attributs jsonb NOT NULL DEFAULT '{}'::jsonb,
    code_objet text,
    statut text NOT NULL DEFAULT 'LU'
        CHECK (statut IN ('LU', 'INTEGRE', 'EXISTANT', 'REJETE')),
    motif text,
    geom geometry(Geometry, 2154) NOT NULL
);
COMMENT ON TABLE terrain.objet_recolement IS 'Entité lue dans un plan de récolement DXF';
COMMENT ON COLUMN terrain.objet_recolement.id_lot IS 'Lot d''import d''origine';
COMMENT ON COLUMN terrain.objet_recolement.calque IS 'Calque DXF';
COMMENT ON COLUMN terrain.objet_recolement.type_entite IS 'Type d''entité DXF (INSERT, LWPOLYLINE, ...)';
COMMENT ON COLUMN terrain.objet_recolement.attributs IS 'Attributs de bloc (ATTRIB) et données étendues';
COMMENT ON COLUMN terrain.objet_recolement.code_objet IS 'Code de l''objet du patrimoine créé ou rapproché';
COMMENT ON COLUMN terrain.objet_recolement.statut IS 'LU, INTEGRE (objet créé), EXISTANT (objet déjà en base) ou REJETE';
COMMENT ON COLUMN terrain.objet_recolement.motif IS 'Motif du rejet ou écart constaté avec la base';
COMMENT ON COLUMN terrain.objet_recolement.geom IS 'Géométrie, Lambert 93';

CREATE TABLE terrain.plan_scanne (
    id_plan bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_lot bigint NOT NULL REFERENCES terrain.lot_import ON DELETE CASCADE,
    nb_points_calage smallint NOT NULL CHECK (nb_points_calage >= 3),
    transformation text NOT NULL,
    rms_m numeric(6, 3) NOT NULL,
    fichier_geotiff text NOT NULL,
    emprise geometry(Polygon, 2154)
);
COMMENT ON TABLE terrain.plan_scanne IS 'Plan papier scanné et géoréférencé par points de calage';
COMMENT ON COLUMN terrain.plan_scanne.id_lot IS 'Lot d''import d''origine';
COMMENT ON COLUMN terrain.plan_scanne.nb_points_calage IS 'Nombre de points de calage utilisés';
COMMENT ON COLUMN terrain.plan_scanne.transformation IS 'Transformation appliquée (affine, polynomiale)';
COMMENT ON COLUMN terrain.plan_scanne.rms_m IS 'Erreur moyenne quadratique des résidus de calage (m)';
COMMENT ON COLUMN terrain.plan_scanne.fichier_geotiff IS 'Chemin du GeoTIFF produit';
COMMENT ON COLUMN terrain.plan_scanne.emprise IS 'Emprise géoréférencée du plan';

CREATE INDEX releve_geom_idx ON terrain.releve USING gist (geom);
CREATE INDEX objet_recolement_geom_idx ON terrain.objet_recolement USING gist (geom);

CREATE TABLE controle.regle (
    code text PRIMARY KEY,
    famille text NOT NULL CHECK (famille IN ('TOPOLOGIE', 'ATTRIBUT', 'TOPOGRAPHIE', 'HYDRAULIQUE')),
    libelle text NOT NULL,
    gravite text NOT NULL REFERENCES ref.gravite,
    element_iso19157 text NOT NULL,
    correction_auto boolean NOT NULL DEFAULT false,
    description text
);
COMMENT ON TABLE controle.regle IS 'Catalogue des règles de contrôle (chargé depuis 05_controles/regles.yml)';
COMMENT ON COLUMN controle.regle.code IS 'Code de la règle (ex. TOPO_001)';
COMMENT ON COLUMN controle.regle.famille IS 'Topologie, attributs, topographie ou hydraulique';
COMMENT ON COLUMN controle.regle.libelle IS 'Intitulé court';
COMMENT ON COLUMN controle.regle.gravite IS 'Gravité des anomalies produites';
COMMENT ON COLUMN controle.regle.element_iso19157 IS 'Élément de qualité ISO 19157 mesuré';
COMMENT ON COLUMN controle.regle.correction_auto IS 'Vrai si une correction automatique est prévue';
COMMENT ON COLUMN controle.regle.description IS 'Description de la règle et de son seuil';

CREATE TABLE controle.execution (
    id_execution bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date_debut timestamptz NOT NULL DEFAULT now(),
    date_fin timestamptz,
    version text NOT NULL,
    parametres jsonb NOT NULL DEFAULT '{}'::jsonb
);
COMMENT ON TABLE controle.execution IS 'Passage de la chaîne de contrôle';
COMMENT ON COLUMN controle.execution.date_debut IS 'Début du passage';
COMMENT ON COLUMN controle.execution.date_fin IS 'Fin du passage';
COMMENT ON COLUMN controle.execution.version IS 'Version du logiciel';
COMMENT ON COLUMN controle.execution.parametres IS 'Seuils utilisés';

CREATE TABLE controle.anomalie (
    id_anomalie bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_execution bigint NOT NULL REFERENCES controle.execution ON DELETE CASCADE,
    code_regle text NOT NULL REFERENCES controle.regle,
    table_objet text NOT NULL,
    id_objet bigint,
    code_objet text,
    code_lie text,
    message text NOT NULL,
    valeur numeric,
    statut text NOT NULL DEFAULT 'A_TRAITER' REFERENCES ref.statut_anomalie,
    date_detection timestamptz NOT NULL DEFAULT now(),
    verification_terrain text CHECK (verification_terrain IN ('CONFIRMEE', 'INFIRMEE', 'NON_VERIFIABLE')),
    commentaire_terrain text,
    date_verification timestamptz,
    geom geometry(Point, 2154),
    CONSTRAINT anomalie_infirmee_justifiee
        CHECK (verification_terrain IS DISTINCT FROM 'INFIRMEE' OR commentaire_terrain IS NOT NULL)
);
COMMENT ON TABLE controle.anomalie IS 'Anomalie détectée, localisée par un point pour la couche QGIS';
COMMENT ON COLUMN controle.anomalie.id_execution IS 'Passage qui a détecté l''anomalie';
COMMENT ON COLUMN controle.anomalie.code_regle IS 'Règle en défaut';
COMMENT ON COLUMN controle.anomalie.table_objet IS 'Table de l''objet concerné';
COMMENT ON COLUMN controle.anomalie.id_objet IS 'Identifiant technique de l''objet';
COMMENT ON COLUMN controle.anomalie.code_objet IS 'Code métier de l''objet';
COMMENT ON COLUMN controle.anomalie.code_lie IS 'Objet de référence : original d''un doublon, nœud concerné, point levé';
COMMENT ON COLUMN controle.anomalie.message IS 'Description lisible de l''anomalie';
COMMENT ON COLUMN controle.anomalie.valeur IS 'Valeur mesurée (écart, pente, distance)';
COMMENT ON COLUMN controle.anomalie.statut IS 'Suivi du traitement';
COMMENT ON COLUMN controle.anomalie.date_detection IS 'Horodatage de détection';
COMMENT ON COLUMN controle.anomalie.verification_terrain IS 'Constat de l''agent sur place (projet QField) : CONFIRMEE, INFIRMEE ou NON_VERIFIABLE';
COMMENT ON COLUMN controle.anomalie.commentaire_terrain IS 'Justification de l''agent, obligatoire si l''anomalie est infirmée';
COMMENT ON COLUMN controle.anomalie.date_verification IS 'Date de la vérification sur le terrain';
COMMENT ON COLUMN controle.anomalie.geom IS 'Localisation de l''anomalie';

CREATE TABLE controle.correction (
    id_correction bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_anomalie bigint NOT NULL REFERENCES controle.anomalie ON DELETE CASCADE,
    action text NOT NULL,
    avant jsonb,
    apres jsonb,
    date_correction timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE controle.correction IS 'Trace des corrections automatiques (valeurs avant et après)';
COMMENT ON COLUMN controle.correction.id_anomalie IS 'Anomalie corrigée';
COMMENT ON COLUMN controle.correction.action IS 'Action réalisée';
COMMENT ON COLUMN controle.correction.avant IS 'Valeurs avant correction';
COMMENT ON COLUMN controle.correction.apres IS 'Valeurs après correction';
COMMENT ON COLUMN controle.correction.date_correction IS 'Horodatage';

CREATE INDEX anomalie_geom_idx ON controle.anomalie USING gist (geom);
CREATE INDEX anomalie_regle_idx ON controle.anomalie (code_regle);
