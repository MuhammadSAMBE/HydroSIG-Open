# Sources

Références consultées pour le projet. Les dates sont celles de la consultation.

## Réglementation et standards

- **Géostandard RAEPA v1.1**, COVADIS, version du 19 janvier 2017. Structure des huit tables, noms des champs et listes de valeurs `VAL_RAEPA_*`.
  https://cnig.gouv.fr/IMG/pdf/covadis_standard_raepa_v1-1_cle2a51c9.pdf (consulté le 21/12/2026). Une version 1.2 est en préparation à la commission des standards du CNIG (compte rendu du 5 décembre 2024) ; elle n'était pas publiée à la date de consultation.
- **Arrêté du 15 février 2012** modifié, pris en application du chapitre IV du titre V du livre V du code de l'environnement, article 1er : classes de précision cartographique. Classe A : incertitude maximale de localisation inférieure ou égale à 40 cm pour un ouvrage rigide, 50 cm pour un ouvrage flexible. Classe B : supérieure à la classe A et inférieure ou égale à 1,5 m. Classe C : supérieure à 1,5 m ou absence de données de localisation.
  https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000037714947 (consulté le 21/12/2026).
- **Échéances de cartographie en classe A des réseaux non sensibles** (eau potable, assainissement) : 1er janvier 2026 dans les unités urbaines, 1er janvier 2032 sur le reste du territoire ; classe A exigée pour les ouvrages posés depuis le 1er juillet 2012. Sources secondaires concordantes : Revue EIN, https://www.revue-ein.com/article/detecter-georeferencer-les-reseaux-enterres ; Ouest Formation Conseil TP, https://ofctp.com/01-01-2026-les-exploitants-de-reseaux-non-sensibles-doivent-repondre-en-classe-a/ (consultés le 21/12/2026). Le texte officiel (article R. 554-23 du code de l'environnement) n'a pas pu être lu : Légifrance refuse les accès automatisés. Ces dates ne servent qu'au contexte du cahier des charges fictif.
- **Unité urbaine de Saint-Grégoire** : unité urbaine de Rennes, d'après la fiche BANATIC de la commune (ministère de l'Intérieur), https://www.banatic.interieur.gouv.fr/commune/35278-Saint-Gr%C3%A9goire (consulté le 21/12/2026).
- **NF P 98-332** (AFNOR, février 2005), règles de distance entre les réseaux enterrés, tableau 3 : code couleur des réseaux. Bleu pour l'eau potable, marron pour l'assainissement et le pluvial. Norme payante, non consultée en texte intégral. Le tableau est repris d'un document de marquage-piquetage qui le cite : https://www.dictservices.fr/wp-content/uploads/2021/02/marquage-piquetage.pdf (consulté le 21/12/2026). Fiche de la norme : https://www.boutique.afnor.org/en-gb/standard/nf-p98332/roadways-and-ancillaries-rules-for-distance-between-buried-utilities-networ/fa122303/665. Les teintes exactes (codes RVB) et les types de trait de la charte sont des choix du projet : la norme fixe des couleurs de marquage, pas une sémiologie cartographique.
- **ISO 19157:2013**, qualité des données géographiques (norme payante, non consultée en texte intégral ; l'AFNOR la signale comme remplacée par une édition plus récente). Les contrôles sont classés selon ses éléments de qualité, avec les noms français du registre du GT CNIG QuaDoGéo : exhaustivité (excédent, omission), cohérence logique (conceptuelle, au domaine de valeurs, topologique), précision de position, précision thématique.
  Registre français des mesures de qualité, projet du GT CNIG QuaDoGéo : https://cnig.gouv.fr/IMG/pdf/190910_gt_cnig_quadogeo_190918_projet_de_registre_francais_md_qualite_donnees_geographiques_reluml.pdf (consulté le 21/12/2026).

## Données ouvertes

- **BD TOPO** (IGN), service WFS de la Géoplateforme : `https://data.geopf.fr/wfs/ows`, couches `BDTOPO_V3:commune`, `BDTOPO_V3:troncon_de_route`, `BDTOPO_V3:batiment`, `BDTOPO_V3:troncon_hydrographique`. Licence Ouverte Etalab 2.0.
- **RGE ALTI 1 m** (IGN), service WMS raster de la Géoplateforme : `https://data.geopf.fr/wms-r/wms`, couche `RGEALTI-MNT_PYR-ZIP_FXX_LAMB93_WMS`, format `image/x-bil;bits=32`. Altitudes NGF-IGN69. Licence Ouverte Etalab 2.0.
  D'après le GetCapabilities du service (consulté le 21/12/2026), cette couche est stockée en Lambert 93 et rend la grille de 1 m telle quelle. La couche `ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES`, plus connue, est stockée en coordonnées géographiques (IGNF:WGS84G) : interrogée en Lambert 93 au pas de 1 m, elle renvoie des mailles d'environ 3 × 5 m rééchantillonnées au plus proche voisin, soit des marches de près d'un mètre dans le terrain. Elle ne sert que de repli. La couche `ELEVATION.ELEVATIONGRIDCOVERAGE` est la BD ALTI au pas de 25 m ; elle n'est pas utilisée.
- **Cadastre Etalab** (DGFiP, Etalab) : `https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/35/35278/`, millésime du 1er septembre 2026 (téléchargé le 21/12/2026). Licence Ouverte Etalab 2.0.
- **OpenStreetMap** (repli pour la voirie et le bâti) : API Overpass. Licence ODbL. Non utilisé lors du téléchargement du 21/12/2026.

Les données BD TOPO et RGE ALTI de l'extrait figé ont été téléchargées le 21/12/2026. Les empreintes SHA-256 sont dans `03_donnees/extrait_fige/manifeste.json`.

## Services de fonds de plan

- **Plan IGN, photographies aériennes et parcellaire express** (IGN), service WMTS de la Géoplateforme : `https://data.geopf.fr/wmts`, couches `GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2` (png), `ORTHOIMAGERY.ORTHOPHOTOS` (jpeg) et `CADASTRALPARCELS.PARCELLAIRE_EXPRESS` (style « PCI vecteur »), grille `PM`. Réponses vérifiées aux niveaux 18 et 19 sur le secteur le 21/12/2026. Licence Ouverte Etalab 2.0. Utilisés par la carte web et, en ligne seulement, par le projet QField.

## Logiciels et bibliothèques

- PostgreSQL 17 et PostGIS 3.5 (image Docker `imresamu/postgis:17-3.5`), QGIS 3.42 (poste de développement) et 3.44 LTR (image Docker `qgis/qgis:3.44`), QField.
- Python 3.12 : GeoPandas, Shapely, pyogrio (GDAL/OGR), rasterio, ezdxf, NetworkX, psycopg, pandas, Matplotlib, Jinja2, PyYAML. Versions exactes dans `uv.lock`.
- MapLibre GL JS 4.7.1 (licence BSD-3-Clause), chargé depuis unpkg avec contrôle d'intégrité (SRI).
- Propriétés de couche lues par QField (`QFieldSync/attachment_naming`, dictionnaire JSON champ vers expression ; `QFieldSync/is_geometry_editing_locked`, `is_feature_addition_locked`, `is_feature_deletion_locked`, booléens, avec leur expression vide ; ancienne clé `QFieldSync/is_geometry_locked` d'avant QFieldSync 4.15) : noms et types relevés dans `libqfieldsync/layer.py`, https://github.com/opengisch/libqfieldsync (branche master, consultée le 21/12/2026).
