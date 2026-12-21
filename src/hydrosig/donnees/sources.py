"""Lecture des données du secteur (extrait figé ou téléchargement récent) et du MNT."""

from __future__ import annotations

import json
import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.windows import from_bounds
from shapely.geometry import box

from hydrosig.donnees.configuration import Configuration
from hydrosig.donnees.telechargement import DOSSIER_BRUT, DOSSIER_FIGE, empreinte

journal = logging.getLogger(__name__)

COUCHES = ("voirie", "bati", "hydrographie", "parcelles", "commune", "emprise")


class Mnt:
    """Modèle numérique de terrain, interrogé par interpolation bilinéaire."""

    def __init__(self, chemin: Path) -> None:
        with rasterio.open(chemin) as src:
            self.valeurs = src.read(1).astype("float64")
            self.transformation = src.transform
            self.nodata = src.nodata
        self.valeurs[self.valeurs == self.nodata] = np.nan
        if self.transformation.b or self.transformation.d:
            raise ValueError(f"MNT avec rotation non pris en charge : {chemin.name}")
        self.resolution = self.transformation.a

    def altitude(self, x, y) -> np.ndarray:
        """Altitude NGF-IGN69 aux points (x, y), interpolée entre les quatre pixels voisins."""
        x, y = np.atleast_1d(np.asarray(x, dtype=float)), np.atleast_1d(np.asarray(y, dtype=float))
        t = self.transformation
        # Grille nord en haut sans rotation ; les valeurs sont au centre des pixels.
        col = (x - t.c) / t.a - 0.5
        lig = (y - t.f) / t.e - 0.5
        c0, l0 = np.floor(col).astype(int), np.floor(lig).astype(int)
        hauteur, largeur = self.valeurs.shape
        if (
            (c0 < 0).any()
            or (l0 < 0).any()
            or (c0 + 1 >= largeur).any()
            or (l0 + 1 >= hauteur).any()
        ):
            raise ValueError("Point hors de l'emprise du MNT")
        dc, dl = col - c0, lig - l0
        v = self.valeurs
        z = (
            v[l0, c0] * (1 - dc) * (1 - dl)
            + v[l0, c0 + 1] * dc * (1 - dl)
            + v[l0 + 1, c0] * (1 - dc) * dl
            + v[l0 + 1, c0 + 1] * dc * dl
        )
        if np.isnan(z).any():
            raise ValueError("Altitude absente du MNT en au moins un point")
        return z


@dataclass
class DonneesSecteur:
    """Données de référence du secteur, en Lambert 93."""

    voirie: gpd.GeoDataFrame
    bati: gpd.GeoDataFrame
    hydrographie: gpd.GeoDataFrame
    parcelles: gpd.GeoDataFrame
    commune: gpd.GeoDataFrame
    emprise: gpd.GeoDataFrame
    mnt: Mnt
    dossier: Path


def dossier_source(origine: str) -> Path:
    """Dossier des données : « fige » (par défaut, reproductible) ou « brut » (téléchargé)."""
    dossier = {"fige": DOSSIER_FIGE, "brut": DOSSIER_BRUT}[origine]
    if not (dossier / "secteur.gpkg").exists():
        conseil = "make telecharger" if origine == "brut" else "restaurez 03_donnees/extrait_fige"
        raise FileNotFoundError(f"Données absentes dans {dossier} : {conseil}")
    return dossier


def charger_secteur(origine: str = "fige") -> DonneesSecteur:
    """Charge les couches du secteur et le MNT."""
    dossier = dossier_source(origine)
    gpkg = dossier / "secteur.gpkg"
    couches = {nom: gpd.read_file(gpkg, layer=nom) for nom in COUCHES}
    journal.info("Données lues dans %s", dossier)
    return DonneesSecteur(**couches, mnt=Mnt(dossier / "mnt.tif"), dossier=dossier)


def figer_extrait(
    config: Configuration, source: Path = DOSSIER_BRUT, cible: Path = DOSSIER_FIGE
) -> None:
    """Copie le dernier téléchargement dans l'extrait figé versionné, recoupé au plus juste.

    L'extrait figé garantit qu'une même graine produit le même réseau partout,
    y compris hors connexion et en intégration continue.
    """
    if not (source / "manifeste.json").exists():
        raise FileNotFoundError("Aucun téléchargement à figer : lancez « make telecharger »")
    cible.mkdir(parents=True, exist_ok=True)
    xmin, ymin, xmax, ymax = config.emprise_secteur
    marge = box(xmin - 50, ymin - 50, xmax + 50, ymax + 50)
    gpkg = cible / "secteur.gpkg"
    gpkg.unlink(missing_ok=True)
    nombres: dict[str, int] = {}
    for nom in COUCHES:
        gdf = gpd.read_file(source / "secteur.gpkg", layer=nom)
        if nom in ("voirie", "hydrographie"):
            gdf = gdf.clip(marge).explode(index_parts=False)
            gdf = gdf[gdf.geom_type == "LineString"]
        elif nom in ("bati", "parcelles"):
            gdf = gdf[gdf.intersects(marge)]
        gdf.reset_index(drop=True).to_file(gpkg, layer=nom, driver="GPKG")
        nombres[f"secteur.gpkg:{nom}"] = len(gdf)

    with rasterio.open(source / "mnt.tif") as src:
        fenetre = from_bounds(xmin - 50, ymin - 50, xmax + 50, ymax + 50, src.transform)
        valeurs = src.read(1, window=fenetre)
        profil = src.profile | {
            "width": valeurs.shape[1],
            "height": valeurs.shape[0],
            "transform": src.window_transform(fenetre),
        }
    with rasterio.open(cible / "mnt.tif", "w", **profil) as dst:
        dst.write(valeurs, 1)
    nombres["mnt.tif"] = int(valeurs.size)

    manifeste = json.loads((source / "manifeste.json").read_text(encoding="utf-8"))
    for entree in manifeste:
        fichier = entree["fichier"].split(":")[0]
        entree["sha256"] = empreinte(cible / fichier)
        entree["nb_objets"] = nombres[entree["fichier"]]
        entree["remarque"] = (entree.get("remarque") + " ; " if entree.get("remarque") else "") + (
            "extrait figé recoupé sur l'emprise du secteur avec une marge de 50 m"
        )
    (cible / "manifeste.json").write_text(
        json.dumps(manifeste, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    shutil.copy(source / "manifeste.json", cible / "manifeste_telechargement.json")
    journal.info("Extrait figé écrit dans %s", cible)
