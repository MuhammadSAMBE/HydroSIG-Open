"""Retour des saisies QField en base : visites de regards et vérification des anomalies.

Règles d'intégration :
- une visite devient une intervention VISITE sur le regard et met à jour son état ;
  un écart de plus de 10 cm entre profondeur mesurée et profondeur en base est signalé ;
- une anomalie infirmée et justifiée passe au statut ACCEPTEE ; confirmée ou non
  vérifiable, elle reste à traiter, avec le constat de l'agent ;
- un objet non répertorié n'entre pas en base : il est listé pour un levé ou un
  récolement, seuls à donner une position et des cotes fiables.

Le fichier est repéré par son empreinte : une seconde intégration est refusée.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd
import psycopg
import pyogrio

from hydrosig.integration.lots import clore_lot, ouvrir_lot
from hydrosig.qfield.saisies import LISTES

journal = logging.getLogger(__name__)

ECART_PROFONDEUR_M = 0.10


def _libelle(liste: str, code) -> str | None:
    return dict(LISTES[liste]).get(code) if pd.notna(code) else None


def _description(v) -> str:
    """Texte de l'intervention, lisible dans la fiche du regard."""
    morceaux = []
    if _libelle("tampon", v.tampon):
        morceaux.append(f"Tampon : {_libelle('tampon', v.tampon).lower()}")
    if _libelle("encrassement", v.encrassement):
        morceaux.append(f"Encrassement : {_libelle('encrassement', v.encrassement).lower()}")
    if pd.notna(v.eaux_claires) and bool(v.eaux_claires):
        morceaux.append("Arrivée d'eaux claires parasites")
    if pd.notna(v.profondeur_mesuree_m):
        morceaux.append(f"Profondeur mesurée {v.profondeur_mesuree_m:.2f} m".replace(".", ","))
    if pd.notna(v.commentaire) and v.commentaire.strip():
        morceaux.append(v.commentaire.strip())
    return ". ".join(morceaux) + "." if morceaux else "Visite sans observation."


def _visites(cur: psycopg.Cursor, visites: pd.DataFrame) -> dict:
    bilan = {"lues": len(visites), "integrees": 0, "rejets": [], "ecarts_profondeur": []}
    cur.execute("SELECT code FROM ref.etat")
    etats = {code for (code,) in cur.fetchall()}
    for v in visites.itertuples():
        cur.execute(
            "SELECT id_noeud, profondeur FROM reseau.noeud WHERE code = %s", (v.code_regard,)
        )
        noeud = cur.fetchone()
        if noeud is None:
            bilan["rejets"].append(f"{v.code_regard} : regard inconnu en base")
            continue
        if v.etat not in etats:
            bilan["rejets"].append(f"{v.code_regard} : état « {v.etat} » hors nomenclature")
            continue
        date_visite = pd.Timestamp(v.date_visite)
        cur.execute(
            """
            INSERT INTO reseau.intervention
                (code, type_intervention, date_intervention, entreprise, description,
                 id_noeud, geom)
            VALUES (%s, 'VISITE', %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 2154))
            ON CONFLICT (code) DO NOTHING
            """,
            (
                f"VIS-{v.code_regard}-{date_visite:%Y%m%d%H%M}",
                date_visite.date(),
                v.agent,
                _description(v),
                noeud[0],
                v.geometry.x,
                v.geometry.y,
            ),
        )
        if cur.rowcount == 0:
            bilan["rejets"].append(
                f"{v.code_regard} : visite du {date_visite:%d/%m/%Y %H:%M} déjà enregistrée"
            )
            continue
        cur.execute("UPDATE reseau.noeud SET etat = %s WHERE id_noeud = %s", (v.etat, noeud[0]))
        bilan["integrees"] += 1
        profondeur = noeud[1]
        if pd.notna(v.profondeur_mesuree_m) and profondeur is not None:
            ecart = float(v.profondeur_mesuree_m) - float(profondeur)
            if abs(ecart) > ECART_PROFONDEUR_M:
                bilan["ecarts_profondeur"].append(
                    f"{v.code_regard} : {v.profondeur_mesuree_m:.2f} m mesurés pour "
                    f"{float(profondeur):.2f} m en base".replace(".", ",")
                )
    return bilan


