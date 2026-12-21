-- Domaines de valeurs.
-- Des tables de référence plutôt que des types ENUM : on peut ajouter une valeur
-- sans migration, les servir telles quelles en listes déroulantes dans QField et
-- porter le code RAEPA correspondant à côté du code interne.

CREATE TABLE ref.type_reseau (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    famille text NOT NULL CHECK (famille IN ('AEP', 'ASS')),
    code_raepa_typreseau text,
    code_raepa_categorie text NOT NULL
);
COMMENT ON TABLE ref.type_reseau IS 'Type de réseau : eau potable, eaux usées, eaux pluviales, unitaire';
COMMENT ON COLUMN ref.type_reseau.famille IS 'AEP (adduction d''eau potable) ou ASS (assainissement collectif)';
COMMENT ON COLUMN ref.type_reseau.code_raepa_typreseau IS 'Code RAEPA TYPRESEAU (assainissement uniquement)';
COMMENT ON COLUMN ref.type_reseau.code_raepa_categorie IS 'Code RAEPA CONTCANAEP ou CONTCANASS';

INSERT INTO ref.type_reseau VALUES
    ('AEP', 'Adduction d''eau potable', 'AEP', NULL, '02'),
    ('EU', 'Eaux usées', 'ASS', '02', '02'),
    ('EP', 'Eaux pluviales', 'ASS', '01', '01'),
    ('UNI', 'Unitaire', 'ASS', '03', '03');

CREATE TABLE ref.materiau (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    rigide boolean NOT NULL,
    code_raepa text NOT NULL
);
COMMENT ON TABLE ref.materiau IS 'Matériau des tuyaux (liste RAEPA <Matériau>)';
COMMENT ON COLUMN ref.materiau.rigide IS 'Ouvrage rigide (seuil de classe A à 40 cm) ou flexible (50 cm), arrêté du 15 février 2012';
COMMENT ON COLUMN ref.materiau.code_raepa IS 'Code de la liste RAEPA VAL_RAEPA_MATERIAU';

INSERT INTO ref.materiau VALUES
    ('INC', 'Indéterminé', true, '00'),
    ('ACIER', 'Acier', true, '01'),
    ('AC', 'Amiante-ciment', true, '02'),
    ('BA', 'Béton armé', true, '04'),
    ('BET', 'Béton non armé', true, '06'),
    ('FD', 'Fonte ductile', true, '11'),
    ('FG', 'Fonte grise', true, '12'),
    ('GRES', 'Grès', true, '13'),
    ('MAC', 'Maçonné', true, '14'),
    ('PEHD', 'PEHD lisse', false, '18'),
    ('PLOMB', 'Plomb', false, '19'),
    ('PP', 'Polypropylène annelé', false, '20'),
    ('PVC_ANC', 'PVC ancien (avant 1980)', true, '24'),
    ('PVC', 'PVC U lisse', true, '27');

CREATE TABLE ref.diametre (
    valeur_mm integer PRIMARY KEY CHECK (valeur_mm > 0)
);
COMMENT ON TABLE ref.diametre IS 'Diamètres nominaux admis (DN, en millimètres)';

CREATE TABLE ref.materiau_diametre (
    materiau text REFERENCES ref.materiau,
    diametre_mm integer REFERENCES ref.diametre,
    PRIMARY KEY (materiau, diametre_mm)
);
COMMENT ON TABLE ref.materiau_diametre IS 'Couples matériau et diamètre cohérents, utilisés par le contrôle attributaire (non bloquant en saisie)';

INSERT INTO ref.diametre
SELECT DISTINCT unnest(ARRAY[
    15, 20, 25, 32, 40, 50, 60, 63, 75, 80, 90, 100, 110, 125, 150, 160, 200,
    250, 300, 315, 400, 500, 600, 800, 1000, 1200
]);

