"""Profils en long des collecteurs gravitaires, au format A3 et à échelles exactes.

Pour chaque point de rejet d'un réseau gravitaire (poste de refoulement, exutoire, aval
du réseau), le collecteur retenu est le plus long cheminement qui y aboutit. Le profil
est dessiné au 1/1000 en longueur et au 1/100 en altitude, avec la guitare habituelle
sous le dessin : regards, cotes, profondeurs, distances, pentes et canalisations.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import matplotlib
import networkx as nx
import numpy as np
import pandas as pd

from hydrosig.donnees.sources import Mnt
from hydrosig.valorisation.charte import GRAVITES, RESEAUX, TRAITS_MATPLOTLIB
from hydrosig.valorisation.extraction import Patrimoine

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

journal = logging.getLogger(__name__)

MM = 1 / 25.4
A3 = (420 * MM, 297 * MM)
LARGEUR_DESSIN_MM = 360.0
HAUTEUR_DESSIN_MM = 120.0
ECHELLES_LONGUEUR = (1000, 2000)
ECHELLES_ALTITUDE = (100, 200, 500)
PAS_TN_M = 1.0
LONGUEUR_MIN_M = 150.0
LIGNES_GUITARE = (
    "Regards",
    "Cote terrain naturel (m)",
    "Cote radier (m)",
    "Profondeur (m)",
    "Distances partielles (m)",
    "Distances cumulées (m)",
    "Pente (%)",
    "Canalisation",
)


@dataclass
class Collecteur:
    """Cheminement gravitaire continu, de l'amont vers le point de rejet."""

    reseau: str
    rang: int
    noeuds: list[str]
    troncons: pd.DataFrame
    """Canalisations dans l'ordre d'écoulement, avec distance cumulée à l'amont."""

    @property
    def longueur(self) -> float:
        return float(self.troncons["longueur"].sum())

    @property
    def titre(self) -> str:
        return f"Collecteur {self.reseau} n° {self.rang} : {self.noeuds[0]} vers {self.noeuds[-1]}"


def _graphe(canalisations: pd.DataFrame) -> nx.DiGraph:
    """Graphe orienté amont vers aval des canalisations gravitaires d'un réseau.

    Une canalisation au sens inversé peut fermer un circuit : le tronçon le plus court du
    circuit est alors écarté, pour que le graphe reste acyclique et le profil lisible.
    """
    graphe = nx.DiGraph()
    for c in canalisations.itertuples():
        if pd.notna(c.code_amont) and pd.notna(c.code_aval):
            graphe.add_edge(c.code_amont, c.code_aval, code=c.code, longueur=c.geometry.length)
    while True:
        try:
            circuit = nx.find_cycle(graphe)
        except nx.NetworkXNoCycle:
            return graphe
        u, v = min(circuit, key=lambda arc: graphe.edges[arc[0], arc[1]]["longueur"])
        journal.warning(
            "Circuit dans le réseau gravitaire : %s écarté du profil", graphe.edges[u, v]["code"]
        )
        graphe.remove_edge(u, v)


def _plus_long_chemin(graphe: nx.DiGraph, exutoire: str) -> list[str]:
    """Plus long cheminement aboutissant à l'exutoire (graphe acyclique)."""
    amont = nx.ancestors(graphe, exutoire) | {exutoire}
    sous_graphe = graphe.subgraph(amont)
    distance = {n: 0.0 for n in sous_graphe}
    suivant: dict[str, str | None] = {n: None for n in sous_graphe}
    for noeud in reversed(list(nx.topological_sort(sous_graphe))):
        for _, aval, donnees in sous_graphe.out_edges(noeud, data=True):
            candidate = donnees["longueur"] + distance[aval]
            if candidate > distance[noeud]:
                distance[noeud], suivant[noeud] = candidate, aval
    chemin = [max(distance, key=distance.get)]
    while suivant[chemin[-1]] is not None:
        chemin.append(suivant[chemin[-1]])
    return chemin


