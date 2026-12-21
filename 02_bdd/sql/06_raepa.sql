-- Conversion du modèle interne vers le géostandard RAEPA v1.1 (COVADIS, 19 janvier 2017).
-- La conversion est portée par des vues : l'export reste toujours à jour et la
-- correspondance champ par champ est lisible directement dans le SQL.
-- Table de correspondance détaillée : 02_bdd/raepa/correspondance_raepa.csv.

CREATE TABLE raepa.val_raepa (
    liste text NOT NULL,
    code text NOT NULL,
    libelle text NOT NULL,
    PRIMARY KEY (liste, code)
);
COMMENT ON TABLE raepa.val_raepa IS 'Listes de valeurs RAEPA (tables VAL_RAEPA_*), recopiées du standard v1.1';
COMMENT ON COLUMN raepa.val_raepa.liste IS 'Nom de la liste sans le préfixe VAL_RAEPA_';
COMMENT ON COLUMN raepa.val_raepa.code IS 'Code';
COMMENT ON COLUMN raepa.val_raepa.libelle IS 'Libellé';

INSERT INTO raepa.val_raepa VALUES
    ('MATERIAU', '00', 'Indéterminé'), ('MATERIAU', '01', 'Acier'),
    ('MATERIAU', '02', 'Amiante-ciment'), ('MATERIAU', '03', 'Béton âme tôle'),
    ('MATERIAU', '04', 'Béton armé'), ('MATERIAU', '05', 'Béton fibré'),
    ('MATERIAU', '06', 'Béton non armé'), ('MATERIAU', '07', 'Cuivre'),
    ('MATERIAU', '08', 'Fibre ciment'), ('MATERIAU', '09', 'Fibre de verre'),
    ('MATERIAU', '10', 'Fibrociment'), ('MATERIAU', '11', 'Fonte ductile'),
    ('MATERIAU', '12', 'Fonte grise'), ('MATERIAU', '13', 'Grès'),
    ('MATERIAU', '14', 'Maçonné'), ('MATERIAU', '15', 'Meulière'),
    ('MATERIAU', '16', 'PEBD'), ('MATERIAU', '17', 'PEHD annelé'),
    ('MATERIAU', '18', 'PEHD lisse'), ('MATERIAU', '19', 'Plomb'),
    ('MATERIAU', '20', 'PP annelé'), ('MATERIAU', '21', 'PP lisse'),
    ('MATERIAU', '22', 'PRV A'), ('MATERIAU', '23', 'PRV B'),
    ('MATERIAU', '24', 'PVC ancien'), ('MATERIAU', '25', 'PVC BO'),
    ('MATERIAU', '26', 'PVC U annelé'), ('MATERIAU', '27', 'PVC U lisse'),
    ('MATERIAU', '28', 'Tôle galvanisée'), ('MATERIAU', '99', 'Autre'),
    ('MODE_CIRCULATION', '00', 'Indéterminé'), ('MODE_CIRCULATION', '01', 'Gravitaire'),
    ('MODE_CIRCULATION', '02', 'Forcé'), ('MODE_CIRCULATION', '03', 'Sous-vide'),
    ('MODE_CIRCULATION', '99', 'Autre'),
    ('CAT_CANAL_AE', '00', 'Indéterminée'), ('CAT_CANAL_AE', '01', 'Eau brute'),
    ('CAT_CANAL_AE', '02', 'Eau potable'), ('CAT_CANAL_AE', '99', 'Autre'),
    ('FONC_CANAL_AE', '00', 'Indéterminée'), ('FONC_CANAL_AE', '01', 'Transport'),
    ('FONC_CANAL_AE', '02', 'Distribution'), ('FONC_CANAL_AE', '99', 'Autre'),
    ('FONC_APP_AE', '00', 'Indéterminé'), ('FONC_APP_AE', '01', 'Point de branchement'),
    ('FONC_APP_AE', '02', 'Ventouse'), ('FONC_APP_AE', '03', 'Vanne'),
    ('FONC_APP_AE', '04', 'Vidange'), ('FONC_APP_AE', '05', 'Régulateur de pression'),
    ('FONC_APP_AE', '06', 'Hydrant'), ('FONC_APP_AE', '07', 'Compteur'),
    ('FONC_APP_AE', '08', 'Débitmètre'), ('FONC_APP_AE', '99', 'Autre'),
    ('FONC_OUV_AE', '00', 'Indéterminé'), ('FONC_OUV_AE', '01', 'Station de pompage'),
    ('FONC_OUV_AE', '02', 'Station de traitement'), ('FONC_OUV_AE', '03', 'Réservoir'),
    ('FONC_OUV_AE', '04', 'Chambre de comptage'), ('FONC_OUV_AE', '05', 'Captage'),
    ('FONC_OUV_AE', '99', 'Autre'),
    ('CAT_CANAL_ASS', '00', 'Indéterminée'), ('CAT_CANAL_ASS', '01', 'Eaux pluviales'),
    ('CAT_CANAL_ASS', '02', 'Eaux usées'), ('CAT_CANAL_ASS', '03', 'Unitaire'),
    ('CAT_CANAL_ASS', '99', 'Autre'),
    ('FONC_CANAL_ASS', '00', 'Indéterminée'), ('FONC_CANAL_ASS', '01', 'Transport'),
    ('FONC_CANAL_ASS', '02', 'Collecte'), ('FONC_CANAL_ASS', '99', 'Autre'),
    ('TYP_RESEAU_ASS', '01', 'Pluvial'), ('TYP_RESEAU_ASS', '02', 'Eaux usées'),
    ('TYP_RESEAU_ASS', '03', 'Unitaire'),
    ('FONC_APP_ASS', '00', 'Indéterminé'), ('FONC_APP_ASS', '01', 'Point de branchement'),
    ('FONC_APP_ASS', '02', 'Ventouse'), ('FONC_APP_ASS', '03', 'Vanne'),
    ('FONC_APP_ASS', '04', 'Débitmètre'), ('FONC_APP_ASS', '99', 'Autre'),
    ('FONC_OUV_ASS', '00', 'Indéterminé'), ('FONC_OUV_ASS', '01', 'Station de pompage'),
    ('FONC_OUV_ASS', '02', 'Station d''épuration'), ('FONC_OUV_ASS', '03', 'Bassin de stockage'),
    ('FONC_OUV_ASS', '04', 'Déversoir d''orage'), ('FONC_OUV_ASS', '05', 'Rejet'),
    ('FONC_OUV_ASS', '06', 'Regard'), ('FONC_OUV_ASS', '07', 'Avaloir'),
    ('FONC_OUV_ASS', '99', 'Autre'),
    ('SUPPORT_REPARATION', '01', 'Canalisation'), ('SUPPORT_REPARATION', '02', 'Appareillage'),
    ('SUPPORT_REPARATION', '03', 'Ouvrage'),
    ('TYPE_DEFAILLANCE', '00', 'Indéterminée'), ('TYPE_DEFAILLANCE', '01', 'Casse longitudinale'),
    ('TYPE_DEFAILLANCE', '02', 'Casse nette'), ('TYPE_DEFAILLANCE', '03', 'Déboîtement'),
    ('TYPE_DEFAILLANCE', '04', 'Fissure'), ('TYPE_DEFAILLANCE', '05', 'Joint'),
    ('TYPE_DEFAILLANCE', '06', 'Percement'), ('TYPE_DEFAILLANCE', '99', 'Autre'),
    ('QUALITE_GEOLOC', '01', 'Classe A'), ('QUALITE_GEOLOC', '02', 'Classe B'),
    ('QUALITE_GEOLOC', '03', 'Classe C'),
    ('QUALITE_ANPOSE', '00', 'Indéterminée'), ('QUALITE_ANPOSE', '01', 'Certaine'),
    ('QUALITE_ANPOSE', '02', 'Récolement'), ('QUALITE_ANPOSE', '03', 'Projet'),
    ('QUALITE_ANPOSE', '04', 'Mémoire'), ('QUALITE_ANPOSE', '05', 'Déduite');

