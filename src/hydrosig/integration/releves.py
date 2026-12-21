"""Intégration des relevés GNSS des regards : lecture, appariement, mise à jour du patrimoine.

Ordre de traitement :
1. lecture et contrôle de format des fichiers CSV, un lot par fichier ;
2. rejet des points dont la précision ne garantit pas la classe A ;
3. appariement par le numéro du regard quand le topographe l'a noté ;
4. sinon appariement au regard le plus proche, s'il n'y a pas d'ambiguïté ;
5. calcul des écarts avec la base, puis mise à jour des regards et des extrémités
   de canalisation qui y aboutissent.
"""

from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import psycopg

from hydrosig.integration.lots import clore_lot, ouvrir_lot

journal = logging.getLogger(__name__)

COLONNES = (
    "matricule",
    "code_objet",
    "x",
    "y",
    "z",
    "profondeur",
    "precision_xy",
    "precision_z",
    "date_leve",
)
# Bornes larges de la France métropolitaine en Lambert 93 : écarte les inversions X/Y.
X_LAMBERT93 = (60_000, 1_250_000)
Y_LAMBERT93 = (6_000_000, 7_150_000)


@dataclass
class LigneRejetee:
    fichier: str
    ligne: int
    motif: str


@dataclass
class BilanReleves:
    fichiers: list[str] = field(default_factory=list)
    ignores: list[str] = field(default_factory=list)
    lignes_rejetees: list[LigneRejetee] = field(default_factory=list)
    comptes: dict[str, int] = field(default_factory=dict)


def _nombre(texte: str) -> float | None:
    """Nombre décimal, avec point ou virgule ; None si le champ est vide."""
    texte = texte.strip().replace(",", ".")
    return float(texte) if texte else None


def lire_csv(chemin: Path) -> tuple[list[dict], list[LigneRejetee]]:
    """Lit un fichier de relevés ; renvoie les points valides et les lignes rejetées."""
    with chemin.open(encoding="utf-8-sig", newline="") as flux:
        lecteur = csv.DictReader(flux, delimiter=";")
        manquantes = set(COLONNES) - set(lecteur.fieldnames or [])
        if manquantes:
            raise ValueError(
                f"{chemin.name} : colonnes absentes {sorted(manquantes)}. "
                f"Attendu : {';'.join(COLONNES)}"
            )
        points, rejets = [], []
        for numero, brut in enumerate(lecteur, start=2):
            try:
                point = {
                    "matricule": brut["matricule"].strip(),
                    "code_objet": brut["code_objet"].strip() or None,
                    "x": _nombre(brut["x"]),
                    "y": _nombre(brut["y"]),
                    "z": _nombre(brut["z"]),
                    "profondeur": _nombre(brut["profondeur"]),
                    "precision_xy": _nombre(brut["precision_xy"]),
                    "precision_z": _nombre(brut["precision_z"]),
                    "date_leve": date.fromisoformat(brut["date_leve"].strip()),
                }
            except ValueError as erreur:
                rejets.append(LigneRejetee(chemin.name, numero, f"valeur illisible ({erreur})"))
                continue
            if not point["matricule"] or point["x"] is None or point["y"] is None:
                rejets.append(LigneRejetee(chemin.name, numero, "matricule ou coordonnées vides"))
            elif not (
                X_LAMBERT93[0] < point["x"] < X_LAMBERT93[1]
                and Y_LAMBERT93[0] < point["y"] < Y_LAMBERT93[1]
            ):
                rejets.append(LigneRejetee(chemin.name, numero, "coordonnées hors Lambert 93"))
            else:
                points.append(point)
    return points, rejets


