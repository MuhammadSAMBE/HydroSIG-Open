-- Fonctions et triggers de calcul.
-- Les valeurs dérivées (longueur, pente, classe de précision) sont recalculées
-- par la base pour qu'aucun import ni aucune saisie QGIS ne puisse les fausser.

CREATE OR REPLACE FUNCTION ref.classe_depuis_incertitude(incertitude numeric, rigide boolean DEFAULT true)
RETURNS text
LANGUAGE sql IMMUTABLE
AS $$
    SELECT CASE
        WHEN incertitude IS NULL THEN 'C'
        WHEN incertitude <= CASE WHEN rigide THEN 0.40 ELSE 0.50 END THEN 'A'
        WHEN incertitude <= 1.50 THEN 'B'
        ELSE 'C'
    END
$$;
COMMENT ON FUNCTION ref.classe_depuis_incertitude(numeric, boolean) IS
    'Classe de précision selon l''arrêté du 15 février 2012 : A <= 0,40 m (rigide) ou 0,50 m (flexible), B <= 1,50 m, sinon C';

CREATE OR REPLACE FUNCTION reseau.horodater()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.date_maj := now();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION reseau.calculer_noeud()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    -- Regards et ouvrages sont des ouvrages rigides au sens de l'arrêté.
    NEW.classe_precision_xy := ref.classe_depuis_incertitude(NEW.incertitude_xy_m, true);
    NEW.classe_precision_z := ref.classe_depuis_incertitude(NEW.incertitude_z_m, true);
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION reseau.calculer_canalisation()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    est_rigide boolean;
BEGIN
    SELECT rigide INTO est_rigide FROM ref.materiau WHERE code = NEW.materiau;
    NEW.longueur_m := round(ST_Length(NEW.geom)::numeric, 2);
    -- Pente en %, positive quand l'eau descend de l'amont vers l'aval.
    IF NEW.fe_amont IS NOT NULL AND NEW.fe_aval IS NOT NULL AND NEW.longueur_m > 0 THEN
        NEW.pente_pct := round((NEW.fe_amont - NEW.fe_aval) / NEW.longueur_m * 100, 3);
    ELSE
        NEW.pente_pct := NULL;
    END IF;
    NEW.classe_precision_xy := ref.classe_depuis_incertitude(NEW.incertitude_xy_m, coalesce(est_rigide, true));
    NEW.classe_precision_z := ref.classe_depuis_incertitude(NEW.incertitude_z_m, coalesce(est_rigide, true));
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION reseau.calculer_branchement()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
    est_rigide boolean;
BEGIN
    SELECT rigide INTO est_rigide FROM ref.materiau WHERE code = NEW.materiau;
    NEW.longueur_m := round(ST_Length(NEW.geom)::numeric, 2);
    NEW.classe_precision_xy := ref.classe_depuis_incertitude(NEW.incertitude_xy_m, coalesce(est_rigide, true));
    RETURN NEW;
END;
$$;

CREATE TRIGGER noeud_calcul BEFORE INSERT OR UPDATE ON reseau.noeud
    FOR EACH ROW EXECUTE FUNCTION reseau.calculer_noeud();
CREATE TRIGGER canalisation_calcul BEFORE INSERT OR UPDATE ON reseau.canalisation
    FOR EACH ROW EXECUTE FUNCTION reseau.calculer_canalisation();
CREATE TRIGGER branchement_calcul BEFORE INSERT OR UPDATE ON reseau.branchement
    FOR EACH ROW EXECUTE FUNCTION reseau.calculer_branchement();

CREATE TRIGGER noeud_horodatage BEFORE UPDATE ON reseau.noeud
    FOR EACH ROW EXECUTE FUNCTION reseau.horodater();
CREATE TRIGGER canalisation_horodatage BEFORE UPDATE ON reseau.canalisation
    FOR EACH ROW EXECUTE FUNCTION reseau.horodater();
CREATE TRIGGER branchement_horodatage BEFORE UPDATE ON reseau.branchement
    FOR EACH ROW EXECUTE FUNCTION reseau.horodater();
CREATE TRIGGER intervention_horodatage BEFORE UPDATE ON reseau.intervention
    FOR EACH ROW EXECUTE FUNCTION reseau.horodater();
