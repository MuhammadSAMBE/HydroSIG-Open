# Installation

La chaîne tourne sur macOS et Linux. Sous Windows, passer par WSL 2.

## Prérequis

| Outil | Rôle | Remarque |
|---|---|---|
| Docker | Base PostGIS, et QGIS si absent du poste | Docker Desktop sur macOS |
| [uv](https://docs.astral.sh/uv/) | Python 3.12 et dépendances | uv installe lui-même Python 3.12 |
| GNU Make | Commandes du projet | Présent sur macOS et Linux |
| QGIS (facultatif) | Atlas et projet QField | Vérifié avec QGIS 3.42 et 3.44. Sans QGIS, l'image Docker `qgis/qgis:3.44` est utilisée |

Aucune autre installation n'est nécessaire. GDAL est fourni par les paquets Python (pyogrio, rasterio).

## Premier lancement

```bash
make installer      # environnement Python et fichier .env
make bdd-demarrer   # base PostGIS dans Docker, sur le port local 5434
make tout           # chaîne complète, lint et tests
```

`make installer` crée `.env` à partir de `.env.example`, avec des mots de passe tirés au hasard. Ce fichier est ignoré par Git. Il ne doit pas être commité.

La base n'écoute que sur la machine locale (`127.0.0.1`). Le port 5434 évite le conflit avec un PostgreSQL déjà installé sur 5432. Pour le changer, modifier `POSTGRES_PORT` dans `.env`.

`make tout` dure un peu plus de 2 minutes sur un Mac à puce Apple avec QGIS installé, tests compris, une fois les images Docker téléchargées. Avec le repli Docker pour QGIS, l'atlas seul prend environ 3 minutes : l'image n'existe qu'en amd64 et elle est émulée.

## QGIS

Le lanceur cherche un Python capable d'importer `qgis.core`, dans cet ordre :

1. la variable d'environnement `HYDROSIG_QGIS_PYTHON`, chemin d'un interpréteur ;
2. QGIS pour macOS installé dans `/Applications` ;
3. le `python3` du système, avec les paquets QGIS de Debian, Ubuntu ou Fedora ;
4. l'image Docker `qgis/qgis:3.44`, téléchargée au premier usage (3,4 Go).

Pour imposer un QGIS précis :

```bash
export HYDROSIG_QGIS_PYTHON="/chemin/vers/python3"
```

Sans QGIS ni Docker, `uv run hydrosig valoriser --sans-atlas` produit tout sauf l'atlas. Le projet QField demande QGIS.

## Vérifier l'installation

```bash
make verifier-bdd   # connexion à la base, versions de PostgreSQL et PostGIS
make tests          # une centaine de tests, dont ceux sur la base
```

Les tests qui demandent la base créent leur propre base `hydrosig_test` et annulent leurs écritures. Ils sont ignorés si PostGIS est injoignable, sauf en intégration continue, où une base absente fait échouer la suite.

## Administration de la base

```bash
make pgadmin             # pgAdmin sur http://localhost:5050
make bdd-arreter         # arrête les conteneurs, garde les données
make bdd-reinitialiser   # supprime les conteneurs et le volume de données
make nettoyer            # supprime sorties/ et les caches
```

L'identifiant et le mot de passe de pgAdmin sont dans `.env`.

## Données ouvertes

`make tout` n'interroge pas les services de l'IGN. Il part de l'extrait figé versionné dans `03_donnees/extrait_fige/`, dont chaque fichier est vérifié par son empreinte SHA-256. Pour retélécharger les données :

```bash
make telecharger     # dans 03_donnees/brut, non versionné
make figer-extrait   # recopie dans l'extrait figé, après contrôle
```

Le projet QField charge en plus les fonds WMTS de l'IGN quand une connexion existe. Sans connexion, il reste utilisable sur le fond vectoriel du GeoPackage. La carte web demande une connexion : MapLibre et les fonds IGN sont chargés en ligne.

## Problèmes connus

| Symptôme | Cause | Solution |
|---|---|---|
| `Variables manquantes : POSTGRES_DB, ...` | `.env` absent | `make installer` |
| `Base PostGIS injoignable sur localhost:5434` | Base arrêtée | `make bdd-demarrer` |
| `patrimoine.gpkg absent : lancez « make valorisation » avant` | Étapes lancées dans le désordre | Suivre l'ordre de `make tout` |
| `déjà intégré (lot n)` | Fichier déjà chargé, repéré par son empreinte | Normal : relancer ne modifie pas la base. `make donnees` repart d'une base neuve |
| Atlas très lent | QGIS sous Docker émulé | Installer QGIS ou définir `HYDROSIG_QGIS_PYTHON` |
