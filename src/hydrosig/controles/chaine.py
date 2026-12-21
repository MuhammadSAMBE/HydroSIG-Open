"""Passage complet de contrôle : règles, corrections automatiques, vérification, rapports."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import psycopg

from hydrosig.bdd import connexion
from hydrosig.config import DOSSIER_SORTIES
from hydrosig.controles.corrections import appliquer
from hydrosig.controles.evaluation import evaluer
from hydrosig.controles.export import carte_anomalies, exporter_anomalies, lire_anomalies
from hydrosig.controles.regles import (
    Catalogue,
    charger_catalogue,
    compter,
    enregistrer_regles,
    executer_regle,
    ouvrir_execution,
    population,
)
from hydrosig.rapport import rendre

journal = logging.getLogger(__name__)

DOSSIER_CONTROLES = DOSSIER_SORTIES / "controles"
FICHIER_ERREURS = DOSSIER_SORTIES / "donnees" / "erreurs_injectees.csv"


def executer_regles(cur: psycopg.Cursor, catalogue: Catalogue, id_execution: int) -> list[dict]:
    """Exécute toutes les règles ; renvoie, par règle, anomalies et population contrôlée."""
    resultats = []
    for regle in catalogue.regles:
        nombre, duree = executer_regle(cur, regle, catalogue.parametres_sql, id_execution)
        resultats.append(
            {
                "code": regle.code,
                "famille": regle.famille,
                "libelle": regle.libelle,
                "gravite": regle.gravite,
                "element": regle.element,
                "correction_auto": regle.correction_auto,
                "anomalies": nombre,
                "population": population(cur, regle),
                "duree_s": round(duree, 2),
            }
        )
        journal.info("%-28s %4d anomalies (%.2f s)", regle.code, nombre, duree)
    return resultats


def reporter_acceptations(cur: psycopg.Cursor, id_execution: int) -> dict[str, int]:
    """Reprend les anomalies infirmées sur le terrain lors des passages précédents.

    Une anomalie justifiée une fois n'a pas à être revérifiée à chaque contrôle : elle est
    reconnue par sa règle, son objet et l'objet lié, et reprend statut et justification.
    """
    cur.execute(
        """
        UPDATE controle.anomalie a
        SET statut = 'ACCEPTEE', verification_terrain = p.verification_terrain,
            commentaire_terrain = p.commentaire_terrain, date_verification = p.date_verification
        FROM (
            SELECT DISTINCT ON (code_regle, code_objet, code_lie)
                   code_regle, code_objet, code_lie,
                   verification_terrain, commentaire_terrain, date_verification
            FROM controle.anomalie
            WHERE statut = 'ACCEPTEE' AND id_execution < %(execution)s
            ORDER BY code_regle, code_objet, code_lie, date_verification DESC NULLS LAST
        ) p
        WHERE a.id_execution = %(execution)s AND a.statut = 'A_TRAITER'
          AND a.code_regle = p.code_regle
          AND a.code_objet IS NOT DISTINCT FROM p.code_objet
          AND a.code_lie IS NOT DISTINCT FROM p.code_lie
        RETURNING a.code_regle
        """,
        {"execution": id_execution},
    )
    acceptees: dict[str, int] = {}
    for (code,) in cur.fetchall():
        acceptees[code] = acceptees.get(code, 0) + 1
    if acceptees:
        journal.info("Acceptations reprises du terrain : %d", sum(acceptees.values()))
    return acceptees


def qualite_iso(resultats: list[dict], conformite: dict[str, float]) -> list[dict]:
    """Taux d'erreur par élément de qualité, avant et après correction, et verdict."""
    elements = []
    for element, seuil in conformite.items():
        regles = [r for r in resultats if r["element"] == element]
        if not regles:
            continue
        controles = sum(r["population"] for r in regles)
        avant = sum(r["anomalies"] for r in regles)
        apres = sum(r["restantes"] for r in regles)
        taux_apres = apres / controles if controles else 0.0
        elements.append(
            {
                "element": element,
                "regles": [r["code"] for r in regles],
                "controles": controles,
                "anomalies": avant,
                "taux_avant": avant / controles if controles else 0.0,
                "restantes": apres,
                "taux_apres": taux_apres,
                "seuil": seuil,
                "conforme": taux_apres <= seuil,
            }
        )
    return elements


def controler(
    dossier: Path = DOSSIER_CONTROLES,
    fichier_erreurs: Path = FICHIER_ERREURS,
    corriger: bool = True,
) -> dict:
    """Contrôle la base, applique les corrections sûres et produit couche, carte et rapport."""
    catalogue = charger_catalogue()
    dossier.mkdir(parents=True, exist_ok=True)
    with connexion() as conn:
        with conn.cursor() as cur:
            enregistrer_regles(cur, catalogue)
            id_execution = ouvrir_execution(cur, catalogue)
            resultats = executer_regles(cur, catalogue, id_execution)
            acceptees = reporter_acceptations(cur, id_execution)
            corrections = appliquer(cur, id_execution, catalogue.seuils) if corriger else {}
            # Second passage sans écriture : ce qui reste réellement après correction.
            # Une anomalie infirmée sur le terrain n'est pas une non-conformité.
            for r, regle in zip(resultats, catalogue.regles, strict=True):
                r["corrigees"] = corrections.get(r["code"], 0)
                r["acceptees"] = acceptees.get(r["code"], 0)
                r["restantes"] = compter(cur, regle, catalogue.parametres_sql) - r["acceptees"]
            evaluation = evaluer(cur, id_execution, fichier_erreurs)
            # now() vaut l'heure de début de la transaction : clock_timestamp() donne la fin.
            cur.execute(
                "UPDATE controle.execution SET date_fin = clock_timestamp() "
                "WHERE id_execution = %s "
                "RETURNING to_char(date_debut, 'DD/MM/YYYY HH24:MI')",
                (id_execution,),
            )
            date_controle = cur.fetchone()[0]
        conn.commit()
        exporter_anomalies(conn, id_execution, dossier / "anomalies.gpkg")
        carte_anomalies(conn, id_execution, dossier / "carte_anomalies.png")
        anomalies = lire_anomalies(conn, id_execution)

    elements = qualite_iso(resultats, catalogue.conformite)
    bilan = {
        "id_execution": id_execution,
        "anomalies": sum(r["anomalies"] for r in resultats),
        "corrigees_auto": sum(corrections.values()),
        "acceptees_terrain": sum(acceptees.values()),
        "restantes": sum(r["restantes"] for r in resultats),
        "par_gravite": anomalies["gravite"].value_counts().to_dict(),
        "regles": resultats,
        "qualite_iso19157": elements,
        "evaluation": evaluation,
    }
    (dossier / "bilan_controles.json").write_text(
        json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    rendre(
        "rapport_controles.html.j2",
        dossier / "rapport_controles.html",
        date_controle=date_controle,
        bilan=bilan,
        resultats=resultats,
        elements=elements,
        evaluation=evaluation,
        anomalies=anomalies.drop(columns=anomalies.geometry.name).to_dict("records"),
        seuils=catalogue.seuils,
    )
    journal.info(
        "Contrôle terminé : %d anomalies, %d corrigées automatiquement, %d restantes. Rapport : %s",
        bilan["anomalies"],
        bilan["corrigees_auto"],
        bilan["restantes"],
        dossier / "rapport_controles.html",
    )
    return bilan
