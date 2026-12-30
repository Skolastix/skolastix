[Architecture technique](../architecture.md) › § 4

## 4. Flux d'Optimisation de l'Emploi du Temps

Deux chemins, selon `timetable_solver.execution_mode` (§26.H). Les deux finissent par la même écriture en
base (§26.D).

**Mode client (par défaut) : le calcul tourne dans le navigateur.**

```mermaid
sequenceDiagram
    participant UI as Interface Vue 3
    participant W as Web Worker (SolverForge WASM)
    participant API as Backend FastAPI
    participant DB as SQLite / PostgreSQL

    UI->>API: GET /api/solver/mode → "client"
    UI->>API: GET /api/solver/{kind}/problem
    API->>DB: Lecture des données (DTOs neutres)
    API-->>UI: Problème en JSON
    UI->>W: Démarrage de la résolution
    loop Paquets de quelques secondes
        W->>W: Recherche locale (scores hard / medium / soft)
        W-->>UI: Progression, annulation possible entre deux paquets
    end
    W-->>UI: Meilleure solution
    UI->>API: POST /api/solver/{kind}/result
    API->>DB: Écriture commune de la solution
    API-->>UI: OK (et phase suivante pour « Optimiser »)
```

**Mode serveur : le calcul tourne dans le backend.**

```mermaid
sequenceDiagram
    participant UI as Interface Vue 3
    participant API as Backend FastAPI
    participant SV as Moteur (SolverForge ou Timefold)
    participant DB as SQLite / PostgreSQL

    UI->>API: Lancement (assistant « Placement automatique », « Optimiser »…)
    API->>API: File d'attente, mode exclusif (solver_orchestration.py)
    API->>DB: Lecture des données (DTOs neutres)
    API->>SV: run_solve(problème, politique de terminaison)
    loop Recherche en mémoire
        SV-->>API: Progression (lue par l'interface via /api/timetable/status)
    end
    SV-->>API: Meilleure solution
    API->>DB: Écriture commune de la solution
    UI->>API: Rafraîchissement de la grille
```
