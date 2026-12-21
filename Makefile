# HydroSIG Open : commandes du projet.
# « make tout » reconstruit l'ensemble de la chaîne ; « make aide » liste les commandes.

DC := docker compose --env-file .env -f docker/docker-compose.yml
UV := uv run

.DEFAULT_GOAL := aide
.PHONY: aide installer bdd-demarrer bdd-arreter bdd-reinitialiser pgadmin verifier-bdd \
	bdd-init dictionnaire diagrammes telecharger figer-extrait donnees integration controles \
	raepa valorisation terrain tracer importer-terrain lint formater tests tout nettoyer

aide: ## Affiche cette aide
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'

.env:
	@python3 -c "import secrets, pathlib; \
	t = pathlib.Path('.env.example').read_text(encoding='utf-8'); \
	t = t.replace('a_remplacer', secrets.token_urlsafe(18), 1); \
	t = t.replace('a_remplacer', secrets.token_urlsafe(18), 1); \
	pathlib.Path('.env').write_text(t, encoding='utf-8')"
	@echo ".env créé avec des mots de passe aléatoires (fichier ignoré par Git)."

installer: .env ## Installe l'environnement Python (uv) et crée le fichier .env
	uv sync

bdd-demarrer: .env ## Lance la base PostGIS (Docker) et attend qu'elle soit prête
	$(DC) up -d --wait postgis

bdd-arreter: ## Arrête les conteneurs (les données sont conservées)
	$(DC) --profile admin stop

bdd-reinitialiser: ## Supprime les conteneurs ET le volume de données
	$(DC) --profile admin down -v

pgadmin: .env ## Lance pgAdmin (http://localhost:5050 par défaut)
	$(DC) --profile admin up -d --wait

verifier-bdd: ## Vérifie la connexion à PostGIS
	$(UV) hydrosig verifier-bdd

bdd-init: ## Recrée les schémas et le modèle de données (02_bdd/sql)
	$(UV) hydrosig bdd-init

dictionnaire: ## Régénère 02_bdd/dictionnaire_donnees.md depuis la base
	$(UV) hydrosig dictionnaire

diagrammes: ## Rend le diagramme de cas d'utilisation (PlantUML sous Docker)
	docker run --rm -v "$(CURDIR)/02_bdd:/data" plantuml/plantuml:latest -tsvg /data/cas_utilisation.puml

telecharger: ## Télécharge les données ouvertes du secteur dans 03_donnees/brut (IGN, cadastre)
	$(UV) hydrosig telecharger --tolerant

figer-extrait: ## Recopie 03_donnees/brut dans l'extrait figé versionné (après contrôle)
	$(UV) hydrosig figer-extrait

donnees: ## Génère le réseau fictif, les livrables terrain et charge la base existante
	$(UV) hydrosig generer

integration: ## Intègre relevés GNSS, récolements DXF et plan scanné, rapport HTML
	$(UV) hydrosig integrer

controles: ## Contrôle qualité, corrections automatiques, rapport ISO 19157 et couche QGIS
	$(UV) hydrosig controler

raepa: ## Exporte le patrimoine au format RAEPA v1.1 (GeoPackage et Shapefile)
	$(UV) hydrosig export-raepa

valorisation: ## Atlas PDF (PyQGIS), fiches, profils en long, DXF, carte web et tableau de bord
	$(UV) hydrosig valoriser

terrain: ## Projet QField (formulaires, listes de valeurs, contraintes) et son archive zip
	$(UV) hydrosig projet-terrain

CODE ?= EU-PR-0008
SENS ?= amont
tracer: ## Trace l'amont ou l'aval d'un ouvrage (CODE=EU-PR-0008 SENS=amont)
	$(UV) hydrosig tracer $(CODE) --sens $(SENS)

SAISIES ?= sorties/terrain_qfield/saisies.gpkg
importer-terrain: ## Intègre les saisies QField rapportées (SAISIES=chemin/saisies.gpkg)
	$(UV) hydrosig importer-terrain $(SAISIES)

lint: ## Analyse statique et contrôle du formatage (ruff)
	$(UV) ruff check .
	$(UV) ruff format --check .

formater: ## Formate le code Python (ruff)
	$(UV) ruff check --fix .
	$(UV) ruff format .

tests: ## Lance les tests (pytest)
	$(UV) pytest

tout: installer bdd-demarrer bdd-init donnees integration controles raepa valorisation terrain tracer lint tests ## Chaîne complète

nettoyer: ## Supprime les sorties générées et les caches
	rm -rf sorties .pytest_cache .ruff_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
