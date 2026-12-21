# Cahier des charges techniques (fictif)

Mission de géoréférencement, de contrôle qualité et de mise à jour du SIG des réseaux d'eau potable et d'assainissement. Secteur du centre-bourg et de la zone d'activités nord-ouest de Saint-Grégoire (35).

> Document fictif, rédigé pour le projet HydroSIG Open. Le maître d'ouvrage, la consultation et le réseau décrits n'existent pas. Seuls le territoire et la réglementation citée sont réels.

Dans ce document, « le maître d'ouvrage » désigne la collectivité fictive compétente en eau potable et en assainissement. « Le titulaire » désigne le bureau d'études retenu.

## 1. Objet

Le maître d'ouvrage veut disposer d'une cartographie de ses réseaux d'eau potable et d'assainissement :

- localisée en classe A partout où un levé le permet ;
- contrôlée selon des règles écrites et mesurables ;
- livrée au géostandard RAEPA ;
- exploitable par ses agents au bureau et sur le terrain.

Le titulaire intègre les relevés topographiques, les plans de récolement et un ancien plan papier dans la base existante. Il contrôle et corrige la base, puis produit les documents d'exploitation.

## 2. Contexte réglementaire

L'arrêté du 15 février 2012 modifié définit trois classes de précision cartographique. En classe A, l'incertitude maximale de localisation est de 40 cm pour un ouvrage rigide et de 50 cm pour un ouvrage flexible. La classe B va jusqu'à 1,5 m. Au-delà, ou sans donnée de localisation, l'ouvrage est en classe C.

Les réseaux d'eau potable et d'assainissement sont des ouvrages non sensibles au sens de la réforme anti-endommagement (DT-DICT). Leur exploitant doit pouvoir répondre en classe A depuis le 1er janvier 2026 dans les unités urbaines, et sur tout le territoire au 1er janvier 2032. Saint-Grégoire appartient à l'unité urbaine de Rennes : l'échéance de 2026 s'y applique déjà.

Toute canalisation posée depuis le 1er juillet 2012 doit être récolée en classe A. Les récolements de la zone d'activités, plus anciens, ont été livrés en classe A à titre contractuel.

Les sources et leurs limites sont citées dans [docs/sources.md](../docs/sources.md).

## 3. Périmètre

| Élément | Valeur |
|---|---|
| Emprise | Rectangle Lambert 93 [351250, 6793700, 352300, 6794950], 1,3 km² |
| Réseaux | Eau potable (AEP), eaux usées (EU), unitaire (UNI), eaux pluviales (EP) |
| Linéaire estimé | Environ 50 km de canalisations et 1 500 branchements |
| Systèmes de référence | RGF93 Lambert 93 (EPSG:2154), altitudes NGF-IGN69 |

Le secteur réunit deux contextes. La zone d'activités a des réseaux récents, posés et récolés en classe A. Le bourg a des réseaux anciens, numérisés depuis des plans papier, en classe B ou C. Le cœur ancien est desservi en unitaire.

## 4. Données remises par le maître d'ouvrage

| Donnée | Format | Observations |
|---|---|---|
| Base patrimoniale existante | Dump PostgreSQL/PostGIS | Saisies hétérogènes, qualité inconnue |
| Récolements des extensions EU et EP de la zone d'activités | DXF, un fichier par réseau | Charte de livraison en annexe A |
| Plan du réseau d'eau potable du bourg (1978) | Image scannée | Non géoréférencé, papier déformé |
| Fond de plan | Données ouvertes IGN et cadastre Etalab | À télécharger par le titulaire |

Le titulaire signale sous huit jours toute donnée manquante ou illisible.

## 5. Prestations

