# Dictionnaire de données

Fichier généré par `make dictionnaire` à partir des commentaires SQL. Ne pas le modifier à la main.

Les colonnes « Obl. » signalent les champs obligatoires (NOT NULL) et « Réf. » la table référencée par une clé étrangère.

## Schéma `reseau`

Patrimoine des réseaux : nœuds, regards, ouvrages, canalisations, branchements, interventions

### reseau.branchement (table)

Branchement particulier, de la canalisation principale à la limite de parcelle

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_branchement | bigint | oui |  |  |
| code | text | oui |  | Identifiant métier (ex. AEP-B-00102) |
| type_reseau | text | oui | ref.type_reseau | Réseau du branchement |
| id_canalisation | bigint | oui | reseau.canalisation | Canalisation principale sur laquelle le branchement est piqué |
| id_parcelle | text |  |  | Identifiant cadastral de la parcelle desservie (14 caractères, cadastre Etalab) |
| materiau | text | oui | ref.materiau | Matériau |
| diametre_mm | integer |  | ref.diametre | Diamètre nominal (mm) |
| longueur_m | numeric(7,2) |  |  | Longueur 2D calculée par trigger (m) |
| presence_boite | boolean |  |  | Boîte de branchement en limite de propriété (assainissement) |
| profondeur_boite_m | numeric(4,2) |  |  | Profondeur du fil d'eau de la boîte (m) |
| annee_pose | smallint |  |  | Année de pose |
| etat | text | oui | ref.etat | État apparent |
| en_service | boolean | oui |  | Faux si le branchement est abandonné |
| incertitude_xy_m | numeric(5,2) |  |  | Incertitude maximale de localisation planimétrique (m) |
| classe_precision_xy | text | oui | ref.classe_precision | Classe A, B ou C, déduite par trigger |
| source | text | oui | ref.source_donnee | Origine de la géolocalisation |
| date_creation | timestamp with time zone | oui |  | Horodatage de création |
| date_maj | timestamp with time zone | oui |  | Horodatage de dernière modification (trigger) |
| geom | geometry(LineString,2154) | oui |  | Tracé du branchement, du piquage vers la parcelle |

### reseau.canalisation (table)

Tronçon de canalisation entre deux nœuds, numérisé de l'amont vers l'aval

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_canalisation | bigint | oui |  |  |
| code | text | oui |  | Identifiant métier stable, repris dans RAEPA (ex. EU-C-00031) |
| type_reseau | text | oui | ref.type_reseau | AEP, EU, EP ou UNI |
| fonction | text | oui | ref.fonction_canalisation | Collecte, transport ou distribution |
| mode_circulation | text | oui | ref.mode_circulation | Gravitaire, refoulement ou sous pression |
| id_noeud_amont | bigint |  | reseau.noeud | Nœud de début (amont pour un écoulement gravitaire) |
| id_noeud_aval | bigint |  | reseau.noeud | Nœud de fin (aval pour un écoulement gravitaire) |
| materiau | text | oui | ref.materiau | Matériau des tuyaux |
| diametre_mm | integer |  | ref.diametre | Diamètre nominal (mm) |
| fe_amont | numeric(7,3) |  |  | Fil d'eau à l'extrémité amont (m, NGF-IGN69) |
| fe_aval | numeric(7,3) |  |  | Fil d'eau à l'extrémité aval (m, NGF-IGN69) |
| profondeur_moy_m | numeric(5,2) |  |  | Profondeur moyenne de la génératrice supérieure (m), pour l'AEP |
| longueur_m | numeric(8,2) |  |  | Longueur 2D calculée par trigger (m) |
| pente_pct | numeric(7,3) |  |  | Pente calculée par trigger : (fe_amont - fe_aval) / longueur (%) |
| annee_pose | smallint |  |  | Année de pose |
| qualite_annee | text | oui | ref.qualite_annee | Fiabilité de l'année de pose |
| etat | text | oui | ref.etat | État apparent |
| en_service | boolean | oui |  | Faux si la canalisation est abandonnée |
| incertitude_xy_m | numeric(5,2) |  |  | Incertitude maximale de localisation planimétrique (m) |
| incertitude_z_m | numeric(5,2) |  |  | Incertitude maximale de localisation altimétrique (m) |
| classe_precision_xy | text | oui | ref.classe_precision | Classe A, B ou C, déduite par trigger (seuil selon la rigidité du matériau) |
| classe_precision_z | text | oui | ref.classe_precision | Classe A, B ou C, déduite par trigger |
| source | text | oui | ref.source_donnee | Origine de la géolocalisation |
| date_leve | date |  |  | Date du levé ou de la géolocalisation |
| commentaire | text |  |  | Remarque libre |
| date_creation | timestamp with time zone | oui |  | Horodatage de création |
| date_maj | timestamp with time zone | oui |  | Horodatage de dernière modification (trigger) |
| geom | geometry(LineString,2154) | oui |  | Axe de la canalisation, Lambert 93 |

