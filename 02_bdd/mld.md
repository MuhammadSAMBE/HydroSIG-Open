# Modèle logique (MLD) et modèle physique (MPD)

Notation : clé primaire soulignée en `_italique_`, clé étrangère précédée de `#`.

## MLD

```
NOEUD (_id_noeud_, code, nature, #type_reseau, z_tn, z_radier, profondeur, incertitude_xy_m,
       incertitude_z_m, #classe_precision_xy, #classe_precision_z, #source, date_leve,
       annee_pose, #qualite_annee, #etat, commentaire, date_creation, date_maj, geom)
REGARD (_#id_noeud_, #type_regard, forme, dimension_mm, presence_echelons)
OUVRAGE (_#id_noeud_, #type_ouvrage, nom, #diametre_mm, #id_branchement, nb_pompes,
         debit_nominal_m3h, milieu_recepteur)
CANALISATION (_id_canalisation_, code, #type_reseau, #fonction, #mode_circulation,
              #id_noeud_amont, #id_noeud_aval, #materiau, #diametre_mm, fe_amont, fe_aval,
              profondeur_moy_m, longueur_m, pente_pct, annee_pose, #qualite_annee, #etat,
              en_service, incertitude_xy_m, incertitude_z_m, #classe_precision_xy,
              #classe_precision_z, #source, date_leve, commentaire, date_creation, date_maj, geom)
BRANCHEMENT (_id_branchement_, code, #type_reseau, #id_canalisation, id_parcelle, #materiau,
             #diametre_mm, longueur_m, presence_boite, profondeur_boite_m, annee_pose, #etat,
             en_service, incertitude_xy_m, #classe_precision_xy, #source, date_creation,
             date_maj, geom)
INTERVENTION (_id_intervention_, code, #type_intervention, date_intervention, entreprise,
              description, #defaillance, #id_canalisation, #id_noeud, #id_branchement,
              date_creation, date_maj, geom)
```

Les tables de référence (`ref.*`) ont toutes la forme `(_code_, libelle, ...)` et portent, quand il existe, le code RAEPA correspondant.

## Passage du MCD au MLD

- La généralisation NŒUD / REGARD / OUVRAGE est traduite par une table mère et deux tables filles qui partagent la même clé (`id_noeud`). Les attributs communs, dont la géométrie, restent dans la table mère.
- Les associations 1,1 / 0,n (PART DE, ARRIVE À, EST PIQUÉ SUR) deviennent des clés étrangères côté 1,1.
- L'association CONCERNE devient trois clés étrangères exclusives sur INTERVENTION, contrôlées par `CHECK (num_nonnulls(...) = 1)`.
- PARCELLE reste externe : on stocke l'identifiant cadastral à 14 caractères, vérifié par une expression régulière.

## MPD

Le MPD correspond aux scripts SQL de [sql/](sql), exécutés dans l'ordre par `make bdd-init` :

| Script | Contenu |
|---|---|
| [00_schemas.sql](sql/00_schemas.sql) | Schémas `ref`, `reseau`, `terrain`, `controle`, `raepa` |
| [01_nomenclatures.sql](sql/01_nomenclatures.sql) | Domaines de valeurs et leurs codes RAEPA |
| [02_reseau.sql](sql/02_reseau.sql) | Tables du patrimoine, contraintes, index spatiaux |
| [03_triggers.sql](sql/03_triggers.sql) | Longueur, pente, classe de précision, horodatage |
| [04_terrain_controle.sql](sql/04_terrain_controle.sql) | Relevés, récolements, plans scannés, contrôle qualité |
| [05_vues.sql](sql/05_vues.sql) | Vues de consultation et de synthèse |
| [06_raepa.sql](sql/06_raepa.sql) | Listes de valeurs et vues d'export RAEPA v1.1 |
| [07_controle.sql](sql/07_controle.sql) | Fonctions et vue des contrôles qualité |
| [08_tracage.sql](sql/08_tracage.sql) | Traçage amont et aval (`reseau.tracer`) |
| [09_audit.sql](sql/09_audit.sql) | Schéma `audit` : journal des modifications par trigger |

Choix physiques :

- Géométries 2D en Lambert 93 (`geometry(..., 2154)`), altitudes NGF-IGN69 en attributs. C'est la forme attendue par RAEPA et elle évite les Z incohérents entre géométrie et attributs.
- Identifiants techniques `bigint GENERATED ALWAYS AS IDENTITY`, et identifiants métier (`code`) uniques et stables, seuls exposés dans les exports.
- Profondeur des nœuds en colonne générée (`z_tn - z_radier`) ; longueur, pente et classe de précision calculées par trigger.
- Index GiST sur toutes les géométries, index B-tree sur les clés de parcours amont/aval.
