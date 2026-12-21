"""Traçage amont et aval : ce qui s'écoule vers un ouvrage, ou ce qu'atteint un rejet.

Le parcours est fait en base par reseau.tracer (02_bdd/sql/08_tracage.sql). Ce module en
tire un bilan d'exploitation et une couche pour QGIS. Exemples d'usage : les branchements
raccordés en amont d'un poste de refoulement, ou le chemin d'une pollution jusqu'à l'exutoire.
"""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import psycopg

from hydrosig.bdd import lire_gdf
from hydrosig.config import DOSSIER_SORTIES

journal = logging.getLogger(__name__)

DOSSIER_TRACAGE = DOSSIER_SORTIES / "tracage"


def tracer(conn: psycopg.Connection, code: str, sens: str = "aval") -> gpd.GeoDataFrame:
    """Canalisations atteintes depuis le nœud ou la canalisation « code », dans l'ordre."""
    try:
        return lire_gdf(
            conn,
            "SELECT id_canalisation, code, type_reseau, rang, distance_m::float, "
            "ST_AsBinary(geom) AS geom FROM reseau.tracer(%s, %s)",
            (code, sens),
        )
    except psycopg.errors.RaiseException as erreur:
        conn.rollback()
        raise ValueError(erreur.diag.message_primary) from erreur


def bilan(conn: psycopg.Connection, trace: gpd.GeoDataFrame, sens: str, depart: str) -> dict:
    """Linéaire, branchements raccordés, ouvrages traversés et extrémités du traçage.

    Les extrémités sont les têtes de réseau vers l'amont, les points d'arrivée vers l'aval.
    """
    ids = [int(i) for i in trace["id_canalisation"]]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM reseau.branchement WHERE id_canalisation = ANY(%s)", (ids,)
        )
        branchements = cur.fetchone()[0]
        cur.execute(
            """
            SELECT DISTINCT n.code, t.libelle
            FROM reseau.canalisation c
            JOIN reseau.noeud n ON n.id_noeud IN (c.id_noeud_amont, c.id_noeud_aval)
            JOIN reseau.ouvrage o USING (id_noeud)
            JOIN ref.type_ouvrage t ON t.code = o.type_ouvrage
            WHERE c.id_canalisation = ANY(%s) AND n.code <> %s
            ORDER BY n.code
            """,
            (ids, depart),
        )
        ouvrages = [f"{code} ({libelle.lower()})" for code, libelle in cur.fetchall()]
        # Extrémité : nœud du parcours d'où ne part aucune canalisation dans le sens suivi.
        sortie, entree = (
            ("id_noeud_aval", "id_noeud_amont")
            if sens == "aval"
            else ("id_noeud_amont", "id_noeud_aval")
        )
        cur.execute(
            f"""
            SELECT DISTINCT n.code
            FROM reseau.canalisation c JOIN reseau.noeud n ON n.id_noeud = c.{sortie}
            WHERE c.id_canalisation = ANY(%s)
              AND NOT EXISTS (SELECT 1 FROM reseau.canalisation s WHERE s.{entree} = n.id_noeud)
            ORDER BY n.code
            """,
            (ids,),
        )
        extremites = [code for (code,) in cur.fetchall()]
    return {
        "canalisations": len(trace),
        "lineaire_m": round(float(trace.geometry.length.sum()), 1),
        "branchements": branchements,
        "ouvrages": ouvrages,
        "extremites": extremites,
    }


def tracer_et_exporter(
    conn: psycopg.Connection, code: str, sens: str = "aval", dossier: Path = DOSSIER_TRACAGE
) -> dict:
    """Trace, journalise le bilan et écrit la couche dans un GeoPackage pour QGIS."""
    trace = tracer(conn, code, sens)
    if trace.empty:
        raise ValueError(f"Aucune canalisation à l'{sens} de {code}")
    resultat = bilan(conn, trace, sens, code)
    dossier.mkdir(parents=True, exist_ok=True)
    fichier = dossier / f"{code}_{sens}.gpkg"
    trace.to_file(fichier, layer=f"{sens}_{code}", driver="GPKG")
    resultat["fichier"] = str(fichier)
    journal.info(
        "Traçage %s de %s : %d canalisations, %s m, %d branchements",
        sens,
        code,
        resultat["canalisations"],
        f"{resultat['lineaire_m']:.0f}",
        resultat["branchements"],
    )
    if resultat["ouvrages"]:
        journal.info("Ouvrages traversés : %s", ", ".join(resultat["ouvrages"]))
    libelle = "Points d'arrivée" if sens == "aval" else "Têtes de réseau"
    journal.info("%s : %s", libelle, ", ".join(resultat["extremites"]) or "aucune")
    journal.info("Couche écrite : %s", fichier)
    return resultat