### reseau.intervention (table)

Intervention datée sur un élément du réseau (un seul support par intervention)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_intervention | bigint | oui |  |  |
| code | text | oui |  | Identifiant métier |
| type_intervention | text | oui | ref.type_intervention | Pose, réparation, curage, ITV, levé, renouvellement |
| date_intervention | date | oui |  | Date de l'intervention |
| entreprise | text |  |  | Entreprise intervenante |
| description | text |  |  | Compte rendu |
| defaillance | text |  | ref.defaillance | Défaillance réparée (réparations uniquement) |
| id_canalisation | bigint |  | reseau.canalisation | Support : canalisation |
| id_noeud | bigint |  | reseau.noeud | Support : regard ou ouvrage |
| id_branchement | bigint |  | reseau.branchement | Support : branchement |
| date_creation | timestamp with time zone | oui |  | Horodatage de création |
| date_maj | timestamp with time zone | oui |  | Horodatage de dernière modification (trigger) |
| geom | geometry(Point,2154) |  |  | Lieu précis de l'intervention |

### reseau.noeud (table)

Nœud du réseau : regard ou ouvrage (généralisation)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_noeud | bigint | oui |  |  |
| code | text | oui |  | Identifiant métier stable, repris dans RAEPA (ex. EU-R-00012) |
| nature | text | oui |  | REGARD ou OUVRAGE : indique la table de spécialisation |
| type_reseau | text | oui | ref.type_reseau | AEP, EU, EP ou UNI |
| z_tn | numeric(7,3) |  |  | Altitude du terrain naturel ou du tampon (m, NGF-IGN69) |
| z_radier | numeric(7,3) |  |  | Altitude du radier ou du fil d'eau (m, NGF-IGN69) |
| profondeur | numeric(6,3) |  |  | Profondeur calculée z_tn - z_radier (m) |
| incertitude_xy_m | numeric(5,2) |  |  | Incertitude maximale de localisation planimétrique (m) |
| incertitude_z_m | numeric(5,2) |  |  | Incertitude maximale de localisation altimétrique (m) |
| classe_precision_xy | text | oui | ref.classe_precision | Classe A, B ou C, déduite de l'incertitude par trigger |
| classe_precision_z | text | oui | ref.classe_precision | Classe A, B ou C, déduite de l'incertitude par trigger |
| source | text | oui | ref.source_donnee | Origine de la géolocalisation |
| date_leve | date |  |  | Date du levé ou de la géolocalisation |
| annee_pose | smallint |  |  | Année de pose ou de mise en service |
| qualite_annee | text | oui | ref.qualite_annee | Fiabilité de l'année de pose |
| etat | text | oui | ref.etat | État apparent |
| commentaire | text |  |  | Remarque libre |
| date_creation | timestamp with time zone | oui |  | Horodatage de création de l'enregistrement |
| date_maj | timestamp with time zone | oui |  | Horodatage de dernière modification (trigger) |
| geom | geometry(Point,2154) | oui |  | Position du nœud (centre du tampon), Lambert 93 |

### reseau.ouvrage (table)

Ouvrage ou appareillage ponctuel (spécialisation de nœud)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_noeud | bigint | oui | reseau.noeud | Identifiant du nœud généralisé |
| type_ouvrage | text | oui | ref.type_ouvrage | Poste de refoulement, déversoir, vanne, poteau incendie, compteur, ... |
| nom | text |  |  | Nom d'usage (postes, déversoirs) |
| diametre_mm | integer |  | ref.diametre | Diamètre nominal (vannes, poteaux incendie) |
| id_branchement | bigint |  | reseau.branchement | Branchement desservi (compteurs) |
| nb_pompes | smallint |  |  | Nombre de pompes (postes de refoulement) |
| debit_nominal_m3h | numeric(7,1) |  |  | Débit nominal (postes de refoulement, m3/h) |
| milieu_recepteur | text |  |  | Cours d'eau récepteur (déversoirs, exutoires) |

### reseau.regard (table)

Regard d'assainissement (spécialisation de nœud)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_noeud | bigint | oui | reseau.noeud | Identifiant du nœud généralisé |
| type_regard | text | oui | ref.type_regard | Visite, chute ou borgne |
| forme | text | oui |  | Forme de la cheminée |
| dimension_mm | integer |  |  | Diamètre ou côté intérieur de la cheminée (mm) |
| presence_echelons | boolean |  |  | Présence d'échelons |

### reseau.v_canalisation (vue)

