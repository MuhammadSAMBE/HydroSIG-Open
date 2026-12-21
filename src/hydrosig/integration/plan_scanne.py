"""Géoréférencement d'un plan scanné par transformation affine sur points de calage.

La transformation affine (six paramètres) absorbe la rotation du scan, l'échelle
différente en X et en Y d'un papier qui a travaillé, et une légère obliquité.
Elle est estimée par moindres carrés ; les résidus de chaque point sont publiés
dans le rapport pour repérer un point mal pointé.
"""

from __future__ import annotations

import csv
import logging
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import psycopg
import rasterio
from PIL import Image
from rasterio.transform import Affine, from_origin
from rasterio.warp import Resampling, reproject
from shapely.geometry import Polygon

from hydrosig.config import SRID_LAMBERT93
from hydrosig.integration.lots import clore_lot, ouvrir_lot

journal = logging.getLogger(__name__)


@dataclass
class Calage:
    """Résultat d'un calage affine."""

    transformation: Affine
    points: list[dict]
    rms_m: float
    echelle_m_par_pixel: tuple[float, float]
    rotation_deg: float

    @property
    def residu_max_m(self) -> float:
        return max(p["residu_m"] for p in self.points)


def lire_points(chemin: Path) -> list[dict]:
    """Points de calage : nom, colonne et ligne dans l'image, X et Y en Lambert 93."""
    with chemin.open(encoding="utf-8-sig", newline="") as flux:
        lecteur = csv.DictReader(flux, delimiter=";")
        attendues = {"point", "colonne", "ligne", "x", "y"}
        if not attendues <= set(lecteur.fieldnames or []):
            raise ValueError(f"{chemin.name} : colonnes attendues {sorted(attendues)}")
        return [
            {
                "point": ligne["point"],
                "colonne": float(ligne["colonne"]),
                "ligne": float(ligne["ligne"]),
                "x": float(ligne["x"]),
                "y": float(ligne["y"]),
            }
            for ligne in lecteur
        ]


def caler(points: list[dict], points_min: int = 4) -> Calage:
    """Estime X = a.col + b.lig + c et Y = d.col + e.lig + f par moindres carrés."""
    if len(points) < points_min:
        raise ValueError(
            f"{len(points)} points de calage : il en faut au moins {points_min} "
            "pour estimer la transformation et contrôler les résidus"
        )
    a_mat = np.array([[p["colonne"], p["ligne"], 1.0] for p in points])
    xy = np.array([[p["x"], p["y"]] for p in points])
    coef, *_ = np.linalg.lstsq(a_mat, xy, rcond=None)
    (a, d), (b, e), (c, f) = coef
    estime = a_mat @ coef
    residus = np.hypot(*(estime - xy).T)
    for p, r, (xe, ye) in zip(points, residus, estime, strict=True):
        p["x_calcule"], p["y_calcule"], p["residu_m"] = float(xe), float(ye), float(r)
    # Avec quatre points ou plus, la RMS se calcule sur les degrés de liberté restants.
    ddl = max(2 * len(points) - 6, 1)
    rms = float(math.sqrt((residus**2).sum() / ddl))
    return Calage(
        Affine(a, b, c, d, e, f),
        points,
        rms,
        (math.hypot(a, d), math.hypot(b, e)),
        math.degrees(math.atan2(d, a)),
    )


def ecrire_geotiff(image: Path, calage: Calage, sortie: Path) -> Polygon:
    """Écrit le scan en GeoTIFF Lambert 93, nord en haut, et renvoie son emprise.

    Le scan est rééchantillonné (bilinéaire) sur une grille alignée sur les axes :
    une géotransformation tournée s'affiche mal dans beaucoup de logiciels et sur le web.
    """
    with Image.open(image) as img:
        # 0 est réservé à l'extérieur du plan (nodata).
        tableau = np.clip(np.asarray(img.convert("L")), 1, 255).astype("uint8")
    hauteur, largeur = tableau.shape
    t = calage.transformation
    emprise = Polygon([t @ (0, 0), t @ (largeur, 0), t @ (largeur, hauteur), t @ (0, hauteur)])
    xmin, ymin, xmax, ymax = emprise.bounds
    pas = sum(calage.echelle_m_par_pixel) / 2
    largeur_sortie, hauteur_sortie = math.ceil((xmax - xmin) / pas), math.ceil((ymax - ymin) / pas)
    grille = np.zeros((hauteur_sortie, largeur_sortie), dtype="uint8")
    transformation_sortie = from_origin(xmin, ymax, pas, pas)
    crs = f"EPSG:{SRID_LAMBERT93}"
    reproject(
        tableau,
        grille,
        src_transform=t,
        src_crs=crs,
        src_nodata=0,
        dst_transform=transformation_sortie,
        dst_crs=crs,
        dst_nodata=0,
        resampling=Resampling.bilinear,
    )
    sortie.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        sortie,
        "w",
        driver="GTiff",
        width=largeur_sortie,
        height=hauteur_sortie,
        count=1,
        dtype="uint8",
        crs=crs,
        transform=transformation_sortie,
        nodata=0,
        compress="deflate",
    ) as dst:
        dst.write(grille, 1)
    return emprise


def integrer_plan(
    conn: psycopg.Connection, image: Path, points_calage: Path, dossier: Path, p: dict
) -> dict:
    """Cale le plan, écrit le GeoTIFF et l'inscrit dans terrain.plan_scanne."""
    bilan: dict = {"fichier": image.name}
    with conn.transaction(), conn.cursor() as cur:
        id_lot = ouvrir_lot(cur, "RASTER", image)
        if id_lot is None:
            bilan["ignore"] = True
            return bilan
        points = lire_points(points_calage)
        calage = caler(points, p["points_min"])
        bilan.update(
            {
                "rms_m": round(calage.rms_m, 3),
                "residu_max_m": round(calage.residu_max_m, 3),
                "echelle_m_par_pixel": [round(v, 4) for v in calage.echelle_m_par_pixel],
                "rotation_deg": round(calage.rotation_deg, 2),
                "points": points,
            }
        )
        if calage.rms_m > p["rms_max_m"]:
            # L'exception annule la transaction : le lot pourra être repris après correction.
            raise ValueError(
                f"Calage refusé : RMS {calage.rms_m:.2f} m > {p['rms_max_m']} m. "
                f"Résidu maximal {calage.residu_max_m:.2f} m, revoir les points de calage."
            )
        sortie = dossier / f"{image.stem.removesuffix('_scan')}_georef.tif"
        emprise = ecrire_geotiff(image, calage, sortie)
        cur.execute(
            """
            INSERT INTO terrain.plan_scanne (id_lot, nb_points_calage, transformation, rms_m,
                fichier_geotiff, emprise)
            VALUES (%s, %s, %s, %s, %s, ST_GeomFromText(%s, 2154))
            """,
            (
                id_lot,
                len(points),
                "affine (6 paramètres, moindres carrés)",
                round(calage.rms_m, 3),
                sortie.name,
                emprise.wkt,
            ),
        )
        clore_lot(cur, id_lot, 1, 1, 0)
        bilan["geotiff"] = sortie.name
    journal.info(
        "Plan %s calé : RMS %.2f m sur %d points, rotation %.2f°",
        image.name,
        calage.rms_m,
        len(points),
        calage.rotation_deg,
    )
    return bilan
