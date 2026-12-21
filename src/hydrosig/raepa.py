"""Export du patrimoine au géostandard RAEPA v1.1 et contrôle de conformité de l'export.

Les champs et listes de valeurs ci-dessous sont recopiés du standard COVADIS
« Réseaux d'AEP et d'assainissement », version 1.1 du 19 janvier 2017
(partie C, dictionnaire des tables). Voir docs/sources.md.
"""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import psycopg

from hydrosig.bdd import lire_gdf
from hydrosig.config import DOSSIER_SORTIES

journal = logging.getLogger(__name__)

_METADONNEES = [
    "QUALGLOCXY", "QUALGLOCZ", "DATEMAJ", "SOURMAJ", "QUALANNEE",
    "DATEGEOLOC", "SOURGEOLOC", "SOURATTRIB",
]  # fmt: skip

CHAMPS_RAEPA: dict[str, list[str]] = {
    "RAEPA_CANALAEP_L": [
        "IDCANA", "MOUVRAGE", "GEXPLOIT", "ENSERVICE", "BRANCHEMNT", "MATERIAU", "DIAMETRE",
        "ANFINPOSE", "MODECIRC", "CONTCANAEP", "FONCCANAEP", "IDNINI", "IDNTERM", "IDCANPPALE",
        "PROFGEN", "ANDEBPOSE", "LONGCANA", "NBRANCHE", *_METADONNEES,
    ],
    "RAEPA_CANALASS_L": [
        "IDCANA", "MOUVRAGE", "GEXPLOIT", "ENSERVICE", "BRANCHEMNT", "TYPRESEAU", "MATERIAU",
        "DIAMETRE", "ANFINPOSE", "MODECIRC", "CONTCANASS", "FONCCANASS", "IDNINI", "IDNTERM",
        "IDCANPPALE", "ZAMONT", "ZAVAL", "SENSECOUL", "ANDEBPOSE", "LONGCANA", "NBRANCHE",
        *_METADONNEES,
    ],
    "RAEPA_APPARAEP_P": [
        "IDAPPAREIL", "X", "Y", "MOUVRAGE", "GEXPLOIT", "FNAPPAEP", "ANFINPOSE", "DIAMETRE",
        "IDCANAMONT", "IDCANAVAL", "IDCANPPALE", "IDOUVRAGE", "Z", "ANDEBPOSE", *_METADONNEES,
    ],
    "RAEPA_OUVRAEP_P": [
        "IDOUVRAGE", "X", "Y", "MOUVRAGE", "GEXPLOIT", "FNOUVAEP", "ANFINPOSE", "IDCANAMONT",
        "IDCANAVAL", "IDCANPPALE", "Z", "ANDEBPOSE", *_METADONNEES,
    ],
    "RAEPA_APPARASS_P": [
        "IDAPPAREIL", "X", "Y", "MOUVRAGE", "GEXPLOIT", "TYPRESEAU", "FNAPPASS", "ANFINPOSE",
        "DIAMETRE", "IDCANAMONT", "IDCANAVAL", "IDCANPPALE", "IDOUVRAGE", "Z", "ANDEBPOSE",
        *_METADONNEES,
    ],
    "RAEPA_OUVRASS_P": [
        "IDOUVRAGE", "X", "Y", "MOUVRAGE", "GEXPLOIT", "TYPRESEAU", "FNOUVASS", "ANFINPOSE",
        "IDCANAMONT", "IDCANAVAL", "IDCANPPALE", "Z", "ANDEBPOSE", *_METADONNEES,
    ],
    "RAEPA_REPARAEP_P": [
        "IDREPAR", "X", "Y", "SUPPREPARE", "DEFREPAREE", "IDSUPREPAR", "DATEREPAR", "MOUVRAGE",
    ],
    "RAEPA_REPARASS_P": [
        "IDREPAR", "X", "Y", "SUPPREPARE", "DEFREPAREE", "IDSUPREPAR", "DATEREPAR", "MOUVRAGE",
    ],
}  # fmt: skip

