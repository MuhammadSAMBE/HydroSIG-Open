"""Téléchargement des données ouvertes du secteur d'étude, avec cache et solutions de repli.

Chaque fichier téléchargé est inscrit dans un manifeste (source, date, licence,
empreinte SHA-256, nombre d'objets). Si une source est indisponible, on bascule
sur la source de repli, puis sur l'extrait figé livré avec le dépôt.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
import requests
from rasterio.transform import from_bounds
from shapely.geometry import box

from hydrosig.config import RACINE, SRID_LAMBERT93
from hydrosig.donnees.configuration import Configuration

journal = logging.getLogger(__name__)

DOSSIER_BRUT = RACINE / "03_donnees" / "brut"
DOSSIER_FIGE = RACINE / "03_donnees" / "extrait_fige"
AGENT = "HydroSIG-Open/0.1 (projet pédagogique open source)"
DELAI_S = 120


class SourceIndisponible(RuntimeError):
    """Une source distante n'a pas répondu correctement."""


@dataclass
class EntreeManifeste:
    fichier: str
    source: str
    url: str
    licence: str
    date: str
    sha256: str
    nb_objets: int
    remarque: str = ""


def empreinte(chemin: Path) -> str:
    """Empreinte SHA-256 d'un fichier."""
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def _get(url: str, params: dict | None = None, essais: int = 3) -> requests.Response:
    """Requête GET avec quelques nouvelles tentatives (services publics parfois lents)."""
    derniere_erreur: Exception | None = None
    for essai in range(1, essais + 1):
        try:
            reponse = requests.get(
                url, params=params, timeout=DELAI_S, headers={"User-Agent": AGENT}
            )
            if reponse.status_code == 200:
                return reponse
            derniere_erreur = SourceIndisponible(f"HTTP {reponse.status_code} sur {url}")
        except requests.RequestException as erreur:
            derniere_erreur = erreur
        journal.warning("Tentative %d/%d échouée : %s", essai, essais, derniere_erreur)
        time.sleep(2 * essai)
    raise SourceIndisponible(f"Source injoignable : {url} ({derniere_erreur})")


def telecharger_wfs(url: str, couche: str, emprise: tuple[float, ...]) -> gpd.GeoDataFrame:
    """Lit une couche WFS sur une emprise, page par page (5 000 objets au plus par page)."""
    pages = []
    debut = 0
    while True:
        params = {
            "SERVICE": "WFS",
            "VERSION": "2.0.0",
            "REQUEST": "GetFeature",
            "TYPENAMES": couche,
            "OUTPUTFORMAT": "application/json",
            "SRSNAME": f"EPSG:{SRID_LAMBERT93}",
            "BBOX": ",".join(str(v) for v in emprise) + f",urn:ogc:def:crs:EPSG::{SRID_LAMBERT93}",
            "COUNT": 5000,
            "STARTINDEX": debut,
        }
        donnees = _get(url, params).json()
        entites = donnees.get("features", [])
        if entites:
            pages.append(gpd.GeoDataFrame.from_features(entites, crs=SRID_LAMBERT93))
        if len(entites) < 5000:
            break
        debut += 5000
    if not pages:
        raise SourceIndisponible(f"Aucun objet {couche} sur l'emprise demandée")
    resultat = gpd.pd.concat(pages, ignore_index=True)
    return gpd.GeoDataFrame(resultat, geometry="geometry", crs=SRID_LAMBERT93)


def telecharger_mnt(
    url: str, couche: str, emprise: tuple[float, ...], resolution: float, taille_dalle: float
) -> tuple[np.ndarray, rasterio.Affine]:
    """Télécharge le MNT par dalles (WMS raster, format BIL 32 bits) et les assemble."""
    xmin, ymin, xmax, ymax = emprise
    largeur_totale = round((xmax - xmin) / resolution)
    hauteur_totale = round((ymax - ymin) / resolution)
    grille = np.full((hauteur_totale, largeur_totale), np.nan, dtype="float32")
    for x0 in np.arange(xmin, xmax, taille_dalle):
        for y0 in np.arange(ymin, ymax, taille_dalle):
            x1, y1 = min(x0 + taille_dalle, xmax), min(y0 + taille_dalle, ymax)
            largeur, hauteur = round((x1 - x0) / resolution), round((y1 - y0) / resolution)
            params = {
                "SERVICE": "WMS",
                "VERSION": "1.3.0",
                "REQUEST": "GetMap",
                "LAYERS": couche,
                "STYLES": "",
                "CRS": f"EPSG:{SRID_LAMBERT93}",
                "BBOX": f"{x0},{y0},{x1},{y1}",
                "WIDTH": largeur,
                "HEIGHT": hauteur,
                "FORMAT": "image/x-bil;bits=32",
            }
            reponse = _get(url, params)
            if "x-bil" not in reponse.headers.get("Content-Type", ""):
                raise SourceIndisponible(f"Réponse inattendue du WMS : {reponse.text[:200]}")
            dalle = np.frombuffer(reponse.content, dtype="<f4").reshape(hauteur, largeur)
            # La ligne 0 d'une image est au nord : on place la dalle depuis le haut de la grille.
            colonne = round((x0 - xmin) / resolution)
            ligne = round((ymax - y1) / resolution)
            grille[ligne : ligne + hauteur, colonne : colonne + largeur] = dalle
    grille[grille <= -1000] = np.nan
    if np.isnan(grille).mean() > 0.01:
        raise SourceIndisponible("MNT incomplet : plus de 1 % de valeurs absentes")
    grille[np.isnan(grille)] = -99999.0
    return grille, from_bounds(xmin, ymin, xmax, ymax, largeur_totale, hauteur_totale)