Canalisations avec codes des nœuds extrémités et profondeurs de fil d'eau

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_canalisation | bigint |  |  |  |
| code | text |  |  |  |
| type_reseau | text |  |  |  |
| fonction | text |  |  |  |
| mode_circulation | text |  |  |  |
| materiau | text |  |  |  |
| libelle_materiau | text |  |  |  |
| diametre_mm | integer |  |  |  |
| code_amont | text |  |  |  |
| code_aval | text |  |  |  |
| fe_amont | numeric(7,3) |  |  |  |
| fe_aval | numeric(7,3) |  |  |  |
| longueur_m | numeric(8,2) |  |  |  |
| pente_pct | numeric(7,3) |  |  |  |
| profondeur_amont_m | numeric |  |  |  |
| profondeur_aval_m | numeric |  |  |  |
| annee_pose | smallint |  |  |  |
| etat | text |  |  |  |
| en_service | boolean |  |  |  |
| classe_precision_xy | text |  |  |  |
| classe_precision_z | text |  |  |  |
| source | text |  |  |  |
| date_leve | date |  |  |  |
| date_maj | timestamp with time zone |  |  |  |
| geom | geometry(LineString,2154) |  |  |  |

### reseau.v_ouvrage (vue)

Ouvrages et appareillages avec leur libellé de type

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_noeud | bigint |  |  |  |
| code | text |  |  |  |
| type_reseau | text |  |  |  |
| type_ouvrage | text |  |  |  |
| libelle_type | text |  |  |  |
| nom | text |  |  |  |
| diametre_mm | integer |  |  |  |
| id_branchement | bigint |  |  |  |
| nb_pompes | smallint |  |  |  |
| debit_nominal_m3h | numeric(7,1) |  |  |  |
| milieu_recepteur | text |  |  |  |
| z_tn | numeric(7,3) |  |  |  |
| z_radier | numeric(7,3) |  |  |  |
| profondeur | numeric(6,3) |  |  |  |
| incertitude_xy_m | numeric(5,2) |  |  |  |
| classe_precision_xy | text |  |  |  |
| source | text |  |  |  |
| date_leve | date |  |  |  |
| annee_pose | smallint |  |  |  |
| etat | text |  |  |  |
| date_maj | timestamp with time zone |  |  |  |
| geom | geometry(Point,2154) |  |  |  |

### reseau.v_regard (vue)

Regards avec leurs attributs de nœud et le nombre de canalisations raccordées

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_noeud | bigint |  |  |  |
| code | text |  |  |  |
| type_reseau | text |  |  |  |
| type_regard | text |  |  |  |
| forme | text |  |  |  |
| dimension_mm | integer |  |  |  |
| presence_echelons | boolean |  |  |  |
| z_tn | numeric(7,3) |  |  |  |
| z_radier | numeric(7,3) |  |  |  |
| profondeur | numeric(6,3) |  |  |  |
| incertitude_xy_m | numeric(5,2) |  |  |  |
| classe_precision_xy | text |  |  |  |
| classe_precision_z | text |  |  |  |
| source | text |  |  |  |
| date_leve | date |  |  |  |
| annee_pose | smallint |  |  |  |
| etat | text |  |  |  |
| commentaire | text |  |  |  |
| date_maj | timestamp with time zone |  |  |  |
| nb_entrees | bigint |  |  |  |
| nb_sorties | bigint |  |  |  |
| geom | geometry(Point,2154) |  |  |  |

### reseau.v_synthese_lineaire (vue)

Linéaire par réseau et par matériau

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| type_reseau | text |  |  |  |
| materiau | text |  |  |  |
| libelle_materiau | text |  |  |  |
| nb_troncons | bigint |  |  |  |
| longueur_km | numeric |  |  |  |

### reseau.v_synthese_precision (vue)

Part du linéaire de chaque réseau par classe de précision (objectif : classe A)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| type_reseau | text |  |  |  |
| classe_precision_xy | text |  |  |  |
| longueur_km | numeric |  |  |  |
| part_pct | numeric |  |  |  |

## Schéma `terrain`

Données brutes reçues du terrain : relevés topographiques, plans de récolement, plans scannés

### terrain.lot_import (table)

Fichier reçu et intégré ; l'empreinte empêche d'intégrer deux fois le même fichier

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_lot | bigint | oui |  |  |
| type_fichier | text | oui |  | CSV (relevés), DXF (récolement), RASTER (plan scanné) ou GPKG (saisies QField) |
| nom_fichier | text | oui |  | Nom du fichier reçu |
| empreinte_sha256 | text | oui |  | Empreinte SHA-256 du contenu |
| date_import | timestamp with time zone | oui |  | Date d'intégration |
| nb_lus | integer | oui |  | Objets lus |
| nb_integres | integer | oui |  | Objets intégrés |
| nb_rejetes | integer | oui |  | Objets rejetés |

### terrain.objet_recolement (table)

Entité lue dans un plan de récolement DXF

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_objet | bigint | oui |  |  |
| id_lot | bigint | oui | terrain.lot_import | Lot d'import d'origine |
| calque | text | oui |  | Calque DXF |
| type_entite | text | oui |  | Type d'entité DXF (INSERT, LWPOLYLINE, ...) |
| attributs | jsonb | oui |  | Attributs de bloc (ATTRIB) et données étendues |
| code_objet | text |  |  | Code de l'objet du patrimoine créé ou rapproché |
| statut | text | oui |  | LU, INTEGRE (objet créé), EXISTANT (objet déjà en base) ou REJETE |
| motif | text |  |  | Motif du rejet ou écart constaté avec la base |
| geom | geometry(Geometry,2154) | oui |  | Géométrie, Lambert 93 |

