-- Vues de consultation (QGIS, atlas, tableau de bord).

CREATE VIEW reseau.v_regard AS
SELECT n.id_noeud, n.code, n.type_reseau, r.type_regard, r.forme, r.dimension_mm,
       r.presence_echelons, n.z_tn, n.z_radier, n.profondeur, n.incertitude_xy_m,
       n.classe_precision_xy, n.classe_precision_z, n.source, n.date_leve,
       n.annee_pose, n.etat, n.commentaire, n.date_maj,
       (SELECT count(*) FROM reseau.canalisation c WHERE c.id_noeud_aval = n.id_noeud) AS nb_entrees,
       (SELECT count(*) FROM reseau.canalisation c WHERE c.id_noeud_amont = n.id_noeud) AS nb_sorties,
       n.geom
FROM reseau.noeud n
JOIN reseau.regard r USING (id_noeud);
COMMENT ON VIEW reseau.v_regard IS 'Regards avec leurs attributs de nœud et le nombre de canalisations raccordées';

CREATE VIEW reseau.v_ouvrage AS
SELECT n.id_noeud, n.code, n.type_reseau, o.type_ouvrage, t.libelle AS libelle_type,
       o.nom, o.diametre_mm, o.id_branchement, o.nb_pompes, o.debit_nominal_m3h,
       o.milieu_recepteur, n.z_tn, n.z_radier, n.profondeur, n.incertitude_xy_m,
       n.classe_precision_xy, n.source, n.date_leve, n.annee_pose, n.etat, n.date_maj,
       n.geom
FROM reseau.noeud n
JOIN reseau.ouvrage o USING (id_noeud)
JOIN ref.type_ouvrage t ON t.code = o.type_ouvrage;
COMMENT ON VIEW reseau.v_ouvrage IS 'Ouvrages et appareillages avec leur libellé de type';

CREATE VIEW reseau.v_canalisation AS
SELECT c.id_canalisation, c.code, c.type_reseau, c.fonction, c.mode_circulation,
       c.materiau, m.libelle AS libelle_materiau, c.diametre_mm,
       na.code AS code_amont, nv.code AS code_aval,
       c.fe_amont, c.fe_aval, c.longueur_m, c.pente_pct,
       round(na.z_tn - c.fe_amont, 2) AS profondeur_amont_m,
       round(nv.z_tn - c.fe_aval, 2) AS profondeur_aval_m,
       c.annee_pose, c.etat, c.en_service, c.classe_precision_xy, c.classe_precision_z,
       c.source, c.date_leve, c.date_maj, c.geom
FROM reseau.canalisation c
JOIN ref.materiau m ON m.code = c.materiau
LEFT JOIN reseau.noeud na ON na.id_noeud = c.id_noeud_amont
LEFT JOIN reseau.noeud nv ON nv.id_noeud = c.id_noeud_aval;
COMMENT ON VIEW reseau.v_canalisation IS 'Canalisations avec codes des nœuds extrémités et profondeurs de fil d''eau';

CREATE VIEW reseau.v_synthese_lineaire AS
SELECT c.type_reseau, c.materiau, m.libelle AS libelle_materiau,
       count(*) AS nb_troncons,
       round(sum(c.longueur_m) / 1000, 3) AS longueur_km
FROM reseau.canalisation c
JOIN ref.materiau m ON m.code = c.materiau
GROUP BY c.type_reseau, c.materiau, m.libelle;
COMMENT ON VIEW reseau.v_synthese_lineaire IS 'Linéaire par réseau et par matériau';

CREATE VIEW reseau.v_synthese_precision AS
SELECT c.type_reseau, c.classe_precision_xy,
       round(sum(c.longueur_m) / 1000, 3) AS longueur_km,
       round(100 * sum(c.longueur_m) / sum(sum(c.longueur_m)) OVER (PARTITION BY c.type_reseau), 1)
           AS part_pct
FROM reseau.canalisation c
GROUP BY c.type_reseau, c.classe_precision_xy;
COMMENT ON VIEW reseau.v_synthese_precision IS 'Part du linéaire de chaque réseau par classe de précision (objectif : classe A)';
