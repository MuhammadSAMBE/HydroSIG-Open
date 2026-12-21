"""Lecture du patrimoine dans PostGIS et export d'un GeoPackage de diffusion.

Le GeoPackage sert de source unique à l'atlas QGIS et au projet QField : aucun
identifiant de connexion n'est écrit dans les projets QGIS diffusés.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import geopandas as gpd
import psycopg
import pyogrio
import shapely

from hydrosig.bdd import lire_gdf
from hydrosig.config import SRID_LAMBERT93
from hydrosig.donnees.sources import DonneesSecteur

journal = logging.getLogger(__name__)

PLANCHE_M = (280.0, 277.0)
"""Terrain couvert par une planche d'atlas A3 paysage au 1/1000 (cadre carte de 280 x 277 mm)."""

RECOUVREMENT_M = 20.0
"""Recouvrement entre planches voisines, pour qu'un regard en bord de cadre reste lisible."""


@dataclass
class Patrimoine:
    """État courant du réseau en base, après intégration et contrôle."""

    canalisations: gpd.GeoDataFrame
    regards: gpd.GeoDataFrame
    ouvrages: gpd.GeoDataFrame
    branchements: gpd.GeoDataFrame
    anomalies: gpd.GeoDataFrame
    id_execution: int | None
    """Dernier passage de contrôle ; None si la base n'a pas encore été contrôlée."""

    def noeuds(self) -> gpd.GeoDataFrame:
        """Regards et ouvrages réunis, indexés par code (extrémités des canalisations)."""
        colonnes = ["code", "type_reseau", "z_tn", "z_radier", "classe_precision_xy", "geometry"]
        regards = self.regards[colonnes].assign(nature="REGARD", type_ouvrage=None)
        ouvrages = self.ouvrages[[*colonnes, "type_ouvrage"]].assign(nature="OUVRAGE")
        tous = gpd.GeoDataFrame(
            [*regards.to_dict("records"), *ouvrages.to_dict("records")],
            geometry="geometry",
            crs=SRID_LAMBERT93,
        )
        return tous.set_index("code")


def lire_patrimoine(conn: psycopg.Connection) -> Patrimoine:
    """Lit canalisations, regards, ouvrages, branchements et anomalies à traiter."""
    canalisations = lire_gdf(
        conn,
        """
        SELECT code, type_reseau, fonction, mode_circulation, materiau, libelle_materiau,
               diametre_mm, code_amont, code_aval, fe_amont, fe_aval, longueur_m, pente_pct,
               profondeur_amont_m, profondeur_aval_m, annee_pose, etat,
               classe_precision_xy, classe_precision_z, source, date_leve,
               ST_AsBinary(geom) AS geom
        FROM reseau.v_canalisation ORDER BY code
        """,
    )
    regards = lire_gdf(
        conn,
        """
        SELECT code, type_reseau, type_regard, forme, dimension_mm, z_tn, z_radier,
               profondeur, incertitude_xy_m, classe_precision_xy, classe_precision_z,
               source, date_leve, annee_pose, etat, nb_entrees, nb_sorties,
               ST_AsBinary(geom) AS geom
        FROM reseau.v_regard ORDER BY code
        """,
    )
    ouvrages = lire_gdf(
        conn,
        """
        SELECT o.code, o.type_reseau, o.type_ouvrage, o.libelle_type, o.nom, o.diametre_mm,
               o.nb_pompes, o.debit_nominal_m3h, o.milieu_recepteur, o.z_tn, o.z_radier,
               o.profondeur, o.incertitude_xy_m, o.classe_precision_xy, o.source,
               s.libelle AS libelle_source, o.date_leve, o.annee_pose, o.etat,
               e.libelle AS libelle_etat, ST_AsBinary(o.geom) AS geom
        FROM reseau.v_ouvrage o
        JOIN ref.source_donnee s ON s.code = o.source
        JOIN ref.etat e ON e.code = o.etat
        ORDER BY o.code
        """,
    )
    branchements = lire_gdf(
        conn,
        """
        SELECT b.code, b.type_reseau, c.code AS code_canalisation, b.id_parcelle,
               b.materiau, b.diametre_mm, b.longueur_m, b.annee_pose, b.classe_precision_xy,
               ST_AsBinary(b.geom) AS geom
        FROM reseau.branchement b JOIN reseau.canalisation c USING (id_canalisation)
        ORDER BY b.code
        """,
    )
    with conn.cursor() as cur:
        cur.execute("SELECT max(id_execution) FROM controle.execution")
        id_execution = cur.fetchone()[0]
    # Seules les anomalies encore à traiter intéressent l'exploitant.
    anomalies = lire_gdf(
        conn,
        """
        SELECT id_anomalie, code_regle, libelle, famille, gravite, element_iso19157, table_objet,
               code_objet, code_lie, message, valeur, ST_AsBinary(geom) AS geom
        FROM controle.v_anomalie
        WHERE id_execution = %s AND statut = 'A_TRAITER'
        ORDER BY CASE gravite WHEN 'BLOQUANTE' THEN 1 WHEN 'MAJEURE' THEN 2 ELSE 3 END,
                 code_regle, code_objet
        """,
        (id_execution,),
    )
    for gdf in (canalisations, regards, ouvrages, branchements, anomalies):
        _decimaux_en_flottants(gdf)
    journal.info(
        "Patrimoine lu : %d canalisations, %d regards, %d ouvrages, %d branchements, "
        "%d anomalies à traiter",
        len(canalisations),
        len(regards),
        len(ouvrages),
        len(branchements),
        len(anomalies),
    )
    return Patrimoine(canalisations, regards, ouvrages, branchements, anomalies, id_execution)