### terrain.plan_scanne (table)

Plan papier scanné et géoréférencé par points de calage

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_plan | bigint | oui |  |  |
| id_lot | bigint | oui | terrain.lot_import | Lot d'import d'origine |
| nb_points_calage | smallint | oui |  | Nombre de points de calage utilisés |
| transformation | text | oui |  | Transformation appliquée (affine, polynomiale) |
| rms_m | numeric(6,3) | oui |  | Erreur moyenne quadratique des résidus de calage (m) |
| fichier_geotiff | text | oui |  | Chemin du GeoTIFF produit |
| emprise | geometry(Polygon,2154) |  |  | Emprise géoréférencée du plan |

### terrain.releve (table)

Point levé sur le terrain (tampon de regard, ouvrage), avant appariement

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_releve | bigint | oui |  |  |
| id_lot | bigint | oui | terrain.lot_import | Lot d'import d'origine |
| matricule | text | oui |  | Numéro du point dans le carnet du topographe |
| code_objet | text |  |  | Code de l'objet levé, quand le topographe l'a renseigné |
| x | numeric(10,3) | oui |  | X Lambert 93 (m) |
| y | numeric(11,3) | oui |  | Y Lambert 93 (m) |
| z | numeric(7,3) |  |  | Altitude du tampon (m, NGF-IGN69) |
| profondeur_m | numeric(5,2) |  |  | Profondeur mesurée du radier sous le tampon (m) |
| precision_xy_m | numeric(5,3) |  |  | Précision planimétrique annoncée par l'appareil (m) |
| precision_z_m | numeric(5,3) |  |  | Précision altimétrique annoncée (m) |
| date_leve | date |  |  | Date du levé |
| id_noeud | bigint |  | reseau.noeud | Nœud du patrimoine apparié |
| distance_appariement_m | numeric(7,3) |  |  | Distance entre le point levé et le nœud apparié (m) |
| methode_appariement | text |  |  | CODE (numéro de regard noté) ou PROXIMITE (regard le plus proche sans ambiguïté) |
| ecart_xy_m | numeric(7,3) |  |  | Écart planimétrique entre la position en base avant intégration et le levé (m) |
| ecart_z_tn_m | numeric(7,3) |  |  | Cote tampon levée moins cote terrain en base avant intégration (m) |
| ecart_radier_m | numeric(7,3) |  |  | Cote radier levée moins cote radier en base avant intégration (m) |
| incertitude_xy_avant_m | numeric(5,2) |  |  | Incertitude XY déclarée en base avant intégration (m) |
| incertitude_z_avant_m | numeric(5,2) |  |  | Incertitude Z déclarée en base avant intégration (m) |
| statut | text | oui |  | APPARIE, NON_APPARIE ou REJETE |
| motif | text |  |  | Motif du rejet ou du non-appariement |
| geom | geometry(Point,2154) | oui |  | Position levée, Lambert 93 |

## Schéma `controle`

Règles de contrôle qualité, exécutions et anomalies détectées

### controle.anomalie (table)

Anomalie détectée, localisée par un point pour la couche QGIS

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_anomalie | bigint | oui |  |  |
| id_execution | bigint | oui | controle.execution | Passage qui a détecté l'anomalie |
| code_regle | text | oui | controle.regle | Règle en défaut |
| table_objet | text | oui |  | Table de l'objet concerné |
| id_objet | bigint |  |  | Identifiant technique de l'objet |
| code_objet | text |  |  | Code métier de l'objet |
| code_lie | text |  |  | Objet de référence : original d'un doublon, nœud concerné, point levé |
| message | text | oui |  | Description lisible de l'anomalie |
| valeur | numeric |  |  | Valeur mesurée (écart, pente, distance) |
| statut | text | oui | ref.statut_anomalie | Suivi du traitement |
| date_detection | timestamp with time zone | oui |  | Horodatage de détection |
| verification_terrain | text |  |  | Constat de l'agent sur place (projet QField) : CONFIRMEE, INFIRMEE ou NON_VERIFIABLE |
| commentaire_terrain | text |  |  | Justification de l'agent, obligatoire si l'anomalie est infirmée |
| date_verification | timestamp with time zone |  |  | Date de la vérification sur le terrain |
| geom | geometry(Point,2154) |  |  | Localisation de l'anomalie |

### controle.correction (table)

Trace des corrections automatiques (valeurs avant et après)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_correction | bigint | oui |  |  |
| id_anomalie | bigint | oui | controle.anomalie | Anomalie corrigée |
| action | text | oui |  | Action réalisée |
| avant | jsonb |  |  | Valeurs avant correction |
| apres | jsonb |  |  | Valeurs après correction |
| date_correction | timestamp with time zone | oui |  | Horodatage |

