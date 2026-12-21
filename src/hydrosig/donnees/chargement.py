"""Chargement d'un réseau (codes métier) dans le schéma reseau de PostGIS."""

from __future__ import annotations

import logging
import math
from pathlib import Path

import pandas as pd
import psycopg
import shapely

from hydrosig.donnees.generateur import Reseau

journal = logging.getLogger(__name__)


def _v(valeur):
    """Valeur Python simple pour psycopg : NaN et NaT deviennent NULL, numpy devient natif."""
    if valeur is None:
        return None
    if isinstance(valeur, float) and math.isnan(valeur):
        return None
    if valeur is pd.NaT:
        return None
    if hasattr(valeur, "item"):
        return valeur.item()
    return valeur


def _colonne(table: pd.DataFrame, nom: str) -> list:
    return [_v(v) for v in table[nom]] if nom in table else [None] * len(table)


def _identifiants(cur: psycopg.Cursor, table: str, cle: str) -> dict[str, int]:
    cur.execute(f"SELECT code, {cle} FROM reseau.{table}")
    return dict(cur.fetchall())


def charger_mnt(conn: psycopg.Connection, chemin: Path) -> int:
    """Charge le MNT dans ref.mnt en dalles de 100 x 100 pixels ; renvoie le nombre de dalles."""
    with conn.cursor() as cur:
        # Lecture d'un GeoTIFF en mémoire : le pilote GDAL doit être autorisé pour la session.
        cur.execute("SET LOCAL postgis.gdal_enabled_drivers = 'GTiff'")
        cur.execute("TRUNCATE ref.mnt RESTART IDENTITY")
        cur.execute(
            "INSERT INTO ref.mnt (rast) "
            "SELECT ST_Tile(ST_SetSRID(ST_FromGDALRaster(%s), 2154), 100, 100)",
            (chemin.read_bytes(),),
        )
        cur.execute("SELECT count(*) FROM ref.mnt")
        dalles = cur.fetchone()[0]
    journal.info("MNT chargé : %d dalles", dalles)
    return dalles


