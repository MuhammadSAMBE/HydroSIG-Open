"""Journalisation commune : console et fichier horodaté dans sorties/journaux/."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from hydrosig.config import DOSSIER_SORTIES

FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def configurer_journal(nom_traitement: str, dossier: Path | None = None) -> Path:
    """Configure la journalisation et renvoie le chemin du fichier journal."""
    dossier = dossier or DOSSIER_SORTIES / "journaux"
    dossier.mkdir(parents=True, exist_ok=True)
    horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
    fichier = dossier / f"{nom_traitement}_{horodatage}.log"

    racine = logging.getLogger()
    racine.setLevel(logging.DEBUG)
    for gestionnaire in list(racine.handlers):
        racine.removeHandler(gestionnaire)

    formateur = logging.Formatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    # Le fichier garde aussi le niveau DEBUG (traces d'erreur complètes).
    fichier_journal = logging.FileHandler(fichier, encoding="utf-8")
    fichier_journal.setLevel(logging.DEBUG)
    for gestionnaire in (console, fichier_journal):
        gestionnaire.setFormatter(formateur)
        racine.addHandler(gestionnaire)
    # Les bibliothèques tierces restent au niveau WARNING pour ne pas noyer le journal.
    for bavard in ("fiona", "pyogrio", "rasterio", "matplotlib", "PIL", "urllib3", "ezdxf"):
        logging.getLogger(bavard).setLevel(logging.WARNING)
    return fichier