INSERT INTO ref.materiau_diametre
SELECT m, d FROM (VALUES
    ('FD', ARRAY[60, 80, 100, 125, 150, 200, 250, 300]),
    ('FG', ARRAY[60, 80, 100, 150, 200]),
    ('AC', ARRAY[60, 80, 100, 150, 200, 300]),
    ('ACIER', ARRAY[100, 150, 200]),
    ('PVC', ARRAY[63, 75, 90, 110, 125, 160, 200, 250, 315, 400]),
    ('PVC_ANC', ARRAY[63, 90, 110, 160, 200]),
    ('PEHD', ARRAY[25, 32, 40, 50, 63, 75, 90, 110, 125, 160]),
    ('PLOMB', ARRAY[15, 20, 25, 32]),
    ('PP', ARRAY[160, 200, 250, 315, 400, 500]),
    ('BET', ARRAY[300, 400, 500, 600, 800, 1000]),
    ('BA', ARRAY[400, 500, 600, 800, 1000, 1200]),
    ('GRES', ARRAY[150, 200, 250, 300]),
    ('MAC', ARRAY[600, 800, 1000, 1200])
) AS t(m, ds), unnest(ds) AS d;

CREATE TABLE ref.classe_precision (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    seuil_rigide_m numeric(4, 2),
    seuil_flexible_m numeric(4, 2),
    code_raepa text NOT NULL
);
COMMENT ON TABLE ref.classe_precision IS 'Classes de précision cartographique (arrêté du 15 février 2012 modifié, article 1er)';
COMMENT ON COLUMN ref.classe_precision.seuil_rigide_m IS 'Incertitude maximale de localisation pour un ouvrage rigide';
COMMENT ON COLUMN ref.classe_precision.seuil_flexible_m IS 'Incertitude maximale de localisation pour un ouvrage flexible';

INSERT INTO ref.classe_precision VALUES
    ('A', 'Classe A', 0.40, 0.50, '01'),
    ('B', 'Classe B', 1.50, 1.50, '02'),
    ('C', 'Classe C (au-delà de 1,50 m ou inconnue)', NULL, NULL, '03');

CREATE TABLE ref.etat (
    code text PRIMARY KEY,
    libelle text NOT NULL
);
COMMENT ON TABLE ref.etat IS 'État apparent d''un équipement';
INSERT INTO ref.etat VALUES
    ('BON', 'Bon état'),
    ('MOYEN', 'État moyen'),
    ('DEGRADE', 'Dégradé'),
    ('INC', 'Inconnu');

CREATE TABLE ref.mode_circulation (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    code_raepa text NOT NULL
);
COMMENT ON TABLE ref.mode_circulation IS 'Mode de circulation de l''eau (liste RAEPA <Mode Circulation>)';
INSERT INTO ref.mode_circulation VALUES
    ('GRAVITAIRE', 'Gravitaire', '01'),
    ('REFOULEMENT', 'Refoulement', '02'),
    ('PRESSION', 'Sous pression (distribution)', '02'),
    ('INC', 'Indéterminé', '00');

CREATE TABLE ref.fonction_canalisation (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    famille text NOT NULL CHECK (famille IN ('AEP', 'ASS')),
    code_raepa text NOT NULL
);
COMMENT ON TABLE ref.fonction_canalisation IS 'Fonction de la canalisation dans le réseau (listes RAEPA FONCCANAEP et FONCCANASS)';
INSERT INTO ref.fonction_canalisation VALUES
    ('TRANSPORT_AEP', 'Transport', 'AEP', '01'),
    ('DISTRIBUTION', 'Distribution', 'AEP', '02'),
    ('TRANSPORT_ASS', 'Transport', 'ASS', '01'),
    ('COLLECTE', 'Collecte', 'ASS', '02');

CREATE TABLE ref.type_ouvrage (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    famille text NOT NULL CHECK (famille IN ('AEP', 'ASS')),
    table_raepa text NOT NULL,
    code_raepa text NOT NULL
);
COMMENT ON TABLE ref.type_ouvrage IS 'Types d''ouvrages et d''appareillages ponctuels';
COMMENT ON COLUMN ref.type_ouvrage.table_raepa IS 'Table RAEPA de destination (OUVRASS, APPARAEP, ...)';
INSERT INTO ref.type_ouvrage VALUES
    ('POSTE_REFOULEMENT', 'Poste de refoulement', 'ASS', 'OUVRASS', '01'),
    ('DEVERSOIR_ORAGE', 'Déversoir d''orage', 'ASS', 'OUVRASS', '04'),
    ('EXUTOIRE', 'Rejet au milieu naturel', 'ASS', 'OUVRASS', '05'),
    ('VANNE', 'Vanne', 'AEP', 'APPARAEP', '03'),
    ('VIDANGE', 'Vidange', 'AEP', 'APPARAEP', '04'),
    ('POTEAU_INCENDIE', 'Poteau incendie', 'AEP', 'APPARAEP', '06'),
    ('COMPTEUR', 'Compteur', 'AEP', 'APPARAEP', '07');