def ecrire_mnt(chemin: Path, valeurs: np.ndarray, transformation: rasterio.Affine) -> None:
    """Écrit un MNT GeoTIFF compressé (prédicteur flottant, sans perte)."""
    profil = {
        "driver": "GTiff",
        "width": valeurs.shape[1],
        "height": valeurs.shape[0],
        "count": 1,
        "dtype": "float32",
        "crs": f"EPSG:{SRID_LAMBERT93}",
        "transform": transformation,
        "nodata": -99999.0,
        "compress": "deflate",
        "predictor": 3,
        "tiled": True,
    }
    with rasterio.open(chemin, "w", **profil) as dst:
        dst.write(valeurs.astype("float32"), 1)


def telecharger_cadastre(url: str, emprise: tuple[float, ...]) -> gpd.GeoDataFrame:
    """Parcelles Etalab de la commune, reprojetées et découpées sur l'emprise."""
    reponse = _get(url)
    contenu = gzip.decompress(reponse.content)
    parcelles = gpd.read_file(io.BytesIO(contenu)).to_crs(SRID_LAMBERT93)
    return parcelles[parcelles.intersects(box(*emprise))].reset_index(drop=True)


def telecharger_osm(url: str, emprise: tuple[float, ...]) -> tuple[gpd.GeoDataFrame, ...]:
    """Repli pour la voirie et le bâti : extraction Overpass, convertie au schéma BD TOPO utile."""
    emprise_wgs84 = gpd.GeoSeries([box(*emprise)], crs=SRID_LAMBERT93).to_crs(4326).total_bounds
    o, s, e, n = emprise_wgs84
    requete = (
        f"[out:json][timeout:120];(way['highway']({s},{o},{n},{e});"
        f"way['building']({s},{o},{n},{e}););out geom;"
    )
    reponse = requests.post(
        url, data={"data": requete}, timeout=DELAI_S, headers={"User-Agent": AGENT}
    )
    if reponse.status_code != 200:
        raise SourceIndisponible(f"Overpass HTTP {reponse.status_code}")
    from shapely.geometry import LineString, Polygon

    routes, batis = [], []
    for el in reponse.json().get("elements", []):
        coords = [(p["lon"], p["lat"]) for p in el.get("geometry", [])]
        tags = el.get("tags", {})
        if "highway" in tags and len(coords) >= 2:
            routes.append(
                {"nature": tags["highway"], "importance": "5", "geometry": LineString(coords)}
            )
        elif "building" in tags and len(coords) >= 4:
            batis.append({"usage_1": tags.get("building"), "geometry": Polygon(coords)})
    voirie = gpd.GeoDataFrame(routes, crs=4326).to_crs(SRID_LAMBERT93)
    bati = gpd.GeoDataFrame(batis, crs=4326).to_crs(SRID_LAMBERT93)
    return voirie, bati


