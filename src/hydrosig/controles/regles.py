"""Catalogue des règles (05_controles/regles.yml) et exécution des requêtes de contrôle."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
import yaml
from psycopg.types.json import Jsonb

from hydrosig import __version__
from hydrosig.config import RACINE

journal = logging.getLogger(__name__)

FICHIER_REGLES = RACINE / "05_controles" / "regles.yml"
FAMILLES = ("TOPOLOGIE", "ATTRIBUT", "TOPOGRAPHIE", "HYDRAULIQUE")
GRAVITES = ("BLOQUANTE", "MAJEURE", "MINEURE")
TABLES = ("noeud", "canalisation", "branchement")
COLONNES_ATTENDUES = ["id_objet", "code_objet", "code_lie", "message", "valeur", "geom"]


@dataclass
class Regle:
    code: str
    famille: str
    libelle: str
    gravite: str
    element: str
    table: str
    description: str
    population: str
    requete: str
    correction_auto: bool = False


@dataclass
class Catalogue:
    seuils: dict
    conformite: dict[str, float]
    regles: list[Regle] = field(default_factory=list)

    @property
    def parametres_sql(self) -> dict:
        """Seuils prêts pour psycopg : les dictionnaires passent en JSON."""
        return {k: Jsonb(v) if isinstance(v, dict) else v for k, v in self.seuils.items()}


def charger_catalogue(fichier: Path = FICHIER_REGLES) -> Catalogue:
    """Lit et vérifie le catalogue ; une erreur de saisie arrête tout avec un message clair."""
    if not fichier.exists():
        raise FileNotFoundError(f"Catalogue de règles introuvable : {fichier}")
    try:
        contenu = yaml.safe_load(fichier.read_text(encoding="utf-8"))
    except yaml.YAMLError as erreur:
        raise ValueError(f"{fichier.name} illisible : {erreur}") from erreur
    catalogue = Catalogue(contenu["seuils"], contenu["conformite"])
    for brut in contenu["regles"]:
        try:
            regle = Regle(**brut)
        except TypeError as erreur:
            raise ValueError(f"Règle {brut.get('code', '?')} mal formée : {erreur}") from erreur
        if regle.famille not in FAMILLES:
            raise ValueError(f"{regle.code} : famille « {regle.famille} » inconnue")
        if regle.gravite not in GRAVITES:
            raise ValueError(f"{regle.code} : gravité « {regle.gravite} » inconnue")
        if regle.table not in TABLES:
            raise ValueError(f"{regle.code} : table « {regle.table} » inconnue")
        if regle.element not in catalogue.conformite:
            raise ValueError(f"{regle.code} : élément « {regle.element} » sans seuil de conformité")
        catalogue.regles.append(regle)
    codes = [r.code for r in catalogue.regles]
    doublons = {c for c in codes if codes.count(c) > 1}
    if doublons:
        raise ValueError(f"Codes de règle en double : {sorted(doublons)}")
    return catalogue


def enregistrer_regles(cur: psycopg.Cursor, catalogue: Catalogue) -> None:
    """Recopie le catalogue dans controle.regle (la base garde la définition appliquée)."""
    for r in catalogue.regles:
        cur.execute(
            """
            INSERT INTO controle.regle (code, famille, libelle, gravite, element_iso19157,
                correction_auto, description)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (code) DO UPDATE SET famille = EXCLUDED.famille,
                libelle = EXCLUDED.libelle, gravite = EXCLUDED.gravite,
                element_iso19157 = EXCLUDED.element_iso19157,
                correction_auto = EXCLUDED.correction_auto, description = EXCLUDED.description
            """,
            (
                r.code,
                r.famille,
                r.libelle,
                r.gravite,
                r.element,
                r.correction_auto,
                r.description.strip(),
            ),
        )


def ouvrir_execution(cur: psycopg.Cursor, catalogue: Catalogue) -> int:
    cur.execute(
        "INSERT INTO controle.execution (version, parametres) VALUES (%s, %s) "
        "RETURNING id_execution",
        (__version__, Jsonb(catalogue.seuils)),
    )
    return cur.fetchone()[0]


def _verifier_colonnes(cur: psycopg.Cursor, regle: Regle, parametres: dict) -> None:
    """Contrôle la forme du résultat d'une règle sans l'exécuter en entier."""
    cur.execute(f"SELECT * FROM ({regle.requete}) q LIMIT 0", parametres)
    colonnes = [d.name for d in cur.description]
    if colonnes != COLONNES_ATTENDUES:
        raise ValueError(f"Règle {regle.code} : colonnes {colonnes}, attendu {COLONNES_ATTENDUES}")


def executer_regle(
    cur: psycopg.Cursor, regle: Regle, parametres: dict, id_execution: int
) -> tuple[int, float]:
    """Exécute une règle et inscrit ses anomalies ; renvoie leur nombre et la durée."""
    debut = time.perf_counter()
    try:
        _verifier_colonnes(cur, regle, parametres)
        cur.execute(
            f"""
            INSERT INTO controle.anomalie (id_execution, code_regle, table_objet, id_objet,
                code_objet, code_lie, message, valeur, geom)
            SELECT %(_execution)s, %(_regle)s, %(_table)s, q.id_objet, q.code_objet, q.code_lie,
                   q.message, q.valeur, ST_PointOnSurface(q.geom)
            FROM ({regle.requete}) q
            """,
            parametres | {"_execution": id_execution, "_regle": regle.code, "_table": regle.table},
        )
    except psycopg.Error as erreur:
        raise RuntimeError(f"Règle {regle.code} en échec : {erreur}") from erreur
    return cur.rowcount, time.perf_counter() - debut


def compter(cur: psycopg.Cursor, regle: Regle, parametres: dict) -> int:
    """Nombre d'objets encore en défaut, sans rien inscrire (vérification après correction)."""
    cur.execute(f"SELECT count(*) FROM ({regle.requete}) q", parametres)
    return cur.fetchone()[0]


def population(cur: psycopg.Cursor, regle: Regle) -> int:
    """Nombre d'objets soumis à la règle."""
    cur.execute(regle.population)
    return cur.fetchone()[0]
