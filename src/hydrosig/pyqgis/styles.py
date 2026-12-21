"""Styles QGIS des couches du GeoPackage de diffusion, communs à l'atlas et au projet QField.

La charte (couleurs, traits) est reçue sous forme de dictionnaire : elle vient de
hydrosig.valorisation.charte, sérialisée par le lanceur.
"""

from __future__ import annotations

from qgis.core import (
    Qgis,
    QgsCategorizedSymbolRenderer,
    QgsFillSymbol,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPalLayerSettings,
    QgsProperty,
    QgsRendererCategory,
    QgsSimpleLineSymbolLayer,
    QgsSymbolLayer,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtGui import QColor

TIRETS = {"CONTINU": None, "TIRETS": [3.0, 1.5], "MIXTE": [4.0, 1.0, 1.0, 1.0]}
"""Motifs de tirets en millimètres, cohérents avec le DXF et la carte web."""

OUVRAGES = {
    "POSTE_REFOULEMENT": ("Poste de refoulement", "EU", "Square", 3.2),
    "DEVERSOIR_ORAGE": ("Déversoir d'orage", "UNI", "Diamond", 3.4),
    "EXUTOIRE": ("Rejet au milieu naturel", "EP", "Triangle", 3.4),
    "VANNE": ("Vanne", "AEP", "Cross2", 2.4),
    "VIDANGE": ("Vidange", "AEP", "Pentagon", 2.2),
    "POTEAU_INCENDIE": ("Poteau incendie", "AEP", "Circle", 2.6),
    "COMPTEUR": ("Compteur", "AEP", "Square", 1.2),
}
"""Type d'ouvrage : libellé, réseau (pour la couleur), forme et taille du symbole en mm."""


def couleur(hexa: str, opacite: float = 1.0) -> QColor:
    c = QColor(hexa)
    c.setAlphaF(opacite)
    return c


def _ligne(hexa: str, largeur_mm: float, trait: str = "CONTINU") -> QgsLineSymbol:
    symbole = QgsLineSymbol.createSimple(
        {
            "line_color": hexa,
            "line_width": str(largeur_mm),
            "line_width_unit": "MM",
            "capstyle": "flat",
            "joinstyle": "round",
        }
    )
    motif = TIRETS[trait]
    if motif:
        couche: QgsSimpleLineSymbolLayer = symbole.symbolLayer(0)
        couche.setUseCustomDashPattern(True)
        couche.setCustomDashVector(motif)
        couche.setCustomDashPatternUnit(Qgis.RenderUnit.Millimeters)
    return symbole


def style_canalisations(couche: QgsVectorLayer, charte: dict, echelle_epaisseur: float = 1.0):
    """Catégories par réseau ; épaisseur liée au diamètre, comme sur un plan de réseau."""
    categories = []
    for code in charte["ordre_reseaux"]:
        style = charte["reseaux"][code]
        symbole = _ligne(style["couleur"], 0.35, style["trait"])
        symbole.symbolLayer(0).setDataDefinedProperty(
            QgsSymbolLayer.PropertyStrokeWidth,
            QgsProperty.fromExpression(
                f'({echelle_epaisseur} * (0.25 + coalesce("diametre_mm", 150) / 700))'
            ),
        )
        categories.append(QgsRendererCategory(code, symbole, style["libelle"]))
    couche.setRenderer(QgsCategorizedSymbolRenderer("type_reseau", categories))


def style_branchements(couche: QgsVectorLayer, charte: dict) -> None:
    categories = [
        QgsRendererCategory(
            code,
            _ligne(charte["reseaux"][code]["couleur"], 0.18),
            charte["reseaux"][code]["libelle"],
        )
        for code in charte["ordre_reseaux"]
    ]
    couche.setRenderer(QgsCategorizedSymbolRenderer("type_reseau", categories))


def _point(forme: str, taille: float, remplissage: str, contour: str) -> QgsMarkerSymbol:
    symbole = QgsMarkerSymbol.createSimple(
        {
            "name": forme.lower(),
            "size": str(taille),
            "size_unit": "MM",
            "color": remplissage,
            "outline_color": contour,
            "outline_width": "0.25",
        }
    )
    symbole.symbolLayer(0).setShape(getattr(Qgis.MarkerShape, forme))
    return symbole


def style_regards(couche: QgsVectorLayer, charte: dict, taille_mm: float = 1.8) -> None:
    """Regard : cercle blanc cerclé de la couleur du réseau, lisible sur la canalisation."""
    categories = [
        QgsRendererCategory(
            code,
            _point("Circle", taille_mm, "#ffffff", charte["reseaux"][code]["couleur"]),
            charte["reseaux"][code]["libelle"],
        )
        for code in charte["ordre_reseaux"]
        if code != "AEP"
    ]
    couche.setRenderer(QgsCategorizedSymbolRenderer("type_reseau", categories))


def style_ouvrages(couche: QgsVectorLayer, charte: dict, facteur: float = 1.0) -> None:
    categories = []
    for code, (libelle, reseau, forme, taille) in OUVRAGES.items():
        teinte = charte["reseaux"][reseau]["couleur"]
        # Une croix n'a pas de surface : sa couleur est celle du contour.
        contour = teinte if forme.startswith("Cross") else "#ffffff"
        symbole = _point(forme, taille * facteur, teinte, contour)
        if forme.startswith("Cross"):
            symbole.symbolLayer(0).setStrokeWidth(0.45)
        categories.append(QgsRendererCategory(code, symbole, libelle))
    couche.setRenderer(QgsCategorizedSymbolRenderer("type_ouvrage", categories))


def style_fond(couches: dict, charte: dict) -> None:
    """Fond de plan discret : il situe le réseau sans lui disputer la lecture."""
    fond = charte["fond"]
    if "parcelle" in couches:
        couches["parcelle"].renderer().setSymbol(
            QgsFillSymbol.createSimple(
                {"color": "0,0,0,0", "outline_color": fond["parcelles"], "outline_width": "0.15"}
            )
        )
    if "bati" in couches:
        couches["bati"].renderer().setSymbol(
            QgsFillSymbol.createSimple(
                {
                    "color": fond["bati"],
                    "outline_color": fond["bati_contour"],
                    "outline_width": "0.15",
                }
            )
        )
    if "voirie" in couches:
        couches["voirie"].renderer().setSymbol(_ligne(fond["voirie"], 0.15))
    if "hydrographie" in couches:
        couches["hydrographie"].renderer().setSymbol(_ligne(fond["hydrographie"], 0.5))
    if "emprise" in couches:
        couches["emprise"].renderer().setSymbol(
            QgsFillSymbol.createSimple(
                {
                    "color": "0,0,0,0",
                    "outline_color": "#191919",
                    "outline_width": "0.3",
                    "outline_style": "dash",
                }
            )
        )


def format_texte(taille_mm: float, hexa: str = "#191919", tampon: bool = True) -> QgsTextFormat:
    texte = QgsTextFormat()
    texte.setSize(taille_mm)
    texte.setSizeUnit(Qgis.RenderUnit.Millimeters)
    texte.setColor(QColor(hexa))
    if tampon:
        halo = QgsTextBufferSettings()
        halo.setEnabled(True)
        halo.setSize(0.5)
        halo.setColor(QColor("#ffffff"))
        texte.setBuffer(halo)
    return texte


def etiquettes(
    couche: QgsVectorLayer,
    expression: str,
    taille_mm: float,
    le_long: bool = False,
    centre: bool = False,
) -> None:
    """Étiquettes : le long des lignes, autour des points ou au centre des polygones."""
    reglage = QgsPalLayerSettings()
    reglage.fieldName = expression
    reglage.isExpression = True
    reglage.setFormat(format_texte(taille_mm))
    if le_long:
        reglage.placement = Qgis.LabelPlacement.Line
        reglage.lineSettings().setPlacementFlags(
            Qgis.LabelLinePlacementFlag.AboveLine | Qgis.LabelLinePlacementFlag.MapOrientation
        )
        reglage.dist = 0.4
    elif centre:
        reglage.placement = Qgis.LabelPlacement.OverPoint
    else:
        reglage.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint
        reglage.dist = 0.6
    couche.setLabeling(QgsVectorLayerSimpleLabeling(reglage))
    couche.setLabelsEnabled(True)
