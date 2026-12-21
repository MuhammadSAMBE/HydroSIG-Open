-- Schémas de la base HydroSIG.
-- Séparer les nomenclatures, le patrimoine, les données terrain, les contrôles
-- et l'export RAEPA permet de donner des droits différents à chaque usage.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE SCHEMA IF NOT EXISTS ref;
CREATE SCHEMA IF NOT EXISTS reseau;
CREATE SCHEMA IF NOT EXISTS terrain;
CREATE SCHEMA IF NOT EXISTS controle;
CREATE SCHEMA IF NOT EXISTS raepa;

COMMENT ON SCHEMA ref IS 'Nomenclatures (domaines de valeurs) partagées par tous les schémas';
COMMENT ON SCHEMA reseau IS 'Patrimoine des réseaux : nœuds, regards, ouvrages, canalisations, branchements, interventions';
COMMENT ON SCHEMA terrain IS 'Données brutes reçues du terrain : relevés topographiques, plans de récolement, plans scannés';
COMMENT ON SCHEMA controle IS 'Règles de contrôle qualité, exécutions et anomalies détectées';
COMMENT ON SCHEMA raepa IS 'Vues d''export au géostandard RAEPA v1.1 (COVADIS, 2017)';