CREATE TABLE raepa.parametre (
    cle text PRIMARY KEY,
    valeur text NOT NULL
);
COMMENT ON TABLE raepa.parametre IS 'Valeurs fixes de l''export (maître d''ouvrage, exploitant, auteur)';
COMMENT ON COLUMN raepa.parametre.cle IS 'Nom du paramètre';
COMMENT ON COLUMN raepa.parametre.valeur IS 'Valeur';
INSERT INTO raepa.parametre VALUES
    ('mouvrage', 'Maître d''ouvrage fictif'),
    ('gexploit', 'Exploitant fictif'),
    ('sourmaj', 'HydroSIG'),
    ('sourattrib', 'HydroSIG Open');

CREATE FUNCTION raepa.param(nom text) RETURNS text
LANGUAGE sql STABLE AS $$ SELECT valeur FROM raepa.parametre WHERE cle = nom $$;

-- Codes des canalisations raccordées à un nœud, séparés par des virgules
-- (IDCANAMONT et IDCANAVAL acceptent plusieurs identifiants pour les ouvrages).
CREATE FUNCTION raepa.canalisations_amont(id bigint) RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT string_agg(code, ',' ORDER BY code) FROM reseau.canalisation WHERE id_noeud_aval = id
$$;
CREATE FUNCTION raepa.canalisations_aval(id bigint) RETURNS text
LANGUAGE sql STABLE AS $$
    SELECT string_agg(code, ',' ORDER BY code) FROM reseau.canalisation WHERE id_noeud_amont = id
