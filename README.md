# HydroSIG Open

Chaîne open source de géoréférencement, de contrôle qualité et de valorisation des réseaux d'eau potable et d'assainissement.

[![Intégration continue](https://github.com/MuhammadSAMBE/HydroSIG-Open/actions/workflows/ci.yml/badge.svg)](https://github.com/MuhammadSAMBE/HydroSIG-Open/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab)
![PostGIS 3.5](https://img.shields.io/badge/PostGIS-3.5-336791)
![QGIS 3.44 LTR](https://img.shields.io/badge/QGIS-3.44%20LTR-589632)
![RAEPA v1.1](https://img.shields.io/badge/RAEPA-v1.1-1757ac)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-lightgrey)](LICENSE)

> **Réseau fictif.** La zone d'étude est la commune réelle de Saint-Grégoire (Ille-et-Vilaine, code INSEE 35278), décrite avec des données ouvertes réelles : BD TOPO et RGE ALTI de l'IGN, cadastre Etalab. Le réseau d'eau potable et d'assainissement est entièrement fictif. Il est généré par le projet et ne représente pas le réseau réel de la commune. Le maître d'ouvrage et la mission sont également fictifs.

Le projet reproduit le travail d'un géomaticien en bureau d'études réseaux, de la lecture du cahier des charges à la remise des livrables. Il part d'une base patrimoniale de qualité inconnue, y intègre des levés GNSS, des plans de récolement DXF et un ancien plan papier, contrôle le tout selon des règles écrites, puis produit les documents d'exploitation et le projet de terrain. Tout tourne avec des logiciels libres, en une commande.

[Carte web](https://muhammadsambe.github.io/HydroSIG-Open/carte/) · [Tableau de bord qualité](https://muhammadsambe.github.io/HydroSIG-Open/tableau-de-bord/) · [Documentation](docs)

![Carte web des réseaux : canalisations par réseau, regards, anomalies à traiter colorées par gravité, sur le plan IGN](docs/captures/carte_web.jpg)

## Missions couvertes

| Mission d'un géomaticien réseaux | Dans le projet |
|---|---|
| Analyse du cahier des charges et cadrage d'une mission de géoréférencement | [Cahier des charges fictif](01_cadrage/cahier_des_charges.md), [note de cadrage](01_cadrage/note_de_cadrage.md) avec matrice de traçabilité, [planning](01_cadrage/planning.md), [risques](01_cadrage/risques.md) |
| Gestion de base de données, conversion entre modèles de données | [MCD, MLD, MPD PostGIS](02_bdd), nomenclatures, triggers, historique des modifications par trigger d'audit, export au géostandard RAEPA v1.1 |
| Préparation de projets QGIS pour les équipes de terrain | [Projet QField généré par PyQGIS](06_terrain) : formulaires à onglets, listes de valeurs, contraintes, retour des saisies en base |
| Intégration de données de terrain et de plans de récolement | [Relevés GNSS, récolements DXF, plan scanné calé](04_integration), chaque fichier tracé par son empreinte |
| Contrôle topographique, topologique et attributaire, corrections | [20 règles SQL](05_controles), corrections automatiques tracées, rapport ISO 19157 |
| Analyse de la cohérence hydraulique | Contre-pentes, sens d'écoulement, pentes faibles, diamètres décroissants, [profils en long](07_valorisation), [traçage amont et aval](02_bdd#traçage-amont-et-aval) |
| Plans, atlas des réseaux et fiches ouvrages | [Atlas A3 au 1/1000 en PyQGIS](07_valorisation), fiches ouvrages, DXF aux couleurs NF P 98-332 |
| Développement et optimisation des process internes | Chaîne reproductible (`make tout`), 106 tests, intégration continue, [équivalences FME vers Python](docs/equivalences_fme_python.md) |

## Résultats sur le jeu fictif

| Étape | Résultat |
|---|---|
| Patrimoine | 1 080 canalisations (50,6 km), 757 regards, 964 ouvrages et appareillages, 1 560 branchements |
| Levés GNSS | 554 points, 543 rapprochés sans erreur, 9 laissés en attente (regard absent ou ambigu), 2 rejetés pour précision insuffisante |
| Classe A | Nœuds d'assainissement en classe A : 163 avant intégration, 715 après |
| Récolements DXF | 9 regards, 9 canalisations et 10 branchements intégrés sans ressaisie |
| Plan de 1978 | Calé sur 8 points, RMS de 0,225 m |
| Contrôles | 144 anomalies, 22 corrigées automatiquement, 122 à traiter, dont 10 bloquantes |
| Détection | 135 erreurs injectées dans la base : 131 détectées, 4 déjà corrigées par les levés, aucune manquée |
| ISO 19157 | 6 éléments de qualité sur 7 conformes. La cohérence conceptuelle (1,41 % pour un seuil de 1 %) bloque la réception |
| RAEPA | 4 386 objets exportés, conformes aux listes de valeurs du standard |
| Livrables | Atlas de 20 planches, 24 fiches ouvrages, 7 profils en long, DXF de 8 995 entités sur 24 calques |
| Terrain | Projet QField de 14 couches, 3 formulaires, 122 anomalies à vérifier sur place |
| Traçage | En amont du poste EU-PR-0008 : 64 canalisations, 2 972 m, 100 branchements raccordés |

Les erreurs injectées sont listées dans un manifeste. Il permet de mesurer ce que les contrôles trouvent, ce qu'aucun jeu de données réel ne permet.

## Chaîne de traitement

```mermaid
flowchart LR
    A["Données ouvertes<br/>IGN, cadastre"] --> B[("PostGIS")]
    G["Réseau fictif<br/>base existante"] --> B
    T["Levés GNSS<br/>récolements DXF<br/>plan scanné"] -->|intégration| B
    B -->|"20 règles SQL"| C["Anomalies<br/>rapport ISO 19157"]
    C -->|corrections sûres| B
    B --> R["RAEPA v1.1"]
    B --> V["Atlas, fiches, profils<br/>DXF, carte web"]
    B --> Q["Projet QField"]
    Q -.->|retour terrain| B
```

Le détail des étapes, des commandes et des tables est dans [docs/chaine.md](docs/chaine.md).

## Livrables

| | |
|---|---|
| ![Planche de l'atlas au 1/1000](docs/captures/atlas_planche_08.png) | ![Profil en long d'un collecteur d'eaux usées](docs/captures/profil_en_long_eu.png) |
| Atlas A3 au 1/1000, généré par PyQGIS | Profil en long à échelles exactes, avec guitare |
| ![Fiche d'un poste de refoulement](docs/captures/fiche_poste_refoulement.png) | ![Formulaire de visite de regard dans le projet QField](docs/captures/qfield_formulaire_visite.png) |
| Fiche ouvrage A4 | Formulaire de visite du projet QField |

Le [tableau de bord qualité](docs/captures/tableau_de_bord.png) résume la précision par réseau, l'apport des levés et la conformité ISO 19157.

## Démarrage rapide

Prérequis : Docker, [uv](https://docs.astral.sh/uv/) et GNU Make. QGIS est facultatif : à défaut, l'image Docker officielle est utilisée.

```bash
make installer      # environnement Python et fichier .env (mots de passe aléatoires)
make bdd-demarrer   # base PostGIS dans Docker (port local 5434)
make tout           # chaîne complète, lint et tests
make aide           # liste des commandes
```

La chaîne part d'un extrait figé des données ouvertes, vérifié par empreintes SHA-256 : elle donne le même résultat à chaque exécution, sans dépendre des services de l'IGN. Voir le [guide d'installation](docs/installation.md) et le [guide utilisateur](docs/guide_utilisateur.md).

## Outils

| Besoin | Outil |
|---|---|
| Base de données | PostgreSQL 17, PostGIS 3.5 |
| SIG et mise en page | QGIS 3.42 et 3.44 LTR, PyQGIS |
| Terrain | QField |
| Traitements | Python 3.12 : GeoPandas, Shapely, pyogrio (GDAL/OGR), rasterio, ezdxf, NetworkX, pandas, Matplotlib |
| Web | MapLibre GL JS, fonds WMTS de la Géoplateforme IGN |
| Reproductibilité | Docker, uv, Make, pytest, ruff, GitHub Actions |

Projection Lambert 93 (EPSG:2154), altitudes NGF-IGN69. Python remplace FME, le DXF remplace AutoCAD : la note [équivalences FME vers Python](docs/equivalences_fme_python.md) met chaque traitement en regard.

## Arborescence

| Dossier | Contenu |
|---|---|
| [01_cadrage](01_cadrage) | Cahier des charges fictif, note de cadrage, planning, risques |
| [02_bdd](02_bdd) | MCD, MLD, MPD, dictionnaire, UML, SQL PostGIS, conversion RAEPA |
| [03_donnees](03_donnees) | Données ouvertes, extrait figé, générateur de réseau fictif et erreurs injectées |
| [04_integration](04_integration) | Intégration des relevés GNSS, récolements DXF et plan scanné |
| [05_controles](05_controles) | Règles de contrôle, corrections automatiques, rapport ISO 19157 |
| [06_terrain](06_terrain) | Projet QField et retour des saisies |
| [07_valorisation](07_valorisation) | Atlas, fiches ouvrages, profils en long, DXF, carte web, tableau de bord |
| [src/hydrosig](src/hydrosig) | Code Python (paquet installable, commande `hydrosig`) |
| [docker](docker) | PostGIS et pgAdmin |
| [tests](tests) | Tests pytest |
| [docs](docs) | Installation, guide, schéma, sources, pages web publiées |

## Limites

- Le réseau, ses défauts et les livrables de terrain sont simulés. Les règles ont été éprouvées sur des erreurs connues, pas sur une base réelle.
- Le levé GNSS ne couvre que l'assainissement : 23 % seulement du linéaire d'eau potable est en classe A.
- Le projet QField a été vérifié dans QGIS, pas sur une tablette.
- La carte web demande une connexion (MapLibre et fonds IGN chargés en ligne).
- Les sources réglementaires et leurs limites sont dans [docs/sources.md](docs/sources.md).

## Licence

Code sous [licence MIT](LICENSE). Données IGN et cadastre sous Licence Ouverte Etalab 2.0.
