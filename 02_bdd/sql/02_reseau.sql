-- Patrimoine des réseaux (MPD).
-- Topologie arcs-nœuds, comme dans RAEPA : chaque canalisation relie un nœud
-- amont et un nœud aval. Le nœud est une généralisation de regard et d'ouvrage,
-- ce qui permet de garantir les extrémités par de simples clés étrangères.
-- Les géométries sont en 2D (Lambert 93) ; les altitudes NGF-IGN69 sont portées
-- par des attributs (z_tn, z_radier, fils d'eau), comme dans les livrables RAEPA.

CREATE TABLE reseau.noeud (
    id_noeud bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    nature text NOT NULL CHECK (nature IN ('REGARD', 'OUVRAGE')),
    type_reseau text NOT NULL REFERENCES ref.type_reseau,
    z_tn numeric(7, 3),
    z_radier numeric(7, 3),
    profondeur numeric(6, 3) GENERATED ALWAYS AS (z_tn - z_radier) STORED,
    incertitude_xy_m numeric(5, 2) CHECK (incertitude_xy_m >= 0),
    incertitude_z_m numeric(5, 2) CHECK (incertitude_z_m >= 0),
    classe_precision_xy text NOT NULL DEFAULT 'C' REFERENCES ref.classe_precision,
    classe_precision_z text NOT NULL DEFAULT 'C' REFERENCES ref.classe_precision,
    source text NOT NULL DEFAULT 'INC' REFERENCES ref.source_donnee,
    date_leve date,
    annee_pose smallint CHECK (annee_pose BETWEEN 1850 AND 2100),
    qualite_annee text NOT NULL DEFAULT 'INC' REFERENCES ref.qualite_annee,
    etat text NOT NULL DEFAULT 'INC' REFERENCES ref.etat,
    commentaire text,
    date_creation timestamptz NOT NULL DEFAULT now(),
    date_maj timestamptz NOT NULL DEFAULT now(),
    geom geometry(Point, 2154) NOT NULL,
    CONSTRAINT noeud_profondeur_plausible CHECK (profondeur IS NULL OR profondeur BETWEEN 0 AND 15)
);
COMMENT ON TABLE reseau.noeud IS 'Nœud du réseau : regard ou ouvrage (généralisation)';
COMMENT ON COLUMN reseau.noeud.code IS 'Identifiant métier stable, repris dans RAEPA (ex. EU-R-00012)';
COMMENT ON COLUMN reseau.noeud.nature IS 'REGARD ou OUVRAGE : indique la table de spécialisation';
COMMENT ON COLUMN reseau.noeud.type_reseau IS 'AEP, EU, EP ou UNI';
COMMENT ON COLUMN reseau.noeud.z_tn IS 'Altitude du terrain naturel ou du tampon (m, NGF-IGN69)';
COMMENT ON COLUMN reseau.noeud.z_radier IS 'Altitude du radier ou du fil d''eau (m, NGF-IGN69)';
COMMENT ON COLUMN reseau.noeud.profondeur IS 'Profondeur calculée z_tn - z_radier (m)';
COMMENT ON COLUMN reseau.noeud.incertitude_xy_m IS 'Incertitude maximale de localisation planimétrique (m)';
COMMENT ON COLUMN reseau.noeud.incertitude_z_m IS 'Incertitude maximale de localisation altimétrique (m)';
COMMENT ON COLUMN reseau.noeud.classe_precision_xy IS 'Classe A, B ou C, déduite de l''incertitude par trigger';
COMMENT ON COLUMN reseau.noeud.classe_precision_z IS 'Classe A, B ou C, déduite de l''incertitude par trigger';
COMMENT ON COLUMN reseau.noeud.source IS 'Origine de la géolocalisation';
COMMENT ON COLUMN reseau.noeud.date_leve IS 'Date du levé ou de la géolocalisation';
COMMENT ON COLUMN reseau.noeud.annee_pose IS 'Année de pose ou de mise en service';
COMMENT ON COLUMN reseau.noeud.qualite_annee IS 'Fiabilité de l''année de pose';
COMMENT ON COLUMN reseau.noeud.etat IS 'État apparent';
COMMENT ON COLUMN reseau.noeud.commentaire IS 'Remarque libre';
COMMENT ON COLUMN reseau.noeud.date_creation IS 'Horodatage de création de l''enregistrement';
COMMENT ON COLUMN reseau.noeud.date_maj IS 'Horodatage de dernière modification (trigger)';
COMMENT ON COLUMN reseau.noeud.geom IS 'Position du nœud (centre du tampon), Lambert 93';

CREATE TABLE reseau.regard (
    id_noeud bigint PRIMARY KEY REFERENCES reseau.noeud ON DELETE CASCADE,
    type_regard text NOT NULL DEFAULT 'VISITE' REFERENCES ref.type_regard,
    forme text NOT NULL DEFAULT 'CIRCULAIRE' CHECK (forme IN ('CIRCULAIRE', 'CARRE')),
    dimension_mm integer CHECK (dimension_mm BETWEEN 300 AND 2500),
    presence_echelons boolean
);
COMMENT ON TABLE reseau.regard IS 'Regard d''assainissement (spécialisation de nœud)';
COMMENT ON COLUMN reseau.regard.id_noeud IS 'Identifiant du nœud généralisé';
COMMENT ON COLUMN reseau.regard.type_regard IS 'Visite, chute ou borgne';
COMMENT ON COLUMN reseau.regard.forme IS 'Forme de la cheminée';
COMMENT ON COLUMN reseau.regard.dimension_mm IS 'Diamètre ou côté intérieur de la cheminée (mm)';
COMMENT ON COLUMN reseau.regard.presence_echelons IS 'Présence d''échelons';

CREATE TABLE reseau.canalisation (
    id_canalisation bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    type_reseau text NOT NULL REFERENCES ref.type_reseau,
    fonction text NOT NULL REFERENCES ref.fonction_canalisation,
    mode_circulation text NOT NULL DEFAULT 'INC' REFERENCES ref.mode_circulation,
    id_noeud_amont bigint REFERENCES reseau.noeud,
    id_noeud_aval bigint REFERENCES reseau.noeud,
    materiau text NOT NULL DEFAULT 'INC' REFERENCES ref.materiau,
    diametre_mm integer REFERENCES ref.diametre,
    fe_amont numeric(7, 3),
    fe_aval numeric(7, 3),
    profondeur_moy_m numeric(5, 2) CHECK (profondeur_moy_m BETWEEN 0 AND 15),
    longueur_m numeric(8, 2),
    pente_pct numeric(7, 3),
    annee_pose smallint CHECK (annee_pose BETWEEN 1850 AND 2100),
    qualite_annee text NOT NULL DEFAULT 'INC' REFERENCES ref.qualite_annee,
    etat text NOT NULL DEFAULT 'INC' REFERENCES ref.etat,
    en_service boolean NOT NULL DEFAULT true,
    incertitude_xy_m numeric(5, 2) CHECK (incertitude_xy_m >= 0),
    incertitude_z_m numeric(5, 2) CHECK (incertitude_z_m >= 0),
    classe_precision_xy text NOT NULL DEFAULT 'C' REFERENCES ref.classe_precision,
    classe_precision_z text NOT NULL DEFAULT 'C' REFERENCES ref.classe_precision,
    source text NOT NULL DEFAULT 'INC' REFERENCES ref.source_donnee,
    date_leve date,
    commentaire text,
    date_creation timestamptz NOT NULL DEFAULT now(),
    date_maj timestamptz NOT NULL DEFAULT now(),
    geom geometry(LineString, 2154) NOT NULL,
    CONSTRAINT canalisation_extremites_distinctes CHECK (id_noeud_amont <> id_noeud_aval)
);
COMMENT ON TABLE reseau.canalisation IS 'Tronçon de canalisation entre deux nœuds, numérisé de l''amont vers l''aval';
COMMENT ON COLUMN reseau.canalisation.code IS 'Identifiant métier stable, repris dans RAEPA (ex. EU-C-00031)';
COMMENT ON COLUMN reseau.canalisation.type_reseau IS 'AEP, EU, EP ou UNI';
COMMENT ON COLUMN reseau.canalisation.fonction IS 'Collecte, transport ou distribution';
COMMENT ON COLUMN reseau.canalisation.mode_circulation IS 'Gravitaire, refoulement ou sous pression';
COMMENT ON COLUMN reseau.canalisation.id_noeud_amont IS 'Nœud de début (amont pour un écoulement gravitaire)';
COMMENT ON COLUMN reseau.canalisation.id_noeud_aval IS 'Nœud de fin (aval pour un écoulement gravitaire)';
COMMENT ON COLUMN reseau.canalisation.materiau IS 'Matériau des tuyaux';
COMMENT ON COLUMN reseau.canalisation.diametre_mm IS 'Diamètre nominal (mm)';
COMMENT ON COLUMN reseau.canalisation.fe_amont IS 'Fil d''eau à l''extrémité amont (m, NGF-IGN69)';
COMMENT ON COLUMN reseau.canalisation.fe_aval IS 'Fil d''eau à l''extrémité aval (m, NGF-IGN69)';
COMMENT ON COLUMN reseau.canalisation.profondeur_moy_m IS 'Profondeur moyenne de la génératrice supérieure (m), pour l''AEP';
COMMENT ON COLUMN reseau.canalisation.longueur_m IS 'Longueur 2D calculée par trigger (m)';
COMMENT ON COLUMN reseau.canalisation.pente_pct IS 'Pente calculée par trigger : (fe_amont - fe_aval) / longueur (%)';
COMMENT ON COLUMN reseau.canalisation.annee_pose IS 'Année de pose';
COMMENT ON COLUMN reseau.canalisation.qualite_annee IS 'Fiabilité de l''année de pose';
COMMENT ON COLUMN reseau.canalisation.etat IS 'État apparent';
COMMENT ON COLUMN reseau.canalisation.en_service IS 'Faux si la canalisation est abandonnée';
COMMENT ON COLUMN reseau.canalisation.incertitude_xy_m IS 'Incertitude maximale de localisation planimétrique (m)';
COMMENT ON COLUMN reseau.canalisation.incertitude_z_m IS 'Incertitude maximale de localisation altimétrique (m)';
COMMENT ON COLUMN reseau.canalisation.classe_precision_xy IS 'Classe A, B ou C, déduite par trigger (seuil selon la rigidité du matériau)';
COMMENT ON COLUMN reseau.canalisation.classe_precision_z IS 'Classe A, B ou C, déduite par trigger';
COMMENT ON COLUMN reseau.canalisation.source IS 'Origine de la géolocalisation';
COMMENT ON COLUMN reseau.canalisation.date_leve IS 'Date du levé ou de la géolocalisation';
COMMENT ON COLUMN reseau.canalisation.commentaire IS 'Remarque libre';
COMMENT ON COLUMN reseau.canalisation.date_creation IS 'Horodatage de création';
COMMENT ON COLUMN reseau.canalisation.date_maj IS 'Horodatage de dernière modification (trigger)';
COMMENT ON COLUMN reseau.canalisation.geom IS 'Axe de la canalisation, Lambert 93';

CREATE TABLE reseau.branchement (
    id_branchement bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    type_reseau text NOT NULL REFERENCES ref.type_reseau,
    id_canalisation bigint NOT NULL REFERENCES reseau.canalisation ON DELETE CASCADE,
    id_parcelle text CHECK (id_parcelle ~ '^[0-9]{5}[0-9A-Z]{3}[A-Z0-9]{2}[0-9]{4}$'),
    materiau text NOT NULL DEFAULT 'INC' REFERENCES ref.materiau,
    diametre_mm integer REFERENCES ref.diametre,
    longueur_m numeric(7, 2),
    presence_boite boolean,
    profondeur_boite_m numeric(4, 2) CHECK (profondeur_boite_m BETWEEN 0 AND 6),
    annee_pose smallint CHECK (annee_pose BETWEEN 1850 AND 2100),
    etat text NOT NULL DEFAULT 'INC' REFERENCES ref.etat,
    en_service boolean NOT NULL DEFAULT true,
    incertitude_xy_m numeric(5, 2) CHECK (incertitude_xy_m >= 0),
    classe_precision_xy text NOT NULL DEFAULT 'C' REFERENCES ref.classe_precision,
    source text NOT NULL DEFAULT 'INC' REFERENCES ref.source_donnee,
    date_creation timestamptz NOT NULL DEFAULT now(),
    date_maj timestamptz NOT NULL DEFAULT now(),
    geom geometry(LineString, 2154) NOT NULL
);
COMMENT ON TABLE reseau.branchement IS 'Branchement particulier, de la canalisation principale à la limite de parcelle';
COMMENT ON COLUMN reseau.branchement.code IS 'Identifiant métier (ex. AEP-B-00102)';
COMMENT ON COLUMN reseau.branchement.type_reseau IS 'Réseau du branchement';
COMMENT ON COLUMN reseau.branchement.id_canalisation IS 'Canalisation principale sur laquelle le branchement est piqué';
COMMENT ON COLUMN reseau.branchement.id_parcelle IS 'Identifiant cadastral de la parcelle desservie (14 caractères, cadastre Etalab)';
COMMENT ON COLUMN reseau.branchement.materiau IS 'Matériau';
COMMENT ON COLUMN reseau.branchement.diametre_mm IS 'Diamètre nominal (mm)';
COMMENT ON COLUMN reseau.branchement.longueur_m IS 'Longueur 2D calculée par trigger (m)';
COMMENT ON COLUMN reseau.branchement.presence_boite IS 'Boîte de branchement en limite de propriété (assainissement)';
COMMENT ON COLUMN reseau.branchement.profondeur_boite_m IS 'Profondeur du fil d''eau de la boîte (m)';
COMMENT ON COLUMN reseau.branchement.annee_pose IS 'Année de pose';
COMMENT ON COLUMN reseau.branchement.etat IS 'État apparent';
COMMENT ON COLUMN reseau.branchement.en_service IS 'Faux si le branchement est abandonné';
COMMENT ON COLUMN reseau.branchement.incertitude_xy_m IS 'Incertitude maximale de localisation planimétrique (m)';
COMMENT ON COLUMN reseau.branchement.classe_precision_xy IS 'Classe A, B ou C, déduite par trigger';
COMMENT ON COLUMN reseau.branchement.source IS 'Origine de la géolocalisation';
COMMENT ON COLUMN reseau.branchement.date_creation IS 'Horodatage de création';
COMMENT ON COLUMN reseau.branchement.date_maj IS 'Horodatage de dernière modification (trigger)';
COMMENT ON COLUMN reseau.branchement.geom IS 'Tracé du branchement, du piquage vers la parcelle';

CREATE TABLE reseau.ouvrage (
    id_noeud bigint PRIMARY KEY REFERENCES reseau.noeud ON DELETE CASCADE,
    type_ouvrage text NOT NULL REFERENCES ref.type_ouvrage,
    nom text,
    diametre_mm integer REFERENCES ref.diametre,
    id_branchement bigint REFERENCES reseau.branchement ON DELETE SET NULL,
    nb_pompes smallint CHECK (nb_pompes BETWEEN 1 AND 10),
    debit_nominal_m3h numeric(7, 1) CHECK (debit_nominal_m3h > 0),
    milieu_recepteur text,
    CONSTRAINT ouvrage_compteur_sur_branchement
        CHECK (type_ouvrage <> 'COMPTEUR' OR id_branchement IS NOT NULL)
);
COMMENT ON TABLE reseau.ouvrage IS 'Ouvrage ou appareillage ponctuel (spécialisation de nœud)';
COMMENT ON COLUMN reseau.ouvrage.id_noeud IS 'Identifiant du nœud généralisé';
COMMENT ON COLUMN reseau.ouvrage.type_ouvrage IS 'Poste de refoulement, déversoir, vanne, poteau incendie, compteur, ...';
COMMENT ON COLUMN reseau.ouvrage.nom IS 'Nom d''usage (postes, déversoirs)';
COMMENT ON COLUMN reseau.ouvrage.diametre_mm IS 'Diamètre nominal (vannes, poteaux incendie)';
COMMENT ON COLUMN reseau.ouvrage.id_branchement IS 'Branchement desservi (compteurs)';
COMMENT ON COLUMN reseau.ouvrage.nb_pompes IS 'Nombre de pompes (postes de refoulement)';
COMMENT ON COLUMN reseau.ouvrage.debit_nominal_m3h IS 'Débit nominal (postes de refoulement, m3/h)';
COMMENT ON COLUMN reseau.ouvrage.milieu_recepteur IS 'Cours d''eau récepteur (déversoirs, exutoires)';

CREATE TABLE reseau.intervention (
    id_intervention bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE,
    type_intervention text NOT NULL REFERENCES ref.type_intervention,
    date_intervention date NOT NULL,
    entreprise text,
    description text,
    defaillance text REFERENCES ref.defaillance,
    id_canalisation bigint REFERENCES reseau.canalisation ON DELETE CASCADE,
    id_noeud bigint REFERENCES reseau.noeud ON DELETE CASCADE,
    id_branchement bigint REFERENCES reseau.branchement ON DELETE CASCADE,
    date_creation timestamptz NOT NULL DEFAULT now(),
    date_maj timestamptz NOT NULL DEFAULT now(),
    geom geometry(Point, 2154),
    CONSTRAINT intervention_un_seul_support
        CHECK (num_nonnulls(id_canalisation, id_noeud, id_branchement) = 1),
    CONSTRAINT intervention_defaillance_si_reparation
        CHECK (defaillance IS NULL OR type_intervention = 'REPARATION')
);
COMMENT ON TABLE reseau.intervention IS 'Intervention datée sur un élément du réseau (un seul support par intervention)';
COMMENT ON COLUMN reseau.intervention.code IS 'Identifiant métier';
COMMENT ON COLUMN reseau.intervention.type_intervention IS 'Pose, réparation, curage, ITV, levé, renouvellement';
COMMENT ON COLUMN reseau.intervention.date_intervention IS 'Date de l''intervention';
COMMENT ON COLUMN reseau.intervention.entreprise IS 'Entreprise intervenante';
COMMENT ON COLUMN reseau.intervention.description IS 'Compte rendu';
COMMENT ON COLUMN reseau.intervention.defaillance IS 'Défaillance réparée (réparations uniquement)';
COMMENT ON COLUMN reseau.intervention.id_canalisation IS 'Support : canalisation';
COMMENT ON COLUMN reseau.intervention.id_noeud IS 'Support : regard ou ouvrage';
COMMENT ON COLUMN reseau.intervention.id_branchement IS 'Support : branchement';
COMMENT ON COLUMN reseau.intervention.date_creation IS 'Horodatage de création';
COMMENT ON COLUMN reseau.intervention.date_maj IS 'Horodatage de dernière modification (trigger)';
COMMENT ON COLUMN reseau.intervention.geom IS 'Lieu précis de l''intervention';

-- Index spatiaux et index sur les clés étrangères les plus parcourues
-- (parcours amont/aval, rattachement des branchements).
CREATE INDEX noeud_geom_idx ON reseau.noeud USING gist (geom);
CREATE INDEX noeud_type_reseau_idx ON reseau.noeud (type_reseau);
CREATE INDEX canalisation_geom_idx ON reseau.canalisation USING gist (geom);
CREATE INDEX canalisation_amont_idx ON reseau.canalisation (id_noeud_amont);
CREATE INDEX canalisation_aval_idx ON reseau.canalisation (id_noeud_aval);
CREATE INDEX canalisation_type_reseau_idx ON reseau.canalisation (type_reseau);
CREATE INDEX branchement_geom_idx ON reseau.branchement USING gist (geom);
CREATE INDEX branchement_canalisation_idx ON reseau.branchement (id_canalisation);
CREATE INDEX ouvrage_type_idx ON reseau.ouvrage (type_ouvrage);
CREATE INDEX intervention_geom_idx ON reseau.intervention USING gist (geom);