$$;

CREATE VIEW raepa.raepa_canalaep_l AS
SELECT c.code AS idcana, raepa.param('mouvrage') AS mouvrage, raepa.param('gexploit') AS gexploit,
       CASE WHEN c.en_service THEN 'O' ELSE 'N' END AS enservice,
       'N' AS branchemnt,
       m.code_raepa AS materiau, c.diametre_mm AS diametre, c.annee_pose::text AS anfinpose,
       mc.code_raepa AS modecirc, tr.code_raepa_categorie AS contcanaep, f.code_raepa AS fonccanaep,
       na.code AS idnini, nv.code AS idnterm, NULL::text AS idcanppale,
       c.profondeur_moy_m AS profgen, c.annee_pose::text AS andebpose,
       round(c.longueur_m)::integer AS longcana,
       (SELECT count(*) FROM reseau.branchement b WHERE b.id_canalisation = c.id_canalisation)::integer
           AS nbranche,
       pxy.code_raepa AS qualglocxy, pz.code_raepa AS qualglocz,
       c.date_maj::date AS datemaj, raepa.param('sourmaj') AS sourmaj,
       qa.code_raepa AS qualannee, c.date_leve AS dategeoloc, sd.libelle AS sourgeoloc,
       raepa.param('sourattrib') AS sourattrib,
       c.geom
FROM reseau.canalisation c
JOIN ref.type_reseau tr ON tr.code = c.type_reseau AND tr.famille = 'AEP'
JOIN ref.materiau m ON m.code = c.materiau
JOIN ref.mode_circulation mc ON mc.code = c.mode_circulation
JOIN ref.fonction_canalisation f ON f.code = c.fonction
JOIN ref.classe_precision pxy ON pxy.code = c.classe_precision_xy
JOIN ref.classe_precision pz ON pz.code = c.classe_precision_z
JOIN ref.qualite_annee qa ON qa.code = c.qualite_annee
JOIN ref.source_donnee sd ON sd.code = c.source
LEFT JOIN reseau.noeud na ON na.id_noeud = c.id_noeud_amont
LEFT JOIN reseau.noeud nv ON nv.id_noeud = c.id_noeud_aval
UNION ALL
-- Branchements : canalisations avec BRANCHEMNT = 'O', rattachées à leur conduite principale.
SELECT b.code, raepa.param('mouvrage'), raepa.param('gexploit'),
       CASE WHEN b.en_service THEN 'O' ELSE 'N' END, 'O',
       m.code_raepa, b.diametre_mm, b.annee_pose::text,
       '02', '02', '02',
       NULL, NULL, c.code,
       NULL, b.annee_pose::text, round(b.longueur_m)::integer, 0,
       pxy.code_raepa, '03',
       b.date_maj::date, raepa.param('sourmaj'), '00', NULL, sd.libelle,
       raepa.param('sourattrib'),
       b.geom
FROM reseau.branchement b
JOIN reseau.canalisation c ON c.id_canalisation = b.id_canalisation
JOIN ref.materiau m ON m.code = b.materiau
JOIN ref.classe_precision pxy ON pxy.code = b.classe_precision_xy
JOIN ref.source_donnee sd ON sd.code = b.source
WHERE b.type_reseau = 'AEP';
COMMENT ON VIEW raepa.raepa_canalaep_l IS 'RAEPA_CANALAEP_L : canalisations et branchements d''eau potable';

