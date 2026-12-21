"""Tests du modèle de données : contraintes, triggers et vues."""

from __future__ import annotations

import psycopg
import pytest

pytestmark = pytest.mark.bdd


def _noeud(cur, code, x, y, z_tn=40.0, z_radier=38.0, reseau="EU", nature="REGARD", incert=0.1):
    cur.execute(
        """
        INSERT INTO reseau.noeud (code, nature, type_reseau, z_tn, z_radier, incertitude_xy_m,
                                  incertitude_z_m, geom)
        VALUES (%s, %s, %s, %s, %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 2154))
        RETURNING id_noeud
        """,
        (code, nature, reseau, z_tn, z_radier, incert, incert, x, y),
    )
    id_noeud = cur.fetchone()[0]
    if nature == "REGARD":
        cur.execute("INSERT INTO reseau.regard (id_noeud) VALUES (%s)", (id_noeud,))
    return id_noeud


def _canalisation(cur, code, amont, aval, x1, y1, x2, y2, fe_amont=38.0, fe_aval=37.5, **attrs):
    valeurs = {
        "type_reseau": "EU",
        "fonction": "COLLECTE",
        "mode_circulation": "GRAVITAIRE",
        "materiau": "PVC",
        "diametre_mm": 200,
        "incertitude_xy_m": 0.1,
    } | attrs
    cur.execute(
        f"""
        INSERT INTO reseau.canalisation (code, id_noeud_amont, id_noeud_aval, fe_amont, fe_aval,
            {", ".join(valeurs)}, geom)
        VALUES (%s, %s, %s, %s, %s, {", ".join(["%s"] * len(valeurs))},
                ST_SetSRID(ST_MakeLine(ST_MakePoint(%s, %s), ST_MakePoint(%s, %s)), 2154))
        RETURNING id_canalisation, longueur_m, pente_pct, classe_precision_xy
        """,
        (code, amont, aval, fe_amont, fe_aval, *valeurs.values(), x1, y1, x2, y2),
    )
    return cur.fetchone()


@pytest.mark.parametrize(
    ("incertitude", "rigide", "classe"),
    [
        (0.10, True, "A"),
        (0.40, True, "A"),
        (0.45, True, "B"),
        (0.45, False, "A"),
        (0.50, False, "A"),
        (1.50, True, "B"),
        (1.51, True, "C"),
        (None, True, "C"),
    ],
)
def test_classe_de_precision(conn_test, incertitude, rigide, classe) -> None:
    resultat = conn_test.execute(
        "SELECT ref.classe_depuis_incertitude(%s::numeric, %s)", (incertitude, rigide)
    ).fetchone()[0]
    assert resultat == classe


def test_trigger_longueur_et_pente(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "EU-R-T1", 351000, 6794000)
    b = _noeud(cur, "EU-R-T2", 351050, 6794000)
    _, longueur, pente, classe = _canalisation(
        cur, "EU-C-T1", a, b, 351000, 6794000, 351050, 6794000, fe_amont=38.0, fe_aval=37.5
    )
    assert float(longueur) == 50.0
    assert float(pente) == 1.0  # 0,5 m sur 50 m
    assert classe == "A"


def test_contre_pente_donne_une_pente_negative(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "EU-R-T1", 351000, 6794000)
    b = _noeud(cur, "EU-R-T2", 351040, 6794000)
    _, _, pente, _ = _canalisation(
        cur, "EU-C-T1", a, b, 351000, 6794000, 351040, 6794000, fe_amont=37.0, fe_aval=37.2
    )
    assert float(pente) == -0.5


def test_classe_depend_de_la_rigidite_du_materiau(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "AEP-N-T1", 351000, 6794000, reseau="AEP", nature="OUVRAGE")
    b = _noeud(cur, "AEP-N-T2", 351030, 6794000, reseau="AEP", nature="OUVRAGE")
    commun = {"type_reseau": "AEP", "fonction": "DISTRIBUTION", "mode_circulation": "PRESSION"}
    *_, classe_pehd = _canalisation(
        cur, "AEP-C-T1", a, b, 351000, 6794000, 351030, 6794000,
        materiau="PEHD", diametre_mm=110, incertitude_xy_m=0.45, **commun,
    )  # fmt: skip
    *_, classe_fonte = _canalisation(
        cur, "AEP-C-T2", a, b, 351000, 6794001, 351030, 6794001,
        materiau="FD", diametre_mm=100, incertitude_xy_m=0.45, **commun,
    )  # fmt: skip
    assert (classe_pehd, classe_fonte) == ("A", "B")


