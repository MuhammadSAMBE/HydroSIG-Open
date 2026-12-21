"""Préparation du dossier QField et retour des saisies du terrain."""

from __future__ import annotations

import json
import logging
import shutil
import zipfile
from pathlib import Path

import pyogrio

from hydrosig.bdd import connexion
from hydrosig.config import DOSSIER_SORTIES, RACINE
from hydrosig.qfield.saisies import LISTES, creer_saisies
from hydrosig.valorisation import lanceur_qgis
from hydrosig.valorisation.chaine import DOSSIER_VALORISATION
from hydrosig.valorisation.charte import charte_json

journal = logging.getLogger(__name__)

DOSSIER_QFIELD = DOSSIER_SORTIES / "terrain_qfield"
NOM_PROJET = "hydrosig_terrain.qgz"


def nomenclatures(conn) -> dict[str, list[tuple[str, str]]]:
    """Listes de valeurs du formulaire : celles de la base, puis celles propres au terrain."""
    listes = {}
    with conn.cursor() as cur:
        for nom, table in (("etat", "ref.etat"), ("type_reseau", "ref.type_reseau")):
            cur.execute(f"SELECT code, libelle FROM {table} ORDER BY code")
            listes[nom] = cur.fetchall()
    return {**listes, **LISTES}


def preparer_projet(
    dossier: Path = DOSSIER_QFIELD, source: Path = DOSSIER_VALORISATION / "patrimoine.gpkg"
) -> dict:
    """Dossier QField complet et son archive zip, prête à copier sur la tablette."""
    if not source.exists():
        raise FileNotFoundError(f"{source.name} absent : lancez « make valorisation » avant.")
    if dossier.exists():
        shutil.rmtree(dossier)
    (dossier / "DCIM").mkdir(parents=True)
    shutil.copy2(source, dossier / "patrimoine.gpkg")
    anomalies = pyogrio.read_dataframe(source, layer="anomalie")
    comptes = creer_saisies(anomalies, dossier / "saisies.gpkg")
    with connexion() as conn:
        listes = nomenclatures(conn)
    parametres = {
        "dossier": str(dossier.relative_to(RACINE)),
        "nom_projet": NOM_PROJET,
        "titre": "HydroSIG Open : visites et vérifications terrain (réseau fictif)",
        "charte": charte_json(),
        "listes": listes,
    }
    bilan = lanceur_qgis.executer(
        "hydrosig.pyqgis.projet_qfield", parametres, DOSSIER_SORTIES / "pyqgis"
    )
    if bilan["couches_invalides"]:
        raise RuntimeError(
            "Couches invalides dans le projet : " + ", ".join(bilan["couches_invalides"])
        )
    archive = dossier.with_name(dossier.name + ".zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zip_:
        for fichier in sorted(dossier.rglob("*")):
            zip_.write(fichier, fichier.relative_to(dossier.parent))
    bilan.update(
        saisies=comptes, archive=archive.name, taille_mo=round(archive.stat().st_size / 1e6, 1)
    )
    dossier.with_name(f"bilan_{dossier.name}.json").write_text(
        json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    journal.info("Projet QField prêt : %s (%s Mo)", archive, bilan["taille_mo"])
    return bilan
