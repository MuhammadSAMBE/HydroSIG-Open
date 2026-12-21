"""Projet QGIS pour QField : couches de référence verrouillées, formulaires de saisie.

Usage : <python de QGIS> -m hydrosig.pyqgis.projet_qfield parametres.json

Le dossier produit (projet, deux GeoPackage, dossier DCIM des photos) se copie tel quel
sur la tablette ; QField l'ouvre sans extension ni connexion à la base.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import quote

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsAttributeEditorContainer,
    QgsAttributeEditorField,
    QgsCoordinateReferenceSystem,
    QgsDefaultValue,
    QgsEditorWidgetSetup,
    QgsFieldConstraints,
    QgsLayerTreeGroup,
    QgsMarkerSymbol,
    QgsProject,
    QgsRasterLayer,
    QgsRuleBasedRenderer,
    QgsSnappingConfig,
    QgsTolerance,
    QgsVectorLayer,
)

from hydrosig.pyqgis import styles

REFERENCE = (
    ("ouvrage", "Ouvrages et appareillages"),
    ("regard", "Regards"),
    ("canalisation", "Canalisations"),
    ("branchement", "Branchements"),
)
FOND = (
    ("emprise", "Secteur étudié"),
    ("hydrographie", "Cours d'eau"),
    ("voirie", "Voirie"),
    ("bati", "Bâtiments"),
    ("parcelle", "Parcelles cadastrales"),
)
SAISIES = (
    ("verification_anomalie", "Anomalies à vérifier"),
    ("visite_regard", "Visites de regards"),
    ("objet_nouveau", "Objets non répertoriés"),
)
WMTS = (
    "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER={couche}"
    "&STYLE=normal&TILEMATRIXSET=PM&FORMAT={format}&TILEMATRIX={{z}}&TILEROW={{y}}&TILECOL={{x}}"
)
RAYON_REGARD_M = 30
"""Rayon de recherche du regard visité autour du point saisi."""


def _vecteur(gpkg: Path, nom: str, titre: str) -> QgsVectorLayer:
    couche = QgsVectorLayer(f"{gpkg}|layername={nom}", titre, "ogr")
    if not couche.isValid():
        raise RuntimeError(f"Couche {nom} illisible dans {gpkg.name}")
    return couche


def _liste(valeurs: list) -> QgsEditorWidgetSetup:
    """Liste de valeurs : l'agent lit le libellé, la base reçoit le code."""
    return QgsEditorWidgetSetup("ValueMap", {"map": [{libelle: code} for code, libelle in valeurs]})


def _champ(
    couche: QgsVectorLayer,
    nom: str,
    alias: str,
    widget: QgsEditorWidgetSetup | None = None,
    defaut: str | None = None,
    obligatoire: bool = False,
    expression: tuple[str, str, bool] | None = None,
) -> None:
    """Alias, widget, valeur par défaut et contraintes d'un champ.

    expression : (expression, message affiché à l'agent, contrainte bloquante ou non).
    """
    i = couche.fields().indexOf(nom)
    if i < 0:
        raise RuntimeError(f"Champ {nom} absent de la couche {couche.name()}")
    couche.setFieldAlias(i, alias)
    if widget is not None:
        couche.setEditorWidgetSetup(i, widget)
    if defaut:
        couche.setDefaultValueDefinition(i, QgsDefaultValue(defaut, False))
    if obligatoire:
        couche.setFieldConstraint(
            i, QgsFieldConstraints.ConstraintNotNull, QgsFieldConstraints.ConstraintStrengthHard
        )
    if expression:
        texte, message, bloquante = expression
        couche.setConstraintExpression(i, texte, message)
        couche.setFieldConstraint(
            i,
            QgsFieldConstraints.ConstraintExpression,
            QgsFieldConstraints.ConstraintStrengthHard
            if bloquante
            else QgsFieldConstraints.ConstraintStrengthSoft,
        )