CREATE VIEW raepa.raepa_canalass_l AS
SELECT c.code AS idcana, raepa.param('mouvrage') AS mouvrage, raepa.param('gexploit') AS gexploit,
       CASE WHEN c.en_service THEN 'O' ELSE 'N' END AS enservice,
       'N' AS branchemnt, tr.code_raepa_typreseau AS typreseau,
       m.code_raepa AS materiau, c.diametre_mm AS diametre, c.annee_pose::text AS anfinpose,
       mc.code_raepa AS modecirc, tr.code_raepa_categorie AS contcanass, f.code_raepa AS fonccanass,
       na.code AS idnini, nv.code AS idnterm, NULL::text AS idcanppale,
       c.fe_amont AS zamont, c.fe_aval AS zaval,
       -- Les canalisations sont numérisées de l'amont vers l'aval.
       '1' AS sensecoul,
       c.annee_pose::text AS andebpose, round(c.longueur_m)::integer AS longcana,
       (SELECT count(*) FROM reseau.branchement b WHERE b.id_canalisation = c.id_canalisation)::integer
           AS nbranche,
       pxy.code_raepa AS qualglocxy, pz.code_raepa AS qualglocz,
       c.date_maj::date AS datemaj, raepa.param('sourmaj') AS sourmaj,
       qa.code_raepa AS qualannee, c.date_leve AS dategeoloc, sd.libelle AS sourgeoloc,
       raepa.param('sourattrib') AS sourattrib,
       c.geom
FROM reseau.canalisation c
JOIN ref.type_reseau tr ON tr.code = c.type_reseau AND tr.famille = 'ASS'
JOIN ref.materiau m ON m.code = c.materiau
JOIN ref.mode_circulation mc ON mc.code = c.mode_circulation
JOIN ref.fonction_canalisation f ON f.code = c.fonction
JOIN ref.classe_precision pxy ON pxy.code = c.classe_precision_xy
JOIN ref.classe_precision pz ON pz.code = c.classe_precision_z
JOIN ref.qualite_annee qa ON qa.code = c.qualite_annee
JOIN ref.source_donnee sd ON sd.code = c.source
LEFT JOIN reseau.noeud na ON na.id_noeud = c.id_noeud_amont
LEFT JOIN reseau.noeud nv ON nv.id_noeud = c.id_noeud_aval
UNION ALL
SELECT b.code, raepa.param('mouvrage'), raepa.param('gexploit'),
       CASE WHEN b.en_service THEN 'O' ELSE 'N' END, 'O', tr.code_raepa_typreseau,
       m.code_raepa, b.diametre_mm, b.annee_pose::text,
       '01', tr.code_raepa_categorie, '02',
       NULL, NULL, c.code,
       NULL, NULL, '1',
       b.annee_pose::text, round(b.longueur_m)::integer, 0,
       pxy.code_raepa, '03',
       b.date_maj::date, raepa.param('sourmaj'), '00', NULL, sd.libelle,
       raepa.param('sourattrib'),
       b.geom
FROM reseau.branchement b
JOIN reseau.canalisation c ON c.id_canalisation = b.id_canalisation
JOIN ref.type_reseau tr ON tr.code = b.type_reseau AND tr.famille = 'ASS'
JOIN ref.materiau m ON m.code = b.materiau
JOIN ref.classe_precision pxy ON pxy.code = b.classe_precision_xy
JOIN ref.source_donnee sd ON sd.code = b.source;
COMMENT ON VIEW raepa.raepa_canalass_l IS 'RAEPA_CANALASS_L : canalisations et branchements d''assainissement';