def test_horodatage_mis_a_jour(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "EU-R-T1", 351000, 6794000)
    # Une date forcée à la main doit être écrasée par le trigger.
    cur.execute("UPDATE reseau.noeud SET date_maj = '2000-01-01' WHERE id_noeud = %s", (a,))
    date_maj, maintenant = cur.execute(
        "SELECT date_maj, now() FROM reseau.noeud WHERE id_noeud = %s", (a,)
    ).fetchone()
    assert date_maj == maintenant


def test_profondeur_calculee(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "EU-R-T1", 351000, 6794000, z_tn=40.0, z_radier=37.65)
    profondeur = cur.execute(
        "SELECT profondeur FROM reseau.noeud WHERE id_noeud = %s", (a,)
    ).fetchone()[0]
    assert float(profondeur) == 2.35


@pytest.mark.parametrize(
    ("requete", "message"),
    [
        (
            "INSERT INTO reseau.noeud (code, nature, type_reseau, z_tn, z_radier, geom) "
            "VALUES ('X', 'REGARD', 'EU', 30, 35, ST_SetSRID(ST_MakePoint(0, 0), 2154))",
            "noeud_profondeur_plausible",
        ),
        (
            "INSERT INTO reseau.noeud (code, nature, type_reseau, geom) "
            "VALUES ('X', 'REGARD', 'XX', ST_SetSRID(ST_MakePoint(0, 0), 2154))",
            "foreign key",
        ),
        (
            "INSERT INTO reseau.noeud (code, nature, type_reseau, geom) "
            "VALUES ('X', 'REGARD', 'EU', ST_SetSRID(ST_MakePoint(0, 0), 4326))",
            "SRID",
        ),
    ],
)
def test_contraintes_rejettent_les_valeurs_invalides(conn_test, requete, message) -> None:
    with pytest.raises(psycopg.Error, match=message):
        conn_test.execute(requete)


def test_canalisation_sur_un_seul_noeud_rejetee(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "EU-R-T1", 351000, 6794000)
    with pytest.raises(psycopg.errors.CheckViolation):
        _canalisation(cur, "EU-C-T1", a, a, 351000, 6794000, 351010, 6794000)


def test_compteur_sans_branchement_rejete(conn_test) -> None:
    cur = conn_test.cursor()
    n = _noeud(cur, "AEP-O-T1", 351000, 6794000, reseau="AEP", nature="OUVRAGE")
    with pytest.raises(psycopg.errors.CheckViolation, match="compteur"):
        cur.execute(
            "INSERT INTO reseau.ouvrage (id_noeud, type_ouvrage) VALUES (%s, 'COMPTEUR')", (n,)
        )


def test_intervention_a_un_seul_support(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "EU-R-T1", 351000, 6794000)
    b = _noeud(cur, "EU-R-T2", 351050, 6794000)
    id_c, *_ = _canalisation(cur, "EU-C-T1", a, b, 351000, 6794000, 351050, 6794000)
    with pytest.raises(psycopg.errors.CheckViolation, match="un_seul_support"):
        cur.execute(
            "INSERT INTO reseau.intervention (code, type_intervention, date_intervention, "
            "id_canalisation, id_noeud) VALUES ('I1', 'CURAGE', '2026-01-01', %s, %s)",
            (id_c, a),
        )


def test_vue_regard_compte_les_raccordements(conn_test) -> None:
    cur = conn_test.cursor()
    a = _noeud(cur, "EU-R-T1", 351000, 6794000)
    b = _noeud(cur, "EU-R-T2", 351050, 6794000)
    c = _noeud(cur, "EU-R-T3", 351050, 6794050)
    _canalisation(cur, "EU-C-T1", a, b, 351000, 6794000, 351050, 6794000)
    _canalisation(cur, "EU-C-T2", c, b, 351050, 6794050, 351050, 6794000)
    cur.execute("SELECT nb_entrees, nb_sorties FROM reseau.v_regard WHERE code = 'EU-R-T2'")
    assert cur.fetchone() == (2, 0)
