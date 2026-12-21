"""Point d'entrée en ligne de commande : « hydrosig <commande> » ou « python -m hydrosig »."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable

from hydrosig import __version__
from hydrosig.journal import configurer_journal

journal = logging.getLogger("hydrosig")


def _verifier_bdd(_: argparse.Namespace) -> None:
    from hydrosig.bdd import connexion, versions

    with connexion() as conn:
        v = versions(conn)
    journal.info("Base joignable : PostgreSQL %s, PostGIS %s", v["postgresql"], v["postgis"])


def _bdd_init(_: argparse.Namespace) -> None:
    from hydrosig.bdd import connexion, initialiser_modele

    with connexion() as conn:
        initialiser_modele(conn)
    journal.info("Modèle de données créé")


def _dictionnaire(_: argparse.Namespace) -> None:
    from hydrosig import dictionnaire
    from hydrosig.bdd import connexion

    with connexion() as conn:
        fichier = dictionnaire.ecrire(conn)
    journal.info("Dictionnaire écrit : %s", fichier)


def _export_raepa(_: argparse.Namespace) -> None:
    from hydrosig import raepa
    from hydrosig.bdd import connexion

    with connexion() as conn:
        ecarts = raepa.verifier_conformite(conn)
        if ecarts:
            raise RuntimeError("Export RAEPA non conforme :\n" + "\n".join(ecarts))
        comptages = raepa.exporter(conn)
    journal.info("Export RAEPA conforme : %d objets", sum(comptages.values()))


COMMANDES: dict[str, tuple[str, Callable[[argparse.Namespace], None]]] = {
    "verifier-bdd": ("vérifie la connexion à PostGIS", _verifier_bdd),
    "bdd-init": ("recrée les schémas et le modèle de données", _bdd_init),
    "dictionnaire": ("régénère le dictionnaire de données", _dictionnaire),
    "export-raepa": ("exporte le patrimoine au format RAEPA v1.1", _export_raepa),
}


def construire_analyseur() -> argparse.ArgumentParser:
    analyseur = argparse.ArgumentParser(
        prog="hydrosig",
        description="HydroSIG Open : chaîne de traitement des réseaux d'eau et d'assainissement.",
    )
    analyseur.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sous_commandes = analyseur.add_subparsers(dest="commande", required=True)
    for nom, (aide, fonction) in COMMANDES.items():
        sous_commandes.add_parser(nom, help=aide).set_defaults(fonction=fonction)
    return analyseur


def main(arguments: list[str] | None = None) -> int:
    args = construire_analyseur().parse_args(arguments)
    fichier = configurer_journal(args.commande)
    try:
        args.fonction(args)
    except Exception as erreur:
        # Message lisible pour l'utilisateur ; la trace complète reste dans le journal.
        journal.debug("Trace complète", exc_info=True)
        journal.error("%s", erreur)
        journal.error("Détails dans le journal : %s", fichier)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
