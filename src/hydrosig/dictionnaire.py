"""Génération du dictionnaire de données depuis le catalogue PostgreSQL.

Le dictionnaire est produit à partir des commentaires SQL (COMMENT ON) : il ne
peut pas diverger du modèle réellement déployé. Un test vérifie qu'il est à jour.
"""

from __future__ import annotations

from pathlib import Path

import psycopg

from hydrosig.config import RACINE

FICHIER_DICTIONNAIRE = RACINE / "02_bdd" / "dictionnaire_donnees.md"
SCHEMAS_DOCUMENTES = ("reseau", "terrain", "controle", "ref", "raepa", "audit")

_REQUETE_RELATIONS = """
SELECT c.relname, CASE c.relkind WHEN 'v' THEN 'vue' ELSE 'table' END,
       coalesce(obj_description(c.oid, 'pg_class'), '')
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = %s AND c.relkind IN ('r', 'v')
ORDER BY c.relkind, c.relname
"""

_REQUETE_COLONNES = """
SELECT a.attname,
       format_type(a.atttypid, a.atttypmod),
       a.attnotnull,
       coalesce(col_description(a.attrelid, a.attnum), ''),
       (SELECT string_agg(DISTINCT fn.nspname || '.' || fc.relname, ', ')
        FROM pg_constraint k
        JOIN pg_class fc ON fc.oid = k.confrelid
        JOIN pg_namespace fn ON fn.oid = fc.relnamespace
        WHERE k.conrelid = a.attrelid AND k.contype = 'f' AND a.attnum = ANY (k.conkey))
FROM pg_attribute a
WHERE a.attrelid = %s::regclass AND a.attnum > 0 AND NOT a.attisdropped
ORDER BY a.attnum
"""


def _echapper(texte: str) -> str:
    return texte.replace("|", "\\|").replace("\n", " ")


def generer(conn: psycopg.Connection) -> str:
    """Construit le dictionnaire au format Markdown."""
    lignes = [
        "# Dictionnaire de données",
        "",
        "Fichier généré par `make dictionnaire` à partir des commentaires SQL. "
        "Ne pas le modifier à la main.",
        "",
        "Les colonnes « Obl. » signalent les champs obligatoires (NOT NULL) "
        "et « Réf. » la table référencée par une clé étrangère.",
    ]
    with conn.cursor() as cur:
        for schema in SCHEMAS_DOCUMENTES:
            cur.execute("SELECT obj_description(%s::regnamespace, 'pg_namespace')", (schema,))
            lignes += ["", f"## Schéma `{schema}`", "", cur.fetchone()[0] or ""]
            cur.execute(_REQUETE_RELATIONS, (schema,))
            for nom, nature, description in cur.fetchall():
                lignes += ["", f"### {schema}.{nom} ({nature})", ""]
                if description:
                    lignes += [_echapper(description), ""]
                lignes += ["| Champ | Type | Obl. | Réf. | Description |", "|---|---|---|---|---|"]
                with conn.cursor() as cur_col:
                    cur_col.execute(_REQUETE_COLONNES, (f"{schema}.{nom}",))
                    for champ, type_sql, obligatoire, commentaire, reference in cur_col:
                        lignes.append(
                            f"| {champ} | {type_sql} | {'oui' if obligatoire else ''} "
                            f"| {reference or ''} | {_echapper(commentaire)} |"
                        )
        lignes += ["", "## Domaines de valeurs", ""]
        lignes += _domaines(cur)
    return "\n".join(lignes) + "\n"


def _domaines(cur: psycopg.Cursor) -> list[str]:
    """Valeurs des tables de référence qui ont un code et un libellé."""
    cur.execute(
        """
        SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'ref' AND c.relkind = 'r'
          AND EXISTS (SELECT 1 FROM pg_attribute a
                      WHERE a.attrelid = c.oid AND a.attname = 'libelle')
        ORDER BY c.relname
        """
    )
    lignes: list[str] = []
    for (table,) in cur.fetchall():
        cur.execute(f"SELECT code, libelle FROM ref.{table} ORDER BY code")
        valeurs = ", ".join(f"`{code}` {libelle}" for code, libelle in cur.fetchall())
        lignes.append(f"- **ref.{table}** : {_echapper(valeurs)}")
    cur.execute("SELECT string_agg(valeur_mm::text, ', ' ORDER BY valeur_mm) FROM ref.diametre")
    lignes.append(f"- **ref.diametre** (mm) : {cur.fetchone()[0]}")
    return lignes


def ecrire(conn: psycopg.Connection, fichier: Path = FICHIER_DICTIONNAIRE) -> Path:
    """Écrit le dictionnaire dans 02_bdd/."""
    fichier.write_text(generer(conn), encoding="utf-8")
    return fichier
