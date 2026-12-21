"""Enchaînement de la valorisation : du patrimoine contrôlé aux livrables diffusables."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import yaml

from hydrosig.bdd import connexion
from hydrosig.config import DOSSIER_SORTIES, RACINE
from hydrosig.donnees.sources import charger_secteur
from hydrosig.valorisation import lanceur_qgis
from hydrosig.valorisation.charte import charte_json
from hydrosig.valorisation.dxf import exporter_dxf, verifier_dxf
from hydrosig.valorisation.extraction import ecrire_geopackage, lire_patrimoine
from hydrosig.valorisation.fiches import dessiner_fiches
from hydrosig.valorisation.profils import dessiner_profils
from hydrosig.valorisation.tableau_bord import ecrire_tableau_bord
from hydrosig.valorisation.web import ecrire_carte_web

journal = logging.getLogger(__name__)

DOSSIER_VALORISATION = DOSSIER_SORTIES / "valorisation"
DOSSIER_PAGES = RACINE / "docs"
"""Dossier publié par GitHub Pages : carte web et tableau de bord y sont versionnés."""

FICHIER_REGLES = RACINE / "05_controles" / "regles.yml"
PROFILS_PAR_RESEAU = {"EU": 3, "UNI": 1, "EP": 3}


def _couverture_min() -> float:
    """Seuil de couverture du contrôle TOPO_COUVERTURE, repris par les profils en long."""
    regles = yaml.safe_load(FICHIER_REGLES.read_text(encoding="utf-8"))
    return float(regles["seuils"]["couverture_min_m"])


def atlas(dossier: Path, geopackage: Path, date_donnees: str) -> dict:
    """Atlas PDF et projet QGIS, produits par PyQGIS."""
    parametres = {
        "geopackage": str(geopackage.relative_to(RACINE)),
        "pdf": str((dossier / "atlas_reseaux.pdf").relative_to(RACINE)),
        "projet": str((dossier / "atlas_reseaux.qgz").relative_to(RACINE)),
        "charte": charte_json(),
        "sous_titre": "Saint-Grégoire (35). Réseau fictif sur fond réel.",
        "cartouche": (
            f"Patrimoine au {date_donnees}, après intégration des relevés et contrôle qualité.\n"
            "Réseaux : données fictives HydroSIG Open, ne pas utiliser pour des travaux "
            "(DT-DICT obligatoires).\n"
            "Fond : BD TOPO IGN, cadastre Etalab, Licence Ouverte 2.0.\n"
            "RGF93 Lambert 93 (EPSG:2154), altitudes NGF-IGN69.\n"
            "Couleurs des réseaux selon NF P 98-332. Traits fins : branchements.\n"
            "Étiquettes : matériau et diamètre nominal (mm), code des regards."
        ),
    }
    return lanceur_qgis.executer("hydrosig.pyqgis.atlas", parametres, dossier)


def valoriser(
    dossier: Path = DOSSIER_VALORISATION,
    dossier_pages: Path = DOSSIER_PAGES,
    avec_atlas: bool = True,
) -> dict:
    """Produit GeoPackage, profils, fiches, DXF, carte web, tableau de bord et atlas."""
    dossier.mkdir(parents=True, exist_ok=True)
    secteur = charger_secteur()
    with connexion() as conn:
        patrimoine = lire_patrimoine(conn)
        if patrimoine.id_execution is None:
            raise RuntimeError("Base non contrôlée : lancez « make controles » avant.")
        tableau = ecrire_tableau_bord(conn, dossier_pages / "tableau-de-bord")
        with conn.cursor() as cur:
            cur.execute("SELECT to_char(max(date_leve), 'DD/MM/YYYY') FROM reseau.noeud")
            date_donnees = cur.fetchone()[0]

    geopackage = dossier / "patrimoine.gpkg"
    bilan = {
        "date_donnees": date_donnees,
        "geopackage": ecrire_geopackage(patrimoine, secteur, geopackage),
        "profils": dessiner_profils(
            patrimoine, secteur.mnt, dossier, PROFILS_PAR_RESEAU, _couverture_min()
        ),
        "fiches": dessiner_fiches(patrimoine, secteur, dossier / "fiches_ouvrages.pdf"),
    }
    fichier_dxf = dossier / "patrimoine_reseaux.dxf"
    bilan["dxf"] = {"calques": exporter_dxf(patrimoine, secteur, fichier_dxf, date_donnees)}
    erreurs = verifier_dxf(fichier_dxf)
    if erreurs:
        raise RuntimeError("DXF invalide à la relecture :\n" + "\n".join(erreurs))
    bilan["carte_web"] = ecrire_carte_web(patrimoine, secteur.emprise, dossier_pages / "carte")
    bilan["tableau_bord"] = tableau
    if avec_atlas:
        bilan["atlas"] = atlas(dossier, geopackage, date_donnees)
    (dossier / "bilan_valorisation.json").write_text(
        json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    journal.info("Valorisation terminée : livrables dans %s et %s", dossier, dossier_pages)
    return bilan
