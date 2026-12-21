# 03_donnees : données ouvertes et réseau fictif

Ce dossier fournit le fond de plan réel de Saint-Grégoire (35278) et le jeu de données de la mission : un réseau d'eau potable et d'assainissement entièrement fictif, une base « existante » volontairement dégradée et les livrables terrain qu'un bureau d'études recevrait (relevés GNSS, récolements DXF, ancien plan scanné).

Le réseau, ses ouvrages, ses dates de pose et ses interventions sont inventés. Ils ne décrivent pas les réseaux réels de la commune. Seuls la voirie, le bâti, l'hydrographie, le cadastre et le relief proviennent de données publiques.

Code : [src/hydrosig/donnees](../src/hydrosig/donnees). Paramètres : [config/donnees.yml](config/donnees.yml).

## Commandes

```
make telecharger     # données ouvertes du secteur dans 03_donnees/brut (non versionné)
make figer-extrait   # recopie brut/ dans extrait_fige/ après contrôle
make donnees         # génère le réseau, les livrables terrain, charge la base PostGIS
```

`make tout` utilise l'extrait figé et ne dépend donc pas des services de l'IGN.

## Secteur d'étude

Emprise Lambert 93 [351250, 6793700, 352300, 6794950], soit 1,3 km². Elle couvre le centre-bourg et la zone d'activités du nord-ouest (parc d'activité de Brocéliande). Le choix permet d'avoir deux contextes différents :

- la zone d'activités, aux réseaux récents posés et récolés en classe A ;
- le bourg, aux réseaux anciens numérisés depuis des plans papier, en classe B ou C.

Le cœur ancien, dans un rayon de 180 m autour de l'église, est desservi en unitaire.

## Données ouvertes

| Couche | Source | Objets dans l'extrait |
|---|---|---|
| Voirie | BD TOPO, tronçons de route (WFS Géoplateforme) | 684 |
| Bâti | BD TOPO, bâtiments | 1 352 |
| Hydrographie | BD TOPO, tronçons hydrographiques | 19 |
| Parcelles | Cadastre Etalab, millésime du 1er septembre 2026 | 1 498 |
| Relief | RGE ALTI 1 m (WMS raster Géoplateforme, pyramide Lambert 93), NGF-IGN69 | grille de 1 150 × 1 350 pixels |

Le détail des services et des licences est dans [docs/sources.md](../docs/sources.md).

Replis prévus en cas d'indisponibilité :