### controle.execution (table)

Passage de la chaîne de contrôle

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_execution | bigint | oui |  |  |
| date_debut | timestamp with time zone | oui |  | Début du passage |
| date_fin | timestamp with time zone |  |  | Fin du passage |
| version | text | oui |  | Version du logiciel |
| parametres | jsonb | oui |  | Seuils utilisés |

### controle.regle (table)

Catalogue des règles de contrôle (chargé depuis 05_controles/regles.yml)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  | Code de la règle (ex. TOPO_001) |
| famille | text | oui |  | Topologie, attributs, topographie ou hydraulique |
| libelle | text | oui |  | Intitulé court |
| gravite | text | oui | ref.gravite | Gravité des anomalies produites |
| element_iso19157 | text | oui |  | Élément de qualité ISO 19157 mesuré |
| correction_auto | boolean | oui |  | Vrai si une correction automatique est prévue |
| description | text |  |  | Description de la règle et de son seuil |

### controle.v_anomalie (vue)

Anomalies avec le libellé, la famille et la gravité de leur règle (couche QGIS)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_anomalie | bigint |  |  |  |
| id_execution | bigint |  |  |  |
| code_regle | text |  |  |  |
| famille | text |  |  |  |
| libelle | text |  |  |  |
| gravite | text |  |  |  |
| element_iso19157 | text |  |  |  |
| table_objet | text |  |  |  |
| id_objet | bigint |  |  |  |
| code_objet | text |  |  |  |
| code_lie | text |  |  |  |
| message | text |  |  |  |
| valeur | numeric |  |  |  |
| statut | text |  |  |  |
| date_detection | timestamp with time zone |  |  |  |
| verification_terrain | text |  |  |  |
| commentaire_terrain | text |  |  |  |
| date_verification | timestamp with time zone |  |  |  |
| geom | geometry(Point,2154) |  |  |  |

## Schéma `ref`

Nomenclatures (domaines de valeurs) partagées par tous les schémas

### ref.classe_precision (table)

Classes de précision cartographique (arrêté du 15 février 2012 modifié, article 1er)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| seuil_rigide_m | numeric(4,2) |  |  | Incertitude maximale de localisation pour un ouvrage rigide |
| seuil_flexible_m | numeric(4,2) |  |  | Incertitude maximale de localisation pour un ouvrage flexible |
| code_raepa | text | oui |  |  |

### ref.defaillance (table)

Type de défaillance réparée (liste RAEPA <Défaillance>)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| code_raepa | text | oui |  |  |

### ref.diametre (table)

Diamètres nominaux admis (DN, en millimètres)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| valeur_mm | integer | oui |  |  |

### ref.etat (table)

État apparent d'un équipement

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |

### ref.fonction_canalisation (table)

Fonction de la canalisation dans le réseau (listes RAEPA FONCCANAEP et FONCCANASS)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| famille | text | oui |  |  |
| code_raepa | text | oui |  |  |

### ref.gravite (table)

Gravité d'une anomalie de contrôle qualité

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| rang | smallint | oui |  |  |

### ref.materiau (table)

Matériau des tuyaux (liste RAEPA <Matériau>)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| rigide | boolean | oui |  | Ouvrage rigide (seuil de classe A à 40 cm) ou flexible (50 cm), arrêté du 15 février 2012 |
| code_raepa | text | oui |  | Code de la liste RAEPA VAL_RAEPA_MATERIAU |

### ref.materiau_diametre (table)

Couples matériau et diamètre cohérents, utilisés par le contrôle attributaire (non bloquant en saisie)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| materiau | text | oui | ref.materiau |  |
| diametre_mm | integer | oui | ref.diametre |  |

### ref.mnt (table)

MNT RGE ALTI 1 m du secteur (NGF-IGN69), en dalles de 100 x 100 pixels, pour comparer les cotes terrain

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_dalle | integer | oui |  | Identifiant de la dalle |
| rast | raster | oui |  | Dalle raster, Lambert 93 |

### ref.mode_circulation (table)

Mode de circulation de l'eau (liste RAEPA <Mode Circulation>)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| code_raepa | text | oui |  |  |

### ref.qualite_annee (table)

Fiabilité de l'année de pose (liste RAEPA <Qualité Année>)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| code_raepa | text | oui |  |  |

### ref.source_donnee (table)

Origine de la géolocalisation ou des attributs

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |

### ref.statut_anomalie (table)

Suivi du traitement d'une anomalie

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |

### ref.type_intervention (table)

Type d'intervention sur le patrimoine

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |

### ref.type_ouvrage (table)

Types d'ouvrages et d'appareillages ponctuels

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| famille | text | oui |  |  |
| table_raepa | text | oui |  | Table RAEPA de destination (OUVRASS, APPARAEP, ...) |
| code_raepa | text | oui |  |  |

