"""Export DXF normé du patrimoine, pour les bureaux d'études et entreprises de travaux.

Charte DAO appliquée :
- un calque par réseau et par objet (AEP_CANALISATION, EU_REGARD...), nommés comme dans
  les récolements reçus, avec couleur et type de trait du réseau ;
- regards et ouvrages en blocs à attributs (CODE, ZTN, ZRADIER), insérés à la cote du
  terrain naturel ;
- canalisations en polylignes, avec étiquette matériau, diamètre et pente, et données
  étendues HYDROSIG (code, matériau, DN, fils d'eau, nœuds, année de pose) ;
- fond de plan BD TOPO et cadastre sur des calques FOND_*, gelables d'un clic ;
- unités en mètres, système déclaré dans les propriétés du dessin.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import ezdxf
import pandas as pd

from hydrosig.donnees.sources import DonneesSecteur
from hydrosig.valorisation.charte import FOND, ORDRE_RESEAUX, RESEAUX, TRAITS_DXF, calque
from hydrosig.valorisation.extraction import Patrimoine

journal = logging.getLogger(__name__)

APPLICATION = "HYDROSIG"
BLOCS_OUVRAGES = {
    "POSTE_REFOULEMENT": "PR",
    "DEVERSOIR_ORAGE": "DO",
    "EXUTOIRE": "EXUTOIRE",
    "VANNE": "VANNE",
    "VIDANGE": "VIDANGE",
    "POTEAU_INCENDIE": "PI",
    "COMPTEUR": "COMPTEUR",
}
HAUTEUR_TEXTE_M = 0.6
"""Hauteur des étiquettes : 1,2 mm au 1/500, échelle usuelle des plans de réseaux."""


def _rgb(hexa: str) -> tuple[int, int, int]:
    return tuple(int(hexa[i : i + 2], 16) for i in (1, 3, 5))


def _blocs(doc: ezdxf.document.Drawing) -> None:
    """Symboles des regards et ouvrages, dessinés en mètres autour du point d'insertion."""
    regard = doc.blocks.new("REGARD")
    regard.add_circle((0, 0), 0.5)
    regard.add_line((-0.35, -0.35), (0.35, 0.35))
    pr = doc.blocks.new("PR")
    pr.add_lwpolyline([(-1, -1), (1, -1), (1, 1), (-1, 1)], close=True)
    pr.add_text("PR", height=0.8).set_placement(
        (0, 0), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER
    )
    do = doc.blocks.new("DO")
    do.add_lwpolyline([(0, -1.2), (1.2, 0), (0, 1.2), (-1.2, 0)], close=True)
    do.add_text("DO", height=0.7).set_placement(
        (0, 0), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER
    )
    exutoire = doc.blocks.new("EXUTOIRE")
    exutoire.add_lwpolyline([(-1, 0.8), (1, 0.8), (0, -1)], close=True)
    vanne = doc.blocks.new("VANNE")
    vanne.add_lwpolyline([(-0.6, -0.4), (0.6, 0.4), (0.6, -0.4), (-0.6, 0.4)], close=True)
    vidange = doc.blocks.new("VIDANGE")
    vidange.add_circle((0, 0), 0.45)
    vidange.add_line((0, -0.45), (0, -1.0))
    pi = doc.blocks.new("PI")
    pi.add_circle((0, 0), 0.6)
    pi.add_text("PI", height=0.5).set_placement(
        (0, 0), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER
    )
    compteur = doc.blocks.new("COMPTEUR")
    compteur.add_lwpolyline([(-0.3, -0.3), (0.3, -0.3), (0.3, 0.3), (-0.3, 0.3)], close=True)
    for bloc in doc.blocks:
        if bloc.name in {"REGARD", *BLOCS_OUVRAGES.values()}:
            for i, etiquette in enumerate(("CODE", "ZTN", "ZRADIER")):
                bloc.add_attdef(etiquette, insert=(1.2, 0.5 - i * 0.8), height=HAUTEUR_TEXTE_M)


