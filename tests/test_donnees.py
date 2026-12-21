"""Tests de l'étape 2 : extrait figé, générateur de réseau, erreurs injectées, livrables terrain."""

import csv
import json

import ezdxf
import numpy as np
import pandas as pd
import pytest
from PIL import Image

from hydrosig.donnees import telechargement
from hydrosig.donnees.configuration import charger_configuration
from hydrosig.donnees.degradation import ERREURS_PREVUES, Degradeur
from hydrosig.donnees.generateur import LIMITE_SECTEUR, MATERIAU_DIAMETRES, Generateur
from hydrosig.donnees.sources import Mnt, charger_secteur
from hydrosig.donnees.telechargement import DOSSIER_FIGE, SourceIndisponible, empreinte
from hydrosig.donnees.terrain import ecrire_plan_scanne, ecrire_recolements, ecrire_releves

GRAVITAIRE = ("EU", "UNI", "EP")


@pytest.fixture(scope="module")
def config():
    return charger_configuration()


@pytest.fixture(scope="module")
def donnees():
    return charger_secteur("fige")


@pytest.fixture(scope="module")
def verite(config, donnees):
    return Generateur(config, donnees).generer()


@pytest.fixture(scope="module")
def resultat(config, verite):
    return Degradeur(verite, config.graine).executer()


# Extrait figé et configuration


def test_extrait_fige_conforme_au_manifeste():
    manifeste = json.loads((DOSSIER_FIGE / "manifeste.json").read_text(encoding="utf-8"))
    for entree in manifeste:
        fichier = entree["fichier"].split(":")[0]
        assert empreinte(DOSSIER_FIGE / fichier) == entree["sha256"], fichier
        assert entree["source"] and entree["licence"] and entree["date"]


def test_configuration_emprise_invalide(tmp_path):
    fichier = tmp_path / "donnees.yml"
    fichier.write_text(
        "commune: {}\nsecteur: {emprise: [10, 10, 5, 20]}\nsources: {}\ngenerateur: {}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Emprise du secteur invalide"):
        charger_configuration(fichier)


def test_mnt_interpolation_et_hors_emprise():
    mnt = Mnt(DOSSIER_FIGE / "mnt.tif")
    # Altitudes plausibles pour Saint-Grégoire (vallée de l'Ille, plateau vers 50 m).
    z = mnt.altitude([351500, 352000], [6794000, 6794500])
    assert ((z > 20) & (z < 80)).all()
    with pytest.raises(ValueError, match="hors de l'emprise"):
        mnt.altitude(300000, 6000000)


def test_source_injoignable_message_clair(monkeypatch):
    def refus(*args, **kwargs):
        raise telechargement.requests.ConnectionError("réseau coupé")

    monkeypatch.setattr(telechargement.requests, "get", refus)
    monkeypatch.setattr(telechargement.time, "sleep", lambda s: None)
    with pytest.raises(SourceIndisponible, match="Source injoignable"):
        telechargement.telecharger_wfs("https://exemple.invalid/wfs", "COUCHE", (0, 0, 1, 1))


# Réseau vérité terrain


def test_generation_reproductible(config, donnees, verite):
    seconde = Generateur(config, donnees).generer()
    for nom in ("noeuds", "canalisations", "branchements"):
        a, b = getattr(verite, nom), getattr(seconde, nom)
        assert a["code"].tolist() == b["code"].tolist()
        assert a.geometry.to_wkb().tolist() == b.geometry.to_wkb().tolist()


def test_volumes_du_reseau(verite):
    k = verite.canalisations
    assert set(k["type_reseau"]) == {"EU", "UNI", "EP", "AEP"}
    assert k.length.sum() > 40_000
    assert len(verite.branchements) > 1000
    assert verite.noeuds["code"].is_unique and k["code"].is_unique


def test_canalisations_gravitaires_en_pente(config, verite):
    k = verite.canalisations
    k = k[k["type_reseau"].isin(GRAVITAIRE) & (k["mode_circulation"] == "GRAVITAIRE")]
    pente = (k["fe_amont"] - k["fe_aval"]) / k.length * 100
    minimum = k["type_reseau"].map(config.generateur["pente_min_pct"])
    assert (pente >= minimum - 0.01).all()


def test_espacement_des_regards(verite):
    k = verite.canalisations
    k = k[k["type_reseau"].isin(GRAVITAIRE) & (k["fonction"] == "COLLECTE")]
    # Pas de 30 à 80 m avec une variation de 15 % ; les tronçons courts sont des carrefours.
    assert k.length.max() <= 100
    assert k.length.median() > 30


def test_profondeur_des_regards(config, verite):
    n = verite.noeuds
    regards = n[n["nature"] == "REGARD"]
    profondeur = regards["z_tn"] - regards["z_radier"]
    assert profondeur.min() >= config.generateur["profondeur_min_m"] - 1e-6
    assert profondeur.max() < 6


