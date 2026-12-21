# 06_terrain : projet QField et retour du terrain

Cette étape prépare la tournée de terrain et intègre ce que l'agent rapporte. Le projet QGIS est construit par un script PyQGIS : aucun réglage n'est fait à la main dans QGIS. L'agent part avec le patrimoine en lecture seule et les anomalies du contrôle qualité à vérifier. Il revient avec des visites de regards, des anomalies qualifiées et des objets non répertoriés.

```bash
make terrain                                        # ou : uv run hydrosig projet-terrain
make importer-terrain SAISIES=chemin/saisies.gpkg   # ou : uv run hydrosig importer-terrain chemin/saisies.gpkg
```

Le code est dans `src/hydrosig/qfield/` (préparation, schéma des saisies, import) et `src/hydrosig/pyqgis/projet_qfield.py` (construction du projet par QGIS). Le lanceur PyQGIS est celui de l'étape 5 : QGIS installé sur le poste, sinon l'image Docker `qgis/qgis:3.44`.

## Livrables

| Fichier | Contenu |
|---|---|
| `sorties/terrain_qfield/hydrosig_terrain.qgz` | Projet QGIS pour QField, chemins relatifs |
| `sorties/terrain_qfield/patrimoine.gpkg` | Copie du GeoPackage de diffusion (étape 5), en lecture seule |
| `sorties/terrain_qfield/saisies.gpkg` | Les trois couches de saisie, dont 122 anomalies à vérifier |
| `sorties/terrain_qfield/DCIM/` | Dossier des photos prises sur le terrain |
| `sorties/terrain_qfield.zip` | Le dossier complet, 0,9 Mo, à copier sur la tablette |
| `sorties/bilan_terrain_qfield.json` | Bilan de construction relu dans QGIS |

Le projet compte 14 couches, toutes valides à la relecture : 3 couches de saisie, 9 couches de référence verrouillées et 2 fonds IGN en ligne masqués par défaut.

## Préparer la tournée

`make terrain` copie le GeoPackage de l'étape 5 et crée `saisies.gpkg`. La couche des anomalies à vérifier reprend les anomalies au statut A_TRAITER de la dernière exécution des contrôles : 10 bloquantes, 106 majeures et 6 mineures. Les listes d'état et de réseau sont lues dans les nomenclatures de la base (`ref.etat`, `ref.type_reseau`). Le formulaire et la base parlent ainsi le même vocabulaire.

Le dossier est autonome. QField l'ouvre hors connexion : le réseau, les parcelles, le bâti et la voirie sont dans le GeoPackage. Les fonds IGN (plan et photographies aériennes) passent par le flux WMTS de la Géoplateforme et ne s'affichent qu'avec une connexion.

Pour l'emporter, copier `terrain_qfield.zip` sur la tablette, le décompresser, puis ouvrir `hydrosig_terrain.qgz` dans QField. QFieldSync n'est pas nécessaire : le projet est déjà prêt.

## Formulaires

| | |
|---|---|
| ![Carte du projet autour du regard EU-R-0028 : canalisations, regards étiquetés, anomalie à vérifier](../docs/captures/qfield_carte.png) | ![Onglet Constat du formulaire de visite, rempli](../docs/captures/qfield_formulaire_visite.png) |
| Carte du projet autour d'un regard, avec une anomalie à vérifier | Onglet Constat d'une visite. Les coches signalent les contraintes satisfaites |

Rendus faits par le Python de QGIS 3.42 sur le projet généré.


Chaque formulaire est en onglets, la seule présentation que QField affiche en onglets. Les champs obligatoires et les contraintes sont vérifiés par QField avant l'enregistrement.

### Anomalies à vérifier

Les 122 points sont colorés par gravité. Une anomalie vérifiée passe en gris : l'agent voit ce qui reste à faire. La couche est verrouillée en déplacement, en ajout et en suppression (`QFieldSync/is_geometry_editing_locked` et suivantes) : l'agent qualifie une anomalie, il ne la déplace pas et n'en crée pas.

| Onglet | Champs |
|---|---|
| Anomalie | Identifiant, contrôle, libellé, gravité, objet, constat du contrôle (lecture seule) |
| Vérification | Vérification sur place (confirmée, infirmée, non vérifiable), justification, date, agent, photo |

Une anomalie infirmée doit être justifiée : la contrainte est bloquante. La date de vérification se remplit dès que l'agent choisit une réponse.

### Visites de regards

| Onglet | Champs |
|---|---|
| Regard | Regard visité, date, agent |
| Constat | État, tampon, encrassement, arrivée d'eaux claires parasites, profondeur mesurée au radier |
| Photo et remarques | Photo, commentaire |

Le code du regard est proposé d'office : c'est le regard le plus proche du point saisi, dans un rayon de 30 m. La liste ne montre que les regards de ce rayon. L'accrochage sur les regards et les ouvrages (12 pixels) fait tomber le point sur le tampon. La profondeur mesurée doit être comprise entre 0,30 m et 15 m.

### Objets non répertoriés

