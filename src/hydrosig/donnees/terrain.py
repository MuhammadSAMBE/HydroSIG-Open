"""Faux livrables de terrain : relevés topographiques CSV, récolements DXF, plan papier scanné.

Tous sont tirés du réseau de vérité, avec le bruit d'un levé réel : les comparer à
la base existante fait ressortir les imprécisions et les erreurs de la base.
"""

from __future__ import annotations

import csv
import logging
import math
from datetime import date, timedelta
from pathlib import Path

import ezdxf
import matplotlib
import numpy as np
import pandas as pd
from PIL import Image, ImageFilter

from hydrosig.donnees.degradation import ResultatDegradation
from hydrosig.donnees.generateur import Reseau

matplotlib.use("Agg")
import matplotlib.pyplot as plt

journal = logging.getLogger(__name__)

SIGMA_GNSS_XY = 0.015
SIGMA_GNSS_Z = 0.02
DEBUT_CAMPAGNE = date(2026, 11, 16)


def ecrire_releves(
    verite: Reseau, resultat: ResultatDegradation, dossier: Path, graine: int
) -> list[Path]:
    """Relevés GNSS des regards du bourg, en plusieurs fichiers journaliers (séparateur « ; »).

    Le topographe note le numéro du regard quand la plaque est lisible (environ 70 % des cas).
    Quelques points ne correspondent à aucun regard connu (regards non répertoriés).
    """
    rng = np.random.default_rng(graine + 2)
    noeuds = verite.noeuds.set_index("code")
    leves = noeuds.loc[resultat.regards_leves]
    decales = set(
        resultat.erreurs.loc[resultat.erreurs["type_erreur"] == "DECALAGE_XY", "code_objet"]
    )
    lignes = []
    for code, n in leves.iterrows():
        lisible = code in decales or rng.random() < 0.7
        z = n["z_tn"] + rng.normal(0, SIGMA_GNSS_Z)
        profondeur = (
            None if pd.isna(n["z_radier"]) else n["z_tn"] - n["z_radier"] + rng.normal(0, 0.02)
        )
        lignes.append(
            {
                "code_objet": code if lisible else "",
                "x": n.geometry.x + rng.normal(0, SIGMA_GNSS_XY),
                "y": n.geometry.y + rng.normal(0, SIGMA_GNSS_XY),
                "z": z,
                "profondeur": profondeur,
                "precision_xy": abs(rng.normal(0.015, 0.004)),
                "precision_z": abs(rng.normal(0.02, 0.005)),
            }
        )
    # Regards trouvés sur le terrain mais absents de la base : à 15 m au moins de tout regard connu.
    connus = np.array([(p.x, p.y) for p in noeuds.geometry])
    ajoutes = 0
    while ajoutes < 6:
        base = leves.iloc[int(rng.integers(len(leves)))].geometry
        x, y = base.x + rng.uniform(-40, 40), base.y + rng.uniform(-40, 40)
        if np.min(np.hypot(connus[:, 0] - x, connus[:, 1] - y)) > 15:
            lignes.append(
                {
                    "code_objet": "",
                    "x": x,
                    "y": y,
                    "z": 40.0 + rng.normal(0, 1),
                    "profondeur": 1.6,
                    "precision_xy": 0.015,
                    "precision_z": 0.02,
                }
            )
            ajoutes += 1
    # Deux points en solution GNSS flottante : précision insuffisante, à rejeter.
    for i in rng.choice(len(leves), 2, replace=False):
        lignes[int(i)]["precision_xy"] = 0.85

    ordre = rng.permutation(len(lignes))
    fichiers = []
    for jour, bloc in enumerate(np.array_split(ordre, 3)):
        fichier = (
            dossier / f"releves_gnss_{(DEBUT_CAMPAGNE + timedelta(days=jour)).isoformat()}.csv"
        )
        with fichier.open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f, delimiter=";")
            ecrivain.writerow(
                [
                    "matricule",
                    "code_objet",
                    "x",
                    "y",
                    "z",
                    "profondeur",
                    "precision_xy",
                    "precision_z",
                    "date_leve",
                ]
            )
            for k, i in enumerate(bloc, start=1):
                ligne = lignes[int(i)]
                ecrivain.writerow(
                    [
                        f"P{jour + 1}{k:04d}",
                        ligne["code_objet"],
                        f"{ligne['x']:.3f}",
                        f"{ligne['y']:.3f}",
                        f"{ligne['z']:.3f}",
                        "" if ligne["profondeur"] is None else f"{ligne['profondeur']:.2f}",
                        f"{ligne['precision_xy']:.3f}",
                        f"{ligne['precision_z']:.3f}",
                        (DEBUT_CAMPAGNE + timedelta(days=jour)).isoformat(),
                    ]
                )
        fichiers.append(fichier)
    journal.info("Relevés : %d points dans %d fichiers", len(lignes), len(fichiers))
    return fichiers


