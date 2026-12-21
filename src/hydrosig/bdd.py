"""Accès à la base PostGIS : connexion, création du modèle, lecture et écriture géographiques."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

import geopandas as gpd
import pandas as pd
import psycopg
import shapely

from hydrosig.config import RACINE, SRID_LAMBERT93, ParametresBdd, charger_parametres_bdd

journal = logging.getLogger(__name__)

DOSSIER_SQL = RACINE / "02_bdd" / "sql"
SCHEMAS_METIER = ("audit", "raepa", "controle", "terrain", "reseau", "ref")


@contextmanager
def connexion(parametres: ParametresBdd | None = None) -> Iterator[psycopg.Connection]:
    """Ouvre une connexion ; valide la transaction en sortie, l'annule en cas d'erreur."""
    parametres = parametres or charger_parametres_bdd()
    try:
        # Heure légale française pour les dates d'import et de contrôle des rapports.
        conn = psycopg.connect(
            parametres.dsn, connect_timeout=5, options="-c timezone=Europe/Paris"
        )
    except psycopg.OperationalError as erreur:
        raise RuntimeError(
            f"Base PostGIS injoignable sur {parametres.hote}:{parametres.port}. "
            "Lancez « make bdd-demarrer »."
        ) from erreur
    with conn:
        yield conn


def versions(conn: psycopg.Connection) -> dict[str, str]:
    """Versions de PostgreSQL et de PostGIS du serveur."""
    with conn.cursor() as cur:
        cur.execute("SHOW server_version")
        postgresql = cur.fetchone()[0]
        cur.execute("SELECT postgis_lib_version()")
        postgis = cur.fetchone()[0]
    return {"postgresql": postgresql, "postgis": postgis}


def scripts_sql(dossier: Path = DOSSIER_SQL) -> list[Path]:
    """Scripts du modèle, dans l'ordre de leur préfixe numérique."""
    return sorted(dossier.glob("[0-9][0-9]_*.sql"))


def initialiser_modele(conn: psycopg.Connection, scripts: Iterable[Path] | None = None) -> None:
    """Supprime puis recrée tous les schémas métier dans une seule transaction.

    Une erreur dans un script annule tout : la base n'est jamais laissée à moitié créée.
    """
    with conn.cursor() as cur:
        for schema in SCHEMAS_METIER:
            cur.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        for script in scripts or scripts_sql():
            journal.info("Exécution de %s", script.relative_to(RACINE))
            try:
                cur.execute(script.read_text(encoding="utf-8"))
            except psycopg.Error as erreur:
                raise RuntimeError(f"Échec du script {script.name} : {erreur}") from erreur


def lire_gdf(
    conn: psycopg.Connection, requete: str, parametres: tuple | dict | None = None
) -> gpd.GeoDataFrame:
    """Exécute une requête dont la colonne « geom » est renvoyée en WKB (ST_AsBinary)."""
    with conn.cursor() as cur:
        cur.execute(requete, parametres)
        colonnes = [c.name for c in cur.description]
        lignes = cur.fetchall()
    df = pd.DataFrame(lignes, columns=colonnes)
    geometries = shapely.from_wkb([bytes(g) if g is not None else None for g in df.pop("geom")])
    return gpd.GeoDataFrame(df, geometry=geometries, crs=SRID_LAMBERT93)


def compter(conn: psycopg.Connection, requete: str, parametres: tuple | None = None) -> int:
    """Renvoie la première valeur de la première ligne (comptages de vérification)."""
    with conn.cursor() as cur:
        cur.execute(requete, parametres)
        return cur.fetchone()[0]