LISTES_RAEPA: dict[str, str] = {
    "MATERIAU": "MATERIAU",
    "MODECIRC": "MODE_CIRCULATION",
    "CONTCANAEP": "CAT_CANAL_AE",
    "FONCCANAEP": "FONC_CANAL_AE",
    "CONTCANASS": "CAT_CANAL_ASS",
    "FONCCANASS": "FONC_CANAL_ASS",
    "TYPRESEAU": "TYP_RESEAU_ASS",
    "FNAPPAEP": "FONC_APP_AE",
    "FNOUVAEP": "FONC_OUV_AE",
    "FNAPPASS": "FONC_APP_ASS",
    "FNOUVASS": "FONC_OUV_ASS",
    "SUPPREPARE": "SUPPORT_REPARATION",
    "DEFREPAREE": "TYPE_DEFAILLANCE",
    "QUALGLOCXY": "QUALITE_GEOLOC",
    "QUALGLOCZ": "QUALITE_GEOLOC",
    "QUALANNEE": "QUALITE_ANPOSE",
}
"""Champ codé et liste VAL_RAEPA_* qui le contrôle."""

TYPES_GEOMETRIE = {"_L": "LineString", "_P": "Point"}


def lire_table(conn: psycopg.Connection, table: str) -> gpd.GeoDataFrame:
    """Lit une vue RAEPA, champs renommés en majuscules comme dans le standard."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'raepa' AND table_name = %s AND column_name <> 'geom' "
            "ORDER BY ordinal_position",
            (table.lower(),),
        )
        colonnes = [ligne[0] for ligne in cur.fetchall()]
    requete = f"SELECT {', '.join(colonnes)}, ST_AsBinary(geom) AS geom FROM raepa.{table.lower()}"
    gdf = lire_gdf(conn, requete)
    return gdf.rename(columns={c: c.upper() for c in colonnes})


def verifier_conformite(conn: psycopg.Connection) -> list[str]:
    """Liste les écarts entre les vues d'export et le standard (champs, codes)."""
    ecarts: list[str] = []
    with conn.cursor() as cur:
        cur.execute("SELECT liste, code FROM raepa.val_raepa")
        codes: dict[str, set[str]] = {}
        for liste, code in cur.fetchall():
            codes.setdefault(liste, set()).add(code)

    for table, champs_attendus in CHAMPS_RAEPA.items():
        gdf = lire_table(conn, table)
        champs = [c for c in gdf.columns if c != "geometry"]
        if champs != champs_attendus:
            manquants = sorted(set(champs_attendus) - set(champs))
            en_trop = sorted(set(champs) - set(champs_attendus))
            ecarts.append(f"{table} : champs manquants {manquants}, en trop {en_trop}")
        for champ, liste in LISTES_RAEPA.items():
            if champ not in gdf.columns:
                continue
            valeurs = set(gdf[champ].dropna().astype(str))
            hors_liste = sorted(valeurs - codes[liste])
            if hors_liste:
                ecarts.append(f"{table}.{champ} : codes hors liste {liste} {hors_liste}")
        identifiant = champs_attendus[0]
        if identifiant in gdf.columns and gdf[identifiant].duplicated().any():
            ecarts.append(f"{table}.{identifiant} : identifiants en double")
    return ecarts


def exporter(conn: psycopg.Connection, dossier: Path | None = None) -> dict[str, int]:
    """Exporte les huit tables RAEPA en GeoPackage et en Shapefile (gabarit COVADIS).

    Renvoie le nombre d'objets par table.
    """
    dossier = dossier or DOSSIER_SORTIES / "raepa"
    dossier_shp = dossier / "shapefile"
    dossier_shp.mkdir(parents=True, exist_ok=True)
    gpkg = dossier / "raepa_saint_gregoire.gpkg"
    gpkg.unlink(missing_ok=True)

    comptages: dict[str, int] = {}
    for table in CHAMPS_RAEPA:
        gdf = lire_table(conn, table)
        # Les dates sont livrées au format AAAA-MM-JJ (type Date(10) du standard).
        for champ in ("DATEMAJ", "DATEGEOLOC", "DATEREPAR"):
            if champ in gdf.columns:
                gdf[champ] = gdf[champ].map(lambda d: d.isoformat() if d is not None else None)
        type_geom = TYPES_GEOMETRIE[table[-2:]]
        gdf.to_file(gpkg, layer=table, driver="GPKG", geometry_type=type_geom)
        gdf.to_file(
            dossier_shp / f"{table}.shp", driver="ESRI Shapefile",
            geometry_type=type_geom, encoding="UTF-8",
        )  # fmt: skip
        comptages[table] = len(gdf)
        journal.info("%s : %d objets exportés", table, len(gdf))
    return comptages
