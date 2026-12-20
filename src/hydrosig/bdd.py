"""Accès à la base PostGIS."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg

from hydrosig.config import ParametresBdd, charger_parametres_bdd


@contextmanager
def connexion(parametres: ParametresBdd | None = None) -> Iterator[psycopg.Connection]:
    """Ouvre une connexion ; valide la transaction en sortie, l'annule en cas d'erreur."""
    parametres = parametres or charger_parametres_bdd()
    with psycopg.connect(parametres.dsn, connect_timeout=5) as conn:
        yield conn


def versions(conn: psycopg.Connection) -> dict[str, str]:
    """Versions de PostgreSQL et de PostGIS du serveur."""
    with conn.cursor() as cur:
        cur.execute("SHOW server_version")
        postgresql = cur.fetchone()[0]
        cur.execute("SELECT postgis_lib_version()")
        postgis = cur.fetchone()[0]
    return {"postgresql": postgresql, "postgis": postgis}
