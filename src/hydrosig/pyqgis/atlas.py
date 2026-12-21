"""Atlas des réseaux au 1/1000 (PyQGIS) : projet QGIS, mise en page A3 et export PDF.

Usage : <python de QGIS> -m hydrosig.pyqgis.atlas parametres.json

Le projet est enregistré à côté du PDF, avec des chemins relatifs : il s'ouvre dans QGIS
pour retoucher la mise en page et relancer l'export depuis le gestionnaire d'atlas.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsFillSymbol,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemMapGrid,
    QgsLayoutItemPage,
    QgsLayoutItemPicture,
    QgsLayoutItemScaleBar,
    QgsLayoutMeasurement,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLegendStyle,
    QgsPrintLayout,
    QgsProject,
    QgsRectangle,
    QgsRuleBasedRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor, QFont

from hydrosig.pyqgis import styles

COUCHES = (
    ("parcelle", "Parcelles cadastrales"),
    ("bati", "Bâtiments"),
    ("voirie", "Voirie"),
    ("hydrographie", "Cours d'eau"),
    ("emprise", "Secteur étudié"),
    ("branchement", "Branchements"),
    ("canalisation", "Canalisations"),
    ("regard", "Regards"),
    ("ouvrage", "Ouvrages et appareillages"),
    ("planche_atlas", "Planches de l'atlas"),
)
MARGE = 10.0
CARTE_MM = (280.0, 277.0)
PANNEAU_X = MARGE + CARTE_MM[0] + 6
PANNEAU_L = 420 - MARGE - PANNEAU_X
ENCRE, ENCRE_2 = "#191919", "#666666"


def charger_couches(projet: QgsProject, gpkg: Path, charte: dict) -> dict:
    """Ajoute au projet les couches du GeoPackage de diffusion, stylées selon la charte."""
    couches = {}
    for nom, titre in COUCHES:
        couche = QgsVectorLayer(f"{gpkg}|layername={nom}", titre, "ogr")
        if not couche.isValid():
            raise RuntimeError(f"Couche {nom} illisible dans {gpkg.name}")
        projet.addMapLayer(couche)
        couches[nom] = couche
    styles.style_fond(couches, charte)
    styles.style_branchements(couches["branchement"], charte)
    styles.style_canalisations(couches["canalisation"], charte)
    styles.style_regards(couches["regard"], charte)
    styles.style_ouvrages(couches["ouvrage"], charte)
    styles.etiquettes(
        couches["canalisation"],
        "\"materiau\" || ' Ø' || coalesce(\"diametre_mm\", '?')",
        1.5,
        le_long=True,
    )
    styles.etiquettes(couches["regard"], '"code"', 1.3)
    # Tableau d'assemblage : la planche courante ressort, les autres restent en filigrane.
    racine = QgsRuleBasedRenderer.Rule(None)
    for filtre, remplissage, contour, epaisseur in (
        ("@atlas_featureid = $id", "193,39,45,90", "#c1272d", "0.5"),
        ("ELSE", "0,0,0,0", "#666666", "0.2"),
    ):
        regle = QgsRuleBasedRenderer.Rule(
            QgsFillSymbol.createSimple(
                {"color": remplissage, "outline_color": contour, "outline_width": epaisseur}
            )
        )
        if filtre == "ELSE":
            regle.setIsElse(True)
        else:
            regle.setFilterExpression(filtre)
        racine.appendChild(regle)
    couches["planche_atlas"].setRenderer(QgsRuleBasedRenderer(racine))
    styles.etiquettes(couches["planche_atlas"], '"numero"', 2.0, centre=True)
    # Copie allégée des canalisations pour le tableau d'assemblage : traits fins, sans
    # étiquettes, hors légende. Un style par carte serait plus fragile à maintenir.
    apercu = QgsVectorLayer(f"{gpkg}|layername=canalisation", "Canalisations (assemblage)", "ogr")
    projet.addMapLayer(apercu, False)
    styles.style_canalisations(apercu, charte, echelle_epaisseur=0.5)
    couches["canalisation_assemblage"] = apercu
    return couches


def _texte(
    mise_en_page: QgsPrintLayout,
    texte: str,
    x: float,
    y: float,
    largeur: float,
    hauteur: float,
    taille: float,
    couleur: str = ENCRE,
    gras: bool = False,
):
    etiquette = QgsLayoutItemLabel(mise_en_page)
    etiquette.setText(texte)
    police = QFont("Helvetica")
    police.setPointSizeF(taille)
    police.setBold(gras)
    forme = etiquette.textFormat()
    forme.setFont(police)
    forme.setSize(taille)
    forme.setColor(QColor(couleur))
    etiquette.setTextFormat(forme)
    etiquette.attemptMove(QgsLayoutPoint(x, y))
    etiquette.attemptResize(QgsLayoutSize(largeur, hauteur))
    mise_en_page.addLayoutItem(etiquette)
    return etiquette


def _fleche_nord() -> str:
    """Flèche du nord livrée avec QGIS (le nom du fichier varie peu entre versions)."""
    for dossier in QgsApplication.svgPaths():
        for candidat in ("arrows/NorthArrow_02.svg", "arrows/NorthArrow_01.svg"):
            chemin = Path(dossier) / candidat
            if chemin.exists():
                return str(chemin)
    return ""


def mise_en_page(projet: QgsProject, couches: dict, parametres: dict) -> QgsPrintLayout:
    """Mise en page A3 paysage : carte au 1/1000 à gauche, panneau d'information à droite."""
    page_a3 = QgsPrintLayout(projet)
    page_a3.initializeDefaults()
    page_a3.setName("Atlas des réseaux")
    page_a3.pageCollection().page(0).setPageSize("A3", QgsLayoutItemPage.Landscape)
    projet.layoutManager().addLayout(page_a3)

    carte = QgsLayoutItemMap(page_a3)
    carte.attemptMove(QgsLayoutPoint(MARGE, MARGE))
    carte.attemptResize(QgsLayoutSize(*CARTE_MM))
    carte.setCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
    ordre = [
        "ouvrage",
        "regard",
        "canalisation",
        "branchement",
        "emprise",
        "hydrographie",
        "voirie",
        "bati",
        "parcelle",
    ]
    carte.setLayers([couches[n] for n in ordre])
    carte.setKeepLayerSet(True)
    carte.setFrameEnabled(True)
    carte.setFrameStrokeWidth(QgsLayoutMeasurement(0.3))
    carte.setExtent(couches["planche_atlas"].extent())
    carte.setScale(1000)
    carte.setAtlasDriven(True)
    carte.setAtlasScalingMode(QgsLayoutItemMap.Fixed)
    # Croisillons Lambert 93 tous les 50 m, cotés dans le cadre : le plan se recale à la main.
    grille = QgsLayoutItemMapGrid("Lambert 93", carte)
    grille.setStyle(QgsLayoutItemMapGrid.Cross)
    grille.setCrossLength(1.5)
    grille.setIntervalX(50)
    grille.setIntervalY(50)
    grille.setGridLineColor(QColor(ENCRE_2))
    grille.setAnnotationEnabled(True)
    grille.setAnnotationPrecision(0)
    grille.setAnnotationTextFormat(styles.format_texte(1.6, ENCRE_2))
    for cote in (
        QgsLayoutItemMapGrid.Left,
        QgsLayoutItemMapGrid.Right,
        QgsLayoutItemMapGrid.Top,
        QgsLayoutItemMapGrid.Bottom,
    ):
        grille.setAnnotationPosition(QgsLayoutItemMapGrid.InsideMapFrame, cote)
        grille.setAnnotationDirection(
            QgsLayoutItemMapGrid.Vertical
            if cote in (QgsLayoutItemMapGrid.Left, QgsLayoutItemMapGrid.Right)
            else QgsLayoutItemMapGrid.Horizontal,
            cote,
        )
    carte.grids().addGrid(grille)
    page_a3.addLayoutItem(carte)

    atlas = page_a3.atlas()
    atlas.setCoverageLayer(couches["planche_atlas"])
    atlas.setEnabled(True)
    atlas.setSortFeatures(True)
    atlas.setSortExpression('"numero"')
    atlas.setPageNameExpression("'Planche ' || \"numero\"")

    y = MARGE
    _texte(
        page_a3,
        "Atlas des réseaux d'eau et d'assainissement",
        PANNEAU_X,
        y,
        PANNEAU_L,
        12,
        12,
        gras=True,
    )
    y += 13
    _texte(page_a3, parametres["sous_titre"], PANNEAU_X, y, PANNEAU_L, 8, 8.5, ENCRE_2)
    y += 9
    _texte(
        page_a3,
        'Planche [% "numero" %] sur [% @atlas_totalfeatures %]. Échelle 1/1000 en A3.',
        PANNEAU_X,
        y,
        PANNEAU_L,
        6,
        9.5,
    )
    y += 9

    assemblage = QgsLayoutItemMap(page_a3)
    assemblage.attemptMove(QgsLayoutPoint(PANNEAU_X, y))
    assemblage.attemptResize(QgsLayoutSize(PANNEAU_L, 78))
    assemblage.setCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
    assemblage.setLayers(
        [couches["planche_atlas"], couches["canalisation_assemblage"], couches["emprise"]]
    )
    assemblage.setKeepLayerSet(True)
    etendue = QgsRectangle(couches["planche_atlas"].extent())
    etendue.grow(40)
    assemblage.zoomToExtent(etendue)
    assemblage.setFrameEnabled(True)
    page_a3.addLayoutItem(assemblage)
    y += 80
    _texte(
        page_a3,
        "Tableau d'assemblage : la planche courante est en rouge.",
        PANNEAU_X,
        y,
        PANNEAU_L,
        5,
        7,
        ENCRE_2,
    )
    y += 8

    legende = QgsLayoutItemLegend(page_a3)
    legende.setTitle("Légende")
    legende.setAutoUpdateModel(False)
    racine = legende.model().rootGroup()
    racine.clear()
    # Les branchements, en traits fins de la couleur du réseau, sont décrits au cartouche.
    for nom in ("canalisation", "regard", "ouvrage", "bati", "parcelle"):
        racine.addLayer(couches[nom])
    legende.setLinkedMap(carte)
    for style, taille in (
        (QgsLegendStyle.Title, 10),
        (QgsLegendStyle.Group, 8.5),
        (QgsLegendStyle.Subgroup, 8),
        (QgsLegendStyle.SymbolLabel, 7.5),
    ):
        police = QFont("Helvetica")
        police.setPointSizeF(taille)
        police.setBold(style in (QgsLegendStyle.Title, QgsLegendStyle.Subgroup))
        # Copie modifiée puis réaffectée : rstyle() renvoie une référence qui plante QGIS 3.44.
        reglage = legende.style(style)
        forme = reglage.textFormat()
        forme.setFont(police)
        forme.setSize(taille)
        reglage.setTextFormat(forme)
        legende.setStyle(style, reglage)
    legende.setSymbolHeight(3.2)
    legende.setSymbolWidth(7)
    legende.setColumnCount(2)
    legende.setSplitLayer(True)
    legende.setEqualColumnWidth(True)
    legende.attemptMove(QgsLayoutPoint(PANNEAU_X, y))
    page_a3.addLayoutItem(legende)

    barre = QgsLayoutItemScaleBar(page_a3)
    barre.setStyle("Single Box")
    barre.setLinkedMap(carte)
    barre.setUnits(Qgis.DistanceUnit.Meters)
    barre.setUnitLabel("m")
    barre.setNumberOfSegmentsLeft(0)
    barre.setNumberOfSegments(4)
    barre.setUnitsPerSegment(10)
    barre.setHeight(2)
    barre.attemptMove(QgsLayoutPoint(PANNEAU_X, 236))
    page_a3.addLayoutItem(barre)

    chemin_fleche = _fleche_nord()
    if chemin_fleche:
        fleche = QgsLayoutItemPicture(page_a3)
        fleche.setPicturePath(chemin_fleche)
        fleche.attemptMove(QgsLayoutPoint(420 - MARGE - 12, 230))
        fleche.attemptResize(QgsLayoutSize(10, 14))
        page_a3.addLayoutItem(fleche)

    _texte(page_a3, parametres["cartouche"], PANNEAU_X, 250, PANNEAU_L, 37, 6.5, ENCRE_2)
    return page_a3


