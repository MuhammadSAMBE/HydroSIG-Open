"""Génération d'un réseau fictif réaliste (EU, unitaire, EP, AEP) sur la voirie réelle du secteur.

Ce module produit la « vérité terrain » : un réseau sans défaut, cohérent du point
de vue hydraulique. La base existante, imprécise et entachée d'erreurs, en est
dérivée par le module degradation.

Le réseau est entièrement fictif et ne représente pas le réseau réel de la commune.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import date
from itertools import pairwise

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from shapely import STRtree
from shapely.geometry import LineString, Point, box
from shapely.ops import linemerge, nearest_points, substring

from hydrosig.config import SRID_LAMBERT93
from hydrosig.donnees.configuration import Configuration
from hydrosig.donnees.graphe import construire_graphe, geometrie_arete
from hydrosig.donnees.sources import DonneesSecteur

journal = logging.getLogger(__name__)

# Copie de ref.materiau_diametre (02_bdd/sql/01_nomenclatures.sql) ; un test vérifie l'égalité.
MATERIAU_DIAMETRES: dict[str, list[int]] = {
    "FD": [60, 80, 100, 125, 150, 200, 250, 300],
    "FG": [60, 80, 100, 150, 200],
    "AC": [60, 80, 100, 150, 200, 300],
    "ACIER": [100, 150, 200],
    "PVC": [63, 75, 90, 110, 125, 160, 200, 250, 315, 400],
    "PVC_ANC": [63, 90, 110, 160, 200],
    "PEHD": [25, 32, 40, 50, 63, 75, 90, 110, 125, 160],
    "PLOMB": [15, 20, 25, 32],
    "PP": [160, 200, 250, 315, 400, 500],
    "BET": [300, 400, 500, 600, 800, 1000],
    "BA": [400, 500, 600, 800, 1000, 1200],
    "GRES": [150, 200, 250, 300],
    "MAC": [600, 800, 1000, 1200],
}

# Matériaux plausibles par réseau et par zone : (matériau, période de pose, poids).
MATERIAUX: dict[tuple[str, str], list[tuple[str, tuple[int, int], float]]] = {
    ("EU", "ZA"): [("PVC", (1995, 2010), 0.7), ("PP", (2002, 2012), 0.3)],
    ("EU", "BOURG"): [
        ("GRES", (1962, 1975), 0.35),
        ("AC", (1968, 1982), 0.2),
        ("PVC", (1980, 2000), 0.45),
    ],
    ("UNI", "BOURG"): [
        ("BET", (1950, 1968), 0.6),
        ("GRES", (1950, 1965), 0.3),
        ("MAC", (1930, 1950), 0.1),
    ],
    ("EP", "ZA"): [("PVC", (1995, 2010), 0.5), ("BA", (1995, 2010), 0.5)],
    ("EP", "BOURG"): [("BET", (1965, 1990), 0.7), ("PVC", (1985, 2000), 0.3)],
    ("AEP", "ZA"): [
        ("PVC", (1995, 2008), 0.4),
        ("FD", (1995, 2010), 0.4),
        ("PEHD", (2000, 2012), 0.2),
    ],
    ("AEP", "BOURG"): [
        ("FG", (1950, 1968), 0.2),
        ("AC", (1965, 1980), 0.3),
        ("PVC_ANC", (1970, 1979), 0.15),
        ("PVC", (1980, 1998), 0.15),
        ("FD", (1975, 2005), 0.2),
    ],
}
MATERIAU_SECOURS = {"EU": "PVC", "UNI": "BA", "EP": "BA", "AEP": "FD"}
LIMITE_SECTEUR = "Limite de secteur : le collecteur se poursuit hors du périmètre"


@dataclass
class Reseau:
    """Réseau complet sous forme de tables géographiques (codes métier comme clés)."""

    noeuds: gpd.GeoDataFrame
    canalisations: gpd.GeoDataFrame
    branchements: gpd.GeoDataFrame
    interventions: gpd.GeoDataFrame

    def copie(self) -> Reseau:
        return Reseau(
            *(
                t.copy()
                for t in (self.noeuds, self.canalisations, self.branchements, self.interventions)
            )
        )


@dataclass
class _Compteurs:
    valeurs: dict[str, int] = field(default_factory=dict)

    def code(self, prefixe: str, largeur: int = 4) -> str:
        self.valeurs[prefixe] = self.valeurs.get(prefixe, 0) + 1
        return f"{prefixe}-{self.valeurs[prefixe]:0{largeur}d}"


def diametre_compatible(materiau: str, besoin_mm: int) -> int | None:
    """Plus petit diamètre catalogué du matériau qui couvre le besoin, ou None."""
    for dn in MATERIAU_DIAMETRES[materiau]:
        if dn >= besoin_mm:
            return dn
    return None


class Generateur:
    """Construit le réseau de vérité à partir des données du secteur."""

    def __init__(self, config: Configuration, donnees: DonneesSecteur) -> None:
        self.config = config
        self.donnees = donnees
        self.parametres = config.generateur
        self.rng = np.random.default_rng(config.graine)
        self.codes = _Compteurs()
        self.emprise = config.emprise_secteur
        self.za = box(*config.secteur["zone_activites"])
        uni = config.secteur["unitaire"]
        self.cercle_unitaire = Point(uni["centre"]).buffer(uni["rayon_m"])
        self.noeuds: list[dict] = []
        self.canalisations: list[dict] = []
        self.branchements: list[dict] = []
        self.interventions: list[dict] = []

    # ------------------------------------------------------------------ outils

    def zone(self, geom) -> str:
        """ZA (zone d'activités) ou BOURG."""
        return "ZA" if self.za.contains(geom.centroid) else "BOURG"

    def _decalage(self, reseau: str) -> tuple[float, float]:
        dx, dy = self.parametres["decalage_m"][reseau]
        return float(dx), float(dy)

    def _choisir_materiau(self, reseau: str, zone: str) -> tuple[str, int]:
        cle = (reseau, zone) if (reseau, zone) in MATERIAUX else (reseau, "BOURG")
        options = MATERIAUX[cle]
        poids = np.array([o[2] for o in options])
        materiau, (debut, fin), _ = options[self.rng.choice(len(options), p=poids / poids.sum())]
        return materiau, int(self.rng.integers(debut, fin + 1))

    def _ajouter_noeud(self, prefixe: str, reseau: str, x: float, y: float, **attributs) -> str:
        code = self.codes.code(prefixe)
        tn = float(self.donnees.mnt.altitude(x, y)[0])
        self.noeuds.append(
            {"code": code, "type_reseau": reseau, "z_tn": round(tn, 3), "geometry": Point(x, y)}
            | attributs
        )
        return code

    # ------------------------------------------------------------------ étapes

    def generer(self) -> Reseau:
        """Enchaîne toutes les étapes et renvoie le réseau de vérité."""
        graphe = construire_graphe(self.donnees.voirie, self.emprise)
        altitudes = self.donnees.mnt.altitude(
            [n[0] for n in graphe.nodes], [n[1] for n in graphe.nodes]
        )
        for noeud, z in zip(list(graphe.nodes), altitudes, strict=True):
            graphe.nodes[noeud]["z"] = float(z)

        self._reseau_gravitaire(graphe, "EU")
        self._reseau_gravitaire(graphe, "EP")
        self._reseau_aep(graphe)
        self._branchements()
        self._interventions()
        reseau = self._en_tables()
        journal.info(
            "Réseau de vérité : %d nœuds, %d canalisations (%.1f km), %d branchements",
            len(reseau.noeuds),
            len(reseau.canalisations),
            reseau.canalisations.length.sum() / 1000,
            len(reseau.branchements),
        )
        return reseau

    # ------------------------------------------------- réseaux gravitaires

    def _points_bas_en_limite(self, graphe: nx.Graph) -> list:
        """Points bas en limite de secteur, où les collecteurs sortent vers le reste du réseau."""
        xmin, ymin, xmax, ymax = self.emprise
        noeuds = list(graphe.nodes)
        z = {n: graphe.nodes[n]["z"] for n in noeuds}
        bord = [n for n in noeuds if min(n[0] - xmin, xmax - n[0], n[1] - ymin, ymax - n[1]) < 25]
        minima = [
            n for n in bord if all(z[n] <= z[m] for m in noeuds if m != n and math.dist(n, m) < 120)
        ]
        return _espaces(sorted(minima, key=z.get), 250, 5)

    def _exutoires(self, graphe: nx.Graph, reseau: str) -> tuple[list, list]:
        """Rejets aux cours d'eau (EP) et sorties en limite de secteur (EU et EP)."""
        limites = self._points_bas_en_limite(graphe)
        if reseau == "EU":
            return [], limites
        cours_eau = self.donnees.hydrographie.geometry.union_all()
        proches = sorted(
            (n for n in graphe.nodes if Point(n).distance(cours_eau) < 60),
            key=lambda n: graphe.nodes[n]["z"],
        )
        rejets = _espaces(proches, 150, 10)
        return rejets, [n for n in limites if all(math.dist(n, r) > 150 for r in rejets)]

    def _arbre(self, graphe: nx.Graph, exutoires: list) -> dict:
        """Nœud aval de chaque nœud : plus court chemin vers un exutoire, remontées pénalisées.

        Un mètre de remontée coûte autant que 150 m de collecteur : le tracé suit la pente
        naturelle quand c'est possible, comme le ferait un projeteur.
        """
        inverse = nx.DiGraph()
        for a, b, d in graphe.edges(data=True):
            for amont, aval in ((a, b), (b, a)):
                montee = max(0.0, graphe.nodes[aval]["z"] - graphe.nodes[amont]["z"])
                inverse.add_edge(aval, amont, poids=d["longueur"] + 150 * montee)
        _, chemins = nx.multi_source_dijkstra(inverse, exutoires, weight="poids")
        return {n: chemin[-2] for n, chemin in chemins.items() if len(chemin) > 1}

    def _points_intermediaires(self, ligne: LineString) -> list[tuple[float, float]]:
        """Regards le long d'une voie : changements de direction et pas de 30 à 80 m."""
        # Le pas minimal découle de ceil(L / pas_max) : chaque intervalle dépasse 34 m si L > 80 m.
        _, esp_max = self.parametres["espacement_regards_m"]
        angle_max = math.radians(self.parametres["angle_regard_deg"])
        coords = list(ligne.simplify(1.0).coords)
        sommets = [coords[0]]
        for i in range(1, len(coords) - 1):
            v1 = np.subtract(coords[i], coords[i - 1])
            v2 = np.subtract(coords[i + 1], coords[i])
            angle = abs(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1 @ v2))
            if angle > angle_max and math.dist(sommets[-1], coords[i]) >= 10:
                sommets.append(coords[i])
        if len(sommets) > 1 and math.dist(sommets[-1], coords[-1]) < 10:
            sommets.pop()
        sommets.append(coords[-1])

        points = [sommets[0]]
        for p, q in pairwise(sommets):
            longueur = math.dist(p, q)
            n = max(1, math.ceil(longueur / esp_max))
            for k in range(1, n):
                # Léger aléa sur la position, sans sortir de l'intervalle 30 à 80 m.
                fraction = (k + self.rng.uniform(-0.15, 0.15)) / n
                points.append((p[0] + fraction * (q[0] - p[0]), p[1] + fraction * (q[1] - p[1])))
            points.append(q)
        return points

    def _ajouter_collecteurs_de_vallee(self, graphe: nx.Graph) -> nx.Graph:
        """Ajoute des tronçons hors voirie le long des cours d'eau (collecteur de fond de vallée).

        Sans eux, les eaux usées des versants devraient remonter sur le plateau du bourg
        pour rejoindre l'exutoire, ce qui multiplierait les postes de refoulement.
        """
        graphe = graphe.copy()
        lignes = linemerge(list(self.donnees.hydrographie.geometry))
        lignes = list(lignes.geoms) if hasattr(lignes, "geoms") else [lignes]
        for cours_eau in lignes:
            proches = [n for n in graphe.nodes if Point(n).distance(cours_eau) < 80]
            proches.sort(key=lambda n: cours_eau.project(Point(n)))
            for a, b in pairwise(proches):
                ligne = LineString([a, b])
                if 20 < ligne.length < 400 and not graphe.has_edge(a, b):
                    graphe.add_edge(a, b, geom=ligne, longueur=ligne.length, importance=9)
        return graphe

    def _reseau_gravitaire(self, graphe: nx.Graph, famille: str) -> None:
        """Réseau EU (avec son cœur unitaire) ou EP, tracé en arbre vers ses exutoires."""
        if famille == "EU":
            graphe = self._ajouter_collecteurs_de_vallee(graphe)
        if famille == "EP":
            # Pas de réseau pluvial séparé dans le cœur unitaire.
            graphe = graphe.copy()
            graphe.remove_edges_from(
                [
                    (a, b)
                    for a, b, d in graphe.edges(data=True)
                    if self.cercle_unitaire.contains(d["geom"].centroid)
                ]
            )
            graphe.remove_nodes_from([n for n in list(graphe.nodes) if graphe.degree(n) == 0])
        rejets, sorties = self._exutoires(graphe, famille)
        exutoires = rejets + sorties
        if not exutoires:
            raise RuntimeError(f"Aucun exutoire trouvé pour le réseau {famille}")
        aval = self._arbre(graphe, exutoires)
        dx, dy = self._decalage(famille)

        # Arbre au niveau des regards : un regard à chaque nœud de voirie, plus les intermédiaires.
        arbre = nx.DiGraph()
        for noeud in list(aval) + exutoires:
            arbre.add_node(noeud, x=noeud[0] + dx, y=noeud[1] + dy)
        compteur_inter = 0
        for amont in sorted(aval):
            ligne = geometrie_arete(graphe, amont, aval[amont])
            points = self._points_intermediaires(ligne)
            precedent = amont
            for p in points[1:-1]:
                compteur_inter += 1
                cle = ("inter", famille, compteur_inter)
                arbre.add_node(cle, x=p[0] + dx, y=p[1] + dy)
                arbre.add_edge(precedent, cle, rue=(amont, aval[amont]))
                precedent = cle
            arbre.add_edge(precedent, aval[amont], rue=(amont, aval[amont]))

        # Un exutoire que personne n'a rejoint (tous ses voisins vont ailleurs) est abandonné.
        arbre.remove_nodes_from([n for n in list(arbre.nodes) if arbre.degree(n) == 0])
        rejets = [n for n in rejets if n in arbre]
        sorties = [n for n in sorties if n in arbre]
        xs = [arbre.nodes[n]["x"] for n in arbre.nodes]
        ys = [arbre.nodes[n]["y"] for n in arbre.nodes]
        for n, tn in zip(list(arbre.nodes), self.donnees.mnt.altitude(xs, ys), strict=True):
            arbre.nodes[n]["tn"] = float(tn)
        for a, b in arbre.edges:
            na, nb = arbre.nodes[a], arbre.nodes[b]
            geom = LineString([(na["x"], na["y"]), (nb["x"], nb["y"])])
            reseau = (
                "UNI"
                if famille == "EU" and self.cercle_unitaire.contains(geom.centroid)
                else famille
            )
            arbre.edges[a, b].update(geom=geom, longueur=geom.length, reseau=reseau)

        self._calculer_fils_d_eau(arbre, famille)
        # Un poste public ne se justifie pas pour quelques regards : ces antennes en point bas
        # relèvent de pompes individuelles et sortent du réseau collectif.
        # En pluvial, une antenne trop profonde est remplacée par une gestion à la parcelle.
        prof_max = self.parametres["profondeur_max_m"]
        while petits := [
            n
            for n in arbre.nodes
            if arbre.nodes[n]["cumul"] < 10
            and (
                arbre.nodes[n].get("poste")
                or arbre.nodes[n]["tn"] - arbre.nodes[n]["radier"] > prof_max
            )
        ]:
            for n in petits:
                if n in arbre:
                    arbre.remove_nodes_from(nx.ancestors(arbre, n) | {n})
            self._calculer_fils_d_eau(arbre, famille)
        self._ecrire_gravitaire(arbre, famille, rejets, sorties)

    def _calculer_fils_d_eau(self, arbre: nx.DiGraph, famille: str) -> None:
        """Fils d'eau de l'amont vers l'aval : pente et couverture minimales, poste si besoin."""
        p = self.parametres
        prof_min, prof_max, chute = (
            p["profondeur_min_m"],
            p["profondeur_max_m"],
            p["hauteur_chute_m"],
        )
        for n in nx.topological_sort(arbre):
            noeud = arbre.nodes[n]
            entrants = list(arbre.predecessors(n))
            if entrants:
                arrivees = [arbre.edges[e, n]["arrivee"] for e in entrants]
                noeud["radier"] = min(arrivees)
                noeud["chute"] = max(arrivees) - noeud["radier"] > chute
                noeud["cumul"] = 1 + sum(arbre.nodes[e]["cumul"] for e in entrants)
                noeud["cumul_m"] = sum(
                    arbre.nodes[e]["cumul_m"] + arbre.edges[e, n]["longueur"] for e in entrants
                )
            else:
                noeud["radier"] = noeud["tn"] - prof_min - self.rng.uniform(0, 0.25)
                noeud["chute"] = False
                noeud["cumul"], noeud["cumul_m"] = 1, 0.0
            sortants = list(arbre.successors(n))
            noeud["poste"] = (
                famille == "EU" and bool(sortants) and noeud["tn"] - noeud["radier"] > prof_max
            )
            if noeud["poste"]:
                noeud["radier"] -= 0.8  # bâche de pompage sous l'arrivée la plus basse
            for s in sortants:
                arete = arbre.edges[n, s]
                aval = arbre.nodes[s]
                if noeud["poste"]:
                    # Conduite de refoulement : l'écoulement redevient gravitaire au regard suivant.
                    arete.update(mode="REFOULEMENT", fe_amont=None, fe_aval=None)
                    arete["arrivee"] = aval["tn"] - prof_min
                else:
                    pente = p["pente_min_pct"][arete["reseau"]] * (1 + self.rng.uniform(0, 0.3))
                    fe_aval = min(
                        noeud["radier"] - pente / 100 * arete["longueur"], aval["tn"] - prof_min
                    )
                    arete.update(
                        mode="GRAVITAIRE",
                        fe_amont=noeud["radier"],
                        fe_aval=fe_aval,
                        arrivee=fe_aval,
                    )

    def _dn_besoin(self, reseau: str, noeud: dict) -> int:
        if reseau == "EU":
            return 200 if noeud["cumul"] < 80 else 250 if noeud["cumul"] < 200 else 300
        if reseau == "UNI":
            return 300 if noeud["cumul"] < 30 else 400 if noeud["cumul"] < 80 else 500
        seuils = [(150, 300), (400, 400), (800, 500), (1500, 600), (3000, 800)]
        return next((dn for limite, dn in seuils if noeud["cumul_m"] < limite), 1000)

    def _ecrire_gravitaire(
        self, arbre: nx.DiGraph, famille: str, rejets: list, sorties: list
    ) -> None:
        """Crée les nœuds (regards, postes, déversoirs, rejets) et les canalisations."""
        materiau_rue: dict = {}
        codes: dict = {}
        cours_eau = self.donnees.hydrographie
        for n in nx.topological_sort(arbre):
            noeud = arbre.nodes[n]
            entrants = [arbre.edges[e, n] for e in arbre.predecessors(n)]
            sortants = [arbre.edges[n, s] for s in arbre.successors(n)]
            reseau_noeud = (sortants or entrants)[0]["reseau"]
            if noeud.get("poste"):
                prefixe, attributs = (
                    f"{reseau_noeud}-PR",
                    {
                        "nature": "OUVRAGE",
                        "type_ouvrage": "POSTE_REFOULEMENT",
                        "nb_pompes": 2,
                        "debit_nominal_m3h": round(float(self.rng.uniform(15, 60)), 1),
                    },
                )
            elif (
                famille == "EU"
                and sortants
                and sortants[0]["reseau"] == "EU"
                and any(e["reseau"] == "UNI" for e in entrants)
            ):
                prefixe, attributs = (
                    "UNI-DO",
                    {
                        "nature": "OUVRAGE",
                        "type_ouvrage": "DEVERSOIR_ORAGE",
                        "milieu_recepteur": _nom_cours_eau(cours_eau, noeud),
                    },
                )
                reseau_noeud = "UNI"
            elif n in rejets:
                prefixe, attributs = (
                    "EP-EX",
                    {
                        "nature": "OUVRAGE",
                        "type_ouvrage": "EXUTOIRE",
                        "milieu_recepteur": _nom_cours_eau(cours_eau, noeud),
                    },
                )
            else:
                prefixe, attributs = (
                    f"{reseau_noeud}-R",
                    {
                        "nature": "REGARD",
                        "type_regard": "CHUTE" if noeud["chute"] else "VISITE",
                        "forme": "CIRCULAIRE",
                        "dimension_mm": 1000,
                    },
                )
                if n in sorties:
                    attributs["commentaire"] = LIMITE_SECTEUR
            codes[n] = self._ajouter_noeud(
                prefixe,
                reseau_noeud,
                noeud["x"],
                noeud["y"],
                z_radier=round(noeud["radier"], 3),
                zone=self.zone(Point(noeud["x"], noeud["y"])),
                **attributs,
            )

        for n in nx.topological_sort(arbre):
            for s in arbre.successors(n):
                arete = arbre.edges[n, s]
                reseau = arete["reseau"]
                zone = self.zone(arete["geom"])
                cle_rue = (arete["rue"], reseau)
                if cle_rue not in materiau_rue:
                    materiau_rue[cle_rue] = self._choisir_materiau(reseau, zone)
                materiau, annee = materiau_rue[cle_rue]
                if arete["mode"] == "REFOULEMENT":
                    materiau, dn = "FD", 150
                else:
                    # Le diamètre ne diminue pas vers l'aval au sein d'un même réseau gravitaire ;
                    # en aval d'un déversoir ou d'un poste, le débit est délesté ou pompé.
                    entrants = [
                        arbre.edges[e, n]["dn"]
                        for e in arbre.predecessors(n)
                        if arbre.edges[e, n]["reseau"] == reseau
                        and arbre.edges[e, n]["mode"] == "GRAVITAIRE"
                    ]
                    besoin = max([self._dn_besoin(reseau, arbre.nodes[n]), *entrants])
                    dn = diametre_compatible(materiau, besoin)
                    if dn is None:
                        materiau = MATERIAU_SECOURS[reseau]
                        dn = diametre_compatible(materiau, besoin)
                arete["dn"] = dn
                self.canalisations.append(
                    {
                        "code": self.codes.code(f"{reseau}-C"),
                        "type_reseau": reseau,
                        "fonction": "TRANSPORT_ASS"
                        if arete["mode"] == "REFOULEMENT"
                        else "COLLECTE",
                        "mode_circulation": arete["mode"],
                        "code_amont": codes[n],
                        "code_aval": codes[s],
                        "materiau": materiau,
                        "diametre_mm": dn,
                        "fe_amont": None
                        if arete["fe_amont"] is None
                        else round(arete["fe_amont"], 3),
                        "fe_aval": None if arete["fe_aval"] is None else round(arete["fe_aval"], 3),
                        "profondeur_moy_m": None,
                        "annee_pose": annee,
                        "zone": zone,
                        "geometry": arete["geom"],
                    }
                )

    # ---------------------------------------------------------------- AEP

    def _reseau_aep(self, graphe: nx.Graph) -> None:
        """Distribution maillée : vannes aux carrefours, vidanges en antenne, poteaux incendie."""
        dx, dy = self._decalage("AEP")
        cles = {n for n in graphe.nodes if graphe.degree(n) != 2}
        chaines = _chaines(graphe, cles)
        codes: dict = {}
        xmin, ymin, xmax, ymax = self.emprise

        def noeud_cle(n) -> str:
            if n not in codes:
                en_limite = min(n[0] - xmin, xmax - n[0], n[1] - ymin, ymax - n[1]) < 20
                type_ouvrage = "VIDANGE" if graphe.degree(n) == 1 and not en_limite else "VANNE"
                prefixe = "AEP-VD" if type_ouvrage == "VIDANGE" else "AEP-V"
                codes[n] = self._ajouter_noeud(
                    prefixe,
                    "AEP",
                    n[0] + dx,
                    n[1] + dy,
                    nature="OUVRAGE",
                    type_ouvrage=type_ouvrage,
                    zone=self.zone(Point(n)),
                )
            return codes[n]

        espacement = self.parametres["espacement_poteaux_incendie_m"]
        for chaine in chaines:
            lignes = [geometrie_arete(graphe, a, b) for a, b in pairwise(chaine)]
            coords = [lignes[0].coords[0]]
            for ligne in lignes:
                coords.extend(ligne.coords[1:])
            # Les nœuds clés sont placés sur la clé du graphe (arrondie à 10 cm) :
            # les extrémités de la conduite doivent tomber exactement dessus.
            coords[0], coords[-1] = chaine[0], chaine[-1]
            polyligne = LineString([(x + dx, y + dy) for x, y in coords])
            importance = min(graphe.edges[a, b]["importance"] for a, b in pairwise(chaine))
            zone = self.zone(polyligne)
            materiau, annee = self._choisir_materiau("AEP", zone)
            antenne = graphe.degree(chaine[0]) == 1 or graphe.degree(chaine[-1]) == 1
            besoin = 150 if importance <= 4 else 75 if antenne and polyligne.length < 150 else 100
            dn = diametre_compatible(materiau, besoin) or diametre_compatible("FD", besoin)
            if diametre_compatible(materiau, besoin) is None:
                materiau = "FD"

            # Découpage aux poteaux incendie, environ tous les 200 m de conduite.
            # Poteaux incendie : au milieu des conduites de plus de 120 m, puis tous les 200 m.
            coupures = list(np.arange(espacement, polyligne.length - 30, espacement))
            if not coupures and (polyligne.length > 120 or chaine[0] == chaine[-1]):
                coupures = [polyligne.length / 2]
            debut_code = noeud_cle(chaine[0])
            bornes = [0.0, *coupures, polyligne.length]
            for k, (s0, s1) in enumerate(pairwise(bornes)):
                if k < len(coupures):
                    p = polyligne.interpolate(s1)
                    fin_code = self._ajouter_noeud(
                        "AEP-PI",
                        "AEP",
                        p.x,
                        p.y,
                        nature="OUVRAGE",
                        type_ouvrage="POTEAU_INCENDIE",
                        diametre_mm=100,
                        zone=self.zone(p),
                    )
                else:
                    fin_code = noeud_cle(chaine[-1])
                self.canalisations.append(
                    {
                        "code": self.codes.code("AEP-C"),
                        "type_reseau": "AEP",
                        "fonction": "DISTRIBUTION",
                        "mode_circulation": "PRESSION",
                        "code_amont": debut_code,
                        "code_aval": fin_code,
                        "materiau": materiau,
                        "diametre_mm": dn,
                        "fe_amont": None,
                        "fe_aval": None,
                        "profondeur_moy_m": round(float(self.rng.uniform(1.0, 1.3)), 2),
                        "annee_pose": annee,
                        "zone": zone,
                        "geometry": substring(polyligne, s0, s1),
                    }
                )
                debut_code = fin_code
        # Une vanne a le diamètre de la plus grosse conduite qu'elle équipe.
        dn_max: dict[str, int] = {}
        for c in self.canalisations:
            if c["type_reseau"] == "AEP":
                for extremite in (c["code_amont"], c["code_aval"]):
                    dn_max[extremite] = max(dn_max.get(extremite, 0), c["diametre_mm"])
        for n in self.noeuds:
            if n.get("type_ouvrage") in ("VANNE", "VIDANGE"):
                n["diametre_mm"] = dn_max.get(n["code"], 100)

    # --------------------------------------------------------- branchements

    def _branchements(self) -> None:
        """Branchements EU (ou unitaire) et AEP par parcelle bâtie, EP pour une partie."""
        bati = self.donnees.bati
        bati = bati[(bati.geometry.area > 40) & (bati["usage_1"] != "Annexe")]
        parcelles = self.donnees.parcelles
        interieur = box(*self.emprise).buffer(-15)
        parcelles = parcelles[parcelles.geometry.centroid.within(interieur)]
        baties = gpd.sjoin(
            parcelles, gpd.GeoDataFrame(geometry=bati.representative_point()), predicate="contains"
        )
        parcelles = parcelles.loc[sorted(set(baties.index))].reset_index(drop=True)

        canal = pd.DataFrame(self.canalisations)
        index_par_reseau = {}
        for groupe, reseaux in (("ASS", ["EU", "UNI"]), ("EP", ["EP"]), ("AEP", ["AEP"])):
            sel = canal[
                canal["type_reseau"].isin(reseaux) & (canal["mode_circulation"] != "REFOULEMENT")
            ]
            index_par_reseau[groupe] = (STRtree(list(sel.geometry)), sel.reset_index(drop=True))

        part_ep = self.parametres["part_parcelles_ep"]
        for parcelle in parcelles.itertuples():
            groupes = ["ASS", "AEP"] + (["EP"] if self.rng.random() < part_ep else [])
            for groupe in groupes:
                arbre, table = index_par_reseau[groupe]
                i = arbre.nearest(parcelle.geometry)
                conduite = table.iloc[i]
                if conduite.geometry.distance(parcelle.geometry) > 50:
                    continue
                piquage, boite = nearest_points(conduite.geometry, parcelle.geometry.boundary)
                ligne = LineString([piquage, boite])
                if ligne.length < 1.0:
                    continue
                reseau = conduite["type_reseau"]
                ancien = self.zone(parcelle.geometry) == "BOURG"
                if reseau == "AEP":
                    materiau, dn = (
                        ("PLOMB", 20) if ancien and conduite["annee_pose"] < 1960 else ("PEHD", 25)
                    )
                else:
                    materiau, dn = (
                        ("GRES", 150)
                        if conduite["materiau"] in ("GRES", "BET", "MAC")
                        else ("PVC", 160)
                    )
                code = self.codes.code(f"{reseau}-B", 5)
                self.branchements.append(
                    {
                        "code": code,
                        "type_reseau": reseau,
                        "code_canalisation": conduite["code"],
                        "id_parcelle": parcelle.id,
                        "materiau": materiau,
                        "diametre_mm": dn,
                        "presence_boite": reseau != "AEP",
                        "profondeur_boite_m": None
                        if reseau == "AEP"
                        else round(float(self.rng.uniform(0.6, 1.1)), 2),
                        "annee_pose": int(conduite["annee_pose"]) + int(self.rng.integers(0, 15)),
                        "zone": self.zone(parcelle.geometry),
                        "geometry": ligne,
                    }
                )
                if reseau == "AEP":
                    self._ajouter_noeud(
                        "AEP-CPT",
                        "AEP",
                        boite.x,
                        boite.y,
                        nature="OUVRAGE",
                        type_ouvrage="COMPTEUR",
                        code_branchement=code,
                        zone=self.zone(boite),
                    )
        for b in self.branchements:
            b["annee_pose"] = min(b["annee_pose"], 2025)

    # ---------------------------------------------------------- interventions

    def _interventions(self) -> None:
        """Historique fictif : réparations AEP, curages et inspections télévisées EU."""
        canal = pd.DataFrame(self.canalisations)
        aep = canal[canal["type_reseau"] == "AEP"]
        eu = canal[
            canal["type_reseau"].isin(["EU", "UNI"]) & (canal["mode_circulation"] == "GRAVITAIRE")
        ]
        defaillances = ["CASSE_LONG", "CASSE_NETTE", "DEBOITEMENT", "FISSURE", "JOINT", "PERCEMENT"]
        for type_intervention, table, nombre in (
            ("REPARATION", aep, 25),
            ("CURAGE", eu, 15),
            ("ITV", eu, 10),
        ):
            for i in self.rng.choice(len(table), size=min(nombre, len(table)), replace=False):
                conduite = table.iloc[int(i)]
                jour = date(2012, 1, 1).toordinal() + int(self.rng.integers(0, 365 * 14))
                self.interventions.append(
                    {
                        "code": self.codes.code("INT"),
                        "type_intervention": type_intervention,
                        "date_intervention": date.fromordinal(jour),
                        "entreprise": "Entreprise fictive",
                        "description": None,
                        "defaillance": (
                            str(self.rng.choice(defaillances))
                            if type_intervention == "REPARATION"
                            else None
                        ),
                        "code_canalisation": conduite["code"],
                        "geometry": conduite.geometry.interpolate(
                            float(self.rng.uniform(0.1, 0.9)), normalized=True
                        ),
                    }
                )

    def _en_tables(self) -> Reseau:
        # Année de pose d'un nœud : celle de la plus ancienne canalisation qui y aboutit.
        annees: dict[str, int] = {}
        for c in self.canalisations:
            for extremite in (c["code_amont"], c["code_aval"]):
                annees[extremite] = min(annees.get(extremite, 9999), c["annee_pose"])
        for b in self.branchements:
            annees.setdefault(b["code"], b["annee_pose"])
        for n in self.noeuds:
            n["annee_pose"] = annees.get(n["code"]) or annees.get(n.get("code_branchement"))
        # État apparent : les ouvrages anciens sont plus souvent dégradés.
        for objet in (*self.canalisations, *self.branchements, *self.noeuds):
            age = 2026 - (objet.get("annee_pose") or 1980)
            tirage = self.rng.random()
            objet["etat"] = (
                "DEGRADE" if tirage < age / 150 else "MOYEN" if tirage < age / 60 else "BON"
            )

        def gdf(lignes: list[dict]) -> gpd.GeoDataFrame:
            return gpd.GeoDataFrame(pd.DataFrame(lignes), geometry="geometry", crs=SRID_LAMBERT93)

        return Reseau(
            gdf(self.noeuds),
            gdf(self.canalisations),
            gdf(self.branchements),
            gdf(self.interventions),
        )


