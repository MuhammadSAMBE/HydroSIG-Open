# Modèle conceptuel de données (Merise)

Le modèle reprend la topologie arcs-nœuds de RAEPA. Une canalisation relie toujours deux nœuds. Un nœud est soit un regard, soit un ouvrage (poste de refoulement, déversoir d'orage, rejet, vanne, vidange, poteau incendie, compteur). Cette généralisation permet de contrôler les extrémités d'une canalisation par une simple clé étrangère, quel que soit le type d'équipement.

## Entités

| Entité | Identifiant | Principales propriétés |
|---|---|---|
| NŒUD | code | type de réseau, Z terrain, Z radier, incertitude XY et Z, classe de précision, source, date de levé, année de pose, état |
| REGARD (spécialisation de NŒUD) | code | type (visite, chute, borgne), forme, dimension, échelons |
| OUVRAGE (spécialisation de NŒUD) | code | type d'ouvrage, nom, diamètre, nombre de pompes, débit nominal, milieu récepteur |
| CANALISATION | code | type de réseau, fonction, mode de circulation, matériau, diamètre, fils d'eau amont et aval, longueur, pente, année de pose, état, classe de précision |
| BRANCHEMENT | code | type de réseau, matériau, diamètre, longueur, boîte de branchement, profondeur de boîte |
| INTERVENTION | code | type, date, entreprise, description, défaillance |
| PARCELLE (externe, cadastre Etalab) | identifiant cadastral | section, numéro, contenance |

Les domaines de valeurs (matériau, diamètre, type de réseau, état, classe de précision, type d'ouvrage) sont des entités de référence. Elles ne sont pas dessinées pour garder le schéma lisible ; elles sont décrites dans le [dictionnaire de données](dictionnaire_donnees.md).

## Associations et cardinalités

| Association | Entité A | Card. A | Entité B | Card. B | Lecture |
|---|---|---|---|---|---|
| PART DE | CANALISATION | 1,1 | NŒUD | 0,n | Une canalisation part d'un seul nœud amont ; un nœud peut être l'amont de plusieurs canalisations. |
| ARRIVE À | CANALISATION | 1,1 | NŒUD | 0,n | Une canalisation arrive à un seul nœud aval. |
| EST PIQUÉ SUR | BRANCHEMENT | 1,1 | CANALISATION | 0,n | Un branchement est piqué sur une seule conduite principale. |
| DESSERT | BRANCHEMENT | 0,1 | PARCELLE | 0,n | Un branchement dessert au plus une parcelle ; une parcelle peut avoir plusieurs branchements (EU, EP, AEP). |
| ÉQUIPE | OUVRAGE (compteur) | 0,1 | BRANCHEMENT | 0,1 | Un compteur équipe un branchement AEP. |
| CONCERNE | INTERVENTION | 1,1 | CANALISATION, NŒUD ou BRANCHEMENT | 0,n | Une intervention porte sur un seul élément (contrainte d'exclusion). |

La spécialisation de NŒUD en REGARD et OUVRAGE est une partition : tout nœud est l'un ou l'autre, jamais les deux.

## Schéma

```mermaid
erDiagram
    NOEUD ||--o| REGARD : "est un"
    NOEUD ||--o| OUVRAGE : "est un"
    NOEUD ||--o{ CANALISATION : "part de (amont)"
    NOEUD ||--o{ CANALISATION : "arrive à (aval)"
    CANALISATION ||--o{ BRANCHEMENT : "est piqué sur"
    PARCELLE |o--o{ BRANCHEMENT : "dessert"
    BRANCHEMENT |o--o| OUVRAGE : "équipe (compteur)"
    CANALISATION |o--o{ INTERVENTION : "concerne"
    NOEUD |o--o{ INTERVENTION : "concerne"
    BRANCHEMENT |o--o{ INTERVENTION : "concerne"

    NOEUD {
        text code PK
        text type_reseau
        numeric z_tn
        numeric z_radier
        numeric incertitude_xy_m
        text classe_precision_xy
    }
    REGARD {
        text type_regard
        text forme
        int dimension_mm
    }
    OUVRAGE {
        text type_ouvrage
        text nom
        int diametre_mm
    }
    CANALISATION {
        text code PK
        text type_reseau
        text materiau
        int diametre_mm
        numeric fe_amont
        numeric fe_aval
        numeric pente_pct
    }
    BRANCHEMENT {
        text code PK
        text id_parcelle
        text materiau
        int diametre_mm
    }
    INTERVENTION {
        text code PK
        text type_intervention
        date date_intervention
    }
    PARCELLE {
        text id PK
        text section
        text numero
    }
```

## Écart volontaire entre le MCD et le MPD

Le MCD impose qu'une canalisation ait toujours un nœud amont et un nœud aval (1,1). Dans le MPD, les deux clés étrangères acceptent pourtant une valeur vide. C'est voulu : un plan de récolement ou une numérisation peut livrer un tronçon qui ne touche aucun regard. On préfère l'enregistrer puis le signaler par le contrôle topologique, plutôt que de le rejeter à l'import et de perdre l'information. La même logique explique que la cohérence entre le matériau et le diamètre soit contrôlée, et non imposée par une contrainte.
