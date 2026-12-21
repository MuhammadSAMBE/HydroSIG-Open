"""Tests de l'étape 3 : intégration des relevés, des récolements DXF et du plan scanné."""

import math

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from hydrosig.donnees.chargement import charger_reseau
from hydrosig.integration.lots import charger_parametres
from hydrosig.integration.plan_scanne import caler, integrer_plan
from hydrosig.integration.recolements import integrer_recolements, lire_dxf
from hydrosig.integration.releves import integrer_releves, lire_csv

ENTETE = "matricule;code_objet;x;y;z;profondeur;precision_xy;precision_z;date_leve\n"


@pytest.fixture(scope="module")
def parametres():
    return charger_parametres()


# Lecture des fichiers


def test_csv_lignes_invalides(tmp_path):
    fichier = tmp_path / "releves.csv"
    fichier.write_text(
        ENTETE + "P1;EU-R-0001;351800,5;6794000,2;45,1;1,8;0,015;0,02;2026-11-16\n"
        "P2;;abc;6794000;45;1.8;0.015;0.02;2026-11-16\n"
        "P3;;6794000;351800;45;1.8;0.015;0.02;2026-11-16\n"
        "P4;;351800;6794000;45;;0.015;0.02;16/11/2026\n",
        encoding="utf-8",
    )
    points, rejets = lire_csv(fichier)
    assert [p["matricule"] for p in points] == ["P1"]
    assert points[0]["x"] == pytest.approx(351800.5)
    assert [r.ligne for r in rejets] == [3, 4, 5]
    assert "hors Lambert 93" in rejets[1].motif


def test_csv_colonnes_absentes(tmp_path):
    fichier = tmp_path / "releves.csv"
    fichier.write_text("matricule;x;y\nP1;1;2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="colonnes absentes"):
        lire_csv(fichier)


def test_lecture_dxf(livrables, resultat):
    cartouche, objets = lire_dxf(livrables / "recolement_eu_extension_za.dxf")
    assert "2154" in cartouche["SYSTEME_XY"] and cartouche["DATE_RECEPTION"]
    canalisations = [o for o in objets if o.nature == "CANALISATION"]
    assert {o.attributs["code"] for o in canalisations} == set(
        resultat.retenus_recolement["EU"]["canalisations"]
    )
    assert all(o.attributs["annee_pose"] > 1990 for o in canalisations)


# Calage affine


def test_calage_retrouve_la_transformation():
    vraie = Affine.translation(351700, 6794300) @ Affine.rotation(-3.5) @ Affine.scale(0.25, -0.25)
    points = []
    for k, (col, lig) in enumerate(
        [(100, 100), (1900, 150), (1800, 1700), (200, 1600), (900, 800)]
    ):
        x, y = vraie @ (col, lig)
        points.append({"point": f"C{k}", "colonne": col, "ligne": lig, "x": x, "y": y})
    calage = caler(points)
    assert calage.rms_m < 1e-4
    assert calage.rotation_deg == pytest.approx(-3.5, abs=1e-5)
    assert calage.echelle_m_par_pixel == pytest.approx((0.25, 0.25), abs=1e-6)


def test_calage_trop_peu_de_points():
    with pytest.raises(ValueError, match="au moins 4"):
        caler([{"colonne": 0, "ligne": 0, "x": 0, "y": 0}] * 3)


# Intégration en base


@pytest.fixture
def base_chargee(conn_test, resultat):
    charger_reseau(conn_test, resultat.base)
    return conn_test


@pytest.mark.bdd
def test_releves_apparies_sans_erreur(base_chargee, livrables, parametres, verite):
    conn = base_chargee
    bilan = integrer_releves(conn, sorted(livrables.glob("releves_*.csv")), parametres["releves"])
    assert bilan.comptes["REJETE"] == 2
    assert bilan.comptes["CODE"] + bilan.comptes["PROXIMITE"] > 500
    # Les six regards inconnus du terrain ne sont rattachés à rien.
    assert bilan.comptes["NON_APPARIE"] >= 6
    vrais = verite.noeuds.set_index("code")
    with conn.cursor() as cur:
        cur.execute(
            "SELECT n.code, ST_X(n.geom), ST_Y(n.geom) FROM terrain.releve r "
            "JOIN reseau.noeud n USING (id_noeud) WHERE r.statut = 'APPARIE'"
        )
        for code, x, y in cur.fetchall():
            v = vrais.loc[code].geometry
            # Le regard mis à jour est à la précision du GNSS de sa vraie position.
            assert math.hypot(x - v.x, y - v.y) < 0.1, code
        cur.execute(
            "SELECT count(*) FROM reseau.noeud WHERE source = 'LEVE_GNSS' "
            "AND classe_precision_xy <> 'A'"
        )
        assert cur.fetchone()[0] == 0


@pytest.mark.bdd
def test_releves_ecarts_traces(base_chargee, livrables, parametres, resultat):
    conn = base_chargee
    integrer_releves(conn, sorted(livrables.glob("releves_*.csv")), parametres["releves"])
    decales = resultat.erreurs[resultat.erreurs["type_erreur"] == "DECALAGE_XY"]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT n.code, r.ecart_xy_m FROM terrain.releve r JOIN reseau.noeud n "
            "USING (id_noeud) WHERE n.code = ANY(%s)",
            (list(decales["code_objet"]),),
        )
        ecarts = dict(cur.fetchall())
    assert len(ecarts) == len(decales)
    assert min(ecarts.values()) > 1.0