def _formulaire(couche: QgsVectorLayer, onglets: list) -> None:
    """Formulaire à onglets (glisser-déposer), le seul agencement que QField affiche en onglets."""
    config = couche.editFormConfig()
    config.setLayout(Qgis.AttributeFormLayout.DragAndDrop)
    racine = config.invisibleRootContainer()
    racine.clear()
    for titre, champs in onglets:
        onglet = QgsAttributeEditorContainer(titre, racine)
        # Sans type explicite, QGIS crée un cadre (GroupBox) et non un onglet.
        onglet.setType(Qgis.AttributeEditorContainerType.Tab)
        for nom in champs:
            onglet.addChildElement(
                QgsAttributeEditorField(nom, couche.fields().indexOf(nom), onglet)
            )
        racine.addChildElement(onglet)
    couche.setEditFormConfig(config)


def _lecture_seule(couche: QgsVectorLayer, champs: list) -> None:
    config = couche.editFormConfig()
    for nom in champs:
        config.setReadOnly(couche.fields().indexOf(nom), True)
    couche.setEditFormConfig(config)


def _photo(couche: QgsVectorLayer, prefixe: str) -> None:
    """Photo prise avec la tablette, rangée dans DCIM/ avec un nom horodaté."""
    _champ(
        couche,
        "photo",
        "Photo",
        QgsEditorWidgetSetup(
            "ExternalResource",
            {
                "DocumentViewer": 1,
                "FileWidget": True,
                "FileWidgetButton": True,
                "RelativeStorage": 1,
                "StorageMode": 0,
            },
        ),
    )
    # Propriété lue par QField pour nommer les pièces jointes.
    couche.setCustomProperty(
        "QFieldSync/attachment_naming",
        json.dumps(
            {"photo": f"'DCIM/{prefixe}_' || format_date(now(), 'yyyyMMdd_hhmmss') || '.jpg'"}
        ),
    )


def _date(couche: QgsVectorLayer, nom: str, alias: str, obligatoire: bool = True) -> None:
    _champ(
        couche,
        nom,
        alias,
        QgsEditorWidgetSetup(
            "DateTime",
            {
                "field_format": "yyyy-MM-dd HH:mm:ss",
                "display_format": "dd/MM/yyyy HH:mm",
                "calendar_popup": True,
                "allow_null": not obligatoire,
            },
        ),
        defaut="now()" if obligatoire else None,
        obligatoire=obligatoire,
    )


def _commentaire(couche: QgsVectorLayer, nom: str, alias: str, **options) -> None:
    _champ(couche, nom, alias, QgsEditorWidgetSetup("TextEdit", {"IsMultiline": True}), **options)


def _agent(couche: QgsVectorLayer) -> None:
    # Nom du compte QFieldCloud sur la tablette, nom de l'utilisateur dans QGIS.
    _champ(
        couche,
        "agent",
        "Agent",
        defaut="coalesce(@cloud_username, @user_full_name)",
        obligatoire=True,
    )


def configurer_visites(couche: QgsVectorLayer, regards: QgsVectorLayer, listes: dict) -> None:
    _champ(
        couche,
        "code_regard",
        "Regard visité",
        QgsEditorWidgetSetup(
            "ValueRelation",
            {
                "Layer": regards.id(),
                "LayerName": regards.name(),
                "LayerProviderName": "ogr",
                "LayerSource": regards.source(),
                "Key": "code",
                "Value": "code",
                "OrderByValue": True,
                "AllowNull": False,
                "UseCompleter": True,
                "AllowMulti": False,
                # Seuls les regards proches du point saisi sont proposés.
                "FilterExpression": f"distance($geometry, @current_geometry) < {RAYON_REGARD_M}",
            },
        ),
        defaut=(
            "array_first(overlay_nearest('" + regards.id() + '\', "code", '
            f"max_distance:={RAYON_REGARD_M}))"
        ),
        obligatoire=True,
    )
    _date(couche, "date_visite", "Date de la visite")
    _agent(couche)
    _champ(couche, "etat", "État du regard", _liste(listes["etat"]), obligatoire=True)
    _champ(couche, "tampon", "Tampon", _liste(listes["tampon"]), obligatoire=True)
    _champ(couche, "encrassement", "Encrassement", _liste(listes["encrassement"]))
    _champ(
        couche,
        "eaux_claires",
        "Arrivée d'eaux claires parasites",
        QgsEditorWidgetSetup("CheckBox", {}),
        defaut="false",
    )
    _champ(
        couche,
        "profondeur_mesuree_m",
        "Profondeur mesurée au radier (m)",
        QgsEditorWidgetSetup(
            "Range",
            {
                "Min": 0.0,
                "Max": 15.0,
                "Step": 0.01,
                "Precision": 2,
                "Style": "SpinBox",
                "AllowNull": True,
            },
        ),
        expression=(
            '"profondeur_mesuree_m" IS NULL OR "profondeur_mesuree_m" BETWEEN 0.3 AND 15',
            "Profondeur comprise entre 0,30 m et 15 m",
            True,
        ),
    )
    _photo(couche, "visite")
    _commentaire(couche, "commentaire", "Commentaire")
    _formulaire(
        couche,
        [
            ("Regard", ["code_regard", "date_visite", "agent"]),
            ("Constat", ["etat", "tampon", "encrassement", "eaux_claires", "profondeur_mesuree_m"]),
            ("Photo et remarques", ["photo", "commentaire"]),
        ],
    )


