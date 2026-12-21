-- Historisation des modifications du patrimoine par trigger d'audit.
-- Chaque insertion, modification ou suppression dans le schéma reseau laisse une ligne
-- dans audit.journal. Pour une modification, seules les colonnes changées sont gardées :
-- le journal dit ce qui a changé, pas seulement que quelque chose a changé.

CREATE SCHEMA IF NOT EXISTS audit;
COMMENT ON SCHEMA audit IS 'Historique des modifications du patrimoine (trigger d''audit)';

CREATE TABLE audit.journal (
    id_journal bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    horodatage timestamptz NOT NULL DEFAULT clock_timestamp(),
    utilisateur text NOT NULL DEFAULT current_user,
    application text DEFAULT nullif(current_setting('application_name', true), ''),
    table_objet text NOT NULL,
    operation text NOT NULL CHECK (operation IN ('INSERT', 'UPDATE', 'DELETE')),
    id_objet bigint NOT NULL,
    code_objet text,
    avant jsonb,
    apres jsonb
);
COMMENT ON TABLE audit.journal IS 'Une ligne par objet inséré, modifié ou supprimé dans le schéma reseau';
COMMENT ON COLUMN audit.journal.id_journal IS 'Identifiant de l''entrée';
COMMENT ON COLUMN audit.journal.horodatage IS 'Heure de la modification (clock_timestamp : l''ordre réel, même dans une longue transaction)';
COMMENT ON COLUMN audit.journal.utilisateur IS 'Rôle PostgreSQL connecté';
COMMENT ON COLUMN audit.journal.application IS 'Programme à l''origine de la modification (application_name, « hydrosig <commande> » pour la chaîne)';
COMMENT ON COLUMN audit.journal.table_objet IS 'Table modifiée';
COMMENT ON COLUMN audit.journal.operation IS 'INSERT, UPDATE ou DELETE';
COMMENT ON COLUMN audit.journal.id_objet IS 'Identifiant technique de l''objet';
COMMENT ON COLUMN audit.journal.code_objet IS 'Code métier de l''objet, quand il existe';
COMMENT ON COLUMN audit.journal.avant IS 'Valeurs avant : la ligne entière (DELETE) ou les seules colonnes modifiées (UPDATE)';
COMMENT ON COLUMN audit.journal.apres IS 'Valeurs après : la ligne entière (INSERT) ou les seules colonnes modifiées (UPDATE)';

CREATE INDEX journal_objet_idx ON audit.journal (table_objet, id_objet);
CREATE INDEX journal_code_idx ON audit.journal (code_objet);

CREATE OR REPLACE FUNCTION audit.en_json(ligne jsonb) RETURNS jsonb
LANGUAGE sql IMMUTABLE AS $$
    -- to_jsonb écrit la géométrie en GeoJSON ; elle est gardée en WKT, plus compact et
    -- lisible sans PostGIS. jsonb_set est strict : une géométrie absente reste nulle.
    SELECT CASE WHEN jsonb_typeof(ligne -> 'geom') = 'object'
                THEN jsonb_set(ligne, '{geom}',
                               to_jsonb(ST_AsText(ST_GeomFromGeoJSON(ligne -> 'geom'))))
                ELSE ligne END
$$;
COMMENT ON FUNCTION audit.en_json(jsonb) IS 'Ligne en JSON, géométrie en WKT';

CREATE OR REPLACE FUNCTION audit.journaliser() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    cle text := TG_ARGV[0];
    ancien jsonb;
    nouveau jsonb;
    ligne jsonb;
    code text;
BEGIN
    IF TG_OP <> 'INSERT' THEN ancien := audit.en_json(to_jsonb(OLD)); END IF;
    IF TG_OP <> 'DELETE' THEN nouveau := audit.en_json(to_jsonb(NEW)); END IF;
    ligne := coalesce(nouveau, ancien);
    IF TG_OP = 'UPDATE' THEN
        -- date_maj change à chaque écriture : elle ne dit rien de la modification.
        SELECT jsonb_object_agg(a.key, a.value), jsonb_object_agg(a.key, nouveau -> a.key)
        INTO ancien, nouveau
        FROM jsonb_each(ancien) a
        WHERE a.key <> 'date_maj' AND a.value IS DISTINCT FROM nouveau -> a.key;
        IF ancien IS NULL THEN
            RETURN NULL;
        END IF;
    END IF;
    code := ligne ->> 'code';
    IF code IS NULL AND cle = 'id_noeud' THEN
        SELECT n.code INTO code FROM reseau.noeud n WHERE n.id_noeud = (ligne ->> cle)::bigint;
    END IF;
    INSERT INTO audit.journal (table_objet, operation, id_objet, code_objet, avant, apres)
    VALUES (TG_TABLE_SCHEMA || '.' || TG_TABLE_NAME, TG_OP, (ligne ->> cle)::bigint, code,
            ancien, nouveau);
    RETURN NULL;
END;
$$;

CREATE TRIGGER noeud_audit AFTER INSERT OR UPDATE OR DELETE ON reseau.noeud
    FOR EACH ROW EXECUTE FUNCTION audit.journaliser('id_noeud');
CREATE TRIGGER regard_audit AFTER INSERT OR UPDATE OR DELETE ON reseau.regard
    FOR EACH ROW EXECUTE FUNCTION audit.journaliser('id_noeud');
CREATE TRIGGER ouvrage_audit AFTER INSERT OR UPDATE OR DELETE ON reseau.ouvrage
    FOR EACH ROW EXECUTE FUNCTION audit.journaliser('id_noeud');
CREATE TRIGGER canalisation_audit AFTER INSERT OR UPDATE OR DELETE ON reseau.canalisation
    FOR EACH ROW EXECUTE FUNCTION audit.journaliser('id_canalisation');
CREATE TRIGGER branchement_audit AFTER INSERT OR UPDATE OR DELETE ON reseau.branchement
    FOR EACH ROW EXECUTE FUNCTION audit.journaliser('id_branchement');
CREATE TRIGGER intervention_audit AFTER INSERT OR UPDATE OR DELETE ON reseau.intervention
    FOR EACH ROW EXECUTE FUNCTION audit.journaliser('id_intervention');

CREATE VIEW audit.v_historique AS
SELECT j.code_objet, j.horodatage, j.operation, j.table_objet, j.application, j.utilisateur,
       (SELECT array_agg(k ORDER BY k) FROM jsonb_object_keys(coalesce(j.apres, j.avant)) k)
           AS colonnes,
       j.avant, j.apres
FROM audit.journal j;
COMMENT ON VIEW audit.v_historique IS 'Historique lisible : objet, date, opération, colonnes touchées, valeurs avant et après';