### ref.type_regard (table)

Type de regard d'assainissement

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |

### ref.type_reseau (table)

Type de réseau : eau potable, eaux usées, eaux pluviales, unitaire

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code | text | oui |  |  |
| libelle | text | oui |  |  |
| famille | text | oui |  | AEP (adduction d'eau potable) ou ASS (assainissement collectif) |
| code_raepa_typreseau | text |  |  | Code RAEPA TYPRESEAU (assainissement uniquement) |
| code_raepa_categorie | text | oui |  | Code RAEPA CONTCANAEP ou CONTCANASS |

## Schéma `raepa`

Vues d'export au géostandard RAEPA v1.1 (COVADIS, 2017)

### raepa.parametre (table)

Valeurs fixes de l'export (maître d'ouvrage, exploitant, auteur)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| cle | text | oui |  | Nom du paramètre |
| valeur | text | oui |  | Valeur |

### raepa.val_raepa (table)

Listes de valeurs RAEPA (tables VAL_RAEPA_*), recopiées du standard v1.1

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| liste | text | oui |  | Nom de la liste sans le préfixe VAL_RAEPA_ |
| code | text | oui |  | Code |
| libelle | text | oui |  | Libellé |

### raepa.raepa_apparaep_p (vue)

RAEPA_APPARAEP_P : vannes, vidanges, poteaux incendie et compteurs

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idappareil | text |  |  |  |
| x | numeric |  |  |  |
| y | numeric |  |  |  |
| mouvrage | text |  |  |  |
| gexploit | text |  |  |  |
| fnappaep | text |  |  |  |
| anfinpose | text |  |  |  |
| diametre | integer |  |  |  |
| idcanamont | text |  |  |  |
| idcanaval | text |  |  |  |
| idcanppale | text |  |  |  |
| idouvrage | text |  |  |  |
| z | numeric(7,3) |  |  |  |
| andebpose | text |  |  |  |
| qualglocxy | text |  |  |  |
| qualglocz | text |  |  |  |
| datemaj | date |  |  |  |
| sourmaj | text |  |  |  |
| qualannee | text |  |  |  |
| dategeoloc | date |  |  |  |
| sourgeoloc | text |  |  |  |
| sourattrib | text |  |  |  |
| geom | geometry(Point,2154) |  |  |  |

### raepa.raepa_apparass_p (vue)

RAEPA_APPARASS_P : vide (pas d'appareillage d'assainissement modélisé)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idappareil | text |  |  |  |
| x | numeric |  |  |  |
| y | numeric |  |  |  |
| mouvrage | text |  |  |  |
| gexploit | text |  |  |  |
| typreseau | text |  |  |  |
| fnappass | text |  |  |  |
| anfinpose | text |  |  |  |
| diametre | integer |  |  |  |
| idcanamont | text |  |  |  |
| idcanaval | text |  |  |  |
| idcanppale | text |  |  |  |
| idouvrage | text |  |  |  |
| z | numeric |  |  |  |
| andebpose | text |  |  |  |
| qualglocxy | text |  |  |  |
| qualglocz | text |  |  |  |
| datemaj | date |  |  |  |
| sourmaj | text |  |  |  |
| qualannee | text |  |  |  |
| dategeoloc | date |  |  |  |
| sourgeoloc | text |  |  |  |
| sourattrib | text |  |  |  |
| geom | geometry(Point,2154) |  |  |  |

### raepa.raepa_canalaep_l (vue)

RAEPA_CANALAEP_L : canalisations et branchements d'eau potable

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idcana | text |  |  |  |
| mouvrage | text |  |  |  |
| gexploit | text |  |  |  |
| enservice | text |  |  |  |
| branchemnt | text |  |  |  |
| materiau | text |  |  |  |
| diametre | integer |  |  |  |
| anfinpose | text |  |  |  |
| modecirc | text |  |  |  |
| contcanaep | text |  |  |  |
| fonccanaep | text |  |  |  |
| idnini | text |  |  |  |
| idnterm | text |  |  |  |
| idcanppale | text |  |  |  |
| profgen | numeric |  |  |  |
| andebpose | text |  |  |  |
| longcana | integer |  |  |  |
| nbranche | integer |  |  |  |
| qualglocxy | text |  |  |  |
| qualglocz | text |  |  |  |
| datemaj | date |  |  |  |
| sourmaj | text |  |  |  |
| qualannee | text |  |  |  |
| dategeoloc | date |  |  |  |
| sourgeoloc | text |  |  |  |
| sourattrib | text |  |  |  |
| geom | geometry(LineString,2154) |  |  |  |

### raepa.raepa_canalass_l (vue)