def configurer_objets(couche: QgsVectorLayer, listes: dict) -> None:
    _champ(couche, "type_objet", "Objet observé", _liste(listes["type_objet"]), obligatoire=True)
    _champ(couche, "type_reseau", "Réseau", _liste(listes["type_reseau"]), obligatoire=True)
    _date(couche, "date_releve", "Date du relevé")
    _agent(couche)
    _champ(
        couche,
        "precision_xy_m",
        "Précision GNSS horizontale (m)",
        QgsEditorWidgetSetup(
            "Range",
            {
                "Min": 0.0,
                "Max": 50.0,
                "Step": 0.01,
                "Precision": 2,
                "Style": "SpinBox",
                "AllowNull": True,
            },
        ),
        defaut="round(@position_horizontal_accuracy, 2)",
        # Avertissement seulement : un point imprécis vaut mieux qu'un objet oublié.
        expression=(
            '"precision_xy_m" IS NULL OR "precision_xy_m" <= 0.40',
            "Au-delà de 0,40 m le point n'est pas en classe A : à relever au GNSS RTK",
            False,
        ),
    )
    _photo(couche, "objet")
    _commentaire(couche, "commentaire", "Commentaire")
    _formulaire(
        couche,
        [
            ("Objet", ["type_objet", "type_reseau", "date_releve", "agent", "precision_xy_m"]),
            ("Photo et remarques", ["photo", "commentaire"]),
        ],
    )


def configurer_verifications(couche: QgsVectorLayer, listes: dict) -> None:
    alias = {
        "id_anomalie": "Identifiant",
        "code_regle": "Contrôle",
        "libelle": "Libellé",
        "gravite": "Gravité",
        "code_objet": "Objet",
        "message": "Constat du contrôle",
    }
    for nom, texte in alias.items():
        _champ(couche, nom, texte)
    _lecture_seule(couche, list(alias))
    _champ(couche, "verification", "Vérification sur place", _liste(listes["verification"]))
    _commentaire(
        couche,
        "commentaire_terrain",
        "Justification",
        expression=(
            # Les expressions QGIS ignorent IS DISTINCT FROM : NULL est traité à part.
            '"verification" IS NULL OR "verification" <> \'INFIRMEE\' OR '
            "length(trim(coalesce(\"commentaire_terrain\", ''))) > 0",
            "Une anomalie infirmée doit être justifiée",
            True,
        ),
    )
    i = couche.fields().indexOf("date_verification")
    _date(couche, "date_verification", "Date de vérification", obligatoire=False)
    # Datée automatiquement dès que l'agent renseigne la vérification.
    couche.setDefaultValueDefinition(
        i, QgsDefaultValue('if("verification" IS NULL, NULL, now())', True)
    )
    _agent(couche)
    couche.setFieldConstraint(
        couche.fields().indexOf("agent"),
        QgsFieldConstraints.ConstraintNotNull,
        QgsFieldConstraints.ConstraintStrengthSoft,
    )
    _photo(couche, "anomalie")
    _formulaire(
        couche,
        [
            ("Anomalie", list(alias)),
            (
                "Vérification",
                ["verification", "commentaire_terrain", "date_verification", "agent", "photo"],
            ),
        ],
    )
    # L'agent qualifie les anomalies existantes : il ne les déplace, ne les crée ni ne les
    # supprime. Clés de libqfieldsync depuis QFieldSync 4.15, puis la clé unique d'avant.
    for verrou in ("geometry_editing", "feature_addition", "feature_deletion"):
        couche.setCustomProperty(f"QFieldSync/is_{verrou}_locked", True)
        couche.setCustomProperty(f"QFieldSync/{verrou}_locked_expression", "")
    couche.setCustomProperty("QFieldSync/is_geometry_locked", True)


