"""Tests de l'étape 4 : catalogue de règles, détection, corrections, couche QGIS."""

import pyogrio
import pytest

from hydrosig.controles.chaine import qualite_iso
from hydrosig.controles.corrections import appliquer
from hydrosig.controles.evaluation import REGLES_ATTENDUES, evaluer
from hydrosig.controles.export import exporter_anomalies
from hydrosig.controles.regles import (
    FICHIER_REGLES,
    charger_catalogue,
    compter,
    enregistrer_regles,
    executer_regle,
    ouvrir_execution,
)
from hydrosig.donnees.chargement import charger_mnt, charger_reseau
from hydrosig.donnees.degradation import ERREURS_PREVUES
from hydrosig.donnees.telechargement import DOSSIER_FIGE
from hydrosig.integration.lots import charger_parametres
from hydrosig.integration.recolements import integrer_recolements
from hydrosig.integration.releves import integrer_releves

# Règles fondées sur les levés : sans campagne terrain, elles n'ont rien à contrôler.
REGLES_LEVE = {"TOPO_ECART_LEVE_XY", "TOPO_ECART_LEVE_Z"}


@pytest.fixture(scope="module")
def catalogue():
    return charger_catalogue()


def test_catalogue_complet(catalogue):
    codes = {r.code for r in catalogue.regles}
    assert len(codes) == len(catalogue.regles) >= 20
    # Chaque erreur injectée a au moins une règle chargée de la trouver.
    assert set(REGLES_ATTENDUES) == set(ERREURS_PREVUES)
    for regles in REGLES_ATTENDUES.values():
        assert regles <= codes


def test_catalogue_gravite_inconnue(tmp_path):
    texte = FICHIER_REGLES.read_text(encoding="utf-8").replace(
        "gravite: MINEURE", "gravite: MOYENNE", 1
    )
    fichier = tmp_path / "regles.yml"
    fichier.write_text(texte, encoding="utf-8")
    with pytest.raises(ValueError, match="gravité « MOYENNE » inconnue"):
        charger_catalogue(fichier)


def _controler(conn, catalogue) -> tuple[int, dict[str, int]]:
    with conn.cursor() as cur:
        enregistrer_regles(cur, catalogue)
        execution = ouvrir_execution(cur, catalogue)
        comptes = {
            r.code: executer_regle(cur, r, catalogue.parametres_sql, execution)[0]
            for r in catalogue.regles
        }
    return execution, comptes


def test_qualite_iso_par_element():
    """Taux agrégés sur les règles d'un même élément, verdict au seuil inclus."""
    resultats = [
        {"code": "A", "element": "E1", "population": 100, "anomalies": 4, "restantes": 1},
        {"code": "B", "element": "E1", "population": 100, "anomalies": 2, "restantes": 1},
        {"code": "C", "element": "E2", "population": 50, "anomalies": 5, "restantes": 5},
    ]
    elements = qualite_iso(resultats, {"E1": 0.01, "E2": 0.05, "E3": 0.01})
    assert [e["element"] for e in elements] == ["E1", "E2"]
    e1, e2 = elements
    assert (e1["controles"], e1["taux_avant"], e1["taux_apres"]) == (200, 0.03, 0.01)
    assert e1["conforme"] and e1["regles"] == ["A", "B"]
    assert e2["taux_apres"] == 0.1 and not e2["conforme"]


@pytest.mark.bdd
def test_verite_sans_anomalie(conn_test, catalogue, verite):
    """Sur le réseau parfait, aucune règle ne doit se déclencher."""
    charger_reseau(conn_test, verite)
    charger_mnt(conn_test, DOSSIER_FIGE / "mnt.tif")
    _, comptes = _controler(conn_test, catalogue)
    assert {code: n for code, n in comptes.items() if n} == {}


@pytest.fixture
def base_controlee(conn_test, catalogue, resultat, livrables):
    """Base dégradée, campagne terrain intégrée, puis un passage de contrôle."""
    charger_reseau(conn_test, resultat.base)
    charger_mnt(conn_test, DOSSIER_FIGE / "mnt.tif")
    parametres = charger_parametres()
    integrer_releves(conn_test, sorted(livrables.glob("releves_*.csv")), parametres["releves"])
    integrer_recolements(conn_test, sorted(livrables.glob("*.dxf")), parametres["recolements"])
    execution, comptes = _controler(conn_test, catalogue)
    return conn_test, execution, comptes


@pytest.mark.bdd
def test_taux_de_detection(base_controlee, resultat, tmp_path):
    conn, execution, _ = base_controlee
    manifeste = tmp_path / "erreurs.csv"
    resultat.erreurs.to_csv(manifeste, sep=";", index=False)
    with conn.cursor() as cur:
        bilan = evaluer(cur, execution, manifeste)
    # Toute erreur injectée est soit détectée, soit déjà corrigée par le levé.
    assert bilan["manquees"] == 0
    assert bilan["taux_detection"] > 0.95
    # Presque toutes les anomalies s'expliquent par une erreur injectée.
    assert bilan["precision"] > 0.98


@pytest.mark.bdd
def test_corrections_automatiques(base_controlee, catalogue):
    conn, execution, comptes = base_controlee
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM reseau.branchement")
        branchements_avant = cur.fetchone()[0]
        bilan = appliquer(cur, execution, catalogue.seuils)
        assert bilan["TOPO_ACCROCHAGE"] == comptes["TOPO_ACCROCHAGE"]
        assert bilan["TOPO_DOUBLON_CANALISATION"] == comptes["TOPO_DOUBLON_CANALISATION"]
        regles = {r.code: r for r in catalogue.regles}
        for code in ("TOPO_ACCROCHAGE", "TOPO_DOUBLON_CANALISATION", "TOPO_DOUBLON_NOEUD"):
            assert compter(cur, regles[code], catalogue.parametres_sql) == 0, code
        # La suppression des doublons ne fait perdre aucun branchement.
        cur.execute("SELECT count(*) FROM reseau.branchement")
        assert cur.fetchone()[0] == branchements_avant
        cur.execute(
            "SELECT count(*) FROM controle.correction k JOIN controle.anomalie a "
            "USING (id_anomalie) WHERE a.id_execution = %s AND k.avant IS NOT NULL "
            "AND a.statut = 'CORRIGEE_AUTO'",
            (execution,),
        )
        assert cur.fetchone()[0] == sum(bilan.values())


@pytest.mark.bdd
def test_couche_qgis(base_controlee, tmp_path):
    conn, execution, comptes = base_controlee
    fichier = tmp_path / "anomalies.gpkg"
    assert exporter_anomalies(conn, execution, fichier) == sum(comptes.values())
    couches = {nom for nom, _ in pyogrio.list_layers(fichier)}
    assert {"anomalies", "layer_styles"} <= couches
    styles = pyogrio.read_dataframe(fichier, layer="layer_styles")
    assert "categorizedSymbol" in styles.loc[0, "styleQML"]
    assert fichier.with_suffix(".qml").exists()
