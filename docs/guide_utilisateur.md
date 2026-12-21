# Guide utilisateur

Ce guide s'adresse au géomaticien qui exploite la chaîne : intégrer une livraison, lire les contrôles, produire les livrables, préparer une tournée. L'installation est décrite dans [installation.md](installation.md).

Chaque commande `make` appelle une sous-commande de `hydrosig`. `uv run hydrosig --help` les liste, avec leurs options.

## 1. Reconstruire la chaîne

```bash
make tout
```

La commande recrée le modèle, génère le jeu fictif, puis enchaîne intégration, contrôles, export RAEPA, valorisation et projet de terrain. Elle termine par le lint et les tests. Chaque étape écrit son journal dans `sorties/journaux/` et son bilan JSON dans son dossier de `sorties/`.

Pour relancer une seule étape après une modification :

| Modification | Commande |
|---|---|
| Un seuil d'intégration (`04_integration/parametres.yml`) | `make donnees integration` |
| Une règle ou un seuil de contrôle (`05_controles/regles.yml`) | `make donnees integration controles` |
| La charte graphique (`src/hydrosig/valorisation/charte.py`) | `make valorisation terrain` |

`make donnees` recharge la base existante avant de réintégrer. Une intégration relancée seule ignore les fichiers déjà chargés.

## 2. Intégrer une livraison

La chaîne lit les livrables dans `sorties/terrain_recu/` :

| Fichier | Nom attendu |
|---|---|
| Relevés GNSS | `releves_*.csv`, séparateur point-virgule, colonnes `matricule;code_objet;x;y;z;profondeur;precision_xy;precision_z;date_leve` |
| Récolements | `*.dxf`, suivant la charte de livraison ([04_integration](../04_integration)) |
| Plan scanné | `<nom>_scan.png` et ses points de calage `<nom>_points_calage.csv` |

```bash
make integration
```

À lire ensuite, dans l'ordre :

1. `sorties/integration/rapport_integration.html` : fichiers lus, objets intégrés et rejetés, résidus du calage ;
2. `sorties/integration/integration.gpkg` dans QGIS : chaque point levé avec son statut (CODE, PROXIMITE, NON_APPARIE, REJETE) et son motif.

Un point NON_APPARIE n'est pas une erreur de la chaîne. C'est un regard absent de la base, ou trop proche d'un autre pour trancher. Il se règle avec le topographe, pas en relâchant la tolérance.

## 3. Lire les contrôles

```bash
make controles
```

Ouvrir `sorties/controles/rapport_controles.html`. Le rapport donne, dans l'ordre : la synthèse, la carte des anomalies, la qualité par élément ISO 19157, le résultat de chaque règle, puis la liste des anomalies.

Dans QGIS, `sorties/controles/anomalies.gpkg` s'ouvre déjà symbolisé par gravité. Chaque point porte la règle, le code de l'objet en cause et un message lisible, par exemple « Extrémité aval sans regard ; regard le plus proche EU-R-0252 à 3,38 m ».

En base, la vue `controle.v_anomalie` donne les mêmes informations. La table `controle.correction` garde la valeur avant et après chaque correction automatique.

Pour contrôler sans rien corriger :

```bash
uv run hydrosig controler --sans-correction
```

### Ajouter une règle

Une règle se déclare dans `05_controles/regles.yml`, sans code Python :

```yaml
  - code: ATT_EXEMPLE
    famille: ATTRIBUTS
    libelle: Libellé court affiché dans le rapport
    gravite: MAJEURE            # BLOQUANTE, MAJEURE ou MINEURE
    element: "Cohérence logique : cohérence au domaine de valeurs"
    table: canalisation
    description: Ce que la règle vérifie et pourquoi.
    population: SELECT count(*) FROM reseau.canalisation
    requete: |
      SELECT c.id_canalisation AS id_objet, c.code AS code_objet, NULL::text AS code_lie,
             'Message lisible' AS message, NULL::numeric AS valeur,
             ST_LineInterpolatePoint(c.geom, 0.5) AS geom
      FROM reseau.canalisation c
      WHERE ...
```

La requête renvoie une ligne par anomalie, avec ces six colonnes. `population` compte les objets contrôlés : c'est le dénominateur du taux ISO 19157. Les seuils de la section `seuils` s'utilisent dans la requête sous la forme `%(nom_du_seuil)s`.

Une nouvelle règle doit passer `test_verite_sans_anomalie` : sur le réseau sans défaut, elle ne doit rien signaler.

