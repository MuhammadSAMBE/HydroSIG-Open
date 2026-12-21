"""Lots d'import : un fichier livré n'est intégré qu'une fois, repéré par son empreinte."""

from __future__ import annotations

import logging
from pathlib import Path

import psycopg
import yaml

from hydrosig.config import RACINE
from hydrosig.donnees.telechargement import empreinte

journal = logging.getLogger(__name__)

FICHIER_PARAMETRES = RACINE / "04_integration" / "parametres.yml"


def charger_parametres(fichier: Path = FICHIER_PARAMETRES) -> dict:
    """Seuils de l'intégration (04_integration/parametres.yml)."""
    if not fichier.exists():
        raise FileNotFoundError(f"Paramètres d'intégration introuvables : {fichier}")
    parametres = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    for cle in ("releves", "recolements", "plan_scanne"):
        if cle not in parametres:
            raise ValueError(f"Section « {cle} » absente de {fichier.name}")
    return parametres


def ouvrir_lot(cur: psycopg.Cursor, type_fichier: str, chemin: Path) -> int | None:
    """Enregistre le lot et renvoie son identifiant, ou None s'il a déjà été intégré."""
    sha = empreinte(chemin)
    cur.execute(
        "SELECT id_lot, to_char(date_import, 'DD/MM/YYYY HH24:MI') FROM terrain.lot_import "
        "WHERE empreinte_sha256 = %s",
        (sha,),
    )
    deja = cur.fetchone()
    if deja:
        journal.warning(
            "%s déjà intégré (lot %d du %s) : fichier ignoré", chemin.name, deja[0], deja[1]
        )
        return None
    cur.execute(
        "INSERT INTO terrain.lot_import (type_fichier, nom_fichier, empreinte_sha256) "
        "VALUES (%s, %s, %s) RETURNING id_lot",
        (type_fichier, chemin.name, sha),
    )
    return cur.fetchone()[0]


def clore_lot(cur: psycopg.Cursor, id_lot: int, lus: int, integres: int, rejetes: int) -> None:
    """Inscrit les comptages du lot."""
    cur.execute(
        "UPDATE terrain.lot_import SET nb_lus = %s, nb_integres = %s, nb_rejetes = %s "
        "WHERE id_lot = %s",
        (lus, integres, rejetes, id_lot),
    )
