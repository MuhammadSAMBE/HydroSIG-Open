"""Carte web interactive (MapLibre GL JS), publiable telle quelle sur GitHub Pages.

Les données sont écrites dans un fichier JavaScript plutôt qu'en GeoJSON chargé par
requête : la carte s'ouvre ainsi aussi bien depuis le disque (file://) que sur un
hébergement statique. Les coordonnées sont arrondies à 10⁻⁶ degré, soit une dizaine de
centimètres : la précision de la classe A est conservée, le fichier reste léger.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

import geopandas as gpd
import pandas as pd

from hydrosig.rapport import rendre
from hydrosig.valorisation.charte import CLASSES, GRAVITES, ORDRE_RESEAUX, RESEAUX
from hydrosig.valorisation.extraction import Patrimoine

journal = logging.getLogger(__name__)

DECIMALES_DEGRES = 6
ENTIERS = {"dn", "annee"}
"""Attributs entiers que pandas stocke en flottants à cause des valeurs absentes."""
COLONNES = {
    "canalisations": {
        "code": "code",
        "type_reseau": "reseau",
        "libelle_materiau": "materiau",
        "diametre_mm": "dn",
        "mode_circulation": "mode",
        "fe_amont": "fe_amont",
        "fe_aval": "fe_aval",
        "pente_pct": "pente",
        "longueur_m": "longueur",
        "annee_pose": "annee",
        "classe_precision_xy": "classe",
        "source": "source",
    },
    "regards": {
        "code": "code",
        "type_reseau": "reseau",
        "z_tn": "z_tn",
        "z_radier": "z_radier",
        "profondeur": "profondeur",
        "classe_precision_xy": "classe",
        "source": "source",
    },
    "ouvrages": {
        "code": "code",
        "type_reseau": "reseau",
        "libelle_type": "type",
        "nom": "nom",
        "z_tn": "z_tn",
        "z_radier": "z_radier",
        "classe_precision_xy": "classe",
    },
    "branchements": {
        "code": "code",
        "type_reseau": "reseau",
        "id_parcelle": "parcelle",
        "diametre_mm": "dn",
        "code_canalisation": "canalisation",
    },
    "anomalies": {
        "code_regle": "regle",
        "libelle": "libelle",
        "gravite": "gravite",
        "code_objet": "objet",
        "message": "message",
    },
}


def _geojson(gdf: gpd.GeoDataFrame, colonnes: dict[str, str]) -> dict:
    """Collection GeoJSON en WGS84 (RFC 7946), attributs renommés et arrondis."""
    sortie = gdf[[*colonnes, gdf.geometry.name]].rename(columns=colonnes).to_crs(4326)
    for colonne in sortie.columns.drop(sortie.geometry.name):
        if colonne in ENTIERS:
            sortie[colonne] = sortie[colonne].map(lambda v: None if pd.isna(v) else int(v))
        elif pd.api.types.is_float_dtype(sortie[colonne]):
            sortie[colonne] = sortie[colonne].round(2)
    # to_json gère les valeurs absentes (null) ; l'arrondi des coordonnées se fait au texte.
    collection = json.loads(sortie.to_json(drop_id=True, na="null"))
    for entite in collection["features"]:
        entite["geometry"]["coordinates"] = _arrondir(entite["geometry"]["coordinates"])
    return collection


def _arrondir(coordonnees):
    if isinstance(coordonnees[0], float | int):
        return [round(c, DECIMALES_DEGRES) for c in coordonnees]
    return [_arrondir(c) for c in coordonnees]


def ecrire_carte_web(patrimoine: Patrimoine, emprise: gpd.GeoDataFrame, dossier: Path) -> dict:
    """Écrit index.html et donnees.js dans le dossier de la carte ; renvoie le bilan."""
    dossier.mkdir(parents=True, exist_ok=True)
    donnees = {
        nom: _geojson(getattr(patrimoine, nom), colonnes) for nom, colonnes in COLONNES.items()
    }
    donnees["emprise"] = json.loads(emprise.to_crs(4326).to_json(drop_id=True))
    texte = json.dumps(donnees, ensure_ascii=False, separators=(",", ":"))
    fichier_donnees = dossier / "donnees.js"
    fichier_donnees.write_text(
        "// Données générées par HydroSIG Open (hydrosig valoriser). Réseau fictif.\n"
        f"window.DONNEES = {texte};\n",
        encoding="utf-8",
    )
    canal = patrimoine.canalisations
    resume = {
        "canalisations": len(canal),
        "lineaire_km": round(float(canal.geometry.length.sum()) / 1000, 1),
        "regards": len(patrimoine.regards),
        "ouvrages": len(patrimoine.ouvrages),
        "branchements": len(patrimoine.branchements),
        "anomalies": len(patrimoine.anomalies),
    }
    centre = emprise.to_crs(4326).geometry.union_all().centroid
    rendre(
        "carte_web.html.j2",
        dossier / "index.html",
        reseaux={code: asdict(RESEAUX[code]) for code in ORDRE_RESEAUX},
        classes=CLASSES,
        gravites=GRAVITES,
        resume=resume,
        centre=(round(centre.x, 5), round(centre.y, 5)),
    )
    taille = fichier_donnees.stat().st_size
    journal.info("Carte web écrite dans %s (données : %.1f Mo)", dossier, taille / 1e6)
    return {**resume, "taille_donnees_mo": round(taille / 1e6, 2)}
