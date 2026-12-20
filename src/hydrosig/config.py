"""Paramètres du projet, lus dans les variables d'environnement et le fichier .env.

Le fichier .env n'est jamais commité : il est créé à partir de .env.example
par « make installer ». Les variables déjà présentes dans l'environnement
(par exemple en intégration continue) sont prioritaires sur le fichier.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

RACINE = Path(__file__).resolve().parents[2]
"""Racine du dépôt."""

DOSSIER_SORTIES = RACINE / "sorties"
"""Dossier des résultats générés (ignoré par Git, reproductible par make)."""

SRID_LAMBERT93 = 2154
"""Projection de travail : RGF93 v1 / Lambert 93."""


@dataclass(frozen=True)
class ParametresBdd:
    """Paramètres de connexion à la base PostGIS."""

    hote: str
    port: int
    base: str
    utilisateur: str
    mot_de_passe: str

    @property
    def dsn(self) -> str:
        """Chaîne de connexion libpq (le mot de passe n'est jamais journalisé)."""
        return (
            f"host={self.hote} port={self.port} dbname={self.base} "
            f"user={self.utilisateur} password={self.mot_de_passe}"
        )

    def __repr__(self) -> str:
        return (
            f"ParametresBdd(hote={self.hote!r}, port={self.port}, base={self.base!r}, "
            f"utilisateur={self.utilisateur!r}, mot_de_passe='***')"
        )


def charger_parametres_bdd(fichier_env: Path | None = None) -> ParametresBdd:
    """Lit les paramètres de connexion (environnement, puis fichier .env)."""
    load_dotenv(fichier_env or RACINE / ".env", override=False)
    manquantes = [
        nom
        for nom in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
        if not os.environ.get(nom)
    ]
    if manquantes:
        raise RuntimeError(
            "Variables manquantes : " + ", ".join(manquantes) + ". Lancez « make installer »."
        )
    return ParametresBdd(
        hote=os.environ.get("POSTGRES_HOST", "localhost"),
        port=int(os.environ.get("POSTGRES_PORT", "5434")),
        base=os.environ["POSTGRES_DB"],
        utilisateur=os.environ["POSTGRES_USER"],
        mot_de_passe=os.environ["POSTGRES_PASSWORD"],
    )