CREATE TABLE ref.type_regard (
    code text PRIMARY KEY,
    libelle text NOT NULL
);
COMMENT ON TABLE ref.type_regard IS 'Type de regard d''assainissement';
INSERT INTO ref.type_regard VALUES
    ('VISITE', 'Regard de visite'),
    ('CHUTE', 'Regard de chute'),
    ('BORGNE', 'Regard borgne');

CREATE TABLE ref.source_donnee (
    code text PRIMARY KEY,
    libelle text NOT NULL
);
COMMENT ON TABLE ref.source_donnee IS 'Origine de la géolocalisation ou des attributs';
INSERT INTO ref.source_donnee VALUES
    ('LEVE_GNSS', 'Levé GNSS (RTK)'),
    ('LEVE_TACHEO', 'Levé au tachéomètre'),
    ('RECOLEMENT', 'Plan de récolement'),
    ('PLAN_SCANNE', 'Plan papier scanné et géoréférencé'),
    ('NUMERISATION', 'Numérisation d''un plan existant'),
    ('DEDUIT', 'Valeur déduite ou calculée'),
    ('INC', 'Inconnue');

CREATE TABLE ref.qualite_annee (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    code_raepa text NOT NULL
);
COMMENT ON TABLE ref.qualite_annee IS 'Fiabilité de l''année de pose (liste RAEPA <Qualité Année>)';
INSERT INTO ref.qualite_annee VALUES
    ('INC', 'Indéterminée', '00'),
    ('CERTAINE', 'Constatée pendant les travaux', '01'),
    ('RECOLEMENT', 'Reprise d''un plan de récolement', '02'),
    ('PROJET', 'Reprise d''un plan de projet', '03'),
    ('MEMOIRE', 'Souvenir', '04'),
    ('DEDUITE', 'Déduite du matériau ou de l''état', '05');

CREATE TABLE ref.type_intervention (
    code text PRIMARY KEY,
    libelle text NOT NULL
);
COMMENT ON TABLE ref.type_intervention IS 'Type d''intervention sur le patrimoine';
INSERT INTO ref.type_intervention VALUES
    ('POSE', 'Pose ou création'),
    ('REPARATION', 'Réparation'),
    ('CURAGE', 'Curage'),
    ('ITV', 'Inspection télévisée'),
    ('LEVE_TOPO', 'Levé topographique'),
    ('RENOUVELLEMENT', 'Renouvellement'),
    ('VISITE', 'Visite de regard');

CREATE TABLE ref.defaillance (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    code_raepa text NOT NULL
);
COMMENT ON TABLE ref.defaillance IS 'Type de défaillance réparée (liste RAEPA <Défaillance>)';
INSERT INTO ref.defaillance VALUES
    ('INC', 'Indéterminée', '00'),
    ('CASSE_LONG', 'Casse longitudinale', '01'),
    ('CASSE_NETTE', 'Casse nette', '02'),
    ('DEBOITEMENT', 'Déboîtement', '03'),
    ('FISSURE', 'Fissure', '04'),
    ('JOINT', 'Joint défectueux', '05'),
    ('PERCEMENT', 'Percement', '06');

CREATE TABLE ref.gravite (
    code text PRIMARY KEY,
    libelle text NOT NULL,
    rang smallint NOT NULL UNIQUE
);
COMMENT ON TABLE ref.gravite IS 'Gravité d''une anomalie de contrôle qualité';
INSERT INTO ref.gravite VALUES
    ('BLOQUANTE', 'Bloquante : livraison impossible en l''état', 1),
    ('MAJEURE', 'Majeure : à corriger avant livraison', 2),
    ('MINEURE', 'Mineure : à signaler', 3);

CREATE TABLE ref.statut_anomalie (
    code text PRIMARY KEY,
    libelle text NOT NULL
);
COMMENT ON TABLE ref.statut_anomalie IS 'Suivi du traitement d''une anomalie';
INSERT INTO ref.statut_anomalie VALUES
    ('A_TRAITER', 'À traiter'),
    ('CORRIGEE_AUTO', 'Corrigée automatiquement'),
    ('CORRIGEE', 'Corrigée manuellement'),
    ('ACCEPTEE', 'Acceptée (justifiée sur le terrain)');
