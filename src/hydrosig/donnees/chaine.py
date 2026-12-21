"""Enchaînement de la génération : vérité, base existante, livrables terrain, chargement en base."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from hydrosig.bdd import connexion
from hydrosig.config import DOSSIER_SORTIES
from hydrosig.donnees.chargement import charger_mnt, charger_reseau
from hydrosig.donnees.configuration import Configuration
from hydrosig.donnees.degradation import Degradeur
from hydrosig.donnees.generateur import Generateur, Reseau
from hydrosig.donnees.sources import charger_secteur
from hydrosig.donnees.terrain import ecrire_plan_scanne, ecrire_recolements, ecrire_releves

journal = logging.getLogger(__name__)

DOSSIER_DONNEES = DOSSIER_SORTIES / "donnees"
DOSSIER_TERRAIN = DOSSIER_SORTIES / "terrain_recu"


def ecrire_reseau(reseau: Reseau, fichier: Path) -> None:
    """Écrit un réseau en GeoPackage (une couche par table)."""
    fichier.unlink(missing_ok=True)
    for nom in ("noeuds", "canalisations", "branchements", "interventions"):
        table = getattr(reseau, nom)
        if len(table):
            table.to_file(fichier, layer=nom, driver="GPKG")


def generer(config: Configuration, origine: str = "fige", charger: bool = True) -> dict:
    """Génère tout le jeu de données fictif et charge la base existante dans PostGIS."""
    donnees = charger_secteur(origine)
    verite = Generateur(config, donnees).generer()
    resultat = Degradeur(verite, config.graine).executer()

    for dossier in (DOSSIER_DONNEES, DOSSIER_TERRAIN):
        shutil.rmtree(dossier, ignore_errors=True)
        dossier.mkdir(parents=True)
    ecrire_reseau(verite, DOSSIER_DONNEES / "verite_terrain.gpkg")
    ecrire_reseau(resultat.base, DOSSIER_DONNEES / "base_existante.gpkg")
    resultat.erreurs.to_csv(DOSSIER_DONNEES / "erreurs_injectees.csv", sep=";", index=False)
    (DOSSIER_DONNEES / "travaux_neufs.json").write_text(
        json.dumps(resultat.retenus_recolement, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    releves = ecrire_releves(verite, resultat, DOSSIER_TERRAIN, config.graine)
    recolements = ecrire_recolements(verite, resultat, DOSSIER_TERRAIN)
    scan, calage = ecrire_plan_scanne(verite, donnees, DOSSIER_TERRAIN, config.graine)

    bilan = {
        "verite": {
            "noeuds": len(verite.noeuds),
            "canalisations": len(verite.canalisations),
            "branchements": len(verite.branchements),
            "lineaire_km": round(float(verite.canalisations.length.sum()) / 1000, 2),
        },
        "erreurs_injectees": len(resultat.erreurs),
        "fichiers_terrain": [p.name for p in (*releves, *recolements, scan, calage)],
    }
    if charger:
        with connexion() as conn:
            bilan["base"] = charger_reseau(conn, resultat.base)
            bilan["base"]["dalles_mnt"] = charger_mnt(conn, donnees.dossier / "mnt.tif")
    (DOSSIER_DONNEES / "bilan_generation.json").write_text(
        json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return bilan