- BD TOPO voirie et bâti indisponible : OpenStreetMap via l'API Overpass ;
- pyramide RGE ALTI en Lambert 93 indisponible : couche RGE ALTI `HIGHRES` du même service, stockée en coordonnées géographiques et rééchantillonnée par le serveur (mailles d'environ 3 × 5 m) ;
- tout service injoignable : l'option `--tolerant` laisse la chaîne continuer sur l'extrait figé.

Le téléchargement du 21/12/2026 n'a eu besoin d'aucun repli.

### Extrait figé

[extrait_fige/](extrait_fige) contient le secteur recoupé avec une marge de 50 m (3,5 Mo environ). Il est versionné pour que la génération, les tests et l'intégration continue donnent toujours le même résultat, même sans réseau. `manifeste.json` indique pour chaque couche la source, l'URL, la licence, la date et l'empreinte SHA-256 ; un test vérifie que les fichiers correspondent au manifeste.

## Génération du réseau

La génération suit trois temps.

1. Réseau vérité terrain, sans défaut.
2. Base existante : la vérité dégradée comme le serait un SIG patrimonial réel.
3. Livrables terrain, tirés de la vérité.

L'écart entre la base existante et la vérité sert ensuite à mesurer ce que les contrôles de l'étape 4 détectent. La graine fixe (35278) rend tout le jeu reproductible.

### Vérité terrain

Les canalisations suivent les routes à une chaussée de la BD TOPO. Les routes à deux chaussées sont écartées car il y en a peu dans le secteur et elles doubleraient les conduites. Le graphe de voirie compte 313 nœuds et 363 tronçons.

Assainissement gravitaire (EU, EP, unitaire) :

- chaque nœud du réseau s'écoule vers un exutoire par le chemin le plus court, en pénalisant les remontées de terrain ;
- exutoires EU : points bas en limite de secteur, où le collecteur se poursuit hors périmètre ;
- exutoires EP : rejets au cours d'eau le plus proche, et points bas en limite de secteur loin de tout ruisseau ;
- un regard est placé à chaque carrefour, à chaque changement de direction de plus de 20°, et au moins tous les 80 m ;
- le terrain naturel vient du RGE ALTI ;
- les fils d'eau sont calculés de l'amont vers l'aval avec 1,30 m de couverture minimale et une pente minimale de 0,5 % en EU, 0,4 % en EP et unitaire ;
- une chute est créée au-delà de 0,50 m de dénivelé, un poste de refoulement au-delà de 4,50 m de profondeur ;
- le diamètre augmente avec le nombre de regards ou le linéaire amont, et ne diminue jamais vers l'aval.

Eau potable : réseau maillé sur la voirie, vannes aux carrefours, vidanges en bout d'antenne, poteaux incendie au plus tous les 200 m.

Branchements : un par parcelle bâtie pour l'eau usée et l'eau potable, pour la moitié des parcelles en eau pluviale. Le compteur est posé en limite de parcelle.

Résultat :

| Réseau | Canalisations | Linéaire | Branchements |
|---|---|---|---|
| Eaux usées (EU) | 368 | 15,3 km | 572 |
| Unitaire | 35 | 1,5 km | 47 |
| Eaux pluviales (EP) | 350 | 13,1 km | 278 |
| Eau potable (AEP) | 327 | 20,5 km | 663 |

On obtient aussi 743 regards, 10 postes de refoulement, 4 déversoirs d'orage, 10 rejets EP, 176 vannes, 59 vidanges, 42 poteaux incendie et 663 compteurs. Les pentes vont de 0,4 % à 18 % (médiane 0,6 %), les profondeurs de regard de 1,30 m à 6,0 m.

Les matériaux et les années de pose dépendent de la zone : PVC, PP, PEHD, béton armé et fonte ductile posés après 1995 dans la zone d'activités ; grès, amiante-ciment, béton, fonte grise et premiers PVC dans le bourg, maçonnerie pour les plus vieux collecteurs unitaires. Le couple matériau-diamètre respecte le catalogue `ref.materiau_diametre` de la base, et un test vérifie que les deux restent identiques.

### Base existante

La précision dépend de l'origine de la donnée :

| Zone | Source | Incertitude XY | Incertitude Z |
|---|---|---|---|
| Zone d'activités | récolement | 5 à 30 cm | 3 à 10 cm |
| Bourg | numérisation de plans | 0,6 à 1,4 m, parfois 2 à 3 m | 30 à 60 cm |

Les positions sont bruitées en conséquence. Deux antennes récentes de la zone d'activités (une EU, une EP) sont retirées de la base : elles arrivent par les récolements DXF.

135 erreurs sont ensuite injectées et listées dans `erreurs_injectees.csv`, avec leur identifiant, l'objet touché et sa position :

| Type | Nombre | Effet |
|---|---|---|
| CONTRE_PENTE | 15 | fil d'eau aval plus haut que l'amont |
| SENS_INVERSE | 6 | canalisation saisie de l'aval vers l'amont |
| NOEUD_ORPHELIN | 10 | regard isolé, sans canalisation |
| DOUBLON_NOEUD | 8 | regard saisi deux fois |
| DOUBLON_CANALISATION | 8 | canalisation saisie deux fois |
| CANALISATION_NON_CONNECTEE | 10 | extrémité aval sans regard, à 1 à 4 m |
| ACCROCHAGE | 10 | extrémité à 2 à 8 cm de son regard |
| ATTRIBUT_MANQUANT | 30 | matériau, diamètre, année ou radier absent |
| DIAMETRE_INCOHERENT | 8 | diamètre hors catalogue du matériau |
| DIAMETRE_DECROISSANT | 8 | diamètre plus petit que la canalisation amont |
| DECALAGE_XY | 10 | regard déplacé de 2,5 à 6 m |
| Z_TN_ABERRANT | 8 | cote terrain relevée de 1 à 2,5 m |
| AUTO_INTERSECTION | 4 | conduite AEP qui se recoupe |

### Livrables terrain

Dans `sorties/terrain_recu/` :

- `releves_gnss_2026-11-16.csv` à `_18.csv` : campagne de levé des regards du bourg (554 points), précision centimétrique. Le code du regard n'est noté que dans 70 % des cas, comme sur un vrai carnet. Six points ne correspondent à aucun regard connu et deux ont une précision dégradée ;
- `recolement_eu_extension_za.dxf` et `recolement_ep_extension_za.dxf` : plans de récolement des deux antennes manquantes, avec calques par objet, blocs REGARD à attributs (numéro, type, cote terrain, cote radier), attributs métier en XDATA sur les polylignes et cartouche dans les propriétés du dessin (entreprise, date de réception, systèmes de coordonnées) ;
- `plan_aep_bourg_1978_scan.png` : plan fictif du réseau d'eau potable du bourg, scanné de travers, avec `plan_aep_bourg_1978_points_calage.csv` (8 vannes repérées en pixels et en Lambert 93) pour le géoréférencement.

## Sorties

Dans `sorties/donnees/` : `verite_terrain.gpkg`, `base_existante.gpkg`, `erreurs_injectees.csv`, `travaux_neufs.json` et `bilan_generation.json`. La base existante est chargée dans le schéma `reseau` de PostGIS ; les comptages sont vérifiés après chargement.

## Limites

- Le réseau ne tient pas compte des contraintes réelles d'urbanisme ni du réseau réel.
- Les tracés suivent l'axe des voies avec un décalage constant par réseau.
- Le dimensionnement est une règle simple fondée sur la surface desservie, pas un calcul hydraulique.
- Les zones de pose (zone d'activités, bourg, unitaire) sont des rectangles et un cercle fixés à la main.
