"""Le cahier des charges fictif annonce les seuils réellement appliqués par la chaîne."""

import re

import pytest

from hydrosig.config import RACINE
from hydrosig.controles.regles import charger_catalogue
from hydrosig.integration.lots import charger_parametres

CAHIER = (RACINE / "01_cadrage" / "cahier_des_charges.md").read_text(encoding="utf-8")


def _nombre(texte: str) -> float:
    return float(texte.replace(",", "."))


def test_taux_de_reception_identiques_aux_regles():
    taux = {
        element: _nombre(valeur) / 100
        for element, valeur in re.findall(r"^\| ([^|]+?) \| ([\d,]+) % \|$", CAHIER, re.M)
    }
    assert taux == pytest.approx(charger_catalogue().conformite)


def test_seuils_de_controle_identiques_aux_regles():
    seuils = charger_catalogue().seuils
    lignes = dict(re.findall(r"^\| ([^|]+?) \| ([^|]+?) \|$", CAHIER, re.M))
    assert lignes["Accrochage d'une canalisation à son regard"] == (
        f"{seuils['tolerance_accrochage_m'] * 100:g} cm"
    )
    for libelle, cle in (
        ("Écart entre cote du terrain levée et MNT RGE ALTI", "ecart_z_mnt_m"),
        ("Couverture minimale au-dessus de la génératrice", "couverture_min_m"),
    ):
        assert _nombre(lignes[libelle].removesuffix(" m")) == seuils[cle]
    # Réseaux regroupés par valeur, comme dans le texte : « 0,5 % en EU, 0,4 % en UNI et EP ».
    groupes = {}
    for reseau, pente in seuils["pente_min_pct"].items():
        groupes.setdefault(pente, []).append(reseau)
    attendu = ", ".join(
        f"{str(pente).replace('.', ',')} % en {' et '.join(reseaux)}"
        for pente, reseaux in groupes.items()
    )
    assert lignes["Pente minimale"] == attendu
    assert lignes["Fil d'eau d'une canalisation sous le radier de son regard"] == (
        f"{seuils['tolerance_fe_radier_m'] * 100:g} cm"
    )


def test_seuils_d_integration_identiques_aux_parametres():
    parametres = charger_parametres()
    releves, plan = parametres["releves"], parametres["plan_scanne"]
    assert f"ne dépasse pas {releves['precision_max_xy_m'] * 100:g} cm" in CAHIER
    assert releves["precision_max_xy_m"] == releves["precision_max_z_m"]
    assert f"à plus de {parametres['recolements']['tolerance_raccordement_m'] * 100:g} cm" in CAHIER
    assert f"au moins {plan['points_min']} points de calage" in CAHIER
    assert f"ne dépasse pas {plan['rms_max_m']:g} m" in CAHIER
