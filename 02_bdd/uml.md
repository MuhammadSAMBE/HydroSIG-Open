# Diagrammes UML

## Diagramme de classes

```mermaid
classDiagram
    class Noeud {
        <<abstract>>
        +code : texte
        +type_reseau : TypeReseau
        +z_tn : réel
        +z_radier : réel
        +incertitude_xy_m : réel
        +classe_precision_xy : ClassePrecision
        +profondeur() réel
    }
    class Regard {
        +type_regard : TypeRegard
        +forme : texte
        +dimension_mm : entier
    }
    class Ouvrage {
        +type_ouvrage : TypeOuvrage
        +nom : texte
        +diametre_mm : entier
    }
    class Canalisation {
        +code : texte
        +materiau : Materiau
        +diametre_mm : entier
        +fe_amont : réel
        +fe_aval : réel
        +longueur_m() réel
        +pente_pct() réel
    }
    class Branchement {
        +code : texte
        +id_parcelle : texte
        +materiau : Materiau
        +diametre_mm : entier
    }
    class Intervention {
        +code : texte
        +type_intervention : TypeIntervention
        +date_intervention : date
    }
    class Anomalie {
        +code_regle : texte
        +message : texte
        +valeur : réel
        +statut : StatutAnomalie
    }
    class Releve {
        +matricule : texte
        +x : réel
        +y : réel
        +z : réel
        +profondeur_m : réel
    }

    Noeud <|-- Regard
    Noeud <|-- Ouvrage
    Canalisation "0..*" --> "1" Noeud : amont
    Canalisation "0..*" --> "1" Noeud : aval
    Branchement "0..*" --> "1" Canalisation : piqué sur
    Ouvrage "0..1" --> "0..1" Branchement : compteur
    Intervention "0..*" --> "0..1" Canalisation
    Intervention "0..*" --> "0..1" Noeud
    Intervention "0..*" --> "0..1" Branchement
    Releve "0..*" --> "0..1" Noeud : apparié à
    Anomalie "0..*" --> "0..1" Canalisation
    Anomalie "0..*" --> "0..1" Noeud
```

## Diagramme de cas d'utilisation

Source PlantUML : [cas_utilisation.puml](cas_utilisation.puml), rendu par `make diagrammes`.

![Cas d'utilisation](cas_utilisation.svg)
