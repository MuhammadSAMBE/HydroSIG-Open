"""Fixtures communes aux tests.

Les tests qui écrivent en base utilisent une base dédiée (<POSTGRES_DB>_test),
recréée à chaque session : la base de travail de la chaîne n'est jamais touchée.
"""

from __future__ import annotations

import os
from dataclasses import replace

import psycopg
import pytest

from hydrosig.bdd import initialiser_modele
from hydrosig.config import ParametresBdd, charger_parametres_bdd


def _parametres_ou_ignorer() -> ParametresBdd:
    try:
        parametres = charger_parametres_bdd()
        psycopg.connect(parametres.dsn, connect_timeout=5).close()
    except (RuntimeError, psycopg.OperationalError) as erreur:
        if os.environ.get("HYDROSIG_EXIGER_BDD") == "1":
            pytest.fail(f"Base PostGIS exigée mais injoignable : {erreur}")
        pytest.skip(f"Base PostGIS non lancée ({erreur.__class__.__name__}) : make bdd-demarrer")
    return parametres


@pytest.fixture(scope="session")
def conn_bdd():
    """Connexion en lecture à la base de travail (ignorée si la base n'est pas lancée)."""
    parametres = _parametres_ou_ignorer()
    conn = psycopg.connect(parametres.dsn, autocommit=True)
    yield conn
    conn.close()


@pytest.fixture(scope="session")
def parametres_test() -> ParametresBdd:
    """Crée la base de test et y déploie le modèle complet."""
    parametres = _parametres_ou_ignorer()
    test = replace(parametres, base=f"{parametres.base}_test")
    with psycopg.connect(parametres.dsn, autocommit=True) as admin:
        existe = admin.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (test.base,)
        ).fetchone()
        if not existe:
            admin.execute(f'CREATE DATABASE "{test.base}"')
    with psycopg.connect(test.dsn) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        initialiser_modele(conn)
    return test


@pytest.fixture
def conn_test(parametres_test):
    """Connexion à la base de test ; tout ce que fait le test est annulé à la fin."""
    conn = psycopg.connect(parametres_test.dsn)
    yield conn
    conn.rollback()
    conn.close()
