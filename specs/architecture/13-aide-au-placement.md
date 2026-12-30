[Architecture technique](../architecture.md) › § 13

## 13. Aide au Placement (Interactive Heatmap) & Explicabilité

Pour faciliter l'interaction homme-machine (IHM) et le placement manuel des cours, Skolastix intègre une architecture d'évaluation incrémentale en mémoire (Heatmap).

*Le principe ci-dessous (évaluation sans écriture, cours déplacé virtuellement sur chaque créneau,
justifications par contrainte) est commun aux deux moteurs ; le schéma décrit la version Timefold
d'origine. Aujourd'hui : en mode client, la heatmap est calculée **dans le navigateur** par la
fonction Rust `heatmap_for_course` compilée en WASM, dans un Worker dédié, en scoring incrémental ;
en mode serveur avec SolverForge, la même fonction tourne dans le backend ; le hook Java ne sert
plus qu'à Timefold. Voir §26.I. Les scores renvoyés ont trois niveaux (hard, medium, soft).*

### A. Architecture d'Évaluation en RAM (Stateless)
Lorsqu'un utilisateur sélectionne un cours et active l'Aide au placement, le système doit calculer le score de placement de ce cours sur l'intégralité des créneaux temporels de l'établissement (ex: 120 créneaux). Pour garantir une réponse sous les 100ms :
1. **Aucun `commit` en BDD** : Le backend effectue un "snapshot" de la base de données (une lecture seule via SQLAlchemy) et reconstruit l'objet `PlanningProblem` en RAM.
2. **ScoreDirector Incrémental** : Au lieu de relancer un `Solver` complet, l'API instancie un `ScoreDirector` jetable. Le moteur déplace virtuellement l'entité `Course` d'un créneau à l'autre en RAM, évalue les contraintes incrémentalement (`calculateScore()`), et annule l'opération.

```mermaid
sequenceDiagram
    participant UI as Frontend (TimetableGrid)
    participant API as FastAPI (Heatmap Endpoint)
    participant SD as Timefold ScoreDirector (RAM)

    UI->>API: GET /api/solver/courses/{id}/heatmap
    API->>API: Lecture DB & Construction Problem (RAM)
    API->>SD: Initialisation du ScoreDirector
    loop Pour chaque Timeslot (ex: 120)
        API->>SD: Déplacement virtuel du cours
        SD->>SD: Évaluation incrémentale du Score
        SD-->>API: Hard/Soft Score & ConstraintMatches
    end
    API-->>UI: Dictionnaire des scores par Timeslot
    UI->>UI: Rendu des couleurs (Background Layer)
```

### B. Explicabilité des Contraintes (Tooltips)

*Mise à jour (décembre 2026)* : le score détaillé de la grille (`GET /api/solver/score`) suit le
moteur configuré (`resolve_engine`) ; avec SolverForge, il vient de `score_course_placement`, trié
de la contrainte la plus grave à la moins grave. En mode client, il est calculé dans le navigateur
par le même code Rust (§ 26.I). Après un déplacement manuel, l'interface compare
l'ancien et le nouveau score **dans l'ordre hard, puis medium, puis soft**
(`frontend/src/modules/timetable_solver/scoreComparison.ts`) et nomme la contrainte dont l'impact s'est le plus
dégradé, traduite en français quand une traduction existe (`constraintTranslations`, `App.vue`).

Au-delà de la simple couleur (Vert/Orange/Rouge) induite par les scores `Hard` et `Soft`, le système exploite la fonction d'explicabilité (Explainability) native de Timefold.
Le `ScoreDirector` extrait la liste des `ConstraintMatch` (les contraintes enfreintes ou récompensées). L'API filtre cette liste pour ne renvoyer à l'interface que les justifications impliquant explicitement le cours ciblé. L'IHM affiche ces justifications dans des infobulles au survol, transformant un outil purement répressif en un assistant de planification pédagogique.

*Mise à jour (2026-12-23)* : l'infobulle est en français, nomme les cours et les ressources en
conflit et s'affiche aussi pendant un glisser-déposer (§ 15.AL).

### C. Cours Non Initialisés : Régression Corrigée (Sentinelles, pas d'Épinglage ici)

Application concrète, côté Heatmap, du piège général décrit § 12.E (conséquence 2 : entité non initialisée invisible aux contraintes) — **sans aucun rapport avec l'épinglage** cette fois. L'implémentation réelle de ce module (§ 2 de `backend/app/modules/timetable_solver/models/timefold_engine/java_heatmap_hook/README.md`) appelle directement `setWorkingSolution()` puis `calculateScore()` sur les données telles que chargées depuis la base, **sans jamais exécuter la phase de Construction Heuristic** — celle qui, normalement, assigne une valeur à chaque variable de planification encore indécise. Un cours dont `classroom` (ou `week_type`, pour un cours encore `Q`) vaut `None` reste donc non initialisé, et invisible à `teacher_conflict`/`division_conflict`/`resource_preference_*`, pendant toute la durée du calcul — que ce cours soit le cours CIBLE ou un simple AUTRE cours déjà placé avec lequel il pourrait entrer en conflit.

**Symptôme observé** (cas très fréquent : la majorité des cours n'ont pas encore de salle avant leur premier passage par le solveur) : grille de suggestion entièrement neutre, aucun impact des préférences de ressources ni des cours déjà placés, quel que soit le créneau testé.

**Correctif** (`heatmap_proxy.py`, avant l'envoi à la JVM) : la même sentinelle qu'en § 12.E (salle virtuelle à `id` négatif, `week_type_range[0]`), fabriquée cette fois pour TOUS les cours du problème dont la variable est encore `None` — pas seulement les cours épinglés. Détail voir § D du README du module.