def _calques(doc: ezdxf.document.Drawing) -> None:
    for reseau in ORDRE_RESEAUX:
        style = RESEAUX[reseau]
        for objet in ("CANALISATION", "BRANCHEMENT", "REGARD", "OUVRAGE", "TEXTE"):
            nouveau = doc.layers.add(
                calque(reseau, objet),
                color=style.aci,
                linetype=TRAITS_DXF[style.trait] if objet == "CANALISATION" else "CONTINUOUS",
            )
            nouveau.rgb = _rgb(style.couleur)
    for nom, cle in (
        ("FOND_PARCELLE", "parcelles"),
        ("FOND_BATI", "bati_contour"),
        ("FOND_VOIRIE", "voirie"),
        ("FOND_HYDROGRAPHIE", "hydrographie"),
    ):
        doc.layers.add(nom, color=8).rgb = _rgb(FOND[cle])
    doc.layers.add("CARTOUCHE", color=7)


def _texte_z(valeur: float) -> str:
    return "" if pd.isna(valeur) else f"{valeur:.2f}"


def _inserer_noeuds(msp, gdf: pd.DataFrame, bloc_par_ligne, objet: str) -> int:
    for n in gdf.itertuples():
        z = 0.0 if pd.isna(n.z_tn) else float(n.z_tn)
        insertion = msp.add_blockref(
            bloc_par_ligne(n),
            (n.geometry.x, n.geometry.y, z),
            dxfattribs={"layer": calque(n.type_reseau, objet)},
        )
        insertion.add_auto_attribs(
            {"CODE": n.code, "ZTN": _texte_z(n.z_tn), "ZRADIER": _texte_z(n.z_radier)}
        )
    return len(gdf)


def _etiquette(c) -> str:
    """Étiquette d'une canalisation : matériau, diamètre et pente (gravitaire seulement)."""
    texte = f"{c.materiau} Ø{int(c.diametre_mm)}" if pd.notna(c.diametre_mm) else c.materiau
    if c.mode_circulation == "GRAVITAIRE" and pd.notna(c.pente_pct):
        texte += f" i={c.pente_pct:.2f}%".replace(".", ",")
    return texte


def _xdata_canalisation(c) -> list[tuple[int, object]]:
    """Données étendues : même ordre que les récolements, relus par l'intégration."""
    return [
        (1000, c.code),
        (1000, c.materiau),
        (1070, int(c.diametre_mm) if pd.notna(c.diametre_mm) else 0),
        (1040, float(c.fe_amont) if pd.notna(c.fe_amont) else -9999.0),
        (1040, float(c.fe_aval) if pd.notna(c.fe_aval) else -9999.0),
        (1000, c.code_amont if pd.notna(c.code_amont) else ""),
        (1000, c.code_aval if pd.notna(c.code_aval) else ""),
        (1070, int(c.annee_pose) if pd.notna(c.annee_pose) else 0),
    ]


