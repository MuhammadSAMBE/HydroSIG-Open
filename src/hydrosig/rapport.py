"""Rendu des rapports HTML (Jinja2), avec une feuille de style commune."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape

from hydrosig import __version__

_environnement = Environment(
    loader=PackageLoader("hydrosig", "modeles"),
    autoescape=select_autoescape(["html", "j2"]),
    # Une variable oubliée doit faire échouer le rendu, pas laisser un trou dans le rapport.
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def _nombre_fr(valeur, decimales: int = 0) -> str:
    """Nombre à la française : espace des milliers, virgule décimale."""
    if valeur is None:
        return "-"
    return f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")


def _date_fr(valeur) -> str:
    """Date ISO (texte ou date) au format JJ/MM/AAAA."""
    if not valeur:
        return "?"
    if isinstance(valeur, str):
        valeur = date.fromisoformat(valeur[:10])
    return valeur.strftime("%d/%m/%Y")


def _pourcent(valeur, decimales: int = 1) -> str:
    """Proportion (0 à 1) en pourcentage à la française."""
    return "-" if valeur is None else _nombre_fr(valeur * 100, decimales) + " %"


_environnement.filters["fr"] = _nombre_fr
_environnement.filters["pct"] = _pourcent
_environnement.filters["date_fr"] = _date_fr


def rendre(modele: str, sortie: Path, **contexte) -> Path:
    """Rend un modèle de src/hydrosig/modeles vers un fichier HTML."""
    sortie.parent.mkdir(parents=True, exist_ok=True)
    html = _environnement.get_template(modele).render(
        version=__version__,
        date_edition=datetime.now().strftime("%d/%m/%Y %H:%M"),
        **contexte,
    )
    sortie.write_text(html, encoding="utf-8")
    return sortie
