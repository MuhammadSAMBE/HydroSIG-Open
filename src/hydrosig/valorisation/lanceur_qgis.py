"""Exécution des scripts PyQGIS par le Python de QGIS, installé ou en conteneur.

Ordre de recherche :
1. la variable HYDROSIG_QGIS_PYTHON (chemin d'un Python qui importe qgis.core) ;
2. QGIS pour macOS dans /Applications (paquet officiel, Python embarqué) ;
3. le python3 du système s'il importe qgis.core (paquets Debian, Ubuntu, Fedora) ;
4. repli : l'image Docker officielle qgis/qgis, déjà utilisée par la chaîne pour PostGIS.

Aucune installation n'est donc demandée : Docker suffit si QGIS n'est pas présent.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from hydrosig.config import RACINE

journal = logging.getLogger(__name__)

IMAGE_DOCKER = "qgis/qgis:3.44"
"""Version LTR de QGIS 3 : même API que les QGIS 3 installés sur les postes."""

DUREE_MAX_S = 1800


@dataclass
class InterpreteurQgis:
    """Commande à lancer et variables d'environnement à lui donner."""

    commande: list[str]
    environnement: dict[str, str] = field(default_factory=dict)
    description: str = ""
    conteneur: bool = False


def _qgis_macos() -> InterpreteurQgis | None:
    for application in sorted(Path("/Applications").glob("QGIS*.app"), reverse=True):
        contenu = application / "Contents"
        pythons = sorted((contenu / "MacOS" / "bin").glob("python3.*[0-9]"))
        if not pythons:
            continue
        ressources = contenu / "Resources"
        return InterpreteurQgis(
            commande=[str(pythons[-1])],
            environnement={
                "PYTHONHOME": str(contenu / "MacOS"),
                "PYTHONPATH": os.pathsep.join(
                    [str(ressources / "python"), str(ressources / "python" / "site-packages")]
                ),
                "PROJ_LIB": str(ressources / "proj"),
                "GDAL_DATA": str(ressources / "gdal"),
                "QGIS_PREFIX_PATH": str(contenu / "MacOS"),
            },
            description=application.name,
        )
    return None


def _importe_qgis(python: str) -> bool:
    try:
        resultat = subprocess.run(
            [python, "-c", "import qgis.core"], capture_output=True, timeout=60, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return resultat.returncode == 0


def trouver_qgis() -> InterpreteurQgis:
    """Choisit l'interpréteur PyQGIS ; lève une erreur claire si aucun n'est disponible."""
    impose = os.environ.get("HYDROSIG_QGIS_PYTHON")
    if impose:
        return InterpreteurQgis([impose], description=f"HYDROSIG_QGIS_PYTHON={impose}")
    if platform.system() == "Darwin":
        trouve = _qgis_macos()
        if trouve:
            return trouve
    systeme = shutil.which("python3")
    if systeme and _importe_qgis(systeme):
        return InterpreteurQgis([systeme], description="python3 du système")
    if shutil.which("docker"):
        options = (
            ["--platform", "linux/amd64"] if platform.machine() in ("arm64", "aarch64") else []
        )
        utilisateur = ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
        return InterpreteurQgis(
            [
                "docker",
                "run",
                "--rm",
                *options,
                *utilisateur,
                "-v",
                f"{RACINE}:/projet",
                "-w",
                "/projet",
                "-e",
                "HOME=/tmp",
                "-e",
                "QT_QPA_PLATFORM=offscreen",
                "-e",
                "PYTHONPATH=/projet/src",
                IMAGE_DOCKER,
                "python3",
            ],
            description=f"conteneur {IMAGE_DOCKER}",
            conteneur=True,
        )
    raise RuntimeError(
        "QGIS introuvable et Docker absent : installez QGIS 3 ou Docker, "
        "ou indiquez un Python PyQGIS dans HYDROSIG_QGIS_PYTHON."
    )


def executer(module: str, parametres: dict, dossier_travail: Path) -> dict:
    """Lance « python -m module parametres.json » sous PyQGIS ; renvoie le bilan du script.

    Les chemins des paramètres sont relatifs à la racine du dépôt : ils restent valables
    dans le conteneur, où le dépôt est monté sous /projet.
    """
    interpreteur = trouver_qgis()
    dossier_travail.mkdir(parents=True, exist_ok=True)
    fichier = dossier_travail / f"parametres_{module.rsplit('.', 1)[-1]}.json"
    fichier.write_text(json.dumps(parametres, ensure_ascii=False, indent=2), encoding="utf-8")
    environnement = {**os.environ, **interpreteur.environnement, "QT_QPA_PLATFORM": "offscreen"}
    # Le paquet hydrosig.pyqgis est importé depuis src, sans dépendance du projet.
    chemins = [str(RACINE / "src"), interpreteur.environnement.get("PYTHONPATH", "")]
    environnement["PYTHONPATH"] = os.pathsep.join(c for c in chemins if c)
    journal.info("PyQGIS : %s", interpreteur.description)
    try:
        resultat = subprocess.run(
            [*interpreteur.commande, "-m", module, str(fichier.relative_to(RACINE))],
            cwd=RACINE,
            env=environnement,
            capture_output=True,
            text=True,
            timeout=DUREE_MAX_S,
            check=False,
        )
    except subprocess.TimeoutExpired as erreur:
        raise RuntimeError(f"{module} : plus de {DUREE_MAX_S} s, exécution abandonnée") from erreur
    for ligne in resultat.stderr.splitlines():
        # QGIS signale sur stderr des détails sans conséquence (polices, plugins) : en debug.
        journal.debug("PyQGIS : %s", ligne)
    lignes = [ligne for ligne in resultat.stdout.splitlines() if ligne.startswith("RESULTAT ")]
    if resultat.returncode != 0 or not lignes:
        fin = "\n".join(resultat.stderr.splitlines()[-15:])
        raise RuntimeError(f"{module} en échec (code {resultat.returncode}) :\n{fin}")
    bilan = json.loads(lignes[-1].removeprefix("RESULTAT "))
    bilan["interpreteur"] = interpreteur.description
    return bilan