RAEPA_CANALASS_L : canalisations et branchements d'assainissement

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idcana | text |  |  |  |
| mouvrage | text |  |  |  |
| gexploit | text |  |  |  |
| enservice | text |  |  |  |
| branchemnt | text |  |  |  |
| typreseau | text |  |  |  |
| materiau | text |  |  |  |
| diametre | integer |  |  |  |
| anfinpose | text |  |  |  |
| modecirc | text |  |  |  |
| contcanass | text |  |  |  |
| fonccanass | text |  |  |  |
| idnini | text |  |  |  |
| idnterm | text |  |  |  |
| idcanppale | text |  |  |  |
| zamont | numeric |  |  |  |
| zaval | numeric |  |  |  |
| sensecoul | text |  |  |  |
| andebpose | text |  |  |  |
| longcana | integer |  |  |  |
| nbranche | integer |  |  |  |
| qualglocxy | text |  |  |  |
| qualglocz | text |  |  |  |
| datemaj | date |  |  |  |
| sourmaj | text |  |  |  |
| qualannee | text |  |  |  |
| dategeoloc | date |  |  |  |
| sourgeoloc | text |  |  |  |
| sourattrib | text |  |  |  |
| geom | geometry(LineString,2154) |  |  |  |

### raepa.raepa_ouvraep_p (vue)

