# HydroSIG Open

**Chaîne open source de géoréférencement, de contrôle qualité et de valorisation des réseaux d'eau potable et d'assainissement**

> **Avertissement.** La zone d'étude est la commune réelle de Saint-Grégoire (Ille-et-Vilaine, code INSEE 35278), décrite avec des données ouvertes réelles (IGN, cadastre Etalab). En revanche, **le réseau d'eau potable et d'assainissement est entièrement fictif** : il est généré automatiquement et ne représente en aucun cas le réseau réel de la commune. La mission et le cahier des charges sont également fictifs.

*Projet en construction : la présentation complète (schéma de la chaîne, captures, correspondance avec les missions d'un géomaticien réseaux) sera ajoutée au fil des étapes.*

## Outils

PostgreSQL/PostGIS, QGIS (PyQGIS), QField, Python (GeoPandas, Shapely, GDAL/OGR, ezdxf, pandas), Docker, Git. Projection Lambert 93 (EPSG:2154), altitudes NGF-IGN69.

## Démarrage rapide

Prérequis : Docker, [uv](https://docs.astral.sh/uv/) et GNU Make.

```bash
make installer      # environnement Python et fichier .env (mots de passe aléatoires)
make bdd-demarrer   # base PostGIS dans Docker (port local 5434)
make tests          # tests automatisés
make tout           # chaîne complète
make aide           # liste des commandes
```

## Arborescence

| Dossier | Contenu |
|---|---|
| [01_cadrage](01_cadrage) | Cahier des charges fictif, note de cadrage, planning, risques |
| [02_bdd](02_bdd) | MCD, MLD, MPD, dictionnaire, SQL PostGIS, conversion RAEPA |
| [03_donnees](03_donnees) | Données ouvertes et générateur de réseau fictif |
| [04_integration](04_integration) | ETL des relevés terrain et plans de récolement |
| [05_controles](05_controles) | Contrôles topologiques, attributaires, topographiques, hydrauliques |
| [06_terrain](06_terrain) | Projet QGIS pour QField |
| [07_valorisation](07_valorisation) | Atlas, fiches ouvrages, carte web, tableau de bord |
| [src/hydrosig](src/hydrosig) | Code Python commun (paquet installable) |
| [docker](docker) | PostGIS et pgAdmin |
| [tests](tests) | Tests pytest |
| [docs](docs) | Guides et schémas |

## Licence

[MIT](LICENSE)
