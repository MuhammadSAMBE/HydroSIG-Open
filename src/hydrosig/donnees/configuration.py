"""Lecture du fichier de configuration 03_donnees/config/donnees.yml."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from hydrosig.config import RACINE

FICHIER_CONFIG = RACINE / "03_donnees" / "config" / "donnees.yml"


@dataclass(frozen=True)
class Configuration:
    """Paramètres du secteur, des sources et du générateur."""

    commune: dict[str, Any]
    secteur: dict[str, Any]
    sources: dict[str, Any]
    generateur: dict[str, Any]

    @property
    def emprise_secteur(self) -> tuple[float, float, float, float]:
        return tuple(self.secteur["emprise"])

    @property
    def graine(self) -> int:
        return int(self.generateur["graine"])


def charger_configuration(fichier: Path = FICHIER_CONFIG) -> Configuration:
    """Charge et vérifie la configuration."""
    if not fichier.exists():
        raise FileNotFoundError(f"Configuration introuvable : {fichier}")
    contenu = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    for cle in ("commune", "secteur", "sources", "generateur"):
        if cle not in contenu:
            raise ValueError(f"Section « {cle} » absente de {fichier.name}")
    xmin, ymin, xmax, ymax = contenu["secteur"]["emprise"]
    if not (xmin < xmax and ymin < ymax):
        raise ValueError("Emprise du secteur invalide : attendu [xmin, ymin, xmax, ymax]")
    return Configuration(**{k: contenu[k] for k in ("commune", "secteur", "sources", "generateur")})
