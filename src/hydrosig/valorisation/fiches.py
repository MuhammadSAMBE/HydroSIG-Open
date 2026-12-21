"""Fiches ouvrages A4 : une page par poste de refoulement, déversoir d'orage et exutoire.

Chaque fiche réunit ce qu'un exploitant emporte sur le terrain : un extrait de plan au
1/500, la position et les cotes, les caractéristiques de l'ouvrage, les canalisations
raccordées et les anomalies encore à traiter.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import geopandas as gpd
import matplotlib
import pandas as pd
import shapely

from hydrosig.donnees.sources import DonneesSecteur
from hydrosig.valorisation.charte import FOND, GRAVITES, RESEAUX, TRAITS_MATPLOTLIB
from hydrosig.valorisation.extraction import Patrimoine

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

journal = logging.getLogger(__name__)

MM = 1 / 25.4
A4 = (210 * MM, 297 * MM)
TYPES_FICHES = ("POSTE_REFOULEMENT", "DEVERSOIR_ORAGE", "EXUTOIRE")
EXTRAIT_MM = (190.0, 110.0)
ECHELLE_EXTRAIT = 500
ENCRE, ENCRE_SECONDAIRE, FILET = "#191919", "#666666", "#c2c2c2"


def _fr(valeur, decimales: int = 2, unite: str = "") -> str:
    """Valeur à la française ; un tiret signale une donnée absente."""
    if valeur is None or (isinstance(valeur, float) and math.isnan(valeur)) or valeur is pd.NA:
        return "non renseigné"
    if isinstance(valeur, int | float):
        texte = f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")
    else:
        texte = str(valeur)
    return f"{texte} {unite}".strip()


def _axe_mm(fig: plt.Figure, x: float, y: float, largeur: float, hauteur: float) -> plt.Axes:
    """Axe positionné en millimètres depuis le coin bas gauche de la page."""
    return fig.add_axes(
        (x * MM / A4[0], y * MM / A4[1], largeur * MM / A4[0], hauteur * MM / A4[1])
    )


def _texte(fig: plt.Figure, x: float, y: float, texte: str, **options) -> None:
    options = {"fontsize": 8, "color": ENCRE, "va": "top", **options}
    fig.text(x * MM / A4[0], y * MM / A4[1], texte, **options)


def _tableau(
    fig: plt.Figure,
    x: float,
    y: float,
    titre: str,
    lignes: list[tuple],
    colonnes_mm: tuple[float, ...],
) -> float:
    """Tableau simple (titre, filets horizontaux) ; renvoie l'ordonnée sous le tableau."""
    _texte(fig, x, y, titre, fontsize=9.5, weight="bold")
    y -= 6
    largeur = sum(colonnes_mm)
    for i, ligne in enumerate(lignes):
        abscisse = x
        for valeur, colonne in zip(ligne, colonnes_mm, strict=True):
            couleur = ENCRE_SECONDAIRE if (i == 0 and len(ligne) > 2) else ENCRE
            _texte(fig, abscisse, y, str(valeur), fontsize=7.5, color=couleur)
            abscisse += colonne
        y -= 4.6
        fig.add_artist(
            plt.Line2D(
                [x * MM / A4[0], (x + largeur) * MM / A4[0]],
                [(y + 1) * MM / A4[1]] * 2,
                color="#e7e7e7",
                lw=0.5,
            )
        )
    return y - 3


