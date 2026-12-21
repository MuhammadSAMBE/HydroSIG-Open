"""Couches de saisie du projet QField : schéma, listes de valeurs et création du GeoPackage.

Le schéma est écrit ici, en Python, et non dans le script PyQGIS : l'import des saisies
et ses tests n'ont ainsi besoin ni de QGIS ni de QField.
"""

from __future__ import annotations

import logging
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio

from hydrosig.config import SRID_LAMBERT93

journal = logging.getLogger(__name__)

LISTES = {
    "tampon": [
        ("ACCESSIBLE", "Accessible, en bon état"),
        ("DESCELLE", "Descellé ou bruyant"),
        ("CASSE", "Cassé"),
        ("BLOQUE", "Bloqué, ouverture impossible"),
        ("RECOUVERT", "Recouvert (enrobé, terre)"),
    ],
    "encrassement": [
        ("AUCUN", "Aucun dépôt"),
        ("FAIBLE", "Dépôts faibles"),
        ("FORT", "Dépôts importants, curage à prévoir"),
    ],
    "type_objet": [
        ("REGARD", "Regard non répertorié"),
        ("AVALOIR", "Avaloir ou grille"),
        ("BOUCHE_A_CLE", "Bouche à clé"),
        ("BRANCHEMENT", "Boîte de branchement"),
        ("AUTRE", "Autre objet"),
    ],
    "verification": [
        ("CONFIRMEE", "Anomalie confirmée sur place"),
        ("INFIRMEE", "Anomalie infirmée : l'objet est conforme"),
        ("NON_VERIFIABLE", "Vérification impossible"),
    ],
}
"""Listes propres au terrain ; état et réseau viennent des nomenclatures de la base."""

SCHEMAS = {
    "visite_regard": {
        "code_regard": "str",
        "date_visite": "datetime64[ms]",
        "agent": "str",
        "etat": "str",
        "tampon": "str",
        "encrassement": "str",
        "eaux_claires": "bool",
        "profondeur_mesuree_m": "float64",
        "photo": "str",
        "commentaire": "str",
    },
    "objet_nouveau": {
        "type_objet": "str",
        "type_reseau": "str",
        "date_releve": "datetime64[ms]",
        "agent": "str",
        "precision_xy_m": "float64",
        "photo": "str",
        "commentaire": "str",
    },
}
CHAMPS_VERIFICATION = {
    "verification": "str",
    "commentaire_terrain": "str",
    "date_verification": "datetime64[ms]",
    "agent": "str",
    "photo": "str",
}
COLONNES_ANOMALIE = ["id_anomalie", "code_regle", "libelle", "gravite", "code_objet", "message"]


def _vide(schema: dict[str, str]) -> gpd.GeoDataFrame:
    colonnes = {nom: pd.Series(dtype="object" if t == "str" else t) for nom, t in schema.items()}
    return gpd.GeoDataFrame(colonnes, geometry=gpd.GeoSeries([], crs=SRID_LAMBERT93))


def creer_saisies(anomalies: gpd.GeoDataFrame, fichier: Path) -> dict[str, int]:
    """Écrit saisies.gpkg : visites et objets nouveaux vides, anomalies à vérifier.

    Les champs de vérification sont ajoutés aux anomalies à traiter ; les attributs de
    l'anomalie elle-même restent en lecture seule dans le formulaire.
    """
    fichier.unlink(missing_ok=True)
    verification = anomalies[[*COLONNES_ANOMALIE, anomalies.geometry.name]].copy()
    # Identifiant entier même quand la couche est vide : l'import s'y raccroche.
    verification["id_anomalie"] = verification["id_anomalie"].astype("int64")
    for nom, type_champ in CHAMPS_VERIFICATION.items():
        verification[nom] = pd.Series(
            [None] * len(verification),
            dtype="object" if type_champ == "str" else type_champ,
            index=verification.index,
        )
    couches = {"verification_anomalie": verification}
    couches.update({nom: _vide(schema) for nom, schema in SCHEMAS.items()})
    for i, (nom, gdf) in enumerate(couches.items()):
        pyogrio.write_dataframe(
            gdf,
            fichier,
            layer=nom,
            driver="GPKG",
            geometry_type="Point",
            dataset_options={"VERSION": "1.2"} if i == 0 else None,
        )
    comptes = {nom: len(gdf) for nom, gdf in couches.items()}
    journal.info("Couches de saisie écrites : %s", comptes)
    return comptes
