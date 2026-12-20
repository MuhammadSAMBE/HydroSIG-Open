"""Garde-fous du dépôt : documents personnels, secrets et règles de rédaction."""

from __future__ import annotations

import subprocess

import pytest

from hydrosig.config import RACINE

EXTENSIONS_TEXTE = {
    ".py",
    ".sql",
    ".md",
    ".txt",
    ".yml",
    ".yaml",
    ".toml",
    ".json",
    ".csv",
    ".html",
    ".css",
    ".js",
    ".cfg",
    ".ini",
    ".example",
    ".puml",
    ".mmd",
}
# Écrits par leur code Unicode pour que ce fichier ne contienne pas les caractères.
TIRETS_INTERDITS = {"\u2014": "tiret cadratin", "\u2013": "tiret demi-cadratin"}


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=RACINE, capture_output=True, text=True)


def _fichiers_du_depot() -> list[str]:
    """Fichiers suivis ou qui le seraient au prochain « git add . »."""
    sortie = _git("ls-files", "--cached", "--others", "--exclude-standard").stdout
    return [ligne for ligne in sortie.splitlines() if ligne]


@pytest.mark.parametrize(
    "chemin",
    ["candidature/CV.docx", "candidature/offre.pdf", "~$ffre.docx", ".env", "sorties/x.log"],
)
def test_fichiers_sensibles_ignores(chemin: str) -> None:
    assert _git("check-ignore", "-q", chemin).returncode == 0, f"{chemin} n'est pas ignoré"


def test_aucun_document_personnel_ni_secret_versionne() -> None:
    interdits = [
        f
        for f in _fichiers_du_depot()
        if f.startswith("candidature/")
        or f.lower().endswith((".docx", ".doc"))
        or f == ".env"
        or "/~$" in f
        or f.startswith("~$")
    ]
    assert interdits == []


def test_env_example_sans_vrai_secret() -> None:
    contenu = (RACINE / ".env.example").read_text(encoding="utf-8")
    for ligne in contenu.splitlines():
        if "PASSWORD=" in ligne and not ligne.startswith("#"):
            assert ligne.split("=", 1)[1] == "a_remplacer"


def test_aucun_tiret_cadratin_dans_les_textes() -> None:
    fautes = []
    for nom in _fichiers_du_depot():
        chemin = RACINE / nom
        if chemin.suffix.lower() not in EXTENSIONS_TEXTE and chemin.name not in {
            "Makefile",
            "LICENSE",
            ".gitignore",
        }:
            continue
        if not chemin.is_file():
            continue
        texte = chemin.read_text(encoding="utf-8", errors="ignore")
        for numero, ligne in enumerate(texte.splitlines(), start=1):
            for caractere, libelle in TIRETS_INTERDITS.items():
                if caractere in ligne:
                    fautes.append(f"{nom}:{numero} ({libelle})")
    assert fautes == [], "Tirets interdits :\n" + "\n".join(fautes)
