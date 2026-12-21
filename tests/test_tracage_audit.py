"""Tests des améliorations : traçage amont et aval, journal d'audit du patrimoine."""

import networkx as nx
import pytest

from hydrosig.donnees.chargement import charger_reseau
from hydrosig.tracage import bilan, tracer

pytestmark = pytest.mark.bdd


@pytest.fixture
def reseau_parfait(conn_test, verite):
    charger_reseau(conn_test, verite)
    return conn_test


def _graphe(conn) -> nx.MultiDiGraph:
    graphe = nx.MultiDiGraph()
    for amont, aval, ident in conn.execute(
        "SELECT id_noeud_amont, id_noeud_aval, id_canalisation FROM reseau.canalisation "
        "WHERE type_reseau <> 'AEP'"
    ):
        graphe.add_edge(amont, aval, key=ident)
    return graphe


def test_amont_d_un_poste_identique_a_networkx(reseau_parfait):
    conn = reseau_parfait
    code, id_poste = conn.execute(
        "SELECT n.code, n.id_noeud FROM reseau.noeud n JOIN reseau.ouvrage o USING (id_noeud) "
        "WHERE o.type_ouvrage = 'POSTE_REFOULEMENT' ORDER BY n.code LIMIT 1"
    ).fetchone()
    graphe = _graphe(conn)
    # Canalisations dont le nœud aval est le poste ou s'écoule vers lui.
    noeuds = nx.ancestors(graphe, id_poste) | {id_poste}
    attendu = {k for _, aval, k in graphe.in_edges(noeuds, keys=True) if aval in noeuds}
    trace = tracer(conn, code, "amont")
    assert set(trace["id_canalisation"]) == attendu
    assert trace["distance_m"].is_monotonic_increasing


def test_aval_d_une_canalisation(reseau_parfait):
    conn = reseau_parfait
    code, id_canalisation, aval = conn.execute(
        "SELECT code, id_canalisation, id_noeud_aval FROM reseau.canalisation "
        "WHERE type_reseau = 'EU' ORDER BY code LIMIT 1"
    ).fetchone()
    graphe = _graphe(conn)
    noeuds = nx.descendants(graphe, aval) | {aval}
    attendu = {k for amont, _, k in graphe.out_edges(noeuds, keys=True)} | {id_canalisation}
    trace = tracer(conn, code, "aval")
    assert set(trace["id_canalisation"]) == attendu
    assert trace.iloc[0]["code"] == code
    resultat = bilan(conn, trace, "aval", code)
    assert resultat["extremites"], "un parcours vers l'aval aboutit quelque part"


def test_tracage_refuse_l_eau_potable_et_les_codes_inconnus(reseau_parfait):
    conn = reseau_parfait
    code_aep = conn.execute(
        "SELECT code FROM reseau.canalisation WHERE type_reseau = 'AEP' LIMIT 1"
    ).fetchone()[0]
    with pytest.raises(ValueError, match="eau potable"):
        tracer(conn, code_aep)
    with pytest.raises(ValueError, match="inconnu"):
        tracer(conn, "EU-R-9999")
    with pytest.raises(ValueError, match="Sens"):
        tracer(conn, code_aep, "travers")


def test_audit_ne_garde_que_les_colonnes_modifiees(reseau_parfait):
    conn = reseau_parfait
    conn.execute("SET application_name = 'essai audit'")
    code = conn.execute(
        "SELECT code FROM reseau.noeud WHERE z_tn IS NOT NULL AND z_radier IS NOT NULL "
        "ORDER BY code LIMIT 1"
    ).fetchone()[0]
    conn.execute("UPDATE reseau.noeud SET z_tn = z_tn + 0.10 WHERE code = %s", (code,))
    # Une écriture sans changement réel ne laisse pas de trace.
    conn.execute("UPDATE reseau.noeud SET etat = etat WHERE code = %s", (code,))
    lignes = conn.execute(
        "SELECT avant, apres, application FROM audit.journal "
        "WHERE code_objet = %s AND operation = 'UPDATE'",
        (code,),
    ).fetchall()
    assert len(lignes) == 1
    avant, apres, application = lignes[0]
    # La profondeur est une colonne générée : elle suit la cote du terrain.
    assert set(avant) == set(apres) == {"z_tn", "profondeur"}
    assert apres["z_tn"] == pytest.approx(avant["z_tn"] + 0.10)
    assert application == "essai audit"


def test_audit_suppression_garde_la_ligne_entiere(reseau_parfait):
    conn = reseau_parfait
    code = conn.execute(
        "SELECT b.code FROM reseau.branchement b WHERE NOT EXISTS "
        "(SELECT 1 FROM reseau.ouvrage o WHERE o.id_branchement = b.id_branchement) "
        "ORDER BY b.code LIMIT 1"
    ).fetchone()[0]
    conn.execute("DELETE FROM reseau.branchement WHERE code = %s", (code,))
    avant, apres = conn.execute(
        "SELECT avant, apres FROM audit.journal WHERE code_objet = %s AND operation = 'DELETE'",
        (code,),
    ).fetchone()
    assert apres is None
    assert avant["code"] == code and avant["geom"].startswith("LINESTRING")


def test_audit_objet_sans_geometrie(reseau_parfait):
    conn = reseau_parfait
    id_noeud = conn.execute("SELECT id_noeud FROM reseau.noeud LIMIT 1").fetchone()[0]
    conn.execute(
        "INSERT INTO reseau.intervention (code, type_intervention, date_intervention, id_noeud) "
        "VALUES ('INT-ESSAI', 'VISITE', current_date, %s)",
        (id_noeud,),
    )
    apres = conn.execute(
        "SELECT apres FROM audit.journal WHERE code_objet = 'INT-ESSAI'"
    ).fetchone()[0]
    assert apres["code"] == "INT-ESSAI" and apres["geom"] is None