def collecteurs(patrimoine: Patrimoine, reseau: str, nombre: int) -> list[Collecteur]:
    """Les plus longs collecteurs gravitaires d'un réseau, un par point de rejet."""
    canal = patrimoine.canalisations
    gravitaire = canal[(canal.type_reseau == reseau) & (canal.mode_circulation == "GRAVITAIRE")]
    graphe = _graphe(gravitaire)
    exutoires = [n for n in graphe if graphe.out_degree(n) == 0]
    chemins = sorted(
        (_plus_long_chemin(graphe, e) for e in exutoires),
        key=lambda ch: -sum(graphe.edges[a, b]["longueur"] for a, b in pairwise(ch)),
    )
    par_code = gravitaire.set_index("code")
    retenus = []
    for chemin in chemins:
        codes = [graphe.edges[a, b]["code"] for a, b in pairwise(chemin)]
        troncons = par_code.loc[codes].reset_index()
        troncons["longueur"] = troncons.geometry.length
        if troncons["longueur"].sum() < LONGUEUR_MIN_M:
            break
        troncons["debut"] = troncons["longueur"].cumsum() - troncons["longueur"]
        retenus.append(Collecteur(reseau, len(retenus) + 1, chemin, troncons))
        if len(retenus) == nombre:
            break
    return retenus


def _description_aval(patrimoine: Patrimoine, code: str) -> str:
    """Nature du point aval : ouvrage de rejet, raccordement ou limite du secteur étudié."""
    ouvrages = patrimoine.ouvrages.set_index("code")
    if code in ouvrages.index:
        return ouvrages.loc[code, "libelle_type"].lower()
    suite = patrimoine.canalisations[patrimoine.canalisations.code_amont == code]
    if len(suite):
        suivante = suite.iloc[0]
        if pd.isna(suivante["code_aval"]):
            return f"profil arrêté : {suivante['code']} n'a pas de regard aval"
        return f"suite par {suivante['code']} ({suivante['type_reseau']})"
    return "regard en limite de secteur, le réseau se poursuit au-delà"


def _decouper(collecteur: Collecteur) -> list[pd.DataFrame]:
    """Planches successives : chaque planche porte des tronçons entiers."""
    limite = LARGEUR_DESSIN_MM * ECHELLES_LONGUEUR[0] / 1000
    planches, courante, longueur = [], [], 0.0
    for _, t in collecteur.troncons.iterrows():
        if courante and longueur + t["longueur"] > limite:
            planches.append(pd.DataFrame(courante))
            courante, longueur = [], 0.0
        courante.append(t)
        longueur += t["longueur"]
    planches.append(pd.DataFrame(courante))
    return planches


def _echelle(etendue_m: float, echelles: tuple[int, ...], place_mm: float) -> int:
    """Plus grande échelle (dénominateur le plus petit) qui fait tenir l'étendue."""
    for denominateur in echelles:
        if etendue_m * 1000 / denominateur <= place_mm:
            return denominateur
    return echelles[-1]


def _fr(valeur: float | None, decimales: int = 2) -> str:
    if valeur is None or (isinstance(valeur, float) and math.isnan(valeur)):
        return "?"
    return f"{valeur:.{decimales}f}".replace(".", ",")


def _profil_tn(troncons: pd.DataFrame, mnt: Mnt) -> tuple[np.ndarray, np.ndarray]:
    """Terrain naturel échantillonné tous les mètres le long des tronçons (MNT RGE ALTI)."""
    distances, altitudes = [], []
    for _, t in troncons.iterrows():
        abscisses = np.append(np.arange(0, t["longueur"], PAS_TN_M), t["longueur"])
        points = [t.geometry.interpolate(a) for a in abscisses]
        altitudes.append(mnt.altitude([p.x for p in points], [p.y for p in points]))
        distances.append(t["debut"] + abscisses)
    return np.concatenate(distances), np.concatenate(altitudes)