def ecrire_recolements(verite: Reseau, resultat: ResultatDegradation, dossier: Path) -> list[Path]:
    """Plans de récolement DXF des antennes neuves, au format d'une entreprise de travaux.

    Calques par réseau, regards en blocs avec attributs, canalisations en polylignes
    avec étiquette et données étendues (XDATA) reprenant matériau, diamètre et fils d'eau.
    Le cartouche (propriétés du dessin) donne l'entreprise, la date de réception et le
    système de coordonnées.
    """
    fichiers = []
    noeuds = verite.noeuds.set_index("code")
    canal = verite.canalisations.set_index("code")
    branchements = verite.branchements.set_index("code")
    for reseau, retenu in sorted(resultat.retenus_recolement.items()):
        doc = ezdxf.new("R2013", setup=True)
        doc.units = ezdxf.units.M
        doc.appids.add("HYDROSIG")
        annee = int(canal.loc[retenu["canalisations"], "annee_pose"].max())
        for cle, valeur in (
            ("ENTREPRISE", "Entreprise de travaux fictive"),
            ("DATE_RECEPTION", date(annee, 11, 15).isoformat()),
            ("SYSTEME_XY", "RGF93 / Lambert-93 (EPSG:2154)"),
            ("SYSTEME_Z", "NGF-IGN69"),
            ("CLASSE_PRECISION", "A"),
        ):
            doc.header.custom_vars.append(cle, valeur)
        couleur = {"EU": 1, "EP": 5}[reseau]
        for calque in ("CANALISATION", "REGARD", "BRANCHEMENT", "TEXTE"):
            doc.layers.add(f"{reseau}_{calque}", color=couleur if calque != "TEXTE" else 7)
        bloc = doc.blocks.new(name="REGARD")
        bloc.add_circle((0, 0), radius=0.5)
        bloc.add_line((-0.35, -0.35), (0.35, 0.35))
        for i, etiquette in enumerate(("NUMERO", "TYPE", "ZTN", "ZRADIER")):
            bloc.add_attdef(etiquette, insert=(0.8, 0.6 - i * 0.7), dxfattribs={"height": 0.5})
        msp = doc.modelspace()

        codes_noeuds = [*retenu["noeuds"], retenu["raccordement"]]
        for code in codes_noeuds:
            n = noeuds.loc[code]
            insertion = msp.add_blockref(
                "REGARD", (n.geometry.x, n.geometry.y), dxfattribs={"layer": f"{reseau}_REGARD"}
            )
            insertion.add_auto_attribs(
                {
                    "NUMERO": code,
                    "TYPE": n["type_regard"],
                    "ZTN": f"{n['z_tn']:.2f}",
                    "ZRADIER": f"{n['z_radier']:.2f}",
                }
            )
        for code in retenu["canalisations"]:
            c = canal.loc[code]
            ligne = msp.add_lwpolyline(
                list(c.geometry.coords), dxfattribs={"layer": f"{reseau}_CANALISATION"}
            )
            ligne.set_xdata(
                "HYDROSIG",
                [
                    (1000, code),
                    (1000, c["materiau"]),
                    (1070, int(c["diametre_mm"])),
                    (1040, float(c["fe_amont"])),
                    (1040, float(c["fe_aval"])),
                    (1000, c["code_amont"]),
                    (1000, c["code_aval"]),
                    (1070, int(c["annee_pose"])),
                ],
            )
            pente = (c["fe_amont"] - c["fe_aval"]) / c.geometry.length * 100
            milieu = c.geometry.interpolate(0.5, normalized=True)
            (x0, y0), (x1, y1) = c.geometry.coords[0], c.geometry.coords[-1]
            msp.add_text(
                f"{c['materiau']} Ø{int(c['diametre_mm'])} i={pente:.2f}%".replace(".", ","),
                height=0.8,
                rotation=math.degrees(math.atan2(y1 - y0, x1 - x0)),
                dxfattribs={"layer": f"{reseau}_TEXTE"},
            ).set_placement((milieu.x, milieu.y + 1))
        for code in retenu["branchements"]:
            b = branchements.loc[code]
            ligne = msp.add_lwpolyline(
                list(b.geometry.coords), dxfattribs={"layer": f"{reseau}_BRANCHEMENT"}
            )
            ligne.set_xdata(
                "HYDROSIG",
                [
                    (1000, code),
                    (1000, b["materiau"]),
                    (1070, int(b["diametre_mm"])),
                    (1000, b["id_parcelle"]),
                    (1070, int(b["annee_pose"])),
                ],
            )
        msp.add_text(
            f"Récolement {reseau} - travaux d'extension - zone d'activités (données fictives)",
            height=2.0,
            dxfattribs={"layer": f"{reseau}_TEXTE"},
        ).set_placement(
            (
                noeuds.loc[retenu["raccordement"]].geometry.x,
                noeuds.loc[retenu["raccordement"]].geometry.y - 15,
            )
        )
        fichier = dossier / f"recolement_{reseau.lower()}_extension_za.dxf"
        doc.saveas(fichier)
        fichiers.append(fichier)
    journal.info("Récolements DXF : %d fichiers", len(fichiers))
    return fichiers


