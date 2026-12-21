"""Intégration des plans de récolement DXF : regards, canalisations et branchements neufs.

Le DXF suit la charte de livraison du projet : un calque par réseau et par type d'objet
(EU_REGARD, EU_CANALISATION, EU_BRANCHEMENT, EU_TEXTE), des regards en blocs REGARD
avec attributs NUMERO, TYPE, ZTN, ZRADIER, et les attributs métier des polylignes en
données étendues (XDATA, application HYDROSIG). Le cartouche est porté par les
propriétés du dessin (entreprise, date de réception, systèmes de coordonnées).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import ezdxf
import psycopg
from ezdxf.document import Drawing
from shapely import wkb
from shapely.geometry import LineString, Point

from hydrosig.integration.lots import clore_lot, ouvrir_lot

journal = logging.getLogger(__name__)

APPLICATION = "HYDROSIG"
CHAMPS_CANALISATION = (
    "code",
    "materiau",
    "diametre_mm",
    "fe_amont",
    "fe_aval",
    "code_amont",
    "code_aval",
    "annee_pose",
)
CHAMPS_BRANCHEMENT = ("code", "materiau", "diametre_mm", "id_parcelle", "annee_pose")


@dataclass
class ObjetDxf:
    """Entité lue dans le DXF, avec le résultat de son intégration."""

    calque: str
    type_entite: str
    attributs: dict
    geom: Point | LineString
    statut: str = "LU"
    motif: str | None = None
    code_objet: str | None = None

    @property
    def reseau(self) -> str:
        return self.calque.split("_")[0]

    @property
    def nature(self) -> str:
        return self.calque.split("_", 1)[1] if "_" in self.calque else ""


@dataclass
class BilanRecolement:
    fichier: str
    ignore: bool = False
    cartouche: dict = field(default_factory=dict)
    comptes: dict[str, dict[str, int]] = field(default_factory=dict)
    remarques: list[str] = field(default_factory=list)


def _cartouche(doc: Drawing) -> dict:
    variables = doc.header.custom_vars
    return {
        cle: variables.get(cle)
        for cle in ("ENTREPRISE", "DATE_RECEPTION", "SYSTEME_XY", "SYSTEME_Z", "CLASSE_PRECISION")
    }


def _xdata(entite, champs: tuple[str, ...]) -> dict:
    """Données étendues HYDROSIG, dans l'ordre de la charte."""
    if not entite.has_xdata(APPLICATION):
        return {}
    valeurs = [tag.value for tag in entite.get_xdata(APPLICATION)]
    return dict(zip(champs, valeurs, strict=False))


def _point(entite) -> Point:
    """Point d'insertion d'un bloc ou d'un texte, en 2D."""
    return Point(entite.dxf.insert.x, entite.dxf.insert.y)


def lire_dxf(chemin: Path) -> tuple[dict, list[ObjetDxf]]:
    """Lit le cartouche et les entités utiles du modèle."""
    try:
        doc = ezdxf.readfile(chemin)
    except (OSError, ezdxf.DXFStructureError) as erreur:
        raise ValueError(f"{chemin.name} : DXF illisible ({erreur})") from erreur
    objets = []
    for e in doc.modelspace():
        calque = e.dxf.layer
        if e.dxftype() == "INSERT" and e.dxf.name == "REGARD":
            attributs = {a.dxf.tag: a.dxf.text for a in e.attribs}
            objets.append(ObjetDxf(calque, "INSERT", attributs, _point(e)))
        elif e.dxftype() == "LWPOLYLINE":
            champs = CHAMPS_BRANCHEMENT if calque.endswith("BRANCHEMENT") else CHAMPS_CANALISATION
            geom = LineString(list(e.get_points("xy")))
            objets.append(ObjetDxf(calque, "LWPOLYLINE", _xdata(e, champs), geom))
        elif e.dxftype() == "TEXT":
            objets.append(ObjetDxf(calque, "TEXT", {"texte": e.dxf.text}, _point(e)))
    return _cartouche(doc), objets


def _codes_existants(cur: psycopg.Cursor, table: str) -> dict[str, tuple[int, Point, float]]:
    """Code -> (identifiant, géométrie, incertitude XY en mètres)."""
    cur.execute(
        f"SELECT code, id_{table}, ST_AsBinary(geom), coalesce(incertitude_xy_m, 0)::float "
        f"FROM reseau.{table}"
    )
    return {code: (ident, wkb.loads(bytes(g)), inc) for code, ident, g, inc in cur.fetchall()}


