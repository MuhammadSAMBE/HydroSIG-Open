"""Point d'entrée en ligne de commande : « hydrosig <commande> » ou « python -m hydrosig »."""

from __future__ import annotations

import argparse
import logging
import os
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


def _telecharger(args: argparse.Namespace) -> None:
    from hydrosig.donnees.configuration import charger_configuration
    from hydrosig.donnees.telechargement import SourceIndisponible, telecharger_tout

    try:
        manifeste = telecharger_tout(charger_configuration())
    except (SourceIndisponible, OSError) as erreur:
        if not args.tolerant:
            raise
        # La chaîne reste reproductible : elle s'appuie sur l'extrait figé versionné.
        journal.warning("Téléchargement impossible (%s) : l'extrait figé sera utilisé", erreur)
        return
    journal.info("Téléchargement terminé : %d entrées au manifeste", len(manifeste))


def _figer_extrait(_: argparse.Namespace) -> None:
    from hydrosig.donnees.configuration import charger_configuration
    from hydrosig.donnees.sources import figer_extrait

    figer_extrait(charger_configuration())


def _generer(args: argparse.Namespace) -> None:
    from hydrosig.donnees.chaine import generer
    from hydrosig.donnees.configuration import charger_configuration

    bilan = generer(charger_configuration(), origine=args.source, charger=not args.sans_bdd)
    journal.info("Génération terminée : %s", bilan)


def _integrer(_: argparse.Namespace) -> None:
    from hydrosig.integration.chaine import integrer

    integrer()


def _controler(args: argparse.Namespace) -> None:
    from hydrosig.controles.chaine import controler

    controler(corriger=not args.sans_correction)


def _valoriser(args: argparse.Namespace) -> None:
    from hydrosig.valorisation.chaine import valoriser

    valoriser(avec_atlas=not args.sans_atlas)


def _projet_terrain(_: argparse.Namespace) -> None:
    from hydrosig.qfield.chaine import preparer_projet

    preparer_projet()


def _tracer(args: argparse.Namespace) -> None:
    from hydrosig.bdd import connexion
    from hydrosig.tracage import tracer_et_exporter

    with connexion() as conn:
        tracer_et_exporter(conn, args.code, args.sens)


def _importer_terrain(args: argparse.Namespace) -> None:
    from pathlib import Path

    from hydrosig.bdd import connexion
    from hydrosig.qfield.importation import importer_saisies

    with connexion() as conn:
        importer_saisies(conn, Path(args.fichier))


Commande = tuple[str, Callable[[argparse.Namespace], None], list[tuple[str, dict]]]

COMMANDES: dict[str, Commande] = {
    "verifier-bdd": ("vérifie la connexion à PostGIS", _verifier_bdd, []),
    "bdd-init": ("recrée les schémas et le modèle de données", _bdd_init, []),
    "dictionnaire": ("régénère le dictionnaire de données", _dictionnaire, []),
    "export-raepa": ("exporte le patrimoine au format RAEPA v1.1", _export_raepa, []),
    "telecharger": (
        "télécharge les données ouvertes du secteur dans 03_donnees/brut",
        _telecharger,
        [
            (
                "--tolerant",
                {"action": "store_true", "help": "ne pas échouer si une source est injoignable"},
            )
        ],
    ),
    "figer-extrait": ("copie le dernier téléchargement dans l'extrait figé", _figer_extrait, []),
    "generer": (
        "génère le réseau fictif, les livrables terrain et charge la base existante",
        _generer,
        [
            (
                "--source",
                {"choices": ["fige", "brut"], "default": "fige", "help": "données de référence"},
            ),
            ("--sans-bdd", {"action": "store_true", "help": "ne pas charger la base"}),
        ],
    ),
    "integrer": (
        "intègre les relevés, récolements DXF et plans scannés reçus du terrain",
        _integrer,
        [],
    ),
    "controler": (
        "contrôle la base, corrige les défauts sûrs et produit le rapport qualité",
        _controler,
        [
            (
                "--sans-correction",
                {"action": "store_true", "help": "signaler sans corriger automatiquement"},
            )
        ],
    ),
    "valoriser": (
        "produit atlas, fiches, profils en long, DXF, carte web et tableau de bord",
        _valoriser,
        [("--sans-atlas", {"action": "store_true", "help": "ne pas lancer QGIS pour l'atlas"})],
    ),
    "projet-terrain": (
        "prépare le projet QField (formulaires de visite et de vérification)",
        _projet_terrain,
        [],
    ),
    "tracer": (
        "trace l'amont ou l'aval d'un nœud ou d'une canalisation (assainissement, pluvial)",
        _tracer,
        [
            ("code", {"help": "code du nœud ou de la canalisation, par exemple EU-PR-0008"}),
            (
                "--sens",
                {"choices": ["amont", "aval"], "default": "aval", "help": "sens du parcours"},
            ),
        ],
    ),
    "importer-terrain": (
        "intègre en base les saisies QField rapportées du terrain",
        _importer_terrain,
        [("fichier", {"help": "saisies.gpkg rapporté de la tablette"})],
    ),
}


def construire_analyseur() -> argparse.ArgumentParser:
    analyseur = argparse.ArgumentParser(
        prog="hydrosig",
        description="HydroSIG Open : chaîne de traitement des réseaux d'eau et d'assainissement.",
    )
    analyseur.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sous_commandes = analyseur.add_subparsers(dest="commande", required=True)
    for nom, (aide, fonction, options) in COMMANDES.items():
        sous_commande = sous_commandes.add_parser(nom, help=aide)
        for drapeau, parametres in options:
            sous_commande.add_argument(drapeau, **parametres)
        sous_commande.set_defaults(fonction=fonction)
    return analyseur


def main(arguments: list[str] | None = None) -> int:
    args = construire_analyseur().parse_args(arguments)
    fichier = configurer_journal(args.commande)
    # Transmis par libpq à PostgreSQL : le journal d'audit sait quelle commande a écrit.
    os.environ["PGAPPNAME"] = f"hydrosig {args.commande}"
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