def _inserer(cur: psycopg.Cursor, id_lot: int, points: list[dict]) -> None:
    cur.executemany(
        """
        INSERT INTO terrain.releve (id_lot, matricule, code_objet, x, y, z, profondeur_m,
            precision_xy_m, precision_z_m, date_leve, geom)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 2154))
        """,
        [
            (
                id_lot,
                p["matricule"],
                p["code_objet"],
                p["x"],
                p["y"],
                p["z"],
                p["profondeur"],
                p["precision_xy"],
                p["precision_z"],
                p["date_leve"],
                p["x"],
                p["y"],
            )
            for p in points
        ],
    )


def _apparier(cur: psycopg.Cursor, lots: list[int], p: dict) -> None:
    """Rejet sur la précision, puis appariement par code, puis par proximité."""
    cur.execute(
        """
        UPDATE terrain.releve SET statut = 'REJETE',
            motif = format('Précision insuffisante : %%s m en XY, %%s m en Z',
                           replace(precision_xy_m::text, '.', ','),
                           replace(precision_z_m::text, '.', ','))
        WHERE id_lot = ANY(%(lots)s)
          AND (precision_xy_m IS NULL OR precision_xy_m > %(pxy)s
               OR precision_z_m IS NULL OR precision_z_m > %(pz)s)
        """,
        {"lots": lots, "pxy": p["precision_max_xy_m"], "pz": p["precision_max_z_m"]},
    )
    cur.execute(
        """
        UPDATE terrain.releve r SET id_noeud = n.id_noeud,
            distance_appariement_m = ST_Distance(r.geom, n.geom),
            methode_appariement = 'CODE', statut = 'APPARIE'
        FROM reseau.noeud n
        WHERE r.id_lot = ANY(%(lots)s) AND r.statut = 'NON_APPARIE'
          AND n.code = r.code_objet AND n.type_reseau = ANY(%(reseaux)s)
          AND ST_DWithin(r.geom, n.geom, %(dmax)s)
        """,
        {"lots": lots, "reseaux": p["reseaux"], "dmax": p["distance_max_code_m"]},
    )
    cur.execute(
        """
        UPDATE terrain.releve r SET motif = coalesce(
            (SELECT format('Code %%s à %%s m du point levé : saisie à vérifier', r.code_objet,
                           replace(round(ST_Distance(r.geom, n.geom)::numeric, 1)::text, '.', ','))
             FROM reseau.noeud n WHERE n.code = r.code_objet),
            'Code ' || r.code_objet || ' inconnu en base')
        WHERE r.id_lot = ANY(%(lots)s) AND r.statut = 'NON_APPARIE'
          AND r.code_objet IS NOT NULL
        """,
        {"lots": lots},
    )
    # Proximité : les deux nœuds les plus proches, parmi ceux qui n'ont pas déjà de levé.
    cur.execute(
        """
        WITH candidats AS (
            SELECT r.id_releve, k.id_noeud, k.distance, k.rang
            FROM terrain.releve r
            CROSS JOIN LATERAL (
                SELECT n.id_noeud, ST_Distance(r.geom, n.geom) AS distance,
                       row_number() OVER (ORDER BY r.geom <-> n.geom) AS rang
                FROM reseau.noeud n
                WHERE n.type_reseau = ANY(%(reseaux)s)
                  AND NOT EXISTS (SELECT 1 FROM terrain.releve a
                                  WHERE a.id_noeud = n.id_noeud AND a.statut = 'APPARIE')
                ORDER BY r.geom <-> n.geom
                LIMIT 2
            ) k
            WHERE r.id_lot = ANY(%(lots)s) AND r.statut = 'NON_APPARIE' AND r.code_objet IS NULL
        ),
        paires AS (
            SELECT c1.id_releve, c1.id_noeud, c1.distance AS d1, c2.distance AS d2
            FROM candidats c1 LEFT JOIN candidats c2
              ON c2.id_releve = c1.id_releve AND c2.rang = 2
            WHERE c1.rang = 1
        )
        UPDATE terrain.releve r SET
            id_noeud = CASE WHEN p.d1 <= %(tol)s AND coalesce(p.d2, 1e9) >= %(ratio)s * p.d1
                            THEN p.id_noeud END,
            distance_appariement_m = p.d1,
            methode_appariement = CASE WHEN p.d1 <= %(tol)s
                AND coalesce(p.d2, 1e9) >= %(ratio)s * p.d1 THEN 'PROXIMITE' END,
            statut = CASE WHEN p.d1 <= %(tol)s AND coalesce(p.d2, 1e9) >= %(ratio)s * p.d1
                          THEN 'APPARIE' ELSE 'NON_APPARIE' END,
            motif = CASE
                WHEN p.d1 > %(tol)s THEN format(
                    'Aucun regard à moins de %%s m : regard absent de la base ?',
                    replace(%(tol)s::text, '.', ','))
                WHEN coalesce(p.d2, 1e9) < %(ratio)s * p.d1 THEN format(
                    'Ambigu : deux regards à %%s et %%s m',
                    replace(round(p.d1::numeric, 2)::text, '.', ','),
                    replace(round(p.d2::numeric, 2)::text, '.', ','))
                END
        FROM paires p
        WHERE r.id_releve = p.id_releve
        """,
        {
            "lots": lots,
            "reseaux": p["reseaux"],
            "tol": p["tolerance_appariement_m"],
            "ratio": p["rapport_ambiguite"],
        },
    )
    # Un regard ne garde qu'un levé : le plus proche.
    cur.execute(
        """
        WITH classes AS (
            SELECT id_releve, row_number() OVER (
                PARTITION BY id_noeud ORDER BY distance_appariement_m, id_releve) AS rang
            FROM terrain.releve WHERE statut = 'APPARIE'
        )
        UPDATE terrain.releve r SET statut = 'NON_APPARIE', id_noeud = NULL,
            methode_appariement = NULL, motif = 'Regard déjà apparié à un point plus proche'
        FROM classes c
        WHERE r.id_releve = c.id_releve AND c.rang > 1 AND r.id_lot = ANY(%(lots)s)
        """,
        {"lots": lots},
    )