def _dessiner_planche(
    pdf: PdfPages,
    patrimoine: Patrimoine,
    collecteur: Collecteur,
    troncons: pd.DataFrame,
    noeuds: pd.DataFrame,
    mnt: Mnt,
    planche: int,
    nb_planches: int,
    couverture_min: float,
) -> dict[str, float]:
    """Dessine une planche A3 : profil à l'échelle, guitare et cartouche.

    Renvoie le nombre de tronçons en contre-pente et la longueur à couverture insuffisante.
    """
    style = RESEAUX[collecteur.reseau]
    d0 = float(troncons["debut"].iloc[0])
    d1 = float(troncons["debut"].iloc[-1] + troncons["longueur"].iloc[-1])
    codes = [troncons["code_amont"].iloc[0], *troncons["code_aval"]]
    regards = noeuds.loc[codes]
    abscisses = [d0, *(troncons["debut"] + troncons["longueur"])]
    dist_tn, z_tn = _profil_tn(troncons, mnt)

    fils = pd.concat([troncons["fe_amont"], troncons["fe_aval"]]).dropna()
    bas = min(fils.min() if len(fils) else np.nanmin(z_tn) - 3, regards["z_radier"].min()) - 0.5
    haut = max(np.nanmax(z_tn), regards["z_tn"].max()) + 0.5
    ech_l = _echelle(d1 - d0, ECHELLES_LONGUEUR, LARGEUR_DESSIN_MM)
    ech_z = _echelle(haut - bas, ECHELLES_ALTITUDE, HAUTEUR_DESSIN_MM - 10)
    etendue = HAUTEUR_DESSIN_MM * ech_z / 1000
    # Plan de comparaison arrondi au mètre, le dessin centré verticalement dans son cadre.
    plan_comparaison = math.floor(bas - (etendue - (haut - bas)) / 2)
    largeur_mm = (d1 - d0) * 1000 / ech_l

    fig = plt.figure(figsize=A3)
    gauche, bas_dessin = 40 * MM / A3[0], 120 * MM / A3[1]
    ax = fig.add_axes((gauche, bas_dessin, largeur_mm * MM / A3[0], HAUTEUR_DESSIN_MM * MM / A3[1]))
    ax.set_xlim(d0, d1)
    ax.set_ylim(plan_comparaison, plan_comparaison + etendue)
    ax.plot(dist_tn, z_tn, color="#4d4d4d", lw=0.8)
    # Couverture le long de la conduite, entre les regards : le contrôle ponctuel
    # TOPO_COUVERTURE ne la voit qu'aux nœuds.
    connus = troncons.dropna(subset=["fe_amont", "fe_aval"])
    generatrice = (
        np.interp(
            dist_tn,
            np.ravel(list(zip(connus["debut"], connus["debut"] + connus["longueur"], strict=True))),
            np.ravel(
                list(
                    zip(
                        connus["fe_amont"] + connus["diametre_mm"].fillna(0) / 1000,
                        connus["fe_aval"] + connus["diametre_mm"].fillna(0) / 1000,
                        strict=True,
                    )
                )
            ),
        )
        if len(connus)
        else np.full_like(z_tn, np.nan)
    )
    faible = (z_tn - generatrice) < couverture_min
    ax.plot(
        dist_tn,
        np.where(faible, z_tn, np.nan),
        color=GRAVITES["MAJEURE"],
        lw=2.4,
        solid_capstyle="butt",
    )
    pas = np.diff(dist_tn)
    longueur_faible = float(pas[faible[1:] & faible[:-1]].sum())
    ax.grid(axis="y", color="#e7e7e7", lw=0.5)
    ax.set_axisbelow(True)
    for cote in ("top", "right"):
        ax.spines[cote].set_visible(False)
    ax.tick_params(labelsize=7, colors="#666666")
    ax.set_ylabel("Altitude NGF-IGN69 (m)", fontsize=7, color="#666666")
    ax.set_xticks([])

    contre_pente = 0
    for _, t in troncons.iterrows():
        xa, xb = t["debut"], t["debut"] + t["longueur"]
        za, zb = t["fe_amont"], t["fe_aval"]
        if pd.isna(za) or pd.isna(zb):
            # Fil d'eau inconnu : tracé indicatif entre les radiers des regards.
            za = regards.loc[t["code_amont"], "z_radier"] if pd.isna(za) else za
            zb = regards.loc[t["code_aval"], "z_radier"] if pd.isna(zb) else zb
            ax.plot([xa, xb], [za, zb], color="#999999", lw=1, ls=(0, (2, 2)))
            ax.text(
                (xa + xb) / 2,
                (za + zb) / 2 - 0.3,
                "fil d'eau non renseigné",
                fontsize=6,
                ha="center",
                va="top",
                color="#666666",
            )
            continue
        couleur = GRAVITES["BLOQUANTE"] if zb > za else style.couleur
        contre_pente += int(zb > za)
        dn = (t["diametre_mm"] or 0) / 1000
        ax.fill_between([xa, xb], [za, zb], [za + dn, zb + dn], color=couleur, alpha=0.15, lw=0)
        ax.plot([xa, xb], [za, zb], color=couleur, lw=1.2, ls=TRAITS_MATPLOTLIB[style.trait])
        ax.plot([xa, xb], [za + dn, zb + dn], color=couleur, lw=0.6)
        if zb > za:
            ax.annotate(
                "contre-pente",
                ((xa + xb) / 2, (za + zb) / 2 + dn),
                xytext=(0, 10),
                textcoords="offset points",
                fontsize=6,
                ha="center",
                color="#191919",
                arrowprops={"arrowstyle": "-", "lw": 0.5},
            )
    demi_largeur = 0.8 * ech_l / 1000
    for x, (_, r) in zip(abscisses, regards.iterrows(), strict=True):
        if pd.notna(r["z_tn"]) and pd.notna(r["z_radier"]):
            ax.add_patch(
                plt.Rectangle(
                    (x - demi_largeur, r["z_radier"]),
                    2 * demi_largeur,
                    r["z_tn"] - r["z_radier"],
                    facecolor="white",
                    edgecolor="#191919",
                    lw=0.6,
                    zorder=3,
                    clip_on=False,
                )
            )

    # Guitare : une ligne de 8 mm par information, sous le profil.
    guitare = fig.add_axes((gauche, 20 * MM / A3[1], largeur_mm * MM / A3[0], 96 * MM / A3[1]))
    guitare.set_xlim(d0, d1)
    guitare.set_ylim(0, len(LIGNES_GUITARE))
    guitare.axis("off")
    for i, titre in enumerate(LIGNES_GUITARE):
        y = len(LIGNES_GUITARE) - i
        guitare.axhline(y, color="#c2c2c2", lw=0.5)
        fig.text(
            8 * MM / A3[0],
            (20 + (y - 0.5) * 12) * MM / A3[1],
            titre,
            fontsize=6.5,
            va="center",
            color="#191919",
        )
    guitare.axhline(0, color="#c2c2c2", lw=0.5)
    for x, (code, r) in zip(abscisses, regards.iterrows(), strict=True):
        guitare.axvline(x, ymin=2 / 8, ymax=1, color="#e7e7e7", lw=0.4)
        valeurs = (
            code,
            _fr(r["z_tn"]),
            _fr(r["z_radier"]),
            _fr(r["z_tn"] - r["z_radier"]),
            None,
            _fr(x, 1),
        )
        for i, texte in enumerate(valeurs):
            if texte is not None:
                guitare.text(
                    x,
                    len(LIGNES_GUITARE) - i - 0.5,
                    texte,
                    rotation=90,
                    fontsize=5.5,
                    ha="center",
                    va="center",
                    color="#191919",
                )
    for _, t in troncons.iterrows():
        milieu = t["debut"] + t["longueur"] / 2
        pente = (t["fe_amont"] - t["fe_aval"]) / t["longueur"] * 100
        lignes = {
            4: _fr(t["longueur"], 1),
            6: _fr(pente),
            7: f"{t['materiau']} Ø{int(t['diametre_mm'] or 0)}",
        }
        for i, texte in lignes.items():
            guitare.text(
                milieu,
                len(LIGNES_GUITARE) - i - 0.5,
                texte,
                fontsize=5.5,
                ha="center",
                va="center",
                color="#191919",
            )

    aval = _description_aval(patrimoine, collecteur.noeuds[-1])
    fig.text(
        8 * MM / A3[0],
        285 * MM / A3[1],
        f"Profil en long : {collecteur.titre} ({aval})",
        fontsize=12,
        color="#191919",
        va="top",
    )
    fig.text(
        8 * MM / A3[0],
        278 * MM / A3[1],
        f"{style.libelle}. Planche {planche}/{nb_planches}. Échelles : longueurs 1/{ech_l}, "
        f"altitudes 1/{ech_z}. Plan de comparaison {plan_comparaison} m NGF-IGN69.",
        fontsize=8,
        color="#666666",
        va="top",
    )
    legende = (
        "Trait épais : fil d'eau. Trait fin : génératrice supérieure. Trait gris : "
        "terrain naturel (MNT RGE ALTI 1 m). Rectangles : regards, du radier au tampon."
    )
    if contre_pente:
        legende += " En rouge : tronçon en contre-pente (contrôle HYD_CONTRE_PENTE)."
    if longueur_faible > 0:
        legende += (
            f" En orange : couverture inférieure à {_fr(couverture_min)} m "
            f"({_fr(longueur_faible, 0)} m sur la planche)."
        )
    fig.text(8 * MM / A3[0], 272 * MM / A3[1], legende, fontsize=7, color="#666666", va="top")
    fig.text(
        412 * MM / A3[0],
        8 * MM / A3[1],
        "HydroSIG Open. Réseau fictif sur fond réel (Saint-Grégoire, 35). "
        "RGF93 Lambert 93, NGF-IGN69.",
        fontsize=6.5,
        color="#666666",
        ha="right",
    )
    pdf.savefig(fig)
    plt.close(fig)
    return {"contre_pentes": contre_pente, "couverture_faible_m": longueur_faible}


