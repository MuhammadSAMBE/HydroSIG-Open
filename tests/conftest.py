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
from hydrosig.donnees.configuration import charger_configuration
from hydrosig.donnees.degradation import Degradeur
from hydrosig.donnees.generateur import Generateur
from hydrosig.donnees.sources import charger_secteur
from hydrosig.donnees.terrain import ecrire_plan_scanne, ecrire_recolements, ecrire_releves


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
        conn.execute("CREATE EXTENSION IF NOT EXISTS postgis_raster")
        initialiser_modele(conn)
    return test


@pytest.fixture
def conn_test(parametres_test):
    """Connexion à la base de test ; tout ce que fait le test est annulé à la fin."""
    conn = psycopg.connect(parametres_test.dsn)
    yield conn
    conn.rollback()
    conn.close()


# Jeu de données fictif, généré une fois par session (environ une seconde).


@pytest.fixture(scope="session")
def config():
    return charger_configuration()


@pytest.fixture(scope="session")
def donnees():
    return charger_secteur("fige")


@pytest.fixture(scope="session")
def verite(config, donnees):
    return Generateur(config, donnees).generer()


@pytest.fixture(scope="session")
def resultat(config, verite):
    return Degradeur(verite, config.graine).executer()


@pytest.fixture(scope="session")
def livrables(tmp_path_factory, config, donnees, verite, resultat):
    """Livrables terrain écrits dans un dossier temporaire, comme dans sorties/terrain_recu."""
    dossier = tmp_path_factory.mktemp("terrain_recu")
    ecrire_releves(verite, resultat, dossier, config.graine)
    ecrire_recolements(verite, resultat, dossier)
    ecrire_plan_scanne(verite, donnees, dossier, config.graine)
    return dossier