## 4. Produire les livrables

```bash
make raepa          # sorties/raepa/
make valorisation   # sorties/valorisation/, docs/carte/, docs/tableau-de-bord/
```

| Livrable | Où | Comment l'ouvrir |
|---|---|---|
| Export RAEPA | `sorties/raepa/raepa_saint_gregoire.gpkg`, `shapefile/` | QGIS, ou tout SIG |
| Atlas A3 | `sorties/valorisation/atlas_reseaux.pdf` | Lecteur PDF |
| Projet de l'atlas | `sorties/valorisation/atlas_reseaux.qgz` | QGIS, panneau Atlas, pour retoucher et réexporter |
| Fiches ouvrages | `sorties/valorisation/fiches_ouvrages.pdf` | Lecteur PDF |
| Profils en long | `sorties/valorisation/profils_en_long_EU.pdf`, `_UNI`, `_EP` | Lecteur PDF |
| Plan DXF | `sorties/valorisation/patrimoine_reseaux.dxf` | AutoCAD, LibreCAD, QGIS |
| Carte web | `docs/carte/index.html` | Navigateur, avec connexion |
| Tableau de bord | `docs/tableau-de-bord/index.html` | Navigateur |

La carte web lit ses données dans `docs/carte/donnees.js`. Pour l'ouvrir en local sans serveur, un double-clic sur `index.html` suffit.

Sans QGIS, `uv run hydrosig valoriser --sans-atlas` produit tout sauf l'atlas.

## 5. Préparer une tournée et intégrer le retour

```bash
make terrain
```

Copier `sorties/terrain_qfield.zip` sur la tablette, le décompresser et ouvrir `hydrosig_terrain.qgz` dans QField. Les formulaires sont décrits dans [06_terrain](../06_terrain).

Au retour, récupérer `saisies.gpkg` et les photos du dossier `DCIM/`, puis :

```bash
make importer-terrain SAISIES=chemin/vers/saisies.gpkg
```

Le journal liste ce qui est intégré, les rejets et les écarts de profondeur de plus de 10 cm. Une anomalie infirmée et justifiée passe au statut ACCEPTEE. Elle sort des anomalies à traiter et des taux ISO 19157. Les passages suivants de `make controles` la reprennent comme acceptée, tant que la règle, l'objet et l'objet lié restent les mêmes.

## 6. Tracer l'amont ou l'aval

```bash
make tracer CODE=EU-PR-0008 SENS=amont
uv run hydrosig tracer EU-R-0092 --sens aval
```

Le départ est un code de nœud ou de canalisation, sur l'assainissement ou le pluvial. Le journal donne le linéaire, les branchements raccordés, les ouvrages traversés et les extrémités : têtes de réseau vers l'amont, points d'arrivée vers l'aval. La couche est écrite dans `sorties/tracage/<code>_<sens>.gpkg`, avec pour chaque canalisation son rang et sa distance au départ.

Usages courants : compter les branchements raccordés à un poste avant une coupure, suivre une pollution jusqu'à l'exutoire, repérer une canalisation saisie à contre-sens (le parcours vers l'aval se divise là où il ne devrait pas).

## 7. Retrouver l'historique d'un objet

Toute modification du patrimoine est journalisée dans `audit.journal`. La vue `audit.v_historique` la présente par objet :

```sql
SELECT horodatage, operation, application, colonnes, avant, apres
FROM audit.v_historique WHERE code_objet = 'EU-R-0028' ORDER BY horodatage;
```

`application` dit quelle commande a écrit (`hydrosig integrer`, `hydrosig controler`, ou le logiciel utilisé). `avant` et `apres` ne contiennent que les colonnes modifiées.

## 8. Consulter la base

```bash
make pgadmin   # http://localhost:5050
```

Dans QGIS, créer une connexion PostgreSQL avec les paramètres de `.env` (hôte `localhost`, port 5434). Les vues utiles :

| Vue | Contenu |
|---|---|
| `reseau.v_canalisation`, `reseau.v_regard`, `reseau.v_ouvrage` | Patrimoine avec libellés des nomenclatures |
| `controle.v_anomalie` | Anomalies avec règle, gravité, statut et vérification terrain |
| `raepa.*` | Tables du géostandard RAEPA, prêtes à exporter |
| `audit.v_historique` | Historique des modifications, objet par objet |

Le dictionnaire de données complet est dans [02_bdd/dictionnaire_donnees.md](../02_bdd/dictionnaire_donnees.md).
