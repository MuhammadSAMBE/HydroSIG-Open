"""Le dictionnaire de données commité doit correspondre au modèle déployé."""

from __future__ import annotations

import psycopg
import pytest

from hydrosig import dictionnaire

pytestmark = pytest.mark.bdd


def test_dictionnaire_a_jour(parametres_test) -> None:
    with psycopg.connect(parametres_test.dsn) as conn:
        attendu = dictionnaire.generer(conn)
    actuel = dictionnaire.FICHIER_DICTIONNAIRE.read_text(encoding="utf-8")
    assert actuel == attendu, "Dictionnaire périmé : lancez « make dictionnaire »"


def test_toutes_les_colonnes_sont_commentees(parametres_test) -> None:
    with psycopg.connect(parametres_test.dsn) as conn:
        sans_commentaire = conn.execute(
            """
            SELECT c.table_schema || '.' || c.table_name || '.' || c.column_name
            FROM information_schema.columns c
            JOIN information_schema.tables t USING (table_schema, table_name)
            WHERE c.table_schema IN ('reseau', 'terrain', 'controle')
              AND t.table_type = 'BASE TABLE'
              AND col_description((c.table_schema || '.' || c.table_name)::regclass,
                                  c.ordinal_position) IS NULL
              AND c.column_name NOT LIKE 'id\\_%%'
            """
        ).fetchall()
    assert sans_commentaire == []