def _mettre_a_jour(cur: psycopg.Cursor, lots: list[int]) -> int:
    """Écarts avec la base, puis report du levé sur les regards et les canalisations."""
    cur.execute(
        """
        UPDATE terrain.releve r SET
            ecart_xy_m = ST_Distance(r.geom, n.geom),
            ecart_z_tn_m = r.z - n.z_tn,
            ecart_radier_m = (r.z - r.profondeur_m) - n.z_radier,
            incertitude_xy_avant_m = n.incertitude_xy_m,
            incertitude_z_avant_m = n.incertitude_z_m
        FROM reseau.noeud n
        WHERE n.id_noeud = r.id_noeud AND r.statut = 'APPARIE' AND r.id_lot = ANY(%(lots)s)
        """,
        {"lots": lots},
    )
    cur.execute(
        """
        CREATE TEMP TABLE deplacement AS
        SELECT n.id_noeud, ST_X(r.geom) - ST_X(n.geom) AS dx, ST_Y(r.geom) - ST_Y(n.geom) AS dy
        FROM terrain.releve r JOIN reseau.noeud n ON n.id_noeud = r.id_noeud
        WHERE r.statut = 'APPARIE' AND r.id_lot = ANY(%(lots)s)
        """,
        {"lots": lots},
    )
    cur.execute(
        """
        UPDATE reseau.noeud n SET
            geom = r.geom,
            z_tn = r.z,
            z_radier = coalesce(r.z - r.profondeur_m, n.z_radier),
            incertitude_xy_m = greatest(round(r.precision_xy_m, 2), 0.01),
            incertitude_z_m = greatest(round(r.precision_z_m, 2), 0.01),
            source = 'LEVE_GNSS',
            date_leve = r.date_leve
        FROM terrain.releve r
        WHERE r.id_noeud = n.id_noeud AND r.statut = 'APPARIE' AND r.id_lot = ANY(%(lots)s)
        """,
        {"lots": lots},
    )
    # Les extrémités suivent le déplacement du regard, sans être recollées dessus :
    # un défaut d'accrochage existant reste visible pour les contrôles.
    cur.execute(
        """
        UPDATE reseau.canalisation c SET geom = ST_SetPoint(c.geom, 0,
            ST_Translate(ST_StartPoint(c.geom), d.dx, d.dy))
        FROM deplacement d WHERE c.id_noeud_amont = d.id_noeud
        """
    )
    cur.execute(
        """
        UPDATE reseau.canalisation c SET geom = ST_SetPoint(c.geom, ST_NPoints(c.geom) - 1,
            ST_Translate(ST_EndPoint(c.geom), d.dx, d.dy))
        FROM deplacement d WHERE c.id_noeud_aval = d.id_noeud
        """
    )
    # Une canalisation droite entre deux regards levés est connue avec leur précision.
    cur.execute(
        """
        UPDATE reseau.canalisation c SET
            incertitude_xy_m = greatest(a.incertitude_xy_m, b.incertitude_xy_m),
            source = 'LEVE_GNSS',
            date_leve = greatest(a.date_leve, b.date_leve)
        FROM reseau.noeud a, reseau.noeud b
        WHERE a.id_noeud = c.id_noeud_amont AND b.id_noeud = c.id_noeud_aval
          AND a.source = 'LEVE_GNSS' AND b.source = 'LEVE_GNSS'
          AND ST_NPoints(c.geom) = 2
          AND (c.id_noeud_amont IN (SELECT id_noeud FROM deplacement)
               OR c.id_noeud_aval IN (SELECT id_noeud FROM deplacement))
        """
    )
    precisees = cur.rowcount
    # Supprimée tout de suite : la transaction appelante peut intégrer d'autres lots.
    cur.execute("DROP TABLE deplacement")
    return precisees