def _extrait(
    fig: plt.Figure, ouvrage: pd.Series, patrimoine: Patrimoine, secteur: DonneesSecteur
) -> None:
    """Extrait de plan au 1/500 centré sur l'ouvrage, fond cadastral et BD TOPO."""
    largeur_m = EXTRAIT_MM[0] * ECHELLE_EXTRAIT / 1000
    hauteur_m = EXTRAIT_MM[1] * ECHELLE_EXTRAIT / 1000
    x, y = ouvrage.geometry.x, ouvrage.geometry.y
    cadre = shapely.box(x - largeur_m / 2, y - hauteur_m / 2, x + largeur_m / 2, y + hauteur_m / 2)
    ax = _axe_mm(fig, 10, 150, *EXTRAIT_MM)
    ax.set_xlim(cadre.bounds[0], cadre.bounds[2])
    ax.set_ylim(cadre.bounds[1], cadre.bounds[3])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for cote in ax.spines.values():
        cote.set_color(FILET)

    def dans_cadre(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        return gdf[gdf.intersects(cadre)]

    def tracer(gdf: gpd.GeoDataFrame, **style) -> None:
        # Un ouvrage isolé peut n'avoir ni bâti ni cours d'eau autour de lui.
        if len(gdf):
            gdf.plot(ax=ax, **style)

    tracer(dans_cadre(secteur.parcelles).boundary, color=FOND["parcelles"], lw=0.4)
    tracer(dans_cadre(secteur.bati), facecolor=FOND["bati"], edgecolor=FOND["bati_contour"], lw=0.4)
    tracer(dans_cadre(secteur.voirie), color=FOND["voirie"], lw=0.5)
    tracer(dans_cadre(secteur.hydrographie), color=FOND["hydrographie"], lw=1.2)
    branchements = dans_cadre(patrimoine.branchements)
    canalisations = dans_cadre(patrimoine.canalisations)
    for reseau, style in RESEAUX.items():
        b = branchements[branchements.type_reseau == reseau]
        if len(b):
            b.plot(ax=ax, color=style.couleur, lw=0.4)
        c = canalisations[canalisations.type_reseau == reseau]
        if len(c):
            c.plot(
                ax=ax,
                color=style.couleur,
                lw=(0.8 + c.diametre_mm.fillna(200) / 400).to_numpy(),
                linestyle=TRAITS_MATPLOTLIB[style.trait],
            )
    regards = dans_cadre(patrimoine.regards)
    if len(regards):
        regards.plot(ax=ax, color="white", edgecolor=ENCRE, markersize=14, lw=0.6, zorder=4)
    autres = dans_cadre(patrimoine.ouvrages)
    if len(autres):
        autres.plot(ax=ax, color=ENCRE, markersize=8, marker="s", zorder=4)
    ax.scatter([x], [y], s=260, facecolor="none", edgecolor=GRAVITES["BLOQUANTE"], lw=1.6, zorder=5)
    for c in canalisations.itertuples():
        if ouvrage["code"] in (c.code_amont, c.code_aval):
            milieu = c.geometry.interpolate(0.5, normalized=True)
            if cadre.contains(milieu):
                ax.annotate(
                    c.code,
                    (milieu.x, milieu.y),
                    fontsize=6,
                    color=ENCRE,
                    xytext=(3, 3),
                    textcoords="offset points",
                )
    # Barre d'échelle de 20 m et flèche du nord, en bas à gauche.
    x0, y0 = cadre.bounds[0] + 4, cadre.bounds[1] + 4
    ax.plot([x0, x0 + 20], [y0, y0], color=ENCRE, lw=1.5, solid_capstyle="butt")
    ax.text(x0 + 10, y0 + 1.2, "20 m", fontsize=6.5, ha="center", va="bottom")
    ax.annotate(
        "N",
        (x0 + 2, y0 + 14),
        xytext=(x0 + 2, y0 + 7),
        ha="center",
        fontsize=7,
        arrowprops={"arrowstyle": "-|>", "lw": 0.8, "color": ENCRE},
    )
    # geopandas nomme les axes d'après le système de coordonnées : inutile sur un extrait.
    ax.set_xlabel("")
    ax.set_ylabel("")


def _canalisations_raccordees(code: str, patrimoine: Patrimoine) -> list[tuple]:
    c = patrimoine.canalisations
    raccordees = c[(c.code_amont == code) | (c.code_aval == code)]
    lignes = [("Code", "Sens", "Réseau", "Matériau", "DN", "Fil d'eau (m)", "Pente (%)")]
    for t in raccordees.itertuples():
        entrante = t.code_aval == code
        lignes.append(
            (
                t.code,
                "arrivée" if entrante else "départ",
                t.type_reseau,
                t.libelle_materiau,
                _fr(t.diametre_mm, 0),
                # Une conduite de refoulement est en charge : ni fil d'eau ni pente gravitaire.
                "en charge"
                if t.mode_circulation != "GRAVITAIRE"
                else _fr(t.fe_aval if entrante else t.fe_amont),
                "-" if t.mode_circulation != "GRAVITAIRE" else _fr(t.pente_pct),
            )
        )
    return lignes


def _anomalies(code: str, patrimoine: Patrimoine) -> pd.DataFrame:
    """Anomalies de l'ouvrage, des canalisations raccordées ou qui le citent."""
    c = patrimoine.canalisations
    codes = {code, *c.loc[(c.code_amont == code) | (c.code_aval == code), "code"]}
    a = patrimoine.anomalies
    return a[a.code_objet.isin(codes) | a.code_lie.isin(codes)]


def _caracteristiques(o: pd.Series) -> list[tuple]:
    lignes = [("Type", o["libelle_type"]), ("Nom", o["nom"] if pd.notna(o["nom"]) else "-")]
    if o["type_ouvrage"] == "POSTE_REFOULEMENT":
        lignes += [
            ("Nombre de pompes", _fr(o["nb_pompes"], 0)),
            ("Débit nominal", _fr(o["debit_nominal_m3h"], 1, "m³/h")),
        ]
    if o["type_ouvrage"] == "EXUTOIRE":
        lignes.append(("Milieu récepteur", _fr(o["milieu_recepteur"])))
    if pd.notna(o["diametre_mm"]):
        lignes.append(("Diamètre", _fr(o["diametre_mm"], 0, "mm")))
    lignes += [
        ("Année de pose", _fr(o["annee_pose"], 0).replace(" ", "")),
        ("État", o["libelle_etat"]),
    ]
    return lignes


def _fiche(
    pdf: PdfPages,
    o: pd.Series,
    patrimoine: Patrimoine,
    secteur: DonneesSecteur,
    numero: int,
    total: int,
) -> int:
    """Dessine une fiche ; renvoie le nombre d'anomalies à traiter rattachées."""
    fig = plt.figure(figsize=A4)
    style = RESEAUX[o["type_reseau"]]
    fig.add_artist(
        plt.Rectangle(
            (10 * MM / A4[0], 283 * MM / A4[1]), 4 * MM / A4[0], 6 * MM / A4[1], color=style.couleur
        )
    )
    _texte(fig, 17, 289, f"{o['code']}  {o['libelle_type']}", fontsize=14)
    _texte(
        fig,
        17,
        282.5,
        " : ".join([style.libelle, *([o["nom"]] if pd.notna(o["nom"]) else [])]),
        fontsize=8.5,
        color=ENCRE_SECONDAIRE,
    )
    _texte(fig, 200, 289, f"Fiche {numero}/{total}", fontsize=8, color=ENCRE_SECONDAIRE, ha="right")
    _texte(
        fig, 10, 275, f"Extrait de plan au 1/{ECHELLE_EXTRAIT}", fontsize=8, color=ENCRE_SECONDAIRE
    )
    _extrait(fig, o, patrimoine, secteur)

    position = [
        ("X Lambert 93", _fr(o.geometry.x, 2, "m")),
        ("Y Lambert 93", _fr(o.geometry.y, 2, "m")),
        ("Cote terrain naturel", _fr(o["z_tn"], 2, "m NGF")),
        ("Cote radier", _fr(o["z_radier"], 2, "m NGF")),
        ("Profondeur", _fr(o["profondeur"], 2, "m")),
        (
            "Classe de précision",
            f"{o['classe_precision_xy']} (incertitude {_fr(o['incertitude_xy_m'], 2, 'm')})",
        ),
        ("Source", o["libelle_source"]),
        ("Date de levé", o["date_leve"].strftime("%d/%m/%Y") if pd.notna(o["date_leve"]) else "-"),
    ]
    bas_gauche = _tableau(fig, 10, 142, "Position et cotes", position, (38, 55))
    bas_droite = _tableau(fig, 110, 142, "Caractéristiques", _caracteristiques(o), (38, 52))
    y = min(bas_gauche, bas_droite)
    y = _tableau(
        fig,
        10,
        y,
        "Canalisations raccordées",
        _canalisations_raccordees(o["code"], patrimoine),
        (30, 18, 16, 50, 14, 26, 20),
    )
    anomalies = _anomalies(o["code"], patrimoine)
    _texte(fig, 10, y, "Anomalies à traiter", fontsize=9.5, weight="bold")
    y -= 6
    if anomalies.empty:
        _texte(
            fig,
            10,
            y,
            "Aucune anomalie ouverte sur l'ouvrage ni sur ses canalisations.",
            fontsize=7.5,
            color=ENCRE_SECONDAIRE,
        )
    for a in anomalies.itertuples():
        fig.add_artist(
            plt.Circle(
                (11.5 * MM / A4[0], (y - 1.3) * MM / A4[1]),
                1.2 * MM / A4[0],
                color=GRAVITES[a.gravite],
            )
        )
        _texte(
            fig,
            15,
            y,
            f"{a.gravite.capitalize()}, {a.code_regle} sur {a.code_objet} : {a.message}",
            fontsize=7,
        )
        y -= 4.6
    if o["classe_precision_xy"] != "A":
        _texte(
            fig,
            10,
            y - 2,
            "Position hors classe A : à relever lors du prochain passage "
            "(géoréférencement réglementaire, arrêté du 15 février 2012).",
            fontsize=7.5,
            color=ENCRE,
        )
    _texte(
        fig,
        200,
        10,
        "HydroSIG Open. Réseau fictif sur fond réel (Saint-Grégoire, 35). "
        "RGF93 Lambert 93, NGF-IGN69. Fond : BD TOPO IGN, cadastre Etalab.",
        fontsize=6.5,
        color=ENCRE_SECONDAIRE,
        ha="right",
        va="bottom",
    )
    pdf.savefig(fig)
    plt.close(fig)
    return len(anomalies)


def _sommaire(pdf: PdfPages, ouvrages: pd.DataFrame, anomalies: list[int]) -> None:
    fig = plt.figure(figsize=A4)
    _texte(fig, 10, 285, "Fiches ouvrages", fontsize=16)
    _texte(
        fig,
        10,
        277,
        "Postes de refoulement, déversoirs d'orage et exutoires du secteur. "
        "Réseau fictif sur fond réel (Saint-Grégoire, 35).",
        fontsize=8.5,
        color=ENCRE_SECONDAIRE,
    )
    lignes = [("Fiche", "Code", "Type", "Classe", "Anomalies")]
    for i, (o, n) in enumerate(zip(ouvrages.itertuples(), anomalies, strict=True), start=1):
        lignes.append((str(i), o.code, o.libelle_type, o.classe_precision_xy, str(n)))
    _tableau(fig, 10, 265, "Sommaire", lignes, (16, 34, 70, 22, 20))
    pdf.savefig(fig)
    plt.close(fig)


def dessiner_fiches(patrimoine: Patrimoine, secteur: DonneesSecteur, fichier: Path) -> dict:
    """PDF des fiches ouvrages, précédé d'un sommaire ; renvoie le bilan."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    ouvrages = patrimoine.ouvrages[patrimoine.ouvrages.type_ouvrage.isin(TYPES_FICHES)]
    ouvrages = ouvrages.assign(
        rang=ouvrages.type_ouvrage.map({t: i for i, t in enumerate(TYPES_FICHES)})
    ).sort_values(["rang", "code"])
    # Le sommaire cite le nombre d'anomalies : on le calcule avant de dessiner.
    anomalies = [len(_anomalies(code, patrimoine)) for code in ouvrages.code]
    with PdfPages(fichier, metadata={"Title": "Fiches ouvrages", "Author": "HydroSIG Open"}) as pdf:
        _sommaire(pdf, ouvrages, anomalies)
        for i, (_, o) in enumerate(ouvrages.iterrows(), start=1):
            _fiche(pdf, o, patrimoine, secteur, i, len(ouvrages))
    bilan = {
        "fichier": fichier.name,
        "pages": len(ouvrages) + 1,
        "par_type": ouvrages.libelle_type.value_counts().to_dict(),
        "avec_anomalies": sum(1 for n in anomalies if n),
    }
    journal.info("Fiches ouvrages : %d fiches", len(ouvrages))
    return bilan