def test_aval_vers_un_exutoire(verite):
    """Chaque regard gravitaire a une canalisation aval, sauf les sorties de secteur."""
    n, k = verite.noeuds, verite.canalisations
    regards = n[(n["nature"] == "REGARD") & n["type_reseau"].isin(GRAVITAIRE)]
    sans_aval = regards[~regards["code"].isin(k["code_amont"])]
    assert (sans_aval["commentaire"] == LIMITE_SECTEUR).all()


def test_diametres_du_catalogue(verite):
    for t in (verite.canalisations, verite.branchements):
        for materiau, dn in zip(t["materiau"], t["diametre_mm"], strict=True):
            assert dn in MATERIAU_DIAMETRES[materiau], (materiau, dn)


@pytest.mark.bdd
def test_catalogue_identique_a_la_base(conn_test):
    with conn_test.cursor() as cur:
        cur.execute("SELECT materiau, diametre_mm FROM ref.materiau_diametre")
        en_base: dict[str, set[int]] = {}
        for materiau, dn in cur.fetchall():
            en_base.setdefault(materiau, set()).add(dn)
    assert {m: set(d) for m, d in MATERIAU_DIAMETRES.items()} == en_base


# Base existante dégradée


def test_manifeste_des_erreurs(resultat):
    erreurs = resultat.erreurs
    assert erreurs["id_erreur"].is_unique
    assert erreurs["type_erreur"].value_counts().to_dict() == ERREURS_PREVUES
    assert erreurs[["x", "y"]].notna().all().all()


def test_erreurs_rattachees_a_la_base(resultat):
    base = resultat.base
    for table, groupe in resultat.erreurs.groupby("table"):
        codes = set(getattr(base, table + "s")["code"])
        assert set(groupe["code_objet"]) <= codes, table


def test_travaux_neufs_absents_de_la_base(resultat, verite):
    for reseau, retenu in resultat.retenus_recolement.items():
        assert retenu["canalisations"], reseau
        assert not set(retenu["canalisations"]) & set(resultat.base.canalisations["code"])
        assert set(retenu["canalisations"]) <= set(verite.canalisations["code"])


def test_precision_selon_la_zone(resultat):
    n = resultat.base.noeuds
    za = n[(n["zone"] == "ZA") & (n["source"] == "RECOLEMENT")]["incertitude_xy_m"]
    bourg = n[n["zone"] == "BOURG"]["incertitude_xy_m"]
    assert za.max() <= 0.40 < bourg.median()


# Livrables terrain fictifs


def test_releves_gnss(tmp_path, config, verite, resultat):
    fichiers = ecrire_releves(verite, resultat, tmp_path, config.graine)
    assert len(fichiers) == 3
    lignes = []
    for f in fichiers:
        with f.open(encoding="utf-8") as flux:
            lignes += list(csv.DictReader(flux, delimiter=";"))
    assert set(lignes[0]) == {
        "matricule",
        "code_objet",
        "x",
        "y",
        "z",
        "profondeur",
        "precision_xy",
        "precision_z",
        "date_leve",
    }
    assert len(lignes) >= len(resultat.regards_leves)
    assert len({ligne["matricule"] for ligne in lignes}) == len(lignes)


def test_recolements_dxf(tmp_path, verite, resultat):
    fichiers = ecrire_recolements(verite, resultat, tmp_path)
    assert len(fichiers) == 2
    for f in fichiers:
        reseau = "EU" if "_eu_" in f.name else "EP"
        doc = ezdxf.readfile(f)
        msp = doc.modelspace()
        polylignes = msp.query(f'LWPOLYLINE[layer=="{reseau}_CANALISATION"]')
        codes = {p.get_xdata("HYDROSIG")[0].value for p in polylignes}
        assert codes == set(resultat.retenus_recolement[reseau]["canalisations"])
        # Le regard existant de raccordement figure aussi sur le plan.
        assert len(msp.query(f'INSERT[layer=="{reseau}_REGARD"]')) == (
            len(resultat.retenus_recolement[reseau]["noeuds"]) + 1
        )


def test_plan_scanne_et_calage(tmp_path, config, donnees, verite):
    scan, calage = ecrire_plan_scanne(verite, donnees, tmp_path, config.graine)
    with Image.open(scan) as image:
        assert image.width > 2000 and image.height > 1800
    points = pd.read_csv(calage, sep=";")
    assert len(points) == 8
    assert np.isfinite(points[["colonne", "ligne", "x", "y"]].to_numpy()).all()


@pytest.mark.bdd
def test_chargement_en_base(conn_test, resultat):
    from hydrosig.donnees.chargement import charger_reseau

    comptes = charger_reseau(conn_test, resultat.base)
    base = resultat.base
    assert comptes["noeud"] == len(base.noeuds)
    assert comptes["canalisation"] == len(base.canalisations)
    assert comptes["branchement"] == len(base.branchements)
    with conn_test.cursor() as cur:
        cur.execute("SELECT count(*) FROM reseau.canalisation WHERE longueur_m IS NULL")
        assert cur.fetchone()[0] == 0
