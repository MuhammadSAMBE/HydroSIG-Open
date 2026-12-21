# 02_bdd : conception de la base de données

Base PostgreSQL/PostGIS qui porte le patrimoine des réseaux d'eau potable et d'assainissement, les données reçues du terrain et les résultats du contrôle qualité.

## Contenu

| Fichier | Rôle |
|---|---|
| [mcd.md](mcd.md) | MCD Merise : entités, associations, cardinalités |
| [mld.md](mld.md) | MLD, passage du MCD au MLD, choix du MPD |
| [uml.md](uml.md) | Diagramme de classes et cas d'utilisation |
| [dictionnaire_donnees.md](dictionnaire_donnees.md) | Dictionnaire généré depuis la base, avec les domaines de valeurs |
| [sql/](sql) | MPD : schémas, nomenclatures, tables, triggers, vues, export RAEPA |
| [raepa/correspondance_raepa.csv](raepa/correspondance_raepa.csv) | Correspondance champ par champ vers RAEPA v1.1 |

## Schémas

- `ref` : domaines de valeurs (matériau, diamètre, type de réseau, état, classe de précision, type d'ouvrage, ...), avec le code RAEPA de chaque valeur.
- `reseau` : nœuds (regards et ouvrages), canalisations, branchements, interventions.
- `terrain` : relevés topographiques, objets de récolement DXF, plans scannés géoréférencés.
- `controle` : règles, passages de contrôle, anomalies et corrections.
- `raepa` : vues d'export au géostandard RAEPA v1.1.

## Calculs faits par la base

- Longueur 2D des canalisations et branchements.
- Pente en % à partir des fils d'eau : `(fe_amont - fe_aval) / longueur`. Une pente négative signale une contre-pente.
- Profondeur des nœuds : `z_tn - z_radier` (colonne générée).
- Classe de précision A, B ou C à partir de l'incertitude de localisation, avec le seuil de 0,40 m pour un ouvrage rigide et 0,50 m pour un ouvrage flexible (arrêté du 15 février 2012). Le classement des matériaux en rigide ou flexible est une hypothèse du projet : PE, PP et plomb sont classés flexibles.
- Horodatage de chaque modification.

## Conversion vers RAEPA

Les vues du schéma `raepa` produisent les huit tables du standard (`RAEPA_CANALAEP_L`, `RAEPA_CANALASS_L`, `RAEPA_APPARAEP_P`, `RAEPA_OUVRAEP_P`, `RAEPA_APPARASS_P`, `RAEPA_OUVRASS_P`, `RAEPA_REPARAEP_P`, `RAEPA_REPARASS_P`).

Points de conversion à connaître :

- Les regards deviennent des ouvrages d'assainissement de fonction 06 (« Regard »).
- Les branchements deviennent des canalisations avec `BRANCHEMNT = O`, rattachées à leur conduite par `IDCANPPALE`.
- Les vannes, vidanges, poteaux incendie et compteurs deviennent des appareillages AEP.
- `Z` des nœuds est l'altitude du tampon ; les fils d'eau sont dans `ZAMONT` et `ZAVAL` des canalisations.

`make raepa` vérifie la conformité de l'export (noms et ordre des champs, codes présents dans les listes `VAL_RAEPA_*`, identifiants uniques), puis écrit un GeoPackage et un jeu de Shapefiles dans `sorties/raepa/`. L'export est refusé s'il n'est pas conforme.

## Commandes

```bash
make bdd-init       # recrée le modèle (toutes les données sont effacées)
make dictionnaire   # régénère le dictionnaire après une modification du SQL
make diagrammes     # rend cas_utilisation.svg
make raepa          # export RAEPA
```

Code Python : [src/hydrosig/bdd.py](../src/hydrosig/bdd.py), [raepa.py](../src/hydrosig/raepa.py), [dictionnaire.py](../src/hydrosig/dictionnaire.py).