def _maintenant() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def telecharger_tout(config: Configuration, dossier: Path = DOSSIER_BRUT) -> list[EntreeManifeste]:
    """Télécharge toutes les sources du secteur dans 03_donnees/brut/ et écrit le manifeste.

    Une source principale indisponible déclenche la source de repli ; l'échec du
    repli fait échouer la commande avec un message clair (l'extrait figé reste utilisable).
    """
    dossier.mkdir(parents=True, exist_ok=True)
    src = config.sources
    emprise = config.emprise_secteur
    # Marge de 100 m pour que les objets coupés au bord gardent leur continuité.
    emprise_large = (emprise[0] - 100, emprise[1] - 100, emprise[2] + 100, emprise[3] + 100)
    manifeste: list[EntreeManifeste] = []
    gpkg = dossier / "secteur.gpkg"
    gpkg.unlink(missing_ok=True)

    def inscrire(
        couche: str, gdf: gpd.GeoDataFrame, source: str, url: str, licence: str, remarque=""
    ):
        gdf.to_file(gpkg, layer=couche, driver="GPKG")
        manifeste.append(
            EntreeManifeste(
                f"secteur.gpkg:{couche}",
                source,
                url,
                licence,
                _maintenant(),
                "",
                len(gdf),
                remarque,
            )
        )
        journal.info("%s : %d objets (%s)", couche, len(gdf), source)

    wfs = src["wfs"]
    try:
        for couche in ("voirie", "bati"):
            gdf = telecharger_wfs(wfs["url"], wfs["couches"][couche], emprise_large)
            inscrire(
                couche, _colonnes_utiles(gdf, couche), "IGN BD TOPO", wfs["url"], wfs["licence"]
            )
    except SourceIndisponible as erreur:
        journal.warning("BD TOPO indisponible (%s) : repli sur OpenStreetMap", erreur)
        voirie, bati = telecharger_osm(src["osm"]["url"], emprise_large)
        inscrire(
            "voirie", voirie, "OpenStreetMap", src["osm"]["url"], src["osm"]["licence"], "repli"
        )
        inscrire("bati", bati, "OpenStreetMap", src["osm"]["url"], src["osm"]["licence"], "repli")

    hydro = telecharger_wfs(wfs["url"], wfs["couches"]["hydrographie"], emprise_large)
    inscrire(
        "hydrographie",
        _colonnes_utiles(hydro, "hydrographie"),
        "IGN BD TOPO",
        wfs["url"],
        wfs["licence"],
    )

    commune = telecharger_wfs(wfs["url"], wfs["couches"]["commune"], emprise_large)
    commune = commune[commune["code_insee"] == config.commune["code_insee"]]
    inscrire(
        "commune",
        commune[["nom_officiel", "code_insee", "geometry"]],
        "IGN BD TOPO",
        wfs["url"],
        wfs["licence"],
    )

    cad = src["cadastre"]
    parcelles = telecharger_cadastre(cad["url"], emprise_large)
    inscrire(
        "parcelles",
        parcelles[["id", "section", "numero", "contenance", "geometry"]],
        "Cadastre Etalab",
        cad["url"],
        cad["licence"],
    )

    secteur = gpd.GeoDataFrame({"nom": ["secteur"]}, geometry=[box(*emprise)], crs=SRID_LAMBERT93)
    inscrire("emprise", secteur, "Configuration", "03_donnees/config/donnees.yml", "MIT")

    mnt = src["mnt"]
    chemin_mnt = dossier / "mnt.tif"
    try:
        valeurs, transfo = telecharger_mnt(
            mnt["url"], mnt["couche"], emprise_large, mnt["resolution_m"], mnt["taille_dalle_m"]
        )
        source_mnt, remarque = "IGN RGE ALTI 1 m", ""
    except SourceIndisponible as erreur:
        journal.warning("Pyramide Lambert 93 indisponible (%s) : repli sur HIGHRES", erreur)
        valeurs, transfo = telecharger_mnt(
            mnt["url"],
            mnt["couche_repli"],
            emprise_large,
            mnt["resolution_repli_m"],
            mnt["taille_dalle_m"],
        )
        source_mnt, remarque = "IGN RGE ALTI (pyramide WGS84G)", "repli, mailles d'environ 3 x 5 m"
    ecrire_mnt(chemin_mnt, valeurs, transfo)
    manifeste.append(
        EntreeManifeste(
            "mnt.tif",
            source_mnt,
            mnt["url"],
            mnt["licence"],
            _maintenant(),
            empreinte(chemin_mnt),
            int(valeurs.size),
            remarque,
        )
    )

    empreinte_gpkg = empreinte(gpkg)
    for entree in manifeste:
        if entree.fichier.startswith("secteur.gpkg"):
            entree.sha256 = empreinte_gpkg
    (dossier / "manifeste.json").write_text(
        json.dumps([e.__dict__ for e in manifeste], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifeste


COLONNES = {
    "voirie": [
        "cleabs",
        "nature",
        "importance",
        "nom_collaboratif_gauche",
        "position_par_rapport_au_sol",
        "geometry",
    ],
    "bati": ["cleabs", "nature", "usage_1", "hauteur", "geometry"],
    "hydrographie": ["cleabs", "nature", "cpx_toponyme_de_cours_d_eau", "geometry"],
}


def _colonnes_utiles(gdf: gpd.GeoDataFrame, couche: str) -> gpd.GeoDataFrame:
    """Ne garde que les champs utilisés par le générateur (fichiers plus légers)."""
    colonnes = [c for c in COLONNES[couche] if c in gdf.columns]
    gdf = gdf[colonnes].copy()
    # Les géométries BD TOPO sont en 3D ; le projet travaille en 2D + attributs Z.
    gdf["geometry"] = gpd.GeoSeries(gdf.geometry, crs=SRID_LAMBERT93).force_2d()
    return gdf
