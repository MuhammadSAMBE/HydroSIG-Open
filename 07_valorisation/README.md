# 07_valorisation : valorisation des données

Cette étape transforme la base contrôlée en documents d'exploitation. Elle produit un atlas, des fiches, des profils en long, un DXF, une carte web et un tableau de bord. Elle part de l'état de la base après intégration des relevés (étape 3) et contrôle qualité (étape 4).

```bash
make valorisation              # ou : uv run hydrosig valoriser
uv run hydrosig valoriser --sans-atlas   # sans lancer QGIS
```

Le code est dans `src/hydrosig/valorisation/`. Les scripts exécutés par QGIS sont dans `src/hydrosig/pyqgis/`.

## Livrables

| Livrable | Fichier | Contenu |
|---|---|---|
| Atlas des réseaux | `sorties/valorisation/atlas_reseaux.pdf` | 20 planches A3 au 1/1000, tableau d'assemblage, légende, croisillons Lambert 93 tous les 50 m |
| Projet QGIS de l'atlas | `sorties/valorisation/atlas_reseaux.qgz` | Mise en page et atlas prêts à rééditer, chemins relatifs |
| Fiches ouvrages | `sorties/valorisation/fiches_ouvrages.pdf` | Sommaire et 24 fiches A4 : 10 postes de refoulement, 4 déversoirs d'orage, 10 exutoires |
| Profils en long | `sorties/valorisation/profils_en_long_{EU,UNI,EP}.pdf` | 7 collecteurs, 15 planches A3 |
| DXF normé | `sorties/valorisation/patrimoine_reseaux.dxf` | 8 995 entités sur 24 calques, blocs à attributs, données étendues |
| GeoPackage de diffusion | `sorties/valorisation/patrimoine.gpkg` | Réseau, anomalies à traiter, fond de plan et planches d'atlas (11 couches) |
| Carte web | `docs/carte/index.html` | MapLibre GL JS, fonds IGN, recherche par code, fiches au clic |
| Tableau de bord qualité | `docs/tableau-de-bord/index.html` | Précision, conformité ISO 19157, anomalies, âge et matériaux |

La carte web et le tableau de bord sont écrits dans `docs/`, le dossier publié par GitHub Pages. Ils ne portent aucune date d'exécution : deux exécutions sur les mêmes données donnent des fichiers identiques, ce qui permet de les versionner. Le reste va dans `sorties/`, ignoré par Git et reproductible.

## Charte graphique

Les couleurs suivent le code des réseaux enterrés de la norme NF P 98-332 : bleu pour l'eau potable, marron pour l'assainissement et le pluvial. Les trois réseaux d'assainissement partagent le marron. Le type de trait les distingue : continu pour les eaux usées, tiret-point pour l'unitaire, tirets pour les eaux pluviales. Un plan photocopié en noir et blanc reste ainsi lisible.

La charte est définie une seule fois (`charte.py`). Elle est reprise par l'atlas, les fiches, les profils, le DXF, la carte web et le projet QField (étape 6). L'épaisseur des canalisations dépend du diamètre sur tous les supports.

## Atlas (PyQGIS)

Le script `pyqgis/atlas.py` construit le projet QGIS à partir du GeoPackage de diffusion. Il crée une mise en page A3 paysage, l'atlas sur la couche des planches, puis exporte le PDF. La carte est au 1/1000 fixe : une planche couvre 280 m sur 277 m, avec 20 m de recouvrement entre planches voisines. La grille est centrée sur le réseau et ne garde que les planches qui portent des canalisations.

Le lanceur (`lanceur_qgis.py`) cherche un Python capable d'importer `qgis.core`, dans cet ordre :

1. la variable `HYDROSIG_QGIS_PYTHON` ;
2. QGIS pour macOS dans `/Applications` ;
3. le `python3` du système (paquets QGIS de Debian, Ubuntu ou Fedora) ;
4. à défaut, l'image Docker officielle `qgis/qgis:3.44`, version LTR.

Le repli Docker a été vérifié : il produit le même atlas de 20 planches. Il prend environ 3 minutes sur un Mac à puce Apple, où l'image amd64 est émulée, contre 13 secondes avec QGIS 3.42 installé. Les polices diffèrent légèrement (DejaVu dans le conteneur).

Le projet `.qgz` est enregistré avec des chemins relatifs. Ouvert dans QGIS, il permet de retoucher la mise en page et de relancer l'export depuis le panneau Atlas. Il ne contient aucun identifiant de connexion, puisqu'il lit le GeoPackage et non la base.

## Profils en long

Pour chaque point aval d'un réseau gravitaire, le collecteur retenu est le plus long cheminement qui y aboutit. Le point aval est un poste de refoulement, un exutoire ou un regard en limite de secteur. Le profil est dessiné à échelles exactes : 1/1000 en longueur, 1/100 en altitude, ou 1/200 si le dénivelé de la planche l'impose. La guitare donne, pour chaque regard et chaque tronçon : cotes du terrain et du radier, profondeur, distances partielles et cumulées, pente, matériau et diamètre.

Le terrain naturel est échantillonné tous les mètres dans le MNT RGE ALTI. Le profil montre ce que les contrôles ponctuels ne voient pas :

