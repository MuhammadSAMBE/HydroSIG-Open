"""Point d'entrée en ligne de commande : « hydrosig <commande> » ou « python -m hydrosig »."""

from __future__ import annotations

import argparse
import logging
import sys

from hydrosig import __version__

journal = logging.getLogger("hydrosig")


def _verifier_bdd(_: argparse.Namespace) -> int:
    from hydrosig.bdd import connexion, versions

    try:
        with connexion() as conn:
            v = versions(conn)
    except Exception as erreur:  # message clair pour l'utilisateur
        print(f"Connexion impossible à la base : {erreur}", file=sys.stderr)
        print("Lancez « make bdd-demarrer » puis réessayez.", file=sys.stderr)
        return 1
    print(f"Base joignable : PostgreSQL {v['postgresql']}, PostGIS {v['postgis']}")
    return 0


def construire_analyseur() -> argparse.ArgumentParser:
    analyseur = argparse.ArgumentParser(
        prog="hydrosig",
        description="HydroSIG Open : chaîne de traitement des réseaux d'eau et d'assainissement.",
    )
    analyseur.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commandes = analyseur.add_subparsers(dest="commande", required=True)

    cmd = commandes.add_parser("verifier-bdd", help="vérifie la connexion à PostGIS")
    cmd.set_defaults(fonction=_verifier_bdd)
    return analyseur


def main(arguments: list[str] | None = None) -> int:
    args = construire_analyseur().parse_args(arguments)
    return args.fonction(args)


if __name__ == "__main__":
    sys.exit(main())
