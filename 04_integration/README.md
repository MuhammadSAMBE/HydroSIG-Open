# 04_integration : intégration des données terrain

Intégration dans PostGIS des livrables reçus du terrain : relevés GNSS des regards (CSV), plans de récolement des travaux neufs (DXF) et ancien plan papier scanné à géoréférencer. Le traitement remplace ce qu'on ferait habituellement avec FME : lecture, contrôle de format, rapprochement avec le patrimoine, mise à jour, journal et rapport.

Code : [src/hydrosig/integration](../src/hydrosig/integration). Seuils : [parametres.yml](parametres.yml).

```
make integration
```

Les fichiers sont lus dans `sorties/terrain_recu/` (produits par `make donnees`). Résultats dans `sorties/integration/` :

- `rapport_integration.html` : rapport de la campagne ;
- `integration.gpkg` : relevés avec statut et motif, objets des récolements, pour vérification dans QGIS ;
- `plan_aep_bourg_1978_georef.tif` : plan scanné calé en Lambert 93 ;
- `bilan_integration.json` ;
- le journal dans `sorties/journaux/integrer_*.log`.

## Lots d'import

Chaque fichier est inscrit dans `terrain.lot_import` avec son empreinte SHA-256. Un fichier déjà intégré est ignoré, avec un avertissement : relancer la commande ne modifie pas la base. Le rechargement complet de la base par `make donnees` vide aussi les lots.

## Relevés GNSS

Un fichier par jour de levé, séparateur point-virgule, colonnes `matricule;code_objet;x;y;z;profondeur;precision_xy;precision_z;date_leve`. Une ligne illisible ou hors Lambert 93 est écartée avec son numéro de ligne ; le reste du fichier est intégré.

Le rapprochement se fait dans cet ordre :

1. rejet des points dont la précision annoncée dépasse 10 cm, qui ne garantiraient plus la classe A ;
2. rapprochement par le numéro du regard quand le topographe l'a noté, si le point est à moins de 15 m du regard en base ;
3. sinon, rapprochement avec le regard le plus proche à moins de 3 m, à condition que le deuxième soit au moins 1,5 fois plus loin ;
4. un regard ne garde qu'un point, le plus proche.

La règle d'ambiguïté vient du terrain : dans le bourg, les regards EU et EP d'un même carrefour sont à 2 m l'un de l'autre, et la base est connue au mètre près. Un point ambigu n'est pas intégré ; il est listé pour vérification. Les doublons de regards injectés dans la base ressortent ici, comme deux regards presque à la même distance.

Pour chaque point rapproché, les écarts avec la base (XY, cote tampon, cote radier) sont enregistrés dans `terrain.releve` avant mise à jour. Le regard prend ensuite la position et les cotes levées, la source LEVE_GNSS et l'incertitude du levé ; le trigger le passe en classe A. Les extrémités des canalisations suivent le déplacement du regard sans être recollées dessus, pour qu'un défaut d'accrochage existant reste visible aux contrôles. Une canalisation droite entre deux regards levés prend leur précision. Les fils d'eau des canalisations ne sont pas modifiés : un écart entre radier levé et fil d'eau sera relevé par les contrôles de l'étape 4.

## Récolements DXF

La charte de livraison attendue de l'entreprise :

| Élément | Contenu |
|---|---|
| Calques | `EU_REGARD`, `EU_CANALISATION`, `EU_BRANCHEMENT`, `EU_TEXTE`, et de même pour EP |
| Regards | bloc `REGARD` avec attributs NUMERO, TYPE, ZTN, ZRADIER |
| Canalisations | polyligne de l'amont vers l'aval, XDATA HYDROSIG : code, matériau, diamètre, fils d'eau amont et aval, regards amont et aval, année de pose |
| Branchements | polyligne du piquage vers la parcelle, XDATA : code, matériau, diamètre, parcelle, année |
| Cartouche | propriétés du dessin : entreprise, date de réception, système XY (EPSG:2154), système Z |

Un plan dont le système de coordonnées n'est pas le Lambert 93 est refusé en entier. Chaque entité lue est conservée dans `terrain.objet_recolement` avec son statut (INTEGRE, EXISTANT ou REJETE) et le motif éventuel.

Une canalisation est rejetée si une extrémité est à plus de 10 cm de son regard. Pour un regard déjà en base, l'incertitude de sa position s'ajoute à cette tolérance. L'extrémité est alors recollée sur le regard existant, dont la position fait référence, et le recollement est noté. Une polyligne dessinée à l'envers est retournée. Le branchement est rattaché à la canalisation la plus proche de son point de piquage, à moins d'un mètre.

## Plan scanné

Le plan est calé par une transformation affine estimée par moindres carrés sur les points de calage (vannes repérées sur le plan et en base). La transformation affine corrige la rotation du scan et une déformation différente en X et en Y du papier. Le calage est refusé au-delà de 1 m de RMS. Le résidu de chaque point figure au rapport pour repérer un point mal pointé.

Le GeoTIFF est rééchantillonné nord en haut, car une géotransformation tournée s'affiche mal dans de nombreux logiciels et sur le web.

## Résultats sur le jeu fictif

| Livrable | Résultat |
|---|---|
| Relevés (554 points) | 378 rapprochés par numéro, 165 par proximité, 9 non rapprochés (6 regards absents de la base, 3 ambiguïtés), 2 rejetés pour précision |
| Nœuds d'assainissement en classe A | 163 avant, 715 après |
| Canalisations précisées | 471 |
| Récolement EU | 3 regards, 3 canalisations, 10 branchements intégrés |
| Récolement EP | 6 regards, 6 canalisations intégrés |
| Plan scanné | RMS 0,225 m sur 8 points, rotation de 4° corrigée |

Les 543 regards rapprochés ont été comparés à la vérité terrain : tous sont à moins de 6 cm de leur position réelle, aucun rapprochement n'est faux. Un test le vérifie à chaque exécution.