- tronçons en contre-pente, en rouge : 5 sur les 7 collecteurs, tous déjà signalés par HYD_CONTRE_PENTE ou HYD_SENS_INVERSE ;
- couverture inférieure à 0,80 m entre deux regards, en orange : 81 m sur les collecteurs EU, 136 m sur l'unitaire, 295 m sur les collecteurs EP. Le seuil est celui de TOPO_COUVERTURE (`05_controles/regles.yml`), qui ne le teste qu'aux regards.

Les faibles couvertures EP touchent surtout les gros diamètres (600 à 800 mm) posés à 1,30 m de profondeur. Le générateur fixe la profondeur au radier. La génératrice supérieure d'un DN 800 se trouve alors à 0,50 m du terrain.

| Réseau | Collecteurs | Linéaire profilé | Planches |
|---|---:|---:|---:|
| Eaux usées | 3 | 2 016 m | 8 |
| Unitaire | 1 | 340 m | 1 |
| Eaux pluviales | 3 | 1 795 m | 6 |

Le collecteur unitaire s'arrête sur UNI-C-0034, dont l'extrémité aval n'a pas de regard (anomalie bloquante TOPO_EXTREMITE_LIBRE). Le titre du profil le signale.

## Fiches ouvrages

Une page A4 par poste de refoulement, déversoir d'orage et exutoire. Chaque fiche comporte :

- un extrait de plan au 1/500 sur fond cadastral et BD TOPO ;
- la position en Lambert 93, les cotes, la classe de précision et la source ;
- les caractéristiques propres à l'ouvrage (pompes et débit nominal d'un poste, milieu récepteur d'un exutoire) ;
- les canalisations raccordées, avec leur sens. Une conduite de refoulement est notée « en charge », sans fil d'eau ni pente ;
- les anomalies à traiter sur l'ouvrage ou ses canalisations.

Six fiches portent au moins une anomalie. Un ouvrage hors classe A est signalé à relever.

## DXF normé

Le DXF suit la convention des récolements reçus à l'étape 3, pour qu'un bureau d'études retrouve les mêmes noms :

- calques `<réseau>_<objet>` (`EU_CANALISATION`, `AEP_OUVRAGE`, `EP_TEXTE`...), avec la couleur et le type de trait du réseau ;
- fond de plan sur les calques `FOND_PARCELLE`, `FOND_BATI`, `FOND_VOIRIE` et `FOND_HYDROGRAPHIE` ;
- regards et ouvrages en blocs à attributs (CODE, ZTN, ZRADIER), insérés à la cote du terrain naturel ;
- canalisations en polylignes étiquetées (matériau, diamètre, pente). Les données étendues HYDROSIG portent le code, le matériau, le DN, les fils d'eau, les nœuds et l'année de pose, dans l'ordre lu par l'intégration ;
- unités en mètres, systèmes RGF93 Lambert 93 et NGF-IGN69 déclarés dans les propriétés du dessin.

Le fichier est relu après écriture. L'audit ezdxf ne doit relever aucune erreur, sinon la commande échoue.

## Carte web

La carte utilise MapLibre GL JS 4.7.1, chargé depuis unpkg avec contrôle d'intégrité (SRI). Les fonds viennent de la Géoplateforme IGN en WMTS : Plan IGN, photographies aériennes et parcellaire cadastral. Les données (1,1 Mo) sont dans `donnees.js` et non dans des GeoJSON chargés par requête : la page s'ouvre aussi en double-cliquant sur le fichier. Les coordonnées sont arrondies à 10⁻⁶ degré, soit une dizaine de centimètres.

Fonctions : affichage par réseau, branchements, regards et ouvrages, coloration par réseau ou par classe de précision, anomalies par gravité, recherche d'un objet par son code, fiche attributaire au clic.

## Tableau de bord

Les indicateurs viennent de la base et des bilans JSON des étapes 3 et 4. Chaque graphique a sa vue en tableau. Les valeurs sont écrites à côté des barres ; l'infobulle les complète sans les remplacer.

| Indicateur | Valeur |
|---|---|
| Linéaire de canalisations | 50,6 km |
| Part du linéaire en classe A | 60 % (eaux usées 93 %, eau potable 23 %) |
| Éléments ISO 19157 conformes | 6 sur 7 : la cohérence conceptuelle (1,41 % pour un seuil de 1 %) rend le lot non livrable |
| Anomalies à traiter | 122, dont 10 bloquantes |

L'eau potable reste majoritairement en classe B. Ses 23 % en classe A viennent des plans de récolement d'origine : la campagne de relevés GNSS n'a porté que sur les regards d'assainissement (`04_integration/parametres.yml`).

## Limites

- L'atlas pèse environ 22 Mo. Le parcellaire et le bâti sont exportés en vectoriel pour rester nets à l'impression.
- La carte web dépend de deux services en ligne : unpkg pour la bibliothèque, la Géoplateforme IGN pour les fonds. Sans réseau, le réseau fictif s'affiche quand même sur fond blanc.
- La couverture des profils est calculée avec le diamètre nominal comme diamètre extérieur. L'épaisseur de paroi est ignorée, ce qui sous-estime un peu le défaut.
- Le choix des collecteurs (le plus long cheminement par point aval) ne remplace pas le choix d'un exploitant. La liste est fixée dans `chaine.py`.