CREATE VIEW raepa.raepa_ouvrass_p AS
SELECT n.code AS idouvrage,
       round(ST_X(n.geom)::numeric, 3) AS x, round(ST_Y(n.geom)::numeric, 3) AS y,
       raepa.param('mouvrage') AS mouvrage, raepa.param('gexploit') AS gexploit,
       tr.code_raepa_typreseau AS typreseau,
       coalesce(t.code_raepa, '06') AS fnouvass,
       n.annee_pose::text AS anfinpose,
       raepa.canalisations_amont(n.id_noeud) AS idcanamont,
       raepa.canalisations_aval(n.id_noeud) AS idcanaval,
       NULL::text AS idcanppale,
       -- Z = altitude du point géolocalisé (tampon) ; les fils d'eau sont dans ZAMONT/ZAVAL.
       n.z_tn AS z,
       n.annee_pose::text AS andebpose,
       pxy.code_raepa AS qualglocxy, pz.code_raepa AS qualglocz,
       n.date_maj::date AS datemaj, raepa.param('sourmaj') AS sourmaj,
       qa.code_raepa AS qualannee, n.date_leve AS dategeoloc, sd.libelle AS sourgeoloc,
       raepa.param('sourattrib') AS sourattrib,
       n.geom
FROM reseau.noeud n
JOIN ref.type_reseau tr ON tr.code = n.type_reseau AND tr.famille = 'ASS'
LEFT JOIN reseau.ouvrage o ON o.id_noeud = n.id_noeud
LEFT JOIN ref.type_ouvrage t ON t.code = o.type_ouvrage
JOIN ref.classe_precision pxy ON pxy.code = n.classe_precision_xy
JOIN ref.classe_precision pz ON pz.code = n.classe_precision_z
JOIN ref.qualite_annee qa ON qa.code = n.qualite_annee
JOIN ref.source_donnee sd ON sd.code = n.source
WHERE n.nature = 'REGARD' OR t.table_raepa = 'OUVRASS';
COMMENT ON VIEW raepa.raepa_ouvrass_p IS 'RAEPA_OUVRASS_P : regards, postes, déversoirs et rejets';

CREATE VIEW raepa.raepa_apparaep_p AS
SELECT n.code AS idappareil,
       round(ST_X(n.geom)::numeric, 3) AS x, round(ST_Y(n.geom)::numeric, 3) AS y,
       raepa.param('mouvrage') AS mouvrage, raepa.param('gexploit') AS gexploit,
       t.code_raepa AS fnappaep, n.annee_pose::text AS anfinpose, o.diametre_mm AS diametre,
       raepa.canalisations_amont(n.id_noeud) AS idcanamont,
       raepa.canalisations_aval(n.id_noeud) AS idcanaval,
       b.code AS idcanppale, NULL::text AS idouvrage,
       n.z_tn AS z, n.annee_pose::text AS andebpose,
       pxy.code_raepa AS qualglocxy, pz.code_raepa AS qualglocz,
       n.date_maj::date AS datemaj, raepa.param('sourmaj') AS sourmaj,
       qa.code_raepa AS qualannee, n.date_leve AS dategeoloc, sd.libelle AS sourgeoloc,
       raepa.param('sourattrib') AS sourattrib,
       n.geom
FROM reseau.noeud n
JOIN reseau.ouvrage o ON o.id_noeud = n.id_noeud
JOIN ref.type_ouvrage t ON t.code = o.type_ouvrage AND t.table_raepa = 'APPARAEP'
LEFT JOIN reseau.branchement b ON b.id_branchement = o.id_branchement
JOIN ref.classe_precision pxy ON pxy.code = n.classe_precision_xy
JOIN ref.classe_precision pz ON pz.code = n.classe_precision_z
JOIN ref.qualite_annee qa ON qa.code = n.qualite_annee
JOIN ref.source_donnee sd ON sd.code = n.source;
COMMENT ON VIEW raepa.raepa_apparaep_p IS 'RAEPA_APPARAEP_P : vannes, vidanges, poteaux incendie et compteurs';

-- Le modèle interne ne gère ni ouvrage AEP (réservoir, captage) ni appareillage
-- d'assainissement : les deux tables sont livrées vides mais avec leur structure.
CREATE VIEW raepa.raepa_ouvraep_p AS
SELECT NULL::text AS idouvrage, NULL::numeric AS x, NULL::numeric AS y,
       NULL::text AS mouvrage, NULL::text AS gexploit, NULL::text AS fnouvaep,
       NULL::text AS anfinpose, NULL::text AS idcanamont, NULL::text AS idcanaval,
       NULL::text AS idcanppale, NULL::numeric AS z, NULL::text AS andebpose,
       NULL::text AS qualglocxy, NULL::text AS qualglocz, NULL::date AS datemaj,
       NULL::text AS sourmaj, NULL::text AS qualannee, NULL::date AS dategeoloc,
       NULL::text AS sourgeoloc, NULL::text AS sourattrib,
       NULL::geometry(Point, 2154) AS geom
