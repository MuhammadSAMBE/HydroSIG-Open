# Note de cadrage

Réponse du titulaire au [cahier des charges fictif](cahier_des_charges.md). La note fixe les objectifs, la démarche, l'organisation et les hypothèses avant le démarrage. Elle sert de référence en cas de désaccord sur le périmètre.

> Mission fictive. Le maître d'ouvrage, l'équipe et le réseau sont inventés pour le projet HydroSIG Open.

## 1. Lecture du cahier des charges

Le besoin réel du maître d'ouvrage tient en une phrase : pouvoir répondre en classe A aux déclarations de travaux sur son réseau d'assainissement, avec une base dont il connaît la qualité.

Trois points du cahier des charges orientent la démarche.

- La base existante est de qualité inconnue. Les contrôles doivent donc précéder toute valorisation, et leur résultat doit être chiffré.
- Le levé GNSS ne porte que sur l'assainissement. L'eau potable ne gagne la classe A que par les récolements. Le reste du réseau AEP restera en classe B ou C, ce qui doit être annoncé dès le départ.
- L'exigence de traitements « relançables sans licence » exclut FME et AutoCAD. Les mêmes traitements sont écrits en Python et en SQL. La note [docs/equivalences_fme_python.md](../docs/equivalences_fme_python.md) donne la correspondance.

## 2. Objectifs mesurables

| Objectif | Indicateur | Cible |
|---|---|---|
| Localiser l'assainissement en classe A | Part des regards EU, UNI et EP en classe A | Tous les regards levés et rapprochés |
| Connaître la qualité de la base | Taux de non-conformité par élément ISO 19157 | Sous les seuils du § 6 du cahier des charges |
| Détecter les erreurs | Erreurs injectées dans le jeu fictif et non détectées | Aucune |
| Corriger sans dégrader | Anomalies restantes après correction automatique, branchements perdus | Aucun |
| Rendre la chaîne reproductible | Reconstruction complète par une commande | `make tout` sur une base vide |

## 3. Démarche

La chaîne suit l'ordre des prestations. Chaque phase lit la base, écrit dans la base et laisse un bilan chiffré.

| Phase | Prestations | Dossier du dépôt | Commande |
|---|---|---|---|
| 0. Socle | Base PostGIS, modèle de données, nomenclatures RAEPA | [02_bdd](../02_bdd) | `make bdd-init` |
| 1. Données | Fond de plan IGN et cadastre, base existante, livrables terrain | [03_donnees](../03_donnees) | `make donnees` |
| 2. Intégration | Relevés GNSS, récolements DXF, plan scanné | [04_integration](../04_integration) | `make integration` |
| 3. Contrôles | 20 règles, corrections automatiques, rapport ISO 19157 | [05_controles](../05_controles) | `make controles` |
| 4. Export | RAEPA v1.1 en GeoPackage et Shapefile | [02_bdd/raepa](../02_bdd/raepa) | `make raepa` |
| 5. Valorisation | Atlas, fiches, profils, DXF, carte web, tableau de bord | [07_valorisation](../07_valorisation) | `make valorisation` |
| 6. Terrain | Projet QField, vérification des anomalies, retour en base | [06_terrain](../06_terrain) | `make terrain` |

L'intégration passe avant les contrôles. Un contrôle sur la base brute signalerait des écarts que les levés corrigent de toute façon. Le projet de terrain vient en dernier : il emporte les anomalies que le bureau n'a pas pu trancher.

## 4. Organisation (fictive)

| Rôle | Responsabilités |
|---|---|
| Chef de projet | Relation avec le maître d'ouvrage, planning, réception |
| Géomaticien | Base de données, intégration, contrôles, livrables |
| Topographes (2) | Levés GNSS, vérification des anomalies sur place |
| Référent hydraulique | Validation des règles de cohérence hydraulique et des profils en long |

| Activité | Chef de projet | Géomaticien | Topographes | Référent hydraulique |
|---|---|---|---|---|
| Analyse du cahier des charges | R | C | | C |
| Modèle de données et RAEPA | A | R | | |
| Levés GNSS | A | C | R | |
| Intégration | A | R | C | |
| Règles de contrôle | A | R | | C |
| Vérification terrain | A | C | R | |
| Livrables et rapport qualité | A | R | | C |

R : réalise. A : approuve. C : consulté.

Deux réunions jalonnent la mission avec le maître d'ouvrage : lancement (validation de cette note) et réception (présentation du rapport qualité).

## 5. Hypothèses et exclusions

