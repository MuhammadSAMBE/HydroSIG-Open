"""Intégration de tous les livrables reçus, puis bilan et rapport d'intégration."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

import psycopg

from hydrosig.bdd import connexion, lire_gdf
from hydrosig.config import DOSSIER_SORTIES
from hydrosig.integration.lots import charger_parametres
from hydrosig.integration.plan_scanne import integrer_plan
from hydrosig.integration.recolements import integrer_recolements
from hydrosig.integration.releves import integrer_releves
from hydrosig.rapport import rendre

journal = logging.getLogger(__name__)

DOSSIER_RECU = DOSSIER_SORTIES / "terrain_recu"
DOSSIER_INTEGRATION = DOSSIER_SORTIES / "integration"


def _classes(cur: psycopg.Cursor) -> dict[str, dict[str, int]]:
    """Nœuds d'assainissement par classe de précision XY et par source."""
    cur.execute(
        """
        SELECT classe_precision_xy, count(*) FROM reseau.noeud
        WHERE type_reseau IN ('EU', 'UNI', 'EP') GROUP BY 1 ORDER BY 1
        """
    )
    return dict(cur.fetchall())


def _statistiques_ecarts(cur: psycopg.Cursor) -> list[dict]:
    """Écarts base / terrain des points appariés, par zone de précision d'origine."""
    cur.execute(
        """
        SELECT methode_appariement, count(*),
            round(percentile_cont(0.5) WITHIN GROUP (ORDER BY ecart_xy_m)::numeric, 2),
            round(percentile_cont(0.95) WITHIN GROUP (ORDER BY ecart_xy_m)::numeric, 2),
            round(max(ecart_xy_m), 2),
            round(percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(ecart_z_tn_m))::numeric, 2),
            round(max(abs(ecart_z_tn_m)), 2),
            round(percentile_cont(0.5) WITHIN GROUP (ORDER BY abs(ecart_radier_m))::numeric, 2),
            round(max(abs(ecart_radier_m)), 2)
        FROM terrain.releve WHERE statut = 'APPARIE' GROUP BY 1 ORDER BY 1
        """
    )
    cles = ("methode", "nombre", "xy_med", "xy_p95", "xy_max", "z_med", "z_max", "fe_med", "fe_max")
    return [dict(zip(cles, ligne, strict=True)) for ligne in cur.fetchall()]


def _non_integres(cur: psycopg.Cursor) -> list[dict]:
    cur.execute(
        """
        SELECT l.nom_fichier, r.matricule, coalesce(r.code_objet, ''), r.statut, r.motif,
               round(r.x, 2), round(r.y, 2)
        FROM terrain.releve r JOIN terrain.lot_import l USING (id_lot)
        WHERE r.statut <> 'APPARIE' ORDER BY r.statut, l.nom_fichier, r.matricule
        """
    )
    cles = ("fichier", "matricule", "code", "statut", "motif", "x", "y")
    return [dict(zip(cles, ligne, strict=True)) for ligne in cur.fetchall()]


def _gros_ecarts(cur: psycopg.Cursor, seuil_m: float = 2.0) -> list[dict]:
    """Regards déplacés de plus de deux mètres par le levé : à signaler au service."""
    cur.execute(
        """
        SELECT n.code, r.matricule, round(r.ecart_xy_m, 2), round(r.ecart_z_tn_m, 2)
        FROM terrain.releve r JOIN reseau.noeud n USING (id_noeud)
        WHERE r.statut = 'APPARIE' AND r.ecart_xy_m > %s ORDER BY r.ecart_xy_m DESC
        """,
        (seuil_m,),
    )
    return [
        dict(zip(("code", "matricule", "ecart_xy", "ecart_z"), ligne, strict=True))
        for ligne in cur.fetchall()
    ]


def _lots(cur: psycopg.Cursor) -> list[dict]:
    cur.execute(
        """
        SELECT type_fichier, nom_fichier, left(empreinte_sha256, 12), nb_lus, nb_integres,
               nb_rejetes, to_char(date_import, 'DD/MM/YYYY HH24:MI')
        FROM terrain.lot_import ORDER BY id_lot
        """
    )
    cles = ("type", "fichier", "sha", "lus", "integres", "rejetes", "date")
    return [dict(zip(cles, ligne, strict=True)) for ligne in cur.fetchall()]