Chaque exigence porte un identifiant repris dans la [matrice de traçabilité](note_de_cadrage.md#7-traçabilité-des-exigences).

### 5.1 Préparation et collecte

- **EX-01.** Le titulaire analyse la base existante avant toute intervention. Il remet un état initial : volumes, classes de précision, attributs manquants.
- **EX-02.** Le titulaire prépare un projet QGIS de terrain utilisable hors connexion sur tablette, avec QField. Le patrimoine y est en lecture seule. Les saisies passent par des formulaires à listes de valeurs.
- **EX-03.** Les regards d'assainissement du secteur sont levés au GNSS. L'incertitude annoncée du point ne dépasse pas 10 cm en planimétrie et en altimétrie. Le levé donne la cote du tampon et la profondeur au radier.

### 5.2 Intégration

- **EX-04.** Chaque fichier reçu est tracé : nom, empreinte, date, nombre d'objets lus, intégrés et rejetés. Un fichier déjà intégré n'est pas intégré une seconde fois.
- **EX-05.** Un point levé n'est rattaché à un regard que sans ambiguïté. Un point ambigu ou isolé est listé, il n'est pas intégré.
- **EX-06.** Les récolements DXF sont intégrés sans ressaisie. Une canalisation dont une extrémité est à plus de 10 cm de son regard est rejetée. Un plan hors Lambert 93 est refusé.
- **EX-07.** Le plan de 1978 est géoréférencé sur au moins 4 points de calage. L'erreur moyenne quadratique (RMS) ne dépasse pas 1 m. Le résidu de chaque point est communiqué.

### 5.3 Contrôle qualité

- **EX-08.** Les contrôles portent sur la topologie, les attributs, la topographie et la cohérence hydraulique. Chaque règle a un code, une gravité et un seuil écrit. Elle est rattachée à un élément de qualité de la norme ISO 19157.
- **EX-09.** Les seuils minimaux sont les suivants :

| Contrôle | Seuil |
|---|---|
| Accrochage d'une canalisation à son regard | 1 cm |
| Écart entre cote du terrain levée et MNT RGE ALTI | 0,80 m |
| Couverture minimale au-dessus de la génératrice | 0,80 m |
| Pente minimale | 0,5 % en EU, 0,4 % en UNI et EP |
| Fil d'eau d'une canalisation sous le radier de son regard | 10 cm |

- **EX-10.** Les corrections sans ambiguïté sont automatiques et tracées : extrémité recollée à moins de 10 cm, doublon supprimé. Toute autre anomalie est remise au maître d'ouvrage avec sa position et un message lisible.
- **EX-11.** Les anomalies sont vérifiées sur le terrain quand c'est possible. Une anomalie déclarée sans objet est justifiée par écrit.

### 5.4 Livrables

- **EX-12.** Export au géostandard RAEPA v1.1, en GeoPackage et en Shapefile, conforme aux listes de valeurs du standard.
- **EX-13.** Atlas des réseaux au 1/1000, en planches A3 avec tableau d'assemblage et légende.
- **EX-14.** Fiches des ouvrages singuliers : postes de refoulement, déversoirs d'orage, exutoires.
- **EX-15.** Profils en long des principaux collecteurs gravitaires EU et EP.
- **EX-16.** Plan DXF : un calque par réseau et par type d'objet, couleurs de la norme NF P 98-332, blocs à attributs.
- **EX-17.** Rapport qualité structuré selon la norme ISO 19157, avec un taux de non-conformité par élément de qualité.
- **EX-18.** Carte web consultable sans logiciel SIG, avec recherche d'un objet par son code.

## 6. Réception

La réception porte sur les livrables et sur le rapport qualité. Le maître d'ouvrage la prononce quand :

- aucune anomalie bloquante ne reste sans réponse ;
- le taux de non-conformité de chaque élément de qualité est sous le seuil ci-dessous, ou l'écart est expliqué dans le rapport.

| Élément de qualité (ISO 19157) | Taux maximal |
|---|---|
| Cohérence logique : cohérence topologique | 1 % |
| Cohérence logique : cohérence au domaine de valeurs | 1 % |
| Cohérence logique : cohérence conceptuelle | 1 % |
| Exhaustivité : excédent | 0,5 % |
| Exhaustivité : omission | 2 % |
| Précision de position : précision absolue | 2 % |
| Précision thématique : attributs quantitatifs | 1 % |

## 7. Outils

Les traitements sont reproductibles et documentés. Le maître d'ouvrage doit pouvoir les relancer sans licence logicielle. Le titulaire utilise des logiciels libres : PostgreSQL/PostGIS, QGIS, QField, Python.

## Annexe A. Charte de livraison des récolements DXF

| Élément | Exigence |
|---|---|
| Système | Lambert 93 en XY, NGF-IGN69 en Z, déclarés dans les propriétés du dessin |
| Calques | `<RESEAU>_REGARD`, `<RESEAU>_CANALISATION`, `<RESEAU>_BRANCHEMENT`, `<RESEAU>_TEXTE` |
| Regards | Bloc `REGARD` avec les attributs NUMERO, TYPE, ZTN, ZRADIER |
| Canalisations | Polyligne dessinée de l'amont vers l'aval, données étendues : code, matériau, diamètre, fils d'eau, regards amont et aval, année de pose |
| Branchements | Polyligne du piquage vers la parcelle, données étendues : code, matériau, diamètre, parcelle, année |
| Cartouche | Entreprise, date de réception, classe de précision |