def charger_reseau(conn: psycopg.Connection, reseau: Reseau) -> dict[str, int]:
    """Vide le schéma reseau puis y charge le réseau ; renvoie les comptages vérifiés en base."""
    n, c, b, i = reseau.noeuds, reseau.canalisations, reseau.branchements, reseau.interventions
    with conn.cursor() as cur:
        cur.execute(
            # Une nouvelle base repart sans import ni contrôle : les lots déjà intégrés
            # doivent pouvoir l'être à nouveau, et les anomalies visent les anciens objets.
            "TRUNCATE reseau.intervention, reseau.ouvrage, reseau.regard, reseau.branchement, "
            "reseau.canalisation, reseau.noeud, terrain.lot_import, controle.execution "
            "RESTART IDENTITY CASCADE"
        )
        cur.executemany(
            """
            INSERT INTO reseau.noeud (code, nature, type_reseau, z_tn, z_radier,
                incertitude_xy_m, incertitude_z_m, source, date_leve, annee_pose,
                qualite_annee, etat, commentaire, geom)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    coalesce(%s, 'INC'), coalesce(%s, 'INC'), %s, ST_GeomFromWKB(%s, 2154))
            """,
            list(
                zip(
                    n["code"],
                    n["nature"],
                    n["type_reseau"],
                    _colonne(n, "z_tn"),
                    _colonne(n, "z_radier"),
                    _colonne(n, "incertitude_xy_m"),
                    _colonne(n, "incertitude_z_m"),
                    [s or "INC" for s in _colonne(n, "source")],
                    _colonne(n, "date_leve"),
                    _colonne(n, "annee_pose"),
                    _colonne(n, "qualite_annee"),
                    _colonne(n, "etat"),
                    _colonne(n, "commentaire"),
                    shapely.to_wkb(n.geometry.values),
                    strict=True,
                )
            ),
        )
        id_noeud = _identifiants(cur, "noeud", "id_noeud")

        regards = n[n["nature"] == "REGARD"]
        cur.executemany(
            "INSERT INTO reseau.regard (id_noeud, type_regard, forme, dimension_mm) "
            "VALUES (%s, %s, %s, %s)",
            list(
                zip(
                    [id_noeud[k] for k in regards["code"]],
                    _colonne(regards, "type_regard"),
                    _colonne(regards, "forme"),
                    _colonne(regards, "dimension_mm"),
                    strict=True,
                )
            ),
        )

        cur.executemany(
            """
            INSERT INTO reseau.canalisation (code, type_reseau, fonction, mode_circulation,
                id_noeud_amont, id_noeud_aval, materiau, diametre_mm, fe_amont, fe_aval,
                profondeur_moy_m, annee_pose, qualite_annee, etat, incertitude_xy_m,
                incertitude_z_m, source, date_leve, geom)
            VALUES (%s, %s, %s, %s, %s, %s, coalesce(%s, 'INC'), %s, %s, %s, %s, %s,
                    coalesce(%s, 'INC'), coalesce(%s, 'INC'), %s, %s, coalesce(%s, 'INC'), %s,
                    ST_GeomFromWKB(%s, 2154))
            """,
            list(
                zip(
                    c["code"],
                    c["type_reseau"],
                    c["fonction"],
                    c["mode_circulation"],
                    [id_noeud.get(k) for k in _colonne(c, "code_amont")],
                    [id_noeud.get(k) for k in _colonne(c, "code_aval")],
                    _colonne(c, "materiau"),
                    _colonne(c, "diametre_mm"),
                    _colonne(c, "fe_amont"),
                    _colonne(c, "fe_aval"),
                    _colonne(c, "profondeur_moy_m"),
                    _colonne(c, "annee_pose"),
                    _colonne(c, "qualite_annee"),
                    _colonne(c, "etat"),
                    _colonne(c, "incertitude_xy_m"),
                    _colonne(c, "incertitude_z_m"),
                    _colonne(c, "source"),
                    _colonne(c, "date_leve"),
                    shapely.to_wkb(c.geometry.values),
                    strict=True,
                )
            ),
        )
        id_canal = _identifiants(cur, "canalisation", "id_canalisation")

        cur.executemany(
            """
            INSERT INTO reseau.branchement (code, type_reseau, id_canalisation, id_parcelle,
                materiau, diametre_mm, presence_boite, profondeur_boite_m, annee_pose, etat,
                incertitude_xy_m, source, geom)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, coalesce(%s, 'INC'), %s,
                    coalesce(%s, 'INC'), ST_GeomFromWKB(%s, 2154))
            """,
            list(
                zip(
                    b["code"],
                    b["type_reseau"],
                    [id_canal[k] for k in b["code_canalisation"]],
                    _colonne(b, "id_parcelle"),
                    _colonne(b, "materiau"),
                    _colonne(b, "diametre_mm"),
                    _colonne(b, "presence_boite"),
                    _colonne(b, "profondeur_boite_m"),
                    _colonne(b, "annee_pose"),
                    _colonne(b, "etat"),
                    _colonne(b, "incertitude_xy_m"),
                    _colonne(b, "source"),
                    shapely.to_wkb(b.geometry.values),
                    strict=True,
                )
            ),
        )
        id_branchement = _identifiants(cur, "branchement", "id_branchement")

        ouvrages = n[n["nature"] == "OUVRAGE"]
        cur.executemany(
            """
            INSERT INTO reseau.ouvrage (id_noeud, type_ouvrage, nom, diametre_mm, id_branchement,
                nb_pompes, debit_nominal_m3h, milieu_recepteur)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            list(
                zip(
                    [id_noeud[k] for k in ouvrages["code"]],
                    ouvrages["type_ouvrage"],
                    _colonne(ouvrages, "nom"),
                    _colonne(ouvrages, "diametre_mm"),
                    [id_branchement.get(k) for k in _colonne(ouvrages, "code_branchement")],
                    _colonne(ouvrages, "nb_pompes"),
                    _colonne(ouvrages, "debit_nominal_m3h"),
                    _colonne(ouvrages, "milieu_recepteur"),
                    strict=True,
                )
            ),
        )

        if len(i):
            cur.executemany(
                """
                INSERT INTO reseau.intervention (code, type_intervention, date_intervention,
                    entreprise, description, defaillance, id_canalisation, geom)
                VALUES (%s, %s, %s, %s, %s, %s, %s, ST_GeomFromWKB(%s, 2154))
                """,
                list(
                    zip(
                        i["code"],
                        i["type_intervention"],
                        _colonne(i, "date_intervention"),
                        _colonne(i, "entreprise"),
                        _colonne(i, "description"),
                        _colonne(i, "defaillance"),
                        [id_canal.get(k) for k in i["code_canalisation"]],
                        shapely.to_wkb(i.geometry.values),
                        strict=True,
                    )
                ),
            )

        comptages = {}
        for table in ("noeud", "regard", "ouvrage", "canalisation", "branchement", "intervention"):
            cur.execute(f"SELECT count(*) FROM reseau.{table}")
            comptages[table] = cur.fetchone()[0]
    attendus = {
        "noeud": len(n),
        "regard": len(regards),
        "ouvrage": len(ouvrages),
        "canalisation": len(c),
        "branchement": len(b),
        "intervention": len(i),
    }
    if comptages != attendus:
        raise RuntimeError(f"Chargement incomplet : attendu {attendus}, obtenu {comptages}")
    journal.info("Base chargée : %s", comptages)
    return comptages