def exporter_dxf(
    patrimoine: Patrimoine, secteur: DonneesSecteur, fichier: Path, date_donnees: str
) -> dict[str, int]:
    """Écrit le DXF normé ; renvoie le nombre d'entités par calque."""
    doc = ezdxf.new("R2013", setup=True)
    doc.units = ezdxf.units.M
    doc.header["$INSUNITS"] = 6
    doc.appids.add(APPLICATION)
    for cle, valeur in (
        ("MAITRE_OUVRAGE", "Collectivité fictive (démonstration HydroSIG Open)"),
        ("SYSTEME_XY", "RGF93 / Lambert-93 (EPSG:2154)"),
        ("SYSTEME_Z", "NGF-IGN69"),
        ("DATE_DONNEES", date_donnees),
        ("AVERTISSEMENT", "Réseau fictif sur fond réel, ne pas utiliser pour des travaux"),
    ):
        doc.header.custom_vars.append(cle, valeur)
    _calques(doc)
    _blocs(doc)
    msp = doc.modelspace()

    for p in secteur.parcelles.geometry:
        msp.add_lwpolyline(p.exterior.coords, close=True, dxfattribs={"layer": "FOND_PARCELLE"})
    for multi in secteur.bati.geometry:
        for p in getattr(multi, "geoms", [multi]):
            msp.add_lwpolyline(p.exterior.coords, close=True, dxfattribs={"layer": "FOND_BATI"})
    for couche, nom in (
        (secteur.voirie, "FOND_VOIRIE"),
        (secteur.hydrographie, "FOND_HYDROGRAPHIE"),
    ):
        for ligne in couche.geometry:
            for partie in getattr(ligne, "geoms", [ligne]):
                msp.add_lwpolyline(partie.coords, dxfattribs={"layer": nom})

    for c in patrimoine.canalisations.itertuples():
        polyligne = msp.add_lwpolyline(
            c.geometry.coords, dxfattribs={"layer": calque(c.type_reseau, "CANALISATION")}
        )
        polyligne.set_xdata(APPLICATION, _xdata_canalisation(c))
        # Étiquette au milieu, dans le sens de lecture (jamais tête en bas).
        milieu = c.geometry.interpolate(0.5, normalized=True)
        (x0, y0), (x1, y1) = c.geometry.coords[0], c.geometry.coords[-1]
        angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
        if angle > 90 or angle < -90:
            angle += 180
        msp.add_text(
            _etiquette(c),
            height=HAUTEUR_TEXTE_M,
            rotation=angle,
            dxfattribs={"layer": calque(c.type_reseau, "TEXTE")},
        ).set_placement((milieu.x, milieu.y), align=ezdxf.enums.TextEntityAlignment.BOTTOM_CENTER)
    for b in patrimoine.branchements.itertuples():
        polyligne = msp.add_lwpolyline(
            b.geometry.coords, dxfattribs={"layer": calque(b.type_reseau, "BRANCHEMENT")}
        )
        polyligne.set_xdata(
            APPLICATION,
            [
                (1000, b.code),
                (1000, b.materiau),
                (1070, int(b.diametre_mm) if pd.notna(b.diametre_mm) else 0),
                (1000, b.id_parcelle if pd.notna(b.id_parcelle) else ""),
            ],
        )
    _inserer_noeuds(msp, patrimoine.regards, lambda _: "REGARD", "REGARD")
    _inserer_noeuds(msp, patrimoine.ouvrages, lambda o: BLOCS_OUVRAGES[o.type_ouvrage], "OUVRAGE")

    xmin, ymin, xmax, ymax = secteur.emprise.total_bounds
    msp.add_text(
        f"HydroSIG Open : patrimoine eau et assainissement au {date_donnees}. "
        "Réseau fictif sur fond réel (Saint-Grégoire, 35). RGF93 Lambert 93, NGF-IGN69.",
        height=3.0,
        dxfattribs={"layer": "CARTOUCHE"},
    ).set_placement((xmin, ymin - 10))
    doc.header["$EXTMIN"] = (xmin, ymin - 15, 0)
    doc.header["$EXTMAX"] = (xmax, ymax, 0)

    fichier.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(fichier)
    comptes = {}
    for entite in msp:
        comptes[entite.dxf.layer] = comptes.get(entite.dxf.layer, 0) + 1
    journal.info(
        "DXF normé écrit : %s (%d entités, %d calques)",
        fichier.name,
        sum(comptes.values()),
        len(comptes),
    )
    return dict(sorted(comptes.items()))


def verifier_dxf(fichier: Path) -> list[str]:
    """Relit le DXF et renvoie les erreurs d'audit ezdxf (liste vide si le fichier est sain)."""
    doc = ezdxf.readfile(fichier)
    audit = doc.audit()
    return [str(erreur.message) for erreur in audit.errors]