def main(fichier_parametres: str) -> int:
    parametres = json.loads(Path(fichier_parametres).read_text(encoding="utf-8"))
    application = QgsApplication([], False)
    application.initQgis()
    try:
        projet = QgsProject.instance()
        projet.setCrs(QgsCoordinateReferenceSystem("EPSG:2154"))
        projet.setTitle("HydroSIG Open : atlas des réseaux (réseau fictif)")
        sortie_projet = Path(parametres["projet"]).resolve()
        projet.setFileName(str(sortie_projet))
        couches = charger_couches(
            projet, Path(parametres["geopackage"]).resolve(), parametres["charte"]
        )
        page_a3 = mise_en_page(projet, couches, parametres)
        reglages = QgsLayoutExporter.PdfExportSettings()
        reglages.dpi = 200
        reglages.rasterizeWholeImage = False
        resultat, erreur = QgsLayoutExporter.exportToPdf(
            page_a3.atlas(), str(Path(parametres["pdf"]).resolve()), reglages
        )
        if resultat != QgsLayoutExporter.Success:
            raise RuntimeError(f"Export PDF en échec ({resultat}) : {erreur}")
        if not projet.write():
            raise RuntimeError(f"Projet QGIS non enregistré : {projet.error()}")
        bilan = {"planches": page_a3.atlas().count(), "qgis": Qgis.version()}
        # Dernière ligne de la sortie : lue par le lanceur.
        print("RESULTAT " + json.dumps(bilan, ensure_ascii=False), flush=True)
    finally:
        application.exitQgis()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