- Le maître d'ouvrage fournit la base existante sous huit jours. Dans le projet, elle est simulée par le générateur de [03_donnees](../03_donnees).
- Les ouvrages en PE, PP et plomb sont classés flexibles, les autres rigides. Le seuil de la classe A en dépend (40 ou 50 cm).
- Le MNT RGE ALTI au pas de 1 m sert de référence pour contrôler les cotes du terrain. Son incertitude propre explique le seuil de 0,80 m.
- La détection de réseaux non visibles (géoradar, électromagnétisme) est exclue. Une canalisation entre deux regards levés est supposée droite.
- Les objets découverts sur le terrain ne sont pas intégrés. Ils sont listés pour un levé ultérieur.
- L'inspection télévisée des collecteurs (ITV) et la modélisation hydraulique sont hors périmètre.

## 6. Livrables et calendrier

Le calendrier prévisionnel est dans [planning.md](planning.md). Les risques identifiés et les parades sont dans [risques.md](risques.md).

## 7. Traçabilité des exigences

Chaque exigence du cahier des charges renvoie au code qui la traite et à la vérification qui la prouve. Une exigence couverte en partie est signalée comme telle.

| Exigence | Traitement | Vérification | Statut |
|---|---|---|---|
| EX-01 État initial | Classes des nœuds d'assainissement avant et après intégration ([rapport d'intégration](../04_integration)) | Rapport HTML, `bilan_integration.json` | Partiel : pas de bilan initial des attributs manquants avant intégration |
| EX-02 Projet de terrain | [pyqgis/projet_qfield.py](../src/hydrosig/pyqgis/projet_qfield.py) | `test_projet_qfield`, `test_schema_des_saisies` | Couvert, non testé sur tablette |
| EX-03 Levés à 10 cm | [integration/releves.py](../src/hydrosig/integration/releves.py), seuils dans [parametres.yml](../04_integration/parametres.yml) | `test_releves_apparies_sans_erreur` | Couvert |
| EX-04 Traçabilité des fichiers | [integration/lots.py](../src/hydrosig/integration/lots.py) | `test_lot_deja_integre_ignore`, `test_retour_terrain` | Couvert |
| EX-05 Rapprochement sans ambiguïté | [integration/releves.py](../src/hydrosig/integration/releves.py) | `test_releves_apparies_sans_erreur` | Couvert |
| EX-06 Récolements DXF | [integration/recolements.py](../src/hydrosig/integration/recolements.py) | `test_lecture_dxf`, `test_recolements_integres` | Couvert |
| EX-07 Plan scanné | [integration/plan_scanne.py](../src/hydrosig/integration/plan_scanne.py) | `test_calage_retrouve_la_transformation`, `test_calage_trop_peu_de_points` | Couvert |
| EX-08 Règles de contrôle | [05_controles/regles.yml](../05_controles/regles.yml) | `test_catalogue_complet`, `test_taux_de_detection` | Couvert |
| EX-09 Seuils | [05_controles/regles.yml](../05_controles/regles.yml), section `seuils` | `test_verite_sans_anomalie` | Couvert |
| EX-10 Corrections tracées | [controles/](../src/hydrosig/controles) | `test_corrections_automatiques` | Couvert |
| EX-11 Vérification terrain | [qfield/importation.py](../src/hydrosig/qfield/importation.py) | `test_retour_terrain` | Couvert |
| EX-12 RAEPA v1.1 | [02_bdd/sql](../02_bdd/sql), [raepa.py](../src/hydrosig/raepa.py) | `test_export_conforme_au_standard`, `test_valeurs_converties` | Couvert |
| EX-13 Atlas 1/1000 | [pyqgis/atlas.py](../src/hydrosig/pyqgis/atlas.py) | `test_planches_couvrent_le_reseau`, `test_atlas_pyqgis` | Couvert |
| EX-14 Fiches ouvrages | [valorisation/fiches.py](../src/hydrosig/valorisation/fiches.py) | `test_fiches_ouvrages` | Couvert |
| EX-15 Profils en long | [valorisation/profils.py](../src/hydrosig/valorisation/profils.py) | `test_echelle_du_profil`, `test_collecteurs_continus`, `test_profils_pdf` | Couvert |
| EX-16 DXF normé | [valorisation/dxf.py](../src/hydrosig/valorisation/dxf.py) | `test_dxf_norme` | Couvert |
| EX-17 Rapport ISO 19157 | [controles/chaine.py](../src/hydrosig/controles/chaine.py), [rapport](../05_controles) | `test_qualite_iso_par_element` | Couvert |
| EX-18 Carte web | [valorisation/web.py](../src/hydrosig/valorisation/web.py) | `test_carte_web` | Couvert |
