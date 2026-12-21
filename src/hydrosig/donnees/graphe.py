"""Graphe de la voirie, support du tracé des réseaux fictifs."""

from __future__ import annotations

import logging

import geopandas as gpd
import networkx as nx
from shapely import ops
from shapely.geometry import LineString, Point, box

journal = logging.getLogger(__name__)

# Voies circulées et ouvertes : les réseaux ne sont pas posés sous les sentiers.
# Les routes à deux chaussées sont écartées pour ne pas doubler les collecteurs.
NATURES_RETENUES = {"Route à 1 chaussée", "Rond-point"}
LONGUEUR_MIN_TRONCON_M = 12.0


def _cle(point: tuple[float, ...]) -> tuple[float, float]:
    """Clé de nœud arrondie au décimètre : les tronçons BD TOPO partagent leurs extrémités."""
    return (round(point[0], 1), round(point[1], 1))


def construire_graphe(voirie: gpd.GeoDataFrame, emprise: tuple[float, ...]) -> nx.Graph:
    """Graphe non orienté de la voirie du secteur (plus grande composante connexe).

    Chaque arête porte sa géométrie (« geom »), sa longueur et l'importance de la voie.
    Les tronçons très courts sont absorbés pour éviter des regards trop rapprochés.
    """
    routes = voirie[voirie["nature"].isin(NATURES_RETENUES)]
    routes = routes.clip(box(*emprise)).explode(index_parts=False)
    graphe = nx.Graph()
    for geom, importance in zip(routes.geometry, routes["importance"], strict=True):
        if geom.geom_type != "LineString" or geom.length < 0.5:
            continue
        a, b = _cle(geom.coords[0]), _cle(geom.coords[-1])
        if a == b:
            continue
        # En cas d'arête double (deux tronçons entre les mêmes nœuds), on garde la plus courte.
        if graphe.has_edge(a, b) and graphe.edges[a, b]["longueur"] <= geom.length:
            continue
        graphe.add_edge(
            a, b, geom=_orienter(geom, a), longueur=geom.length, importance=int(importance or 5)
        )

    _absorber_troncons_courts(graphe)
    composante = max(nx.connected_components(graphe), key=len)
    graphe = graphe.subgraph(composante).copy()
    journal.info(
        "Graphe viaire : %d nœuds, %d tronçons, %.1f km",
        graphe.number_of_nodes(),
        graphe.number_of_edges(),
        sum(d["longueur"] for *_, d in graphe.edges(data=True)) / 1000,
    )
    return graphe


def _orienter(geom: LineString, depart: tuple[float, float]) -> LineString:
    """Renvoie la ligne orientée pour commencer au nœud « depart »."""
    if _cle(geom.coords[0]) == depart:
        return geom
    return LineString(list(geom.coords)[::-1])


def geometrie_arete(graphe: nx.Graph, a, b) -> LineString:
    """Géométrie de l'arête orientée de a vers b."""
    return _orienter(graphe.edges[a, b]["geom"], a)


def _absorber_troncons_courts(graphe: nx.Graph) -> None:
    """Fusionne les extrémités des tronçons plus courts que LONGUEUR_MIN_TRONCON_M.

    Le nœud absorbé disparaît ; les tronçons qui y arrivaient sont prolongés jusqu'au nœud conservé.
    """
    while True:
        courtes = [
            (a, b) for a, b, d in graphe.edges(data=True) if d["longueur"] < LONGUEUR_MIN_TRONCON_M
        ]
        if not courtes:
            return
        a, b = min(courtes, key=lambda e: graphe.edges[e]["longueur"])
        # On garde le nœud de plus fort degré (carrefour) et on absorbe l'autre.
        garde, absorbe = (a, b) if graphe.degree(a) >= graphe.degree(b) else (b, a)
        for voisin in list(graphe.neighbors(absorbe)):
            if voisin == garde:
                continue
            donnees = graphe.edges[absorbe, voisin]
            coords = list(_orienter(donnees["geom"], absorbe).coords)
            coords[0] = garde
            nouvelle = LineString(coords)
            if nouvelle.length < 0.5 or (
                graphe.has_edge(garde, voisin)
                and graphe.edges[garde, voisin]["longueur"] <= nouvelle.length
            ):
                continue
            graphe.add_edge(
                garde,
                voisin,
                geom=nouvelle,
                longueur=nouvelle.length,
                importance=donnees["importance"],
            )
        graphe.remove_node(absorbe)


def point_le_plus_proche(graphe: nx.Graph, point: Point):
    """Nœud du graphe le plus proche d'un point."""
    return min(graphe.nodes, key=lambda n: (n[0] - point.x) ** 2 + (n[1] - point.y) ** 2)


def fusionner_lignes(lignes: list[LineString]) -> LineString:
    """Fusionne des lignes contiguës en une seule polyligne."""
    fusion = ops.linemerge(lignes)
    if fusion.geom_type != "LineString":
        raise ValueError("Lignes non contiguës")
    return fusion