WHERE false;
COMMENT ON VIEW raepa.raepa_ouvraep_p IS 'RAEPA_OUVRAEP_P : vide (pas d''ouvrage AEP dans le périmètre)';

CREATE VIEW raepa.raepa_apparass_p AS
SELECT NULL::text AS idappareil, NULL::numeric AS x, NULL::numeric AS y,
       NULL::text AS mouvrage, NULL::text AS gexploit, NULL::text AS typreseau,
       NULL::text AS fnappass, NULL::text AS anfinpose, NULL::integer AS diametre,
       NULL::text AS idcanamont, NULL::text AS idcanaval, NULL::text AS idcanppale,
       NULL::text AS idouvrage, NULL::numeric AS z, NULL::text AS andebpose,
       NULL::text AS qualglocxy, NULL::text AS qualglocz, NULL::date AS datemaj,
       NULL::text AS sourmaj, NULL::text AS qualannee, NULL::date AS dategeoloc,
       NULL::text AS sourgeoloc, NULL::text AS sourattrib,
       NULL::geometry(Point, 2154) AS geom
WHERE false;
COMMENT ON VIEW raepa.raepa_apparass_p IS 'RAEPA_APPARASS_P : vide (pas d''appareillage d''assainissement modélisé)';

-- Réparations : interventions de type REPARATION, séparées par famille de réseau.
CREATE VIEW raepa.v_reparation AS
SELECT i.code AS idrepar,
       coalesce(i.geom, n.geom, ST_LineInterpolatePoint(coalesce(c.geom, b.geom), 0.5)) AS geom,
       CASE
           WHEN i.id_canalisation IS NOT NULL OR i.id_branchement IS NOT NULL THEN '01'
           WHEN t.table_raepa LIKE 'APPAR%' THEN '02'
           ELSE '03'
       END AS supprepare,
       d.code_raepa AS defreparee,
       coalesce(c.code, n.code, b.code) AS idsuprepar,
       i.date_intervention AS daterepar,
       coalesce(tc.famille, tn.famille, tb.famille) AS famille
FROM reseau.intervention i
LEFT JOIN ref.defaillance d ON d.code = coalesce(i.defaillance, 'INC')
LEFT JOIN reseau.canalisation c ON c.id_canalisation = i.id_canalisation
LEFT JOIN reseau.noeud n ON n.id_noeud = i.id_noeud
LEFT JOIN reseau.branchement b ON b.id_branchement = i.id_branchement
LEFT JOIN reseau.ouvrage o ON o.id_noeud = n.id_noeud
LEFT JOIN ref.type_ouvrage t ON t.code = o.type_ouvrage
LEFT JOIN ref.type_reseau tc ON tc.code = c.type_reseau
LEFT JOIN ref.type_reseau tn ON tn.code = n.type_reseau
LEFT JOIN ref.type_reseau tb ON tb.code = b.type_reseau
WHERE i.type_intervention = 'REPARATION';
COMMENT ON VIEW raepa.v_reparation IS 'Réparations avec support et famille de réseau (vue de travail)';

CREATE VIEW raepa.raepa_reparaep_p AS
SELECT idrepar, round(ST_X(geom)::numeric, 3) AS x, round(ST_Y(geom)::numeric, 3) AS y,
       supprepare, defreparee, idsuprepar, daterepar, raepa.param('mouvrage') AS mouvrage, geom
FROM raepa.v_reparation WHERE famille = 'AEP';
COMMENT ON VIEW raepa.raepa_reparaep_p IS 'RAEPA_REPARAEP_P : réparations sur le réseau d''eau potable';

CREATE VIEW raepa.raepa_reparass_p AS
SELECT idrepar, round(ST_X(geom)::numeric, 3) AS x, round(ST_Y(geom)::numeric, 3) AS y,
       supprepare, defreparee, idsuprepar, daterepar, raepa.param('mouvrage') AS mouvrage, geom
FROM raepa.v_reparation WHERE famille = 'ASS';
COMMENT ON VIEW raepa.raepa_reparass_p IS 'RAEPA_REPARASS_P : réparations sur le réseau d''assainissement';