def dessiner_profils(
    patrimoine: Patrimoine,
    mnt: Mnt,
    dossier: Path,
    nombres: dict[str, int],
    couverture_min: float,
) -> dict[str, dict]:
    """Un PDF de profils en long par réseau gravitaire ; renvoie le bilan par réseau."""
    dossier.mkdir(parents=True, exist_ok=True)
    noeuds = patrimoine.noeuds()
    bilan = {}
    for reseau, nombre in nombres.items():
        retenus = collecteurs(patrimoine, reseau, nombre)
        fichier = dossier / f"profils_en_long_{reseau}.pdf"
        pages, details = 0, []
        metadonnees = {"Title": f"Profils en long {reseau}", "Author": "HydroSIG Open"}
        with PdfPages(fichier, metadata=metadonnees) as pdf:
            for collecteur in retenus:
                planches = _decouper(collecteur)
                cumul = {"contre_pentes": 0, "couverture_faible_m": 0.0}
                for i, troncons in enumerate(planches, start=1):
                    resultat = _dessiner_planche(
                        pdf,
                        patrimoine,
                        collecteur,
                        troncons,
                        noeuds,
                        mnt,
                        i,
                        len(planches),
                        couverture_min,
                    )
                    for cle, valeur in resultat.items():
                        cumul[cle] += valeur
                pages += len(planches)
                details.append(
                    {
                        "titre": collecteur.titre,
                        "aval": _description_aval(patrimoine, collecteur.noeuds[-1]),
                        "troncons": len(collecteur.troncons),
                        "longueur_m": round(collecteur.longueur, 1),
                        "planches": len(planches),
                        "contre_pentes": cumul["contre_pentes"],
                        "couverture_faible_m": round(cumul["couverture_faible_m"], 1),
                    }
                )
        bilan[reseau] = {"fichier": fichier.name, "pages": pages, "collecteurs": details}
        journal.info(
            "Profils en long %s : %d collecteurs, %d planches", reseau, len(retenus), pages
        )
    return bilan
