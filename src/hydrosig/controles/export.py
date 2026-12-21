"""Couche d'anomalies pour QGIS (GeoPackage stylé) et carte de synthèse pour le rapport."""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import matplotlib
import pandas as pd
import psycopg
import pyogrio

from hydrosig.bdd import lire_gdf

matplotlib.use("Agg")
import matplotlib.pyplot as plt

journal = logging.getLogger(__name__)

COULEURS = {"BLOQUANTE": "#c62828", "MAJEURE": "#ef6c00", "MINEURE": "#f9c74f"}
TAILLES_MM = {"BLOQUANTE": 3.6, "MAJEURE": 3.0, "MINEURE": 2.4}


def _rgb(hexa: str) -> str:
    return ",".join(str(int(hexa[i : i + 2], 16)) for i in (1, 3, 5)) + ",255"


def style_qml() -> str:
    """Style QGIS : symbole catégorisé par gravité, étiquette au code de la règle."""
    categories, symboles = [], []
    for k, (gravite, couleur) in enumerate(COULEURS.items()):
        categories.append(
            f'<category value="{gravite}" label="{gravite.capitalize()}" '
            f'symbol="{k}" render="true"/>'
        )
        symboles.append(
            f"""<symbol type="marker" name="{k}" alpha="1" clip_to_extent="1" force_rhr="0">
      <layer class="SimpleMarker" enabled="1" pass="0" locked="0">
        <Option type="Map">
          <Option name="color" type="QString" value="{_rgb(couleur)}"/>
          <Option name="name" type="QString" value="circle"/>
          <Option name="size" type="QString" value="{TAILLES_MM[gravite]}"/>
          <Option name="size_unit" type="QString" value="MM"/>
          <Option name="outline_color" type="QString" value="35,35,35,255"/>
          <Option name="outline_width" type="QString" value="0.3"/>
          <Option name="outline_width_unit" type="QString" value="MM"/>
        </Option>
      </layer>
    </symbol>"""
        )
    return f"""<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.42" styleCategories="Symbology|Labeling">
  <renderer-v2 type="categorizedSymbol" attr="gravite" symbollevels="0" enableorderby="0"
               forceraster="0">
    <categories>
      {chr(10).join(categories)}
    </categories>
    <symbols>
    {chr(10).join(symboles)}
    </symbols>
  </renderer-v2>
  <labeling type="simple">
    <settings calloutType="simple">
      <text-style fieldName="code_regle" fontSize="7" textColor="50,50,50,255"
                  fontFamily="Arial" isExpression="0">
        <text-buffer bufferDraw="1" bufferSize="0.8" bufferColor="255,255,255,255"/>
      </text-style>
      <placement placement="1" dist="1.5" distUnits="MM"/>
      <rendering scaleVisibility="1" scaleMin="1" scaleMax="2500"/>
    </settings>
  </labeling>
</qgis>
"""


def exporter_anomalies(conn: psycopg.Connection, id_execution: int, fichier: Path) -> int:
    """Écrit les anomalies du passage en GeoPackage, avec le style QGIS par défaut intégré."""
    anomalies = lire_gdf(
        conn,
        f"""
        SELECT id_anomalie, code_regle, famille, libelle, gravite, element_iso19157,
               table_objet, code_objet, code_lie, message, valeur::float, statut,
               ST_AsBinary(geom) AS geom
        FROM controle.v_anomalie WHERE id_execution = {int(id_execution)}
        ORDER BY id_anomalie
        """,
    )
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.unlink(missing_ok=True)
    anomalies.to_file(fichier, layer="anomalies", driver="GPKG")
    qml = style_qml()
    fichier.with_suffix(".qml").write_text(qml, encoding="utf-8")
    # Table layer_styles lue par QGIS à l'ouverture : la couche arrive déjà symbolisée.
    styles = pd.DataFrame(
        {
            "f_table_catalog": [""],
            "f_table_schema": [""],
            "f_table_name": ["anomalies"],
            "f_geometry_column": ["geom"],
            "styleName": ["anomalies"],
            "styleQML": [qml],
            "styleSLD": [""],
            "useAsDefault": [True],
            "description": ["Anomalies par gravité (HydroSIG Open)"],
            "owner": [""],
            "ui": [""],
            "update_time": [pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")],
        }
    )
    pyogrio.write_dataframe(styles, fichier, layer="layer_styles", driver="GPKG")
    journal.info("Couche d'anomalies : %s (%d objets)", fichier, len(anomalies))
    return len(anomalies)


def carte_anomalies(conn: psycopg.Connection, id_execution: int, fichier: Path) -> Path:
    """Carte de situation des anomalies sur le réseau, pour le rapport HTML."""
    reseau = lire_gdf(
        conn, "SELECT type_reseau, ST_AsBinary(geom) AS geom FROM reseau.canalisation"
    )
    anomalies = lire_gdf(
        conn,
        f"SELECT gravite, ST_AsBinary(geom) AS geom FROM controle.v_anomalie "
        f"WHERE id_execution = {int(id_execution)}",
    )
    fig, ax = plt.subplots(figsize=(9, 10))
    styles_reseau = {"AEP": "#9ecae1", "EP": "#74c476", "EU": "#a1887f", "UNI": "#8d6e63"}
    for type_reseau, couleur in styles_reseau.items():
        partie = reseau[reseau["type_reseau"] == type_reseau]
        if len(partie):
            partie.plot(ax=ax, color=couleur, linewidth=0.7, label=f"Réseau {type_reseau}")
    for gravite, couleur in COULEURS.items():
        partie = anomalies[anomalies["gravite"] == gravite]
        if len(partie):
            partie.plot(
                ax=ax,
                color=couleur,
                markersize=28 if gravite != "MINEURE" else 18,
                edgecolor="#222222",
                linewidth=0.4,
                label=f"{gravite.capitalize()} ({len(partie)})",
                zorder=3,
            )
    ax.set_axis_off()
    ax.legend(loc="lower left", fontsize=8, frameon=True)
    ax.set_title("Anomalies détectées, réseau fictif de Saint-Grégoire", fontsize=11)
    fig.tight_layout()
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(fichier, dpi=110)
    plt.close(fig)
    return fichier


def lire_anomalies(conn: psycopg.Connection, id_execution: int) -> gpd.GeoDataFrame:
    """Anomalies du passage, pour les tableaux du rapport."""
    return lire_gdf(
        conn,
        f"""
        SELECT code_regle, gravite, code_objet, code_lie, message, statut,
               ST_AsBinary(geom) AS geom
        FROM controle.v_anomalie WHERE id_execution = {int(id_execution)}
        ORDER BY CASE gravite WHEN 'BLOQUANTE' THEN 1 WHEN 'MAJEURE' THEN 2 ELSE 3 END,
                 code_regle, code_objet
        """,
    )
