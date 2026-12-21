"""Tests de l'étape 5 : GeoPackage de diffusion, profils, fiches, DXF, carte web, atlas."""

from __future__ import annotations

import json
import re
import sqlite3
from itertools import pairwise
from unittest import mock

import ezdxf
import psycopg
import pyogrio
import pytest
import shapely

from hydrosig.controles.corrections import appliquer
from hydrosig.controles.regles import (
    charger_catalogue,
    enregistrer_regles,
    executer_regle,
    ouvrir_execution,
)
from hydrosig.donnees.chargement import charger_mnt, charger_reseau
from hydrosig.donnees.telechargement import DOSSIER_FIGE
from hydrosig.valorisation import lanceur_qgis
from hydrosig.valorisation.charte import ORDRE_RESEAUX, RESEAUX, charte_json
from hydrosig.valorisation.dxf import APPLICATION, exporter_dxf, verifier_dxf
from hydrosig.valorisation.extraction import ecrire_geopackage, lire_patrimoine, planches_atlas
from hydrosig.valorisation.fiches import TYPES_FICHES, dessiner_fiches
from hydrosig.valorisation.profils import (
    ECHELLES_LONGUEUR,
    LONGUEUR_MIN_M,
    _echelle,
    collecteurs,
    dessiner_profils,
)
from hydrosig.valorisation.tableau_bord import indicateurs
from hydrosig.valorisation.web import ecrire_carte_web


def _pages_pdf(fichier) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", fichier.read_bytes()))


@pytest.fixture(scope="module")
def patrimoine(parametres_test, resultat):
    """Base dégradée contrôlée et corrigée, lue comme le fait « hydrosig valoriser »."""
    catalogue = charger_catalogue()
    conn = psycopg.connect(parametres_test.dsn)
    try:
        charger_reseau(conn, resultat.base)
        charger_mnt(conn, DOSSIER_FIGE / "mnt.tif")
        with conn.cursor() as cur:
            enregistrer_regles(cur, catalogue)
            execution = ouvrir_execution(cur, catalogue)
            for regle in catalogue.regles:
                executer_regle(cur, regle, catalogue.parametres_sql, execution)
            appliquer(cur, execution, catalogue.seuils)
        yield lire_patrimoine(conn), conn
    finally:
        conn.rollback()
        conn.close()


def test_charte_complete():
    assert set(ORDRE_RESEAUX) == set(RESEAUX)
    # Bleu pour l'eau potable, marron pour l'assainissement (NF P 98-332).
    assert RESEAUX["AEP"].couleur == "#1f5fbf"
    assert len({RESEAUX[c].trait for c in ("EU", "UNI", "EP")}) == 3
    json.dumps(charte_json())


@pytest.mark.bdd
def test_geopackage_diffusion(patrimoine, donnees, tmp_path):
    p, _ = patrimoine
    fichier = tmp_path / "patrimoine.gpkg"
    comptes = ecrire_geopackage(p, donnees, fichier)
    couches = dict(pyogrio.list_layers(fichier))
    assert set(comptes) <= set(couches)
    assert comptes["canalisation"] == len(p.canalisations)
    assert comptes["anomalie"] == len(p.anomalies) > 0
    # Version 1.2 du format, lue sans avertissement par QGIS et QField.
    with sqlite3.connect(fichier) as base:
        assert base.execute("PRAGMA user_version").fetchone()[0] == 10200


@pytest.mark.bdd
def test_planches_couvrent_le_reseau(patrimoine):
    p, _ = patrimoine
    planches = planches_atlas(p.canalisations)
    assert list(planches.numero) == list(range(1, len(planches) + 1))
    couverture = shapely.union_all(planches.geometry.values)
    assert couverture.contains(shapely.union_all(p.canalisations.geometry.values))


def test_echelle_du_profil():
    assert _echelle(300, ECHELLES_LONGUEUR, 360) == 1000
    assert _echelle(500, ECHELLES_LONGUEUR, 360) == 2000


@pytest.mark.bdd
def test_collecteurs_continus(patrimoine):
    p, _ = patrimoine
    for reseau in ("EU", "EP"):
        retenus = collecteurs(p, reseau, 3)
        assert retenus
        for c in retenus:
            assert c.longueur >= LONGUEUR_MIN_M
            assert (c.troncons.mode_circulation == "GRAVITAIRE").all()
            # Chaque tronçon part du regard où s'arrête le précédent.
            for amont, aval in pairwise(c.troncons.itertuples()):
                assert amont.code_aval == aval.code_amont
            assert c.noeuds == [c.troncons.code_amont.iloc[0], *c.troncons.code_aval]


@pytest.mark.bdd
def test_profils_pdf(patrimoine, donnees, tmp_path):
    p, _ = patrimoine
    bilan = dessiner_profils(p, donnees.mnt, tmp_path, {"EU": 2, "EP": 1}, 0.8)
    for reseau, detail in bilan.items():
        pages = sum(c["planches"] for c in detail["collecteurs"])
        assert detail["pages"] == pages == _pages_pdf(tmp_path / detail["fichier"]), reseau


@pytest.mark.bdd
def test_fiches_ouvrages(patrimoine, donnees, tmp_path):
    p, _ = patrimoine
    fichier = tmp_path / "fiches.pdf"
    bilan = dessiner_fiches(p, donnees, fichier)
    attendues = p.ouvrages.type_ouvrage.isin(TYPES_FICHES).sum()
    assert bilan["pages"] == attendues + 1 == _pages_pdf(fichier)