def _decimaux_en_flottants(gdf: gpd.GeoDataFrame) -> None:
    """Convertit les colonnes numeric de PostgreSQL (Decimal) en flottants, sur place."""
    for colonne in gdf.columns.drop(gdf.geometry.name):
        valeurs = gdf[colonne].dropna()
        if len(valeurs) and isinstance(valeurs.iloc[0], Decimal):
            gdf[colonne] = gdf[colonne].astype(float)


def planches_atlas(canalisations: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Découpage en planches A3 au 1/1000, limité aux planches qui portent du réseau.

    Les planches sont numérotées de gauche à droite puis du nord au sud, comme un
    tableau d'assemblage lu ligne par ligne.
    """
    xmin, ymin, xmax, ymax = canalisations.total_bounds
    largeur, hauteur = PLANCHE_M
    pas_x, pas_y = largeur - RECOUVREMENT_M, hauteur - RECOUVREMENT_M
    nb_col = math.ceil((xmax - xmin - RECOUVREMENT_M) / pas_x)
    nb_lig = math.ceil((ymax - ymin - RECOUVREMENT_M) / pas_y)
    # Centrage de la grille sur le réseau : les marges se répartissent des deux côtés.
    x0 = (xmin + xmax) / 2 - (nb_col * pas_x + RECOUVREMENT_M) / 2
    y1 = (ymin + ymax) / 2 + (nb_lig * pas_y + RECOUVREMENT_M) / 2
    reseau = shapely.union_all(canalisations.geometry.values)
    planches = []
    for lig in range(nb_lig):
        for col in range(nb_col):
            cadre = shapely.box(
                x0 + col * pas_x,
                y1 - lig * pas_y - hauteur,
                x0 + col * pas_x + largeur,
                y1 - lig * pas_y,
            )
            longueur = cadre.intersection(reseau).length
            if longueur > 0:
                planches.append(
                    {
                        "ligne": lig + 1,
                        "colonne": col + 1,
                        "lineaire_m": round(longueur, 1),
                        "geometry": cadre,
                    }
                )
    gdf = gpd.GeoDataFrame(planches, geometry="geometry", crs=SRID_LAMBERT93)
    gdf.insert(0, "numero", range(1, len(gdf) + 1))
    return gdf


def ecrire_geopackage(
    patrimoine: Patrimoine, secteur: DonneesSecteur, fichier: Path
) -> dict[str, int]:
    """Écrit le GeoPackage de diffusion (réseau, anomalies, fond de plan, planches d'atlas).

    Version 1.2 du format : elle est lue sans avertissement par toutes les versions de QGIS
    et de QField encore en service.
    """
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.unlink(missing_ok=True)
    couches = {
        "canalisation": patrimoine.canalisations,
        "regard": patrimoine.regards,
        "ouvrage": patrimoine.ouvrages,
        "branchement": patrimoine.branchements,
        "anomalie": patrimoine.anomalies,
        "planche_atlas": planches_atlas(patrimoine.canalisations),
        "parcelle": secteur.parcelles,
        "bati": secteur.bati,
        "voirie": secteur.voirie,
        "hydrographie": secteur.hydrographie,
        "emprise": secteur.emprise,
    }
    comptes = {}
    for nom, gdf in couches.items():
        pyogrio.write_dataframe(
            gdf.to_crs(SRID_LAMBERT93),
            fichier,
            layer=nom,
            driver="GPKG",
            dataset_options={"VERSION": "1.2"} if not comptes else None,
        )
        comptes[nom] = len(gdf)
    journal.info("GeoPackage de diffusion écrit : %s (%d couches)", fichier.name, len(comptes))
    return comptes
