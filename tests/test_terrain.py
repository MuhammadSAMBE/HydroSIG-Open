"""Tests de l'étape 6 : couches de saisie QField, projet PyQGIS, retour des saisies en base."""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import psycopg
import pyogrio
import pytest
import shapely

from hydrosig.config import SRID_LAMBERT93
from hydrosig.controles.chaine import reporter_acceptations
from hydrosig.controles.regles import (
    charger_catalogue,
    enregistrer_regles,
    executer_regle,
    ouvrir_execution,
)
from hydrosig.donnees.chargement import charger_mnt, charger_reseau
from hydrosig.donnees.telechargement import DOSSIER_FIGE
from hydrosig.qfield.importation import importer_saisies
from hydrosig.qfield.saisies import CHAMPS_VERIFICATION, SCHEMAS, creer_saisies
from hydrosig.valorisation import lanceur_qgis
from hydrosig.valorisation.extraction import lire_patrimoine


@pytest.fixture(scope="module")
def base_controlee(parametres_test, resultat):
    """Base dégradée et contrôlée ; chaque test travaille dans une transaction annulée."""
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
        yield conn, lire_patrimoine(conn)
    finally:
        conn.rollback()
        conn.close()


def test_schema_des_saisies(tmp_path):
    anomalies = gpd.GeoDataFrame(
        {
            "id_anomalie": [7],
            "code_regle": ["R"],
            "libelle": ["L"],
            "gravite": ["MAJEURE"],
            "code_objet": ["EU-R-0001"],
            "message": ["m"],
        },
        geometry=[shapely.Point(351500, 6794000)],
        crs=SRID_LAMBERT93,
    )
    fichier = tmp_path / "saisies.gpkg"
    comptes = creer_saisies(anomalies, fichier)
    assert comptes == {"verification_anomalie": 1, "visite_regard": 0, "objet_nouveau": 0}
    for couche, schema in SCHEMAS.items():
        info = pyogrio.read_info(fichier, layer=couche)
        assert info["geometry_type"] == "Point"
        assert list(info["fields"]) == list(schema)
    info = pyogrio.read_info(fichier, layer="verification_anomalie")
    assert set(CHAMPS_VERIFICATION) <= set(info["fields"])
    assert dict(zip(info["fields"], info["dtypes"], strict=True))["id_anomalie"] == "int64"


def _saisies_terrain(patrimoine, fichier):
    """Simule le retour d'une tablette : visites, vérifications et un objet nouveau."""
    creer_saisies(patrimoine.anomalies, fichier)
    regards = patrimoine.regards.set_index("code")
    visites = gpd.GeoDataFrame(
        {
            "code_regard": ["EU-R-0028", "EP-R-0002", "EU-R-9999"],
            "date_visite": pd.to_datetime(["2026-12-01 09:30"] * 3),
            "agent": ["Agent fictif"] * 3,
            "etat": ["DEGRADE", "BON", "BON"],
            "tampon": ["DESCELLE", "ACCESSIBLE", "ACCESSIBLE"],
            "encrassement": ["FORT", None, None],
            "eaux_claires": [True, False, False],
            "profondeur_mesuree_m": [regards.loc["EU-R-0028", "profondeur"] + 0.25, None, 1.5],
            "photo": [None] * 3,
            "commentaire": ["Racines visibles", None, None],
        },
        geometry=[
            regards.loc["EU-R-0028"].geometry,
            regards.loc["EP-R-0002"].geometry,
            shapely.Point(351600, 6794100),
        ],
        crs=SRID_LAMBERT93,
    )
    verifications = pyogrio.read_dataframe(fichier, layer="verification_anomalie")
    verifications.loc[0, ["verification", "commentaire_terrain"]] = ["INFIRMEE", "Regard conforme"]
    verifications.loc[1, "verification"] = "CONFIRMEE"
    verifications.loc[2, "verification"] = "INFIRMEE"
    verifications["date_verification"] = pd.Timestamp("2026-12-01 10:00")
    objets = gpd.GeoDataFrame(
        {
            "type_objet": ["AVALOIR"],
            "type_reseau": ["EP"],
            "date_releve": pd.to_datetime(["2026-12-01 11:00"]),
            "agent": ["Agent fictif"],
            "precision_xy_m": [0.02],
            "photo": [None],
            "commentaire": ["Grille sous voirie"],
        },
        geometry=[shapely.Point(351700, 6794200)],
        crs=SRID_LAMBERT93,
    )
    for couche, gdf in (
        ("visite_regard", visites),
        ("verification_anomalie", verifications),
        ("objet_nouveau", objets),
    ):
        pyogrio.write_dataframe(gdf, fichier, layer=couche, driver="GPKG")
    return verifications


