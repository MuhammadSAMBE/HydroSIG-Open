"""Charte graphique commune aux livrables : couleurs, traits et calques DAO.

Les couleurs suivent le code des réseaux enterrés (NF P 98-332, tableau 3) : bleu pour
l'eau potable, marron pour l'assainissement et le pluvial. Les trois réseaux
d'assainissement partagent le marron ; le type de trait les distingue, comme sur un plan
papier imprimé en couleur ou photocopié.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class StyleReseau:
    """Représentation d'un réseau sur tous les supports."""

    libelle: str
    couleur: str
    aci: int
    trait: str
    """Type de trait : CONTINU, TIRETS ou MIXTE (tiret-point)."""


RESEAUX: dict[str, StyleReseau] = {
    "AEP": StyleReseau("Eau potable", "#1f5fbf", 5, "CONTINU"),
    "EU": StyleReseau("Eaux usées", "#7a4419", 34, "CONTINU"),
    "UNI": StyleReseau("Unitaire", "#5c3311", 36, "MIXTE"),
    "EP": StyleReseau("Eaux pluviales", "#a8742c", 32, "TIRETS"),
}

GRAVITES = {"BLOQUANTE": "#dc3c3d", "MAJEURE": "#f18a59", "MINEURE": "#fbb315"}
"""Couleurs d'état des anomalies, toujours accompagnées du libellé de gravité."""

CLASSES = {"A": "#1757ac", "B": "#519ced", "C": "#b6d5f8"}
"""Classes de précision : rampe ordonnée d'une seule teinte, de la plus sûre à la moins sûre."""

TRAITS_DXF = {"CONTINU": "CONTINUOUS", "TIRETS": "DASHED", "MIXTE": "DASHDOT"}
"""Types de ligne DXF ; ils sont fournis par le gabarit standard d'ezdxf (setup=True)."""

TRAITS_MATPLOTLIB = {"CONTINU": "-", "TIRETS": (0, (6, 3)), "MIXTE": (0, (8, 2.5, 1.5, 2.5))}

FOND = {
    "parcelles": "#c9c9c9",
    "bati": "#d9d4cc",
    "bati_contour": "#a39d94",
    "voirie": "#8f8f8f",
    "hydrographie": "#6aa6d6",
}

ORDRE_RESEAUX = ("AEP", "EU", "UNI", "EP")


def calque(reseau: str, objet: str) -> str:
    """Nom de calque DAO : réseau puis objet, comme dans les récolements reçus."""
    return f"{reseau}_{objet}"


def charte_json() -> dict:
    """Charte sérialisable, transmise aux scripts PyQGIS (Python de QGIS, sans dépendances)."""
    return {
        "reseaux": {code: asdict(style) for code, style in RESEAUX.items()},
        "gravites": GRAVITES,
        "classes": CLASSES,
        "fond": FOND,
        "ordre_reseaux": list(ORDRE_RESEAUX),
    }
