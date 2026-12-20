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
    racine.setLevel(logging.INFO)
    for gestionnaire in list(racine.handlers):
        racine.removeHandler(gestionnaire)

    formateur = logging.Formatter(FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    for gestionnaire in (logging.StreamHandler(), logging.FileHandler(fichier, encoding="utf-8")):
        gestionnaire.setFormatter(formateur)
        racine.addHandler(gestionnaire)
    return fichier