def integrer_releves(conn: psycopg.Connection, fichiers: list[Path], p: dict) -> BilanReleves:
    """Intègre les fichiers de relevés dans une seule transaction."""
    bilan = BilanReleves()
    lots: dict[int, tuple[Path, int, int]] = {}
    with conn.transaction(), conn.cursor() as cur:
        for chemin in sorted(fichiers):
            id_lot = ouvrir_lot(cur, "CSV", chemin)
            if id_lot is None:
                bilan.ignores.append(chemin.name)
                continue
            points, rejets = lire_csv(chemin)
            _inserer(cur, id_lot, points)
            bilan.fichiers.append(chemin.name)
            bilan.lignes_rejetees += rejets
            lots[id_lot] = (chemin, len(points) + len(rejets), len(rejets))
            journal.info(
                "%s : %d points lus, %d lignes rejetées", chemin.name, len(points), len(rejets)
            )
        if not lots:
            return bilan
        ids = list(lots)
        _apparier(cur, ids, p)
        canalisations_precisees = _mettre_a_jour(cur, ids)
        for id_lot, (_, lus, rejets_format) in lots.items():
            cur.execute(
                "SELECT count(*) FILTER (WHERE statut = 'APPARIE'), "
                "count(*) FILTER (WHERE statut <> 'APPARIE') FROM terrain.releve WHERE id_lot = %s",
                (id_lot,),
            )
            integres, non_integres = cur.fetchone()
            clore_lot(cur, id_lot, lus, integres, non_integres + rejets_format)
        cur.execute(
            "SELECT coalesce(methode_appariement, statut), count(*) FROM terrain.releve "
            "WHERE id_lot = ANY(%s) GROUP BY 1",
            (ids,),
        )
        bilan.comptes = dict(cur.fetchall())
        bilan.comptes["canalisations_precisees"] = canalisations_precisees
    journal.info("Relevés intégrés : %s", bilan.comptes)
    return bilan
