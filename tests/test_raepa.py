"""Tests de la conversion vers RAEPA v1.1 sur un petit réseau couvrant toutes les tables."""

from __future__ import annotations

import csv

import pyogrio
import pytest

from hydrosig import raepa
from hydrosig.config import RACINE

pytestmark = pytest.mark.bdd


def _point(x, y):
    return f"ST_SetSRID(ST_MakePoint({x}, {y}), 2154)"


@pytest.fixture
def petit_reseau(conn_test):
    """Réseau minimal couvrant les huit tables RAEPA."""
    cur = conn_test.cursor()
    cur.execute(
        f"""
        WITH n AS (
            INSERT INTO reseau.noeud (code, nature, type_reseau, z_tn, z_radier, incertitude_xy_m,
                                      incertitude_z_m, source, geom)
            VALUES ('EU-R-1', 'REGARD', 'EU', 40, 38.5, 0.05, 0.03, 'LEVE_GNSS', {_point(0, 0)}),
                   ('EU-R-2', 'REGARD', 'EU', 39.8, 38.2, 0.05, 0.03, 'LEVE_GNSS', {_point(50, 0)}),
                   ('EU-PR-1', 'OUVRAGE', 'EU', 39.5, 36, 0.05, 0.03, 'LEVE_GNSS', {_point(80, 0)}),
                   ('AEP-V-1', 'OUVRAGE', 'AEP', 40, NULL, 0.6, NULL, 'NUMERISATION',
                    {_point(0, 10)}),
                   ('AEP-V-2', 'OUVRAGE', 'AEP', 40, NULL, 0.6, NULL, 'NUMERISATION',
                    {_point(60, 10)}),
                   ('AEP-CPT-1', 'OUVRAGE', 'AEP', 40, NULL, 2, NULL, 'INC', {_point(30, 25)})
            RETURNING id_noeud, code
        )
        SELECT code, id_noeud FROM n
        """
    )
    ids = dict(cur.fetchall())
    cur.execute(
        "INSERT INTO reseau.regard (id_noeud) VALUES (%s), (%s)", (ids["EU-R-1"], ids["EU-R-2"])
    )
    cur.execute(
        "INSERT INTO reseau.ouvrage (id_noeud, type_ouvrage, nom, nb_pompes) "
        "VALUES (%s, 'POSTE_REFOULEMENT', 'PR des Tests', 2)",
        (ids["EU-PR-1"],),
    )
    cur.execute(
        "INSERT INTO reseau.ouvrage (id_noeud, type_ouvrage, diametre_mm) "
        "VALUES (%s, 'VANNE', 100), (%s, 'VANNE', 100)",
        (ids["AEP-V-1"], ids["AEP-V-2"]),
    )
    cur.execute(
        f"""
        INSERT INTO reseau.canalisation (code, type_reseau, fonction, mode_circulation,
            id_noeud_amont, id_noeud_aval, materiau, diametre_mm, fe_amont, fe_aval,
            incertitude_xy_m, incertitude_z_m, annee_pose, qualite_annee, geom)
        VALUES
            ('EU-C-1', 'EU', 'COLLECTE', 'GRAVITAIRE', %s, %s, 'PVC', 200, 38.5, 38.2,
             0.05, 0.03, 1998, 'RECOLEMENT', ST_MakeLine({_point(0, 0)}, {_point(50, 0)})),
            ('EU-C-2', 'EU', 'COLLECTE', 'GRAVITAIRE', %s, %s, 'PVC', 200, 38.2, 36.1,
             0.05, 0.03, 1998, 'RECOLEMENT', ST_MakeLine({_point(50, 0)}, {_point(80, 0)})),
            ('AEP-C-1', 'AEP', 'DISTRIBUTION', 'PRESSION', %s, %s, 'FD', 100, NULL, NULL,
             0.6, NULL, 1975, 'DEDUITE', ST_MakeLine({_point(0, 10)}, {_point(60, 10)}))
        RETURNING id_canalisation
        """,
        (
            ids["EU-R-1"],
            ids["EU-R-2"],
            ids["EU-R-2"],
            ids["EU-PR-1"],
            ids["AEP-V-1"],
            ids["AEP-V-2"],
        ),
    )
    id_aep = cur.fetchall()[-1][0]
    cur.execute(
        f"""
        INSERT INTO reseau.branchement (code, type_reseau, id_canalisation, id_parcelle, materiau,
                                        diametre_mm, geom)
        VALUES ('AEP-B-1', 'AEP', %s, '35278000AC0037', 'PEHD', 25,
                ST_MakeLine({_point(30, 10)}, {_point(30, 25)}))
        RETURNING id_branchement
        """,
        (id_aep,),
    )
    id_branchement = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO reseau.ouvrage (id_noeud, type_ouvrage, id_branchement) "
        "VALUES (%s, 'COMPTEUR', %s)",
        (ids["AEP-CPT-1"], id_branchement),
    )
    cur.execute(
        "INSERT INTO reseau.intervention (code, type_intervention, date_intervention, "
        "defaillance, id_canalisation) VALUES ('REP-1', 'REPARATION', '2024-03-12', 'JOINT', %s)",
        (id_aep,),
    )
    return conn_test


