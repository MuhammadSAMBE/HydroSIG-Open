# Équivalences FME, Python et SQL

FME est l'outil courant des bureaux d'études pour intégrer et contrôler des données de réseaux. HydroSIG Open fait les mêmes traitements avec des outils libres : Python (GeoPandas, Shapely, pyogrio, ezdxf, rasterio) et SQL PostGIS. Cette note met en regard, pour chaque traitement du projet, le transformateur FME qu'on utiliserait et le code qui le remplace.

Elle sert à deux lectures. Un utilisateur de FME y retrouve ses repères dans le code. Un développeur y voit ce que FME apporte et ce qu'il faut écrire soi-même.

## Lecture et écriture

| Traitement | FME | HydroSIG Open |
|---|---|---|
| Lire un CSV de levés, typer les colonnes | Lecteur CSV, AttributeManager | `pandas.read_csv`, contrôle ligne par ligne dans [releves.py](../src/hydrosig/integration/releves.py) (`lire_csv`) |
| Lire un DXF : calques, blocs à attributs, données étendues | Lecteur AutoCAD DWG/DXF | ezdxf dans [recolements.py](../src/hydrosig/integration/recolements.py) (`lire_dxf`, `_xdata`) |
| Écrire un DXF avec calques, blocs et données étendues | Writer AutoCAD DWG/DXF | ezdxf dans [dxf.py](../src/hydrosig/valorisation/dxf.py) (`exporter_dxf`) |
| Lire un flux WFS ou WMS | Lecteur WFS, lecteur WMS | Requêtes HTTP (requests), lecture par GeoPandas et rasterio dans [telechargement.py](../src/hydrosig/donnees/telechargement.py) |
| Écrire GeoPackage et Shapefile | Writers GeoPackage et Esri Shapefile | pyogrio dans [raepa.py](../src/hydrosig/raepa.py) (`exporter`) |
| Lire et écrire PostGIS | Lecteur et writer PostGIS, SQLExecutor | psycopg, requêtes SQL paramétrées |
| Calculer une empreinte de fichier | CRCCalculator | `hashlib.sha256` dans [lots.py](../src/hydrosig/integration/lots.py) et [telechargement.py](../src/hydrosig/donnees/telechargement.py) (`empreinte`) |

## Transformation et rapprochement

| Traitement | FME | HydroSIG Open |
|---|---|---|
| Changer de système de coordonnées | Reprojector | `GeoDataFrame.to_crs`, `ST_Transform` |
| Rapprocher un point levé du regard le plus proche | NeighborFinder | `ORDER BY geom <-> point LIMIT 2` (index GiST), avec un test d'ambiguïté entre le premier et le second, dans [releves.py](../src/hydrosig/integration/releves.py) (`_apparier`) |
| Rapprocher par identifiant | FeatureMerger, DatabaseJoiner | Jointure SQL sur le code du regard |
| Recoller une extrémité sur un nœud | AnchoredSnapper | `ST_SetPoint` sur le premier ou le dernier sommet, dans [corrections.py](../src/hydrosig/controles/corrections.py) |
| Retourner une ligne dessinée à l'envers | Orientor | Inversion de la liste des sommets dans [recolements.py](../src/hydrosig/integration/recolements.py) |
| Caler un plan scanné sur des points d'appui | RasterGeoreferencer, AffineWarper | Moindres carrés (`numpy.linalg.lstsq`) et rasterio dans [plan_scanne.py](../src/hydrosig/integration/plan_scanne.py) (`caler`, `ecrire_geotiff`) |
| Lire l'altitude du MNT sous un point | PointOnRasterValueExtractor | `ST_Value` sur le raster chargé dans PostGIS (règle TOPO_Z_MNT) ; rasterio et interpolation bilinéaire (classe `Mnt` de [sources.py](../src/hydrosig/donnees/sources.py)) pour les profils en long |
| Calculer des statistiques par groupe | StatisticsCalculator, Aggregator | `GROUP BY` SQL, `DataFrame.groupby` |

## Contrôle qualité

| Traitement | FME | HydroSIG Open |
|---|---|---|
| Valider les géométries | GeometryValidator | `ST_IsSimple` dans la règle TOPO_AUTO_INTERSECTION |
| Construire la topologie nœuds et arcs | TopologyBuilder | Clés étrangères `id_noeud_amont`, `id_noeud_aval` et règles TOPO_* dans [regles.yml](../05_controles/regles.yml) |
| Repérer des doublons | DuplicateFilter, Matcher | `ST_DWithin` pour les regards, `ST_HausdorffDistance` pour les canalisations |
| Vérifier les domaines de valeurs | AttributeValidator, Tester | Clés étrangères vers les nomenclatures `ref.*`, règles ATT_* |
| Router les objets selon une condition | TestFilter | Clause `WHERE` de chaque règle |
| Comparer deux états d'un jeu | ChangeDetector | Écarts base et levé enregistrés dans `terrain.releve`, évaluation contre la vérité terrain dans [evaluation.py](../src/hydrosig/controles/evaluation.py) |
| Journaliser | Logger, journal de l'espace de travail | Module `logging`, un fichier par commande dans `sorties/journaux/` |
| Produire un rapport HTML | HTMLReportGenerator | Gabarits Jinja2 dans [modeles/](../src/hydrosig/modeles) |

## Orchestration

| Besoin | FME | HydroSIG Open |
|---|---|---|
| Enchaîner les traitements | Espace de travail, WorkspaceRunner | Cibles `make` et sous-commandes `hydrosig` |
| Paramétrer sans toucher au traitement | Paramètres publiés | Fichiers YAML : [parametres.yml](../04_integration/parametres.yml), [regles.yml](../05_controles/regles.yml) |
| Lancer à heure fixe ou sur dépôt de fichier | FME Flow (ex-FME Server), automatisations | Hors périmètre. Une tâche `cron` ou une GitHub Action suffirait |
| Code sur mesure | PythonCaller | Le projet entier est du Python |

## Ce que chaque outil apporte

FME reste plus rapide pour un traitement ponctuel sur un format nouveau. Le lecteur DWG natif évite une conversion. Un espace de travail se lit d'un coup d'œil, et un technicien sans formation en programmation peut le modifier.

Le code apporte ce que demande une chaîne répétée sur plusieurs missions :

- les tests automatiques : chaque règle est vérifiée sur un réseau sans défaut, qui ne doit produire aucune anomalie ;
- la revue des modifications ligne à ligne dans Git ;
- l'absence de licence, sur le poste du client comme en intégration continue ;
- les règles de contrôle en SQL, exécutées dans la base au plus près des données.

Les deux se combinent. Un PythonCaller peut appeler les fonctions de ce projet. Un espace de travail FME peut écrire dans la même base PostGIS et laisser les contrôles SQL au serveur.