@pytest.mark.bdd
def test_dxf_norme(patrimoine, donnees, tmp_path):
    p, _ = patrimoine
    fichier = tmp_path / "patrimoine.dxf"
    comptes = exporter_dxf(p, donnees, fichier, "01/01/2026")
    assert verifier_dxf(fichier) == []
    for reseau in ORDRE_RESEAUX:
        attendu = (p.canalisations.type_reseau == reseau).sum()
        assert comptes[f"{reseau}_CANALISATION"] == attendu
    doc = ezdxf.readfile(fichier)
    assert doc.units == ezdxf.units.M
    assert doc.header.custom_vars.get("SYSTEME_XY").startswith("RGF93")
    assert doc.layers.get("EP_CANALISATION").dxf.linetype == "DASHED"
    # Les données étendues portent le code : le DXF se réintègre sans perte d'identifiant.
    codes = {
        e.get_xdata(APPLICATION)[0].value
        for e in doc.modelspace().query("LWPOLYLINE[layer=='EU_CANALISATION']")
    }
    assert codes == set(p.canalisations.loc[p.canalisations.type_reseau == "EU", "code"])


@pytest.mark.bdd
def test_carte_web(patrimoine, donnees, tmp_path):
    p, _ = patrimoine
    bilan = ecrire_carte_web(p, donnees.emprise, tmp_path)
    texte = (tmp_path / "donnees.js").read_text(encoding="utf-8")
    contenu = json.loads(texte.split("=", 1)[1].strip().rstrip(";"))
    assert len(contenu["canalisations"]["features"]) == bilan["canalisations"]
    lon, lat = contenu["regards"]["features"][0]["geometry"]["coordinates"]
    assert -1.70 < lon < -1.67 and 48.14 < lat < 48.17
    assert len(str(lon).split(".")[1]) <= 6
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'integrity="sha384-' in page
    assert "{{" not in page and "Réseau fictif" in page


@pytest.mark.bdd
def test_tableau_de_bord(patrimoine, tmp_path):
    _, conn = patrimoine
    iso = [
        {
            "element": "Exhaustivité : omission",
            "conforme": True,
            "taux_apres": 0.01,
            "seuil": 0.02,
            "controles": 100,
            "anomalies": 1,
            "restantes": 1,
        }
    ]
    controles = {
        "qualite_iso19157": iso,
        "anomalies": 3,
        "corrigees_auto": 1,
        "restantes": 2,
        "par_gravite": {},
        "evaluation": {"taux_detection": 1.0, "manquees": 0},
    }
    integration = {"releves": {"comptes": {}}, "classes_avant": {}, "classes_apres": {}}
    for dossier, nom, contenu in (
        ("controles", "bilan_controles.json", controles),
        ("integration", "bilan_integration.json", integration),
    ):
        (tmp_path / dossier).mkdir()
        (tmp_path / dossier / nom).write_text(json.dumps(contenu), encoding="utf-8")
    valeurs = indicateurs(conn, tmp_path)
    assert valeurs["total_km"] == pytest.approx(
        patrimoine[0].canalisations.geometry.length.sum() / 1000, rel=1e-6
    )
    for r in valeurs["reseaux"]:
        assert sum(c["part"] for c in r["classes"]) == pytest.approx(1)
    assert valeurs["anomalies"]["par_regle"]


def test_bilan_absent(tmp_path, conn_bdd):
    with pytest.raises(FileNotFoundError, match="make controles"):
        indicateurs(conn_bdd, tmp_path)


def test_lanceur_variable_imposee(monkeypatch):
    monkeypatch.setenv("HYDROSIG_QGIS_PYTHON", "/opt/qgis/python3")
    assert lanceur_qgis.trouver_qgis().commande == ["/opt/qgis/python3"]


def test_lanceur_repli_docker(monkeypatch):
    monkeypatch.delenv("HYDROSIG_QGIS_PYTHON", raising=False)
    with (
        mock.patch.object(lanceur_qgis, "_qgis_macos", return_value=None),
        mock.patch.object(lanceur_qgis, "_importe_qgis", return_value=False),
        mock.patch.object(lanceur_qgis.shutil, "which", return_value="/usr/bin/docker"),
    ):
        interpreteur = lanceur_qgis.trouver_qgis()
    assert interpreteur.conteneur
    assert lanceur_qgis.IMAGE_DOCKER in interpreteur.commande
    assert f"{lanceur_qgis.RACINE}:/projet" in interpreteur.commande


def _qgis_local() -> bool:
    try:
        return not lanceur_qgis.trouver_qgis().conteneur
    except RuntimeError:
        return False


@pytest.mark.bdd
@pytest.mark.skipif(not _qgis_local(), reason="QGIS non installé sur ce poste")
def test_atlas_pyqgis(patrimoine, donnees):
    """Atlas complet par le Python de QGIS (une trentaine de secondes)."""
    from hydrosig.config import RACINE
    from hydrosig.valorisation.chaine import atlas

    p, _ = patrimoine
    dossier = RACINE / "sorties" / "tests_atlas"
    dossier.mkdir(parents=True, exist_ok=True)
    geopackage = dossier / "patrimoine.gpkg"
    comptes = ecrire_geopackage(p, donnees, geopackage)
    bilan = atlas(dossier, geopackage, "01/01/2026")
    assert bilan["planches"] == comptes["planche_atlas"]
    assert _pages_pdf(dossier / "atlas_reseaux.pdf") == bilan["planches"]
    assert (dossier / "atlas_reseaux.qgz").exists()