RAEPA_OUVRAEP_P : vide (pas d'ouvrage AEP dans le périmètre)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idouvrage | text |  |  |  |
| x | numeric |  |  |  |
| y | numeric |  |  |  |
| mouvrage | text |  |  |  |
| gexploit | text |  |  |  |
| fnouvaep | text |  |  |  |
| anfinpose | text |  |  |  |
| idcanamont | text |  |  |  |
| idcanaval | text |  |  |  |
| idcanppale | text |  |  |  |
| z | numeric |  |  |  |
| andebpose | text |  |  |  |
| qualglocxy | text |  |  |  |
| qualglocz | text |  |  |  |
| datemaj | date |  |  |  |
| sourmaj | text |  |  |  |
| qualannee | text |  |  |  |
| dategeoloc | date |  |  |  |
| sourgeoloc | text |  |  |  |
| sourattrib | text |  |  |  |
| geom | geometry(Point,2154) |  |  |  |

### raepa.raepa_ouvrass_p (vue)

RAEPA_OUVRASS_P : regards, postes, déversoirs et rejets

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idouvrage | text |  |  |  |
| x | numeric |  |  |  |
| y | numeric |  |  |  |
| mouvrage | text |  |  |  |
| gexploit | text |  |  |  |
| typreseau | text |  |  |  |
| fnouvass | text |  |  |  |
| anfinpose | text |  |  |  |
| idcanamont | text |  |  |  |
| idcanaval | text |  |  |  |
| idcanppale | text |  |  |  |
| z | numeric(7,3) |  |  |  |
| andebpose | text |  |  |  |
| qualglocxy | text |  |  |  |
| qualglocz | text |  |  |  |
| datemaj | date |  |  |  |
| sourmaj | text |  |  |  |
| qualannee | text |  |  |  |
| dategeoloc | date |  |  |  |
| sourgeoloc | text |  |  |  |
| sourattrib | text |  |  |  |
| geom | geometry(Point,2154) |  |  |  |

### raepa.raepa_reparaep_p (vue)

RAEPA_REPARAEP_P : réparations sur le réseau d'eau potable

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idrepar | text |  |  |  |
| x | numeric |  |  |  |
| y | numeric |  |  |  |
| supprepare | text |  |  |  |
| defreparee | text |  |  |  |
| idsuprepar | text |  |  |  |
| daterepar | date |  |  |  |
| mouvrage | text |  |  |  |
| geom | geometry |  |  |  |

### raepa.raepa_reparass_p (vue)

RAEPA_REPARASS_P : réparations sur le réseau d'assainissement

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idrepar | text |  |  |  |
| x | numeric |  |  |  |
| y | numeric |  |  |  |
| supprepare | text |  |  |  |
| defreparee | text |  |  |  |
| idsuprepar | text |  |  |  |
| daterepar | date |  |  |  |
| mouvrage | text |  |  |  |
| geom | geometry |  |  |  |

### raepa.v_reparation (vue)

Réparations avec support et famille de réseau (vue de travail)

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| idrepar | text |  |  |  |
| geom | geometry |  |  |  |
| supprepare | text |  |  |  |
| defreparee | text |  |  |  |
| idsuprepar | text |  |  |  |
| daterepar | date |  |  |  |
| famille | text |  |  |  |

## Schéma `audit`

Historique des modifications du patrimoine (trigger d'audit)

### audit.journal (table)

Une ligne par objet inséré, modifié ou supprimé dans le schéma reseau

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| id_journal | bigint | oui |  | Identifiant de l'entrée |
| horodatage | timestamp with time zone | oui |  | Heure de la modification (clock_timestamp : l'ordre réel, même dans une longue transaction) |
| utilisateur | text | oui |  | Rôle PostgreSQL connecté |
| application | text |  |  | Programme à l'origine de la modification (application_name, « hydrosig <commande> » pour la chaîne) |
| table_objet | text | oui |  | Table modifiée |
| operation | text | oui |  | INSERT, UPDATE ou DELETE |
| id_objet | bigint | oui |  | Identifiant technique de l'objet |
| code_objet | text |  |  | Code métier de l'objet, quand il existe |
| avant | jsonb |  |  | Valeurs avant : la ligne entière (DELETE) ou les seules colonnes modifiées (UPDATE) |
| apres | jsonb |  |  | Valeurs après : la ligne entière (INSERT) ou les seules colonnes modifiées (UPDATE) |

### audit.v_historique (vue)

Historique lisible : objet, date, opération, colonnes touchées, valeurs avant et après

| Champ | Type | Obl. | Réf. | Description |
|---|---|---|---|---|
| code_objet | text |  |  |  |
| horodatage | timestamp with time zone |  |  |  |
| operation | text |  |  |  |
| table_objet | text |  |  |  |
| application | text |  |  |  |
| utilisateur | text |  |  |  |
| colonnes | text[] |  |  |  |
| avant | jsonb |  |  |  |
| apres | jsonb |  |  |  |

## Domaines de valeurs

- **ref.classe_precision** : `A` Classe A, `B` Classe B, `C` Classe C (au-delà de 1,50 m ou inconnue)
- **ref.defaillance** : `CASSE_LONG` Casse longitudinale, `CASSE_NETTE` Casse nette, `DEBOITEMENT` Déboîtement, `FISSURE` Fissure, `INC` Indéterminée, `JOINT` Joint défectueux, `PERCEMENT` Percement
- **ref.etat** : `BON` Bon état, `DEGRADE` Dégradé, `INC` Inconnu, `MOYEN` État moyen
- **ref.fonction_canalisation** : `COLLECTE` Collecte, `DISTRIBUTION` Distribution, `TRANSPORT_AEP` Transport, `TRANSPORT_ASS` Transport
- **ref.gravite** : `BLOQUANTE` Bloquante : livraison impossible en l'état, `MAJEURE` Majeure : à corriger avant livraison, `MINEURE` Mineure : à signaler
- **ref.materiau** : `AC` Amiante-ciment, `ACIER` Acier, `BA` Béton armé, `BET` Béton non armé, `FD` Fonte ductile, `FG` Fonte grise, `GRES` Grès, `INC` Indéterminé, `MAC` Maçonné, `PEHD` PEHD lisse, `PLOMB` Plomb, `PP` Polypropylène annelé, `PVC` PVC U lisse, `PVC_ANC` PVC ancien (avant 1980)
- **ref.mode_circulation** : `GRAVITAIRE` Gravitaire, `INC` Indéterminé, `PRESSION` Sous pression (distribution), `REFOULEMENT` Refoulement
- **ref.qualite_annee** : `CERTAINE` Constatée pendant les travaux, `DEDUITE` Déduite du matériau ou de l'état, `INC` Indéterminée, `MEMOIRE` Souvenir, `PROJET` Reprise d'un plan de projet, `RECOLEMENT` Reprise d'un plan de récolement
- **ref.source_donnee** : `DEDUIT` Valeur déduite ou calculée, `INC` Inconnue, `LEVE_GNSS` Levé GNSS (RTK), `LEVE_TACHEO` Levé au tachéomètre, `NUMERISATION` Numérisation d'un plan existant, `PLAN_SCANNE` Plan papier scanné et géoréférencé, `RECOLEMENT` Plan de récolement
- **ref.statut_anomalie** : `ACCEPTEE` Acceptée (justifiée sur le terrain), `A_TRAITER` À traiter, `CORRIGEE` Corrigée manuellement, `CORRIGEE_AUTO` Corrigée automatiquement
- **ref.type_intervention** : `CURAGE` Curage, `ITV` Inspection télévisée, `LEVE_TOPO` Levé topographique, `POSE` Pose ou création, `RENOUVELLEMENT` Renouvellement, `REPARATION` Réparation, `VISITE` Visite de regard
- **ref.type_ouvrage** : `COMPTEUR` Compteur, `DEVERSOIR_ORAGE` Déversoir d'orage, `EXUTOIRE` Rejet au milieu naturel, `POSTE_REFOULEMENT` Poste de refoulement, `POTEAU_INCENDIE` Poteau incendie, `VANNE` Vanne, `VIDANGE` Vidange
- **ref.type_regard** : `BORGNE` Regard borgne, `CHUTE` Regard de chute, `VISITE` Regard de visite
- **ref.type_reseau** : `AEP` Adduction d'eau potable, `EP` Eaux pluviales, `EU` Eaux usées, `UNI` Unitaire
- **ref.diametre** (mm) : 15, 20, 25, 32, 40, 50, 60, 63, 75, 80, 90, 100, 110, 125, 150, 160, 200, 250, 300, 315, 400, 500, 600, 800, 1000, 1200
