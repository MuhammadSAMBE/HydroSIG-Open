"""Dérivation de la « base existante » à partir du réseau de vérité, et injection d'erreurs.

La base existante représente le patrimoine tel que la collectivité le connaît avant
la mission : récolements récents en classe A dans la zone d'activités, plans anciens
numérisés en classe B ou C dans le bourg. On y injecte ensuite des erreurs connues,
listées dans un manifeste : c'est la vérité qui sert à mesurer l'efficacité des contrôles.
"""

from __future__ import annotations

import logging
import math
from dataclasses import asdict, dataclass
from datetime import date
from itertools import pairwise

import networkx as nx
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point

from hydrosig.donnees.generateur import MATERIAU_DIAMETRES, Reseau

journal = logging.getLogger(__name__)

GRAVITAIRES = ("EU", "UNI", "EP")

# Nombre d'erreurs injectées par type.
ERREURS_PREVUES = {
    "CONTRE_PENTE": 15,
    "SENS_INVERSE": 6,
    "NOEUD_ORPHELIN": 10,
    "DOUBLON_NOEUD": 8,
    "DOUBLON_CANALISATION": 8,
    "CANALISATION_NON_CONNECTEE": 10,
    "ACCROCHAGE": 10,
    "ATTRIBUT_MANQUANT": 30,
    "DIAMETRE_INCOHERENT": 8,
    "DIAMETRE_DECROISSANT": 8,
    "DECALAGE_XY": 10,
    "Z_TN_ABERRANT": 8,
    "AUTO_INTERSECTION": 4,
}


@dataclass
class Erreur:
    """Erreur injectée, telle qu'elle figure dans le manifeste."""

    id_erreur: str
    type_erreur: str
    table: str
    code_objet: str
    code_lie: str | None
    description: str
    x: float
    y: float


@dataclass
class ResultatDegradation:
    base: Reseau
    erreurs: pd.DataFrame
    retenus_recolement: dict[str, dict]
    regards_leves: list[str]