def test_export_conforme_au_standard(petit_reseau) -> None:
    assert raepa.verifier_conformite(petit_reseau) == []


def test_comptages_par_table(petit_reseau) -> None:
    attendu = {
        "RAEPA_CANALAEP_L": 2,  # conduite + branchement
        "RAEPA_CANALASS_L": 2,
        "RAEPA_OUVRASS_P": 3,  # deux regards + poste
        "RAEPA_APPARAEP_P": 3,  # deux vannes + compteur
        "RAEPA_REPARAEP_P": 1,
        "RAEPA_REPARASS_P": 0,
        "RAEPA_OUVRAEP_P": 0,
        "RAEPA_APPARASS_P": 0,
    }
    obtenu = {t: len(raepa.lire_table(petit_reseau, t)) for t in attendu}
    assert obtenu == attendu


def test_valeurs_converties(petit_reseau) -> None:
    ass = raepa.lire_table(petit_reseau, "RAEPA_CANALASS_L").set_index("IDCANA")
    c1 = ass.loc["EU-C-1"]
    assert (c1.TYPRESEAU, c1.MATERIAU, c1.MODECIRC, c1.CONTCANASS) == ("02", "27", "01", "02")
    assert (c1.IDNINI, c1.IDNTERM, float(c1.ZAMONT), float(c1.ZAVAL)) == (
        "EU-R-1",
        "EU-R-2",
        38.5,
        38.2,
    )
    assert (c1.QUALGLOCXY, c1.QUALANNEE, c1.LONGCANA) == ("01", "02", 50)

    aep = raepa.lire_table(petit_reseau, "RAEPA_CANALAEP_L").set_index("IDCANA")
    assert aep.loc["AEP-C-1", "QUALGLOCXY"] == "02"  # 0,60 m sur de la fonte : classe B
    assert aep.loc["AEP-C-1", "NBRANCHE"] == 1
    assert (aep.loc["AEP-B-1", "BRANCHEMNT"], aep.loc["AEP-B-1", "IDCANPPALE"]) == ("O", "AEP-C-1")

    ouv = raepa.lire_table(petit_reseau, "RAEPA_OUVRASS_P").set_index("IDOUVRAGE")
    assert ouv.loc["EU-PR-1", "FNOUVASS"] == "01"
    assert ouv.loc["EU-R-2", "FNOUVASS"] == "06"
    assert (ouv.loc["EU-R-2", "IDCANAMONT"], ouv.loc["EU-R-2", "IDCANAVAL"]) == ("EU-C-1", "EU-C-2")

    app = raepa.lire_table(petit_reseau, "RAEPA_APPARAEP_P").set_index("IDAPPAREIL")
    assert app.loc["AEP-CPT-1", "FNAPPAEP"] == "07"
    assert app.loc["AEP-CPT-1", "IDCANPPALE"] == "AEP-B-1"

    rep = raepa.lire_table(petit_reseau, "RAEPA_REPARAEP_P").iloc[0]
    assert (rep.SUPPREPARE, rep.DEFREPAREE, rep.IDSUPREPAR) == ("01", "05", "AEP-C-1")


def test_fichiers_exportes(petit_reseau, tmp_path) -> None:
    comptages = raepa.exporter(petit_reseau, tmp_path)
    couches = {nom for nom, _ in pyogrio.list_layers(tmp_path / "raepa_saint_gregoire.gpkg")}
    assert couches == set(raepa.CHAMPS_RAEPA)
    info = pyogrio.read_info(tmp_path / "raepa_saint_gregoire.gpkg", layer="RAEPA_CANALASS_L")
    assert list(info["fields"]) == raepa.CHAMPS_RAEPA["RAEPA_CANALASS_L"]
    assert info["crs"] == "EPSG:2154"
    shp = pyogrio.read_info(tmp_path / "shapefile" / "RAEPA_APPARAEP_P.shp")
    assert shp["features"] == comptages["RAEPA_APPARAEP_P"] == 3


def test_table_de_correspondance_couvre_tous_les_champs() -> None:
    fichier = RACINE / "02_bdd" / "raepa" / "correspondance_raepa.csv"
    with fichier.open(encoding="utf-8") as f:
        lignes = {(r["table_raepa"], r["champ_raepa"]) for r in csv.DictReader(f, delimiter=";")}
    attendues = {(t, c) for t, champs in raepa.CHAMPS_RAEPA.items() for c in champs}
    assert attendues - lignes == set()