def _verifications(cur: psycopg.Cursor, anomalies: pd.DataFrame) -> dict:
    renseignees = anomalies[anomalies.verification.notna()]
    bilan = {
        "lues": len(renseignees),
        "acceptees": 0,
        "confirmees": 0,
        "non_verifiables": 0,
        "rejets": [],
    }
    for a in renseignees.itertuples():
        justification = a.commentaire_terrain.strip() if pd.notna(a.commentaire_terrain) else ""
        if a.verification == "INFIRMEE" and not justification:
            bilan["rejets"].append(f"anomalie {a.id_anomalie} : infirmée sans justification")
            continue
        cur.execute(
            """
            UPDATE controle.anomalie
            SET verification_terrain = %s, commentaire_terrain = %s, date_verification = %s,
                statut = CASE WHEN %s = 'INFIRMEE' THEN 'ACCEPTEE' ELSE statut END
            WHERE id_anomalie = %s AND code_regle = %s AND code_objet IS NOT DISTINCT FROM %s
              AND statut = 'A_TRAITER'
            """,
            (
                a.verification,
                justification or None,
                pd.Timestamp(a.date_verification).to_pydatetime()
                if pd.notna(a.date_verification)
                else None,
                a.verification,
                int(a.id_anomalie),
                a.code_regle,
                a.code_objet,
            ),
        )
        if cur.rowcount == 0:
            # Base contrôlée à nouveau depuis la préparation du projet, ou anomalie déjà traitée.
            bilan["rejets"].append(
                f"anomalie {a.id_anomalie} ({a.code_regle} sur {a.code_objet}) : "
                "absente ou déjà traitée"
            )
            continue
        cle = {"INFIRMEE": "acceptees", "CONFIRMEE": "confirmees"}.get(
            a.verification, "non_verifiables"
        )
        bilan[cle] += 1
    return bilan


def importer_saisies(conn: psycopg.Connection, fichier: Path) -> dict:
    """Intègre saisies.gpkg rapporté du terrain ; renvoie le bilan (vide si déjà intégré)."""
    if not fichier.exists():
        raise FileNotFoundError(f"Saisies introuvables : {fichier}")
    couches = {nom for nom, _ in pyogrio.list_layers(fichier)}
    attendues = {"visite_regard", "verification_anomalie", "objet_nouveau"}
    if not attendues <= couches:
        manquantes = ", ".join(sorted(attendues - couches))
        raise ValueError(f"{fichier.name} n'est pas un fichier de saisies HydroSIG ({manquantes})")
    with conn.cursor() as cur:
        id_lot = ouvrir_lot(cur, "GPKG", fichier)
        if id_lot is None:
            return {}
        visites = pyogrio.read_dataframe(fichier, layer="visite_regard")
        anomalies = pyogrio.read_dataframe(fichier, layer="verification_anomalie")
        objets = pyogrio.read_dataframe(fichier, layer="objet_nouveau")
        bilan = {
            "visites": _visites(cur, visites),
            "verifications": _verifications(cur, anomalies),
            "objets_nouveaux": [
                f"{o.type_objet} {o.type_reseau} en {o.geometry.x:.2f} {o.geometry.y:.2f}"
                + (f" ({o.commentaire.strip()})" if pd.notna(o.commentaire) else "")
                for o in objets.itertuples()
            ],
        }
        lus = bilan["visites"]["lues"] + bilan["verifications"]["lues"] + len(objets)
        rejetes = len(bilan["visites"]["rejets"]) + len(bilan["verifications"]["rejets"])
        integres = (
            bilan["visites"]["integrees"]
            + bilan["verifications"]["lues"]
            - len(bilan["verifications"]["rejets"])
        )
        clore_lot(cur, id_lot, lus, integres, rejetes)
    journal.info(
        "Saisies intégrées : visites %d, vérifications %d dont anomalies acceptées %d, "
        "objets à relever %d, rejets %d",
        bilan["visites"]["integrees"],
        bilan["verifications"]["lues"] - len(bilan["verifications"]["rejets"]),
        bilan["verifications"]["acceptees"],
        len(bilan["objets_nouveaux"]),
        rejetes,
    )
    for rejet in bilan["visites"]["rejets"] + bilan["verifications"]["rejets"]:
        journal.warning("Rejet : %s", rejet)
    for ecart in bilan["visites"]["ecarts_profondeur"]:
        journal.warning("Écart de profondeur : %s", ecart)
    for objet in bilan["objets_nouveaux"]:
        journal.info("Objet à relever : %s", objet)
    return bilan
