"""Fixtures communes aux tests."""

from __future__ import annotations

import os

import psycopg
import pytest

from hydrosig.config import charger_parametres_bdd


@pytest.fixture(scope="session")
def conn_bdd():
    """Connexion à PostGIS.

    En local, les tests marqués « bdd » sont ignorés si la base n'est pas lancée.
    En intégration continue (HYDROSIG_EXIGER_BDD=1), une base absente fait échouer.
    """
    try:
        parametres = charger_parametres_bdd()
        conn = psycopg.connect(parametres.dsn, connect_timeout=5, autocommit=True)
    except (RuntimeError, psycopg.OperationalError) as erreur:
        if os.environ.get("HYDROSIG_EXIGER_BDD") == "1":
            pytest.fail(f"Base PostGIS exigée mais injoignable : {erreur}")
        pytest.skip(f"Base PostGIS non lancée ({erreur.__class__.__name__}) : make bdd-demarrer")
    yield conn
    conn.close()
