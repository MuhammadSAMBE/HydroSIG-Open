# 01_cadrage : cadrage de la mission

Documents de cadrage d'une mission fictive de géoréférencement des réseaux d'eau et d'assainissement. Ils posent le besoin auquel répond la chaîne HydroSIG Open. Le maître d'ouvrage, la consultation et le réseau sont inventés ; le territoire et la réglementation sont réels.

| Document | Contenu |
|---|---|
| [cahier_des_charges.md](cahier_des_charges.md) | Cahier des charges techniques fictif : contexte DT-DICT, périmètre, données remises, 18 exigences numérotées, critères de réception, charte DXF |
| [note_de_cadrage.md](note_de_cadrage.md) | Lecture du cahier des charges, objectifs mesurables, démarche, organisation, hypothèses, matrice de traçabilité des exigences |
| [planning.md](planning.md) | Gantt Mermaid, chemin critique, charge estimée |
| [risques.md](risques.md) | Registre de 13 risques coté en probabilité et gravité, parades, ce qui s'est réellement passé dans le projet |

Les exigences du cahier des charges sont reprises dans la matrice de traçabilité de la note de cadrage. Chacune y renvoie au code qui la traite et au test qui la vérifie. Une seule est couverte en partie : l'état initial de la base (EX-01) ne compte que les classes de précision des nœuds d'assainissement avant intégration.

Le seuil de chaque exigence chiffrée est celui des fichiers de paramètres de la chaîne : [04_integration/parametres.yml](../04_integration/parametres.yml) et [05_controles/regles.yml](../05_controles/regles.yml). Modifier un seuil dans ces fichiers impose de mettre le cahier des charges à jour.
