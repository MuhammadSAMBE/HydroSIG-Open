# 05_controles : contrôle qualité du patrimoine

Contrôles topologiques, attributaires, topographiques et hydrauliques de la base PostGIS, corrections automatiques des défauts sans ambiguïté, rapport qualité selon les éléments de l'ISO 19157 et couche d'anomalies pour QGIS.

Code : [src/hydrosig/controles](../src/hydrosig/controles). Règles et seuils : [regles.yml](regles.yml).

```
make controles                         # contrôle et corrections automatiques
uv run hydrosig controler --sans-correction   # signaler seulement
```

Résultats dans `sorties/controles/` :

- `rapport_controles.html` : synthèse, carte, qualité par élément ISO 19157, résultats par règle, taux de détection, liste des anomalies ;
- `anomalies.gpkg` : une anomalie par point, avec gravité, règle, message et statut. Le style QGIS est enregistré dans le GeoPackage (table `layer_styles`) : la couche s'ouvre déjà symbolisée par gravité. Le même style est fourni en `anomalies.qml` ;
- `carte_anomalies.png` et `bilan_controles.json`.

En base, `controle.v_anomalie` donne les anomalies avec leur règle, et `controle.correction` garde les valeurs avant et après chaque correction.

## Règles

Une règle est une requête SQL dans `regles.yml`, avec sa famille, sa gravité, l'élément de qualité qu'elle mesure et la requête qui compte les objets contrôlés. Ajouter une règle ne demande pas de toucher au code Python. Le nom des éléments de qualité suit le registre français du GT CNIG QuaDoGéo.

| Famille | Règle | Ce qui est contrôlé |
|---|---|---|
| Topologie | TOPO_EXTREMITE_LIBRE | canalisation sans regard amont ou aval |
| | TOPO_ACCROCHAGE | extrémité à plus de 1 cm de son nœud |
| | TOPO_NOEUD_ISOLE | regard relié à aucune canalisation |
| | TOPO_DOUBLON_NOEUD | deux regards d'un même réseau à moins de 10 cm |
| | TOPO_DOUBLON_CANALISATION | deux canalisations de même tracé (Hausdorff < 10 cm) |
| | TOPO_AUTO_INTERSECTION | tracé qui se recoupe |
| Attributs | ATT_MATERIAU_INCONNU, ATT_DIAMETRE_ABSENT, ATT_ANNEE_ABSENTE, ATT_RADIER_ABSENT | champs obligatoires vides |
| | ATT_COUPLE_MATERIAU_DN | diamètre absent du catalogue du matériau |
| Topographie | TOPO_ECART_LEVE_XY, TOPO_ECART_LEVE_Z | écart entre la base et le levé GNSS supérieur à l'incertitude déclarée |
| | TOPO_Z_MNT | cote tampon à plus de 0,80 m du RGE ALTI 1 m |
| | TOPO_COUVERTURE | moins de 0,80 m entre tampon et radier |
| Hydraulique | HYD_CONTRE_PENTE | fil d'eau aval plus haut que l'amont |
| | HYD_SENS_INVERSE | tronçon numérisé à contre-sens |
| | HYD_PENTE_FAIBLE | pente sous le minimum du réseau |
| | HYD_FE_SOUS_RADIER | fil d'eau sous le radier du regard |
| | HYD_DN_DECROISSANT | diamètre qui diminue vers l'aval |

Deux règles demandent un mot d'explication.

HYD_SENS_INVERSE distingue un tronçon saisi à l'envers d'une simple contre-pente. Retourner un tronçon inverse aussi ses fils d'eau : la pente devient négative. Mais la topologie trahit l'inversion : le faux nœud amont a déjà une autre sortie, et le faux nœud aval n'en a plus aucune. Une contre-pente sans ce motif relève de HYD_CONTRE_PENTE.

TOPO_Z_MNT compare la cote tampon au MNT chargé dans PostGIS (`ref.mnt`, dalles raster de 100 × 100 m, interpolation bilinéaire par `ST_Value`). Elle repère les cotes aberrantes sur les regards qui n'ont pas été levés.

## Corrections automatiques

Seuls les cas sans ambiguïté sont corrigés :

- extrémité à moins de 10 cm de son nœud : recollée sur le nœud ;
- canalisation en double : supprimée, ses branchements et interventions passent sur l'original ;
- regard en double qui ne porte aucune canalisation : supprimé.

Après correction, les règles sont relancées sans écriture pour compter ce qui reste réellement. Tout le reste est laissé au service : une contre-pente peut venir d'un fil d'eau faux ou d'un regard mal levé, et seul un passage sur le terrain ou un plan de récolement tranche.

## Qualité ISO 19157

Pour chaque élément de qualité, le taux d'erreur est le nombre d'objets en défaut rapporté au nombre d'objets contrôlés, cumulé sur les règles de l'élément. Il est comparé à un seuil de conformité fixé dans `regles.yml` (1 % pour la cohérence topologique, par exemple). Le rapport donne le taux avant et après correction automatique.

## Taux de détection

Le réseau étant fictif, les 135 erreurs injectées à l'étape 2 sont connues (`sorties/donnees/erreurs_injectees.csv`). L'évaluation rapproche chaque erreur des anomalies de la règle censée la trouver.

| Mesure | Résultat |
|---|---|
| Erreurs injectées | 135 |
| Détectées par les contrôles | 131 (97 %) |
| Déjà corrigées par le levé GNSS | 4 (radiers manquants sur des regards levés) |
| Manquées | 0 |
| Anomalies signalées | 144 |
| Anomalies rattachées à une erreur injectée | 143 |
| Corrections automatiques | 22 (10 accrochages, 8 canalisations et 4 regards en double) |

Sur les 144 anomalies, 131 visent directement l'objet erroné avec la règle prévue. Onze autres sont des conséquences d'une erreur injectée :

- sept diamètres décroissants en aval d'un diamètre hors catalogue ;
- quatre regards orphelins, saisis avec une cote tampon fictive, qui ressortent aussi au contrôle MNT.

Restent deux anomalies réelles que le générateur n'avait pas prévues :

- une pente de 0,476 % pour un minimum de 0,5 %. L'imprécision du tracé numérisé allonge le tronçon et fait passer sa pente sous le seuil. Elle tombe sur un tronçon qui porte une autre erreur et compte donc comme rattachée ;
- un regard dont l'écart au levé (2,78 m) dépasse de 6 cm l'incertitude déclarée en base (2,72 m). Le défaut est réel : il vient de la queue de la loi de bruit du générateur.

Quatre doublons de regard sont signalés comme regards isolés plutôt que comme doublons. Leur original a été levé et déplacé à sa vraie position ; le doublon, resté à l'ancienne, n'a plus de voisin. Le résultat attendu est le même : un objet à supprimer.

Un test vérifie aussi qu'aucune règle ne se déclenche sur le réseau vérité, sans erreur.

Lors d'un nouveau passage sur une base déjà corrigée, les objets corrigés aux passages précédents sont comptés comme déjà corrigés.
