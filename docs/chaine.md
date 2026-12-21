# Schéma de la chaîne

La base PostGIS est au centre. Chaque étape lit la base, y écrit, et laisse un bilan chiffré dans `sorties/`. Les flèches pleines sont les flux de données ; les flèches en pointillé, le retour du terrain.

```mermaid
flowchart LR
    subgraph Entrees["Données d'entrée"]
        IGN["IGN : BD TOPO, RGE ALTI 1 m"]
        CAD["Cadastre Etalab"]
        GEN["Générateur de réseau fictif<br/>graine 35278"]
    end

    subgraph Terrain["Livrables reçus"]
        GNSS["Relevés GNSS<br/>CSV"]
        DXF["Récolements<br/>DXF"]
        SCAN["Plan papier 1978<br/>scan"]
    end

    subgraph Base["PostGIS"]
        REF[("ref<br/>nomenclatures")]
        RES[("reseau<br/>patrimoine")]
        TER[("terrain<br/>lots, relevés")]
        CTL[("controle<br/>règles, anomalies")]
        RAE[("raepa<br/>vues d'export")]
    end

    subgraph Sorties["Livrables"]
        RAEPA["RAEPA v1.1<br/>GeoPackage, Shapefile"]
        RAP["Rapport qualité<br/>ISO 19157"]
        ATL["Atlas A3 1/1000<br/>PyQGIS"]
        FIC["Fiches ouvrages<br/>profils en long"]
        CAO["DXF normé"]
        WEB["Carte web<br/>tableau de bord"]
        QF["Projet QField"]
    end

    IGN --> |"make donnees"| RES
    CAD --> RES
    GEN --> RES
    GEN --> GNSS & DXF & SCAN
    GNSS --> |"make integration"| TER
    DXF --> TER
    SCAN --> TER
    TER --> RES
    RES --> |"make controles"| CTL
    CTL --> |"corrections automatiques"| RES
    CTL --> RAP
    RES --> RAE --> |"make raepa"| RAEPA
    RES --> |"make valorisation"| ATL & FIC & CAO & WEB
    CTL --> WEB
    RES --> |"make terrain"| QF
    CTL --> QF
    QF -.-> |"make importer-terrain"| RES
    QF -.-> CTL
```

## Étapes

| Étape | Commande | Lit | Écrit en base | Produit |
|---|---|---|---|---|
| Modèle | `make bdd-init` | `02_bdd/sql` | Schémas, nomenclatures, triggers, vues | `02_bdd/dictionnaire_donnees.md` |
| Données | `make donnees` | Extrait figé IGN et cadastre | `reseau` : base existante dégradée | Livrables terrain simulés, manifeste des erreurs injectées |
| Intégration | `make integration` | CSV, DXF, scan | `terrain`, mise à jour de `reseau` | Rapport HTML, GeoTIFF calé |
| Contrôles | `make controles` | `reseau`, MNT | `controle`, corrections dans `reseau` | Rapport ISO 19157, couche des anomalies |
| Export | `make raepa` | Vues `raepa` | | GeoPackage et Shapefile RAEPA |
| Valorisation | `make valorisation` | `reseau`, `controle` | | Atlas, fiches, profils, DXF, carte web, tableau de bord |
| Terrain | `make terrain` | GeoPackage de diffusion | | Projet QField et son archive |
| Retour terrain | `make importer-terrain` | `saisies.gpkg` | `reseau.intervention`, `controle.anomalie` | Journal des rejets |
| Traçage | `make tracer` | `reseau` | | Couche amont ou aval, bilan au journal |

## Principes

- La base calcule ce qui se déduit des géométries et des cotes : longueur, pente, profondeur, classe de précision. Triggers et colonnes générées le font à chaque écriture : aucun script ne peut l'oublier.
- Chaque fichier reçu est un lot, repéré par son empreinte SHA-256. Relancer une étape ne double rien.
- Toute modification du patrimoine est journalisée par trigger dans `audit.journal`, avec la commande qui l'a faite et les seules colonnes changées.
- Les règles de contrôle sont des requêtes SQL décrites dans un fichier YAML, avec leur seuil et leur gravité. Ajouter une règle de détection ne demande pas de code Python.
- Les sorties de `sorties/` sont reproductibles et non versionnées. Seules la carte web et le tableau de bord, publiés par GitHub Pages, sont versionnés dans `docs/`.