class Degradeur:
    """Construit la base existante et y injecte des erreurs documentées."""

    def __init__(self, verite: Reseau, graine: int) -> None:
        self.verite = verite
        self.base = verite.copie()
        self.rng = np.random.default_rng(graine + 1)
        self.erreurs: list[Erreur] = []
        self.touches: set[str] = set()

    # ------------------------------------------------------------- précision

    def _qualifier(self) -> None:
        """Source, incertitude et dates selon l'origine supposée des données."""
        for table in (self.base.noeuds, self.base.canalisations, self.base.branchements):
            za = (table["zone"] == "ZA").to_numpy()
            n = len(table)
            # Plans anciens du bourg : classe B en général, classe C pour 15 % des objets.
            incert_bourg = np.where(
                self.rng.random(n) < 0.15,
                self.rng.uniform(2.0, 3.0, n),
                self.rng.uniform(0.6, 1.4, n),
            )
            table["incertitude_xy_m"] = np.round(
                np.where(za, self.rng.uniform(0.05, 0.30, n), incert_bourg), 2
            )
            table["incertitude_z_m"] = np.round(
                np.where(za, self.rng.uniform(0.03, 0.10, n), self.rng.uniform(0.3, 0.6, n)), 2
            )
            table["source"] = np.where(za, "RECOLEMENT", "NUMERISATION")
            if "annee_pose" in table:
                table["qualite_annee"] = np.where(za, "RECOLEMENT", "DEDUITE")

    def _bruiter_positions(self) -> None:
        """Déplace les nœuds selon leur incertitude, puis recale canalisations et branchements."""
        noeuds = self.base.noeuds
        sigma = noeuds["incertitude_xy_m"].to_numpy() / 3.5  # 99,8 % des écarts sous l'incertitude
        rayon = sigma * np.sqrt(-2 * np.log(1 - self.rng.random(len(noeuds))))
        angle = self.rng.uniform(0, 2 * math.pi, len(noeuds))
        dx, dy = rayon * np.cos(angle), rayon * np.sin(angle)
        noeuds["geometry"] = [
            Point(p.x + a, p.y + b) for p, a, b in zip(noeuds.geometry, dx, dy, strict=True)
        ]
        noeuds["z_tn"] = np.round(
            noeuds["z_tn"] + self.rng.normal(0, noeuds["incertitude_z_m"].to_numpy() / 3.5), 3
        )
        self._recaler_canalisations()
        self._recaler_branchements()

    def _recaler_canalisations(self) -> None:
        """Les extrémités suivent leurs nœuds, les sommets intermédiaires sont interpolés."""
        position = dict(zip(self.base.noeuds["code"], self.base.noeuds.geometry, strict=True))
        nouvelles = []
        for c in self.base.canalisations.itertuples():
            coords = list(c.geometry.coords)
            if c.code_amont not in position or c.code_aval not in position:
                nouvelles.append(c.geometry)
                continue
            a, b = position[c.code_amont], position[c.code_aval]
            da = (a.x - coords[0][0], a.y - coords[0][1])
            db = (b.x - coords[-1][0], b.y - coords[-1][1])
            longueurs = np.concatenate(
                [[0], np.cumsum([math.dist(p, q) for p, q in pairwise(coords)])]
            )
            t = longueurs / longueurs[-1]
            nouvelles.append(
                LineString(
                    [
                        (x + (1 - f) * da[0] + f * db[0], y + (1 - f) * da[1] + f * db[1])
                        for (x, y), f in zip(coords, t, strict=True)
                    ]
                )
            )
        self.base.canalisations["geometry"] = nouvelles

    def _recaler_branchements(self) -> None:
        """Le piquage reste sur sa conduite, la boîte et le compteur bougent selon l'incertitude."""
        conduites = dict(
            zip(self.base.canalisations["code"], self.base.canalisations.geometry, strict=True)
        )
        compteurs = (
            self.base.noeuds["code_branchement"].notna()
            if "code_branchement" in self.base.noeuds
            else None
        )
        position_compteur = {}
        nouvelles = []
        for b in self.base.branchements.itertuples():
            conduite = conduites[b.code_canalisation]
            piquage = conduite.interpolate(conduite.project(Point(b.geometry.coords[0])))
            sigma = b.incertitude_xy_m / 3.5
            boite = Point(
                b.geometry.coords[-1][0] + self.rng.normal(0, sigma),
                b.geometry.coords[-1][1] + self.rng.normal(0, sigma),
            )
            nouvelles.append(LineString([piquage, boite]))
            position_compteur[b.code] = boite
        self.base.branchements["geometry"] = nouvelles
        if compteurs is not None:
            noeuds = self.base.noeuds
            noeuds.loc[compteurs, "geometry"] = [
                position_compteur[c] for c in noeuds.loc[compteurs, "code_branchement"]
            ]

    # ------------------------------------------------- objets retenus pour le DXF

    def _retirer_travaux_neufs(self) -> dict[str, dict]:
        """Retire de la base une antenne EU et une antenne EP récentes, livrées ensuite en DXF."""
        retenus: dict[str, dict] = {}
        canal = self.base.canalisations
        for reseau in ("EU", "EP"):
            graphe = nx.DiGraph()
            for c in canal[
                (canal["type_reseau"] == reseau) & (canal["mode_circulation"] == "GRAVITAIRE")
            ].itertuples():
                graphe.add_edge(c.code_amont, c.code_aval, code=c.code, zone=c.zone)
            candidats = []
            for n in sorted(graphe.nodes):
                amont = nx.ancestors(graphe, n)
                aretes = [graphe.edges[e] for e in graphe.subgraph(amont | {n}).edges]
                if 3 <= len(aretes) <= 6 and all(a["zone"] == "ZA" for a in aretes):
                    candidats.append((n, amont, [a["code"] for a in aretes]))
            if not candidats:
                continue
            noeud_aval, amont, codes_canal = candidats[int(self.rng.integers(len(candidats)))]
            # Le nœud aval existe déjà : l'antenne neuve s'y raccorde.
            retenus[reseau] = {
                "noeuds": sorted(amont),
                "canalisations": sorted(codes_canal),
                "raccordement": noeud_aval,
            }
            self.touches.update(amont, codes_canal, [noeud_aval])
        for r in retenus.values():
            branchements = self.base.branchements
            r["branchements"] = sorted(
                branchements.loc[branchements["code_canalisation"].isin(r["canalisations"]), "code"]
            )
            self.base.canalisations = canal = canal[~canal["code"].isin(r["canalisations"])]
            self.base.noeuds = self.base.noeuds[~self.base.noeuds["code"].isin(r["noeuds"])]
            self.base.branchements = branchements[~branchements["code"].isin(r["branchements"])]
        return retenus

    # ------------------------------------------------------------ erreurs

    def _noter(
        self, type_erreur: str, table: str, code: str, description: str, point, code_lie=None
    ) -> None:
        numero = len(self.erreurs) + 1
        self.erreurs.append(
            Erreur(
                f"ERR-{numero:03d}",
                type_erreur,
                table,
                code,
                code_lie,
                description,
                round(point.x, 3),
                round(point.y, 3),
            )
        )
        self.touches.add(code)
        if code_lie:
            self.touches.add(code_lie)

    @staticmethod
    def _maj(table: pd.DataFrame, code: str, **valeurs) -> None:
        """Modifie un objet repéré par son code, ligne à ligne pour préserver les géométries."""
        index = table.index[table["code"] == code][0]
        for champ, valeur in valeurs.items():
            table.at[index, champ] = valeur

    def _tirer(self, table: pd.DataFrame, nombre: int, masque=None) -> pd.DataFrame:
        """Tire des objets non encore touchés par une autre erreur."""
        disponibles = table[~table["code"].isin(self.touches)]
        if masque is not None:
            disponibles = disponibles[masque.loc[disponibles.index]]
        if len(disponibles) < nombre:
            raise RuntimeError(f"Pas assez d'objets disponibles pour injecter {nombre} erreurs")
        return disponibles.iloc[np.sort(self.rng.choice(len(disponibles), nombre, replace=False))]

    def _gravitaires(self) -> pd.Series:
        c = self.base.canalisations
        return c["type_reseau"].isin(GRAVITAIRES) & (c["mode_circulation"] == "GRAVITAIRE")

    def _regards(self, leves: list[str] | None = None) -> pd.Series:
        n = self.base.noeuds
        masque = n["nature"] == "REGARD"
        if leves is not None:
            masque &= n["code"].isin(leves)
        return masque

    def injecter(self, regards_leves: list[str]) -> None:
        """Injecte toutes les erreurs prévues ; chaque objet ne porte qu'une erreur."""
        c, n = self.base.canalisations, self.base.noeuds
        p = ERREURS_PREVUES

        # Les canalisations d'un nœud déjà déplacé ne reçoivent pas d'autre erreur,
        # sinon une même anomalie relèverait de deux causes.
        for _, ligne in self._tirer(n, p["DECALAGE_XY"], self._regards(regards_leves)).iterrows():
            angle = self.rng.uniform(0, 2 * math.pi)
            distance = self.rng.uniform(2.5, 6.0)
            nouveau = Point(
                ligne.geometry.x + distance * math.cos(angle),
                ligne.geometry.y + distance * math.sin(angle),
            )
            self._maj(n, ligne["code"], geometry=nouveau)
            self._noter(
                "DECALAGE_XY", "noeud", ligne["code"], f"Regard décalé de {distance:.1f} m", nouveau
            )
            self.touches.update(
                c.loc[
                    (c["code_amont"] == ligne["code"]) | (c["code_aval"] == ligne["code"]), "code"
                ]
            )
        self._recaler_canalisations()
        c = self.base.canalisations

        for _, ligne in self._tirer(n, p["Z_TN_ABERRANT"], self._regards()).iterrows():
            ecart = self.rng.uniform(1.0, 2.5)
            self._maj(n, ligne["code"], z_tn=round(ligne["z_tn"] + ecart, 3))
            self._noter(
                "Z_TN_ABERRANT",
                "noeud",
                ligne["code"],
                f"Altitude tampon surestimée de {ecart:.2f} m",
                ligne.geometry,
            )

        for _, ligne in self._tirer(c, p["CONTRE_PENTE"], self._gravitaires()).iterrows():
            hausse = self.rng.uniform(0.05, 0.30)
            self._maj(c, ligne["code"], fe_aval=round(ligne["fe_amont"] + hausse, 3))
            self._noter(
                "CONTRE_PENTE",
                "canalisation",
                ligne["code"],
                f"Fil d'eau aval relevé de {hausse:.2f} m au-dessus de l'amont",
                ligne.geometry.centroid,
            )

        for _, ligne in self._tirer(c, p["SENS_INVERSE"], self._gravitaires()).iterrows():
            self._maj(
                c,
                ligne["code"],
                code_amont=ligne["code_aval"],
                code_aval=ligne["code_amont"],
                fe_amont=ligne["fe_aval"],
                fe_aval=ligne["fe_amont"],
                geometry=LineString(list(ligne.geometry.coords)[::-1]),
            )
            self._noter(
                "SENS_INVERSE",
                "canalisation",
                ligne["code"],
                "Tronçon numérisé dans le sens inverse de l'écoulement",
                ligne.geometry.centroid,
            )

        nouveaux_noeuds = []
        for k, (_, ligne) in enumerate(
            self._tirer(c, p["NOEUD_ORPHELIN"], self._gravitaires()).iterrows(), start=1
        ):
            milieu = ligne.geometry.interpolate(0.5, normalized=True)
            ecart = self.rng.uniform(3, 8) * self.rng.choice([-1, 1])
            orphelin = Point(milieu.x + ecart, milieu.y - ecart / 2)
            code = f"{ligne['type_reseau']}-R-9{k:03d}"
            nouveaux_noeuds.append(
                {
                    "code": code,
                    "nature": "REGARD",
                    "type_reseau": ligne["type_reseau"],
                    "type_regard": "VISITE",
                    "forme": "CIRCULAIRE",
                    "dimension_mm": 1000,
                    "z_tn": ligne["fe_amont"] + 1.6,
                    "z_radier": ligne["fe_amont"],
                    "zone": ligne["zone"],
                    "incertitude_xy_m": 1.0,
                    "incertitude_z_m": 0.5,
                    "source": "NUMERISATION",
                    "geometry": orphelin,
                }
            )
            self._noter(
                "NOEUD_ORPHELIN",
                "noeud",
                code,
                "Regard isolé, relié à aucune canalisation",
                orphelin,
                ligne["code"],
            )

        for k, (_, ligne) in enumerate(
            self._tirer(n, p["DOUBLON_NOEUD"], self._regards()).iterrows(), start=1
        ):
            double = ligne.to_dict()
            code = f"{ligne['type_reseau']}-R-8{k:03d}"
            double.update(
                code=code,
                geometry=Point(
                    ligne.geometry.x + self.rng.normal(0, 0.02),
                    ligne.geometry.y + self.rng.normal(0, 0.02),
                ),
            )
            nouveaux_noeuds.append(double)
            self._noter(
                "DOUBLON_NOEUD",
                "noeud",
                code,
                f"Doublon du regard {ligne['code']}",
                ligne.geometry,
                ligne["code"],
            )
        self.base.noeuds = n = pd.concat(
            [n, pd.DataFrame(nouveaux_noeuds)], ignore_index=True
        ).set_geometry("geometry")

        nouvelles_canal = []
        for k, (_, ligne) in enumerate(
            self._tirer(c, p["DOUBLON_CANALISATION"]).iterrows(), start=1
        ):
            double = ligne.to_dict()
            code = f"{ligne['type_reseau']}-C-8{k:03d}"
            double["code"] = code
            nouvelles_canal.append(double)
            self._noter(
                "DOUBLON_CANALISATION",
                "canalisation",
                code,
                f"Doublon de la canalisation {ligne['code']}",
                ligne.geometry.centroid,
                ligne["code"],
            )

        for _, ligne in self._tirer(
            c, p["CANALISATION_NON_CONNECTEE"], self._gravitaires()
        ).iterrows():
            coords = list(ligne.geometry.coords)
            (x0, y0), (x1, y1) = coords[-2], coords[-1]
            longueur = math.dist((x0, y0), (x1, y1))
            recul = self.rng.uniform(1.0, 4.0)
            coords[-1] = (x1 - (x1 - x0) / longueur * recul, y1 - (y1 - y0) / longueur * recul)
            self._maj(c, ligne["code"], geometry=LineString(coords), code_aval=None)
            self._noter(
                "CANALISATION_NON_CONNECTEE",
                "canalisation",
                ligne["code"],
                f"Extrémité aval à {recul:.1f} m du regard, sans nœud aval",
                Point(coords[-1]),
            )

        for _, ligne in self._tirer(c, p["ACCROCHAGE"], self._gravitaires()).iterrows():
            coords = list(ligne.geometry.coords)
            ecart = self.rng.uniform(0.02, 0.08)
            angle = self.rng.uniform(0, 2 * math.pi)
            coords[0] = (
                coords[0][0] + ecart * math.cos(angle),
                coords[0][1] + ecart * math.sin(angle),
            )
            self._maj(c, ligne["code"], geometry=LineString(coords))
            self._noter(
                "ACCROCHAGE",
                "canalisation",
                ligne["code"],
                f"Extrémité amont à {ecart * 100:.0f} cm de son regard",
                Point(coords[0]),
            )

        manquants = [("materiau", "INC", 10), ("diametre_mm", None, 10), ("annee_pose", None, 5)]
        for champ, valeur, nombre in manquants:
            for _, ligne in self._tirer(c, nombre).iterrows():
                self._maj(c, ligne["code"], **{champ: valeur})
                self._noter(
                    "ATTRIBUT_MANQUANT",
                    "canalisation",
                    ligne["code"],
                    f"Champ {champ} non renseigné",
                    ligne.geometry.centroid,
                )
        for _, ligne in self._tirer(n, 5, self._regards()).iterrows():
            self._maj(n, ligne["code"], z_radier=None)
            self._noter(
                "ATTRIBUT_MANQUANT",
                "noeud",
                ligne["code"],
                "Champ z_radier non renseigné",
                ligne.geometry,
            )

        incoherents = [
            ("PVC", 1000),
            ("GRES", 600),
            ("BET", 160),
            ("FD", 500),
            ("AC", 1000),
            ("PP", 1200),
            ("BA", 200),
            ("PVC", 800),
        ]
        for (_, ligne), (materiau, dn) in zip(
            self._tirer(c, len(incoherents), self._gravitaires()).iterrows(),
            incoherents,
            strict=True,
        ):
            self._maj(c, ligne["code"], materiau=materiau, diametre_mm=dn)
            self._noter(
                "DIAMETRE_INCOHERENT",
                "canalisation",
                ligne["code"],
                f"{materiau} en DN {dn} : couple hors catalogue",
                ligne.geometry.centroid,
            )

        self._diametres_decroissants(c, p["DIAMETRE_DECROISSANT"])

        aep = c["type_reseau"].eq("AEP") & c.geometry.length.gt(60)
        for _, ligne in self._tirer(c, p["AUTO_INTERSECTION"], aep).iterrows():
            geom = ligne.geometry
            a, b = geom.interpolate(0.45, normalized=True), geom.interpolate(0.55, normalized=True)
            # Boucle en nœud papillon au milieu du tronçon : la ligne se recoupe elle-même.
            boucle = [(b.x, b.y + 4), (a.x, a.y + 4)]
            debut = [pt for pt in geom.coords if geom.project(Point(pt)) < geom.project(a)]
            fin = [pt for pt in geom.coords if geom.project(Point(pt)) > geom.project(b)]
            nouvelle = LineString(
                [
                    *debut,
                    (a.x, a.y),
                    (b.x, b.y),
                    *boucle,
                    (a.x, a.y - 0.01),
                    (b.x, b.y - 0.01),
                    *fin,
                ]
            )
            self._maj(c, ligne["code"], geometry=nouvelle)
            self._noter(
                "AUTO_INTERSECTION",
                "canalisation",
                ligne["code"],
                "Tracé qui se recoupe (boucle de saisie)",
                a,
            )

        self.base.canalisations = pd.concat(
            [c, pd.DataFrame(nouvelles_canal)], ignore_index=True
        ).set_geometry("geometry")

    def _diametres_decroissants(self, c: pd.DataFrame, nombre: int) -> None:
        """Diamètre réduit sur un tronçon alors que l'amont, du même réseau, est plus gros."""
        gravitaires = c[self._gravitaires()]
        amont_max = gravitaires.groupby(["code_aval", "type_reseau"])["diametre_mm"].max()
        candidats = []
        for i, ligne in gravitaires.iterrows():
            dn_amont = amont_max.get((ligne["code_amont"], ligne["type_reseau"]))
            if dn_amont is None or pd.isna(dn_amont) or ligne["code"] in self.touches:
                continue
            plus_petits = [
                d
                for d in MATERIAU_DIAMETRES.get(ligne["materiau"], [])
                if d < dn_amont and d < ligne["diametre_mm"]
            ]
            if plus_petits and dn_amont >= 250:
                candidats.append((i, plus_petits[-1], dn_amont))
        if len(candidats) < nombre:
            raise RuntimeError("Pas assez de tronçons pour injecter des diamètres décroissants")
        for k in np.sort(self.rng.choice(len(candidats), nombre, replace=False)):
            i, dn, dn_amont = candidats[k]
            code = c.at[i, "code"]
            c.at[i, "diametre_mm"] = dn
            self._noter(
                "DIAMETRE_DECROISSANT",
                "canalisation",
                code,
                f"DN {dn} en aval d'un DN {int(dn_amont)}",
                c.at[i, "geometry"].centroid,
            )

    # ------------------------------------------------------------- campagne

    def choisir_regards_leves(self) -> list[str]:
        """Levé du bourg : regards et ouvrages d'assainissement, sauf 8 % inaccessibles."""
        n = self.base.noeuds
        cible = n[(n["zone"] == "BOURG") & (n["type_reseau"] != "AEP")]
        accessibles = self.rng.random(len(cible)) > 0.08
        return sorted(cible.loc[accessibles, "code"])

    def executer(self) -> ResultatDegradation:
        self._qualifier()
        self._bruiter_positions()
        retenus = self._retirer_travaux_neufs()
        leves = self.choisir_regards_leves()
        self.injecter(leves)
        for table in (self.base.noeuds, self.base.canalisations, self.base.branchements):
            table["date_leve"] = [
                date(int(a) + 1, 6, 1) if pd.notna(a) and s == "RECOLEMENT" else None
                for a, s in zip(
                    table.get("annee_pose", pd.Series([None] * len(table))),
                    table["source"],
                    strict=True,
                )
            ]
        erreurs = pd.DataFrame([asdict(e) for e in self.erreurs])
        journal.info("Base existante : %d erreurs injectées", len(erreurs))
        return ResultatDegradation(self.base, erreurs, retenus, leves)
