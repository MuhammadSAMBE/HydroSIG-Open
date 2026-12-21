-- Traçage amont et aval sur les réseaux gravitaires.
-- pgRouting n'est pas fourni par l'image PostGIS du projet : le parcours est une requête
-- récursive sur la topologie arcs-nœuds. Elle suit le sens de la canalisation, du nœud
-- amont vers le nœud aval, y compris pour les refoulements qui partent d'un poste.

CREATE OR REPLACE FUNCTION reseau.tracer(p_code text, p_sens text DEFAULT 'aval')
RETURNS TABLE (
    id_canalisation bigint,
    code text,
    type_reseau text,
    rang integer,
    distance_m numeric,
    geom geometry(LineString, 2154)
)
LANGUAGE plpgsql STABLE AS $$
DECLARE
    v_noeud bigint;
    v_canalisation bigint;
    v_reseau text;
BEGIN
    IF p_sens NOT IN ('amont', 'aval') THEN
        RAISE EXCEPTION 'Sens « % » inconnu : amont ou aval', p_sens;
    END IF;
    SELECT n.id_noeud, n.type_reseau INTO v_noeud, v_reseau FROM reseau.noeud n WHERE n.code = p_code;
    IF v_noeud IS NULL THEN
        SELECT c.id_canalisation, c.type_reseau INTO v_canalisation, v_reseau
        FROM reseau.canalisation c WHERE c.code = p_code;
    END IF;
    IF v_reseau IS NULL THEN
        RAISE EXCEPTION 'Objet « % » inconnu : code de nœud ou de canalisation attendu', p_code;
    END IF;
    IF v_reseau = 'AEP' THEN
        -- Un réseau maillé sous pression n'a pas de sens d'écoulement fixe.
        RAISE EXCEPTION 'Traçage sans objet sur l''eau potable (réseau maillé sous pression) : %', p_code;
    END IF;

    RETURN QUERY
    WITH RECURSIVE parcours AS (
        SELECT c.id_canalisation,
               CASE WHEN p_sens = 'aval' THEN c.id_noeud_aval ELSE c.id_noeud_amont END AS suivant,
               1 AS rang,
               coalesce(c.longueur_m, 0) AS distance,
               ARRAY[c.id_canalisation] AS chemin
        FROM reseau.canalisation c
        WHERE c.id_canalisation = v_canalisation
           OR (p_sens = 'aval' AND c.id_noeud_amont = v_noeud)
           OR (p_sens = 'amont' AND c.id_noeud_aval = v_noeud)
        UNION ALL
        SELECT c.id_canalisation,
               CASE WHEN p_sens = 'aval' THEN c.id_noeud_aval ELSE c.id_noeud_amont END,
               p.rang + 1,
               p.distance + coalesce(c.longueur_m, 0),
               p.chemin || c.id_canalisation
        FROM parcours p
        JOIN reseau.canalisation c
          ON (p_sens = 'aval' AND c.id_noeud_amont = p.suivant)
          OR (p_sens = 'amont' AND c.id_noeud_aval = p.suivant)
        -- Le chemin parcouru évite de tourner sans fin sur une boucle du réseau.
        WHERE NOT c.id_canalisation = ANY (p.chemin)
    ),
    premier AS (
        SELECT DISTINCT ON (p.id_canalisation) p.id_canalisation, p.rang, p.distance
        FROM parcours p
        ORDER BY p.id_canalisation, p.distance
    )
    SELECT c.id_canalisation, c.code, c.type_reseau, pr.rang, round(pr.distance, 2), c.geom
    FROM premier pr JOIN reseau.canalisation c USING (id_canalisation)
    ORDER BY pr.distance, c.code;
END;
$$;

COMMENT ON FUNCTION reseau.tracer(text, text) IS 'Canalisations à l''amont ou à l''aval d''un nœud ou d''une canalisation, avec la distance cumulée depuis le départ (m) ; réseaux d''assainissement et pluvial seulement';
