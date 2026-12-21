"""Mesure du taux de détection, possible ici parce que les erreurs ont été injectées et listées.

Sur un vrai patrimoine on ne connaît pas les erreurs : cette évaluation sert à régler
les règles et à montrer ce qu'elles trouvent et ce qu'elles manquent.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import psycopg

journal = logging.getLogger(__name__)

# Règles qui doivent signaler chaque type d'erreur injectée.
REGLES_ATTENDUES: dict[str, set[str]] = {
    "CONTRE_PENTE": {"HYD_CONTRE_PENTE"},
    "SENS_INVERSE": {"HYD_SENS_INVERSE"},
    "NOEUD_ORPHELIN": {"TOPO_NOEUD_ISOLE"},
    # Quand l'original a été déplacé par le levé, le doublon reste seul : il est alors isolé.
    "DOUBLON_NOEUD": {"TOPO_DOUBLON_NOEUD", "TOPO_NOEUD_ISOLE"},
    "DOUBLON_CANALISATION": {"TOPO_DOUBLON_CANALISATION"},
    "CANALISATION_NON_CONNECTEE": {"TOPO_EXTREMITE_LIBRE"},
    "ACCROCHAGE": {"TOPO_ACCROCHAGE"},
    "ATTRIBUT_MANQUANT": {
        "ATT_MATERIAU_INCONNU",
        "ATT_DIAMETRE_ABSENT",
        "ATT_ANNEE_ABSENTE",
        "ATT_RADIER_ABSENT",
    },
    "DIAMETRE_INCOHERENT": {"ATT_COUPLE_MATERIAU_DN"},
    "DIAMETRE_DECROISSANT": {"HYD_DN_DECROISSANT"},
    "DECALAGE_XY": {"TOPO_ECART_LEVE_XY"},
    "Z_TN_ABERRANT": {"TOPO_ECART_LEVE_Z", "TOPO_Z_MNT"},
    "AUTO_INTERSECTION": {"TOPO_AUTO_INTERSECTION"},
}


def _anomalies(cur: psycopg.Cursor, id_execution: int) -> pd.DataFrame:
    cur.execute(
        "SELECT id_anomalie, code_regle, code_objet, code_lie FROM controle.anomalie "
        "WHERE id_execution = %s",
        (id_execution,),
    )
    return pd.DataFrame(
        cur.fetchall(), columns=["id_anomalie", "code_regle", "code_objet", "code_lie"]
    )


def _deja_corriges(cur: psycopg.Cursor, id_execution: int) -> set[str]:
    """Objets corrigés avant ce passage : mis à jour par un levé, ou corrigés
    automatiquement lors d'un passage précédent. Leur erreur a pu disparaître."""
    cur.execute(
        """
        SELECT n.code FROM terrain.releve r JOIN reseau.noeud n USING (id_noeud)
        WHERE r.statut = 'APPARIE'
        UNION
        SELECT code_objet FROM controle.anomalie
        WHERE statut = 'CORRIGEE_AUTO' AND id_execution < %s
        """,
        (id_execution,),
    )
    return {ligne[0] for ligne in cur.fetchall()}


def evaluer(cur: psycopg.Cursor, id_execution: int, fichier_erreurs: Path) -> dict | None:
    """Compare les anomalies d'un passage avec le manifeste des erreurs injectées."""
    if not fichier_erreurs.exists():
        journal.warning("Pas de manifeste d'erreurs (%s) : évaluation ignorée", fichier_erreurs)
        return None
    erreurs = pd.read_csv(fichier_erreurs, sep=";", dtype=str)
    anomalies = _anomalies(cur, id_execution)
    corriges = _deja_corriges(cur, id_execution)

    statuts = []
    for e in erreurs.itertuples():
        attendues = REGLES_ATTENDUES[e.type_erreur]
        trouvees = anomalies[
            anomalies["code_regle"].isin(attendues) & (anomalies["code_objet"] == e.code_objet)
        ]
        if len(trouvees):
            statuts.append("DETECTEE")
        elif e.code_objet in corriges:
            statuts.append("DEJA_CORRIGEE")
        else:
            statuts.append("MANQUEE")
    erreurs["statut"] = statuts

    par_type = []
    for type_erreur, groupe in erreurs.groupby("type_erreur", sort=True):
        compte = groupe["statut"].value_counts()
        par_type.append(
            {
                "type_erreur": type_erreur,
                "injectees": len(groupe),
                "detectees": int(compte.get("DETECTEE", 0)),
                "deja_corrigees": int(compte.get("DEJA_CORRIGEE", 0)),
                "manquees": groupe.loc[groupe["statut"] == "MANQUEE", "code_objet"].tolist(),
                "regles": sorted(REGLES_ATTENDUES[type_erreur]),
            }
        )

    # Chaque anomalie est rapprochée d'une erreur : directement (bonne règle, bon objet),
    # ou indirectement (l'objet, ou l'objet de référence, porte une autre erreur).
    objets_errones = set(erreurs["code_objet"]) | set(erreurs["code_lie"].dropna())
    cle_attendue = {
        (regle, e.code_objet)
        for e in erreurs.itertuples()
        for regle in REGLES_ATTENDUES[e.type_erreur]
    }
    classes = []
    for a in anomalies.itertuples():
        if (a.code_regle, a.code_objet) in cle_attendue:
            classes.append("ATTENDUE")
        elif a.code_objet in objets_errones or a.code_lie in objets_errones:
            classes.append("INDUITE")
        else:
            classes.append("NON_EXPLIQUEE")
    anomalies["classe"] = classes

    par_regle = []
    for regle, groupe in anomalies.groupby("code_regle", sort=True):
        compte = groupe["classe"].value_counts()
        par_regle.append(
            {
                "code_regle": regle,
                "anomalies": len(groupe),
                "attendues": int(compte.get("ATTENDUE", 0)),
                "induites": int(compte.get("INDUITE", 0)),
                "non_expliquees": groupe.loc[
                    groupe["classe"] == "NON_EXPLIQUEE", "code_objet"
                ].tolist(),
            }
        )

    detectees = int((erreurs["statut"] == "DETECTEE").sum())
    corrigees = int((erreurs["statut"] == "DEJA_CORRIGEE").sum())
    expliquees = int((anomalies["classe"] != "NON_EXPLIQUEE").sum())
    bilan = {
        "injectees": len(erreurs),
        "detectees": detectees,
        "deja_corrigees": corrigees,
        "manquees": len(erreurs) - detectees - corrigees,
        "taux_detection": detectees / len(erreurs),
        "taux_traitement": (detectees + corrigees) / len(erreurs),
        "anomalies": len(anomalies),
        "anomalies_expliquees": expliquees,
        "precision": expliquees / len(anomalies) if len(anomalies) else 1.0,
        "par_type": par_type,
        "par_regle": par_regle,
    }
    journal.info(
        "Évaluation : %d erreurs injectées, %d détectées, %d déjà corrigées, "
        "%d anomalies dont %d expliquées",
        bilan["injectees"],
        detectees,
        corrigees,
        bilan["anomalies"],
        expliquees,
    )
    return bilan