| Onglet | Champs |
|---|---|
| Objet | Type d'objet, réseau, date, agent, précision GNSS horizontale |
| Photo et remarques | Photo, commentaire |

La précision est reprise du récepteur (`@position_horizontal_accuracy`). Au-delà de 0,40 m, QField avertit que le point n'atteint pas la classe A, sans bloquer la saisie : un objet signalé avec une position approchée vaut mieux qu'un objet oublié.

Les photos sont rangées dans `DCIM/` avec un nom horodaté (`QFieldSync/attachment_naming`), en chemin relatif.

## Intégrer le retour

`make importer-terrain SAISIES=...` lit le `saisies.gpkg` rapporté et l'intègre comme un lot d'import de type GPKG. Le fichier est repéré par son empreinte SHA-256 : rapporté deux fois, il n'est intégré qu'une fois.

| Saisie | Traitement en base |
|---|---|
| Visite de regard | Intervention VISITE sur le regard, état du regard mis à jour. Un écart de plus de 10 cm entre la profondeur mesurée et la profondeur en base est signalé |
| Anomalie infirmée et justifiée | Statut ACCEPTEE, avec la justification et la date dans `controle.anomalie`. Les contrôles suivants la reprennent comme acceptée et ne la comptent plus comme non-conformité |
| Anomalie confirmée ou non vérifiable | Statut inchangé (A_TRAITER), constat de l'agent enregistré |
| Objet non répertorié | Listé dans le journal, sans entrer en base |

Un objet non répertorié n'entre pas en base. Sa position vient d'une tablette, souvent sans GNSS de précision, et il n'a pas de cote. Il est listé pour un levé ou un récolement, seuls à fournir des données de classe A.

Sont rejetés, avec un message dans le journal : un regard inconnu en base, un état hors nomenclature, une visite déjà enregistrée pour le même regard à la même minute, une anomalie infirmée sans justification, une anomalie absente ou déjà traitée. Le dernier cas survient si les contrôles ont été relancés entre la préparation et le retour : l'anomalie est reconnue par son identifiant, son contrôle et son objet.

Journal de `tests/test_terrain.py`, sur un retour simulé (3 visites dont une sur un regard inexistant, 3 anomalies qualifiées dont une infirmée sans justification, 1 objet nouveau) :

```text
Saisies intégrées : visites 2, vérifications 2 dont anomalies acceptées 1, objets à relever 1, rejets 2
Rejet : EU-R-9999 : regard inconnu en base
Rejet : anomalie 7 : infirmée sans justification
Écart de profondeur : EU-R-0028 : 1,59 m mesurés pour 1,34 m en base
Objet à relever : AVALOIR EP en 351700.00 6794200.00 (Grille sous voirie)
```

## Modèle de données

L'étape ajoute à la base :

- trois colonnes à `controle.anomalie` : `verification_terrain`, `commentaire_terrain`, `date_verification`, avec une contrainte qui impose la justification d'une anomalie infirmée ;
- le type d'intervention VISITE dans `ref.type_intervention` ;
- le type de fichier GPKG dans `integration.lot_import`.

La vue `controle.v_anomalie` expose les trois nouvelles colonnes. Le dictionnaire de données (`02_bdd/dictionnaire_donnees.md`) est régénéré.

## Vérifications

`tests/test_terrain.py` vérifie le schéma de `saisies.gpkg`, puis simule un retour de tablette dans la base de test : visites, vérifications, objet nouveau, rejets, second import du même fichier, copie retouchée, puis reprise de l'acceptation au contrôle suivant. Le dernier test construit le projet avec le Python de QGIS et le relit. Il est ignoré si QGIS n'est pas installé sur le poste, pour ne pas lancer le conteneur QGIS à chaque test.

Le projet a été ouvert dans QGIS 3.42 pour contrôler les formulaires. Le regard le plus proche est bien proposé, une profondeur de 20 m est refusée et une anomalie infirmée sans justification ne peut pas être enregistrée.

## Limites

- Le projet n'a pas été ouvert sur une tablette. Il a été vérifié dans QGIS 3.42, dont QField reprend les formulaires, les contraintes et les valeurs par défaut. Les propriétés propres à QField (nommage des photos, verrous) portent les noms et les types du code de libqfieldsync, la bibliothèque de QFieldSync. Leur effet sur tablette n'a pas été constaté. L'ancienne clé `QFieldSync/is_geometry_locked` est aussi écrite, pour les versions antérieures à QFieldSync 4.15.
- `@position_horizontal_accuracy` n'existe que dans QField, avec un récepteur actif. Dans QGIS la précision reste vide.
- Le retour se fait par copie du fichier. QFieldCloud, qui synchronise sans câble, n'est pas utilisé : il demande un compte et un serveur.
- Un seul agent par tournée : deux tablettes partant du même dossier rapportent deux fichiers, intégrés l'un après l'autre. Pour une anomalie qualifiée sur les deux tablettes, une infirmation intégrée en premier fait foi : la seconde réponse est rejetée. Sinon, la dernière réponse intégrée remplace la précédente.