def _espaces(noeuds: list, distance_min: float, nombre_max: int) -> list:
    """Sélection gloutonne de nœuds distants d'au moins distance_min les uns des autres."""
    retenus: list = []
    for n in noeuds:
        if all(math.dist(n, r) >= distance_min for r in retenus):
            retenus.append(n)
        if len(retenus) == nombre_max:
            break
    return retenus


def _nom_cours_eau(cours_eau: gpd.GeoDataFrame, noeud: dict) -> str:
    """Nom du cours d'eau le plus proche (BD TOPO), ou mention générique."""
    point = Point(noeud["x"], noeud["y"])
    plus_proche = cours_eau.iloc[int(cours_eau.distance(point).argmin())]
    nom = plus_proche.get("cpx_toponyme_de_cours_d_eau")
    return nom if isinstance(nom, str) and nom else "Ruisseau non nommé"


def _chaines(graphe: nx.Graph, cles: set) -> list[list]:
    """Découpe le graphe en chaînes de nœuds reliant deux nœuds clés (degré différent de 2)."""
    vues: set = set()
    chaines: list[list] = []
    for depart in sorted(cles):
        for voisin in sorted(graphe.neighbors(depart)):
            if frozenset((depart, voisin)) in vues:
                continue
            chaine = [depart, voisin]
            vues.add(frozenset((depart, voisin)))
            while chaine[-1] not in cles:
                suivant = next(v for v in sorted(graphe.neighbors(chaine[-1])) if v != chaine[-2])
                vues.add(frozenset((chaine[-1], suivant)))
                chaine.append(suivant)
            chaines.append(chaine)
    # Boucle sans nœud clé (rond-point isolé) : chaîne fermée sur un nœud arbitraire.
    for a, b in sorted(graphe.edges):
        if frozenset((a, b)) not in vues:
            cles.add(a)
            return _chaines(graphe, cles)
    return chaines