@pytest.mark.bdd
def test_retour_terrain(base_controlee, tmp_path):
    conn, patrimoine = base_controlee
    fichier = tmp_path / "saisies.gpkg"
    verifications = _saisies_terrain(patrimoine, fichier)
    bilan = importer_saisies(conn, fichier)

    assert bilan["visites"]["integrees"] == 2
    assert bilan["visites"]["rejets"] == ["EU-R-9999 : regard inconnu en base"]
    assert len(bilan["visites"]["ecarts_profondeur"]) == 1
    with conn.cursor() as cur:
        cur.execute(
            "SELECT n.etat, i.description FROM reseau.intervention i "
            "JOIN reseau.noeud n USING (id_noeud) "
            "WHERE i.type_intervention = 'VISITE' AND n.code = 'EU-R-0028'"
        )
        etat, description = cur.fetchone()
    assert etat == "DEGRADE"
    assert "Tampon : descellé ou bruyant" in description and "Racines visibles" in description

    v = bilan["verifications"]
    assert (v["acceptees"], v["confirmees"], len(v["rejets"])) == (1, 1, 1)
    with conn.cursor() as cur:
        cur.execute(
            "SELECT statut, verification_terrain FROM controle.anomalie WHERE id_anomalie = %s",
            (int(verifications.loc[0, "id_anomalie"]),),
        )
        assert cur.fetchone() == ("ACCEPTEE", "INFIRMEE")
    assert bilan["objets_nouveaux"][0].startswith("AVALOIR EP")
    # Le même fichier rapporté deux fois n'est intégré qu'une fois.
    assert importer_saisies(conn, fichier) == {}

    # Une copie retouchée change d'empreinte : ses saisies déjà intégrées sont rejetées.
    copie = tmp_path / "saisies_copie.gpkg"
    for couche in SCHEMAS | {"verification_anomalie": None}:
        gdf = pyogrio.read_dataframe(fichier, layer=couche)
        gdf["agent"] = "Autre agent"
        pyogrio.write_dataframe(gdf, copie, layer=couche, driver="GPKG")
    bilan = importer_saisies(conn, copie)
    assert bilan["visites"]["integrees"] == 0
    assert sum("déjà enregistrée" in r for r in bilan["visites"]["rejets"]) == 2
    assert sum("déjà traitée" in r for r in bilan["verifications"]["rejets"]) == 1


@pytest.mark.bdd
def test_acceptation_reprise_au_controle_suivant(base_controlee, tmp_path):
    """Une anomalie infirmée sur le terrain ne revient pas au passage de contrôle suivant."""
    conn, patrimoine = base_controlee
    fichier = tmp_path / "saisies.gpkg"
    verifications = _saisies_terrain(patrimoine, fichier)
    importer_saisies(conn, fichier)
    acceptee = verifications.loc[0]
    catalogue = charger_catalogue()
    with conn.cursor() as cur:
        execution = ouvrir_execution(cur, catalogue)
        for regle in catalogue.regles:
            executer_regle(cur, regle, catalogue.parametres_sql, execution)
        reprises = reporter_acceptations(cur, execution)
        cur.execute(
            "SELECT statut, commentaire_terrain FROM controle.anomalie "
            "WHERE id_execution = %s AND code_regle = %s AND code_objet = %s",
            (execution, acceptee.code_regle, acceptee.code_objet),
        )
        assert cur.fetchall() == [("ACCEPTEE", "Regard conforme")]
    assert reprises == {acceptee.code_regle: 1}


def test_fichier_etranger(tmp_path):
    fichier = tmp_path / "autre.gpkg"
    gpd.GeoDataFrame({"a": [1]}, geometry=[shapely.Point(0, 0)], crs=SRID_LAMBERT93).to_file(
        fichier, layer="autre"
    )
    with pytest.raises(ValueError, match="pas un fichier de saisies"):
        importer_saisies(None, fichier)


def _qgis_local() -> bool:
    try:
        return not lanceur_qgis.trouver_qgis().conteneur
    except RuntimeError:
        return False


@pytest.mark.bdd
@pytest.mark.skipif(not _qgis_local(), reason="QGIS non installé sur ce poste")
def test_projet_qfield(base_controlee, donnees):
    """Projet complet construit et relu par le Python de QGIS."""
    from hydrosig.config import RACINE
    from hydrosig.qfield.chaine import preparer_projet
    from hydrosig.valorisation.extraction import ecrire_geopackage

    _, patrimoine = base_controlee
    dossier = RACINE / "sorties" / "tests_qfield"
    source = dossier.with_name("tests_qfield_source") / "patrimoine.gpkg"
    source.parent.mkdir(parents=True, exist_ok=True)
    ecrire_geopackage(patrimoine, donnees, source)
    bilan = preparer_projet(dossier, source)
    assert bilan["couches_invalides"] == []
    assert bilan["editables"] == [
        "Anomalies à vérifier",
        "Objets non répertoriés",
        "Visites de regards",
    ]
    assert bilan["widgets"]["ValueRelation"] == 1
    assert bilan["widgets"]["ValueMap"] >= 6
    assert bilan["champs_contraints"] >= 10
    # Onglets réels (type Tab), pas de simples cadres.
    assert bilan["onglets"] == {
        "Anomalies à vérifier": 2,
        "Objets non répertoriés": 2,
        "Visites de regards": 3,
    }
    assert (dossier.with_name("tests_qfield.zip")).exists()