@pytest.mark.bdd
def test_lot_deja_integre_ignore(base_chargee, livrables, parametres):
    fichiers = sorted(livrables.glob("releves_*.csv"))
    integrer_releves(base_chargee, fichiers, parametres["releves"])
    second = integrer_releves(base_chargee, fichiers, parametres["releves"])
    assert second.ignores == [f.name for f in fichiers]
    assert second.fichiers == []


@pytest.mark.bdd
def test_recolements_integres(base_chargee, livrables, parametres, resultat):
    conn = base_chargee
    bilans = integrer_recolements(conn, sorted(livrables.glob("*.dxf")), parametres["recolements"])
    for bilan in bilans:
        for nature, comptes in bilan.comptes.items():
            assert comptes.get("REJETE", 0) == 0, (bilan.fichier, nature)
    codes = [c for r in resultat.retenus_recolement.values() for c in r["canalisations"]]
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM reseau.canalisation WHERE code = ANY(%s) "
            "AND id_noeud_amont IS NOT NULL AND id_noeud_aval IS NOT NULL "
            "AND classe_precision_xy = 'A' AND source = 'RECOLEMENT'",
            (codes,),
        )
        assert cur.fetchone()[0] == len(codes)
        # Chaque canalisation neuve touche exactement ses deux regards.
        cur.execute(
            """
            SELECT max(greatest(ST_Distance(ST_StartPoint(c.geom), a.geom),
                                ST_Distance(ST_EndPoint(c.geom), b.geom)))
            FROM reseau.canalisation c
            JOIN reseau.noeud a ON a.id_noeud = c.id_noeud_amont
            JOIN reseau.noeud b ON b.id_noeud = c.id_noeud_aval
            WHERE c.code = ANY(%s)
            """,
            (codes,),
        )
        assert cur.fetchone()[0] < 0.001


@pytest.mark.bdd
def test_plan_scanne_cale_sur_le_reseau(base_chargee, livrables, parametres, verite, tmp_path):
    bilan = integrer_plan(
        base_chargee,
        livrables / "plan_aep_bourg_1978_scan.png",
        livrables / "plan_aep_bourg_1978_points_calage.csv",
        tmp_path,
        parametres["plan_scanne"],
    )
    assert bilan["rms_m"] < 0.5
    aep = verite.canalisations[verite.canalisations["type_reseau"] == "AEP"]
    with rasterio.open(tmp_path / bilan["geotiff"]) as src:
        assert src.crs.to_epsg() == 2154
        points = [
            g.interpolate(f, normalized=True) for g in aep.geometry for f in (0.25, 0.5, 0.75)
        ]
        valeurs = np.array([v[0] for v in src.sample([(p.x, p.y) for p in points])])
        fond = np.median(src.read(1)[src.read(1) > 0])
    # Les conduites réelles tombent sur les traits sombres du plan calé.
    sous_conduites = np.median(valeurs[valeurs > 0])
    assert sous_conduites < fond - 40
