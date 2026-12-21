"""Tableau de bord qualité : page HTML statique publiée à côté de la carte web.

Les indicateurs viennent de la base (état courant du patrimoine) et des bilans JSON des
étapes d'intégration et de contrôle. La page ne porte aucune date d'exécution : elle ne
change que si les données changent, ce qui la rend versionnable.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import psycopg

from hydrosig.config import DOSSIER_SORTIES
from hydrosig.rapport import rendre
from hydrosig.valorisation.charte import CLASSES, GRAVITES, ORDRE_RESEAUX, RESEAUX

journal = logging.getLogger(__name__)

MATERIAUX_AFFICHES = 7
"""Au-delà, les matériaux sont regroupés dans « Autres » : une barre de plus ne se lit plus."""


def _lignes(cur: psycopg.Cursor, requete: str, parametres: tuple | None = None) -> list[dict]:
    cur.execute(requete, parametres)
    colonnes = [c.name for c in cur.description]
    return [dict(zip(colonnes, ligne, strict=True)) for ligne in cur.fetchall()]


def _lire_bilan(chemin: Path, commande: str) -> dict:
    if not chemin.exists():
        raise FileNotFoundError(f"Bilan absent : {chemin.name}. Lancez « make {commande} ».")
    return json.loads(chemin.read_text(encoding="utf-8"))


def indicateurs(conn: psycopg.Connection, dossier_sorties: Path = DOSSIER_SORTIES) -> dict:
    """Calcule les indicateurs du tableau de bord."""
    controles = _lire_bilan(dossier_sorties / "controles" / "bilan_controles.json", "controles")
    integration = _lire_bilan(
        dossier_sorties / "integration" / "bilan_integration.json", "integration"
    )
    with conn.cursor() as cur:
        precision = _lignes(
            cur,
            """
            SELECT type_reseau, classe_precision_xy AS classe,
                   sum(ST_Length(geom)) / 1000 AS km
            FROM reseau.canalisation GROUP BY 1, 2
            """,
        )
        decennies = _lignes(
            cur,
            """
            SELECT (annee_pose / 10) * 10 AS decennie, sum(ST_Length(geom)) / 1000 AS km
            FROM reseau.canalisation GROUP BY 1 ORDER BY 1 NULLS LAST
            """,
        )
        materiaux = _lignes(
            cur,
            """
            SELECT m.libelle, sum(ST_Length(c.geom)) / 1000 AS km
            FROM reseau.canalisation c JOIN ref.materiau m ON m.code = c.materiau
            GROUP BY 1 ORDER BY 2 DESC
            """,
        )
        par_regle = _lignes(
            cur,
            """
            SELECT code_regle, libelle, gravite, count(*) AS nombre
            FROM controle.v_anomalie
            WHERE id_execution = (SELECT max(id_execution) FROM controle.execution)
              AND statut = 'A_TRAITER'
            GROUP BY 1, 2, 3
            ORDER BY CASE gravite WHEN 'BLOQUANTE' THEN 1 WHEN 'MAJEURE' THEN 2 ELSE 3 END,
                     4 DESC, 1
            """,
        )
        cur.execute("SELECT max(date_leve) FROM reseau.noeud")
        date_donnees = cur.fetchone()[0]

    reseaux = []
    for code in ORDRE_RESEAUX:
        lignes = {p["classe"]: float(p["km"]) for p in precision if p["type_reseau"] == code}
        total = sum(lignes.values())
        reseaux.append(
            {
                "code": code,
                "libelle": RESEAUX[code].libelle,
                "km": total,
                "classes": [
                    {"classe": c, "km": lignes.get(c, 0.0), "part": lignes.get(c, 0.0) / total}
                    for c in CLASSES
                ],
            }
        )
    total_km = sum(r["km"] for r in reseaux)
    km_classe_a = sum(r["classes"][0]["km"] for r in reseaux)

    tete = materiaux[:MATERIAUX_AFFICHES]
    reste = sum(float(m["km"]) for m in materiaux[MATERIAUX_AFFICHES:])
    materiaux = [{"libelle": m["libelle"], "km": float(m["km"])} for m in tete]
    if reste:
        materiaux.append({"libelle": "Autres matériaux", "km": reste})

    iso = controles["qualite_iso19157"]
    evaluation = controles["evaluation"]
    return {
        "date_donnees": date_donnees,
        "total_km": total_km,
        "part_classe_a": km_classe_a / total_km,
        "reseaux": reseaux,
        "decennies": [
            {"libelle": f"{d['decennie']}" if d["decennie"] else "Inconnue", "km": float(d["km"])}
            for d in decennies
        ],
        "materiaux": materiaux,
        "anomalies": {
            "detectees": controles["anomalies"],
            "corrigees_auto": controles["corrigees_auto"],
            "restantes": controles["restantes"],
            "par_gravite": controles["par_gravite"],
            "par_regle": par_regle,
            "bloquantes_restantes": sum(
                r["nombre"] for r in par_regle if r["gravite"] == "BLOQUANTE"
            ),
        },
        "iso": iso,
        "conformes": sum(1 for e in iso if e["conforme"]),
        "evaluation": evaluation,
        "releves": integration["releves"]["comptes"],
        "classes_avant": integration["classes_avant"],
        "classes_apres": integration["classes_apres"],
    }


def ecrire_tableau_bord(conn: psycopg.Connection, dossier: Path) -> dict:
    """Écrit le tableau de bord (index.html) ; renvoie les indicateurs principaux."""
    valeurs = indicateurs(conn)
    rendre(
        "tableau_bord.html.j2",
        dossier / "index.html",
        i=valeurs,
        classes=CLASSES,
        gravites=GRAVITES,
    )
    journal.info("Tableau de bord écrit dans %s", dossier)
    return {
        "lineaire_km": round(valeurs["total_km"], 1),
        "part_classe_a": round(valeurs["part_classe_a"], 3),
        "elements_iso_conformes": f"{valeurs['conformes']}/{len(valeurs['iso'])}",
        "anomalies_restantes": valeurs["anomalies"]["restantes"],
    }