def styler_saisies(couches: dict, charte: dict) -> None:
    gravites = charte["gravites"]
    racine = QgsRuleBasedRenderer.Rule(None)
    verifiee = QgsRuleBasedRenderer.Rule(
        QgsMarkerSymbol.createSimple(
            {
                "name": "circle",
                "size": "3",
                "color": "#bdbdbd",
                "outline_color": "#ffffff",
                "outline_width": "0.4",
            }
        ),
        0,
        0,
        '"verification" IS NOT NULL',
        "Vérifiée",
    )
    racine.appendChild(verifiee)
    for gravite, teinte in gravites.items():
        racine.appendChild(
            QgsRuleBasedRenderer.Rule(
                QgsMarkerSymbol.createSimple(
                    {
                        "name": "circle",
                        "size": "4",
                        "color": teinte,
                        "outline_color": "#ffffff",
                        "outline_width": "0.5",
                    }
                ),
                0,
                0,
                f'"verification" IS NULL AND "gravite" = \'{gravite}\'',
                gravite.capitalize(),
            )
        )
    couches["verification_anomalie"].setRenderer(QgsRuleBasedRenderer(racine))
    styles.etiquettes(couches["verification_anomalie"], '"code_regle"', 2.2)
    couches["visite_regard"].renderer().setSymbol(
        QgsMarkerSymbol.createSimple(
            {"name": "square", "size": "3", "color": "#191919", "outline_color": "#ffffff"}
        )
    )
    couches["objet_nouveau"].renderer().setSymbol(
        QgsMarkerSymbol.createSimple(
            {"name": "star", "size": "4.5", "color": "#6a4ce2", "outline_color": "#ffffff"}
        )
    )


def _groupe(racine: QgsLayerTreeGroup, titre: str, couches: list, visible: bool = True):
    groupe = racine.addGroup(titre)
    for couche in couches:
        noeud = groupe.addLayer(couche)
        noeud.setItemVisibilityChecked(visible)
    return groupe


