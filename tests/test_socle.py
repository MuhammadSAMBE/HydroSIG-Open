"""Tests du socle : configuration, ligne de commande, connexion PostGIS."""

from __future__ import annotations

import pytest

from hydrosig import __version__
from hydrosig.__main__ import main
from hydrosig.bdd import versions
from hydrosig.config import ParametresBdd, charger_parametres_bdd


def test_parametres_lus_depuis_l_environnement(monkeypatch, tmp_path) -> None:
    for nom, valeur in {
        "POSTGRES_HOST": "serveur",
        "POSTGRES_PORT": "6000",
        "POSTGRES_DB": "base_test",
        "POSTGRES_USER": "util",
        "POSTGRES_PASSWORD": "secret",
    }.items():
        monkeypatch.setenv(nom, valeur)
    p = charger_parametres_bdd(tmp_path / "absent.env")
    assert (p.hote, p.port, p.base, p.utilisateur) == ("serveur", 6000, "base_test", "util")
    assert "password=secret" in p.dsn


def test_parametres_manquants_message_clair(monkeypatch, tmp_path) -> None:
    for nom in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(nom, raising=False)
    with pytest.raises(RuntimeError, match="make installer"):
        charger_parametres_bdd(tmp_path / "absent.env")


def test_mot_de_passe_masque_dans_repr() -> None:
    p = ParametresBdd("h", 1, "b", "u", "tres_secret")
    assert "tres_secret" not in repr(p)


def test_version_cli(capsys) -> None:
    with pytest.raises(SystemExit) as fin:
        main(["--version"])
    assert fin.value.code == 0
    assert __version__ in capsys.readouterr().out


@pytest.mark.bdd
def test_postgis_disponible(conn_bdd) -> None:
    v = versions(conn_bdd)
    majeure_pg = int(v["postgresql"].split(".")[0])
    majeure_postgis = int(v["postgis"].split(".")[0])
    assert majeure_pg >= 15
    assert majeure_postgis >= 3


@pytest.mark.bdd
def test_lambert93_connu_de_postgis(conn_bdd) -> None:
    with conn_bdd.cursor() as cur:
        cur.execute("SELECT srtext FROM spatial_ref_sys WHERE srid = 2154")
        ligne = cur.fetchone()
    assert ligne is not None and "Lambert" in ligne[0]
