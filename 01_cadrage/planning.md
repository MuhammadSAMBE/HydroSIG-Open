# Planning prévisionnel

Calendrier de la mission fictive décrite dans le [cahier des charges](cahier_des_charges.md). Il compte une dizaine de semaines, de la réunion de lancement à la réception, week-ends exclus. Les dates sont indicatives : la mission n'existe pas.

```mermaid
gantt
    title Mission fictive de géoréférencement, secteur de Saint-Grégoire
    dateFormat YYYY-MM-DD
    axisFormat %d/%m
    excludes weekends

    section Cadrage
    Réunion de lancement                    :milestone, m1, 2027-02-01, 0d
    Analyse du cahier des charges           :a1, 2027-02-01, 3d
    État initial de la base existante       :a2, after a1, 4d
    Modèle de données et nomenclatures      :a3, after a1, 5d

    section Terrain
    Préparation des levés GNSS              :t1, after a2, 3d
    Levés GNSS des regards                  :t2, after t1, 15d

    section Intégration
    Récolements DXF et plan scanné          :i1, after a3, 5d
    Intégration des levés, au fil de l'eau  :i2, after t1, 17d

    section Contrôle qualité
    Règles et seuils validés                :c1, after a3, 5d
    Contrôles et corrections automatiques   :c2, after i2, 3d
    Projet QField des anomalies             :c3, after c2, 2d
    Vérification des anomalies sur place    :t3, after c3, 5d
    Retour du terrain et corrections        :c4, after t3, 3d

    section Livrables
    Export RAEPA                            :l1, after c4, 2d
    Atlas, fiches et profils en long        :l2, after c4, 5d
    DXF, carte web, tableau de bord         :l3, after c4, 4d
    Rapport qualité ISO 19157               :l4, after l2, 2d
    Réception                               :milestone, m2, after l4, 0d
```

## Chemin critique

Le chemin critique passe par le terrain : préparation des levés, levés GNSS, contrôles, vérification sur place, corrections, livrables. Un retard de levé décale la réception d'autant. La parade est dans [risques.md](risques.md) (risque R-03).

Les levés sont intégrés au fil de l'eau, un fichier par jour. Le géomaticien signale ainsi dès le lendemain un regard introuvable ou un point ambigu, pendant que l'équipe est encore sur le secteur.

## Charge estimée

| Rôle | Jours-homme |
|---|---:|
| Chef de projet | 6 |
| Géomaticien | 32 |
| Topographes (binôme, 20 jours) | 40 |
| Référent hydraulique | 3 |
| Total | 81 |

La charge des topographes repose sur une cinquantaine de regards levés par jour, ouverture du tampon et mesure de la profondeur comprises, soit 15 jours de binôme pour les quelque 750 regards d'assainissement du secteur. S'y ajoute une semaine de vérification des anomalies.

L'automatisation pèse surtout sur les reprises. Une seconde livraison de récolements, ou un nouveau passage de contrôle, coûte une commande et non une journée de traitement.