def construire(parametres: dict) -> dict:
    projet = QgsProject.instance()
    projet.clear()
    dossier = Path(parametres["dossier"]).resolve()
    projet.setFileName(str(dossier / parametres["nom_projet"]))
    projet.setCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
    projet.setTitle(parametres["titre"])
    charte, listes = parametres["charte"], parametres["listes"]
    patrimoine, saisies = dossier / "patrimoine.gpkg", dossier / "saisies.gpkg"

    reference = {nom: _vecteur(patrimoine, nom, titre) for nom, titre in REFERENCE + FOND}
    edition = {nom: _vecteur(saisies, nom, titre) for nom, titre in SAISIES}
    for couche in [*reference.values(), *edition.values()]:
        projet.addMapLayer(couche, False)
    for couche in reference.values():
        couche.setReadOnly(True)
    styles.style_fond(reference, charte)
    styles.style_branchements(reference["branchement"], charte)
    styles.style_canalisations(reference["canalisation"], charte, echelle_epaisseur=1.4)
    styles.style_regards(reference["regard"], charte, taille_mm=2.6)
    styles.style_ouvrages(reference["ouvrage"], charte, facteur=1.3)
    styles.etiquettes(reference["regard"], '"code"', 2.0)
    styles.etiquettes(
        reference["canalisation"],
        "\"materiau\" || ' Ø' || coalesce(\"diametre_mm\", '?')",
        2.0,
        le_long=True,
    )
    styler_saisies(edition, charte)
    configurer_verifications(edition["verification_anomalie"], listes)
    configurer_visites(edition["visite_regard"], reference["regard"], listes)
    configurer_objets(edition["objet_nouveau"], listes)

    fonds = []
    for titre, couche_ign, format_image in (
        ("Plan IGN (en ligne)", "GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2", "image/png"),
        ("Photographies aériennes IGN (en ligne)", "ORTHOIMAGERY.ORTHOPHOTOS", "image/jpeg"),
    ):
        url = WMTS.format(couche=couche_ign, format=format_image)
        raster = QgsRasterLayer(
            f"type=xyz&url={quote(url, safe=':/?=&')}&zmin=0&zmax=19", titre, "wms"
        )
        projet.addMapLayer(raster, False)
        fonds.append(raster)

    racine = projet.layerTreeRoot()
    _groupe(racine, "Saisies terrain", [edition[n] for n, _ in SAISIES])
    _groupe(racine, "Réseaux (lecture seule)", [reference[n] for n, _ in REFERENCE])
    _groupe(racine, "Fond de plan hors ligne", [reference[n] for n, _ in FOND])
    _groupe(racine, "Fonds en ligne", fonds, visible=False)

    # Accrochage sur les regards et ouvrages : le point de visite tombe sur le tampon.
    accrochage = projet.snappingConfig()
    accrochage.setEnabled(True)
    accrochage.setMode(Qgis.SnappingMode.AdvancedConfiguration)
    for couche in reference.values():
        accrochage.setIndividualLayerSettings(
            couche,
            QgsSnappingConfig.IndividualLayerSettings(
                couche.name() in ("Regards", "Ouvrages et appareillages"),
                Qgis.SnappingType.Vertex,
                12,
                QgsTolerance.Pixels,
                0.0,
                0.0,
            ),
        )
    projet.setSnappingConfig(accrochage)
    projet.writeEntry("Paths", "/Absolute", False)
    projet.setPresetHomePath("")
    if not projet.write():
        raise RuntimeError(f"Projet QField non enregistré : {projet.error()}")
    return verifier(dossier / parametres["nom_projet"])


def verifier(fichier: Path) -> dict:
    """Relit le projet enregistré et compte ce qui sera visible dans QField."""
    projet = QgsProject.instance()
    projet.clear()
    if not projet.read(str(fichier)):
        raise RuntimeError(f"Projet illisible après écriture : {fichier.name}")
    couches = list(projet.mapLayers().values())
    invalides = [c.name() for c in couches if not c.isValid()]
    vecteurs = [c for c in couches if isinstance(c, QgsVectorLayer)]
    editables = [c for c in vecteurs if not c.readOnly()]
    widgets, contraintes = {}, 0
    for c in editables:
        for i, champ in enumerate(c.fields()):
            # Un type vide désigne l'éditeur choisi par QGIS selon le type du champ.
            nom = c.editorWidgetSetup(i).type() or "Automatique"
            widgets[nom] = widgets.get(nom, 0) + 1
            contraintes += int(
                champ.constraints().constraints() != QgsFieldConstraints.Constraints()
            )
    return {
        "couches": len(couches),
        "couches_invalides": invalides,
        "editables": sorted(c.name() for c in editables),
        "lecture_seule": len(vecteurs) - len(editables),
        "widgets": dict(sorted(widgets.items())),
        "champs_contraints": contraintes,
        "onglets": {
            c.name(): sum(
                o.type() == Qgis.AttributeEditorContainerType.Tab for o in c.editFormConfig().tabs()
            )
            for c in editables
        },
        "qgis": Qgis.version(),
    }


def main(fichier_parametres: str) -> int:
    parametres = json.loads(Path(fichier_parametres).read_text(encoding="utf-8"))
    application = QgsApplication([], False)
    application.initQgis()
    try:
        bilan = construire(parametres)
        print("RESULTAT " + json.dumps(bilan, ensure_ascii=False), flush=True)
    finally:
        application.exitQgis()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