def _m(valeur: float) -> str:
    """Distance en mètres, à la française."""
    return f"{valeur:.2f}".replace(".", ",") + " m"


def _valeurs_ref(cur: psycopg.Cursor, table: str, colonne: str = "code") -> set:
    cur.execute(f"SELECT {colonne} FROM ref.{table}")
    return {ligne[0] for ligne in cur.fetchall()}


def _nombre(texte) -> float | None:
    try:
        return float(str(texte).replace(",", "."))
    except (TypeError, ValueError):
        return None


class IntegrateurRecolement:
    """Intègre un fichier DXF ; chaque entité reçoit un statut et, le cas échéant, un motif."""

    def __init__(self, cur: psycopg.Cursor, parametres: dict) -> None:
        self.cur = cur
        self.p = parametres
        self.materiaux = _valeurs_ref(cur, "materiau")
        self.diametres = _valeurs_ref(cur, "diametre", "valeur_mm")
        self.types_regard = _valeurs_ref(cur, "type_regard")
        self.crees: set[str] = set()

    def integrer(self, chemin: Path) -> BilanRecolement:
        bilan = BilanRecolement(chemin.name)
        id_lot = ouvrir_lot(self.cur, "DXF", chemin)
        if id_lot is None:
            bilan.ignore = True
            return bilan
        cartouche, objets = lire_dxf(chemin)
        bilan.cartouche = cartouche
        refus = self._verifier_cartouche(cartouche)
        if refus:
            journal.error("%s refusé : %s", chemin.name, refus)
            bilan.remarques.append(refus)
            for o in objets:
                o.statut, o.motif = "REJETE", refus
        else:
            self.date_reception = date.fromisoformat(cartouche["DATE_RECEPTION"])
            self._integrer_objets(objets)
        self._archiver(id_lot, objets)
        metier = [o for o in objets if o.type_entite != "TEXT"]
        clore_lot(
            self.cur,
            id_lot,
            len(metier),
            sum(o.statut == "INTEGRE" for o in metier),
            sum(o.statut == "REJETE" for o in metier),
        )
        for o in metier:
            bilan.comptes.setdefault(o.nature, {}).setdefault(o.statut, 0)
            bilan.comptes[o.nature][o.statut] += 1
        bilan.remarques += [f"{o.code_objet or o.calque} : {o.motif}" for o in metier if o.motif]
        journal.info("%s : %s", chemin.name, bilan.comptes)
        return bilan

    def _verifier_cartouche(self, cartouche: dict) -> str | None:
        attendu = self.p["systeme_attendu"]
        if not cartouche.get("SYSTEME_XY") or attendu not in cartouche["SYSTEME_XY"]:
            return f"système de coordonnées « {cartouche.get('SYSTEME_XY')} », attendu {attendu}"
        if not cartouche.get("DATE_RECEPTION"):
            return "date de réception absente du cartouche"
        try:
            date.fromisoformat(cartouche["DATE_RECEPTION"])
        except ValueError:
            return f"date de réception illisible : {cartouche['DATE_RECEPTION']}"
        return None

    def _integrer_objets(self, objets: list[ObjetDxf]) -> None:
        regards = [o for o in objets if o.nature == "REGARD"]
        canalisations = [o for o in objets if o.nature == "CANALISATION"]
        branchements = [o for o in objets if o.nature == "BRANCHEMENT"]
        # L'année de pose d'un regard neuf est celle de la plus ancienne conduite qui le touche.
        annees: dict[str, int] = {}
        for c in canalisations:
            for cle in ("code_amont", "code_aval"):
                code, annee = c.attributs.get(cle), c.attributs.get("annee_pose")
                if code and annee:
                    annees[code] = min(annees.get(code, annee), annee)
        noeuds = _codes_existants(self.cur, "noeud")
        for o in regards:
            self._regard(o, noeuds, annees)
        noeuds = _codes_existants(self.cur, "noeud")
        existantes = _codes_existants(self.cur, "canalisation")
        for o in canalisations:
            self._canalisation(o, noeuds, existantes)
        for o in branchements:
            self._branchement(o)

    def _regard(self, o: ObjetDxf, noeuds: dict, annees: dict) -> None:
        code = (o.attributs.get("NUMERO") or "").strip()
        o.code_objet = code or None
        if not code:
            o.statut, o.motif = "REJETE", "bloc REGARD sans numéro"
            return
        if code in noeuds:
            ecart = o.geom.distance(noeuds[code][1])
            o.statut = "EXISTANT"
            if ecart > self.p["tolerance_raccordement_m"] + noeuds[code][2]:
                o.motif = (
                    f"regard existant à {_m(ecart)} de sa position en base, au-delà de son "
                    f"incertitude ({_m(noeuds[code][2])}) : à faire vérifier"
                )
            elif ecart > self.p["tolerance_raccordement_m"]:
                o.motif = f"regard existant à {_m(ecart)} de sa position en base (classe A)"
            return
        z_tn, z_radier = _nombre(o.attributs.get("ZTN")), _nombre(o.attributs.get("ZRADIER"))
        type_regard = o.attributs.get("TYPE") or "VISITE"
        if type_regard not in self.types_regard:
            o.statut, o.motif = "REJETE", f"type de regard inconnu : {type_regard}"
            return
        self.cur.execute(
            """
            INSERT INTO reseau.noeud (code, nature, type_reseau, z_tn, z_radier,
                incertitude_xy_m, incertitude_z_m, source, date_leve, annee_pose,
                qualite_annee, etat, geom)
            VALUES (%s, 'REGARD', %s, %s, %s, %s, %s, 'RECOLEMENT', %s, %s, 'RECOLEMENT', 'BON',
                    ST_GeomFromText(%s, 2154))
            RETURNING id_noeud
            """,
            (
                code,
                o.reseau,
                z_tn,
                z_radier,
                self.p["incertitude_xy_m"],
                self.p["incertitude_z_m"],
                self.date_reception,
                annees.get(code, self.date_reception.year),
                o.geom.wkt,
            ),
        )
        self.cur.execute(
            "INSERT INTO reseau.regard (id_noeud, type_regard, forme, dimension_mm) "
            "VALUES (%s, %s, 'CIRCULAIRE', 1000)",
            (self.cur.fetchone()[0], type_regard),
        )
        self.crees.add(code)
        o.statut = "INTEGRE"

    def _tolerance(self, code: str, noeud: tuple) -> float:
        """Un regard existant est connu à son incertitude près ; un regard du plan, exactement."""
        tol = self.p["tolerance_raccordement_m"]
        return tol if code in self.crees else tol + noeud[2]

    def _canalisation(self, o: ObjetDxf, noeuds: dict, existantes: dict) -> None:
        a = o.attributs
        o.code_objet = a.get("code")
        if not o.code_objet:
            o.statut, o.motif = "REJETE", "polyligne sans données étendues HYDROSIG"
            return
        if o.code_objet in existantes:
            o.statut, o.motif = "EXISTANT", "canalisation déjà présente en base"
            return
        if a.get("materiau") not in self.materiaux or a.get("diametre_mm") not in self.diametres:
            o.statut = "REJETE"
            o.motif = f"matériau ou diamètre inconnu : {a.get('materiau')} {a.get('diametre_mm')}"
            return
        amont, aval = noeuds.get(a.get("code_amont")), noeuds.get(a.get("code_aval"))
        if amont is None or aval is None:
            o.statut = "REJETE"
            o.motif = f"regard amont ou aval absent : {a.get('code_amont')}, {a.get('code_aval')}"
            return
        tol_amont = self._tolerance(a["code_amont"], amont)
        tol_aval = self._tolerance(a["code_aval"], aval)
        coords = list(o.geom.coords)
        remarques = []
        if Point(coords[0]).distance(aval[1]) <= tol_aval and (
            Point(coords[-1]).distance(amont[1]) <= tol_amont
        ):
            coords.reverse()
            remarques.append("polyligne dessinée de l'aval vers l'amont, retournée")
        d_amont = Point(coords[0]).distance(amont[1])
        d_aval = Point(coords[-1]).distance(aval[1])
        if d_amont > tol_amont or d_aval > tol_aval:
            o.statut = "REJETE"
            o.motif = (
                f"extrémités à {_m(d_amont)} et {_m(d_aval)} "
                f"des regards {a['code_amont']} et {a['code_aval']}"
            )
            return
        # Raccordement sur un regard existant : la position en base fait référence,
        # l'extrémité y est recollée pour garder un réseau connexe.
        for indice, code, noeud, d in (
            (0, a["code_amont"], amont, d_amont),
            (-1, a["code_aval"], aval, d_aval),
        ):
            if code not in self.crees and d > 0:
                coords[indice] = (noeud[1].x, noeud[1].y)
                if d >= 0.01:
                    remarques.append(f"extrémité recollée sur le regard existant {code} ({_m(d)})")
        o.motif = "; ".join(remarques) or None
        geom = LineString(coords)
        self.cur.execute(
            """
            INSERT INTO reseau.canalisation (code, type_reseau, fonction, mode_circulation,
                id_noeud_amont, id_noeud_aval, materiau, diametre_mm, fe_amont, fe_aval,
                annee_pose, qualite_annee, etat, incertitude_xy_m, incertitude_z_m, source,
                date_leve, geom)
            VALUES (%s, %s, 'COLLECTE', 'GRAVITAIRE', %s, %s, %s, %s, %s, %s, %s, 'RECOLEMENT',
                    'BON', %s, %s, 'RECOLEMENT', %s, ST_GeomFromText(%s, 2154))
            """,
            (
                o.code_objet,
                o.reseau,
                amont[0],
                aval[0],
                a["materiau"],
                a["diametre_mm"],
                a.get("fe_amont"),
                a.get("fe_aval"),
                a.get("annee_pose"),
                self.p["incertitude_xy_m"],
                self.p["incertitude_z_m"],
                self.date_reception,
                geom.wkt,
            ),
        )
        o.statut = "INTEGRE"

    def _branchement(self, o: ObjetDxf) -> None:
        a = o.attributs
        o.code_objet = a.get("code")
        if not o.code_objet:
            o.statut, o.motif = "REJETE", "polyligne sans données étendues HYDROSIG"
            return
        if a.get("materiau") not in self.materiaux or a.get("diametre_mm") not in self.diametres:
            o.statut = "REJETE"
            o.motif = f"matériau ou diamètre inconnu : {a.get('materiau')} {a.get('diametre_mm')}"
            return
        # Le branchement part de la conduite (piquage) vers la parcelle.
        self.cur.execute(
            """
            SELECT id_canalisation, ST_Distance(geom, ST_GeomFromText(%s, 2154)) AS d
            FROM reseau.canalisation WHERE type_reseau = %s
            ORDER BY geom <-> ST_GeomFromText(%s, 2154) LIMIT 1
            """,
            (Point(o.geom.coords[0]).wkt, o.reseau, Point(o.geom.coords[0]).wkt),
        )
        trouve = self.cur.fetchone()
        if trouve is None or trouve[1] > self.p["tolerance_piquage_m"]:
            o.statut = "REJETE"
            o.motif = "aucune canalisation au point de piquage"
            return
        self.cur.execute(
            """
            INSERT INTO reseau.branchement (code, type_reseau, id_canalisation, id_parcelle,
                materiau, diametre_mm, annee_pose, etat, incertitude_xy_m, source, geom)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'BON', %s, 'RECOLEMENT',
                    ST_GeomFromText(%s, 2154))
            ON CONFLICT (code) DO NOTHING
            """,
            (
                o.code_objet,
                o.reseau,
                trouve[0],
                a.get("id_parcelle"),
                a["materiau"],
                a["diametre_mm"],
                a.get("annee_pose"),
                self.p["incertitude_xy_m"],
                o.geom.wkt,
            ),
        )
        if self.cur.rowcount == 0:
            o.statut, o.motif = "EXISTANT", "branchement déjà présent en base"
        else:
            o.statut = "INTEGRE"

    def _archiver(self, id_lot: int, objets: list[ObjetDxf]) -> None:
        """Conserve chaque entité lue, telle que livrée, avec son statut."""
        self.cur.executemany(
            """
            INSERT INTO terrain.objet_recolement (id_lot, calque, type_entite, attributs,
                code_objet, statut, motif, geom)
            VALUES (%s, %s, %s, %s, %s, %s, %s, ST_GeomFromText(%s, 2154))
            """,
            [
                (
                    id_lot,
                    o.calque,
                    o.type_entite,
                    json.dumps(o.attributs, ensure_ascii=False),
                    o.code_objet,
                    o.statut,
                    o.motif,
                    o.geom.wkt,
                )
                for o in objets
            ],
        )


def integrer_recolements(
    conn: psycopg.Connection, fichiers: list[Path], parametres: dict
) -> list[BilanRecolement]:
    """Intègre chaque fichier DXF dans sa propre transaction."""
    bilans = []
    for chemin in sorted(fichiers):
        with conn.transaction(), conn.cursor() as cur:
            bilans.append(IntegrateurRecolement(cur, parametres).integrer(chemin))
    return bilans