def _exporter_couches(conn: psycopg.Connection, fichier: Path) -> None:
    """Relevés et objets de récolement en GeoPackage, pour vérification dans QGIS."""
    fichier.unlink(missing_ok=True)
    releves = lire_gdf(
        conn,
        """
        SELECT r.id_releve, l.nom_fichier, r.matricule, r.code_objet, r.statut,
               r.methode_appariement, r.motif, r.distance_appariement_m::float,
               r.ecart_xy_m::float, r.ecart_z_tn_m::float, r.ecart_radier_m::float,
               ST_AsBinary(r.geom) AS geom
        FROM terrain.releve r JOIN terrain.lot_import l USING (id_lot)
        """,
    )
    if len(releves):
        releves.to_file(fichier, layer="releves", driver="GPKG")
    objets = lire_gdf(
        conn,
        """
        SELECT o.id_objet, l.nom_fichier, o.calque, o.type_entite, o.code_objet, o.statut,
               o.motif, ST_AsBinary(o.geom) AS geom
        FROM terrain.objet_recolement o JOIN terrain.lot_import l USING (id_lot)
        WHERE o.type_entite <> 'TEXT'
        """,
    )
    for type_geom, nom in (("Point", "recolement_points"), ("LineString", "recolement_lignes")):
        partie = objets[objets.geom_type == type_geom]
        if len(partie):
            partie.to_file(fichier, layer=nom, driver="GPKG")


def integrer(dossier_recu: Path = DOSSIER_RECU, dossier: Path = DOSSIER_INTEGRATION) -> dict:
    """Intègre relevés, récolements et plan scanné présents dans le dossier reçu."""
    if not dossier_recu.exists():
        raise FileNotFoundError(
            f"Dossier des livrables introuvable : {dossier_recu}. Lancez « make donnees »."
        )
    parametres = charger_parametres()
    dossier.mkdir(parents=True, exist_ok=True)
    releves = sorted(dossier_recu.glob("releves_*.csv"))
    dxf = sorted(dossier_recu.glob("*.dxf"))
    scans = sorted(dossier_recu.glob("*_scan.png"))
    journal.info(
        "Livrables trouvés : %d relevés CSV, %d DXF, %d plans scannés",
        len(releves),
        len(dxf),
        len(scans),
    )

    with connexion() as conn:
        with conn.cursor() as cur:
            classes_avant = _classes(cur)
        bilan_releves = integrer_releves(conn, releves, parametres["releves"])
        bilans_dxf = integrer_recolements(conn, dxf, parametres["recolements"])
        bilans_plans = []
        for scan in scans:
            calage = scan.with_name(scan.name.replace("_scan.png", "_points_calage.csv"))
            if not calage.exists():
                raise FileNotFoundError(f"Points de calage absents pour {scan.name} : {calage}")
            bilan_plan = integrer_plan(conn, scan, calage, dossier, parametres["plan_scanne"])
            bilans_plans.append(bilan_plan)
        with conn.cursor() as cur:
            contexte = {
                "lots": _lots(cur),
                "classes_avant": classes_avant,
                "classes_apres": _classes(cur),
                "ecarts": _statistiques_ecarts(cur),
                "non_integres": _non_integres(cur),
                "gros_ecarts": _gros_ecarts(cur),
            }
        _exporter_couches(conn, dossier / "integration.gpkg")

    bilan = {
        "releves": asdict(bilan_releves),
        "recolements": [asdict(b) for b in bilans_dxf],
        "plans": bilans_plans,
        "classes_avant": classes_avant,
        "classes_apres": contexte["classes_apres"],
    }
    (dossier / "bilan_integration.json").write_text(
        json.dumps(bilan, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    rendre(
        "rapport_integration.html.j2",
        dossier / "rapport_integration.html",
        parametres=parametres,
        bilan_releves=bilan_releves,
        bilans_dxf=bilans_dxf,
        bilans_plans=bilans_plans,
        **contexte,
    )
    journal.info("Rapport d'intégration : %s", dossier / "rapport_integration.html")
    return bilan
