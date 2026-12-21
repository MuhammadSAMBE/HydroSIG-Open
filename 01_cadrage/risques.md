# Analyse des risques

Registre des risques de la mission fictive. Chaque risque est coté en probabilité (P) et en gravité (G), de 1 à 3. La criticité est leur produit. Un risque de criticité 6 ou plus a une parade obligatoire avant le démarrage.

La dernière colonne dit ce qui s'est passé dans le projet HydroSIG Open. Plusieurs risques se sont réalisés pendant sa construction ; leur parade est décrite dans le README du dossier concerné.

## Registre

| Id | Risque | P | G | C | Parade | Dans le projet |
|---|---|:-:|:-:|:-:|---|---|
| R-01 | Service de l'IGN ou du cadastre indisponible au moment du traitement | 2 | 2 | 4 | Extrait figé versionné avec empreintes SHA-256. Repli OpenStreetMap pour la voirie et le bâti. Option `--tolerant` | Téléchargement du 21/12/2026 sans repli. La chaîne tourne hors ligne sur l'extrait figé |
| R-02 | MNT de mauvaise résolution, faussant le contrôle des cotes | 2 | 3 | 6 | Lire le GetCapabilities, vérifier la maille réelle avant usage | Réalisé : la couche RGE ALTI la plus connue renvoie des mailles de 3 × 5 m en Lambert 93. Remplacée par la pyramide Lambert 93 au pas de 1 m ([03_donnees](../03_donnees)) |
| R-03 | Retard des levés : météo, stationnement, tampon bloqué | 3 | 2 | 6 | Intégration au fil de l'eau. Levés de la zone d'activités en premier, déjà en classe A par les récolements. Tampons bloqués signalés dans QField | Sans objet, les levés sont simulés |
| R-04 | Point levé rattaché au mauvais regard, quand les regards EU et EP sont proches | 3 | 3 | 9 | Rapprochement par numéro, sinon par distance avec un rapport d'ambiguïté de 1,5. Point ambigu listé, jamais intégré | 3 ambiguïtés listées, aucun rapprochement faux sur 543, vérifié contre la vérité terrain ([04_integration](../04_integration)) |
| R-05 | Récolement livré hors charte : autre système, polylignes à l'envers, extrémités décalées | 3 | 2 | 6 | Refus du plan hors Lambert 93, polyligne retournée, tolérance de 10 cm aux extrémités, statut et motif par entité | Recollements de 3 à 7 cm tracés ([04_integration](../04_integration)) |
| R-06 | Plan papier trop déformé pour être calé | 2 | 2 | 4 | Transformation affine, RMS limité à 1 m, résidu par point au rapport | RMS de 0,225 m sur 8 points |
| R-07 | Contrôles trop bavards : faux positifs qui noient les vraies anomalies | 2 | 3 | 6 | Chaque règle testée sur le réseau sans défaut, qui ne doit produire aucune anomalie | Précision supérieure à 98 % vérifiée par test ([05_controles](../05_controles)) |
| R-08 | Correction automatique qui dégrade la base | 1 | 3 | 3 | Corrections limitées aux cas sans ambiguïté, état avant conservé dans `controle.correction` | 22 corrections, toutes tracées |
| R-09 | QGIS absent ou d'une autre version sur le poste qui relance la chaîne | 2 | 2 | 4 | Lanceur qui cherche QGIS sur le poste, puis l'image Docker officielle | Réalisé sur Mac à puce Apple : l'image `qgis/qgis` n'existe qu'en amd64, émulée. Atlas identique en 3 minutes au lieu de 13 secondes ([07_valorisation](../07_valorisation)) |
| R-10 | Identifiants de la base publiés avec le code | 2 | 3 | 6 | Fichier `.env` ignoré par Git, `.env.example` sans secret, analyse gitleaks avant chaque commit, test du dépôt | Aucune fuite détectée |
| R-11 | Diffusion trop large des plans de réseaux d'eau potable, sensibles pour la sécurité de l'alimentation | 2 | 3 | 6 | Carte web publique réservée au réseau fictif. Dans une vraie mission : diffusion limitée aux services du maître d'ouvrage et aux déclarations DT-DICT | Le réseau publié est fictif |
| R-12 | Évolution du géostandard RAEPA en cours de mission | 1 | 2 | 2 | Table de correspondance champ par champ versionnée, export généré par des vues SQL | Version 1.2 en préparation au CNIG, non publiée au 21/12/2026 |
| R-13 | Projet QField mal rendu sur la tablette de l'équipe | 2 | 2 | 4 | Essai sur une tablette avant le départ. Formulaires simples, sans extension | Ouvert. Projet vérifié dans QGIS 3.42 seulement ([06_terrain](../06_terrain)) |

## Matrice

| Gravité \ Probabilité | 1 | 2 | 3 |
|---|---|---|---|
| 3 | R-08 | R-02, R-07, R-10, R-11 | R-04 |
| 2 | R-12 | R-01, R-06, R-09, R-13 | R-03, R-05 |
| 1 | | | |

R-04 est le seul risque à 9. Un regard mal rattaché prend la position et les cotes d'un autre. L'erreur passe ensuite en classe A, donc pour fiable. C'est le risque le plus coûteux à corriger après coup, d'où la règle stricte : un point douteux n'entre pas en base.

## Suivi

Le registre est relu à chaque point d'avancement avec le maître d'ouvrage. Un risque réalisé garde sa ligne, avec la date et la parade appliquée.
