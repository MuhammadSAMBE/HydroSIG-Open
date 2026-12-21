"""Corrections automatiques, limitées aux cas sans ambiguïté et tracées dans controle.correction.

Trois cas seulement :
- extrémité de canalisation à moins de 10 cm de son nœud : recollée sur le nœud ;
- canalisation en double : supprimée, ses branchements et interventions passent sur l'original ;
- regard en double sans aucune canalisation : supprimé.
Tout le reste demande un avis humain (terrain, archives, exploitant).
"""

from __future__ import annotations

import logging

import psycopg
from psycopg.types.json import Jsonb

journal = logging.getLogger(__name__)


def _anomalies(cur: psycopg.Cursor, id_execution: int, regle: str) -> list[tuple]:
    cur.execute(
        "SELECT id_anomalie, id_objet, code_lie, valeur, ST_AsText(geom) FROM controle.anomalie "
        "WHERE id_execution = %s AND code_regle = %s AND statut = 'A_TRAITER' ORDER BY 1",
        (id_execution, regle),
    )
    return cur.fetchall()


def _tracer(cur: psycopg.Cursor, id_anomalie: int, action: str, avant: dict, apres: dict) -> None:
    cur.execute(
        "INSERT INTO controle.correction (id_anomalie, action, avant, apres) "
        "VALUES (%s, %s, %s, %s)",
        (id_anomalie, action, Jsonb(avant), Jsonb(apres)),
    )
    cur.execute(
        "UPDATE controle.anomalie SET statut = 'CORRIGEE_AUTO' WHERE id_anomalie = %s",
        (id_anomalie,),
    )


def _recoller(cur: psycopg.Cursor, id_execution: int, distance_max: float) -> int:
    """Recolle l'extrémité concernée sur son nœud."""
    corrigees = 0
    for id_anomalie, id_canal, _, distance, point in _anomalies(
        cur, id_execution, "TOPO_ACCROCHAGE"
    ):
        if distance > distance_max:
            continue
        cur.execute(
            """
            SELECT ST_AsText(geom),
                   ST_Equals(ST_StartPoint(geom), ST_GeomFromText(%s, 2154)) AS est_amont
            FROM reseau.canalisation WHERE id_canalisation = %s
            """,
            (point, id_canal),
        )
        avant, est_amont = cur.fetchone()
        cur.execute(
            """
            UPDATE reseau.canalisation c SET geom = CASE WHEN %(amont)s
                THEN ST_SetPoint(c.geom, 0,
                    (SELECT n.geom FROM reseau.noeud n WHERE n.id_noeud = c.id_noeud_amont))
                ELSE ST_SetPoint(c.geom, ST_NPoints(c.geom) - 1,
                    (SELECT n.geom FROM reseau.noeud n WHERE n.id_noeud = c.id_noeud_aval)) END
            WHERE c.id_canalisation = %(id)s
            RETURNING ST_AsText(c.geom)
            """,
            {"amont": est_amont, "id": id_canal},
        )
        apres = cur.fetchone()[0]
        _tracer(
            cur,
            id_anomalie,
            f"extrémité {'amont' if est_amont else 'aval'} recollée sur son nœud",
            {"geom": avant},
            {"geom": apres},
        )
        corrigees += 1
    return corrigees


def _supprimer_canalisations_doubles(cur: psycopg.Cursor, id_execution: int) -> int:
    corrigees = 0
    for id_anomalie, id_double, code_original, _, _ in _anomalies(
        cur, id_execution, "TOPO_DOUBLON_CANALISATION"
    ):
        cur.execute(
            "SELECT id_canalisation FROM reseau.canalisation WHERE code = %s", (code_original,)
        )
        original = cur.fetchone()
        if original is None:
            continue
        cur.execute(
            "SELECT to_jsonb(c) - 'geom' || jsonb_build_object('geom', ST_AsText(c.geom)) "
            "FROM reseau.canalisation c WHERE id_canalisation = %s",
            (id_double,),
        )
        avant = cur.fetchone()[0]
        reports = {}
        for table in ("branchement", "intervention"):
            cur.execute(
                f"UPDATE reseau.{table} SET id_canalisation = %s WHERE id_canalisation = %s",
                (original[0], id_double),
            )
            reports[f"{table}s_reportes"] = cur.rowcount
        cur.execute("DELETE FROM reseau.canalisation WHERE id_canalisation = %s", (id_double,))
        _tracer(
            cur,
            id_anomalie,
            f"doublon supprimé, objets rattachés reportés sur {code_original}",
            avant,
            {"supprime": True, **reports},
        )
        corrigees += 1
    return corrigees


def _supprimer_regards_doubles(cur: psycopg.Cursor, id_execution: int) -> int:
    corrigees = 0
    for id_anomalie, id_double, code_original, _, _ in _anomalies(
        cur, id_execution, "TOPO_DOUBLON_NOEUD"
    ):
        cur.execute(
            "SELECT count(*) FROM reseau.canalisation WHERE %s IN (id_noeud_amont, id_noeud_aval)",
            (id_double,),
        )
        if cur.fetchone()[0]:
            # Le doublon porte des canalisations : le choix du regard à garder revient au SIG.
            continue
        cur.execute(
            "SELECT to_jsonb(n) - 'geom' || jsonb_build_object('geom', ST_AsText(n.geom)) "
            "FROM reseau.noeud n WHERE id_noeud = %s",
            (id_double,),
        )
        avant = cur.fetchone()[0]
        cur.execute("DELETE FROM reseau.noeud WHERE id_noeud = %s", (id_double,))
        _tracer(cur, id_anomalie, f"doublon de {code_original} supprimé", avant, {"supprime": True})
        corrigees += 1
    return corrigees


def appliquer(cur: psycopg.Cursor, id_execution: int, seuils: dict) -> dict[str, int]:
    """Applique les corrections automatiques ; renvoie le nombre de corrections par règle."""
    bilan = {
        "TOPO_ACCROCHAGE": _recoller(cur, id_execution, seuils["correction_accrochage_max_m"]),
        "TOPO_DOUBLON_CANALISATION": _supprimer_canalisations_doubles(cur, id_execution),
        "TOPO_DOUBLON_NOEUD": _supprimer_regards_doubles(cur, id_execution),
    }
    journal.info("Corrections automatiques : %s", bilan)
    return bilan