def ecrire_plan_scanne(verite: Reseau, donnees, dossier: Path, graine: int) -> tuple[Path, Path]:
    """Ancien plan papier du réseau AEP du bourg, scanné de travers, et ses points de calage.

    Le plan est dessiné en coordonnées réelles, puis l'image est tournée et bruitée
    comme un scan. Les points de calage sont des carrefours identifiables, pointés
    à quelques pixels près comme le ferait un opérateur.
    """
    rng = np.random.default_rng(graine + 3)
    emprise = (351750, 6793800, 352250, 6794250)  # 500 m x 450 m autour de l'église
    largeur_px, hauteur_px = 2000, 1800  # 0,25 m par pixel
    fig = plt.figure(figsize=(largeur_px / 100, hauteur_px / 100), dpi=100)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(emprise[0], emprise[2])
    ax.set_ylim(emprise[1], emprise[3])
    ax.set_facecolor("#f4efe1")
    ax.axis("off")
    from shapely.geometry import box

    cadre = box(*emprise)
    donnees.bati[donnees.bati.intersects(cadre)].plot(
        ax=ax, facecolor="none", edgecolor="#9a9a9a", linewidth=0.6
    )
    aep = verite.canalisations[
        (verite.canalisations["type_reseau"] == "AEP") & verite.canalisations.intersects(cadre)
    ]
    aep.plot(ax=ax, color="#1d3f8f", linewidth=2.2)
    for c in aep.itertuples():
        milieu = c.geometry.interpolate(0.5, normalized=True)
        if cadre.contains(milieu) and c.geometry.length > 40:
            ax.text(
                milieu.x,
                milieu.y + 3,
                f"Ø{c.diametre_mm} {c.materiau}",
                fontsize=9,
                color="#1d3f8f",
                ha="center",
            )
    ax.text(
        emprise[0] + 15,
        emprise[1] + 15,
        "COMMUNE DE SAINT-GRÉGOIRE (plan fictif)\n"
        "Réseau d'eau potable - Bourg\nÉchelle 1/2000 - 1978",
        fontsize=16,
        family="serif",
        bbox={"facecolor": "#f4efe1", "edgecolor": "black"},
    )
    chemin_brut = dossier / "_plan_brut.png"
    fig.savefig(chemin_brut, dpi=100, facecolor="#f4efe1")
    plt.close(fig)

    angle = float(rng.uniform(2.5, 4.0))
    image = Image.open(chemin_brut).convert("L")
    tournee = image.rotate(angle, expand=True, fillcolor=235, resample=Image.BICUBIC)
    tableau = np.asarray(tournee, dtype=float) + rng.normal(0, 6, (tournee.height, tournee.width))
    scan = Image.fromarray(np.clip(tableau, 0, 255).astype("uint8")).filter(
        ImageFilter.GaussianBlur(0.6)
    )
    chemin_scan = dossier / "plan_aep_bourg_1978_scan.png"
    scan.save(chemin_scan)
    chemin_brut.unlink()

    # Passage des coordonnées terrain aux pixels de l'image tournée (rotation autour du centre).
    def vers_pixel(x: float, y: float) -> tuple[float, float]:
        col = (x - emprise[0]) / (emprise[2] - emprise[0]) * largeur_px
        lig = (emprise[3] - y) / (emprise[3] - emprise[1]) * hauteur_px
        cx, cy = largeur_px / 2, hauteur_px / 2
        theta = math.radians(angle)
        # PIL tourne dans le sens trigonométrique ; l'axe des lignes pointe vers le bas.
        dx, dy = col - cx, lig - cy
        col2 = dx * math.cos(theta) + dy * math.sin(theta)
        lig2 = -dx * math.sin(theta) + dy * math.cos(theta)
        return col2 + tournee.width / 2, lig2 + tournee.height / 2

    vannes = verite.noeuds[
        (verite.noeuds["type_ouvrage"] == "VANNE") & verite.noeuds.within(box(*emprise).buffer(-40))
    ]
    choisis = vannes.iloc[np.sort(rng.choice(len(vannes), min(8, len(vannes)), replace=False))]
    chemin_calage = dossier / "plan_aep_bourg_1978_points_calage.csv"
    with chemin_calage.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.writer(f, delimiter=";")
        ecrivain.writerow(["point", "colonne", "ligne", "x", "y"])
        for k, v in enumerate(choisis.itertuples(), start=1):
            col, lig = vers_pixel(v.geometry.x, v.geometry.y)
            ecrivain.writerow(
                [
                    f"C{k}",
                    f"{col + rng.normal(0, 1.5):.1f}",
                    f"{lig + rng.normal(0, 1.5):.1f}",
                    f"{v.geometry.x:.2f}",
                    f"{v.geometry.y:.2f}",
                ]
            )
    journal.info("Plan scanné : %s (%d points de calage)", chemin_scan.name, len(choisis))
    return chemin_scan, chemin_calage
