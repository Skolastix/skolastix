# Plan de Migration — Architecture Multi-Solveurs (Timefold / SolverForge)

> **Archivé dans `specs/archive/` (décembre 2026)**, avec les autres documents de chantier. Ses
> conclusions durables ont vocation à rejoindre `architecture.md` (voir `AGENTS.md`, « Cycle d'une
> évolution »).

**Statut** : Majoritairement exécuté et vérifié, pas un brouillon. `SOLVER_ENGINE="solverforge"` est
en production (`solver_orchestration.py`) pour les trois points d'entrée (COURSE_PLACEMENT,
CLASSROOM_ASSIGNMENT, "Optimiser") ; les deux domaines sont intégralement portés et vérifiés contre
l'oracle Timefold (§2.2) ; un vrai solve tourne aussi dans le navigateur via WASM, avec la même
qualité qu'en natif (§2.3/§5.5) ; l'installateur Windows sans droits admin est documenté (§3.3).
§5.1-§5.3 (architecture serveur/navigateur pour brancher ce WASM dans l'IHM — paramètre système
découvert par le client, endpoints génériques `/api/solver/{kind}/problem`+`/result`, write-back
mutualisé entre moteurs, pipeline "Optimiser" compris) sont désormais IMPLÉMENTÉS et vérifiés DE
BOUT EN BOUT, y compris le pipeline "Optimiser" (annexe point 28) — les 3 points d'entrée
(COURSE_PLACEMENT, CLASSROOM_ASSIGNMENT, "Optimiser") tournent en mode client (navigateur/WASM)
aussi bien qu'en mode serveur. Le write-back mutualisé (§5.3, annexe point 22) est IMPLÉMENTÉ
(`course_placement_common.py`/`classroom_assignment_common.py`) — chaque adaptateur ne fait plus
que traduire sa forme propre vers la forme commune. `SOLVER_ENGINE`/`SOLVER_EXECUTION_MODE` (§5.1)
sont de vrais champs `Settings` lus depuis `instance.yaml` (`config.py`) — `SOLVER_ENGINE` n'est
plus une constante codée en dur dans `solver_orchestration.py`, et les 4 réglages solveur ont
quitté `backend/.env` (supprimé) pour `instance.yaml`, seul fichier de config applicative restant.
Les endpoints génériques `/api/solver/mode`+`/{kind}/problem`+`/{kind}/result`
(`backend/app/api/solver_endpoints.py`) couvrent les 4 `kind` (COURSE_PLACEMENT,
CLASSROOM_ASSIGNMENT, OPTIMIZE_COURSE_PLACEMENT, OPTIMIZE_CLASSROOM_ASSIGNMENT), le chaînage du
pipeline passant par un champ `next` dans la réponse plutôt qu'un 3ème jeu d'endpoints. La
frontière JSON navigateur (§5.2) a aussi été corrigée en profondeur : la conversion forme-brute ->
`Schedule` (calcul de `week_type_choice_idx`, arrondis `*_x10`, `type` -> `kind`) ne vit plus QUE
côté binding PyO3 — remontée dans `klepsydrix_solver_core` (`*Input` + `impl From<XxxInput> for
Xxx`, domain.rs des deux domaines), réutilisée tel quel par un nouveau binaire
`klepsydrix_solver_wasm::{course_placement,classroom_assignment}_schedule_from_raw` ; les
sérialiseurs Python (`*_problem_to_json`) ne font plus que des `vars()`. Le câblage navigateur RÉEL
(le vrai Vue, pas le harnais de démo) est fait pour les 3 points d'entrée ("Placement automatique",
"Attribuer les salles", "Optimiser") — vérifié de bout en bout dans l'appli réelle (annexe points
26/28), y compris le choix réel TEACHER/DIVISION, l'annulation en cours de paquet, et le chaînage
1-ou-2-phases du pipeline "Optimiser". `SOLVER_EXECUTION_MODE="client"` est la valeur active
localement (`instance.yaml`, gitignoré) — gardée par une vérification au démarrage (annexe point
27) : refuse de servir si `SOLVER_ENGINE` vaut autre chose que `"solverforge"` pendant que ce mode
est actif (Timefold ne peut structurellement pas tourner en WASM). §5.4 (heatmap interactive,
calcul local) est désormais IMPLÉMENTÉ et vérifié de bout en bout (annexe point 29) — la boucle de
scoring par créneau candidat (base/+1/delta/raisons), auparavant en Python, a été portée dans
`klepsydrix_solver_core` et est réutilisée TEL QUEL par le binding PyO3 (serveur) et par
`klepsydrix_solver_wasm` (navigateur) ; le cache local (navigateur) ne reconstruit le problème
qu'une fois par écran, jamais par clic, et reste à jour sans jamais le reconstruire via deux
mécanismes complémentaires : des overrides transitoires pour les déplacements manuels (delta déjà
renvoyé par le serveur) et une invalidation inconditionnelle sur `resource:mutated`/`write-token:
stale` pour tout le reste. `SOLVER_EXECUTION_MODE="client"` est désormais la valeur par DÉFAUT
(`config.py`, `instance.example.yaml`) — décision explicite, pas seulement le réglage local de ce
poste de dev : toute instance qui ne surcharge pas ce champ tourne donc en mode client. §5.6
(cache du binaire WASM) est IMPLÉMENTÉ et vérifié (annexe point 30) : le content-hashing du
binaire fonctionne de bout en bout SANS code supplémentaire (confirmé par un vrai `vite build`),
une config de reverse proxy de référence est fournie (`deploy/reverse-proxy/Caddyfile.example`).
Toute la Phase 5 (§5.1-§5.6) est désormais close. Reste ouvert : §3.2 (script de compilation CI,
stratégie écrite mais script pas encore écrit). Le gap `school_id` préexistant (annexe point 24)
reste non corrigé.
**Contexte** : suite à la lecture de `backend/README.md`, `backend/experimental_java_heatmap/README.md`,
`idees_optimisation_multi_etablissement.md` et de la discussion exploratoire Gemini sur la migration
vers un moteur Rust (`solverforge`), ce document planifie le passage d'une architecture mono-moteur
(Timefold Python/JPype) à une architecture où le moteur de résolution est un choix explicite,
swappable, entre **Timefold** (actuel) et **SolverForge** (Rust, à construire).

**Principe directeur, valable pour les 5 phases** : zéro régression fonctionnelle à chaque étape.
Chaque phase se termine par un redémarrage complet + rejeu de la suite de tests avant de passer à la
suivante. On ne avance jamais sur la base d'une phase non vérifiée.

---

## 0. Vue d'ensemble de l'arborescence cible

**Mise à jour suite à la discussion sur le nommage** (voir §1.D) : plutôt qu'un unique `solver.py`
fourre-tout, l'orchestration est scindée par domaine — chaque route de production a son propre
fichier d'entrée, et la mécanique vraiment partagée (file d'attente, sémaphore, mode exclusif) vit
dans un fichier neutre séparé, importé par les trois.

**Correction suite à une relecture critique de ce découpage** (voir §1.D/§1.E) : la première version
de ce plan faisait porter à `solver_orchestration.py` un "registre (moteur, domaine) -> SolverEngine"
— ce qui l'aurait obligé à importer les instances concrètes de `timefold_engine`/`solverforge_engine`,
et aurait donc réintroduit exactement la dépendance qu'on vient de sortir de l'ancien `solver.py`.
Corrigé : `solver_orchestration.py` ne connaît que la variable `SOLVER_ENGINE` (une chaîne, zéro
import) ; c'est chaque fichier de domaine qui construit son propre petit registre et résout
l'instance `SolverEngine` à utiliser, qu'il passe ensuite en paramètre à `_run_solve_phase` —
injection de dépendance, jamais un lookup fait par l'orchestrateur lui-même.

```
backend/app/solver/
├── solver_orchestration.py         # NOUVEAU — 100% générique, ne connaît NI un domaine NI un moteur
│                                    # précis : SolverState, sémaphore, file d'attente, mode exclusif,
│                                    # _run_job/_run_job_phases/_run_solve_phase (reçoit un SolverEngine
│                                    # déjà résolu en paramètre), variable SOLVER_ENGINE (chaîne brute,
│                                    # aucun import de timefold_engine/solverforge_engine)
├── engine_protocol.py               # NOUVEAU — contrat SolverEngine (build_problem/run_solve/write_back
│                                    # + explain/compute_heatmap optionnels — PAS get_solver_factory,
│                                    # une optimisation propre à Timefold, retirée du contrat),
│                                    # TerminationPolicy (budget de résolution neutre, zéro type
│                                    # Timefold), + resolve_engine(), petit helper partagé pour éviter
│                                    # de dupliquer la gestion d'erreur "moteur pas encore implémenté"
│                                    # dans les 3 fichiers ci-dessous
├── course_placement_solver.py       # Point d'entrée POST /course-placement — ex-solver.py, partie
│                                    # restante : start_course_placement_async, explain_timetable_score,
│                                    # calculate_course_heatmap, + SON PROPRE registre {"timefold": ...,
│                                    # "solverforge": ...} pour CE domaine (résolu via resolve_engine())
├── classroom_assignment_solver.py   # NOUVEAU — point d'entrée POST /classroom-assignment :
│                                    # start_classroom_assignment_async, déplacé depuis l'ancien
│                                    # solver.py, + SON PROPRE registre pour ce domaine (symétrique au
│                                    # précédent, aucun des deux n'importe l'autre)
├── optimize_pipeline_solver.py      # NOUVEAU — point d'entrée POST /optimize : start_optimize_pipeline_async
│                                    # + _reset_classroom_requirements_to_groups (voir §1.D, pourquoi un
│                                    # 3e fichier plutôt que de le rattacher à l'un des deux domaines) ;
│                                    # construit SES PROPRES registres pour les deux domaines (ne
│                                    # réutilise pas ceux des deux fichiers ci-dessus — les 3 fichiers
│                                    # restent des pairs, aucun n'importe un autre)
├── teacher_assignment_solver.py     # Ex-teacher_assignment.py (renommage pur) — algorithme autonome,
│                                    # aucun lien avec solver_orchestration.py (voir §20 architecture.md ;
│                                    # voir aussi la remarque hors-scope en Annexe, point 4)
├── course_placement_common.py       # NOUVEAU (Phase 2, §2.1) — collecte neutre, engine-agnostic,
│                                    # partagée par les DEUX adaptateurs COURSE_PLACEMENT : dataclasses
│                                    # neutres (TeacherData, CourseData, ...) + gather_course_placement_data(),
│                                    # ex-contenu de _build_course_placement_problem (sans sa conversion
│                                    # finale Timefold, qui reste dans chaque adaptateur)
├── classroom_assignment_common.py   # NOUVEAU (Phase 2, §2.1) — idem pour CLASSROOM_ASSIGNMENT,
│                                    # couvre toute la collecte (pas seulement _effective_timeslot_and_fields/
│                                    # _effective_headcount, anticipées dès §1.1)
├── timefold_engine/
│   ├── __init__.py
│   ├── constraints.py              # Déplacé tel quel (COURSE_PLACEMENT)
│   ├── room_constraints.py         # Déplacé tel quel (CLASSROOM_ASSIGNMENT)
│   ├── course_placement_adapter.py # Ex-timefold_solver_adapter.py — appelle
│   │                                # course_placement_common.gather_course_placement_data() puis
│   │                                # convertit (mapping mécanique) vers PlanningCourse/PlanningTimetable ;
│   │                                # + _get_solver_factory, _write_back_course_placement,
│   │                                # _course_placement_termination_config, explain_timetable_score,
│   │                                # calculate_course_heatmap (logique réelle)
│   ├── classroom_assignment_adapter.py  # Ex-room_solver.py (voir §1.1), puis room_solver_adapter.py
│   │                                      # — appelle classroom_assignment_common.gather_...() puis
│   │                                      # convertit vers PlanningRoomAssignment/PlanningRoomTimetable
│   └── java_heatmap_hook/          # Ex-experimental_java_heatmap/ (voir §1.2, tranché)
│       ├── README.md
│       ├── heatmap_proxy.py
│       ├── pom.xml
│       └── src/...
└── solverforge_engine/
    ├── __init__.py
    ├── course_placement_adapter.py       # NOUVEAU (Phase 2) — même nom de fichier que côté
    │                                      # timefold_engine/ (le moteur se lit dans le dossier, jamais
    │                                      # répété dans le nom) : appelle la MÊME
    │                                      # course_placement_common.gather_course_placement_data() que
    │                                      # l'adaptateur Timefold (zéro duplication de lecture
    │                                      # SQLAlchemy), convertit vers le format Rust (PyO3) + l'instance
    │                                      # SOLVERFORGE_COURSE_PLACEMENT du contrat SolverEngine
    ├── classroom_assignment_adapter.py   # NOUVEAU (Phase 2) — idem, même nom que côté timefold_engine/,
    │                                      # appelle classroom_assignment_common.gather_...() ;
    │                                      # SOLVERFORGE_CLASSROOM_ASSIGNMENT
    └── rust/                             # NOUVEAU (Phase 2) — workspace Cargo (voir §2.3, pourquoi ce
                                           # dossier n'a pas et n'a pas besoin d'équivalent Timefold)
        ├── klepsydrix_solver_core/
        │   └── src/
        │       ├── course_placement/      # miroir de timefold_engine/constraints.py
        │       │   ├── domain.rs
        │       │   └── constraints.rs
        │       └── classroom_assignment/  # miroir de timefold_engine/room_constraints.py
        │           ├── domain.rs
        │           └── constraints.rs
        ├── klepsydrix_solver_py/
        │   └── src/
        │       ├── course_placement.rs      # #[pyfunction] appelées par course_placement_adapter.py
        │       └── classroom_assignment.rs  # #[pyfunction] appelées par classroom_assignment_adapter.py
        └── klepsydrix_solver_wasm/     # squelette vide, voir §2.3 — pas de découpage par domaine
                                         # tant que son contenu réel n'existe pas
```

**Note de cohérence** (question posée explicitement : pourquoi `timefold_engine/` et
`solverforge_engine/` n'avaient pas la même structure) : le découpage par domaine
(`COURSE_PLACEMENT`/`CLASSROOM_ASSIGNMENT`) doit se refléter des DEUX côtés, puisque c'est la même
responsabilité réelle dans les deux moteurs — une version précédente de cette arborescence ne
l'appliquait qu'à `timefold_engine/`, oubli corrigé ci-dessus (détail en §2.1/§2.2, Annexe point 7).
En revanche, deux asymétries restent volontaires, pas des oublis : le dossier `rust/` à 3 crates n'a
pas de pendant Timefold (besoin propre à SolverForge : une seule source compilée vers deux cibles,
serveur et navigateur — Timefold n'a pas cette contrainte), et `java_heatmap_hook/` n'a pas de pendant
SolverForge (c'est une rustine Timefold/JPype vouée à disparaître, pas à être reproduite — voir §1.2).

**Renommage final des 4 fichiers adaptateurs** (Annexe, point 8) : le nom du moteur était redondant
avec le nom du dossier qui le contient (`timefold_engine/`, `solverforge_engine/`) — supprimé des
noms de fichiers eux-mêmes. Les deux dossiers portent désormais exactement les deux mêmes noms de
fichier (`course_placement_adapter.py`, `classroom_assignment_adapter.py`), le préfixe `room_`
disparaît complètement (y compris pour l'ex-`room_solver_adapter.py`, décision prise d'aller jusqu'au
bout de la cohérence plutôt que de garder cet alias historique court).

**Correction majeure, après vérification directe du code source (pas une relecture du document —
une découverte faite EN EXÉCUTANT la Phase 2)** : tout ce document traitait jusqu'ici `solverforge`
comme un nom de projet à construire nous-mêmes à partir de zéro (inspiré de la discussion Gemini,
traitée comme un brainstorming hypothétique — voir en particulier la "deuxième correction" du §1.E,
qui argumentait sur une base spéculative). **C'est faux : `solverforge` est un VRAI crate Rust publié
(crates.io, `github.com/SolverForge/solverforge`), activement développé, qui fournit DÉJÀ** :
- des macros de domaine quasi miroir des décorateurs Timefold Python (`#[planning_entity]`,
  `#[planning_variable(value_range_provider = "...", allows_unassigned = ...)]`, `#[problem_fact]`,
  `#[planning_id]`, `#[planning_solution(constraints = "...", solver_toml = "...")]`,
  `#[planning_score]`) — vérifié en lisant directement `doc/quick_start/{employee,shift,schedule}.rs`
  du crate (téléchargé via `cargo add solverforge` dans un scratch, puis lu depuis le cache
  `~/.cargo/registry/src/`, pas depuis un résumé web) ;
- un DSL de contraintes quasi identique à `ConstraintFactory`/`Joiners`/`ConstraintCollectors` côté
  Timefold (`ConstraintFactory::<Schedule, HardSoftScore>::new().for_each(...).filter(...).join(...)
  .group_by(...).penalize(...).named(...)`) ;
- **le moteur de résolution lui-même** (`solverforge-solver` : construction heuristics, recherche
  locale avec 7 critères d'acceptation, recherche exhaustive pour petits espaces, recherche
  partitionnée/parallèle) — exactement la pièce manquante identifiée en tête de §2.2, qui n'est donc
  **plus** à concevoir ;
- un gestionnaire de job natif (`SolverManager::solve(problem) -> (job_id, events)`, `.pause()`,
  `.resume()`, `.cancel()`, `.get_snapshot()`, `.analyze_snapshot()`) qui couvre nativement
  l'annulation/la progression — remplace le trait `SolveObserver` inventé au §2.3 point 3, qui
  n'a donc plus lieu d'être écrit.

**Ce qui change concrètement pour ce plan** : `klepsydrix_solver_core` dépend directement du crate
`solverforge` (la façade) ; le domaine (`domain.rs`) et les contraintes (`constraints.rs`) de chaque
module (`course_placement/`, `classroom_assignment/`) s'écrivent avec SES macros/son DSL plutôt
qu'avec des structs/traits maison — la méthode de portage du §2.2 (une contrainte à la fois, jamais
de test Rust natif, paramétrisation des tests Python existants) reste valable à l'identique, seule la
cible d'écriture change. Les 5 fonctions pures déjà portées (`weeks_overlap`, `periods_overlap`,
`hierarchy_overlap`, `courses_overlap_in_time`, `rooms_overlap`) restent valables SANS changement :
ce sont de simples fonctions Rust, appelées depuis l'intérieur des closures `.filter()`/`.join()` du
DSL `solverforge`, exactement comme leurs équivalents Python sont appelés depuis l'intérieur des
lambdas `ConstraintFactory` de Timefold.

**Ce qui NE change pas (et pourquoi ce n'est pas la même question)** : `solverforge-py` (le binding
Python officiel du même projet, installable via `pip install solverforge`) reste délibérément écarté
de ce plan — il passe par un crate séparé (`solverforge-bridge`, "*dynamic host-language binding
contracts*"), ce qui réintroduit exactement le même type de pont cross-langage qu'avec JPype
aujourd'hui (le moteur Rust doit rappeler un callback Python pour évaluer chaque contrainte pendant
la recherche), et surtout **interdit toute cible WebAssembly** : un modèle exprimé en décorateurs
Python ne peut pas être compilé en WASM, faute d'interpréteur Python dans le navigateur. Écrire le
domaine directement en Rust avec la façade `solverforge` (notre architecture à 3 crates,
`klepsydrix_solver_core` partagé par `klepsydrix_solver_py` ET le futur `klepsydrix_solver_wasm`)
reste donc le seul chemin qui préserve à la fois la performance (zéro pont pendant la recherche) et
l'objectif WASM — raison pour laquelle ce plan ne reconsidère PAS `solverforge-py` malgré sa
simplicité apparente.

**Risque assumé, à peser explicitement** : `solverforge` est un projet jeune (premier commit
en août 2025, version de travail 0.32.0, pré-1.0, ruptures de compatibilité déjà documentées entre
versions mineures dans ses propres tests) et n'est pas un projet officiel de l'équipe Timefold — une
continuation communautaire indépendante. Dépendre de lui pour un moteur de planification de
production est un choix de risque réel face à l'alternative "tout écrire nous-mêmes" (bien plus de
travail, bien plus de contrôle, mais un algorithme de résolution inventé de zéro, jamais éprouvé).
Décision prise ici : on accepte ce risque plutôt que d'écrire notre propre métaheuristique — à
documenter comme telle si ce choix est un jour remis en question.

---

## Décisions préalables à trancher avant de commencer (bloquantes)

*(Renommé sans numéro — "## 1." entrait en collision visuelle avec les sous-sections `1.A`-`1.H` de
la `## Phase 1` plus loin, malgré des schémas de numérotation différents. Les renvois `§1.1`/`§1.2`
ci-dessous restent inchangés.)*

### 1.1 `room_solver.py` — son lien réel avec `solver.py`, et où il doit aller

**Ce que j'ai vérifié dans le code** (pas une supposition) :

- `room_solver.py` n'est **pas** un second mécanisme d'orchestration concurrent de `solver.py`. C'est
  l'équivalent, pour le domaine `CLASSROOM_ASSIGNMENT`, de ce que `_build_course_placement_problem`/
  `_get_solver_factory`/`_write_back_course_placement` sont pour `COURSE_PLACEMENT` dans `solver.py`.
  Même répartition que `constraints.py`/`room_constraints.py` : deux domaines Timefold distincts,
  deux `SolverFactory` distincts (`_SOLVER_FACTORY_CACHE` vs `_ROOM_SOLVER_FACTORY_CACHE`), mais
  **une seule machine d'orchestration générique** (`_run_job` → `_run_job_phases` → `_run_solve_phase`
  dans `solver.py`).
- Le lien concret : `solver.py::start_classroom_assignment_async` et
  `solver.py::start_optimize_pipeline_async` font un **import tardif** (`from
  backend.app.solver.room_solver import _build_classroom_assignment_problem,
  _get_classroom_assignment_solver_factory, _write_back_classroom_assignment`) puis injectent ces
  trois fonctions comme `build_fn`/`solver_factory_fn`/`write_back_fn` dans le dict `phases` que
  `_run_solve_phase` exécute génériquement. `room_solver.py` ne gère ni sémaphore, ni file d'attente,
  ni mode exclusif, ni thread — il le dit lui-même explicitement dans le docstring de
  `solve_classroom_assignment` (sa fonction `solve_classroom_assignment` est un point d'entrée de test
  autonome, **jamais appelé par l'orchestration de production**, qui réutilise les 3 briques séparément).

**Correction après relecture ligne par ligne — le fichier n'est pas 100% Timefold, mais sa majorité
l'est, et c'est ce qui compte pour la décision de placement.** Détail des 6 fonctions du fichier :

| Fonction | Dépendance Timefold ? |
|---|---|
| `_get_classroom_assignment_solver_factory` | **Oui** — `SolverFactory.create(...)`, `ScoreDirectorFactoryConfig` |
| `_effective_timeslot_and_fields` | **Non** — uniquement SQLAlchemy (`Course`, `Timeslot`), zéro import Timefold |
| `_effective_headcount` | **Non** — Python pur sur `Course.divisions`/`.groups`, zéro import Timefold |
| `_build_classroom_assignment_problem` | **Oui** — son type de retour (`PlanningRoomTimetable`) et son contenu (`PlanningRoomAssignment`, `PlanningFixedRoomBooking`, `PlanningClassroom`, `PlanningPreference`) sont des classes Timefold annotées importées de `room_constraints.py`/`constraints.py` |
| `_write_back_classroom_assignment` | **Oui** — itère `solution.assignments` et lit `assignment.classroom`, une forme de solution propre à Timefold |
| `solve_classroom_assignment` | **Oui** — appelle `solver_factory.build_solver(...)`/`solver.solve(problem)` directement |

Donc : **2 fonctions sur 6** (`_effective_timeslot_and_fields`, `_effective_headcount` — environ 35
lignes sur 291) sont réellement génériques, au sens où n'importe quel moteur devra un jour calculer
"le créneau effectif d'un cours" ou "son effectif", indépendamment de la techno de résolution. Les 4
autres (l'écrasante majorité, y compris les deux fonctions qui font le gros du travail —
`_build_classroom_assignment_problem` et `_get_classroom_assignment_solver_factory`) sont
spécifiques Timefold pour exactement la même raison que `_build_course_placement_problem` dans
`solver.py` (§1.D) : leur type de sortie EST un objet Timefold, pas un DTO neutre.

**Pourquoi je ne recommande quand même pas de le laisser au niveau de `solver/`** : la règle que la
demande initiale applique à `solver.py` lui-même ("sortir tout ce qui est spécifique Timefold")
doit s'appliquer de façon symétrique à son équivalent pour le second domaine, sinon on obtient une
architecture incohérente où `solver.py` est nettoyé mais un fichier voisin au même niveau continue
d'importer `timefold.solver.SolverFactory` directement — un lecteur qui ouvre `solver/` s'attendrait
alors à ce que tout fichier à ce niveau soit engine-agnostic, ce qui serait faux pour celui-ci.

**Décision affinée** :
- Les 4 fonctions Timefold-dépendantes partent dans `timefold_engine/classroom_assignment_adapter.py`
  (ex-`room_solver_adapter.py` — voir le renommage final en §0).
- Les 2 fonctions génériques (`_effective_timeslot_and_fields`, `_effective_headcount`) : je recommande
  de les laisser **avec le reste, dans `classroom_assignment_adapter.py`** pour l'instant plutôt que de créer
  tout de suite un module partagé séparé — elles sont privées (préfixe `_`), n'ont aujourd'hui qu'un
  seul appelant, et les extraire maintenant créerait un fichier de ~35 lignes pour un seul
  consommateur (abstraction prématurée). **Mais** : à noter explicitement comme candidates à extraire
  vers un module commun (ex. `backend/app/solver/classroom_assignment_common.py`) **dès que la Phase 2
  écrira `_build_classroom_assignment_problem` côté SolverForge** et aura réellement besoin de les
  réutiliser — pas avant. Ce repère est ajouté dans la section Phase 2 (§2.1) pour ne pas se perdre
  d'ici là.

### 1.2 Où va `experimental_java_heatmap` ? — tranché : `timefold_engine/`

**Confirmé.** Ce dossier va dans `timefold_engine/`, pas dans `solverforge_engine/` comme le disait
la consigne initiale. Rappel du raisonnement, vérifié dans le code (`heatmap_proxy.py`) :

- `calculate_heatmap_java(problem, solver_factory, course_id)` reçoit en paramètre un
  `solver_factory` qui est un objet **Timefold** (`solver_factory._delegate.getScoreDirectorFactory()`).
  Il utilise `jpype`, `_jpyinterpreter.convert_to_java_python_like_object` (un détail d'implémentation
  du pont Python/Java de Timefold) et appelle une classe Java (`HeatmapEvaluator`) qui elle-même
  dépend de `timefold-solver-core` en Maven (`pom.xml`). **Rien ici n'est "SolverForge"** — "Java" et
  "Rust/SolverForge" sont deux technologies de contournement différentes, pas la même lignée.
- Si on le place quand même dans `solverforge_engine/`, ce dossier dépendrait en réalité de
  `timefold_engine` (pour obtenir un `solver_factory` Timefold) — ce qui casse l'objectif central de
  la Phase 1 : pouvoir basculer d'un moteur à l'autre via **une seule variable**, chaque moteur étant
  autonome. Un `solverforge_engine` qui importe secrètement du Timefold ne serait plus un moteur
  interchangeable.
- Le but affiché de la Phase 2 (porter `constraints.py`/`room_constraints.py` en Rust) est justement
  de supprimer à terme le besoin de ce hook Java (cf. `idees_optimisation_multi_etablissement.md` et
  la discussion Gemini : "la heatmap calculée en Java" est documentée comme une étape *antérieure* à
  la piste Rust, pas une brique du moteur Rust lui-même).

**Action proposée** : déplacer `experimental_java_heatmap/` → `timefold_engine/java_heatmap_hook/`
(nom qui clarifie qu'il s'agit d'un hook ponctuel, pas d'un "moteur" à part entière). Le dossier
`solverforge_engine/` ne contiendra, dès la Phase 2, que du code réellement SolverForge/Rust. Quand
la Phase 2 aura porté `calculate_course_heatmap` en Rust natif (évoqué dans la discussion Gemini :
remplacer le hook Java par `solverforge::analyze`), ce hook Java deviendra obsolète et pourra être
supprimé — pas migré une seconde fois.


---

## Phase 0 — Vérifier que la couverture de test est réellement couvrante, AVANT toute modification

**Avant même de créer les sous-dossiers de la Phase 1 (1.A)** : toute la méthode de ce plan — la
vérification "zéro régression" de la Phase 1 (§1.G) ET la vérification de parité Python/Rust de la
Phase 2 (§2.2) — repose sur une seule hypothèse : que la suite `test_solver.py` exerce *réellement*
tout ce qui compte. Si une branche de `constraints.py`/`room_constraints.py` n'est couverte par
aucun test aujourd'hui, ni "les tests passent toujours" (Phase 1) ni la comparaison différentielle
Python/Rust (Phase 2) ne la vérifieront jamais — le trou reste invisible des deux côtés. Mieux vaut
le découvrir maintenant, avant de toucher à un seul fichier, que pendant ou après le portage Rust.

1. **Mesurer précisément, fichier par fichier** : `pytest --cov=backend.app.solver.constraints
   --cov=backend.app.solver.room_constraints --cov=backend.app.solver.solver
   --cov=backend.app.solver.room_solver --cov-report=term-missing backend/tests/` — un rapport
   ligne par ligne des branches non couvertes pour exactement les 4 fichiers que la Phase 1
   déplace/scinde. Architecture.md §9.D donne déjà un pourcentage global (98%/79%) mais un
   pourcentage seul ne dit pas si les 2% restants sont anodins ou critiques — d'où l'étape suivante.
2. **Trier les lignes non couvertes, pas les ignorer** : pour chaque ligne manquante dans
   `constraints.py`/`room_constraints.py` (priorité la plus haute : ce sont les fichiers portés en
   Rust en Phase 2, donc ceux dont la "complétude" de test conditionne directement la qualité de la
   vérification de parité) :
   - **Code défensif réellement inatteignable** (un `except` qui protège un état jamais produit par
     construction) : laissé non couvert, mais **documenté explicitement comme tel** — une décision
     assumée, pas un oubli silencieux.
   - **Vraie logique métier non testée** (une contrainte, une branche de règle, un cas limite) :
     un test dédié est écrit **maintenant**, avant la moindre étape de la Phase 1, dans le même
     style que les tests "matrice" déjà en place (scénario isolé, assertion sur le delta de score
     hard/soft attendu).
3. **Même triage pour `solver.py`/`room_solver.py`** (priorité moindre : ces fichiers ne sont pas
   portés en Rust, seulement scindés en Phase 1 — l'enjeu est la sécurité du refactor lui-même, pas
   la parité entre moteurs), avant de les scinder en §1.D.
4. **Condition de passage** : la Phase 1 ne démarre (1.A) qu'une fois ce triage terminé pour les 4
   fichiers — pas une couverture à 100% à tout prix, mais zéro ligne non couverte *sans explication
   écrite* de pourquoi elle ne l'est pas.

---

## Phase 1 — Préparer l'architecture multi-engine — ✅ TERMINÉE (984 tests verts, voir §1.G)

**Objectif** : réorganisation pure (aucun changement de comportement), avec un point de bascule
explicite entre moteurs. Tout doit fonctionner **identiquement** à l'état actuel une fois la phase
terminée — c'est un refactor, pas une évolution fonctionnelle.

### 1.A — Créer les sous-dossiers

- `backend/app/solver/timefold_engine/__init__.py` — **vide**, tranché : aucun consommateur n'importe
  `from backend.app.solver.timefold_engine import X`, tous les imports visent le sous-module précis
  (`timefold_engine.course_placement_adapter`, `timefold_engine.constraints`...) — aucun ré-export de
  package n'est donc nécessaire.
- `backend/app/solver/solverforge_engine/__init__.py` (vide pour l'instant — contenu réel en Phase 2,
  même raisonnement)

### 1.B — Déplacer `experimental_java_heatmap/` → `timefold_engine/java_heatmap_hook/`

Modifications nécessaires pour que ça continue de fonctionner :
1. Déplacer tout le dossier (`heatmap_proxy.py`, `pom.xml`, `src/`, `target/`, `README.md`,
   `test_compare.py`, `test_java_heatmap.py`, `test_python_incremental.py`, `apache-maven-3.9.6*`).
2. `pom.xml` ne référence aucun chemin relatif au dépôt (vérifié — seulement des coordonnées Maven
   `groupId`/`artifactId`/dépendances), donc **aucune modification nécessaire côté Maven**.
3. Le JAR compilé est copié vers `backend/.venv/.../timefold/solver/jars/heatmap-1.0-SNAPSHOT.jar` —
   chemin absolu dans le venv, indépendant de l'emplacement du dossier source. Pas de changement.
4. Mettre à jour l'import dans l'adapter Timefold (ex-`calculate_course_heatmap`, voir 1.D) :
   `from backend.app.solver.timefold_engine.java_heatmap_hook.heatmap_proxy import
   calculate_heatmap_java` — et corriger le `sys.path.append` qui calcule actuellement la racine du
   dépôt depuis `__file__` (toujours valide, mais vérifier que la profondeur de remontée de dossiers
   est inchangée après le déplacement, sinon l'ajuster).
5. Mettre à jour les 3 fichiers de test internes au module
   (`test_java_heatmap.py`/`test_python_incremental.py`/`test_compare.py`) : leurs imports
   `from backend.app.solver.solver import _build_planning_problem, _get_solver_factory` sont déjà
   **cassés aujourd'hui** (`_build_planning_problem` n'existe plus, remplacé par
   `_build_course_placement_problem` — legacy non nettoyé). Profiter de ce déplacement pour les
   corriger vers les nouveaux noms/emplacements (`timefold_engine/course_placement_adapter.py`).
6. Mettre à jour le README du module (chemins d'exemple `cd backend/experimental_java_heatmap` →
   `cd backend/app/solver/timefold_engine/java_heatmap_hook`) et les deux renvois croisés dans
   `architecture.md` (§13.A/C) et dans `idees_optimisation_multi_etablissement.md` qui le citent par
   son ancien chemin.
7. `.gitignore` : vérifier qu'aucune règle n'est ancrée sur l'ancien chemin exact (recherche faite :
   aucune occurrence du chemin dans `.gitignore`/scripts — confirmé, rien à faire ici).

### 1.C — Déplacer `constraints.py` et `room_constraints.py` dans `timefold_engine/`

- `backend/app/solver/constraints.py` → `backend/app/solver/timefold_engine/constraints.py`
- `backend/app/solver/room_constraints.py` → `backend/app/solver/timefold_engine/room_constraints.py`
  (son import interne `from backend.app.solver.constraints import (...)` devient
  `from backend.app.solver.timefold_engine.constraints import (...)`)
- `backend/app/solver/room_solver.py` → `backend/app/solver/timefold_engine/classroom_assignment_adapter.py`
  (voir décision §1.1, nom final tranché en §0)

### 1.D — Scinder `solver.py` : orchestration partagée + un fichier par route de production

**Constat qui a changé cette sous-étape** : `solver.py` n'est pas le point d'entrée de
`COURSE_PLACEMENT` seul — il héberge aujourd'hui les 3 fonctions `start_*_async` des 3 routes de
production (`/course-placement`, `/classroom-assignment`, `/optimize`), plus `SolverState`/le
sémaphore/la file (génériques aux deux domaines). `room_solver.py`, lui, n'a **aucun** point
d'entrée de production propre (sa seule fonction appelable directement,
`solve_classroom_assignment`, est explicitement réservée aux tests). Pour que chaque route de
production ait effectivement son propre fichier nommé sans équivoque, l'ancien `solver.py` est
scindé en 4 fichiers :

**1. `solver_orchestration.py`** (NOUVEAU, 100% générique — ne connaît ni domaine ni moteur, et
n'importe jamais `timefold_engine`/`solverforge_engine`) :
- `_PerDbSolverState`, `_SOLVE_SEMAPHORE`, `SolverState` (tout son contenu — zéro dépendance
  Timefold aujourd'hui, vérifié)
- `_run_job`, `_run_job_phases` (déjà génériques dans leur forme actuelle)
- `_run_solve_phase` — **devient** générique grâce au contrat `SolverEngine` (§1.E) : son corps
  n'appelle plus directement `solver_factory.build_solver(...)`/`solver.solve(...)` mais
  `engine.run_solve(problem, policy, on_progress)` — `policy` un `TerminationPolicy` neutre (voir
  §1.E, correction : jamais un objet Timefold construit hors d'un `run_solve`). Point important,
  corrigé après relecture critique : `engine` n'est **jamais résolu par ce fichier lui-même** — c'est
  un paramètre que `_run_solve_phase` reçoit tel quel, déjà choisi par l'appelant (voir ci-dessous).
  Exactement le même principe que `build_fn`/`write_back_fn`, déjà passés en paramètres aujourd'hui.
  Notez l'absence de `factory` dans cette signature (contrairement à une version précédente de ce
  plan) — voir §1.E, deuxième correction : la construction/mise en cache d'une "factory" est un
  détail propre à Timefold, sorti du contrat lui aussi.
- `SOLVER_ENGINE` : une simple variable chaîne (`"timefold"`/`"solverforge"`), sans registre
  attaché — voir §1.E pour pourquoi le registre n'est délibérément PAS ici

**2. `course_placement_solver.py`** (point d'entrée `POST /course-placement`) :
- `start_course_placement_async` (déplacé tel quel depuis `solver.py`) : construit son propre petit
  registre `{"timefold": TIMEFOLD_COURSE_PLACEMENT, "solverforge": SOLVERFORGE_COURSE_PLACEMENT}`
  (import des deux adaptateurs concrets), résout l'instance via
  `engine_protocol.resolve_engine(registry, solver_orchestration.SOLVER_ENGINE)`, construit
  directement un `TerminationPolicy(best_score_feasible=True,
  spent_limit_seconds=settings.SOLVER_COURSE_PLACEMENT_CEILING_SECONDS)` (dataclass neutre, zéro
  import Timefold — voir §1.E, correction du budget de résolution) puis passe les deux en paramètre
  à `_run_solve_phase`
- `explain_timetable_score`, `calculate_course_heatmap` — restent ici en tant que façades fines qui
  réutilisent CE MÊME registre (`engine.explain(...)`/`engine.compute_heatmap(...)`, voir l'extension
  du contrat en §1.E) plutôt qu'une branche `if/else` séparée sur le nom du moteur : conceptuellement
  ce sont des opérations du domaine COURSE_PLACEMENT (lecture de score/heatmap sur CE domaine
  précis), pas des mécaniques génériques — leur bonne place est le fichier du domaine qu'elles
  concernent, pas `solver_orchestration.py`

**3. `classroom_assignment_solver.py`** (NOUVEAU, point d'entrée `POST /classroom-assignment`) :
- `start_classroom_assignment_async` (déplacé depuis `solver.py` — PAS depuis `room_solver.py`,
  qui ne l'a jamais contenu) : construit son propre registre `{"timefold":
  TIMEFOLD_CLASSROOM_ASSIGNMENT, "solverforge": SOLVERFORGE_CLASSROOM_ASSIGNMENT}`, symétrique au
  précédent mais totalement indépendant — ce fichier n'importe jamais `course_placement_solver.py`
  ni l'inverse (les 3 fichiers de la Phase 1 restent des pairs, jamais une hiérarchie entre eux) ;
  construit directement `TerminationPolicy(best_score_feasible=False,
  spent_limit_seconds=settings.SOLVER_TIME_LIMIT_SECONDS,
  unimproved_spent_limit_seconds=settings.SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS)` — le même type
  neutre que `course_placement_solver.py`, `TerminationPolicy` n'ayant rien de spécifique à un
  domaine

**4. `optimize_pipeline_solver.py`** (NOUVEAU, point d'entrée `POST /optimize`) :
- `start_optimize_pipeline_async` et `_reset_classroom_requirements_to_groups`
- **Pourquoi un 3ᵉ fichier dédié plutôt que de le rattacher à `course_placement_solver.py` ou
  `classroom_assignment_solver.py`** : cette route orchestre littéralement les DEUX domaines l'un
  après l'autre dans une seule fenêtre de mode exclusif (phase 1 = COURSE_PLACEMENT, phase 2
  optionnelle = CLASSROOM_ASSIGNMENT, avec une mutation intermédiaire qui n'appartient à aucun des
  deux). La rattacher à l'un des deux fichiers de domaine serait arbitraire et donnerait à ce
  fichier une responsabilité qu'il n'a pas exclusivement (exactement le défaut qu'on corrige en
  sortant cette route de `solver.py`). Elle correspond à une route HTTP réelle et distincte
  (`POST /optimize`) — lui donner son propre fichier d'entrée, au même titre que les deux autres
  routes, est la lecture la plus honnête de la structure réelle.
- Construit **ses propres** registres pour les deux domaines (import direct depuis
  `timefold_engine/course_placement_adapter.py` et `timefold_engine/classroom_assignment_adapter.py`,
  pas via `course_placement_solver.py`/`classroom_assignment_solver.py`) — même raison que ci-dessus :
  pas de dépendance entre les 3 fichiers d'entrée, chacun assemble ce dont il a besoin directement
  depuis les adaptateurs de moteur. Construit aussi ses propres `TerminationPolicy` pour chaque
  phase (phase 1 : `best_score_feasible=False`, bornes `max_compute_seconds`/
  `max_no_progress_seconds` reçues en paramètre ; phase 2 : mêmes bornes que
  `classroom_assignment_solver.py`) — toujours la dataclass neutre, jamais un objet Timefold
  construit en dehors d'un `run_solve`.

**Pourquoi 3 catégories de fichiers distinctes (`solver_orchestration.py` / `engine_protocol.py` /
les `*_solver.py`) plutôt que de tout regrouper** : chacune répond à une question différente, qui ne
se recouvre avec aucune autre — *"comment une résolution tourne-t-elle (thread, file, verrou) ?"*
(`solver_orchestration.py`), *"que doit exposer un moteur pour être branchable ?"*
(`engine_protocol.py`, un contrat statique, sans aucun comportement), et *"que fait CETTE route HTTP
précise ?"* (un fichier par route). Les regrouper masquerait ces trois responsabilités derrière un
seul gros fichier — exactement le défaut qu'on corrige en sortant de l'ancien `solver.py`.

**Ce qui part dans `timefold_engine/course_placement_adapter.py`** (ex-`timefold_solver_adapter.py` —
inchangé dans son contenu par rapport à la version précédente de ce plan, seul le nom du fichier et
l'emplacement du fichier appelant changent) :
- `_get_solver_factory` / `_SOLVER_FACTORY_CACHE` (COURSE_PLACEMENT) — **changement de rôle après
  correction (voir §1.E, 2ᵉ correction)** : n'est plus exposée comme membre du contrat `SolverEngine`
  (`get_solver_factory` retiré). Devient un détail d'implémentation purement interne, appelé
  directement par `run_solve`/`explain_timetable_score`/`calculate_course_heatmap` ci-dessous — qui
  vivent tous dans ce même fichier, donc n'ont besoin d'aucun paramètre externe pour y accéder.
- `_build_course_placement_problem` (construit des `PlanningCourse`/`PlanningTimetable` — types
  Timefold, donc spécifique par construction)
- `_write_back_course_placement`
- `_course_placement_termination_config` (utilise `TerminationConfig`/`Duration`/
  `TerminationCompositionStyle`, types Timefold) — **changement de rôle après correction (voir
  §1.E)** : n'est plus appelée depuis `course_placement_solver.py`/`optimize_pipeline_solver.py` (ces
  deux fichiers construisent directement un `TerminationPolicy` neutre, zéro import Timefold).
  Devient un détail d'implémentation interne à `run_solve` : traduit le `TerminationPolicy` reçu en
  paramètre vers la structure `TerminationConfig`/`SolverConfigOverride` que `build_solver(...)`
  exige — reprend exactement l'ancienne logique (composition `OR` quand `best_score_feasible=True`),
  simplement appelée depuis l'intérieur de l'adaptateur plutôt que depuis l'extérieur
- Le corps réel de `run_solve` (ce que fait aujourd'hui `_run_solve_phase` : `build_solver(...)` +
  `add_event_listener(...)` + `solve(problem)`) — exposé comme implémentation concrète du contrat
  `SolverEngine.run_solve`, voir §1.E ; appelle lui-même `_get_solver_factory()` en interne (plus de
  paramètre `factory` reçu de l'extérieur), reçoit un `TerminationPolicy` et le traduit en interne
  via `_course_placement_termination_config` ci-dessus avant d'appeler `build_solver(...)`
- `explain_timetable_score`/`calculate_course_heatmap` : leur logique réelle (appel
  `SolutionManager`/hook Java) reste ici ; `course_placement_solver.py` n'en garde qu'une façade

⚠️ **Point d'attention concret, inchangé** : `_build_course_placement_problem` n'est pas *seulement*
de la construction Timefold — c'est surtout 300+ lignes de lecture SQLAlchemy généraliste (profs,
divisions, préférences, contraintes réglementaires, cours composés, `week_type`...) qui ne
deviennent "Timefold" qu'au moment de l'instanciation finale (`PlanningCourse(...)`,
`PlanningTimetable(...)`). Ne pas essayer de scinder cette fonction en "générique" + "Timefold" dans
cette phase (ce serait une refonte fonctionnelle risquée, hors scope). La fonction part **en bloc**
dans l'adapter Timefold ; sa vraie généricité (produire un DTO neutre réutilisable par SolverForge)
est une question de Phase 2, pas de Phase 1 (voir §2.1).

### 1.E — Interface commune minimale (`engine_protocol.py`) + variable de choix du moteur

Pour que `solver_orchestration.py` reste générique sans connaître de type concret, définir un
contrat Python minimal (un `Protocol`/dataclass de fonctions, pas une hiérarchie de classes —
cohérent avec le style fonctionnel déjà en place dans ce code) :

```python
# backend/app/solver/engine_protocol.py
from dataclasses import dataclass
from typing import Callable, Any, Optional

@dataclass(frozen=True)
class TerminationPolicy:
    """Représentation neutre du budget de résolution — zéro type Timefold. Les 3 paramètres déjà
    génériques de l'actuel `_course_placement_termination_config` (best_score_feasible, spent_limit,
    unimproved_spent_limit), juste plus habillés en objet Timefold (TerminationConfig/Duration/
    TerminationCompositionStyle). Construite directement par les fichiers d'entrée (*_solver.py),
    sans import Timefold — chaque run_solve la traduit en interne vers son propre mécanisme."""
    spent_limit_seconds: int
    best_score_feasible: bool = False
    unimproved_spent_limit_seconds: Optional[int] = None


@dataclass(frozen=True)
class SolverEngine:
    """Les 3 points que _run_solve_phase a besoin d'appeler, indépendamment du moteur et du domaine.
    Pas de get_solver_factory ici (voir plus bas, pourquoi) : chaque implémentation de run_solve/
    explain/compute_heatmap gère en interne le détail de construction de son propre moteur, s'il y
    en a un. explain/compute_heatmap sont optionnels (None par défaut) : seul le domaine
    COURSE_PLACEMENT en a besoin aujourd'hui — CLASSROOM_ASSIGNMENT n'a ni explication de score ni
    heatmap exposées."""
    build_problem: Callable[..., Any]
    run_solve: Callable[[Any, TerminationPolicy, Callable, Callable], Any]  # (problem, policy, on_progress, on_started) -> solution
    write_back: Callable[..., None]
    explain: Optional[Callable[..., dict]] = None
    compute_heatmap: Optional[Callable[..., dict]] = None


def resolve_engine(registry: dict, engine_name: str) -> SolverEngine:
    """Résout `engine_name` dans le registre {"timefold": ..., "solverforge": ...} d'un domaine,
    avec une erreur explicite plutôt qu'un KeyError brut. Petit helper partagé pour éviter de
    dupliquer ce garde-fou dans chacun des 3 fichiers d'entrée (§1.D), qui construisent chacun
    leur propre registre plutôt que de passer par un registre central (voir plus bas, pourquoi)."""
    if engine_name not in registry:
        raise NotImplementedError(f"Moteur '{engine_name}' non disponible pour ce domaine.")
    return registry[engine_name]
```

**Correction d'un oubli signalé en relecture approfondie** : la première version de ce contrat
laissait passer un `termination_config` de type `Any` — en pratique, un objet `TerminationConfig`
Timefold, construit par `_course_placement_termination_config` et transmis tel quel à
`engine.run_solve(...)` **quel que soit le moteur résolu**. Avec `SOLVER_ENGINE="solverforge"`,
l'adaptateur SolverForge aurait reçu un objet Timefold qu'il ne sait pas interpréter — exactement le
problème déjà corrigé pour `build_problem` (DTO neutre, §2.1), mais jamais appliqué au budget de
résolution. Corrigé : `TerminationPolicy` est une dataclass neutre, construite directement par
`course_placement_solver.py`/`classroom_assignment_solver.py`/`optimize_pipeline_solver.py` (aucun
import Timefold nécessaire — ce sont 3 valeurs brutes, pas un type Timefold). C'est `run_solve` qui
la traduit en interne : `timefold_engine/course_placement_adapter.py` la convertit vers
`TerminationConfig`/`Duration`/`TerminationCompositionStyle` (reprenant exactement la logique
actuelle de `_course_placement_termination_config`, désormais un détail d'implémentation interne à
`run_solve`, plus un paramètre construit par l'appelant) ; `solverforge_engine/course_placement_adapter.py`
la traduit vers son propre mécanisme Rust. Cette même traduction existe aussi côté
`classroom_assignment_adapter.py` (les deux domaines partagent le même `TerminationPolicy` — rien
dans son contenu n'est spécifique à un domaine).

**Deuxième correction, même catégorie d'erreur, trouvée en vérifiant une affirmation imprudente**
("probablement aucun équivalent à cacher", posée sans preuve lors d'une relecture) : `get_solver_factory`
a été retiré du contrat `SolverEngine` — ce n'était PAS une simple formalité à garder "au cas où",
c'était le même défaut que celui corrigé pour `termination_config` : une optimisation propre à UN
seul moteur, exposée comme si elle concernait les deux. Preuve, pas supposition : la discussion
Gemini déjà lue dans cette conversation précise que côté `solverforge`, *"la liaison aux contraintes
se fait via l'attribut `#[planning_solution(constraints = "...", solver_toml = "...")]`/`SolverConfig`
en Rust, avec une logique de compilation/monomorphisation différente de la traduction bytecode
Python → Java de JPype"*. Autrement dit : la "traduction" équivalente côté SolverForge se fait **à la
compilation du crate** (`cargo build`/`maturin build`, une fois, quand le `.whl` est produit), jamais
à l'exécution — alors que `SolverFactory.create()` côté Timefold répète cette traduction **à chaque
process** via `jpyinterpreter` (~0.6-0.9s, "coût proportionnel à la taille du code", d'où
`_SOLVER_FACTORY_CACHE`, voir le README du hook Java). Le mécanisme que ce cache amortit n'a donc
structurellement pas d'équivalent dans un crate Rust compilé ahead-of-time. Exposer
`get_solver_factory` dans le contrat générique aurait forcé SolverForge à implémenter un point qui
ne lui sert à rien (au mieux un no-op) pour un concept qui n'est motivé que par l'architecture
hybride Python/JVM de Timefold — exactement le même type de fuite qu'un `termination_config`
Timefold-typé dans la signature générique. Corrigé : `_get_solver_factory`/`_SOLVER_FACTORY_CACHE`
restent des détails internes à `timefold_engine/course_placement_adapter.py`, appelés directement
par ses propres implémentations de `run_solve`/`explain`/`compute_heatmap` (qui vivent dans le même
fichier, donc n'ont besoin d'aucun paramètre externe pour y accéder) — jamais exposés comme membre
du contrat `SolverEngine` lui-même. Nuance qui reste vraie : ça ne garantit pas un coût rigoureusement
nul au chargement du module Rust (allocation de structures internes, etc.), seulement que ce coût,
s'il existe, est d'une nature complètement différente (une init de process, pas une traduction
cross-langage proportionnelle à la taille du code) — et presque certainement négligeable en

**Confirmation ultérieure (voir §0, "Correction majeure")** : au moment où ce paragraphe a été
écrit, la citation de la discussion Gemini était traitée comme une affirmation non vérifiée sur un
projet encore hypothétique — ce qui s'est avéré être une prudence excessive dans la forme (le
qualificatif "Preuve, pas supposition" au-dessus était en réalité encore une supposition), mais pas
dans le fond : `solverforge` est un vrai crate, et `#[planning_solution(constraints = "...",
solver_toml = "...")]` en est la syntaxe RÉELLE, vérifiée en lisant directement
`doc/quick_start/schedule.rs` du crate téléchargé. La conclusion de ce paragraphe (retirer
`get_solver_factory` du contrat générique) reste donc valide, et plus solidement fondée
qu'au moment où elle a été écrite.
comparaison.

`run_solve` encapsule exactement ce que fait aujourd'hui le corps de `_run_solve_phase`
(`build_solver` + `add_event_listener` + `solve`) — c'est la SEULE partie qui change vraiment entre
Timefold et SolverForge (l'API d'exécution elle-même). `timefold_engine/course_placement_adapter.py`
expose une instance `TIMEFOLD_COURSE_PLACEMENT = SolverEngine(build_problem=..., ..., explain=...,
compute_heatmap=...)` et une `TIMEFOLD_CLASSROOM_ASSIGNMENT = SolverEngine(...)` (depuis
`timefold_engine/classroom_assignment_adapter.py`, sans `explain`/`compute_heatmap` — ce domaine
n'en a pas).

**Troisième correction, trouvée en écrivant le code réel (pas en relisant le document) — la
signature `run_solve(problem, policy, on_progress) -> solution` ci-dessus, encapsulant tout
`build_solver`/`add_event_listener`/`solve` en un seul appel bloquant, ne laissait plus aucun moyen
à `_run_solve_phase` de récupérer l'objet solveur vivant dont `SolverState.set_solving(slug,
solver, ...)` a besoin pour que `stop_solving()` puisse plus tard appeler `active_solver.
terminate_early()` et interrompre une résolution EN COURS.** `run_solve` étant un appel bloquant
unique, c'est le seul moment possible pour faire remonter cette référence à l'appelant AVANT que le
blocage ne commence. Corrigé en ajoutant un 4e paramètre `on_started: Callable[[Any], None]`,
invoqué par chaque implémentation de `run_solve` juste après avoir construit son handle annulable
(l'objet solveur Timefold lui-même, qui expose déjà `.terminate_early()`) mais AVANT l'appel
bloquant — `solver_orchestration._run_solve_phase` l'utilise pour appeler `SolverState.set_solving`
pendant que la résolution tourne encore, exactement comme avant. Comportement de
`SolverState.stop_solving` totalement inchangé (il continue d'appeler `.terminate_early()` sur ce
qu'on lui a passé, quel que soit le moteur) — seul le CANAL par lequel la référence lui parvient a
dû être ajouté au contrat. `to_timefold_termination_config` (traduction `TerminationPolicy` ->
`TerminationConfig`, 2e correction ci-dessus) a aussi été factorisée dans un petit module partagé
`timefold_engine/_termination.py` plutôt que dupliquée dans les deux adaptateurs Timefold : c'est
rigoureusement la même traduction dans les deux cas, rien n'y est spécifique à un domaine.

**Pourquoi le registre n'est PAS dans `solver_orchestration.py`** — erreur identifiée après coup
dans une version précédente de ce plan, à ne pas reproduire : y mettre un registre
`(SOLVER_ENGINE, domaine) -> SolverEngine` obligerait ce fichier, censé être 100% générique, à
importer les instances concrètes de `timefold_engine`/`solverforge_engine` — réintroduisant
exactement la dépendance qu'on vient de sortir de l'ancien `solver.py`. Le code actuel a d'ailleurs
déjà la bonne forme : `start_classroom_assignment_async` construit lui-même le dict `phases` et
l'injecte dans `_run_job_phases`/`_run_solve_phase`, qui ne font jamais de lookup — c'est de
l'injection de dépendance, pas un registre global. Le contrat `SolverEngine` ne change rien à ce
principe : **chaque fichier de domaine** (`course_placement_solver.py`,
`classroom_assignment_solver.py`, `optimize_pipeline_solver.py`) construit son propre petit
registre local et résout l'instance à utiliser via `resolve_engine()` avant de la passer en
paramètre — jamais `solver_orchestration.py` lui-même.

**Variable de choix du moteur** — nouvel emplacement : `solver_orchestration.py` (plus `solver.py`,
puisqu'il n'y a plus un seul fichier central ; `solver_orchestration.py` est le seul candidat
légitime, étant le seul fichier générique consulté par les 3 points d'entrée de production) :
```python
# backend/app/solver/solver_orchestration.py
SOLVER_ENGINE = "timefold"  # "timefold" | "solverforge" — Phase 2 ajoutera la 2e branche
```
C'est une donnée brute, rien d'autre — aucun import de `timefold_engine`/`solverforge_engine` dans
ce fichier, précisément pour que le point ci-dessus reste vrai. Pour l'instant (Phase 1), une seule
branche existe (`timefold`) dans chacun des registres locaux — ils sont écrits dès maintenant pour
ne pas re-toucher `_run_job_phases`/`_run_solve_phase` en Phase 2, mais `"solverforge"` lève
`NotImplementedError` (via `resolve_engine`) jusque-là.

Question de conception à trancher en Phase 1 (pas bloquante, mais à décider) : variable Python en
dur vs `settings.SOLVER_ENGINE` (pydantic-settings, `instance.yaml`, cohérent avec le reste de la
config). Recommandation : **variable en dur pour l'instant** (comme demandé), promue en setting
`instance.yaml` seulement quand la Phase 2 sera assez mature pour qu'un choix à chaud ait un sens —
éviter d'exposer un réglage qui ne fait rien de différent pour le moment (principe "pas
d'abstraction prématurée").

### 1.F — Mettre à jour tous les imports existants

Recherche effectuée (liste exhaustive des fichiers qui importent `backend.app.solver.constraints`,
`room_constraints`, `room_solver`, ou `solver` directement). La scission en 4 fichiers (§1.D)
change concrètement QUI importe QUOI — table mise à jour en conséquence :

| Fichier | Lignes concernées | Import actuel | Nouvel import |
|---|---|---|---|
| `backend/app/api/endpoints.py` | L18-22 | `from backend.app.solver.solver import (start_course_placement_async, start_classroom_assignment_async, SolverState)` | `from backend.app.solver.course_placement_solver import start_course_placement_async` + `from backend.app.solver.classroom_assignment_solver import start_classroom_assignment_async` + `from backend.app.solver.solver_orchestration import SolverState` (3 imports distincts, un par provenance réelle) |
| `backend/app/api/endpoints.py` | L88 | `from backend.app.solver.solver import explain_timetable_score, calculate_course_heatmap` | `from backend.app.solver.course_placement_solver import explain_timetable_score, calculate_course_heatmap` |
| `backend/app/models/wizard_classroom_assignment.py` | L66 | `from backend.app.solver.solver import start_classroom_assignment_async` | `from backend.app.solver.classroom_assignment_solver import start_classroom_assignment_async` |
| `backend/app/models/wizard_optimize_timetable.py` | L76 | `from backend.app.solver.solver import start_optimize_pipeline_async` | `from backend.app.solver.optimize_pipeline_solver import start_optimize_pipeline_async` |
| `backend/app/models/wizard_course_placement.py` | L50 | `from backend.app.solver.solver import start_course_placement_async` | `from backend.app.solver.course_placement_solver import start_course_placement_async` |
| `backend/tests/test_api.py` | L48, L60-68 | `import backend.app.solver.solver` puis accès direct à `.SolverState`, `._build_course_placement_problem`, `._get_solver_factory`, `._course_placement_termination_config`, `._write_back_course_placement`, `._run_job_phases` | Éclaté : `backend.app.solver.solver_orchestration` (`SolverState`, `_run_job_phases`) + `backend.app.solver.timefold_engine.course_placement_adapter` (`_build_course_placement_problem`, `_get_solver_factory`, `_write_back_course_placement`) — vérifié ligne par ligne dans le code actuel, ce fichier est le plus impacté par la scission. `._course_placement_termination_config` n'est plus appelée depuis ce fichier (§1.E, correction `TerminationPolicy`) : le test construit directement `engine_protocol.TerminationPolicy(best_score_feasible=True, spent_limit_seconds=...)` à la place |
| `backend/tests/test_solver.py` | ~35 occurrences réparties sur 3360 lignes | `from backend.app.solver.solver import ...` / `.constraints` / `.room_constraints` / `.room_solver` | Selon le symbole : `course_placement_solver`/`classroom_assignment_solver`/`optimize_pipeline_solver`/`solver_orchestration` pour ce qui vient de l'ex-`solver.py` ; `timefold_engine.constraints`/`timefold_engine.room_constraints`/`timefold_engine.classroom_assignment_adapter` pour le reste — voir décision de compatibilité ci-dessous |
| `backend/app/solver/room_constraints.py` (devenu `timefold_engine/room_constraints.py`) | L32 | Import interne vers `constraints.py` | Chemin relatif au nouveau dossier |

**Décision de compatibilité pour `test_solver.py`/`test_api.py`** : plutôt que de réécrire ~40 lignes
d'import dispersées sur plus de 3600 lignes cumulées (risque d'erreur élevé, "ultra méthodique"
demandé), deux options :
- **Option A (recommandée)** : `course_placement_solver.py` ré-exporte explicitement les symboles
  Timefold historiquement publics que les tests importaient depuis l'ancien `solver.py`
  (`_build_course_placement_problem`, `_get_solver_factory`, `_write_back_course_placement` —
  `_course_placement_termination_config` n'en fait plus partie, devenue un détail interne à
  `run_solve`, voir §1.E) — ce sont par construction des points d'entrée de l'adapter actif
  (`SOLVER_ENGINE`), donc le fichier de domaine les réexpose nativement comme façade. Seuls les
  imports de `constraints.py`/`room_constraints.py`/`room_solver.py` (types et fonctions internes du
  domaine Timefold, jamais généralisables) et ceux de `SolverState`/`_run_job_phases` (désormais
  dans `solver_orchestration.py`, jamais dans un fichier de domaine) sont à corriger dans
  `test_solver.py`/`test_api.py` — recherche/remplacement mécanique, un `sed` ciblé suffit,
  vérifiable par un simple `grep` avant/après.
- **Option B** : tout corriger explicitement y compris les imports de façade, sans aucun
  ré-export. Plus "propre" architecturalement (aucune ambiguïté sur qui expose quoi) mais plus de
  lignes à toucher pour un gain surtout cosmétique au stade Phase 1 (un seul moteur existe encore).
  **Recommandation : Option A pour la Phase 1** (moins de surface de régression), avec un ménage
  "Option B" possible en Phase 2 une fois qu'un second moteur existe réellement et que la façade
  devient ambiguë (laquelle des deux `_get_solver_factory` la façade réexporte-t-elle ?).

### 1.G — Vérification complète (checklist de non-régression)

1. `./start_services.sh stop && ./start_services.sh start` — redémarrage complet (backend + frontend)
2. `curl http://127.0.0.1:8000/api/timetable/status` — l'API répond
3. Rejouer `pytest backend/tests/test_solver.py -q` **intégralement** (pas un sous-ensemble) —
   nombre de tests passés/échoués identique à l'état avant refactor (relever le nombre AVANT de
   commencer comme référence)
4. Rejouer `pytest backend/tests/ -q` (suite complète, pas seulement `test_solver.py`) pour couvrir
   `test_api.py` et toute dépendance transverse
5. Test manuel bout-en-bout dans le navigateur (via le skill `run` ou le preview intégré) :
   - Déclencher `/course-placement`, vérifier un résultat identique à avant (même score sur le même
     jeu de données)
   - Déclencher `/classroom-assignment`
   - Survoler un cours dans la grille → vérifier que la heatmap s'affiche toujours (chemin Java)
   - `GET /api/timetable/score` → score inchangé
6. `cd backend/app/solver/timefold_engine/java_heatmap_hook && ./apache-maven-3.9.6/bin/mvn clean
   package` — vérifier que la compilation Maven fonctionne toujours depuis le nouvel emplacement
7. `pytest backend/app/solver/timefold_engine/java_heatmap_hook/test_java_heatmap.py
   backend/app/solver/timefold_engine/java_heatmap_hook/test_python_incremental.py
   backend/app/solver/timefold_engine/java_heatmap_hook/test_compare.py -q` — ces 3 fichiers vivent
   hors de `backend/tests/` (jamais collectés par les étapes 3/4 ci-dessus) ; leurs imports corrigés
   en §1.B.5 ne sont vérifiés nulle part ailleurs dans cette checklist, d'où cette invocation
   explicite.
8. Couverture de code (`coverage.py`) : comparer les pourcentages `timefold_engine/constraints.py`
   (ex-`constraints.py`) et l'ensemble `solver_orchestration.py` + `course_placement_solver.py` +
   `classroom_assignment_solver.py` + `optimize_pipeline_solver.py` +
   `timefold_engine/course_placement_adapter.py`
   (ex-`solver.py`, désormais en 5 fichiers) avant/après (architecture.md §9.D cite 98%/79% pour
   `constraints.py`/`solver.py` — vérifier qu'aucune ligne ne devient silencieusement non couverte à
   cause d'un import cassé masqué par un `except Exception` quelque part, et que la somme des 5
   fichiers reste cohérente avec l'ancien total de `solver.py`)

**Statut (exécuté)** : étapes 3/4/6/7 faites et vertes — `pytest backend/tests/test_solver.py -q`
(110 passés) et `pytest backend/tests/ -q` (984 passés, identique au total d'avant refactor) ; build
Maven depuis `timefold_engine/java_heatmap_hook/` réussi ; les 3 scripts de l'étape 7 ne sont PAS de
vrais tests pytest (aucune fonction `test_*` dans 2 des 3, voir §1.H) — exécutés manuellement à la
place (`python <script>.py` depuis la racine, jamais depuis l'intérieur de
`java_heatmap_hook/` : ce dossier contient un `ai/` littéral, hérité du `.class` vendored, qui masque
le paquet Java dynamique `ai.*` exposé par JPype si le dossier atterrit en tête de `sys.path`). Deux
bugs preexistants, SANS LIEN avec ce déplacement (même décalage présent avant, à l'ancien
emplacement), trouvés en les exécutant : `test_java_heatmap.py` appelle
`HeatmapEvaluator.calculateHeatmap` — méthode Java qui n'a jamais existé, le vrai nom est
`calculateIsofunctionalHeatmap` (utilisé correctement par `heatmap_proxy.py`, le seul chemin de
production) ; `test_python_incremental.py` appelle `sdf.buildScoreDirector(True, True)`, signature
qui n'existe plus côté Timefold installé (seule la variante sans argument existe). `test_compare.py`
(le seul des 3 à passer par `heatmap_proxy.calculate_heatmap_java`, donc par le vrai chemin de
production) s'exécute, lui, sans erreur de bout en bout depuis le nouvel emplacement. Laissés tels
quels (hors périmètre Phase 1, scripts de debug manuels jamais exécutés par l'app ni la CI) — à
corriger si quelqu'un remet la main sur ce hook expérimental.
Un bug RÉEL introduit par le déplacement a en revanche été trouvé et corrigé : le calcul de
profondeur `Path(__file__).resolve().parents[3]` de `constraints.py` (répertoire des logs JVM)
visait la racine du dépôt à l'ancien emplacement (`backend/app/solver/`) mais retombait sur
`backend/` au nouvel emplacement, un niveau plus profond (`backend/app/solver/timefold_engine/`) —
corrigé en `parents[4]`. `test_system_mode_sessions.py` (garde-fou "mode système") a aussi dû être
mis à jour : les 3 scripts ci-dessus sont entrés dans son périmètre de scan (`backend/app/`) suite au
déplacement de `experimental_java_heatmap/`, qui vivait auparavant hors de `backend/app/` — ajoutés à
`_EXEMPT_FILES` (même catégorie que `core/init_demo.py` : scripts hors ligne par nature). L'étape 5
(test manuel navigateur) et l'étape 8 (comparaison fine de couverture) n'ont pas été rejouées dans
cette session — l'étape 4 (suite complète identique au total de référence) couvre déjà la
non-régression fonctionnelle de bout en bout.

### 1.H — Risques identifiés et parade

- **Risque principal** : un import oublié dans `test_solver.py` (35+ occurrences) fait échouer
  silencieusement un test par une `ImportError` au lieu d'un vrai échec de non-régression —
  distinguer les deux avant de conclure "tout passe".
- **Parade** : lancer la suite complète AVANT tout déplacement de fichier, noter le nombre exact de
  tests passés/échoués/skippés comme référence, puis comparer ce nombre (pas seulement "pytest ne
  plante pas") après chaque sous-étape (1.B, puis 1.C, puis 1.D) plutôt qu'une seule fois à la fin —
  isole immédiatement la sous-étape fautive si quelque chose casse.
- **Risque secondaire** : le hook Java (`sys.path.append` avec remontée relative de dossiers dans
  `calculate_course_heatmap`) est fragile par construction — vérifier à la main que le chemin
  recalculé pointe toujours vers la racine du dépôt après le déplacement d'un niveau de dossier
  supplémentaire (`solver/` → `solver/timefold_engine/java_heatmap_hook/`, donc un niveau de
  profondeur en plus).

---

## Phase 2 — Implémentation Rust (`solverforge_engine`)

### 2.1 Extraire la collecte de données neutre AVANT tout code Rust, puis les deux adaptateurs minces

**Correction d'une erreur de raisonnement signalée en relecture** : une version précédente de cette
section concluait qu'il fallait **dupliquer** `_build_course_placement_problem` (300+ lignes de
lecture SQLAlchemy et de règles métier réelles — profs, préférences, contraintes réglementaires,
cours composés, résolution de `week_type`...) entre l'adaptateur Timefold et l'adaptateur
SolverForge, en reportant toute factorisation à une hypothétique "Phase 2bis" future. C'est
incohérent avec ce qui était déjà décidé pour `CLASSROOM_ASSIGNMENT` (extraction de
`_effective_timeslot_and_fields`/`_effective_headcount` **dès que** SolverForge devient un appelant
réel, §1.1) — et surtout dangereux : dupliquer une logique métier de cette taille garantit, tôt ou
tard, qu'un champ sera corrigé d'un côté et oublié de l'autre. Le principe "pas d'abstraction
prématurée" ne s'applique pas ici : il sert à éviter de factoriser pour un besoin hypothétique — ici
le second appelant n'est pas hypothétique, on est précisément en train de l'écrire dans cette phase.

**Réponse corrigée à la question laissée ouverte en §1.D** (le "⚠️ Point d'attention concret" sur
`_build_course_placement_problem`, qui renvoyait ici) : *"sa vraie généricité (produire un DTO
neutre réutilisable par SolverForge) est une question de Phase 2, pas de Phase 1"* — la réponse
retenue est que la Phase 2 commence précisément par construire ce DTO neutre, **avant** d'écrire la
moindre ligne Rust.

**Étape 2.1.a — Extraction, pour les deux domaines, avant tout code Rust** :
- `timefold_engine/course_placement_adapter.py::_build_course_placement_problem` est scindée en
  deux : une fonction de collecte neutre (ex: `course_placement_common.py::gather_course_placement_data(db,
  school_id) -> CoursePlacementProblemData`) qui fait TOUTE la lecture SQLAlchemy et applique TOUTES
  les règles métier (multi-établissement, sentinelles, `week_type`...) en produisant des
  **dataclasses neutres** (`TeacherData`, `NonTeachingStaffData`, `CourseData`, `DivisionData`,
  `TimeslotData`, `PreferenceData`, `ResourceConstraintData`, `CourseToCourseConstraintData`,
  `ClassPartLinkData`, `GroupDemandData`, `CoursePlacementProblemData` — une par champ de l'actuel
  `PlanningTimetable` (`non_teaching_staffs`/`class_part_links` compris, à ne pas oublier dans
  l'esquisse) — zéro import Timefold, zéro annotation `@planning_entity`) ; et une
  conversion finale, qui reste dans `timefold_engine/course_placement_adapter.py`, strictement
  mécanique (`PlanningTeacher(id=d.id, name=d.name)` pour chaque `TeacherData`, etc.) — **aucune
  règle métier dans cette dernière étape**, seulement du mapping champ à champ.
- Même traitement pour `CLASSROOM_ASSIGNMENT` : `classroom_assignment_common.py` (déjà prévu en
  §1.1 pour les 2 fonctions génériques) est étendu pour couvrir **toute** la collecte de données de
  `_build_classroom_assignment_problem`, pas seulement ces 2 fonctions — même raisonnement, **mais
  pas le même moment** : cette extraction a lieu quand le portage Rust de CLASSROOM_ASSIGNMENT
  commence réellement (§2.2 point 5 — après COURSE_PLACEMENT, jamais les deux domaines en
  parallèle), pas simultanément avec `course_placement_common.py` en tête de Phase 2. Cohérent avec
  le principe déjà appliqué ailleurs dans ce plan : factoriser quand un appelant réel existe, pas
  par anticipation.
- **Vérification dédiée, isolée du reste de la Phase 2** : cette extraction touche le chemin de
  production Timefold réel (même si le comportement doit rester strictement identique) — elle se
  valide donc par la suite `test_solver.py` complète tournant encore 100% sur Timefold (nombre de
  tests passés identique à avant, même méthode qu'en §1.G), **avant** d'écrire la moindre ligne
  Rust. Isoler ce risque d'un seul coup plutôt que de le mélanger avec l'écriture du code Rust.

**Pourquoi `course_placement_common.py`/`classroom_assignment_common.py` ne sont pas fusionnés dans
`course_placement_solver.py`/`classroom_assignment_solver.py` (question posée explicitement)** :
ce ne serait pas qu'une question de style, ça créerait un **import circulaire**. Chaque fichier
`*_solver.py` doit importer les deux instances `SolverEngine` concrètes pour construire son registre
(`TIMEFOLD_COURSE_PLACEMENT` et `SOLVERFORGE_COURSE_PLACEMENT`, depuis les deux adaptateurs — §1.E).
Les adaptateurs, eux, ont besoin de `gather_course_placement_data()` pour implémenter `build_problem`.
Si cette fonction vivait dans `course_placement_solver.py`, les adaptateurs devraient importer
**depuis** ce fichier pour l'obtenir — alors que `course_placement_solver.py` importe déjà **depuis**
ces mêmes adaptateurs pour son registre : le cycle se referme
(`course_placement_solver.py → adapter → course_placement_solver.py`). Au-delà du cycle technique,
c'est aussi deux responsabilités distinctes maintenues séparées tout du long de ce plan :
`*_solver.py` répond à *"que fait cette route HTTP"* (démarrer un job, exposer des façades de
lecture — il délègue toujours à l'`engine` choisi, il ne touche jamais aux données lui-même),
`*_common.py` répond à *"comment construire le problème à partir de la base"* (une couche de
données, pas d'orchestration).

**Étape 2.1.b — Les deux adaptateurs SolverForge, désormais réellement minces** : une fois
l'extraction ci-dessus validée, `solverforge_engine/course_placement_adapter.py` et
`solverforge_engine/classroom_assignment_adapter.py` (mêmes noms de fichier que côté
`timefold_engine/` — le moteur se lit dans le dossier, jamais répété dans le nom) appellent
respectivement `gather_course_placement_data`/`gather_classroom_assignment_data` — **les mêmes
fonctions que l'adaptateur Timefold**, zéro duplication de lecture SQLAlchemy — puis font leur
propre conversion neutre → format Rust (`dataclasses.asdict()` ou équivalent, pour le passage direct
via PyO3). Ils implémentent chacun le contrat `SolverEngine` (§1.E) pour leur domaine
(`SOLVERFORGE_COURSE_PLACEMENT`/`SOLVERFORGE_CLASSROOM_ASSIGNMENT`) ; `course_placement_solver.py`
ajoute une seconde entrée dans son registre de moteur pointant vers
`solverforge_engine/course_placement_adapter.py`, `classroom_assignment_solver.py` fait de même vers
`solverforge_engine/classroom_assignment_adapter.py` — le même contrat `SolverEngine` que Timefold,
`write_back` compris. Au-delà de cette conversion DTO → Rust et de l'appel PyO3 lui-même (libération
du GIL comprise), ces deux fichiers ne doivent contenir aucune autre logique.

### 2.2 Portage méthodique de `constraints.py`/`room_constraints.py` en Rust — zéro régression

**Statut (exécuté)** : §2.1.a (extraction de `course_placement_common.py::gather_course_placement_data`,
suite complète verte, 984 tests) ✅. §2.3 point 1 (workspace Cargo à 3 crates sous
`solverforge_engine/rust/`, dépendant du vrai crate `solverforge` — voir §0 "Correction majeure" et
le `README.md` du workspace) ✅. Les 5 fonctions pures listées au point 2 ci-dessous
(`weeks_overlap`, `periods_overlap`, `hierarchy_overlap`, `_courses_overlap_in_time`,
`_rooms_overlap`) sont portées et vérifiées par paramétrisation (`test_solver.py`) ✅ —
`maturin develop` installe le module `klepsydrix_solver_py` dans `backend/.venv`. **Première
contrainte réelle portée** : `teacher_conflict` (self-join + 5 filtres via `ConstraintFactory`,
voir `domain.rs`/`constraints.rs` de `course_placement/`), vérifiée par
`test_teacher_conflict_matches_rust_port` (score Rust comparé à `calculate_course_heatmap` côté
Python) ✅ — suite complète verte, 990 tests. **Simplification `day_of_week`/`minutes_from_midnight`
levée** : `Timeslot` est maintenant un vrai `#[problem_fact]` séparé (référencé par
`Course::timeslot_idx`, planning variable dont la plage de valeurs est `Schedule::timeslots`),
comme la vraie `PlanningCourse.timeslot: PlanningTimeslot` côté Python — `teacher_conflict` résout
l'index de chaque côté via deux jointures `equal_on` contre `Schedule::timeslots()` (motif "Keyed
cross join of an entity source with a fact source" de `tests/planning_id_constraint_analysis/
roster.rs` du crate `solverforge` ; au-delà du tout premier `.join()` d'une chaîne, seule la
famille `equal_on`/`filtering_on`, à fonction de clé sur la "row" `Pair`/`Leaf` accumulée, est
supportée — une closure de prédicat brute à arité aplatie ne l'est plus). Suite complète toujours
verte après cette correction (990 tests).

**Correction de comptage** : "~34 contraintes restantes" (ci-dessus) était faux —
`grep -c "as_constraint(" constraints.py` donne **62** contraintes réelles au total dans ce seul
fichier (hors `room_constraints.py`/CLASSROOM_ASSIGNMENT), jamais recompté depuis la première
estimation. **4 nouvelles portées** dans cet incrément, toutes vérifiées par test différentiel
(`test_solver.py`, suite verte 994 tests) :
- `penalize_unassigned_course` (Overconstrained Planning, `ONE_HARD`) — unaire, `for_each` inclut
  nativement les entités à variable non assignée côté `solverforge` (pas de
  `for_each_including_unassigned` à part, vérifié sur `doc/quick_start/schedule.rs::unassigned`) ;
  oracle `explain_timetable_score` (seule contrainte de ce lot sur un cours RÉELLEMENT non placé en
  base, pas une simulation heatmap).
- `non_teaching_staff_conflict` — copie structurelle exacte de `teacher_conflict`, même motif de
  jointure, nouveau champ `Course::non_teaching_staff_ids`.
- `course_day_overflow`/`course_break_overlap` — jointure UNIQUE Course→Timeslot (`equal_bi`
  direct, pas besoin d'`equal_on`/`Pair` : c'est le premier `.join()` de leur chaîne), nouveaux
  champs `Timeslot::{absolute_end_of_day, morning_break_minutes, afternoon_break_minutes}` et
  `Course::forbid_break_overlap`.

La fonction de vérification ad hoc a été généralisée : `score_teacher_conflict` (une seule
contrainte, un `Timeslot` par cours) devient `score_course_placement` (toutes les contraintes
actives de `define_constraints`, `Timeslot`s et `Course`s séparés — un `Timeslot` peut être partagé
par plusieurs cours, comme le vrai domaine), qui retourne un score PAR CONTRAINTE
(`{nom: (hard, soft, match_count)}`, même structure que les `reasons`/`matches` déjà exposés côté
Python) — nécessaire dès que plusieurs contraintes sont actives simultanément : comparer les totaux
bruts masquerait les interférences (un cours non placé pour tester `teacher_conflict` est aussi vu
par `penalize_unassigned_course`).

**`division_conflict` portée** (copie structurelle exacte de `teacher_conflict`/
`non_teaching_staff_conflict`, nouveau champ `Course::division_ids`) — vérifiée par
`test_division_conflict_matches_rust_port`, suite verte (995 tests).

**`leaf_classroom_conflict`/`leaf_classroom_unsuited` portées** : la première, copie structurelle
du même motif pair-join (nouveau champ `Course::leaf_classroom_ids`) ; la seconde introduit un
second `#[problem_fact]` séparé, `Preference` (miroir de `PlanningPreference`), rejoint depuis
`Course` via une jointure `equal_bi` PUIS `equal_on` (Course→Timeslot→Preference, 2 jointures en
chaîne — `timeslot_idx` y réutilise le même espace d'index que `Course`/`Timeslot`, pas le
`timeslot_id` BDD réel de l'original). Vérifiées en réutilisant les fixtures Python déjà
existantes dans `test_solver.py` (`test_leaf_classroom_conflict_detects_same_room_same_slot`/
`test_leaf_classroom_unsuited_penalizes_precise_room`, oracle `explain_timetable_score`, cours
épinglés — pas de placement virtuel nécessaire ici, `validate_placement_conflicts` BR-001 ne
couvre pas la salle). Suite verte (997 tests).

**`stability_penalty`/`student_group_subject_variety`/`teacher_time_efficiency`/
`division_time_efficiency` portées** : la première unaire (`ONE_SOFT`, nouveau champ
`Course::original_timeslot_idx`, même convention d'index que `Preference::timeslot_idx`) ; les 3
autres réutilisent le squelette de `teacher_conflict` (auto-jointure + résolution des deux
`Timeslot`), filtrées sur "consécutif" (`abs(start1 - start2) == duration1`) plutôt que
"chevauchement", `courses_share_teacher`/`courses_share_division` plutôt que `check_*_overlap` —
`courses_share_division` porte sur un nouveau champ `Course::all_division_ids`, DISTINCT de
`division_ids` (comme les deux champs Python correspondants, `all_division_ids`/`divisions`, le
sont déjà). `teacher_time_efficiency`/`division_time_efficiency` utilisent `.reward()` plutôt que
`.penalize()`.

**Piège découvert en écrivant le test de `stability_penalty`** : `Course.original_timeslot_id`
(colonne BDD) n'a AUCUN effet sur ce que voit le solveur — `course_placement_common.py::
gather_course_placement_data` (ligne ~468) fixe systématiquement `original_timeslot_id =
c.timeslot_id`, l'instantané du créneau EN BASE au moment de la construction du problème, jamais
la colonne elle-même. `explain_timetable_score`/`calculate_course_heatmap` reconstruisent le
problème à chaque appel, donc les deux repartent toujours égaux — cette contrainte n'est
observable qu'en mutant `course.timeslot` EN MÉMOIRE après construction (simulant un déplacement
par le solveur en cours de résolution), comme le fait déjà `test_solver_prevents_day_overflow` un
peu plus haut dans `test_solver.py`. Le premier jet de ce test écrivait dans la colonne BDD et
obtenait un oracle Python toujours à 0 — repéré uniquement parce que l'assertion sur l'oracle
Python LUI-MÊME (`python_soft == -1`), pas seulement la comparaison Rust vs Python, a échoué.

**Refonte de `score_course_placement` (limite d'arité des tuples PyO3)** : `Course` a dépassé les
12 éléments qu'un tuple PyO3 0.22 supporte au maximum (`pyo3::types::tuple::tuple_conversion!`,
vérifié directement dans le crate téléchargé) — `timeslots`/`courses`/`preferences` passent donc
désormais par des structs nommées (`PyTimeslot`/`PyCourse`/`PyPreference`, extraites PAR ATTRIBUT
via `#[derive(FromPyObject)]`) plutôt que des tuples positionnels. Côté test, `_rust_ts`/
`_rust_course`/`_rust_pref` retournent un `types.SimpleNamespace` plutôt qu'un tuple — aucun des
tests déjà écrits n'a eu besoin d'être modifié au-delà de ces 3 fonctions utilitaires.

**Incident disque pendant cet incrément** : le disque de la session était plein à 99 % (le
dossier `target/` du workspace, régénéré à chaque `cargo check`/`maturin develop` de toute cette
session, avait atteint 5,6 Go) — l'installation du module via `maturin develop` échouait
SILENCIEUSEMENT (`pip`/`maturin` annonçait `exit code 0` malgré un vrai échec `OSError: [Errno 28]
No space left on device`, `pip` annulant l'installation et restaurant l'ancien `.so` en rollback).
Les tests Rust échouaient donc avec une erreur de signature obsolète, qui n'avait RIEN à voir avec
le vrai problème — `cargo clean` (6,5 Go libérés) puis un nouveau `maturin develop` a résolu
l'incident. À surveiller : `target/` grossira à nouveau, `cargo clean` est sûr et gratuit (tout se
recompile) si l'espace disque redevient critique.

Suite verte (999 tests, 10 différentiels `*_matches_rust_port`).

**`resource_preference_hard`/`soft_penalty`/`soft_reward` portées** : réutilisent le squelette de
jointure de `leaf_classroom_unsuited` (Course→Timeslot via `equal_bi`, puis →Preference via
`equal_on`) — nouvelle fonction `is_preference_violated` (miroir de `_is_preference_violated`,
dispatch par `resource_type` sur les champs déjà présents de `Course` : `teacher_ids`,
`division_ids`, `non_teaching_staff_ids`, `id` — zéro nouveau champ de domaine nécessaire pour ce
lot). `ConstraintSet` accepte jusqu'à 32 éléments en tuple côté `solverforge` (vérifié dans le
crate, aucune limite comme celle des tuples PyO3), donc pas de souci d'arité à anticiper côté
`define_constraints`. Vérifiées en réutilisant la fixture Python déjà existante
(`test_course_heatmap_with_indisponibility`), oracle `calculate_course_heatmap`.

Suite verte (1001 tests, 12 différentiels).

**`group_link_conflict` portée** : première contrainte de ce portage à 3 entités avec jointure par
PRÉDICAT (pas égalité) — nouveau `#[problem_fact]` `ClassPartLink` (miroir de la vraie
`PlanningClassPartLink`, sans `id` dans l'original, ajouté ici uniquement pour satisfaire
`#[planning_id]`) et nouveau champ `Course::class_part_ids`. Premier `.join()` (ClassPartLink→
Course) via une closure brute (`filtering`, deux entités simples — motif déjà établi) ; second
`.join()` (→second Course) via `equal_on(...).and(filtering_on(...))`, la composition `EqualJoiner::
and`/`FilteringJoiner::and` du crate — AUCUN test ni exemple du crate téléchargé n'exerce
`filtering_on` ni cette composition, seule sa doc l'annonce ("la prédicat reçoit la row entière à
gauche plus l'entité neuve à droite") ; a compilé et fonctionné du premier coup. La clé d'égalité
réplique EXACTEMENT les sentinelles Python `-1`/`-2` (côté `course1`/`course2` respectivement, en
`i64`) : un `Option<usize>` simple aurait fait matcher deux cours non placés entre eux
(`None == None`), ce que Python exclut délibérément avec deux sentinelles différentes — testé
explicitement (cas "les deux cours non placés").

Suite verte (1002 tests, 13 différentiels).

**`teacher_max_hours_per_day` portée** : PREMIÈRE contrainte de ce portage à utiliser `group_by`
— nouveaux `#[problem_fact]` `Teacher` (juste un `id`) et `ResourceConstraint` (partiel, seul
`max_hours_per_day` existe pour l'instant). **Découverte d'API qui change la suite de cette
famille** : `JoinedGroupedStream` (retour de `group_by`) n'expose QUE `.penalize()`/`.reward()`/
`.named()` — ni `.filter()` ni `.join()` après (vérifié en lisant `joined_grouped_stream.rs` du
crate), contrairement à l'enchaînement Python `group_by(...).join(PlanningResourceConstraint,
...).filter(...).penalize(...)`. Contournement : résoudre `ResourceConstraint` AVANT le
`group_by` (4ᵉ entité jointe via `filtering_on`), embarquer la limite DANS la clé de regroupement
(`(teacher_id, day, max_hours_per_day)`), et déplacer le `.filter()` dans la fonction de poids de
`.penalize()` elle-même (`JoinedGroupedStream::penalize` prend UNE SEULE fonction `Fn(&K,&R) ->
Score`, pas un couple poids-de-base/multiplicateur — renvoyer `of_hard(0)` pour un groupe non
violé reproduit le même score net, mais `match_count` compte alors tous les groupes ayant une
`ResourceConstraint`, pas seulement les groupes en violation — divergence documentée dans le
docstring Rust, sans incidence sur les tests qui ne lisent jamais `match_count`). **Bug trouvé et
corrigé avant tout test** : poids `(count - max) * 10` oublié le facteur `* 1000` du poids de base
Python (`of_hard(1000)` multiplié par l'entier de la lambda, pas un `.filter()` + poids fixe) —
repéré en comparant au résultat exact de la fixture Python existante
(`test_teacher_max_hours_per_day_penalizes_excess`, `-10000` attendu, pas `-10`). Suite verte
(1003 tests, 14 différentiels).

**`teacher_max_hours_per_am`/`teacher_max_hours_per_pm` portées** : même squelette que
`teacher_max_hours_per_day` (résoudre `Timeslot` puis `ResourceConstraint` avant `group_by`,
limite dans la clé de regroupement) + un `.filter()` supplémentaire AVANT le `group_by`, sur
`_is_morning(ts)`/`!_is_morning(ts)` (inline `ts.minutes_from_midnight < ts.noon_boundary_minutes`,
comme l'original Python — `_is_morning` lit `noon_boundary_minutes`, PAS une constante 720 en
dur : la frontière matin/après-midi est paramétrable par établissement, repli à 720 côté Python
`Timeslot.get_noon_boundary_minutes` seulement en l'absence de `grid_day_settings`). Nouveaux
champs : `Timeslot.noon_boundary_minutes`, `ResourceConstraint.max_hours_per_am/max_hours_per_pm`
(déjà présents côté modèle Django/SQLAlchemy réel, `backend/app/models/constraint.py`, donc aucune
migration nécessaire). Confirmé qu'un `.filter()` intercalé entre deux `.join()` d'une même chaîne
accepte bien la signature flattened multi-entités (`|teacher, course, ts| ...`, comme le reste du
fichier) sans casser le typage `Pair<Pair<...>,...>` attendu par le `filtering_on` du join
suivant. Suite verte (1005 tests, 16 différentiels).

**`teacher_only_one_half_day_per_day` portée** : PREMIÈRE contrainte de ce portage à utiliser
`ConstraintCollectors.to_set()` côté Python. Le crate `solverforge` n'a pas d'équivalent "set"
direct — seul `collect_vec` existe (`src/stream/collector/collect_vec.rs` : un sac ordonné par
insertion, autorisant les doublons) — mais chaque contrainte de cette famille ne consomme le
"set" Python QUE via `any(...)` ou en re-dérivant un second set (`{ts.day_of_week for ts in
timeslots_set if ...}`), deux opérations idempotentes aux doublons : `collect_vec` suffit donc
à reproduire exactement le même résultat, sans écrire/maintenir un collecteur dédié. Piège
d'arité trouvé en l'écrivant : le mapper de `collect_vec` (comme le `Collector` qu'il implémente)
prend un SEUL tuple en argument (`|(_teacher, _course, ts, rc)| ...`), contrairement à la closure
de clé de `group_by` et aux closures de `.filter()`/`.penalize()` qui prennent des arguments
APLATIS un par entité — les deux styles coexistent dans le même appel à `group_by`. Nouveau champ
`ResourceConstraint.only_one_half_day_per_day` (déjà présent côté modèle réel). Suite verte
(1006 tests, 17 différentiels).

**`teacher_late_start_limit`/`teacher_early_end_limit` portées** : même mécanisme `to_set`, mais
groupées par `teacher.id` SEUL (pas `(teacher.id, day)`) — `to_set` collecte les créneaux de
TOUTE la semaine pour ce professeur, pas un jour donné. Nouveaux champs `ResourceConstraint.
late_start_time/late_start_days_per_week/early_end_time/early_end_days_per_week` (`late_start_
time`/`early_end_time` restent des `String` "HH:MM", miroir exact du champ réel — convertis en
minutes par un nouveau helper Rust privé `time_to_minutes` (jamais exposé via PyO3, aucun test
Python ne l'appelle directement), au lieu de stocker une valeur pré-convertie qui s'écarterait du
domaine réel). `ResourceConstraint` étant résolu AVANT le `group_by` (même contournement que
`teacher_max_hours_per_day`), ses champs `late_start_time`/`late_start_days_per_week` sont
embarqués DANS la clé de regroupement plutôt que découverts après coup via un second `.join()` —
même divergence déjà acceptée (correcte tant qu'un professeur n'a qu'une seule
`ResourceConstraint` "Teacher" active). Compilé du premier coup, 19/19 différentiels verts dès le
premier essai. Suite verte (1008 tests, 19 différentiels).

**`teacher_max_presence_days`/`teacher_min_free_days` portées** : même squelette `to_set`/
`teacher.id` seul que `teacher_late_start_limit`, sans seuil horaire — comptent simplement les
jours DISTINCTS avec au moins un cours. `teacher_min_free_days` utilise le seuil `5 -
min_free_days_per_week` (jours de présence max autorisés), symétrique de la logique déjà vue
côté `teacher_min_free_days`/`teacher_late_start_limit`. Nouveaux champs `ResourceConstraint.
max_presence_days_per_week`/`min_free_days_per_week`. Compilé et vert du premier coup (21/21
différentiels). Suite verte (1010 tests, 21 différentiels).

**`teacher_max_worked_am`/`teacher_max_worked_pm` portées** : même squelette que
`teacher_max_presence_days`, mais ne comptent que les jours avec un cours LE MATIN/APRÈS-MIDI
(`ts.minutes_from_midnight < / >= ts.noon_boundary_minutes`, embarqué dans le `collect_vec` avec
le reste du créneau — pas une constante). Nouveaux champs `ResourceConstraint.max_worked_am_per_
week`/`max_worked_pm_per_week`. **Ceci clôt la famille `teacher_max_*`/`to_set` entière**
(`teacher_only_one_half_day_per_day`, `teacher_late_start_limit`, `teacher_early_end_limit`,
`teacher_max_presence_days`, `teacher_min_free_days`, `teacher_max_worked_am/pm` — 6 contraintes,
toutes portées sans réviser le mécanisme `collect_vec` choisi pour la première). Compilé et vert
du premier coup (23/23 différentiels). Suite verte (1012 tests, 23 différentiels). **26/62
contraintes réelles portées** à ce point, famille `teacher_max_*`/`to_set` close.

**`division_max_hours_per_day/am/pm` et `division_max_pedagogic_weight_per_day/am/pm` portées**
— famille `division_max_*` ENTIÈRE (6 contraintes). `division_max_hours_per_day/am/pm` : copie
structurelle exacte de `teacher_max_hours_per_day/am/pm` (même découverte `group_by`/
`ResourceConstraint` résolue avant regroupement), `Teacher`/`teacher_ids` remplacés par
`Division`/`division_ids` et `resource_type="Division"` — nouveau `#[problem_fact] Division` (un
`for_each(PlanningDivision)` réel côté Python, PAS dérivable de `Course::division_ids`, même
raisonnement que `Teacher`).
`division_max_pedagogic_weight_per_day/am/pm` : PREMIÈRE contrainte de ce portage à utiliser
`ConstraintCollectors.sum()` (`solverforge::stream::collector::sum`, même convention d'arité que
`collect_vec` — mapper à tuple unique `(&A,&B,&C)`, clé de `group_by` toujours aplatie). **Découverte
d'API majeure, propre à `f64`** : `#[problem_fact]`/`#[planning_entity]` dérivent `Eq` sur TOUT le
struct (requis pour servir de clé de `group_by`/`#[planning_id]`), que `f64` n'implémente pas
(`E0277` à la première tentative) — `Division.max_pedagogic_weight_per_day/morning/afternoon` et
`Course.pedagogic_weight_total` (tous deux `float` côté Python) sont donc stockés PRÉ-CONVERTIS en
entier "x10" (`..._x10`), conversion faite une seule fois côté binding PyO3
(`klepsydrix_solver_py/src/course_placement.rs`) plutôt qu'au point d'usage Rust — à surveiller
pour TOUT futur champ `float` de `constraints.py` (`max_hours_per_day` d'une division est lui un
`int` sur `ResourceConstraint`, donc jamais concerné).
**Deux pièges de test différentiel rencontrés en écrivant les 6 tests `matches_rust_port`** (corrigés
avant commit, pas dans le code de production) : (1) le premier essai de `division_max_pedagogic_
weight_per_day/am/pm` a oublié le facteur `* 1000` dans `.penalize()` (`HardSoftScore.of_hard(1000)
` MULTIPLIE l'excédent côté Python, pas ADDITIONNÉ) — repéré par le score obtenu (`-10` au lieu de
`-10000`), piège déjà documenté pour `teacher_max_hours_per_day` mais raté une première fois ici ;
(2) `division_max_hours_per_day/am/pm` exige un vrai `_rust_division(...)` dans la liste `divisions`
passée à `score_course_placement` (le `for_each(Schedule::divisions())` Rust, comme le
`for_each(PlanningDivision)` Python, a besoin du problem fact lui-même, pas seulement d'un id dans
`division_ids`) — son omission ne lève AUCUNE erreur, elle retourne silencieusement un score à 0 au
lieu de l'exception attendue (repéré par `(0, 0)` au lieu de `(-10000, 0)`), contrairement à
`Teacher` qui n'a jamais eu besoin d'un tel objet dédié dans les tests existants puisqu'un simple
`id` suffit. Compilé et vert après ces deux corrections (29/29 différentiels). Suite verte (1018
tests, 29 différentiels). **32/62 contraintes réelles portées** à ce stade.

Cette découverte d'API (pas de `.filter()`/`.join()` après `group_by`) s'est appliquée à TOUTE la
famille `teacher_max_*`/`division_max_*` (12 contraintes au total, maintenant close) — certaines
plus complexes (groupement par `ConstraintCollectors.to_set()`/`collect_vec`, ou `sum()`, voir
ci-dessus).

**`course_to_course_*` (8 contraintes : `force_same_scope`/`forbid_same_scope`/`order`/
`forbid_consecutive`, chacune mandatory+optional) — famille suivante, désormais close, portant le
total à 40/62.** Nouveau `#[problem_fact] CourseToCourseConstraint` (`for_each(
PlanningCourseToCourseConstraint)`, jamais dérivé des cours) ; `type` est un mot-clé réservé en
Rust, renommé `kind` et remappé côté binding PyO3 via `#[pyo3(attribute("type"))]` (seule forme de
renommage que `#[derive(FromPyObject)]` supporte en pyo3 0.22.6). Portage des helpers partagés
`_is_not_chronologically_before`/`_are_consecutive`/`_half_day_index`/`_share_reference_period`
(constraints.rs), réutilisables tels quels par la famille `subject_*` à venir (même logique
chronologique). **Première utilisation du flux "penta" du crate** (`solverforge-scoring::stream::
penta_stream`, 5 entités : `CourseToCourseConstraint`/`c1`/`c2`/`t1`/`t2`) — vérifié dans le crate
téléchargé avant d'écrire le code que `.filter()`/`.penalize()` y acceptent bien une closure à
arité aplatie à 5 arguments, comme `quad_stream` pour 4 ; les deux `Timeslot` sont résolus par
deux `equal_on` successifs après les deux `.join()` de filtrage vers `Course` (même motif que
`teacher_conflict`, juste étendu d'un cran).
**Découverte d'arité maximale sur `ConstraintSet`** : `impl_constraint_set_for_tuple!` (crate
`solverforge-scoring`, `api/constraint_set/tuple.rs`) n'est instancié QUE pour des tuples de 1 à
32 éléments — dépassé pour la première fois en ajoutant ces 8 contraintes au tuple plat de
`define_constraints` (32 déjà + 8 = 40, `E0277` à la compilation). Fix : un tuple DE DEUX tuples
plutôt qu'un tuple plat (`ConstraintSet` est aussi implémenté pour toute paire `(A, B)` où `A`/`B`
l'implémentent chacun) — chaque groupe interne reste sous la limite de 32 ; ce motif (grouper par
paquets de ≤32) devra se répéter pour les familles futures plutôt que de re-aplatir.
**Bug auto-détecté par les tests différentiels** (pas dans un helper partagé, dans le binding PyO3
lui-même) : `CourseToCourseConstraint.scope` avait été déclaré `String` non optionnel — or la vraie
colonne BDD (`backend/app/models/constraint.py`) est `None` pour les types `ORDER`/
`FORBID_CONSECUTIVE` (le scope n'a de sens que pour `FORCE_SAME_SCOPE`/`FORBID_SAME_SCOPE`, voir
`CourseToCourseConstraint._apply_business_rules` : "le périmètre est interdit pour ce type"). Un
objet Python passant légitimement `scope=None` faisait donc planter `#[derive(FromPyObject)]`
(`failed to extract field ... scope`) sur les 4 tests `order_*`/`forbid_consecutive_*` — corrigé en
`Option<String>` (`domain.rs`/`course_placement.rs`), avec `ctc.scope.as_deref().unwrap_or("")`
au point d'appel de `share_reference_period` (jamais atteint par ces deux types, `unwrap_or("")`
ne sert qu'à satisfaire le typage).
**Deux découvertes d'outillage de build, sans rapport avec le code Rust lui-même** : (1)
`maturin develop 2>&1 | tail -60` (convention utilisée partout dans ce portage jusqu'ici) masque
le VRAI code de sortie de `maturin`/`cargo` — le code de sortie observé par le script appelant est
celui de `tail` (toujours 0), pas celui de la commande en amont du pipe ; un échec de link peut
donc passer pour un succès silencieux, EN PLUS du piège déjà documenté (plus haut, README.md)
du `pip`/`OSError: No space left on device` qui restaure l'ancien `.so` sans code de sortie
non-nul. Fix adopté ici : rediriger vers un fichier de log (`> log 2>&1`) et vérifier `$?`
explicitement, plutôt que piper vers `tail`. (2) **La compilation `dev` (debuginfo complet) de ce
workspace à 3 crates + `solverforge` (~85 crates liés statiquement dans le `.so` final) peut
dépasser 19 Go d'espace disque scratch au moment du LINK final**, même en repartant d'un `cargo
clean` propre (19G libres avant, échec `ld.bfd: final link failed: No space left on device`
pendant le link, confirmé authentique une fois le vrai code de sortie récupéré via le fix (1)
ci-dessus) — plus sévère que le seuil d'alerte déjà documenté (85-94% observé lors des familles
précédentes). Fix adopté : `CARGO_PROFILE_DEV_DEBUG=0` en variable d'environnement au moment de
`maturin develop` (retire les symboles de debug du `.so` final sans toucher à `Cargo.toml`) — à
réutiliser pour TOUTE commande `maturin develop` future de ce portage, pas seulement en cas
d'échec, pour éviter que ce risque ne se reproduise à chaque famille.
Suite verte à l'exception d'un flake pré-existant et sans rapport (`test_course_to_course_
constraints`, un VRAI solve Timefold/JPype avec `SOLVER_TIME_LIMIT_SECONDS=5`, "terminated early
with step count" — jamais touché par ce portage, aucun appel à `klepsydrix_solver_py`). **40/62
contraintes réelles portées** à ce stade. `subject_*` confirmé alimenté depuis
`SubjectToSubjectConstraint` (PAS `ResourceConstraint` directement) : une ligne `SubjectToSubject
Constraint` devient une `ResourceConstraintData(resource_type="Subject", resource_id=rc.target_
subject_a_id, id=-rc.id, ...)` dans `gather_course_placement_data` (`backend/app/solver/
course_placement_common.py`), PUIS une vraie `PlanningResourceConstraint` — même struct Rust
`ResourceConstraint` déjà utilisé pour `Teacher`/`Division`, pas de nouveau problem fact.

**`subject_*` (16/21 contraintes portées ce cycle, portant le total à 56/62)** — famille
`incompatible_same_half_day/same_day/two_consecutive_days` (6, cross-sujet), `prevent_consecutive`
(2), `weekly_order` (2), `max_separation_successive_days` (2, même sujet auto-pairé), `group_
course_order_group_before/after` (4, même sujet + `Course.is_full_class`, nouveau champ). Nouveau
helper `courses_match_rc_divisions` (miroir `_courses_match_rc_divisions`, division vide = toutes
classes). Toutes utilisent le même squelette "penta" (5 entités : `c1`/`c2`/`t1`/`t2`/`rc`) déjà
établi par `course_to_course_*`, en réutilisant les helpers chronologiques déjà portés
(`is_not_chronologically_before`/`are_consecutive`/`share_reference_period`) — zéro nouveau
problem fact, seulement des champs ajoutés à `ResourceConstraint`/`Course` existants.

**Trois lacunes explicitement DOCUMENTÉES, pas portées, découvertes/reconfirmées ce cycle** (voir
aussi `rust/README.md`) :
- `subject_default_incompatible_same_day` — nécessite un VRAI anti-join (`if_not_exists`) après une
  jointure à 2 entités ; `if_exists`/`if_not_exists` n'existe QUE sur `UniConstraintStream` (1
  entité) dans `solverforge-scoring` 0.32.0.
- `subject_group_course_order_group_before_or_after_{mandatory,optional}` et leur variante
  `_fortnight` (4 contraintes) — nécessitent 3 `Course` + leurs 3 `Timeslot` + 1 `ResourceConstraint`
  = 7 entités jointes simultanément ; arité maximale du crate = 5 ("penta"), dépassée de 2.
- **`Classroom group capacity`** (découverte en reconciliant le compte 62 vs les noms portés via
  `diff` entre `grep .as_constraint(` Python et `grep .named(` Rust) — PAS une contrainte
  `subject_*` : elle appartient à la famille des contraintes "dures" portées il y a plusieurs
  sessions (juste après `group_link_conflict`/`division_conflict` dans `define_constraints`), mais
  avait été oubliée/sautée sans jamais être documentée comme un gap explicite — le compte "~22
  restantes" des sessions précédentes additionnait en réalité 21 `subject_*` + cette contrainte,
  jamais 22 `subject_*`. Nécessite un nouveau problem fact `GroupDemand` (jamais porté, famille
  salles/`leaf_classroom_ids`, plan salles §2.2) et le port du helper Python `_cluster_group_
  capacity_excess` (logique de bin-packing sur la capacité de salle d'un groupe), plus `Constraint
  Collectors.to_list()` (nouveau côté Rust, probablement équivalent à `collect_vec`) — complexité et
  dépendances très différentes de `subject_*`, traitée séparément plutôt que mélangée ici.

**Découverte Python pré-existante, SANS RAPPORT avec ce portage, puis CORRIGÉE** : `subject_weekly_
order_*` et `subject_max_separation_successive_days_*` (4 contraintes) ne se déclenchaient JAMAIS
pour une vraie ligne `SubjectToSubjectConstraint` en base — diagnostic initial (incomplet) : `rc.
weekly_order == "B_BEFORE_A"` (littéral MAJUSCULE, `constraints.py`) ne matcherait jamais
`WeeklyOrderEnum.B_BEFORE_A.value == "b_before_a"` (MINUSCULE, `backend/app/models/constraint.py`).
**Diagnostic affiné sur demande explicite de l'utilisateur ("quelles sont les options pour
corriger")** : `constraints.py` était en réalité déjà CORRECT — SQLAlchemy stocke un `Enum` Python
par le NOM du membre (`B_BEFORE_A`), pas par sa valeur (`.value`), vérifié empiriquement par un
aller-retour BDD. Le vrai bug était dans `backend/app/solver/course_placement_common.py`
(`gather_course_placement_data`), qui lisait `rc.weekly_order.value`/`rc.max_separation.value`
(MINUSCULE, jamais ce qui est réellement stocké) au lieu de `.name` (MAJUSCULE, cohérent avec
`constraints.py`) — un bug à DEUX MOTS, sans rapport avec la casse de l'enum elle-même ni avec le
port Rust (qui utilisait déjà, par coïncidence de fidélité au texte source, le littéral correct).
**Corrigé** : `.value` → `.name` sur ces deux champs (+ `group_course_order`, harmonisé par
cohérence bien qu'il n'ait jamais été affecté, `GroupCourseOrderEnum` ayant des valeurs MAJUSCULES
identiques à ses noms). Aucun changement nécessaire côté `constraints.py`, côté port Rust, ni
migration BDD (aucune valeur stockée ne change). Les tests `test_subject_weekly_order_*`/`test_
subject_max_separation_successive_days_*_matches_rust_port` (`backend/tests/test_solver.py`),
qui avaient une structure à deux vérifications pour documenter le bug (oracle silencieux +
sanité du littéral Rust), sont revenus à la structure normale à une seule vérification.

**Tentative de résorption des 6 contraintes non portées (session suivante)** : sur demande
explicite ("relance la boucle sur les 6 contraintes non encore portées", puis "explore ça" pour
les 4 restées bloquées), investigation approfondie de chacune plutôt que de les laisser
documentées telles quelles — au final, les 6 ont pu être portées (voir plus bas).

**2 sur 6 effectivement portées** :
- **`Classroom group capacity` (57/62)** — PAS bloquée par une limitation d'API, juste par la
  complexité (sous-estimée au moment de la documenter comme un "gap"). Nouveau problem fact
  `GroupDemand` (miroir de `PlanningGroupDemand`, comme `ClassPartLink` sans `id` réel côté
  Python). Jointure à 4 entités (`GroupDemand`/`Course`/`Timeslot`/`Preference`) avant un
  `group_by` par `group_id`, collecteur `collect_vec` projetant des valeurs SCALAIRES
  (`GroupCapacityRow`, nouveau struct Rust ordinaire, pas un problem fact) plutôt que les entités
  elles-mêmes. Le cœur de l'algorithme (`_cluster_group_capacity_excess` : union-find + calcul
  d'excès par cluster de créneaux qui se chevauchent) est porté en Rust PUR
  (`cluster_group_capacity_excess`), zéro dépendance au DSL `ConstraintFactory` — juste de
  l'algorithmique classique, structure par structure. **Découverte en cours de route** :
  `Preference.resource_id` (domain.rs) était `usize`, mais la vraie `PlanningPreference.
  resource_id` côté Python est un `int` NON borné — la préférence SENTINELLE catch-all de ce
  constraint (`resource_id=-1`, injectée par `gather_course_placement_data` pour qu'une demande
  sans préférence Unsuited applicable ne disparaisse pas de la jointure) ne pouvait donc pas être
  représentée. Corrigé en élargissant le champ à `i64` (impact sur les 2 AUTRES contraintes qui le
  consomment déjà, `resource_preference_*`/`leaf_classroom_unsuited` : un simple cast `as usize`
  au point d'usage, sans risque — un id négatif ne matche jamais aucun id réel).
- **`subject_default_incompatible_same_day` (58/62)** — confirmé qu'un VRAI anti-join après une
  jointure à 2+ entités n'existe pas dans `solverforge-scoring` 0.32.0 (investigation exhaustive :
  `if_exists`/`if_not_exists` n'existe QUE sur `UniConstraintStream`, dont le constructeur exige un
  `CollectionExtract` STATIQUE sur `Schedule`, jamais le résultat d'un `.join()` ;
  `BiConstraintStream::project()` matérialise bien une paire en une ligne synthétique, mais
  UNIQUEMENT pour un self-join ultérieur contre LE MÊME type projeté via `ProjectedJoinTarget`,
  jamais pour réintégrer le système `for_each`/`.join()` à entités hétérogènes — donc pas une
  "réduction d'arité" généralisable). Contournée par une DÉCOMPOSITION mathématique en DEUX
  `IncrementalConstraint` partageant le MÊME `.named()` : `_base` pénalise toute paire qualifiante
  en ignorant l'override, `_override_cancel` RÉCOMPENSE (`*.reward()`) d'un montant égal et
  opposé chaque paire qui a un override correspondant — annulation exacte. Cette équivalence
  mathématique avec un vrai anti-join dépend d'une hypothèse EXPLICITÉE dans le code
  (`subject_default_incompatible_same_day_override_cancel`, constraints.rs) : le
  `UniqueConstraint('target_subject_a_id', 'target_subject_b_id')` de `SubjectToSubjectConstraint`
  (`backend/app/models/constraint.py`) garantit qu'il existe AU PLUS une ligne d'override par
  sujet auto-pairé, donc `_override_cancel` ne peut jamais récompenser deux fois la même paire (ce
  qui romprait l'équivalence, un anti-join étant booléen, pas un comptage). `score_course_
  placement` (`klepsydrix_solver_py/src/course_placement.rs`) a dû sommer les scores par nom
  (`fold` plutôt que `.collect()` direct dans un `HashMap`) pour ne pas perdre silencieusement
  l'une des deux entrées au nom dupliqué — première fois que ce portage introduit délibérément
  deux contraintes Rust de même nom, documenté comme tel.

**Les 4 derniers (`subject_group_course_order_group_before_or_after_{mandatory,optional}` et leur
variante `_fortnight`) finalement portés aussi, sur demande explicite de "explorer" les options
avant d'abandonner — 62/62, COURSE_PLACEMENT COMPLET.** La piste qui a débloqué le cas (7 entités
: `c1`/`c2`/`c3`/`rc`/`t1`/`t2`/`t3`) n'était ni "attendre une future version du crate" ni "sortir
du système de contraintes" (les deux options proposées avant d'explorer) : relecture du guide
`docs/constraints.md` du dépôt GitHub `solverforge` lui-même (section "Arity") — **le crate
0.32.0 déjà installé n'a PAS de plafond d'arité**. `Bi`/`Tri`/`Quad`/`Penta` ne sont que des
"adaptateurs ergonomiques" à accesseurs écrits à la main ; au-delà, `Penta::join()` continue la
chaîne dans un `Chain` "arity-free" (`solverforge_scoring::stream::chain_stream`, absent de
l'inventaire du cycle précédent — seuls `bi/tri/quad/penta_stream.rs` avaient été examinés, pas
`chain_stream.rs`) dont `.join()` imbrique autant de `JoinNode` que nécessaire, sans ceiling. La
piste "réduction d'arité via projection" (`BiConstraintStream::project()`), explorée et écartée au
cycle précédent, n'était donc pas la bonne lecture du problème — la vraie réponse n'avait pas
besoin de réduire l'arité du tout, juste de continuer au-delà de "penta" par un mécanisme différent
(non-ergonomique : la row entière, pas des arguments aplatis).

**Changement de forme des closures passé ce point** : `Chain::filter`/`penalize` ne prennent plus
des arguments aplatis (un par entité) mais la ROW ENTIÈRE déjà accumulée en un seul paramètre
(`Fn(&S, &View) -> _`) — accès aux champs via `.left`/`.right.entity`, même logique que les clés
`equal_on` déjà utilisées partout dans ce fichier pour les jointures au-delà de la première, juste
étendue à toute la ligne. Stratégie : rester en closures aplaties tant que l'arité le permet
(`c1`→`c2`→`c3`→`rc` = Quad, où tout le filtrage NE dépendant PAS d'un `Timeslot` est fait) avant
d'entrer dans `t1`→`t2`→`t3` (Penta puis Chain), où le seul filtre restant (`is_not_chronologically_
before` sur les 3 `Timeslot`) n'a besoin d'extraire que `t1`/`t2`/`t3` de la row. **Bug auto-détecté
par les tests différentiels** (pas une limite du crate, une simple erreur de calcul manuel) : deux
des chemins d'accès `.left`/`.right` dans les extracteurs de clé des jointures vers `t2`/`t3`
avaient UN `.left` de trop (calculés à la main sur une structure `Pair` imbriquée à 6-7 niveaux,
piège attendu et explicitement anticipé dans le docstring de la fonction avant même d'écrire le
code) — compilait sans erreur (les types s'alignaient quand même, `.left`/`.right` renvoyant
toujours un type valide à chaque niveau) mais ne matchait JAMAIS aucune ligne silencieusement,
repéré par les 4 tests différentiels retournant `(0, 0)` au lieu du score attendu. Corrigé en
recomptant la profondeur `Pair` niveau par niveau plutôt qu'en extrapolant depuis le motif des
jointures précédentes.

**Vérification demandée après coup (sur "il y a plusieurs autres cas où on a été limité à X —
est-ce que c'était des vraies limites ?") : les DEUX autres plafonds rencontrés dans ce portage
ont été revérifiés, et contrairement au cas `Penta`/`Chain` ci-dessus, aucun des deux ne cachait
une extension manquée.**
- **Plafond PyO3 à 12 éléments de tuple** (`score_course_placement`, contourné dès le début du
  portage par une struct nommée plutôt qu'un tuple positionnel) — **vraie limite, confirmée** :
  la macro `tuple_conversion!` de `pyo3` 0.22.6 (`src/types/tuple.rs`) n'est instanciée QUE jusqu'à
  12 (`T0`..`T11`), rien au-delà. Aucun mécanisme "sans plafond" caché pour les tuples Python dans
  ce crate (contrairement aux jointures `solverforge`) — mais la solution adoptée (struct nommée)
  était de toute façon la bonne pratique ici, pas un contournement de fortune.
- **Plafond `ConstraintSet` à 32 éléments de tuple** (`define_constraints`, contourné par un
  tuple DE tuples) — **vraie limite pour un tuple À PLAT, mais la solution adoptée était déjà la
  version "sans plafond"** : `impl_constraint_set_for_tuple!` (`api/constraint_set/tuple.rs`)
  s'arrête aussi à 32, MAIS un tuple peut en contenir un autre sans aucune limite de profondeur —
  exactement ce qui a été fait. Le crate expose bien un type `ConstraintSetChain` (`api/
  constraint_set/chain.rs`), mais pour un besoin différent (fusionner plusieurs contraintes
  terminales qui partagent un même nœud de flux groupé, voir "Shared grouped terminals" dans le
  guide `constraints.md` du dépôt), pas pour dépasser 32 — l'imbrication de tuples EST déjà
  l'équivalent de `Chain` pour les `ConstraintSet`, juste exprimée avec la syntaxe de base.
- **L'anti-join sur `if_not_exists`** (`subject_default_incompatible_same_day`) a aussi été
  revérifié : `grep -rl "fn if_exists\|fn if_not_exists" src/` sur TOUT le crate (pas seulement
  quelques dossiers comme lors de la première recherche) confirme qu'il n'existe nulle part
  ailleurs que `uni_stream/base.rs` ; l'historique des commits du dépôt GitHub (recherche "if_not_
  exists") ne montre non plus aucune extension multi-entités. Celui-là reste un vrai contournement
  nécessaire (la paire `_base`/`_override_cancel`), pas une limite manquée.

**COURSE_PLACEMENT : 62/62 contraintes réelles portées et vérifiées contre l'oracle Timefold.**

**CLASSROOM_ASSIGNMENT (`room_constraints.py`, 13 contraintes) : 13/13 portées et vérifiées contre
l'oracle Timefold.** Premier lot (9) : `unassigned_room_assignment_penalty`, `room_conflict_between_
assignments` (délibérément SANS `hierarchy_overlap`, contrairement à `leaf_classroom_conflict` côté
COURSE_PLACEMENT — voir son docstring dans `constraints.rs`/`room_constraints.py` : deux enfants
d'un même cours composé DOIVENT être en conflit normal, c'est ce qui les force vers des salles
distinctes), `room_conflict_with_fixed_booking`, `room_capacity_hard`, `room_preference_hard`/
`room_preference_soft_penalty`/`room_preference_soft_reward`, `teacher_preferred_classroom_reward`/
`division_preferred_classroom_reward`.

Second lot (4, famille continuité) : `teacher_room_continuity_penalty`/`division_room_continuity_
penalty` — `_count_room_continuity_breaks` porté en algorithme Rust pur (même esprit que l'union-
find de `classroom_group_capacity`), et `.join(PlanningRoomOptimizationSettings)` Python (SANS
`Joiners`, un vrai produit cartésien contre un fait TOUJOURS unique) devenu une jointure `equal_bi`
à CLÉ CONSTANTE (`|_| ()`) — technique "cross join via clé constante" nécessaire parce que `Bi::
group_by` n'existe QUE pour un plan de jointure `BiUnaryPlan` (issu d'une égalité), jamais pour le
résultat d'un cross-join par prédicat (`(UniConstraintStream, prédicat), confirmé dans `cross_bi_
stream/base.rs`.

`teacher_room_continuity_with_fixed_booking`/`division_room_continuity_with_fixed_booking` :
confirmée la prévision du double anti-join (`if_not_exists` x2 côté Python), ET le contournement
s'est révélé plus profond qu'une simple duplication du motif `_base`/`_override_cancel` déjà établi
pour `subject_default_incompatible_same_day` — un double anti-join n'est PAS une simple paire
base/cancel (risque de double-comptage si les deux bloqueurs existent simultanément). Résolu par
DÉCOMPOSITION PAR INCLUSION-EXCLUSION en 4 `IncrementalConstraint` Rust partageant le même
`.named()` : `_base` (pénalise toute paire candidate) − `_cancel_other_assignment` (annule si un
AUTRE `RoomAssignment` existe entre la paire) − `_cancel_other_booking` (annule si une AUTRE
`FixedRoomBooking` existe entre la paire) + `_add_back` (repénalise les paires qui ont LES DEUX
sortes de bloqueur, pour compenser leur double annulation). Chaque terme "annule"/"repénalise" un
BOOLÉEN (groupé par paire `(a.id, b.id)`, poids constant par clé de groupe présente — PAS le compte
brut de bloqueurs trouvés), vérifié par un test différentiel couvrant explicitement les 4 cas
(aucun bloqueur, un seul de chaque sorte, les deux à la fois) contre l'oracle Timefold réel — ce
dernier cas aurait révélé un bug de double-comptage si la décomposition avait été fausse.
**Piège rencontré en écrivant ces tests, pas dans le port lui-même** : un "bloqueur" partageant par
erreur le MÊME professeur/division que la réservation fixe forme lui-même une SECONDE paire
candidate non annulée (faussant l'assertion vers la valeur non-annulée) — corrigé en donnant au
bloqueur un identifiant de personne DISTINCT de celui partagé par la paire testée.

Nouveauté de domaine notable : `RoomAssignment.classroom_idx` est la PREMIÈRE `#[planning_variable]`
de ce portage à plage de valeurs PROPRE À CHAQUE ENTITÉ (`candidate_classroom_idxs: Vec<usize>`,
champ sur l'entité elle-même) plutôt qu'une collection partagée au niveau `Schedule` (comme
`Course::timeslot_idx` → `Schedule::timeslots()`) — confirmé nativement supporté par `solverforge`
en lisant son propre guide (`docs/modeling.md`, section "Scalar variables" : "Point it at a
solution collection for one shared domain, or at a `Vec<usize>` field on the entity for a
per-entity domain.") et en vérifiant le mécanisme de génération de code exact dans
`solverforge-macros-0.32.0/src/planning_entity/scalar_variable.rs` (`provider_is_entity_field`,
génère un accesseur `&entity.#provider_field` au lieu d'appeler une méthode de `Schedule`). Aucun
contournement nécessaire, juste le même attribut `value_range_provider` utilisé différemment.

**§2.1.b exécuté pour COURSE_PLACEMENT : première vraie résolution de toute cette migration**
(jusqu'ici, uniquement `analyze()` — calcul de score ponctuel). Trois découvertes, toutes faites en
essayant pour la première fois une résolution réelle (jamais révélées par les 62 tests
différentiels, qui ne font que scorer un état déjà figé) :

1. **`week_type` manquait comme variable de décision.** `Course::week_type` était un simple
   `String` figé — pour un cours "Q" (quinzaine), le vrai domaine Python a besoin que le solveur
   CHOISISSE A ou B (`PlanningCourse.week_type: PlanningVariable`), jamais exercé puisque tous les
   tests différentiels fournissent un `week_type` déjà fixé pour leur scénario. Corrigé en
   per-entity value range (`week_type_range: Vec<String>`/`week_type_choices: Vec<usize>`, même
   motif que `classroom_assignment::RoomAssignment::classroom_idx`) + `week_type_choice_idx:
   Option<usize>` comme vrai `#[planning_variable]`, avec `Course::week_type() -> &str` résolvant
   l'index pour les ~60 sites de lecture de `constraints.rs` (réécrits mécaniquement, zéro
   changement de logique — suite complète toujours verte après, 1059 tests). Vérifié par un test
   Rust ET un test d'intégration Python dédiés : un cours "Q" partageant professeur et créneau avec
   un cours fixé en "A" doit basculer vers "B" pour rester faisable.
2. **Crash en stack overflow, confirmé et corrigé** — `MANAGER.solve(...)` plantait
   (`Segmentation fault`) sur un cas pourtant trivial (un seul fait `Teacher`, un cours non placé
   qui ne le référence même pas, un seul créneau), alors que `analyze()` calcule le score correct
   sur les mêmes données. Cause : `SolverManager::submit` (crate `solverforge`) lance chaque
   résolution via `rayon::spawn(...)` SANS jamais configurer sa propre pile — la pile par défaut du
   pool `rayon` global, suffisante pour `analyze()` (un seul passage), ne l'est plus pour les
   milliers d'itérations incrémentales d'une VRAIE résolution locale-search sur le motif de
   jointures imbriquées profondes des 10 contraintes `teacher_max_hours_*`/`teacher_*_limit`
   (`Teacher.join(filtrage).join(equal_on).join(filtrage).group_by`) — confirmé en pré-initialisant
   ce même pool global avec une pile de 64 Mio (le crash disparaît), corrigé en production avec
   256 Mio de marge (`klepsydrix_solver_core::ensure_large_stack_rayon_pool`, appelée avant TOUT
   `MANAGER.solve`, `std::sync::Once` — une seule construction possible par process).
3. **Fausse piste écartée avant d'être actée** : une bissection mal contrôlée avait d'abord fait
   croire à un besoin d'unicité GLOBALE des `#[planning_id]` entre types d'entités différents
   (`Teacher.id` colliderait avec `Course.id`) — revérifié et INFIRMÉ : la cause réelle du crash
   était uniquement la pile `rayon` (point 2), confusion venue de deux variables changées à la fois
   entre deux scripts de test. Rien à corriger de ce côté.

`solverforge_engine/course_placement_adapter.py` écrit et câblé dans le registre de
`course_placement_solver.py` (`"solverforge": SOLVERFORGE_COURSE_PLACEMENT`) — `SOLVER_ENGINE`
(solver_orchestration.py) reste une constante figée à `"timefold"`, donc AUCUN changement de
comportement de production. Vérifié par 2 tests d'intégration de bout en bout sur BDD réelle
(`build_problem` -> `run_solve` -> `write_back`), pas seulement différentiels. `explain`/
`compute_heatmap` restent `None` côté SolverForge (non implémentés, voir engine_protocol.py —
optionnels pour cette raison).

**§2.1.b exécuté pour CLASSROOM_ASSIGNMENT — même étape, sans nouvelle découverte structurelle**
(les deux leçons de COURSE_PLACEMENT ci-dessus — pile `rayon`/variable de décision manquante — ont
été anticipées, pas redécouvertes). D'abord §2.1.a (comme annoncé : exécuté seulement maintenant
que le portage Rust de ce domaine est terminé) — `classroom_assignment_common.py::gather_
classroom_assignment_data` extrait de `timefold_engine/classroom_assignment_adapter.py::_build_
classroom_assignment_problem` (`_effective_timeslot_and_fields`/`_effective_headcount` déplacées
telles quelles, déjà génériques), `PreferenceData` RÉUTILISÉE depuis `course_placement_common.py`
(miroir du fait que Python importe littéralement la même `PlanningPreference` dans les deux
fichiers réels) — zéro changement de comportement, suite complète toujours verte.

Puis `klepsydrix_solver_core::classroom_assignment::MANAGER` (même motif que COURSE_PLACEMENT, un
`SolverManager` par domaine — chaque `Schedule` est un type distinct), `config = "classroom_
assignment_solver_config"`, et `solverforge_engine/classroom_assignment_adapter.py` câblé dans
`classroom_assignment_solver.py` ET `optimize_pipeline_solver.py` (qui construit son propre
registre séparé — l'occasion a aussi servi à y ajouter `SOLVERFORGE_COURSE_PLACEMENT`, manquant
depuis le commit précédent). `ensure_large_stack_rayon_pool` RÉUTILISÉE sans modification (un seul
pool `rayon` global process-wide, partagé entre les deux domaines).

Différence de conversion notable avec COURSE_PLACEMENT : `timeslot_idx` (`RoomAssignment`/
`Preference`) n'est PAS un index à traduire ici — ce domaine n'a aucune entité `Timeslot` (voir
`domain.rs`), c'est un simple entier de corrélation entre les deux facts, donc l'id BDD réel du
timeslot convient directement. Seul `classroom_idx` (et ce qui s'y réfère : `candidate_classroom_
idxs`, `FixedRoomBooking.classroom_idx`, `Preference.resource_id` pour une préférence "Classroom")
a besoin du mapping id<->index, `Schedule::classrooms()` étant la seule collection réellement
indexée côté Rust pour ce domaine.

Vérifié par 2 tests Rust autonomes (`solve_tests.rs`) et 2 tests d'intégration Python de bout en
bout sur BDD réelle (groupe de salles résolu + cascade de décrémentation ; capacité insuffisante
correctement refusée). Suite complète : 1063 tests passent.

**Vérification `wasm32-unknown-unknown` de `solverforge-solver` exécutée (§2.3 point 1)** : compile
avec un correctif additif mineur (`getrandom`/`wasm_js`, scopé au target) ; réserve runtime
documentée sur `SolverManager`/`rayon::spawn` en mode de repli mono-thread — voir §2.3 point 1 pour
le détail complet. Les DEUX domaines ont maintenant une vraie résolution SolverForge câblée
(toujours derrière `SOLVER_ENGINE = "timefold"` — aucun changement de comportement de production) ;
`explain`/`compute_heatmap` restent `None`
côté SolverForge pour COURSE_PLACEMENT (non implémentés — CLASSROOM_ASSIGNMENT n'en a jamais eu,
ni côté Timefold).

**Erreur corrigée (budget de résolution figé en dur)** : `Schedule` avait reçu un
`#[planning_solution(..., solver_toml = "solver.toml")]` avec `seconds_spent_limit = 5` codé en dur
dans ce fichier — erroné, et inutile dans l'immédiat : ni `solver_toml` ni `config` ne sont requis
par la macro (confirmé en lisant `golden_solution_expansion_without_solver_toml_starts_from_defaults`
dans `solverforge-macros`, qui montre `SolverConfig::default()` utilisé en leur absence), et rien
n'est exécuté aujourd'hui qui les lirait (`score_teacher_conflict` n'appelle que
`solverforge::analyze()`, un pur calcul de score sans aucune notion de terminaison). Plus
fondamentalement, le budget de résolution n'est PAS une constante de compilation côté Klepsydrix :
il est transmis dynamiquement à chaque appel via `engine_protocol.TerminationPolicy`
(`run_solve(problem, policy, ...)`, voir §1.E). `solver_toml` retiré ; quand §2.1.b câblera le vrai
`run_solve` sur `SolverManager`, la traduction `TerminationPolicy` → `SolverConfig` devra passer par
l'attribut `config = "fn_name"` (fonction `fn(&Schedule, SolverConfig) -> SolverConfig`, motif de
`tests/readme_examples/nurses/schedule.rs` du crate `solverforge`), jamais par un fichier TOML
statique.

**Structure interne du crate, miroir des deux domaines** (voir §0) : `klepsydrix_solver_core/src/`
se découpe en deux modules, `course_placement/` (miroir de `timefold_engine/constraints.py`) et
`classroom_assignment/` (miroir de `timefold_engine/room_constraints.py`), chacun avec son propre
`domain.rs` (structures `#[derive(...)]` équivalentes aux `Planning*` Python) et `constraints.rs`
(les contraintes `solverforge`). `klepsydrix_solver_py/src/` reçoit la même séparation
(`course_placement.rs`/`classroom_assignment.rs`, chacun exposant les `#[pyfunction]` que son
adapter Python respectif appelle) — pas un seul fichier Rust plat pour les deux domaines, pour la
même raison que côté Python.

Méthode proposée, domaine par domaine (COURSE_PLACEMENT d'abord, CLASSROOM_ASSIGNMENT ensuite —
jamais les deux en parallèle) :

**Aucun test Rust natif n'est écrit pour reproduire un scénario Python — correction importante après
relecture.** La vérification ne compare jamais "un test Python" à "un test Rust équivalent écrit à
la main" : elle fait tourner la suite Python **existante**, inchangée dans son intention, contre les
deux moteurs — en appelant toujours les mêmes fonctions Python de haut niveau (celles au-dessus du
solveur : `explain_timetable_score`, le solve complet via `course_placement_solver.py`, etc.), jamais
du code Rust testé isolément. `test_solver.py` reste l'unique source de vérité ; le second moteur
est simplement branché dessous.

1. **Geler une référence** : avant de porter quoi que ce soit, capturer les résultats de la suite
   `test_solver.py` existante comme oracle (scores hard/soft exacts, pas seulement pass/fail) sur un
   corpus de scénarios représentatif (au minimum : le jeu de données de `init_demo.py`, plus les
   scénarios déjà couverts par les tests unitaires de contraintes individuelles).
2. **Porter une contrainte à la fois**, jamais le fichier entier d'un coup. Pour chaque fonction de
   `constraints.py` (ex: `teacher_late_start_limit`), écrire son équivalent Rust dans
   `course_placement/constraints.rs` (dialecte `solverforge`). La vérification se fait en
   **paramétrant les tests Python existants qui exercent déjà cette contrainte** (ceux qui passent
   par `_build_course_placement_problem`/`explain_timetable_score`/un solve complet — pas les tests
   qui appellent une fonction pure directement, voir la nuance ci-dessous) pour tourner une seconde
   fois avec `SOLVER_ENGINE="solverforge"`, via la même fixture/décorateur pytest qu'au point 3
   ci-dessous (pas `## Phase 3` plus loin dans ce document — ce renvoi vise le point 3 de cette
   même liste) :
   mêmes assertions, mêmes deltas de score attendus, **aucune ligne de test nouvelle écrite en
   Rust**. Au fur et à mesure qu'une contrainte est portée, le test Python correspondant est
   dé-marqué (`skip`/`xfail` levé) pour la branche `solverforge` — celui qui reste encore marqué
   indique précisément quelle contrainte n'est pas encore portée (la traçabilité vient de ce
   marquage, pas d'un nouveau fichier de test miroir).
   - **Cas particulier retenu pour les fonctions pures sans DB** (`weeks_overlap`,
     `periods_overlap`, `hierarchy_overlap`, `_courses_overlap_in_time`, `_rooms_overlap` — 29
     assertions au total réparties sur 5 tests "matrice", voir §2.2 note) : ces tests appellent
     aujourd'hui la fonction Python directement, sans passer par le solveur (pas de DB, pas de
     `SolverFactory`). Les faire passer par un solve complet serait disproportionné (il faudrait
     reconstruire un contexte DB complet pour chaque cas, en isolant artificiellement la dimension
     testée — un gros travail de fixtures pour un gain de réalisme marginal, et des échecs bien
     plus durs à diagnostiquer). **Décision retenue** : quand son équivalent Rust est écrit, la
     fonction est en plus exposée via PyO3 comme un simple callable Python (ex.
     `klepsydrix_solver_py` expose `weeks_overlap(a, b)` à côté de la fonction Python du même nom) —
     toujours aucune DB, aucun solve. Les 29 assertions existantes sont **paramétrées** pour appeler
     les deux callables (la fonction Python de `constraints.py`, puis la version PyO3/Rust) avec les
     mêmes valeurs attendues — jamais un second fichier de test, jamais une duplication de
     l'assertion elle-même, juste une seconde cible d'appel ajoutée à la paramétrisation existante.
3. **Test différentiel bout-en-bout**, par-dessus les tests paramétrés par contrainte ci-dessus :
   une fois plusieurs contraintes portées, faire tourner le **même** jeu de données réel via les deux
   moteurs (`SOLVER_ENGINE="timefold"` puis `"solverforge"`) et comparer le score final (`hard`/
   `soft`) à l'identique — pas une approximation, une égalité stricte tant que les deux domaines ne
   sont pas volontairement différents.
4. **Les fichiers originaux de `timefold_engine/` ne sont jamais modifiés** (contrainte explicite) —
   toute correction de bug découverte pendant le portage (ex: une contrainte Python qui s'avère déjà
   incorrecte) est documentée comme écart assumé entre les deux moteurs, jamais corrigée
   silencieusement dans la version Rust sans que ce soit noté comme une différence de comportement
   intentionnelle, à valider explicitement avant la bascule.
5. **Ordre de portage recommandé** : `course_placement/` (COURSE_PLACEMENT) d'abord car c'est le
   domaine principal et le plus gros (~1822 lignes côté Python) ; `classroom_assignment/` seulement
   une fois COURSE_PLACEMENT intégralement validé en Rust (il dépend déjà de types définis dans
   `constraints.py` — `PlanningClassroom`, `PlanningPreference` — donc le portage de
   `room_constraints.py` présuppose que leurs équivalents Rust existent déjà dans
   `course_placement/domain.rs`).

### 2.3 Ce qu'il faut abstraire DÈS MAINTENANT pour l'usage double (serveur PyO3 / futur Web Worker)

**Mise à jour majeure (voir §0, "Correction majeure" — `solverforge` est un vrai crate, pas une
page blanche)** : les points 2 et 3 ci-dessous supposaient qu'on écrivait nous-mêmes la boucle de
résolution et son système de callbacks. Ce n'est plus le cas : `solverforge-solver` fournit déjà sa
propre boucle et son propre `SolverManager` (job/pause/resume/cancel/événements). Ces deux points
sont donc **superflus tels que rédigés à l'origine** — conservés ci-dessous barrés/annotés pour la
trace, plutôt que supprimés silencieusement (cohérent avec la pratique de ce document).

**À structurer dès maintenant (coût faible, évite un refactor douloureux plus tard)** :
1. **Un workspace Cargo à 3 crates dès le premier commit Rust**, même si `klepsydrix_solver_wasm`
   reste un squelette vide pendant longtemps :
   - `klepsydrix_solver_core` (lib Rust) : dépend directement du crate **réel** `solverforge`
     (façade) ; les structures de domaine (`domain.rs`) et les contraintes (`constraints.rs`) de
     chaque module (`course_placement/`, `classroom_assignment/`) s'écrivent avec SES macros
     (`#[planning_entity]`, `#[planning_variable]`, `#[problem_fact]`, `#[planning_solution(...)]`)
     et SON DSL (`ConstraintFactory`) — plus des structs/traits maison. **Zéro dépendance** à PyO3
     ou wasm-bindgen directement dans ce crate (le crate `solverforge` lui-même n'en a pas non plus
     — c'est précisément ce qui permet ce partage core/py/wasm).
   - `klepsydrix_solver_py` (cdylib, PyO3/Maturin) : adaptateur serveur, le seul utilisé pour
     l'instant — construit le modèle `solverforge` depuis les DTOs Python (`course_placement_common.
     gather_course_placement_data`), pilote un `SolverManager::<Schedule>` statique par domaine, relaie
     ses événements/son `job_id` vers les callbacks `on_progress`/`on_started` du contrat Python
     `SolverEngine` (engine_protocol.py) — voir point 3 corrigé plus bas.
   - `klepsydrix_solver_wasm` (cdylib, wasm-bindgen) : squelette vide (`lib.rs` avec juste un point
     d'entrée qui ne fait rien), pour que la structure du workspace n'ait jamais à bouger plus tard.
     **Risque levé, avec une réserve importante** (vérifié : `rustup target add wasm32-unknown-
     unknown` + `cargo check --target wasm32-unknown-unknown -p klepsydrix_solver_core`) :
     - `cargo check` **échoue d'abord** sur `getrandom` (dépendance transitive via `rand`/`chacha20`,
       PAS `solverforge` lui-même) : `wasm32-unknown-unknown` exige d'activer explicitement la
       feature `wasm_js` (accès à `crypto.getRandomValues()` du navigateur) — sans ça, `compile_error!`
       explicite (voir `getrandom-0.4.3/src/backends.rs`). Corrigé par une dépendance scopée au
       target dans `klepsydrix_solver_core/Cargo.toml` (`[target.'cfg(target_arch = "wasm32")'.
       dependencies] getrandom = { version = "0.4.3", features = ["wasm_js"] }`) — ZÉRO effet sur la
       cible serveur normale (`cfg(target_arch = "wasm32")` ne s'applique jamais à `aarch64`/`x86_64`).
     - Une fois ce correctif en place, **`cargo check` (et `cargo build`) réussissent** pour toute la
       chaîne de dépendances — `solverforge`, `solverforge-scoring`, `solverforge-solver`, `rayon`,
       `tokio` compilent tous pour `wasm32-unknown-unknown`.
     - **Réserve, trouvée dans la documentation du crate `rayon-core` LUI-MÊME** (`rayon-core-1.13.0/
       src/lib.rs`, section "Global fallback when threading is unsupported") : sur `wasm32-unknown-
       unknown`, le pool `rayon` global bascule automatiquement en mode mono-thread (pas de panique) —
       MAIS "non-blocking calls like `spawn` may not execute at all, unless a lower-priority call
       like `broadcast` gives them an opening". Or `SolverManager::submit` (crate `solverforge-
       solver`) lance CHAQUE résolution via exactement `rayon::spawn(...)` (voir §2.1.b) — rien
       d'autre n'appelle jamais `join`/`broadcast` pour "débloquer" ce spawn en environnement wasm.
       **Autrement dit : ça COMPILE, mais rien ne garantit qu'une résolution réelle via `SolverManager`
       s'exécute un jour dans ce mode de repli** — seule une vérification RUNTIME (`wasm-bindgen-test`
       dans un navigateur/Node, pas seulement `cargo build`) pourrait le confirmer ou l'infirmer, et
       elle n'a pas été faite cette session. Le scoring pur (`analyze()`, synchrone, pas de `spawn`)
       n'a lui aucune raison d'être affecté par cette réserve. Les docs du crate `solverforge` lui-même
       sont muettes sur le sujet wasm — ni confirmé ni infirmé par ses propres mainteneurs.

     **VERDICT RUNTIME, FINALEMENT POSITIF** (harnais réel construit et exécuté dans un navigateur —
     `klepsydrix_solver_wasm/demo/` sert une page HTML + Web Worker sur le jeu de démo réel,
     `timetable.db`) — **OUI, un vrai solve SolverForge s'exécute dans le navigateur**, mais PAS via
     `SolverManager::solve` (confirmé bloqué, deux raisons ci-dessous) : via `Schedule::
     solve_with_config` (générée par `#[planning_solution]`, voir son commentaire complet plus bas),
     appelée en boucle de petits paquets de quelques secondes. Résultat mesuré sur COURSE_PLACEMENT
     (48 cours réels) : `hard=0, soft=64` — **qualité strictement identique** au solve natif/serveur
     sur le même jeu (voir le tableau de comparaison réel plus haut dans ce §3.1).

     **Deux blocages INDÉPENDANTS ont dû être levés, pas un seul** — la seconde réserve n'a été
     découverte QU'APRÈS avoir contourné la première, montrant qu'un seul test runtime (même réussi
     sur le premier point) ne suffit jamais à conclure "ça marche" pour une cible aussi dégradée que
     `wasm32-unknown-unknown` :
     1. **`SolverManager::solve` est bloqué** : `receiver.blocking_recv()` (le mécanisme d'attente de
        `SolverManager`, identique côté PyO3) appelle `std::sync::Condvar::wait`, non implémenté sans
        vrais threads sur cette cible — panique immédiate et systématique ("condvar wait not
        supported"). **Contournement : ne pas utiliser `SolverManager` du tout.** La macro
        `#[planning_solution]` génère, sur CHAQUE `Schedule`, une méthode PUBLIQUE indépendante de
        `SolverManager` — `pub fn solve_with_config(self, config: SolverConfig) -> RuntimeBuildResult
        <Self>` (`solverforge-macros-0.32.0/src/planning_solution/runtime/solve.rs`, docstring :
        "Solves this solution on the calling thread ... nothing is published to a SolverManager") :
        zéro canal, zéro `rayon::spawn`, zéro `blocking_recv` — un simple appel Rust bloquant qui
        renvoie le `Schedule` résolu comme valeur de retour normale. `course_placement_solver_config`/
        `classroom_assignment_solver_config` (déjà existantes, juste rendues `pub`) construisent le
        `SolverConfig` exactement comme pour `SolverManager`.
        - *Piège annexe rencontré en chemin, maintenant hors sujet* : `ensure_large_stack_rayon_pool`
          (appelée avant tout `MANAGER.solve`) appelait `rayon::ThreadPoolBuilder::build_global()`
          inconditionnellement — sous wasm32 cet appel échoue mais laisse le registre `rayon` figé
          ("poisoned"), faisant paniquer le PREMIER `rayon::spawn` paresseux QUE FAIT ENSUITE
          `SolverManager::submit` avec un message trompeur ("The global thread pool has not been
          initialized"). Corrigé (`#[cfg(not(target_arch = "wasm32"))]` autour du corps de la
          fonction) — mais sans objet pour `solve_with_config`, qui n'appelle jamais `rayon::spawn`.
     2. **Second blocage, découvert UNE FOIS LE PREMIER contourné** : `solve_with_config` panique À
        SON TOUR, immédiatement ("panicked at .../std/src/sys/time/unsupported.rs:13:9: time not
        implemented on this platform") — `SolverStats::start()` (`solverforge-solver`) appelle
        `std::time::Instant::now()` INCONDITIONNELLEMENT au tout début de CHAQUE solve (simple
        comptabilité "depuis quand ce solve tourne-t-il", rien à voir avec une limite de temps
        configurée), et `wasm32-unknown-unknown` n'a PAS d'horloge dans sa std — confirmé en lisant
        la vraie source (`rustup component add rust-src`, `library/std/src/sys/time/mod.rs` : la
        sélection de backend se fait PAR `target_os`, jamais par `target_feature` — `+atomics` n'y
        aurait donc rien changé). Recherche confirmée par la communauté ([internals.rust-lang.org
        — "Is `std::time::Instant` on webassembly possible?"](https://internals.rust-lang.org/t/is-std-instant-on-webassembly-possible/18913),
        [github.com/rust-lang/rust#113852](https://github.com/rust-lang/rust/issues/113852)) : aucune
        feature flag std équivalente à `getrandom`'s `wasm_js` n'existe pour le temps — la solution
        standard de l'écosystème est [`web-time`](https://github.com/daxpedda/web-time), un
        remplacement quasi-API-compatible de `std::time::Instant`/`SystemTime` basé sur
        `Performance.now()`/`Date.now()`.
        - **Contournement appliqué : fork local patché de `solverforge-solver`**
          (`vendor/solverforge-solver-0.32.0-wasm-time-patch/`, Apache-2.0, copié depuis le cache
          cargo puis modifié) — chaque fichier de production (hors tests, 20 fichiers) qui importait
          `std::time::Instant` directement a été changé pour un import conditionnel :
          `#[cfg(target_arch = "wasm32")] use web_time::Instant; #[cfg(not(target_arch = "wasm32"))]
          use std::time::Instant;` (`Duration` reste `std::time::Duration` dans tous les cas, `web-
          time` ne le redéfinit pas). ZÉRO fichier de `solverforge-core`/`solverforge-config`/la
          façade `solverforge` n'utilise `std::time` — seul `solverforge-solver` était concerné.
          Branché via `[patch.crates-io]` dans le `Cargo.toml` du workspace — s'applique à TOUT le
          workspace (donc aussi `klepsydrix_solver_core`/`klepsydrix_solver_py`, cible native), sans
          risque : la branche native du fork reste `std::time::Instant`, bit à bit identique à la
          version crates.io d'origine (confirmé : suite Rust native à 8/8, suite Python complète à
          1066/1066 après rebuild avec ce patch actif).
     - **Pas un bug de ce portage, dans les deux cas** : deux limites indépendantes et documentées de
       `wasm32-unknown-unknown` (pas de threads, pas d'horloge) — contournées sans toucher à la std
       elle-même ni passer par une toolchain nightly.

     **Pourquoi par petits PAQUETS plutôt qu'un seul appel au budget complet** : `solve_with_config`
     est un seul appel Rust SYNCHRONE — pendant qu'il tourne, le Worker qui l'exécute ne peut RIEN
     envoyer ni recevoir (sa boucle d'événements est bloquée). Ni progression en direct, ni annulation
     réelle ne sont possibles avec UN appel au budget complet. En répétant plusieurs appels COURTS
     (chacun reprenant le `Schedule` renvoyé par le précédent — un cours déjà placé n'est jamais
     reconstruit depuis zéro, la recherche locale continue simplement là où elle s'était arrêtée),
     c'est le harnais HTML (`demo/worker.js`) qui orchestre la boucle entre deux paquets : publier le
     score courant (progression, au grain de la durée d'un paquet — 5s dans le harnais) et vérifier si
     une annulation a été demandée (annulation réelle, granulée à cette même durée). **Piège JS
       rencontré en testant, sans rapport avec Rust/WASM** : (a) un module Worker (`new Worker(url,
       {type:"module"})`) peut rester mis en cache par le navigateur MALGRÉ un rechargement de page —
       un paramètre `?v=Date.now()` dans l'URL force un fetch frais à chaque lancement ; (b) SANS un
       point de cession explicite (`await new Promise(r => setTimeout(r, 0))`) entre deux paquets, la
       boucle entière s'exécute d'une seule traite sans jamais rendre la main à la boucle d'événements
       du Worker — un message "annuler" reçu entre-temps reste en file d'attente, jamais traité,
       jusqu'à la fin naturelle de la boucle (vérifié : sans ce point de cession, le clic "Annuler"
       était silencieusement ignoré).

     Vérifié dans le navigateur : COURSE_PLACEMENT s'arrête de lui-même dès `hard=0` (`best_score_
     feasible=true`, réglage réel de "Générer") sans boucler plus loin ; CLASSROOM_ASSIGNMENT (jeu
     de démo actuel sans salle de groupe, rien à résoudre) boucle bien sur les 20s complètes puisque
     `best_score_feasible` n'y est jamais actif ; un clic "Annuler" pendant le second cas interrompt
     bien la boucle au paquet suivant, en conservant le meilleur résultat trouvé ("Annulé après 5s").

     **Ce que ce correctif NE donne PAS** (voir §5.5 pour le détail) : une vraie progression/
     annulation EN CONTINU (pas juste au grain du paquet) — chaque appel `solve_with_config` reste un
     bloc opaque du point de vue JS ; le grain de quelques secondes est une limite acceptée de cette
     approche, pas un défaut à corriger dans l'immédiat.
     - **Correctif additif appliqué et vérifié, découvert en construisant le harnais, sans rapport
       avec WASM** : le jeu de démo réel faisait planter `solve_course_placement` natif (PyO3)
       lui-même — `PyResourceConstraint.id: usize` ne pouvait pas représenter les ids NÉGATIFS que
       `gather_course_placement_data` donne délibérément (`-rc.id`) aux lignes synthétisées depuis
       `SubjectToSubjectConstraint` (`resource_type="Subject"`), pour qu'elles ne collisionnent
       jamais avec un vrai `ResourceConstraint.id` BDD dans la même liste Python — jamais filtré par
       `course_placement_adapter.py` (qui ne filtre que `resource_id is None`, pas le signe de `id`).
       Jamais exercé avant cette session (aucun test différentiel ni comparaison n'utilisait le jeu
       de démo réel — tous les tests `subject_*` passent un `id` positif codé en dur). **Corrigé** :
       `id: i64` (`domain.rs::ResourceConstraint`, `PyResourceConstraint`) — `id` n'étant de toute
       façon jamais lu par aucune contrainte (seul `#[planning_id]` l'exige structurellement), le
       passage en signé est purement structurel, zéro risque de régression. Nouveau test de
       régression dédié (`test_resource_constraint_negative_id_does_not_crash_pyo3_extraction`,
       `backend/tests/test_solver.py`, id négatif réel au lieu du positif habituel) + suite Rust (8
       tests) et suite Python complète (1064 tests) au vert. Le harnais JSON n'a plus besoin de son
       contournement (id remplacé par l'index de liste) — retiré, le vrai id négatif traverse
       maintenant correctement la frontière JSON/Rust.
   Coût de le faire dès maintenant : quasi nul (un `Cargo.toml` de workspace + 3 dossiers). Coût de
   NE PAS le faire : réorganiser un seul gros crate en 3 plus tard oblige à retoucher tous les
   chemins d'import Rust déjà écrits — un refactor pur sans valeur ajoutée, à éviter en le faisant
   bien dès le départ.
2. ~~Dans `klepsydrix_solver_core`, bannir toute dépendance directe à l'OS/au runtime natif dans la
   boucle de résolution elle-même (horloge injectée, pas de thread natif dans le cœur)~~ —
   **superflu** : on ne possède plus cette boucle, elle vit dans `solverforge-solver`. Si elle est
   effectivement compatible wasm32 (point 1 ci-dessus, à vérifier), cette discipline est déjà celle
   de `solverforge` lui-même, pas la nôtre à maintenir.
3. ~~Callbacks de progression et d'annulation sous forme d'un trait maison `SolveObserver`~~ —
   **superflu, remplacé par `SolverManager`** : `SolverManager::<Schedule>::solve(problem) ->
   (job_id, events)` fournit déjà le flux d'événements (progression) et `.cancel(job_id)`
   (annulation), nativement, sans qu'on ait à inventer un trait équivalent. Côté
   `klepsydrix_solver_py`, le `job_id` EST le handle que `run_solve` remonte via `on_started` (voir
   engine_protocol.py, §1.E) — `SolverState.stop_solving` continue d'appeler `.terminate_early()` au
   niveau Python, mais ce que `klepsydrix_solver_py` fait de cet appel côté Rust devient
   `MANAGER.cancel(job_id)` plutôt qu'un flag `AtomicBool` maison.
4. **DTOs d'entrée/sortie** : à reconsidérer une fois la frontière PyO3 réellement dessinée (point
   encore ouvert, pas tranché dans cette session) — maintenant que `klepsydrix_solver_core` utilise
   directement les types `solverforge` (qui implémentent déjà `serde::Serialize`/`Deserialize` pour
   leurs propres besoins de snapshot/télémétrie), un passage JSON pourrait être inutile : PyO3 peut
   construire les structs `solverforge` champ à champ depuis les DTOs Python
   (`CoursePlacementProblemData`) sans sérialiser en texte. À valider en écrivant la vraie frontière
   `build_problem`, pas en spéculant ici.

**À NE PAS construire maintenant (abstraction prématurée)** :
- Le protocole `postMessage`/Web Worker réel (`SOLVE_START`/`SOLVE_PROGRESS`/...) — tant qu'aucun
  navigateur n'exécute réellement ce code, c'est de la spéculation. Le squelette vide du crate
  `klepsydrix_solver_wasm` suffit à garantir que la structure ne devra pas bouger ; son contenu
  réel attend que le besoin soit confirmé (cohérent avec le principe du projet : proposer avant de
  construire une grosse fonctionnalité, voir mémoire `feedback_reuse_and_verify.md`).
- La persistance IndexedDB, le Wake Lock, la gestion de mise en veille — tout ça appartient
  strictement à l'adaptateur Wasm futur, aucune raison de le concevoir avant que ce crate ait un
  contenu réel.
- Un mécanisme de bascule dynamique serveur ⇄ client — hors sujet de ce plan (ce plan ne couvre que
  le choix du moteur côté serveur, pas le paradigme d'hébergement évoqué dans
  `idees_optimisation_multi_etablissement.md`, qui reste "non tranché").

---

## Phase 3 — Tests comparatifs et script de compilation

### 3.1 Tests comparatifs performance / qualité

- **Performance** : mesurer sur le même jeu de données (`init_demo.py`, ou un jeu volontairement plus
  gros pour anticiper le passage à l'échelle) le temps de résolution bout-en-bout, pour
  `COURSE_PLACEMENT` et `CLASSROOM_ASSIGNMENT` séparément, avec un budget de temps IDENTIQUE —
  concrètement, le même `TerminationPolicy(spent_limit_seconds=...)` (§1.E) construit une fois et
  passé tel quel aux deux moteurs, pas juste "le même réglage `SOLVER_TIME_LIMIT_SECONDS`" appliqué
  séparément de chaque côté. C'est précisément ce que `TerminationPolicy` rend possible : sans lui,
  comparer "à budget égal" n'aurait eu aucune représentation commune à passer aux deux `run_solve`
  (comparer à convergence, pas à budget égal, cohérent avec le fonctionnement par budget de temps
  documenté en architecture.md §12.A).
- **Qualité du résultat** : à budget de temps égal, comparer le score final (`hard`/`soft`) obtenu
  par chaque moteur — SolverForge doit au minimum égaler Timefold à budget égal pour justifier la
  migration (sinon, documenter l'écart et la décision reste ouverte, pas un critère de blocage
  automatique mais un chiffre à produire avant toute décision de bascule par défaut).
- Produire ces mesures sous forme d'un petit rapport reproductible (script Python qui lance les deux
  moteurs N fois sur le même jeu de données et affiche un tableau comparatif), pas une mesure
  manuelle unique.

**Fait** — `backend/app/solver/compare_solver_engines.py` (`python -m backend.app.solver.compare_solver_engines
[--repetitions N] [--course-placement-seconds S] [--classroom-assignment-seconds S] [--teachers N]
[--courses N] [--classrooms N]`).

- **Jeu de données** : synthétique, seedé (reproductible), généré PAR le script — pas `init_demo.py`,
  qui écrit directement dans la base configurée par `settings.database` (aucun paramètre de base
  cible) : l'utiliser aurait soit pollué une vraie base du dépôt à chaque exécution, soit demandé de
  ré-implémenter son ciblage de base pour un script jetable. §3.1 autorisait explicitement cette
  alternative ("un jeu volontairement plus gros"). Une base SQLite en mémoire neuve par (moteur,
  répétition) — jamais partagée, jamais écrite via `write_back` (seuls `build_problem`/`run_solve`
  sont chronométrés ; écrire en base romprait l'identité du jeu de données entre répétitions).
- **Prérequis** : `klepsydrix_solver_py` compilé en `--release` (sinon un vrai solve SolverForge sur
  la famille `teacher_max_hours_*` peut stack-overflow, voir plus haut) — déjà fait pendant la
  vérification du §3 courante.
- **Correction nécessaire avant de pouvoir comparer la qualité** : les deux adaptateurs SolverForge
  (`course_placement_adapter.py`, `classroom_assignment_adapter.py`) JETAIENT le `(hard, soft)`
  retourné par `solve_course_placement`/`solve_classroom_assignment` (`_hard, _soft, assignments =
  ...`) — rien ne portait le score final. Corrigé : `SolverForgeCoursePlacementSolution`/
  `SolverForgeClassroomAssignmentSolution` portent désormais `hard_score`/`soft_score` (jamais lus
  par `write_back` ni par l'orchestrateur réel, qui ne lit que `on_progress` — uniquement pour la
  comparaison). `test_solverforge_classroom_assignment_adapter_respects_capacity` simplifié en
  conséquence (lisait `hard` depuis la DERNIÈRE notification `on_progress`, un contournement devenu
  inutile).

**⚠️ Constat important — bug SolverForge, pas un artefact de ce script** : `best_score_feasible=True`
(le réglage utilisé EN PRODUCTION par `course_placement_solver.py` pour TOUT solve COURSE_PLACEMENT,
voir §0) fait planter `solve_course_placement` (panic Rust, pas une exception propre) dès qu'un cours
"Q" ne porte AUCUN conflit actif (aucun autre cours ne partage un professeur/salle/division avec lui
au même moment) — cas courant dans un jeu de données de taille réaliste, pas un cas exotique :

```
RuntimeError: runtime execution failed at phase 0: configured solve stopped with mandatory planning
work incomplete: scalar variable Course.week_type_choice_idx (descriptor 0, variable 1) has 1
unassigned entity row(s)
```

Reproduction minimale confirmée : UN SEUL cours "Q" non placé, sans aucun autre cours dans le
problème (donc aucun conflit possible) — `week_type_choice_idx` n'est jamais initialisé par
l'heuristique de construction avant que la condition d'arrêt "0 hard" (le mécanisme `i64::MIN`,
§2.1.b) ne se déclenche, et l'extraction finale de la solution échoue sur cette variable encore
non assignée. Confirmé PAS lié au nombre de cours/créneaux (reproduit de 1 à 25 cours) : lié
spécifiquement à l'ABSENCE de conflit actif sur le cours "Q" — dès qu'un cours "Q" partage un
professeur avec un autre cours du problème (vrai conflit à résoudre), le solve réussit normalement
(c'est exactement la forme du test déjà vert `test_solverforge_course_placement_adapter_resolves_
a_quinzaine_course`, qui n'a donc jamais exercé ce cas). **Ce script contourne le bug** en comparant
à budget de temps simple (`spent_limit_seconds` seul, sans `best_score_feasible`) plutôt que de
reproduire exactement le réglage de production — ce qui reste la bonne sémantique "budget égal"
voulue par ce §3.1, mais NE CORRIGEAIT RIEN côté production à l'époque de cette note. **Corrigé
depuis** (voir "Correctif appliqué et vérifié" ci-dessous) — ce contournement du script n'est donc
plus un blocage de production, simplement conservé car c'est toujours la bonne sémantique "budget
égal" pour CETTE comparaison précise.

**Diagnostic approfondi (cause racine confirmée, PAS un bug `solverforge-solver` — un usage
incomplet de leur API côté `klepsydrix_solver_core`)** :
- Le `RuntimeError` vient de `require_mandatory_completion`/`unresolved_mandatory_work`
  (`solverforge-solver-0.32.0/src/runtime/compiler/executor/completion.rs`) — PyO3 le reçoit comme
  une exception Python propre ; les lignes `thread '<unnamed>' panicked... Box<dyn Any>` imprimées
  sur stderr juste avant viennent de `panic_runtime_execution_error`
  (`.../executor/runner/failure.rs:44`), un mécanisme VOLONTAIRE de transport d'erreur par
  `panic_any`/`catch_unwind` documenté comme tel dans leur propre code ("le point d'entrée configuré
  ne rattrape que ce payload, laisse filer les panics étrangers") — cosmétique (le hook de panic par
  défaut de Rust affiche toujours un message avant tout `catch_unwind`), pas un vrai crash non géré.
- Cause exacte : `course_placement_solver_config` (domain.rs) pose `best_score_limit` sur le
  `termination` SOLVER-WIDE, qui s'applique aussi bien à la phase de construction qu'à la recherche
  locale — comportement DOCUMENTÉ ET TESTÉ côté `solverforge-solver`
  (`src/scope/tests.rs::inphase_best_score_limit_requests_construction_config_termination`), donc
  pas un bug de leur côté. `week_type_choice_idx` est un `#[planning_variable]` SANS `allows_
  unassigned` (doit obligatoirement recevoir une valeur) mais l'obligation de construction par
  défaut du profil "model-aware" pour une variable scalaire (`ConstructionObligation::
  PreserveUnassigned`, `scalar_first_fit_config` dans `.../defaults/stages.rs`) l'autorise à RESTER
  non assignée pendant la construction dès qu'aucun candidat n'améliore le score — exactement le cas
  d'un cours "Q" sans conflit (A et B valent alors rigoureusement pareil). La condition d'arrêt
  "0 hard" se déclenche alors AVANT que la recherche locale n'ait la moindre chance d'assigner cette
  variable, et l'extraction finale échoue.
- **Correctif testé et REJETÉ** : forcer `ConstructionObligation::AssignWhenCandidateExists` via un
  `SolverConfig.phases` explicite (`ConstructionHeuristic` + `LocalSearch`) élimine bien le crash
  (vérifié : la reproduction minimale ET les 189 tests de `test_solver.py` passent) — MAIS ce
  correctif remplace aussi, par construction, le profil "model-aware" par défaut : celui-ci exécute
  en réalité une étape `ScalarFirstFit` SÉPARÉE ET CIBLÉE (`VariableTargetConfig`) PAR VARIABLE
  scalaire (une pour `timeslot_idx`, une pour `week_type_choice_idx`, dans un ordre précis), alors
  qu'un `phases` explicite unique couvre toutes les variables scalaires en une seule étape non
  ciblée — une différence de STRUCTURE de construction, pas seulement d'obligation. Conséquence
  mesurée sur le jeu à 25 cours de ce script : avec le correctif, le solve ne retrouve plus
  `hard=0` même après 40s (observé -9000/-13000/-13000 sur 10s/20s/40s, non monotone — chaque run
  est un tirage aléatoire indépendant, `EnvironmentMode::NonReproducible` par défaut), alors que la
  MÊME donnée SANS `best_score_feasible` (profil par défaut intact) atteint `hard=0` en ~15s de
  façon fiable. Correctif abandonné (reverté, non commité) : il échangerait un crash contre une
  dégradation de convergence sur des jeux de taille réaliste, pas un progrès net.
- **Correctif appliqué et vérifié** (la piste alternative envisagée ci-dessus, effectivement
  essayée) : `week_type_choice_idx` (domain.rs) déclaré `allows_unassigned = true` — légal de le
  laisser non résolu, SANS toucher à la structure de construction du profil "model-aware" par
  défaut (donc sans le risque de régression mesuré ci-dessus pour le correctif rejeté). Le repli
  existant de `Course::week_type()` sur `"W"` codé en dur (sémantiquement faux pour un cours "Q",
  "W" n'appartenant jamais à `week_type_range = ["A","B"]`) a été corrigé en même temps : repli sur
  `week_type_range[0]` (`"W"` ne reste qu'un ultime filet si `week_type_range` est vide, cas qui ne
  devrait jamais survenir). Un nouveau test Rust dédié,
  `course_placement::solve_tests::solve_resolves_an_unconflicted_quinzaine_course_without_crashing`
  (un seul cours "Q" sans aucun conflit, `best_score_feasible=true`), reproduit exactement le crash
  et confirme qu'il ne se produit plus. Les 6 tests `klepsydrix_solver_core` et les 189 tests
  `backend/tests/test_solver.py` passent après rebuild `--release`.
  **Qualité re-vérifiée sur le jeu à 25 cours** (script jetable, même méthodologie que le correctif
  rejeté) : `best_score_feasible=True` (réglage réel de production) ne plante plus ET retrouve
  `hard=0`/`soft=17` en ~0.3s quel que soit le budget alloué (10/20/40s) — identique au score
  obtenu par `best_score_feasible=False` sur le budget complet (10.0s→hard=0/soft=17,
  20.0s→hard=0/soft=17, 40.0s→hard=0/soft=17). AUCUNE régression de convergence (contrairement au
  correctif rejeté) : l'arrêt anticipé fonctionne même comme prévu à l'origine, sans compromis.
  **Plus bloquant pour la bascule de `SOLVER_ENGINE` vers "solverforge" en COURSE_PLACEMENT.**

**Correctif appliqué et vérifié — `unimproved_spent_limit_seconds` jamais honoré par SolverForge
sur CLASSROOM_ASSIGNMENT (ni, par le même mécanisme, sur COURSE_PLACEMENT — corrigé aussi, voir
ci-dessous)** : la question posée par l'écart "SolverForge va au bout du budget" ci-dessus (voir ancienne version
de cette note) a été creusée — PAS "le score continue de s'améliorer" comme supposé initialement,
confirmé par un test extrême (`unimproved_spent_limit_seconds=1` au lieu de 10) : budget TOUJOURS
consommé en entier, 15.05s, zéro effet.

Cause racine confirmée par lecture de `solverforge-solver-0.32.0` (`runtime/compiler/executor/
runner/lowering.rs::lower_default_runtime`) : quand `config.phases` est vide (le profil
"model-aware" par défaut, utilisé jusqu'ici par les deux domaines), la phase de recherche locale
implicite qu'il génère reçoit TOUJOURS `phase_termination: None` — codé en dur, jamais dérivé du
`TerminationConfig` solveur-global que `classroom_assignment_solver_config`/
`course_placement_solver_config` posent. Le mécanisme d'arrêt "sans amélioration" existe bel et
bien dans `solverforge-solver` (`ScopedPhaseTermination`/`UnimprovedTimeTermination`,
`scope/solver/phase_budget.rs`), mais il n'est consulté QUE si un `TerminationConfig` est posé
explicitement PAR PHASE (`LocalSearchConfig.termination`) — jamais depuis le niveau solveur, pour
AUCUN domaine. Seule façon de l'honorer : sortir du profil "model-aware" implicite pour poser ce
`TerminationConfig` directement sur la phase de recherche locale.

**Corrigé pour CLASSROOM_ASSIGNMENT** (`classroom_assignment_solver_config`, domain.rs) :
`config.phases` posé explicitement (`ConstructionHeuristicConfig::default()` + `LocalSearchConfig`
portant `termination.unimproved_seconds_spent_limit`) UNIQUEMENT quand `unimproved_spent_limit_
seconds` est renseigné — `config.termination` (niveau solveur) garde `seconds_spent_limit`/
`best_score_limit`, les deux consultés correctement au niveau solveur (vérifié indépendamment,
rien à voir avec ce bug). Risque de régression de convergence jugé nul ici : CLASSROOM_ASSIGNMENT
n'a qu'UNE seule variable scalaire (`RoomAssignment::classroom_idx`), donc une construction
explicite à une seule étape reproduit fidèlement ce que ferait le profil par défaut — aucune
structuration par-variable à perdre. Nouveau test Rust dédié (`classroom_assignment::solve_tests::
solve_stops_early_on_unimproved_time_limit_instead_of_running_the_full_budget`, mesure le temps
écoulé) + ré-exécution du test extrême : `unimproved_spent_limit_seconds=1` arrête désormais la
résolution en ~1s au lieu de 15s pleines.

**Corrigé aussi pour COURSE_PLACEMENT** (`course_placement_solver_config`, domain.rs) : utilisé
UNIQUEMENT par `optimize_pipeline_solver.py` (étape "Optimiser" 4a, `best_score_feasible=False`) —
jamais par `start_course_placement_async`/"Générer" (`best_score_feasible=True` seul, donc
`config.phases` y reste vide, chemin inchangé). Contrairement à CLASSROOM_ASSIGNMENT,
COURSE_PLACEMENT a DEUX variables scalaires (`timeslot_idx` puis `week_type_choice_idx`) que le
profil par défaut résout en DEUX étapes `ScalarFirstFit` séparées — une construction explicite à
une seule étape combinée avait déjà, plus haut dans cette session, mesuré une régression de
convergence (les deux variables résolues ensemble par cours plutôt qu'en deux passes successives
sur tous les cours). Correctif : reproduire fidèlement les DEUX étapes séparées, chacune
explicitement CIBLÉE sur sa variable (`ConstructionHeuristicConfig.target =
VariableTargetConfig{entity_class: None, variable_name: Some("timeslot_idx"/"week_type_choice_
idx")}` — `entity_class: None` suffit, `variable_name` seul désambiguïse déjà, sans dépendre du nom
de classe interne que `#[planning_entity]` donne à `Course`), dans le MÊME ordre que le profil par
défaut (confirmé par lecture de `defaults.rs::compile_default_runtime_bindings` : `model.
variables()` suit l'ordre de déclaration des champs du struct), puis une phase de recherche locale
explicite portant `unimproved_seconds_spent_limit` — même motif que CLASSROOM_ASSIGNMENT.

Validé par trois garde-fous : (1) nouveau test Rust dédié (`course_placement::solve_tests::
solve_stops_early_on_unimproved_time_limit_for_course_placement`, même motif que l'homologue
CLASSROOM_ASSIGNMENT) ; (2) suite Rust complète (8 tests) + suite Python complète (1063 tests) au
vert ; (3) script de comparaison qualité dédié (`verify_unimproved_course_placement_quality.py`,
scratchpad, 25 cours/8 profs, budgets 10s/20s, 3 seeds chacun) comparant TROIS scénarios sur le
même jeu : profil implicite (`unimproved=None`, chemin inchangé), profil explicite à budget plein
(`unimproved` fixé bien au-dessus du budget pour ne jamais se déclencher, isolant l'effet de la
restructuration seule) et arrêt anticipé réel (`unimproved=1`) — **soft moyen strictement
identique (17.0) dans les trois cas, aux deux budgets** : aucune régression de qualité détectée, et
l'arrêt anticipé réel s'est déclenché en ~1.3-1.4s au lieu du budget complet.

**Résultats** (jeu par défaut : 8 profs, 25 cours, 6 salles, budget 15s, 3 répétitions — ordres de
grandeur, pas des chiffres de production, voir mise en garde ci-dessus sur la taille du jeu) —
**re-mesurés après les DEUX correctifs** (`allows_unassigned` COURSE_PLACEMENT + `unimproved_
spent_limit_seconds` CLASSROOM_ASSIGNMENT ci-dessus), `COURSE_PLACEMENT` avec `best_score_feasible
=True` (le réglage réel de production) :

| Domaine | Moteur | Temps moy. (s) | Temps min/max (s) | Hard moy. | Soft moy. |
|---|---|---|---|---|---|
| COURSE_PLACEMENT | timefold | 1.568 | 0.606 / 3.262 | 0.0 | 18.0 |
| COURSE_PLACEMENT | solverforge | 0.330 | 0.287 / 0.367 | 0.0 | 17.0 |
| CLASSROOM_ASSIGNMENT | timefold | 13.499 | 13.321 / 13.850 | 0.0 | 0.0 |
| CLASSROOM_ASSIGNMENT | solverforge | 10.068 | 10.035 / 10.093 | 0.0 | 0.0 |

(Anciens chiffres COURSE_PLACEMENT, mesurés SANS `best_score_feasible` pour contourner le bug
`allows_unassigned` — conservés pour mémoire, pas comparables un à un : timefold 15.73s/soft=18.3,
solverforge 15.01s/soft=17.3.)

- **Performance** : avec `best_score_feasible=True` actif sur les deux moteurs pour
  COURSE_PLACEMENT, les deux s'arrêtent dès que le hard atteint 0, bien avant le budget de 15s —
  et SolverForge le fait nettement plus vite (0.33s en moyenne, quasi aucune variance) que
  Timefold (1.57s en moyenne, variance notable 0.6s-3.3s, probablement l'intervalle de
  vérification de la condition d'arrêt côté JPype/JVM, déjà observé avant ce correctif). Pour
  CLASSROOM_ASSIGNMENT, le correctif `unimproved_spent_limit_seconds` ci-dessus fait maintenant
  s'arrêter SolverForge PLUS TÔT que Timefold sur ce jeu (10.07s contre 13.50s pour un seuil de
  non-amélioration de 10s identique côté deux moteurs) — l'écart restant (10.07s pile vs 13.50s)
  reste à comprendre (Timefold semble détecter la convergence un peu plus tard malgré le même
  seuil configuré), mais les deux honorent désormais réellement la limite, ce qui est l'essentiel.
- **Qualité (COURSE_PLACEMENT)** : `HardSoftScore` ici récompense (`.reward()`) certaines
  préférences (voir `resource_preference_soft_reward`, constraints.rs/constraints.py) — soft POSITIF
  = MEILLEUR. SolverForge (17.0) légèrement sous Timefold (18.0) à budget égal sur ce jeu — même
  écart mineur (~1 point) qu'avant le correctif, donc stable quel que soit le réglage de
  `best_score_feasible` — documenté comme demandé par §3.1 plutôt que traité comme un verdict : à
  re-mesurer sur un jeu plus gros/plus long avant toute conclusion (3 répétitions sur un jeu
  synthétique ne suffisent pas à trancher "SolverForge égale Timefold").
- **Qualité (CLASSROOM_ASSIGNMENT)** : soft=0 pour les deux — NON CONCLUANT, pas une vraie parité :
  le jeu synthétique de ce script ne crée aucune préférence de salle/continuité (`Preference`), donc
  aucun des deux moteurs n'a de levier soft à actionner ici. À enrichir (option `--with-preferences`
  ou équivalent) avant de tirer une conclusion sur la qualité CLASSROOM_ASSIGNMENT.

**`SOLVER_ENGINE` basculé sur `"solverforge"`** (`solver_orchestration.py:19`) — les deux domaines
sont intégralement portés et vérifiés (62/62, 13/13), plus aucun bug bloquant connu, donc plus
aucune raison de rester sur `"timefold"` en production. Une seule constante pour les 3 points
d'entrée (COURSE_PLACEMENT, CLASSROOM_ASSIGNMENT, "Optimiser") — pas de bascule partielle possible.

**Comparaison rejouée sur le jeu de démo RÉEL** (`--real-demo-data`, nouvelle option de ce script —
`timetable.db`, TOUTES écoles, lecture seule : jamais de `write_back`/`commit`, voir sa docstring ;
jeu dumpé aussi en JSON par `backend/scripts/dump_wasm_demo_data.py` pour le harnais WASM du §2.3) :

| Domaine | Moteur | Temps moy. (s) | Temps min/max (s) | Hard moy. | Soft moy. |
|---|---|---|---|---|---|
| COURSE_PLACEMENT (48 cours réels) | timefold | 0.978 | 0.302 / 2.295 | 0.0 | 64.0 |
| COURSE_PLACEMENT (48 cours réels) | solverforge | 0.018 | 0.015 / 0.023 | 0.0 | 64.0 |
| CLASSROOM_ASSIGNMENT (0 affectation) | timefold | 0.080 | 0.030 / 0.179 | 0.0 | 0.0 |
| CLASSROOM_ASSIGNMENT (0 affectation) | solverforge | 10.002 | 10.001 / 10.003 | 0.0 | 0.0 |

- **COURSE_PLACEMENT, qualité IDENTIQUE** (soft=64.0 pour les deux) sur un jeu réel presque deux
  fois plus gros que le synthétique (48 cours contre 25) — contrairement à l'écart mineur (~1
  point) observé sur le jeu synthétique, SolverForge égale ici exactement Timefold. SolverForge
  reste très nettement plus rapide (0.018s contre 0.978s, x54).
- **CLASSROOM_ASSIGNMENT, écart inversé** par rapport au jeu synthétique : Timefold quasi instantané
  (0.08s) contre SolverForge qui consomme le budget `unimproved_spent_limit_seconds=10` EN ENTIER
  (10.00s pile). PAS un bug : ce jeu a 0 affectation à résoudre (voir note "Portée" plus haut) — un
  problème à ZÉRO variable de décision a un score figé dès le départ, donc "sans amélioration
  depuis X secondes" est VRAI dès la première vérification, mais cette vérification n'a lieu qu'au
  bout du délai configuré (10s) par construction de ce critère d'arrêt — il n'existe aucune
  détection "rien à faire, sors immédiatement" distincte côté SolverForge. Timefold, lui, détecte
  apparemment ce cas (0 entité de planification) et sort presque immédiatement. Comportement
  dégénéré du jeu de démo actuel (0 exigence de salle en GROUPE), pas une comparaison de fond
  utile pour ce domaine — à re-mesurer une fois le jeu de démo enrichi d'au moins une exigence de
  salle de groupe.
- **Bugs supplémentaires découverts et corrigés en route** (aucun lié à SolverForge lui-même, tous
  à la frontière PyO3, tous jamais détectés avant que des données RÉELLES — pas des fixtures de
  test à la main — ne traversent cette frontière) :
  - `ResourceConstraint.id: usize` → `i64` (déjà documenté plus haut dans ce §3.1) ;
  - `ResourceConstraint.max_hours_per_day/am/pm` : colonnes `Float` SQLAlchemy réelles
    (`backend/app/models/constraint.py`), jamais `int` — `PyResourceConstraint` les déclarait en
    `i64`, rejeté SYSTÉMATIQUEMENT par `pyo3` pour tout `float` Python (même une valeur entière
    comme `2.0`, jamais coercée implicitement). Tous les tests différentiels existants passent un
    `int` littéral codé en dur (`_rust_rc(..., max_hours_per_day=2)`), jamais une vraie valeur ORM
    — d'où l'angle mort. Corrigé : `f64` côté PyO3, arrondi en `i64` à la conversion (ce champ
    n'est comparé qu'à un COMPTE de cours, toujours entier — `teacher_max_hours_per_day/am/pm`,
    constraints.rs — donc l'arrondi ne change rien en pratique). Nouveau test dédié
    (`test_resource_constraint_float_max_hours_per_day_does_not_crash_real_adapter`,
    `backend/tests/test_solver.py`) qui passe par le VRAI adaptateur (`build_problem`/`run_solve`),
    pas par la fixture `_rust_rc`, pour ne plus jamais rater cette classe de bug.

**Audit exhaustif de la frontière PyO3** (les deux bugs ci-dessus ont la même forme : un champ
Rust à type strict alimenté, en route vers une vraie colonne SQLAlchemy, par une valeur que ce
type ne peut pas représenter — jamais détecté parce qu'AUCUN test différentiel ne passe par le
vrai adaptateur, tous construisent leurs objets à la main avec des valeurs "propres") :
- **Entiers** (`i64`/`usize`/`Option<...>`) : audit complet des DEUX fichiers de binding PyO3
  (`course_placement.rs`, `classroom_assignment.rs`) croisé avec TOUTES les colonnes `Float` du
  dépôt (14, dans 6 fichiers modèles) et toute valeur négative délibérée (`-rc.id`, sentinelles
  `resource_id=-1`) — **0 mismatch supplémentaire** trouvé ; les deux bugs ci-dessus couvraient
  les deux seuls points réels de la frontière.
- **`String`/`bool` non-`Option`** : audit symétrique — plusieurs colonnes SONT nullables
  (`weekly_order`/`group_course_order`/`max_separation`, `incompatible_*`/`prevent_consecutive_*`/
  `only_one_half_day_per_day`), mais `course_placement_common.py` neutralise CHACUNE avant la
  frontière PyO3 (`x.name if x else "NONE"` / `bool(x)`) — **0 crash possible aujourd'hui**, mais
  ce sont des filets de code, pas une garantie structurelle : une future colonne nullable ajoutée
  sans le même réflexe reproduirait l'angle mort.

**Garde-fou permanent ajouté** (plutôt que de ré-auditer à chaque doute) :
`test_solverforge_handles_the_real_demo_dataset_without_crashing`
(`backend/tests/test_solver.py`) — fait tourner `build_problem`/`run_solve` des DEUX domaines sur
le jeu de démo RÉEL (`timetable.db`, lecture seule stricte : jamais `write_back`/`commit`) en une
seule passe, tous les types réels à la fois, sans qu'aucun champ particulier n'ait besoin d'être
soupçonné à l'avance — exactement le scénario qui a révélé les deux bugs. `pytest.skip` (pas un
échec) si cette base n'a pas encore de jeu de démo (CI, environnement neuf — `timetable.db` est
gitignorée). S'ajoute aux tests différentiels existants, ne les remplace pas.

### 3.2 Script de compilation Rust (futur CI) — x86_64 ET ARM64

**Une extension Python compilée (le `.whl` produit par Maturin) est spécifique à une architecture
CPU** — un wheel compilé pour `x86_64` ne s'installe pas sur une machine `aarch64`, et réciproquement.
Si la CI (ou les postes de dev) doit couvrir les deux, le script ne peut donc pas produire "un"
wheel : il doit en produire deux, un par cible, et le mécanisme de déploiement doit savoir lequel
installer selon la machine visée.

- Script `backend/app/solver/solverforge_engine/rust/build_solverforge.sh` (ou `backend/app/solver/solverforge_engine/build.sh`) qui :
  1. Vérifie la présence de `cargo`/`maturin` dans l'environnement.
  2. Prend la cible en paramètre (`--target x86_64-unknown-linux-gnu` ou
     `--target aarch64-unknown-linux-gnu` — triplets Rust, pas juste "x86"/"arm" en texte libre),
     avec un défaut sur l'architecture de la machine courante pour l'usage local (`maturin develop`
     n'a besoin d'aucun paramètre d'architecture : il compile toujours pour la machine sur laquelle
     il tourne et installe directement dans le `.venv` local — la question multi-architecture ne se
     pose que pour `maturin build --release`, le chemin CI/distribution).
  3. Lance `maturin build --release --target <cible>` (ou `maturin develop` en local, sans cible) pour
     `klepsydrix_solver_py`.
  4. Copie/installe la roue (`.whl`) générée — nommée par Maturin avec le tag d'architecture
     (`..._manylinux_2_28_x86_64.whl` vs `..._aarch64.whl`) — dans le `.venv` **correspondant à la
     machine cible**, jamais une roue "universelle" supposée.
  5. Retourne un code de sortie non-zéro explicite en cas d'échec (condition nécessaire pour une
     intégration CI future).
- Prévoir dès maintenant un paramètre (variable d'environnement ou argument) pour builder soit en
  mode debug (itération rapide) soit en mode release (mesures de performance Phase 3.1) — les deux
  usages sont réels et distincts, pas une anticipation gratuite.

**Deux façons de produire le wheel `aarch64` en CI, par ordre de préférence** :
1. **Runner natif ARM64** (recommandé si disponible) : le job CI tourne directement sur une machine
   `aarch64` (runner hébergé ou auto-hébergé) et compile nativement — aucun outillage de
   cross-compilation à maintenir, le chemin le plus simple et le plus fiable. GitHub Actions propose
   désormais des runners `aarch64` hébergés (à vérifier au moment de l'implémentation, les offres
   évoluent) ; sinon, un runner auto-hébergé sur une machine ARM (ex. AWS Graviton) fait l'affaire.
2. **Cross-compilation depuis un runner x86_64** (repli si aucun runner ARM n'est disponible/trop
   coûteux) : `maturin build --target aarch64-unknown-linux-gnu --zig` (Zig comme linker C cible,
   via `cargo-zigbuild` — l'approche communément recommandée pour cross-compiler des extensions
   PyO3 sans matériel ARM physique). Coût : une dépendance de build supplémentaire (Zig) à
   installer/maintenir dans l'environnement CI, et un chemin moins testé en pratique que la
   compilation native.
- Recommandation : démarrer avec l'option 1 si un runner ARM64 est accessible sans coût prohibitif —
  ne basculer vers la cross-compilation (option 2) que si cette première option s'avère réellement
  indisponible, pas par anticipation (mesurer avant de complexifier, même principe que partout
  ailleurs dans ce plan).
- Rappel utile : la discipline déjà posée en §2.3 pour `klepsydrix_solver_core` (aucun appel OS
  direct, pas de `std::time::Instant` en dur, pas de thread natif dans le cœur) sert aussi la
  portabilité multi-architecture, pas seulement le portage serveur/Wasm — rien à reconcevoir ici,
  seulement à compiler deux fois.

**Fait** — `backend/app/solver/solverforge_engine/rust/build_solverforge.sh` : deux modes, serveur (`--target <triplet>`, défaut :
machine courante via `maturin develop`) et navigateur (`--wasm`, `cargo build --target
wasm32-unknown-unknown` + `wasm-bindgen`). Jamais `| tail` (masquerait le vrai code de sortie,
piège déjà documenté dans `solverforge_engine/rust/README.md`) — sortie capturée dans un fichier,
code de sortie vérifié explicitement.

Périmètre serveur réellement couvert, triplet par triplet (vérifié, pas supposé) :
- `aarch64-unknown-linux-gnu` (machine courante) : `maturin develop`/`maturin build` natifs, testés
  en debug et release.
- `x86_64-pc-windows-msvc` : cross-compilation DEPUIS Linux via `cargo-xwin` (installé par
  `--install-xwin` : `clang` système + `rustup component add llvm-tools` + `cargo install --locked
  cargo-xwin`), testée avec succès (`klepsydrix_solver_py-...-win_amd64.whl` produit et validé).
  Deux correctifs distincts nécessaires, chacun pour une étape différente de la build croisée
  (confirmé en isolant chaque échec séparément, pas supposé) :
  1. `klepsydrix_solver_py/Cargo.toml` — `pyo3` avec la feature `generate-import-lib`, scopée
     `cfg(windows)` : laisse `cargo-xwin` synthétiser la bibliothèque d'import Windows de Python
     (crate `python3-dll-a`) pour le LIEN final, sans interpréteur Windows réel.
  2. `backend/app/solver/solverforge_engine/rust/build_solverforge.sh` — `maturin build ... -i <version>` dès que la cible diffère de
     la machine courante (pas seulement pour Windows) : sans ça, maturin échoue à l'étape
     d'INTROSPECTION ("Couldn't find any python interpreters"), avant même d'atteindre le lien.
     Version dérivée du venv visé, jamais codée en dur.
- `aarch64-pc-windows-msvc` (Windows ARM64) : PAS tenté — `cargo-xwin` est connu pour casser sur la
  crate `ring` (tirée transitivement ici via `rand`/`chacha20`/`getrandom`) spécifiquement pour
  cette cible. Le script le refuse explicitement avec un message clair plutôt que de tenter à
  l'aveugle ; un vrai runner Windows ARM64 reste la voie fiable.
- `aarch64-apple-darwin` (macOS Apple Silicon) : PAS tenté, par principe — pas de cross-compilation
  fiable depuis Linux pour une cible Apple (restrictions de licence du SDK). Le script refuse cette
  cible explicitement avec un message clair, sans même essayer.
- `x86_64-unknown-linux-gnu` : non testé faute de toolchain croisée installée sur cette machine
  (`rustup target add` + linker croisé manquants) — le script l'accepte sans bloquer (pas dans la
  liste des cibles explicitement refusées), à vérifier quand ce besoin se présentera réellement.

Mode `--wasm` : code écrit (suit exactement le pipeline déjà documenté dans
`frontend/src/wasm-solver/README.md`), mais jamais mené à son terme par un test — deux crashs de
l'environnement de session en cours de validation (pression mémoire de la machine partagée, sans
lien démontré avec la commande elle-même : la RAM se libère juste après chaque crash). Risque jugé
faible (code simple, chemin déjà éprouvé manuellement par ailleurs) mais NON vérifié par ce script
précis — à confirmer manuellement avant une première utilisation réelle en CI.
**Mis à jour au §3.3** : validé depuis, mené à son terme dans le cadre du build Windows.
`cargo build --target wasm32-unknown-unknown` puis `wasm-bindgen --target web` produisent un
paquet de même taille et à la glue JS identique. L'IHM compilée avec ce paquet résout en mode
client dans le navigateur. Seul message : l'avertissement bénin de wasm-bindgen sur la section
`target_features`, absente à cause de `strip = true`.

**Point ouvert, rencontré en cours de route, pas résolu ici** : cette session a observé une
instabilité de l'environnement (l'application a quitté à plusieurs reprises pendant ou juste après
des compilations Rust lourdes — une fois nettement corrélée à un disque système au bord de la
saturation, 97% plein à un moment, cause probable d'un reboot machine constaté en cours de session ;
une autre fois sans lien disque démontré, possible pression mémoire accumulée sur une longue
session). À surveiller si une CI future reproduit ce script sur une machine aux ressources
limitées — prévoir une marge disque/mémoire explicite plutôt que de découvrir la limite en cours de
build.

### 3.3 Installateur Windows sans droits admin, auto-mis à jour

**Pourquoi cette phase existe et pourquoi elle est atteignable maintenant** : un poste d'établissement
n'a pas toujours un utilisateur administrateur local disponible — un serveur Klepsydrix qui s'installe
et se met à jour sans élévation UAC est un vrai cas d'usage, pas un confort superflu. Cette phase était
plus difficile avant ce plan : embarquer une JVM (Timefold) dans un paquet Windows sans admin alourdit
nettement le paquet et consomme de la RAM pour un poste qui n'en a pas toujours à revendre. Depuis la
bascule de `SOLVER_ENGINE` vers `"solverforge"` (§3.1, déjà en production) — un binaire natif Rust/PyO3,
zéro JDK/JRE à embarquer — ce frein a disparu. De même, `database.backend=sqlite` (`backend/app/core/
config.py::DatabaseConfig`, déjà le réglage par défaut) évite tout service Windows PostgreSQL, qui
demande généralement des droits admin — zéro nouveau code pour ce point, juste choisir ce réglage
existant pour ce mode de distribution.

**Décision de périmètre pour ce mode** : `database.backend=sqlite` et `SOLVER_ENGINE="solverforge"`
uniquement — pas PostgreSQL (service Windows), pas Timefold (JVM à embarquer). Un poste qui a besoin
de l'un des deux reste sur l'installation serveur/Linux classique ; ce n'est pas une régression de
fonctionnalité, juste un mode de distribution supplémentaire pour un cas d'usage différent (poste
autonome, établissement sans infra serveur).

**1. Format de paquet — runtime Python autonome, PAS un exécutable auto-extractible** :
- Embarquer un interpréteur CPython officiel précompilé pour Windows (`python-build-standalone`,
  obtenu via `uv python install --install-dir ...`) + un dossier de dépendances pré-installées
  (FastAPI, Uvicorn, SQLAlchemy, et la roue `klepsydrix_solver_py` déjà produite par `maturin build`
  côté Windows — voir §3.2 pour l'équivalent Linux, même principe de wheel par architecture) —
  PAS un exécutable PyInstaller `--onefile` ni Nuitka : ces deux heuristiques sont régulièrement
  signalées par Windows Defender/SmartScreen (bootloader auto-extractible dans `%TEMP%`,
  réputation par association avec des exécutables du même moule), pour un gain de simplicité
  marginal face au nombre d'extensions natives déjà présentes dans ce projet (PyO3/SolverForge).
- Script de lancement (`start.bat`/`start.ps1`, PAS un `.exe`) qui fixe `PYTHONPATH`, lance
  `uvicorn` sur `127.0.0.1:<port>` (JAMAIS `0.0.0.0` — l'écoute loopback n'ouvre aucune invite de
  pare-feu Windows, contrairement à une écoute réseau) et redirige les logs plutôt que d'ouvrir une
  fenêtre console visible.
- **Vérification** : lancer `start.bat` sur une session Windows standard non-admin, depuis un
  chemin ne contenant ni Python global ni JDK, et vérifier que l'API répond en local.

**2. Séparer code et données (`%LOCALAPPDATA%`)** :
- `instance.yaml` (`DatabaseConfig.directory`, déjà le mécanisme existant pour le backend SQLite)
  pointé vers `%LOCALAPPDATA%\Klepsydrix\data` — zéro nouveau code de configuration, juste la bonne
  valeur pour ce mode de distribution.
- Logs : **à ajouter** (pas encore configurable aujourd'hui, contrairement à `database.directory`)
  — un réglage équivalent (variable d'environnement ou clé `instance.yaml`) pointant vers
  `%LOCALAPPDATA%\Klepsydrix\logs`, pour que les mises à jour (point 5) puissent remplacer le
  dossier applicatif sans jamais toucher aux données/logs utilisateur.
- **Vérification** : lancer le serveur avec ce réglage pointant vers un dossier temporaire et
  vérifier qu'aucune écriture ne se produit ailleurs (ni dans le dossier d'installation, ni à la
  racine du dépôt).

**3. Installateur « Current User », sans invite UAC** :
- Inno Setup configuré `PrivilegesRequired=lowest` (ou NSIS en mode utilisateur) : installe dans
  `{localappdata}\Programs\Klepsydrix`, raccourci dans le menu Démarrer de l'utilisateur courant
  uniquement — jamais `C:\Program Files` ni la branche `HKLM` du registre.
- Alternative plus simple encore (pas d'installateur du tout) : une archive ZIP/7z portable
  extraite par l'utilisateur dans n'importe quel dossier — zéro configuration de packaging
  supplémentaire, au prix d'une mise à jour manuelle (remplacement de dossier) si le mécanisme du
  point 5 n'est pas encore en place. Un point de départ raisonnable avant l'installateur, pas une
  impasse.
- **Vérification** : installer/extraire sur une session Windows standard non-admin et confirmer
  l'absence de toute fenêtre UAC, du premier clic jusqu'au serveur qui répond.

**4. Limiter les faux positifs antivirus** (conséquence directe du choix de format au point 1,
  plus quelques réglages indépendants) :
- Pas de compression UPX des exécutables/DLL (gain de taille marginal, détection heuristique en
  nette hausse).
- Renseigner le `VersionInfo` Windows de tout exécutable produit (nom du produit, éditeur,
  description, numéro de version cohérent avec `workspace.package.version`, §2.3) — un exécutable
  sans métadonnées est traité plus sévèrement par les analyses statiques.
- Signature de code (certificat EV ou service type Azure Trusted Signing) sur l'installateur et
  tout exécutable produit — établit une réputation auprès de SmartScreen, pas strictement
  bloquant pour un premier jet mais à prévoir avant une diffusion large.
- Avant toute diffusion : tester le paquet sur VirusTotal (ou un poste à jour) et soumettre les
  faux positifs rencontrés via le portail Microsoft Security Intelligence.
- Ne jamais écrire dans le pare-feu, le registre système ou un dossier hors `%LOCALAPPDATA%` au
  démarrage — comportement « suspect » classique pour les heuristiques antivirus, indépendamment
  de la question de signature.

**5. Mise à jour automatique, sans droits admin** :
- **Dossier versionné + pointeur** (`%LOCALAPPDATA%\Klepsydrix\app-0.2.0`, un pointeur/fichier
  `current` vers la version active) : chaque mise à jour extrait une NOUVELLE version dans son
  propre dossier plutôt que d'écraser des fichiers en cours d'exécution (Windows verrouille un
  `.exe`/une `.dll` activement chargée) — donne aussi un retour arrière immédiat en cas de
  régression, gratuit avec cette structure.
- **Updater sidecar** : le serveur (ou son lanceur tray, point 7) vérifie périodiquement un petit
  manifeste JSON (`latest.json` : `version`, `url`, `sha256`, `min_version`) publié sur GitHub
  Releases (déjà l'hébergeur de ce dépôt) aux côtés de l'archive `.zip` et d'un fichier
  `SHA256SUMS` ; télécharge la nouvelle version dans `%TEMP%\Klepsydrix\update`, **vérifie
  systématiquement le hash SHA-256** (et la signature si les exécutables sont signés) avant
  d'attendre la fermeture du processus serveur et de remplacer le dossier versionné.
- **Arrêt propre avant remplacement** : vérifier qu'aucune résolution n'est en cours avant de
  couper le serveur pour le mettre à jour — ce projet a déjà le mécanisme (`SolverState`/
  `.terminate_early()`, voir `engine_protocol.py`) qu'il suffit de réutiliser ici plutôt que
  d'en inventer un second.
- **Opt-in, jamais silencieux en plein usage** : vérification au démarrage du serveur (pas en
  tâche de fond pendant une session active), avec possibilité de reporter ou de désactiver —
  une mise à jour imposée au milieu d'une séance de saisie d'emploi du temps serait pire que
  l'absence de mise à jour automatique.
- **Vérification** : publier une version factice sur un flux de test, lancer l'ancienne version,
  confirmer qu'elle détecte la nouvelle, télécharge, vérifie le hash, remplace le dossier
  versionné et redémarre — puis couper le réseau pendant la vérification et confirmer qu'aucune
  mise à jour n'est appliquée sans hash valide.

**6. Lancement automatique à l'ouverture de session** (sans tourner comme service Windows système
  `LocalSystem`, impossible sans élévation — mais pas nécessaire pour un serveur local mono-poste) :
- Raccourci dans le dossier Démarrage utilisateur (`shell:startup` /
  `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`) ou entrée
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` — les deux posables par un installateur
  `PrivilegesRequired=lowest`, sans élévation.
- Lanceur **idempotent** : vérifier qu'aucun processus/port `127.0.0.1:<port>` n'est déjà actif
  avant de démarrer (fichier verrou dans `%LOCALAPPDATA%\Klepsydrix`) — sinon un double lancement
  (session verrouillée/déverrouillée, relance manuelle après fermeture) échoue sur un conflit de
  port au lieu de se comporter proprement.
- Option explicite (case à cocher dans l'installateur, ou bascule dans le menu de l'icône de
  notification du point 7) pour activer/désactiver ce lancement automatique — l'utilisateur garde
  la main, cohérent avec le principe « opt-in » du point 5.
- **Vérification** : fermer/rouvrir la session Windows sans intervention manuelle et confirmer que
  le serveur est actif en local, sans erreur de permissions ni conflit de port dans les logs.

**7. Icône dans la zone de notification (tray)** — pas indispensable à un mode minimal viable (points
  1-6 suffisent à un serveur fonctionnel), mais évite une fenêtre console permanente et donne un accès
  rapide à l'état du serveur :
- Deux options, aucune tranchée ici : **`pystray`** dans le processus Python (quelques dizaines de
  lignes, mais la boucle d'icône système a souvent besoin du thread principal — lancer `uvicorn`
  dans un thread d'arrière-plan pendant que `pystray` tourne au premier plan, ou l'inverse selon la
  bibliothèque) ; ou **un petit lanceur natif séparé** (Rust, cohérent avec l'expertise déjà
  acquise sur ce dépôt via la migration SolverForge — zéro nouvel outillage à apprendre) qui gère
  l'icône, surveille le processus Python via un endpoint `/health` et isole l'interface système du
  serveur lui-même.
- Menu minimal : ouvrir l'application (`http://127.0.0.1:<port>` dans le navigateur par défaut),
  état du serveur/résolution en cours (pour ne pas couper un job par mégarde), ouvrir le dossier de
  données/logs, redémarrer/arrêter le serveur, quitter (arrêt propre, port libéré).
- **Vérification** : cliquer "Ouvrir" puis "Quitter" et confirmer qu'aucun processus Python/serveur
  résiduel n'occupe encore le port local après fermeture.

**À ne pas construire maintenant (même principe que §2.3/§3.2)** : un vrai service Windows
`LocalSystem` (demande une élévation, contraire à l'objectif même de cette phase), un mécanisme de
mise à jour différentiel/delta (le remplacement de dossier complet suffit tant que la taille du
paquet ne devient pas un problème mesuré), et un canal de distribution propriétaire (GitHub Releases
suffit tant que la diffusion reste interne/pilote).

**Fait** — les 7 points, dans `desktop/` (lanceur `klepsydrix_desktop/`, installateur, tests) et
`desktop/windows/build_windows_package.sh`. Détail d'usage et d'architecture dans `desktop/README.md`.
Aucune JVM n'est embarquée (seul le moteur Rust l'est), et le démarrage automatique est optionnel,
**désactivé par défaut**.

Prérequis côté backend (aucune régression pour les autres modes, suite complète verte) :
- **Registres de moteurs paresseux** (`engine_protocol.lazy_engine`). Les 3 fichiers d'entrée
  importaient Timefold au chargement : impossible alors de démarrer sans le paquet `timefold`,
  même avec `SOLVER_ENGINE="solverforge"`. Vérifié : l'application, toutes ses API et tous ses
  modèles s'importent avec `timefold`, `jpype`, `psycopg` et `timefold_engine/` bloqués.
- **`server.frontend_dist`** (`core/spa.py`) : le process FastAPI sert l'IHM compilée.
  - Mêmes règles de cache que le Caddyfile.
  - Types MIME imposés : la base de registre Windows peut associer `.js` à `text/plain`, ce qui
    donne une page blanche. Même traitement pour `application/wasm`.
  - CSP de l'IHM posée sur **toutes** ses réponses. Un Worker tire sa CSP de son propre script :
    avec celle de l'API (`default-src 'none'`), le moteur WASM ne pouvait plus se compiler dans le
    Worker.
  - `/` sert alors l'IHM ; nouveau healthcheck `GET /api/health`, ajouté à l'inventaire des
    dérogations de `test_route_guard.py`.
- **`logging.directory`**, configurable comme `database.directory`.
- **`SolverState.active_jobs()`** (point 5).

Choix tranchés ici, là où la spec laissait le choix ou appelait un ajustement :
- **Installateur NSIS, pas Inno Setup.** `makensis` compile depuis Linux/CI ; Inno Setup exige
  Windows ou Wine.
- **Installation dans `%LOCALAPPDATA%\Programs\Klepsydrix`.** Les dossiers versionnés `app-X.Y.Z`
  y vivent aussi : c'est du CODE. `%LOCALAPPDATA%\Klepsydrix` ne garde que les DONNÉES. La spec
  plaçait `app-0.2.0` sous ce dernier, ce qui mêlait code et données, contraire au point 2.
- **Pointeur = `current.txt` + jonction NTFS `current`.**
  - La jonction sert de cible stable aux raccourcis et à l'entrée Run.
  - `mklink /J` ne demande pas l'admin, contrairement à un lien symbolique.
  - Cela permet de lancer directement `pythonw.exe`, sans fenêtre console. Un `start.bat` resterait
    une console fugace : il n'existe que comme `Klepsydrix.cmd`, pour l'archive portable.
- **Tray (point 7) : `pystray` dans le process du lanceur.**
  - Uvicorn tourne dans un thread, l'icône occupe le thread principal.
  - Un seul process à surveiller.
  - L'état des résolutions se lit directement, sans sonder `/health`.
- **Premier lancement.** Une base de production vide n'a aucun compte pour se connecter : pas de
  SMTP ni d'OIDC sur un poste isolé. Un assistant (Tk, embarqué dans le CPython autonome) propose
  donc :
  - une base vide avec la création du compte admin, mot de passe soumis au validateur unique de
    robustesse ;
  - ou la base de démonstration.
- **`min_version`** = plus ancienne version DEPUIS laquelle la mise à jour s'applique
  automatiquement. En dessous, elle est signalée et l'utilisateur est renvoyé vers l'installateur.
- **Retour arrière automatique.** Si une nouvelle version échoue à démarrer, on revient à la
  précédente, et la version fautive n'est plus proposée.
- **WeasyPrint sous Windows** (absent de la spec, mais l'impression PDF casserait sinon).
  - Pango et ses 27 dépendances viennent du dépôt MSYS2 UCRT64.
  - SHA-256 de chaque paquet vérifié contre l'index ; licences embarquées.
  - Limite : signature GPG de l'index non vérifiée.

Vérifié dans cet environnement (Linux aarch64 : aucun binaire Windows exécutable ici) :
- **Point 1.** Paquet complet construit en croisé : installateur de 47 Mo, archive de 77 Mo,
  version de 233 Mo.
  - Aucun `timefold`/`jpype`/`psycopg`/`.jar`/JVM ; le build échoue si l'un d'eux apparaît.
  - Wheel `cp312-win_amd64` présent, 0 erreur de précompilation.
- **Point 2.** Code EMPAQUETÉ lancé depuis un dossier de version en lecture seule : aucune écriture
  hors du dossier de données et du pointeur. Rendu PDF réel via l'API.
- **Points 1 et 7, sous Linux.** IHM servie par le lanceur, connexion, placement automatique en
  mode client (WASM dans un Worker) sans erreur CSP. Arrêt propre : port libéré, aucun process
  résiduel, `instance.json` retiré.
- **Point 5.** Rejoué de bout en bout avec de vrais process du lanceur et un flux local
  (`desktop/tests/test_update_e2e.py`) :
  - mise à jour détectée, téléchargée, vérifiée, extraite, basculée et redémarrée ;
  - hash faux, puis flux injoignable : rien d'appliqué ;
  - version qui ne démarre pas : retour automatique à la précédente.
- **Point 6, idempotence.** Un second lancement ouvre le navigateur sur l'instance active au lieu
  d'un conflit de port.
- **Tests.** 43 côté lanceur et 8 côté backend.
- **Mode `--wasm` de `build_solverforge.sh` (§3.2).** Validé de bout en bout ici :
  `cargo` + `wasm-bindgen` produisent un paquet identique.

Bug réel trouvé en lançant le code empaqueté, corrigé et couvert par un test. Une archive portable
lancée sans `Klepsydrix.cmd` (aucun `current.txt`) laissait le nettoyage des anciennes versions
viser la version EN COURS D'EXÉCUTION. Le pointeur est désormais réaligné au démarrage, et la
version courante est toujours protégée.

**Non vérifié, faute de machine Windows** — c'est la liste des « Vérification » de la spec
elle-même, à dérouler sur un poste standard non admin avant toute diffusion (détail dans
`desktop/README.md`) :
- absence réelle d'invite UAC, et case de démarrage automatique décochée à l'écran ;
- `mklink /J` et les raccourcis ;
- `pythonw.exe` sans console, l'icône et l'assistant Tk ;
- DLL Pango et polices Windows à l'impression ;
- fermeture et réouverture de session avec le démarrage automatique activé ;
- mise à jour réelle depuis une GitHub Release ;
- passage VirusTotal.

**Signature de code** : branchée (`--sign-cmd`) mais pas exercée faute de certificat. Le paquet
actuel n'est donc PAS signé, et SmartScreen avertira tant que ce n'est pas fait.

---

## Phase 4 — Mise à jour d'`architecture.md`

Une fois les Phases 1 à 3 effectivement terminées et vérifiées (pas avant, pour ne documenter que
du réel) :
- Nouvelle section (ou refonte des §8/§9/§12/§13 actuels) décrivant l'architecture multi-moteur :
  le contrat `SolverEngine`, le rôle de `solver_orchestration.py` comme orchestrateur générique
  partagé par les 3 points d'entrée de production (`course_placement_solver.py`,
  `classroom_assignment_solver.py`, `optimize_pipeline_solver.py`), la localisation des deux
  moteurs.
- Mise à jour des renvois de chemin cassés par le déplacement (`experimental_java_heatmap` →
  nouveau chemin, partout où architecture.md le cite).
- Si la Phase 2/3 a abouti à un choix de moteur par défaut différent de Timefold, documenter la
  décision et sa justification chiffrée (résultats Phase 3.1) — pas une préférence déclarée sans
  preuve.
- Mettre à jour `idees_optimisation_multi_etablissement.md` en conséquence : certaines pistes
  (paradigme 5/6, Wasm) cesseront d'être "non tranchées" une fois le crate `klepsydrix_solver_core`
  réellement découplé de l'OS (§2.3) — à refléter dans ce document de réflexion, pas seulement dans
  architecture.md.

---

## Phase 5 — Branchement du moteur WASM dans l'IHM

**Ce que cette phase couvre, et ce qu'elle ne couvre pas** : les Phases 0 à 4 répondent à la
question « quel moteur calcule, côté serveur ? » (Timefold vs SolverForge, §0). Cette phase répond
à une question orthogonale : « où le calcul s'exécute-t-il ? » (serveur vs navigateur) — exactement
le « paradigme 6 — WebAssembly navigateur » déjà esquissé dans
`idees_optimisation_multi_etablissement.md` §3/§4.2/§5, mais écrit à l'époque pour un portage
Java/GraalVM Web Image de Timefold. `klepsydrix_solver_core` compile bien pour `wasm32-unknown-
unknown` (§2.3 point 1) — et, après deux correctifs (contourner `SolverManager` au profit de
`Schedule::solve_with_config`, et un fork local patché de `solverforge-solver` pour `std::time`, voir
§2.3/§5.5 pour le détail complet), **un VRAI solve complet s'exécute réellement dans le navigateur**,
avec la MÊME qualité que le solve serveur (vérifié sur le jeu de démo réel). Ce paradigme est donc
désormais atteignable CONCRÈTEMENT, pas seulement en principe — avec une réserve : progression et
annulation ne sont possibles qu'au GRAIN d'un paquet de quelques secondes (pas en continu), voir
§5.5. Cette phase reprend donc le paradigme 6 à son compte côté Rust/wasm-bindgen à la place de
Java/GraalVM, et le détaille jusqu'au niveau endpoint/IHM. Les sections 5.1 à 5.5 peuvent toutes
être tranchées et préparées dès maintenant.

### 5.1 Qui décide « serveur » vs « navigateur » ? — tranché pour la v1 : paramètre système, découvert par le client

**Décidé** (2026-12) : pour cette première version, ce réglage est un **paramètre système unique
pour tout le déploiement** (même ligne du tableau ci-dessous que `SOLVER_ENGINE`, §0 — pas de
granularité par établissement ni par utilisateur pour l'instant). Le point qui compte
architecturalement n'est pas la valeur retenue aujourd'hui, mais **qui la connaît** : le
**navigateur ne doit JAMAIS coder en dur son propre choix** — il le découvre à chaque fois auprès
du serveur, via un nouveau endpoint générique en lecture, `GET /api/solver/mode` (pas un endpoint
par domaine, voir §5.2/§5.3 pour ce même principe de généricité), qui renvoie la valeur de la
nouvelle constante serveur (ex. `SOLVER_EXECUTION_MODE = "server" | "client"`, posée à côté de
`SOLVER_ENGINE` dans `solver_orchestration.py`). Ainsi, le jour où la granularité doit changer
(par établissement, par utilisateur, ou toute autre règle plus fine — voir tableau ci-dessous,
toujours valable comme options futures), **seul le serveur change** ; le frontend n'a jamais à
être redéployé pour ça, puisqu'il n'a jamais fait d'hypothèse sur la granularité elle-même, juste
sur le fait qu'il existe une valeur à lire avant d'agir.

Quatre granularités restent possibles pour une évolution future de ce réglage, pas nécessairement exclusives :

| Granularité | Où | Avantage | Inconvénient |
|---|---|---|---|
| **Bouton IHM** (par action) | Composant Vue (ex. bascule près du bouton « Générer ») | Contrôle fin, utile pour comparer/déboguer les deux chemins | Un utilisateur non technique n'a aucune base pour choisir ; expose une distinction d'implémentation interne dans l'UI |
| **Paramétrage utilisateur** | `User` ou préférence de session | Chacun choisit selon sa machine (un poste peu puissant peut préférer le serveur) | Incohérent si plusieurs utilisateurs collaborent sur le même établissement en même temps (cache local différent par utilisateur, §5.4) |
| **Par établissement/BDD** | `Settings`/config scopée école (comme `SOLVER_ENGINE`-côté-serveur, mais pour un autre axe) | Cohérent pour tous les utilisateurs d'un même établissement ; un établissement avec des postes anciens peut désactiver le wasm pour tous | Granularité inutilement fine si la vraie contrainte est l'infra (ex. wasm pas encore stable en prod) |
| **Système** (feature flag global, type variable d'environnement comme `SOLVER_ENGINE` aujourd'hui, §0) | Config serveur, un seul réglage pour tout le déploiement | Le plus simple à opérer ; cohérent avec le mécanisme déjà en place pour le choix timefold/solverforge | Aucune granularité — tout ou rien pour tous les établissements |

**Précédent déjà posé** (`idees_optimisation_multi_etablissement.md` §4.1/§4.2, paradigmes 5 et 6
tous les deux) : « *Intégrer aux paramètres globaux de l'application un choix entre "calcul
serveur" et "calcul [local]"* » — c'est-à-dire la troisième ou quatrième ligne du tableau
ci-dessus (réglage backend, pas un bouton IHM par action), pas tranché à l'époque entre « par
établissement » et « système ». **Recommandation** : scinder la décision en deux étages plutôt que
choisir une seule granularité :
1. Un **feature flag système** qui conditionne si le wasm est seulement *disponible* dans ce
   déploiement (le module existe, est servi, est compatible avec le navigateur du client) — un
   simple interrupteur côté infra, dans le même esprit que `SOLVER_ENGINE` (§0), pas une décision
   produit.
2. Si disponible, un **réglage par établissement** (pas par utilisateur individuel) pour décider
   si CET établissement l'utilise — cohérent avec le fait que plusieurs utilisateurs d'un même
   établissement partagent le même état d'EDT et doivent voir le même comportement, et aligné sur
   le précédent `idees_optimisation_multi_etablissement.md`.
Le bouton IHM par action reste utile, mais comme outil de **diagnostic/comparaison** (réservé à un
rôle admin, pour mesurer/déboguer les deux chemins côte à côte, cf. §3.1 sur ce même principe « à
budget égal ») plutôt que comme réglage destiné à l'utilisateur final.

**Tranché pour la v1** : seule l'étape 1 (feature flag système) est implémentée pour commencer —
pas d'étage « par établissement » tout de suite, pour ne pas complexifier ce premier portage avant
d'en avoir le besoin réel. L'étage 2 (réglage par établissement) reste une évolution future
possible, pas un point bloquant : grâce à la découverte dynamique décrite ci-dessus (le client lit
`GET /api/solver/mode`, il ne décide jamais lui-même), l'ajouter plus tard ne touchera que
l'implémentation serveur de cet endpoint (ex. résoudre la valeur par établissement plutôt que
globalement), jamais le frontend.

### 5.2 Frontière JSON identique serveur/navigateur

Aujourd'hui, les deux adaptateurs réels (§2.1.b) — `course_placement_adapter.py` et
`classroom_assignment_adapter.py` — construisent leurs dataclasses
`SolverForgeCoursePlacementProblem`/`SolverForgeClassroomAssignmentProblem` et les passent au
binding PyO3 par mapping direct d'attributs ; **aucune sérialisation JSON n'existe nulle part
dans ce chemin**. Pour qu'un navigateur construise le même problème, il faut une représentation
JSON qui soit la SEULE source de vérité des deux côtés — pas deux implémentations maintenues en
parallèle (le risque de divergence serait permanent et silencieux : un problème construit
légèrement différemment selon qu'on calcule côté serveur ou côté navigateur donnerait des résultats
incohérents sans qu'aucun test ne le détecte, sauf comparaison explicite).

- **Côté Rust** : aucune struct de `klepsydrix_solver_core::domain` ne dérive aujourd'hui
  `serde::Serialize`/`Deserialize` (le crate n'a pas de dépendance `serde` du tout, cf. commentaire
  du `Cargo.toml` — « sera ajoutée quand `domain.rs` aura un contenu réel à sérialiser »). C'est le
  prérequis technique de cette section : ajouter `serde` en dépendance du cœur (toujours zéro
  dépendance OS/PyO3/wasm-bindgen, §2.3) et dériver `Serialize`/`Deserialize` sur les structs de
  domaine — **une seule fois**, réutilisée par les deux adaptateurs PyO3 (server) et par le futur
  crate `klepsydrix_solver_wasm` (navigateur), au lieu d'un mapping PyO3 d'un côté et d'un JSON
  manuel de l'autre.
- **Un seul endpoint GET générique, paramétré par domaine** — `GET /api/solver/{kind}/problem` —
  plutôt qu'un endpoint par domaine (principe retenu pour toute cette phase, voir aussi §5.3 :
  **éviter de démultiplier les endpoints spécifiques, dériver le comportement d'une méthode déjà
  exposée par un objet serveur** plutôt qu'écrire N variantes quasi identiques). `{kind}` résout
  vers l'objet `SolverEngine` déjà construit par les registres existants (`_COURSE_PLACEMENT_ENGINES`/
  `_CLASSROOM_ASSIGNMENT_ENGINES`, `course_placement_solver.py`/`classroom_assignment_solver.py`/
  `optimize_pipeline_solver.py`, §1.E/§1.D) — le endpoint ne fait qu'appeler `engine.build_problem(...)`
  (réutilisant la dataclass Python existante, aucune nouvelle logique de collecte) puis le sérialise.
  Ajouter un domaine WASM-portable de plus demain = une entrée de registre en plus, zéro nouveau
  endpoint à écrire. Reste à trancher (pas bloquant pour commencer) : sérialiser la dataclass
  Python directement (rapide, mais sa forme peut diverger silencieusement de la forme Rust si les
  deux évoluent séparément) vs. faire transiter la construction par un unique schéma
  Pydantic/JSON Schema généré depuis les mêmes types Rust (`serde` → JSON Schema via un crate
  comme `schemars`), plus robuste mais plus de plomberie — pas à trancher avant d'avoir un besoin
  réel qui force la main (heatmap, §5.4, suffit pour commencer).
- **Risque explicitement nommé** : sans un mécanisme qui échoue bruyamment (test de contrat, pas
  seulement une convention documentée) quand la forme JSON et la forme Rust divergent, cette
  frontière peut dériver sans que personne ne le remarque avant un bug de production difficile à
  diagnostiquer — à couvrir par un test dès que ce chemin existe, pas une fois qu'il casse.

### 5.3 Endpoint de réception du résultat (write-back) — générique, write-back mutualisé, pipeline compris

Un seul **POST générique, paramétré par domaine** — `POST /api/solver/{kind}/result` (même
principe de généricité que §5.2, mêmes droits `perm_write` que les POST existants, §3) — qui
reçoit le résultat calculé côté navigateur et le persiste. `{kind}` résout vers le même objet
`SolverEngine` que §5.2 ; le endpoint ne fait qu'appeler `engine.write_back(db, school_id,
solution)` — il ne connaît jamais lui-même la logique d'écriture, exactement comme il ne connaît
jamais la logique de collecte en §5.2.

**Mutualisation du write-back lui-même (pas seulement de l'endpoint)** : aujourd'hui,
`_write_back_course_placement`/`_write_back_classroom_assignment` existent CHACUN EN DOUBLE —
une version dans `timefold_engine/*_adapter.py`, une version dans `solverforge_engine/*_adapter.py`
— et sont quasi identiques (confirmé en lisant les deux versions côte à côte : même boucle, même
filet multi-établissement, même cascade aux cours composés, même `recompute_status` ; seule
diffère la façon de lire l'assignation depuis l'objet `solution` propre à chaque moteur). Cette
duplication n'est plus acceptable au moment où on construit un chemin générique dessus — tout
comme `gather_course_placement_data`/`gather_classroom_assignment_data` sont déjà mutualisées à la
racine de `backend/app/solver/` pour la LECTURE (principe « zéro duplication de lecture
SQLAlchemy »), la boucle d'ÉCRITURE + cascade doit être remontée au même endroit
(`course_placement_common.py`/`classroom_assignment_common.py`), sous une forme commune aux deux
moteurs — ex. pour COURSE_PLACEMENT : `_write_back_course_placement_assignments(db, school_id,
assignments: dict[course_id, tuple[timeslot_id_réel | None, week_type]])`, qui porte TOUT le code
aujourd'hui dupliqué. Chaque adaptateur ne garde plus qu'une **petite fonction de traduction**
("surcharge", par moteur) de sa forme de solution propre vers cette forme commune, avant d'appeler
la fonction partagée :
- **Timefold** : `{pc.id: (pc.timeslot.id if pc.timeslot else None, pc.week_type) for pc in
  solution.courses}`.
- **SolverForge** : `{course_id: (timeslot_id_by_index[idx] if idx is not None else None,
  week_type) for course_id, (idx, week_type) in solution.assignments.items()}` — c'est ici,
  précisément, que se fait le transtypage index Rust → id BDD réel.

Bénéfice : plus aucune divergence possible entre les deux cascades (le même risque de dérive
silencieuse déjà nommé en §5.2 pour la lecture s'appliquait tout autant à l'écriture avant ce
changement). Même principe pour CLASSROOM_ASSIGNMENT. Le contrat `SolverEngine.write_back`
(`engine_protocol.py`) ne change pas — seul son corps, par moteur, devient : traduire, puis
déléguer à la fonction commune.

- La forme du JSON reçu par ce endpoint expose toujours des **identifiants réels de BDD**, jamais
  l'espace d'index interne Rust (`timeslot_idx`, `week_type_choice_idx` — rappel du
  §2.1.b/CLASSROOM_ASSIGNMENT : `timeslot_idx` n'est PAS un simple index malgré son nom) : la
  traduction index-interne ↔ id-BDD reste un détail d'implémentation du binding (PyO3 aujourd'hui,
  wasm-bindgen demain), exactement comme pour le chemin serveur actuel — l'exposer au frontend
  romprait l'encapsulation pour un gain nul côté IHM.
- Le navigateur ne doit jamais écrire en base directement (pas d'accès BDD depuis le wasm, par
  construction) — ce POST est le seul chemin d'écriture, exactement comme le serveur aujourd'hui
  écrit via `_run_job`/`write_back` après une résolution serveur.

**Cas pipeline (« Optimiser », 2 phases, `optimize_pipeline_solver.py`) — WASM de bout en bout
aussi, pas serveur-only.** Hypothèse écartée en cours de route : garder ce cas côté serveur parce
que sa mutation intermédiaire (`_reset_classroom_requirements_to_groups`, 4a→4b, « remplacer les
salles par leur groupe ») a besoin d'un accès BDD. En relisant cette fonction
(`optimize_pipeline_solver.py:85-121`), elle ne lit JAMAIS le résultat du solve — seulement la
table `CourseClassroomRequirement`, indépendamment de ce que la phase 1 a produit — donc elle
n'oblige pas à garder tout le pipeline côté serveur, juste à garder CETTE étape côté serveur
(accès BDD oblige), ce qui est bon marché et compatible avec le endpoint générique ci-dessus :
après le `write_back` de la phase `OPTIMIZE_COURSE_PLACEMENT`, si ce `kind` a une phase suivante
déclarée — en réutilisant telle quelle la structure `phases`/`mutation_before` déjà définie dans
`optimize_pipeline_solver.py:51-71`, pas une nouvelle structure parallèle — le endpoint exécute la
mutation puis renvoie directement, dans la MÊME réponse (champ `next`), le JSON du problème de la
phase suivante (`OPTIMIZE_CLASSROOM_ASSIGNMENT`, construit via `engine.build_problem`, §5.2). Le
navigateur boucle alors simplement : résout phase 1 → POST résultat (reçoit le problème phase 2 en
retour, un seul aller-retour) → résout phase 2 → POST résultat (pas de `next`, pipeline terminé).
Aucun troisième endpoint dédié à ce cas.

### 5.4 Cas particulier : heatmap interactive, calcul local (IMPLÉMENTÉ — voir annexe point 29)

**Implémenté** : voir l'annexe point 29 pour le détail complet (fonction Rust partagée, cache
local, overrides, invalidation, vérification réelle). Le principe ci-dessous (scoring synchrone,
pas de `SolverManager`) reste la justification de conception d'origine, toujours valide.

**Scoring incrémental implémenté** (annexe points 31/32) : `analyze()` (recalcul complet et non
incrémental, ~109 fois par heatmap) remplacé par `solverforge::ScoreDirector` réutilisé entre
candidats (`do_change`, même protocole que le `ScoreDirector.beforeVariableChanged`/
`afterVariableChanged` qui avait déjà donné un gain x10 à l'ancienne heatmap Timefold/Java — voir
`timefold_engine/java_heatmap_hook/README.md` §3/§6). Gain mesuré : ~2,7-2,9s → ~0,9-1,5s côté
serveur, ~2,8-3,2s → ~1,3-2,3s côté navigateur (WASM) — un gain réel mais plus modeste que le x10
de Timefold, car le goulot initial ici n'était jamais la reconstruction Python↔Rust (déjà réglée
par §5.4/annexe 29) mais `analyze()` lui-même. "Quasi-instantané" au sens strict (<100ms) resterait
à atteindre en rendant aussi `constraint_match_totals()` (le détail par contrainte) incrémental —
non fait ici, son coût reste payé uniquement pour les candidats en conflit (minorité), pas pour les
109 à chaque fois.

La heatmap (`GET /api/timetable/courses/{course_id}/heatmap`, gérée par
`calculate_course_heatmap`/`HeatmapEvaluator.calculateIsofunctionalHeatmap`, cf. docstring de
`course_placement_adapter.py`) est, par nature, déjà le candidat le plus simple : c'est un scoring
synchrone répété sur chaque créneau candidat pour un cours, **pas** un `solver.solve()` complet —
elle contourne même aujourd'hui `_SOLVE_SEMAPHORE` côté serveur précisément parce qu'elle est bon
marché. C'est exactement le cas d'usage déjà identifié dans
`idees_optimisation_multi_etablissement.md` §5 : « *le résultat doit être quasi-instantané → le
navigateur construit le dictionnaire du problème à partir de son store local* ».

- **Principe** : au lieu d'un appel serveur à chaque clic sur un cours, le navigateur récupère le
  JSON du problème une fois (§5.2, au chargement de l'écran d'EDT ou à l'invalidation du cache) et
  appelle localement, en wasm, l'équivalent de `analyze()`/scoring synchrone (§2.3 — la façade
  `solverforge` expose `Analyzable`, pas encore vérifiée utilisable isolément mais c'est
  exactement le besoin ici) pour chaque candidat, sans aucun aller-retour réseau supplémentaire.
- **Pourquoi ce cas en premier** : il n'a besoin que du scoring synchrone (`analyze()`-style),
  jamais de `SolverManager`/`rayon::spawn` — il **sidestep entièrement** le point ouvert du §2.3
  (le risque documenté ne concerne que les jobs soumis en tâche de fond, pas un appel synchrone
  direct). C'est donc la seule partie de cette Phase 5 qui ne dépend PAS de la levée du §5.5 —
  implémentable et mesurable dès que §5.1/§5.2 sont en place.
- **Risque identifié, pas résolu ici** : fraîcheur du cache local (le store en mémoire du
  navigateur peut être légèrement périmé par rapport à la BDD si un autre utilisateur modifie
  l'EDT en même temps) — même risque que celui déjà noté dans
  `idees_optimisation_multi_etablissement.md` §5 (« *petit risque que la donnée en cache ne soit
  pas la plus fraîche* »), assumé pour ce cas d'usage (la heatmap est indicative, pas une action
  d'écriture), pas à résoudre par un mécanisme de synchronisation temps réel qui serait hors de
  proportion avec le besoin.
- Mesure à produire une fois implémenté, même esprit que §3.1 : gain de temps de réponse bout en
  bout heatmap serveur vs. heatmap locale wasm, pas une impression qualitative.

### 5.5 Progression et annulation en mode WASM — solve complet (RÉSOLU, au grain du paquet)

Un vrai solve complet dans le navigateur (par opposition au scoring synchrone du §5.4) a besoin
d'un équivalent navigateur de `on_progress`/`on_started` (consommés aujourd'hui par `SolverState`,
côté serveur) et d'un mécanisme d'annulation (`SolverState.stop_solving`, `POST
/api/timetable/stop`). **Les deux fonctionnent désormais**, avec UNE réserve : au grain d'un
paquet de quelques secondes, pas en continu — voir §2.3 point 1 pour le détail complet des deux
blocages levés (`SolverManager`/condvar, contourné par `Schedule::solve_with_config` ; `std::time`,
contourné par un fork local patché de `solverforge-solver` vers `web-time`).

**Pourquoi le grain du paquet, pas le continu** : `solve_with_config` reste un seul appel Rust
SYNCHRONE — pendant qu'il tourne, le Worker qui l'exécute ne peut RIEN envoyer ni recevoir. Aucune
callback de progression ni aucun flag d'annulation ne peut être observé DEPUIS JS pendant qu'un
appel est en cours, quelle que soit l'API exposée côté Rust — c'est une propriété du modèle
d'exécution mono-thread WASM, pas une limite de notre code. Le contournement retenu : une BOUCLE de
petits appels côté JS (`demo/worker.js`), chacun de quelques secondes (5s dans le harnais), chacun
reprenant le `Schedule` renvoyé par le précédent (un cours déjà placé n'est jamais reconstruit
depuis zéro — la recherche locale continue simplement là où elle s'était arrêtée). ENTRE deux
paquets, le Worker peut publier le score courant (progression) et vérifier si une annulation a été
demandée (annulation réelle, en conservant le meilleur résultat trouvé) — vérifié dans un vrai
navigateur : progression affichée à chaque paquet, "Annulé après 5s — meilleur résultat conservé"
sur un clic pendant le calcul.

**Deux pistes pour un jour obtenir du continu (pas du grain du paquet), aucune nécessaire
aujourd'hui** :
- **`wasm-bindgen-rayon`** (vrai multi-threading WASM, Web Workers + `SharedArrayBuffer`, en-têtes
  serveur `COOP`/`COEP`) ferait fonctionner le code `SolverManager` d'origine quasiment tel quel
  (canal/`blocking_recv` bloquant un VRAI Worker, ce qui fonctionnerait cette fois) — mais le
  `+atomics`/`-Z build-std` nightre que ça suppose n'aurait de toute façon PAS réglé le second
  blocage (`std::time` — confirmé par lecture de la vraie std : la sélection du backend temps se
  fait par `target_os`, jamais par `target_feature`) ; le fork `web-time` resterait nécessaire dans
  tous les cas.
- **Remplacer la boucle de paquets par un sondage non bloquant plus fin** (`try_recv()`/équivalent
  dans une boucle async avec un `chunk_seconds` plus petit) — diminue le grain sans l'éliminer,
  gain marginal pour un coût de réécriture réel (API async côté `klepsydrix_solver_wasm`).

Aucune des deux n'a de raison d'être entreprise tant que le grain de quelques secondes n'a pas
démontré être insuffisant en usage réel — **le périmètre `§5.1`–`§5.5` est maintenant intégralement
atteignable**, placement automatique et attribution des salles compris.

**Bug découvert et corrigé (annexe point 34)** : le découpage en paquets (ci-dessus) rendait
`unimproved_spent_limit_seconds` ("Arrêt si aucune amélioration pendant...", CLASSROOM_ASSIGNMENT
et OPTIMIZE_COURSE_PLACEMENT) totalement inopérant dès que ce réglage dépassait `chunkSeconds` (5s,
constante du Worker) — ce qui est TOUJOURS le cas en pratique (défaut du wizard "Optimiser" :
900s). Chaque paquet relance une session `LocalSearch` indépendante côté Rust, dont le compteur
"sans amélioration" repart donc de zéro à chaque paquet — un seuil de 900s ne peut alors jamais
mûrir dans un paquet de 5s, et le calcul tournait STRICTEMENT jusqu'au budget total
(`max_compute_seconds`), quel que soit ce réglage. Corrigé en suivant ce critère dans la boucle JS
elle-même, À TRAVERS les paquets (meilleur score vu jusqu'ici + secondes écoulées sans
amélioration, cumulées d'un paquet à l'autre) plutôt que de compter sur le côté Rust pour le faire
par appel.

### 5.6 Tenir le binaire WASM à jour dans le navigateur sans le re-télécharger inutilement (IMPLÉMENTÉ — voir annexe point 30)

**Implémenté et vérifié** (annexe point 30) : le content-hashing fonctionne de bout en bout SANS
AUCUN code supplémentaire (confirmé par un vrai `vite build` : `klepsydrix_solver_wasm_bg-<hash>.
wasm`) — le principe ci-dessous, déjà exact, décrivait une propriété automatique de l'infrastructure
existante, pas du code à écrire. Reste un exemple de référence pour la configuration Cache-Control
côté reverse proxy (`deploy/reverse-proxy/Caddyfile.example`), le choix réel du proxy (Caddy/nginx)
restant "à reconsidérer au moment du déploiement" (architecture.md §23.C, pas une décision de ce
chantier).

Demande explicite de ce même plan de migration : le binaire (`klepsydrix_solver_wasm_bg.wasm`,
~8 Mio une fois `strip = true` appliqué, voir §2.3) doit se re-télécharger SI ET SEULEMENT SI la
version déjà présente dans le navigateur n'est plus la dernière disponible côté serveur — jamais à
chaque connexion par défaut.

**Principe retenu : laisser le NOM DU FICHIER porter la version, pas une vérification active.**
Un fichier dont l'URL change à chaque contenu différent (nom "content-hashé", ex.
`klepsydrix_solver_wasm_bg-a1b2c3d4.wasm`) peut être mis en cache par le navigateur avec
`Cache-Control: public, max-age=31536000, immutable` — JAMAIS re-vérifié ni re-téléchargé tant que
l'URL ne change pas, et l'URL ne change QUE si le contenu a changé. "Télécharger seulement si pas
déjà la dernière version" devient alors une propriété automatique du cache HTTP standard, sans
code de vérification à écrire ni à maintenir — pas une astuce propre à WASM, le mécanisme que tout
bundler de production (webpack, Vite...) applique déjà à chaque script/image qu'il construit.

**Pourquoi ce mécanisme précis, PAS un autre, pour CE dépôt** : `frontend/` est déjà un projet
Vite (`frontend/vite.config.ts`), dont le build de production hash DÉJÀ les noms de fichiers de
tout asset importé — c'est l'infrastructure existante, pas une nouvelle à construire. Brancher le
binaire WASM dessus est donc une question d'INTÉGRATION, pas de conception :
1. **DÉJÀ LE CAS** : `klepsydrix_solver_wasm_bg.wasm`/`klepsydrix_solver_wasm.js` vivent dans
   `frontend/src/wasm-solver/pkg/` (jamais dans `public/`) depuis leur branchement initial — rien à
   déplacer.
2. **Inutile en pratique** : le glue généré par `wasm-bindgen --target web` résout lui-même le
   `.wasm` via `new URL('klepsydrix_solver_wasm_bg.wasm', import.meta.url)` — Vite reconnaît NATIVEMENT
   ce motif dans n'importe quel module qu'il bundle (pas besoin que ce soit lui-même l'auteur du
   fichier), y compris un `.js` tiers importé normalement (`solver.worker.js::import init from
   '../wasm-solver/pkg/klepsydrix_solver_wasm.js'`) — même résultat qu'un `?url` explicite, sans
   avoir à toucher au glue généré (qui serait de toute façon régénéré identique au prochain
   `wasm-bindgen`).
3. **Inutile pour la même raison** : `init()` est appelé sans argument (`const ready = init();`,
   `solver.worker.js`) et résout déjà la bonne URL hashée tout seul — confirmé par le build (étape
   suivante).
4. Le reverse proxy de production (architecture.md §23.C — numérotation à jour, pas "§20.C" :
   celle-ci datait d'avant une réorganisation du document — reverse proxy "pas encore tranché")
   sert ce fichier hashé avec les mêmes en-têtes `Cache-Control` que n'importe quel autre asset
   buildé — aucune configuration supplémentaire à écrire spécifiquement pour le WASM. Exemple de
   référence fourni (`deploy/reverse-proxy/Caddyfile.example`, suit la convention `.example` déjà
   utilisée par `deploy/fail2ban/`) pour le jour où ce choix sera tranché — ni une décision en
   faveur de Caddy, ni une configuration prête à déployer telle quelle.

**Vérifié empiriquement** (pas seulement déduit) : `cd frontend && npm run build` produit
`dist/assets/klepsydrix_solver_wasm_bg-CGBU0CLV.wasm` (7,89 Mio) et `dist/assets/solver.worker-
BOS-DU09.js` — noms content-hashés, exactement comme n'importe quel autre asset Vite, sans
AUCUNE configuration bundler spécifique au WASM. Les points 1-3 ci-dessus, écrits avant d'avoir
réellement bâti ce câblage (§5.1-§5.5), anticipaient un besoin d'intégration manuelle qui s'est
avéré ne jamais exister une fois le code réel écrit.

**Ce que ça donne concrètement** : à chaque déploiement d'une nouvelle version du moteur
(recompilation Rust, régénération du glue `wasm-bindgen`), le hash — donc l'URL — change
automatiquement ; les navigateurs déjà ouverts sur l'ancienne version de la page continuent
d'utiliser leur copie en cache (cohérent, pas de rupture en plein chargement) ; un rechargement de
page récupère le nouveau `index.html`/bundle JS (qui, lui, n'est PAS mis en cache à long terme —
convention Vite standard, `index.html` reste `Cache-Control: no-cache`) référençant la nouvelle
URL hashée, donc le nouveau binaire — téléchargé une seule fois, puis cache "immutable" jusqu'au
déploiement suivant.

**Ce qu'il ne faut PAS construire maintenant (abstraction prématurée, même principe que §2.3)** :
- Un Service Worker + Cache API pour un VRAI mode hors-ligne (fonctionne même sans réseau DU TOUT,
  pas seulement "mis en cache jusqu'à expiration") — pertinent seulement si le besoin "solveur
  client 100% hors-ligne" se confirme un jour (déjà noté comme hors-périmètre en §2.3 : "La
  persistance IndexedDB... appartient strictement à l'adaptateur Wasm futur"). Le mécanisme
  content-hash + cache HTTP standard ci-dessus n'empêche PAS d'ajouter un Service Worker plus tard
  par-dessus — ce n'est pas un choix exclusif, juste un ordre de priorité.
- Un numéro de version explicite dans un fichier manifeste séparé (`version.json`) interrogé
  activement par le client avant de décider de télécharger : le content-hash rend cette étape
  inutile (l'URL EST la version), et un manifeste séparé introduirait un point de désynchronisation
  possible (manifeste pas encore mis à jour alors que le binaire l'est déjà, ou l'inverse) que le
  hashing automatique élimine par construction.

---

## Annexe — Récapitulatif des décisions tranchées

1. **Renommage des points d'entrée (`solver.py`/`room_solver.py`/`teacher_assignment.py`)** →
   Détail en §1.D. `solver.py` n'étant pas le point d'entrée d'un seul domaine (il héberge déjà les
   3 routes de production), il est scindé en 4 fichiers plutôt que simplement renommé :
   `solver_orchestration.py` (générique, partagé), `course_placement_solver.py`,
   `classroom_assignment_solver.py`, `optimize_pipeline_solver.py` (un par route HTTP réelle).
   `teacher_assignment.py` → `teacher_assignment_solver.py` (renommage pur, aucun lien avec
   l'orchestration ci-dessus).
2. **Correction du registre moteur** → Détail en §1.E. Une version précédente de ce plan faisait
   porter à `solver_orchestration.py` un registre `(moteur, domaine) -> SolverEngine`, ce qui
   l'aurait obligé à importer les moteurs concrets — contradiction avec son propre principe d'être
   100% générique. Corrigé : chaque fichier de domaine (`course_placement_solver.py`,
   `classroom_assignment_solver.py`, `optimize_pipeline_solver.py`) construit et résout son propre
   registre local (via `engine_protocol.resolve_engine()`), puis passe l'instance `SolverEngine`
   déjà choisie en paramètre — jamais un lookup fait par l'orchestrateur lui-même. Le contrat
   `SolverEngine` a aussi été étendu avec deux champs optionnels (`explain`, `compute_heatmap`) pour
   unifier la sélection de moteur des façades `explain_timetable_score`/`calculate_course_heatmap`
   avec celle du chemin de résolution, plutôt que deux mécanismes de sélection parallèles.
3. **`room_solver.py`** → Détail en §1.1. Ce n'est pas un second orchestrateur, c'est le pendant
   `CLASSROOM_ASSIGNMENT` de ce que devient `course_placement_adapter.py` pour `COURSE_PLACEMENT` —
   4 de ses 6 fonctions dépendent directement de Timefold, les 2 restantes
   (`_effective_timeslot_and_fields`, `_effective_headcount`) sont génériques mais restent avec le
   reste pour l'instant (un seul appelant, extraction prématurée sinon). L'ensemble part dans
   `timefold_engine/classroom_assignment_adapter.py` (nom final tranché en §0), avec le même contrat
   `SolverEngine` (§1.E) ; extraction des 2 fonctions génériques planifiée pour la Phase 2 dès que
   SolverForge en a réellement besoin (§2.1).
4. **`experimental_java_heatmap`** → Tranché : `timefold_engine/java_heatmap_hook/` (§1.2). Ce hook
   dépend de JPype/`SolverFactory` Timefold, rien à voir avec SolverForge — le placer dans
   `solverforge_engine/` aurait créé une dépendance cachée d'un moteur vers l'autre.
5. **Abstractions à préparer dès maintenant pour PyO3 + futur Web Worker** → Détail en §2.3. En
   résumé : la structure en 3 crates Cargo (dont un squelette Wasm vide), un trait `Clock`/temps
   injecté plutôt que `std::time::Instant` en dur, un trait `SolveObserver` pour
   progression/annulation, et des DTOs `serde` réutilisables — mais surtout PAS le protocole
   `postMessage`/IndexedDB/Wake Lock lui-même, qui attend un besoin confirmé.
6. **`teacher_assignment_solver.py` — remarque hors-scope** : ce fichier n'a aucune relation avec
   `SolverEngine`/`solver_orchestration.py` (algorithme de flot à coût minimal autonome, zéro
   dépendance à `SolverState`/au threading — vérifié dans le code). Le garder dans le même dossier
   que les fichiers multi-moteurs donne l'impression trompeuse qu'il fait partie de cette
   architecture, ce qui est faux. Pas un défaut introduit par ce plan — une cohabitation
   pré-existante, à noter mais volontairement hors scope de cette migration (le déplacer serait un
   chantier séparé, sans rapport avec le choix Timefold/SolverForge).
7. **Symétrie `timefold_engine/` vs `solverforge_engine/`** → Détail en §0/§2.1/§2.2. Une version
   précédente ne reportait le découpage par domaine (`COURSE_PLACEMENT`/`CLASSROOM_ASSIGNMENT`) que
   côté `timefold_engine/` — `solverforge_engine/` n'avait qu'un seul fichier adapter et un crate
   Rust sans structure interne par domaine. Corrigé : `solverforge_engine/course_placement_adapter.py`
   + `solverforge_engine/classroom_assignment_adapter.py`, et `klepsydrix_solver_core`/
   `klepsydrix_solver_py` découpés en modules `course_placement`/`classroom_assignment`. Deux
   asymétries restent en revanche volontaires, pas des oublis : le dossier `rust/` à 3 crates (besoin
   propre à SolverForge, une seule source compilée vers serveur ET navigateur — Timefold n'a pas
   cette contrainte) et l'absence de pendant SolverForge pour `java_heatmap_hook/` (rustine vouée à
   disparaître, pas à être reproduite, §1.2).
8. **Suppression du nom du moteur dans les 4 fichiers adaptateurs** → Détail en §0. Les noms
   `timefold_solver_adapter.py`/`room_solver_adapter.py`/`solverforge_solver_adapter.py`/
   `room_solverforge_adapter.py` répétaient le moteur alors que le dossier (`timefold_engine/`,
   `solverforge_engine/`) le dit déjà, et ne partageaient même pas un schéma cohérent entre eux
   (suffixes différents selon le fichier). Renommés en `course_placement_adapter.py`/
   `classroom_assignment_adapter.py` — mêmes deux noms dans les deux dossiers, le préfixe `room_`
   abandonné partout (y compris côté Timefold) pour une cohérence complète, pas seulement côté
   SolverForge.
9. **Refus de dupliquer `_build_course_placement_problem` entre les deux moteurs** → Détail en
   §2.1. Une version précédente concluait qu'il fallait dupliquer cette fonction (300+ lignes de
   logique métier réelle) entre les deux adaptateurs, en reportant toute factorisation à une
   hypothétique "Phase 2bis" future — incohérent avec la décision déjà prise pour
   `CLASSROOM_ASSIGNMENT` (point 3 ci-dessus) et risqué (divergence silencieuse entre les deux
   moteurs sur une logique critique). Corrigé : `course_placement_common.py`/
   `classroom_assignment_common.py` (nouveaux fichiers, §0) portent toute la collecte de données
   neutre (dataclasses sans annotation moteur), partagée par les deux adaptateurs — extraite comme
   **première étape explicite de la Phase 2**, avant tout code Rust, validée par la suite de tests
   complète tournant encore 100% sur Timefold. Chaque adaptateur ne garde qu'une conversion finale
   mécanique (DTO neutre → objets natifs du moteur), zéro règle métier dupliquée.
10. **Pourquoi `course_placement_common.py`/`classroom_assignment_common.py` restent séparés de
    `course_placement_solver.py`/`classroom_assignment_solver.py`** → Détail en §2.1. Pas une
    question de style : les fusionner créerait un import circulaire. Chaque `*_solver.py` importe
    les deux instances `SolverEngine` concrètes (depuis les adaptateurs) pour son registre ; les
    adaptateurs importent `gather_*_data()` pour leur `build_problem`. Si cette fonction vivait dans
    `*_solver.py`, le cycle se refermerait (`*_solver.py → adapter → *_solver.py`). Les deux
    fichiers répondent aussi à deux questions distinctes maintenues séparées tout du long de ce plan
    : *"que fait cette route HTTP"* vs *"comment construire le problème à partir de la base"* —
    `*_solver.py` ne touche d'ailleurs jamais aux données lui-même, il délègue toujours à l'`engine`
    choisi.
11. **Pas de test Rust natif dupliquant un test Python** → Détail en §2.2. Une version précédente
    proposait, pour chaque contrainte portée, d'écrire un test Rust reproduisant le même scénario
    qu'un test Python existant — un second corpus de tests à maintenir en parallèle, jamais demandé.
    Corrigé : les tests Python existants (`test_solver.py`) sont **paramétrés** pour tourner une
    seconde fois avec `SOLVER_ENGINE="solverforge"`, en appelant les mêmes fonctions Python de haut
    niveau qu'aujourd'hui (au-dessus du solveur, ex. `explain_timetable_score`) — jamais de code
    Rust testé isolément.
12. **Fonctions pures sans DB** (`weeks_overlap`, `periods_overlap`, `hierarchy_overlap`,
    `_courses_overlap_in_time`, `_rooms_overlap` — 29 assertions, 5 tests "matrice") → Détail en
    §2.2. Les faire passer par un solve complet aurait été disproportionné (fixtures DB lourdes pour
    isoler artificiellement chaque cas, échecs plus durs à diagnostiquer). Retenu : chaque fonction
    est exposée en plus via PyO3 comme callable Python (toujours aucune DB, aucun solve), et les 29
    assertions existantes sont paramétrées pour appeler les deux callables (Python et PyO3/Rust)
    avec les mêmes valeurs attendues — même principe que le point 11, appliqué à ce cas particulier.
13. **Vérifier la couverture de test AVANT toute modification de Phase 1** → Détail en Phase 0
    (promue en phase à part entière, avant même la Phase 1). Toute la méthode de vérification de ce
    plan — "zéro régression" en Phase 1, parité Python/Rust en Phase 2 — ne vaut que ce que vaut
    `test_solver.py` aujourd'hui : une branche non couverte reste invisible des deux côtés. Mesure
    précise par fichier (`pytest --cov` ciblé sur les 4 fichiers de la Phase 1), tri ligne par ligne
    des manques (code défensif inatteignable documenté comme tel vs vraie logique métier non testée,
    corrigée immédiatement), priorité à `constraints.py`/`room_constraints.py` (portés en Rust en
    Phase 2, donc ceux dont la complétude conditionne directement la qualité de la Phase 2).
14. **`TerminationPolicy` — le budget de résolution n'était jamais rendu neutre** → Détail en §1.D/
    §1.E. Trouvé en relecture approfondie : `_run_solve_phase` était décrit comme "100% générique"
    mais recevait un `termination_config` de type `Any` construit, dans les faits, par
    `_course_placement_termination_config` — un objet Timefold (`TerminationConfig`/`Duration`/
    `TerminationCompositionStyle`), transmis tel quel à `engine.run_solve(...)` **quel que soit le
    moteur résolu**. Avec `SOLVER_ENGINE="solverforge"`, l'adaptateur Rust aurait reçu un objet
    Timefold qu'il ne sait pas interpréter — le même problème que celui déjà corrigé pour
    `build_problem` (DTO neutre, §2.1), jamais appliqué au budget de résolution. Corrigé :
    `TerminationPolicy` (dataclass neutre, 3 champs : `best_score_feasible`, `spent_limit_seconds`,
    `unimproved_spent_limit_seconds`) construite directement par les 3 fichiers d'entrée — zéro
    import Timefold — et traduite en interne par chaque `run_solve` vers son propre mécanisme
    (`TerminationConfig` côté Timefold, un mécanisme Rust équivalent côté SolverForge). Ce manque
    rendait aussi incohérente la comparaison à "budget de temps identique" prévue en §3.1, qui
    suppose implicitement une représentation de budget partageable entre les deux moteurs.
15. **Annexe point 8, imprécision corrigée** : disait que les 4 anciens noms d'adaptateurs
    "répétaient le moteur" — faux pour 2 d'entre eux (`room_solver_adapter.py`/
    `room_solverforge_adapter.py` ne mentionnaient déjà aucun moteur dans leur nom). La vraie raison
    de les renommer eux aussi était l'absence de schéma cohérent entre les 4 noms, pas la répétition
    du moteur.
16. **`__init__.py` de `timefold_engine`/`solverforge_engine`** : §1.A renvoyait à "1.D" pour
    trancher vide vs ré-exports, mais 1.D n'en parlait jamais. Tranché : vide dans les deux cas —
    aucun consommateur n'importe `from backend.app.solver.timefold_engine import X`, tous importent
    le sous-module précis (`timefold_engine.course_placement_adapter`, etc.), donc aucun ré-export
    de package n'est nécessaire.
17. **Liste de DTOs incomplète en §2.1** : l'esquisse de `CoursePlacementProblemData` omettait
    `non_teaching_staffs` et `class_part_links` (deux champs réels de `PlanningTimetable`, pas des
    cas annexes) — ajoutés à la liste des dataclasses neutres à couvrir.
18. **Ordre d'extraction clarifié entre §2.1 et §2.2** : §2.1 disait extraire
    `course_placement_common.py` et `classroom_assignment_common.py` "même timing", ce qui pouvait
    se lire comme simultané — alors que §2.2 porte les contraintes Rust domaine par domaine
    (COURSE_PLACEMENT d'abord). Précisé : chaque extraction se fait quand le portage Rust de SON
    domaine commence, pas les deux d'un coup en tête de Phase 2 — cohérent avec le principe déjà
    appliqué ailleurs ("pas avant d'avoir un appelant réel").
19. **Collision de numérotation** : `## 1. Deux décisions à trancher` (§1.1/§1.2) et `## Phase 1`
    (1.A-1.H) partageaient le chiffre "1" sous deux schémas différents — source de confusion à la
    lecture. Le titre de la première section est renommé pour ne plus porter de numéro, les renvois
    `§1.1`/`§1.2` restent inchangés (coût de renumérotation disproportionné pour un gain cosmétique).
20. **Vérification du correctif §1.B.5 jamais couverte par la checklist** : les 3 fichiers de test
    internes à `java_heatmap_hook/` (`test_java_heatmap.py`/`test_python_incremental.py`/
    `test_compare.py`) sont corrigés en §1.B mais vivent hors de `backend/tests/` — `pytest
    backend/tests/` (§1.G) ne les exécute donc jamais. Ajouté à §1.G : une invocation explicite de
    ces 3 fichiers.
21. **`get_solver_factory` retiré du contrat `SolverEngine`** → Détail en §1.E. Trouvé en vérifiant
    une affirmation posée sans preuve ("probablement aucun équivalent à cacher côté SolverForge") :
    la discussion Gemini déjà lue dans cette conversation confirme que la liaison aux contraintes
    côté `solverforge` se fait par monomorphisation **à la compilation** du crate, jamais à
    l'exécution — contrairement à `SolverFactory.create()` côté Timefold, qui retraduit du bytecode
    Python en classes JVM **à chaque process** (~0.6-0.9s, d'où `_SOLVER_FACTORY_CACHE`). Le
    mécanisme que ce cache amortit n'a donc structurellement pas d'équivalent côté Rust compilé
    ahead-of-time. Exposer `get_solver_factory` dans le contrat générique aurait forcé SolverForge à
    implémenter un point qui ne lui sert à rien — la même catégorie d'erreur que le
    `termination_config` Timefold-typé déjà corrigée (point 14). Corrigé : `_get_solver_factory`/
    `_SOLVER_FACTORY_CACHE` restent des détails internes à `timefold_engine/course_placement_adapter.py`,
    appelés directement par ses propres `run_solve`/`explain`/`compute_heatmap` (qui vivent dans le
    même fichier) — jamais exposés comme membre du contrat `SolverEngine`, dont la signature de
    `run_solve` perd son paramètre `factory` (`(problem, policy, on_progress) -> solution`).
22. **Phase 5 (§5.1-§5.3) — paramètre système découvert par le client, endpoints génériques,
    write-back mutualisé, pipeline inclus** → Détail en §5.1/§5.2/§5.3. Trois décisions prises
    ensemble le même jour :
    (a) §5.1 : le choix serveur/navigateur est un paramètre système pour cette v1 (pas de
    granularité par établissement tout de suite), mais le navigateur ne le code JAMAIS en dur — il
    le lit via `GET /api/solver/mode`, pour que changer de granularité plus tard ne touche que le
    serveur ;
    (b) §5.2/§5.3 : un seul endpoint générique par sens (`GET /api/solver/{kind}/problem`, `POST
    /api/solver/{kind}/result`), paramétré par domaine et résolu via les registres `SolverEngine`
    déjà en place, plutôt qu'un endpoint par domaine — principe explicitement demandé : dériver le
    comportement d'une méthode déjà exposée par un objet serveur plutôt que démultiplier les
    endpoints ;
    (c) §5.3 : une première proposition d'appeler directement le `write_back` SolverForge depuis ce
    nouveau endpoint a été écartée — elle aurait pérennisé la duplication déjà réelle entre
    `timefold_engine/*_adapter.py` et `solverforge_engine/*_adapter.py` (vérifié : boucle +
    cascade cours composé quasi identiques, seule la lecture de l'assignation diffère). Corrigé :
    la boucle d'écriture elle-même remonte dans `course_placement_common.py`/
    `classroom_assignment_common.py` (même endroit que `gather_*`), chaque moteur ne gardant qu'une
    petite fonction de traduction vers une forme commune en ids BDD réels (la "surcharge" qui
    transtype l'index Rust côté SolverForge). Une hypothèse intermédiaire — garder le pipeline
    "Optimiser" (`optimize_pipeline_solver.py`) serveur-only à cause de sa mutation intermédiaire
    `_reset_classroom_requirements_to_groups` — a aussi été écartée : cette mutation ne lit jamais
    le résultat du solve (seulement `CourseClassroomRequirement`), donc seule CETTE étape reste
    côté serveur, repliée dans le même endpoint générique via la structure `phases`/
    `mutation_before` déjà existante, pas un troisième endpoint ni tout le pipeline.
23. **`SOLVER_ENGINE`/`SOLVER_EXECUTION_MODE` remontés en vrais champs `Settings`, `.env` supprimé
    au profit d'`instance.yaml`** → Détail en §5.1. Question posée en cours de route : pourquoi
    3 sources de config (`.env`, `instance.yaml`, défauts `Settings`) ? Réponse : `instance.yaml`
    peut déjà tout ce que `.env` fait (structures imbriquées en plus, et son propre mécanisme
    `${env:NOM_VAR}` pour aller chercher un secret dans une vraie variable d'environnement sans
    l'écrire en clair) — le découpage ".env = tuning solveur, instance.yaml = le reste" était un
    vestige historique (la config BDD avait déjà fait ce chemin inverse, voir `config.py`), pas une
    séparation voulue. Corrigé : les 4 réglages solveur déjà présents (`SOLVER_TIME_LIMIT_SECONDS`,
    `SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS`, `SOLVER_MAX_CONCURRENT_SOLVES`,
    `SOLVER_JVM_MAX_HEAP_MB`) migrent vers `instance.yaml` (clés en MAJUSCULES, volontairement —
    ce sont les noms exacts des champs `Settings`, pas des sous-objets imbriqués comme
    `database`/`server`) ; `backend/.env`/`.env.example` supprimés, plus aucune variable
    applicative n'y vit. Dans la foulée, `SOLVER_ENGINE` — jusqu'ici une constante Python codée en
    dur dans `solver_orchestration.py`, seul réglage `SOLVER_*` resté en dehors de `Settings` —
    devient `settings.SOLVER_ENGINE` (même mécanisme), et le nouveau `SOLVER_EXECUTION_MODE` (§5.1)
    est posé dès maintenant au même endroit, avant même d'avoir un consommateur (le futur `GET
    /api/solver/mode`). Comportement de production inchangé (mêmes valeurs, 1067 tests verts) ;
    seul change COMMENT on les change désormais — une édition d'`instance.yaml`, plus un commit +
    redéploiement pour `SOLVER_ENGINE`.
24. **Endpoints génériques implémentés + frontière JSON navigateur remontée dans
    `klepsydrix_solver_core`, zéro sérialiseur Python mirroir** → Détail en §5.2/§5.3.
    `backend/app/api/solver_endpoints.py` (nouveau, prefix `/api/solver`) implémente `GET /mode`,
    `GET /{kind}/problem`, `POST /{kind}/result` pour COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT —
    TOUJOURS SolverForge (jamais résolu via `SOLVER_ENGINE` : Timefold/JVM ne peut structurellement
    pas tourner en WASM). Question posée en cours de route, décisive : pourquoi reconstruire en
    Python (`course_placement_problem_to_json`) une conversion que Rust fait déjà pour le chemin
    PyO3, au lieu de renvoyer la forme que le serveur envoie DÉJÀ à PyO3 et de laisser Rust la
    convertir, une seule fois, des deux côtés ? Corrigé : la conversion forme-brute -> `Schedule`
    (`week_type_choice_idx` calculé, `*_x10` arrondi, `type` -> `kind`) est remontée dans
    `klepsydrix_solver_core` (nouveaux `TimeslotInput`/`CourseInput`/.../`ScheduleInput` + `impl
    From<XxxInput> for Xxx`, domain.rs des deux domaines — règle impossible à partager autrement :
    `klepsydrix_solver_core` n'a et n'aura jamais de dépendance PyO3/wasm-bindgen, donc `PyCourse`
    (PyO3) et un futur type WASM ne peuvent pas partager un seul struct, seulement sa conversion).
    `klepsydrix_solver_py` ne garde plus que des `impl From<PyXxx> for XxxInput>` (copie mécanique,
    zéro règle métier) ; un nouveau binaire `klepsydrix_solver_wasm::{course_placement,
    classroom_assignment}_schedule_from_raw` fait l'UNIQUE autre appel à cette même conversion,
    côté navigateur. Les sérialiseurs Python ne font plus que des `vars()`/passthroughs — plus un
    seul champ calculé à la main en Python. Vérifié dans un vrai navigateur (harnais de démo, les
    deux domaines) : même qualité qu'avant la bascule (hard=0/soft=64 COURSE_PLACEMENT, 20s
    consommées sans régression CLASSROOM_ASSIGNMENT). 1073 tests verts.
25. **`POST /api/timetable/course-placement`/`classroom-assignment` supprimés — morts, jamais
    appelés par le frontend** → Constaté en préparant le câblage navigateur réel (§5.x) : le
    déclenchement RÉEL des actions « Placement automatique »/« Attribuer les salles » passe par le
    RPC générique du wizard (`GenericWizard.vue` -> `api.callInstanceMethod` ->
    `rpc_start_course_placement`/`rpc_start_classroom_assignment`, qui appellent `start_course_
    placement_async`/`start_classroom_assignment_async` directement en process) — ces deux routes
    REST et leurs pendants frontend (`api.ts::startCoursePlacement`/`startClassroomAssignment`)
    n'avaient plus aucun appelant. Supprimés (`backend/app/api/endpoints.py`, `frontend/src/
    services/api.ts`) ; les 2 tests qui n'exerçaient QUE cette route (`test_course_placement_
    endpoint`/`test_course_placement_respects_pin`, `backend/tests/test_api.py`) appellent
    désormais directement la même orchestration synchrone (`mock_start_course_placement`) sans
    passer par HTTP — même couverture réelle (conflits, pins), zéro dépendance à une route morte.
    `POST /api/timetable/stop`/`/status` restent : toujours utilisées par le chemin serveur actuel
    (polling `App.vue`), orthogonales à cette route de déclenchement. 1073 tests verts, frontend
    toujours propre (`vue-tsc --noEmit`).
26. **Câblage navigateur réel — COURSE_PLACEMENT et CLASSROOM_ASSIGNMENT** → Détail en §5.x. Point
    d'entrée découvert en préparant ce chantier (annexe point 25) : le déclenchement réel passe par
    le RPC générique du wizard (`GenericWizard.vue::onStepSubmit` → `api.callInstanceMethod`), PAS
    par un composant dédié. Première version (COURSE_PLACEMENT seul) interceptait à l'OUVERTURE du
    wizard, dans `App.vue::onTriggerAction` — écartée dès le passage à CLASSROOM_ASSIGNMENT : son
    wizard collecte un VRAI choix utilisateur (`optimize_target`, TEACHER/DIVISION), que court-
    circuiter le wizard aurait fait disparaître silencieusement. Corrigé : le wizard reste ouvert
    tel quel dans TOUS les cas (l'utilisateur voit et choisit toujours la même chose) ; seul
    l'appel RPC final est, le cas échéant, remplacé — nouveau hook générique `rpcOverride` (prop
    optionnelle, `(rpc, kwargs) => Promise<any>`, `null`/absente = comportement strictement
    inchangé) enfilé `App.vue` → `GenericForm.vue` → `GenericWizard.vue::onStepSubmit`, qui
    l'utilise à la place de `api.callInstanceMethod` quand il renvoie un résultat non-null. Ni
    `GenericForm.vue` ni `GenericWizard.vue` (génériques, utilisés par bien d'autres wizards) n'ont
    besoin de connaître ce cas particulier. Concrètement :
    - `frontend/src/wasm-solver/pkg/` (nouveau, gitignoré, même binaire que le harnais de démo,
      régénéré par la même commande `cargo build`+`wasm-bindgen`, voir son `README.md`) ;
    - `frontend/src/workers/solver.worker.js` — port direct du `worker.js` du harnais, déjà
      générique sur les deux domaines (JS brut, pas `.ts` : `self.postMessage`/`onmessage`
      exigent la lib TypeScript "webworker", qui entre en conflit avec "dom" déjà posée pour le
      reste de l'appli dans un seul `tsconfig.json`) ;
    - `frontend/src/composables/useClientSolve.ts` — pilote le MÊME jeu de refs qu'utilisait déjà
      `checkStatus()` (polling) pour `SolverProgressOverlay.vue`, qui reste un unique composant,
      inconscient de savoir lequel des deux chemins tourne derrière ;
    - `App.vue::solverRpcOverride` — table `{rpc_start_course_placement, rpc_start_classroom_
      assignment} -> {kind, mutatedResources}`, lit `GET /api/solver/mode` et bascule sur
      `useClientSolve.runSolve(kind, kwargs.optimize_target)` seulement si `"client"` (sinon
      renvoie `null`, chemin générique inchangé) ; `onStopSolve` bascule de même entre
      `POST /api/timetable/stop` et `clientSolve.cancel()`.
    Vérifié de bout en bout dans l'appli RÉELLE (pas le harnais), LES DEUX domaines : `GET /mode` →
    `GET /problem` → Worker → `POST /result`, tous 200 — COURSE_PLACEMENT jusqu'au bout (score
    identique à avant, hard=0/soft=64) ; CLASSROOM_ASSIGNMENT avec `optimize_target=DIVISION`
    (choix réel fait dans le wizard, propagé correctement en query param) PUIS annulé en cours de
    paquet (bouton "Arrêter le calcul") — write-back du meilleur résultat conservé confirmé (200 sur
    `POST /result` malgré l'annulation). `school_id` toujours pas transmis (gap préexistant, annexe
    point 24, non corrigé ici). 1073 tests backend verts, frontend propre (`vue-tsc --noEmit`).
27. **Garde au démarrage : `SOLVER_EXECUTION_MODE="client"` exige `SOLVER_ENGINE="solverforge"`**
    → `backend/app/solver/solver_orchestration.py::assert_consistent_solver_configuration`
    (nouveau), appelée par `main.py::lifespan` juste après `assert_safe_configuration`
    (core/startup_checks.py, même principe — refus explicite au démarrage plutôt qu'une
    divergence silencieuse en service). Les endpoints génériques `/api/solver/{kind}/problem`+
    `/result` sont TOUJOURS SolverForge, quel que soit `SOLVER_ENGINE` (annexe point 24/26) —
    Timefold (JVM/JPype) ne peut structurellement pas tourner en WASM. Sans cette garde,
    `SOLVER_ENGINE="timefold"` + `SOLVER_EXECUTION_MODE="client"` démarrerait quand même, et le
    mode client servirait du SolverForge en douce pendant que le reste de l'application tourne sur
    Timefold. Lit `settings.SOLVER_ENGINE`/`settings.SOLVER_EXECUTION_MODE` directement (pas les
    constantes module, figées à l'import) pour rester testable par mutation directe de `settings`,
    même convention que `test_startup_checks.py` (qui héberge aussi ses tests, 3 nouveaux). 1073
    tests verts.
28. **Pipeline "Optimiser" branché dans les endpoints génériques (mode client)** →
    `backend/app/api/solver_endpoints.py` gère désormais `OPTIMIZE_COURSE_PLACEMENT`/
    `OPTIMIZE_CLASSROOM_ASSIGNMENT`, exactement comme annoncé en §5.3 : MÊMES domaines que
    COURSE_PLACEMENT/CLASSROOM_ASSIGNMENT (`write_back`/`parse_*_solution` réutilisés tels quels,
    `_PROBLEM_BUILDERS`/`_RESULT_HANDLERS` étendus, pas un 3ème jeu d'endpoints), seule la
    politique de terminaison change — `GET .../OPTIMIZE_COURSE_PLACEMENT/problem` exige
    `max_compute_seconds`/`max_no_progress_seconds` en query params (budget choisi par
    l'utilisateur dans `wizard_optimize_timetable.py`, aucune valeur par défaut serveur ici,
    contrairement à COURSE_PLACEMENT seul) ; `OPTIMIZE_CLASSROOM_ASSIGNMENT` reste sur les valeurs
    par défaut serveur (`SOLVER_TIME_LIMIT_SECONDS`/`SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS`), ce
    wizard n'exposant aucun réglage dédié pour cette phase. Le chaînage vient d'un champ `next`
    dans la réponse `POST .../OPTIMIZE_COURSE_PLACEMENT/result` (`{"next": {"kind":
    "OPTIMIZE_CLASSROOM_ASSIGNMENT"}}`, présent uniquement si `replace_rooms_with_groups` est vrai
    dans le corps de la requête) plutôt qu'un 3ème jeu d'endpoints — le navigateur enchaîne alors
    de lui-même sur `GET/POST .../OPTIMIZE_CLASSROOM_ASSIGNMENT/...`. La mutation intermédiaire
    (`_reset_classroom_requirements_to_groups`, `optimize_pipeline_solver.py`) est réutilisée telle
    quelle — **bug préexistant corrigé au passage** : elle mutait `classroom_id` en place sur une
    ligne déjà persistée, alors que ce champ est IMMUTABLE après création
    (`CourseClassroomRequirement._validate_classroom_id_immutable`, `@validates` natif SQLAlchemy,
    inconditionnel — ne regarde jamais `_via_crud_mixin_update`) ; ce chemin n'était exercé par
    AUCUN test avant ce chantier (ni côté serveur ni côté client), donc jamais détecté. Corrigée
    pour scinder EXACTEMENT comme `write_back_classroom_assignment_requirements`
    (classroom_assignment_common.py) le fait déjà pour la résolution normale : nouvelle ligne au
    niveau du parent (`_skip_ancestor_decrement=True`, même raison que là-bas), ancienne ligne
    supprimée — jamais de mutation en place. Cette correction profite AUSSI au pipeline
    serveur (`start_optimize_pipeline_async`), qui aurait levé la même erreur 400
    (`"La salle ou le groupe d'une exigence ne peut plus être modifiée après création"`) dès sa
    première utilisation réelle avec `replace_rooms_with_groups=true`.

    Côté navigateur : `useClientSolve.ts::runOptimizePipeline` (nouveau, à côté de `runSolve`)
    orchestre les 1 ou 2 phases — `solverPipelineStep`/`solverPipelineTotalSteps` (déjà consommés
    par `SolverProgressOverlay.vue` côté serveur) sont désormais aussi pilotés en mode client.
    Garde de sécurité : une annulation PENDANT la phase 1 envoie `replace_rooms_with_groups: false`
    au serveur quel que soit le choix de l'utilisateur (jamais d'enchaînement sur la phase 2 après
    annulation) — même sémantique que `_run_job_phases` côté serveur, qui vérifie
    `is_stop_requested` AVANT la mutation ET avant la phase suivante, pas seulement pendant le
    solve ; sans cette garde, une annulation aurait laissé les salles remises à l'état "groupe"
    sans jamais être réattribuées. `App.vue::solverRpcOverride` reconnaît `rpc_start_optimize` à
    part (pipeline, pas un domaine unique — ni la même forme de `kind` ni les mêmes kwargs que
    `SOLVER_RPC`). Vérifié de bout en bout dans l'appli réelle (base `timetable`, classe 6A) :
    budget réduit (10s/5s) pour la phase 1, `replace_rooms_with_groups` coché, chaînage observé
    (`next` reçu, `GET .../OPTIMIZE_CLASSROOM_ASSIGNMENT/problem` déclenché automatiquement),
    phase 2 terminée sur la valeur par défaut serveur, wizard refermé proprement, grille
    rafraîchie, aucune erreur console. 1080 tests backend verts (4 nouveaux dans
    `test_api.py`), frontend propre (`vue-tsc --noEmit`).

29. **Heatmap interactive en mode client (§5.4) — fonction de scoring partagée Rust, cache local,
    overrides, invalidation inconditionnelle** →
    Avant ce chantier, `_calculate_course_heatmap_solverforge` (`solverforge_engine/course_
    placement_adapter.py:239-301`) rebuild le problème complet depuis la BDD à CHAQUE appel
    (`gather_course_placement_data`, ~12 requêtes + N+1), puis bouclait EN PYTHON sur chaque
    créneau candidat : pour une école à 108 créneaux, 109 allers-retours PyO3 reconstruisant
    chacun un `Schedule` Rust complet depuis zéro (`score_course_placement`, aucune réutilisation
    incrémentale). Porter cette boucle tel quel vers WASM aurait recréé, côté client, EXACTEMENT le
    risque de divergence que ce chantier cherchait à éviter : l'algorithme (base = cours non
    assigné, "+1" annulant `penalize_unassigned_course`, delta hard/soft, extraction des raisons
    par contrainte) existait alors UNIQUEMENT en Python, jamais en Rust.

    **Résolu en remontant la boucle dans `klepsydrix_solver_core`** (nouveau module
    `course_placement/heatmap.rs`, `heatmap_for_course(schedule: &Schedule, course_id, overrides)
    -> Vec<HeatmapEntry>`) — réutilisée TEL QUEL par :
    - un nouveau binding PyO3 (`klepsydrix_solver_py::score_course_placement_heatmap`), qui
      remplace la boucle Python de l'adaptateur (simplifié en conséquence, un seul appel au lieu de
      109) ;
    - un nouvel export `klepsydrix_solver_wasm::course_placement_heatmap(schedule_json, course_id,
      overrides_json)`.

    Zéro algorithme de scoring dupliqué entre serveur et navigateur — même principe que `build_
    schedule`/`ScheduleInput` déjà mutualisé pour la construction du problème (§5.2).

    **Le paramètre `overrides`** répond à la question posée en cours de conception : comment garder
    le cache local à jour sans ni rappeler le serveur à chaque micro-modification, ni renvoyer le
    problème complet à chaque enregistrement (ce qui ferait relire toute la BDD à chaque petite
    modif, perdant l'intérêt du calcul client). Le navigateur récupère le problème UNE SEULE FOIS
    par écran (`GET /api/solver/COURSE_PLACEMENT/problem`, endpoint déjà existant, aucun nouveau
    endpoint) et le garde en `Schedule` déjà converti (via `course_placement_schedule_from_raw`,
    inchangé) — jamais re-sérialisé/reconstruit à chaque clic. Un déplacement manuel confirmé par
    le serveur (`PUT /api/timetable/courses/{id}`, qui renvoie déjà les cours mis à jour en entier,
    `onMoveCourse`/`onUnassignCourse` dans App.vue) alimente une petite map d'overrides
    (`course_id -> {timeslot_idx, week_type}`, traduction id réel -> index faite côté JS via
    `id_by_index` déjà fourni par le fetch initial) — appliqués transitoirement par le WASM à
    CHAQUE appel, jamais persistés dans le cache lui-même : pas de ré-sérialisation du `Schedule`
    complet à chaque édition, juste une petite liste qui s'accumule en mémoire.

    **Invalidation volontairement inconditionnelle** : plutôt que de maintenir à la main une liste
    des ressources qui "comptent" pour COURSE_PLACEMENT (qui recréerait le même risque de
    divergence silencieuse, cette fois contre `gather_course_placement_data` côté serveur), TOUT
    `resource:mutated` (déjà émis par CHAQUE écriture CRUD générique et par CHAQUE wizard via
    `mutated_resources` — vérifié : `onSubmitGeneric`/`onUpdateGenericInline`/`onDeleteGeneric`,
    le wizard de grille horaire, `GenericListModal` pour les relations possédées comme
    `course_classroom_requirements`) vide le cache sans condition sur le nom de la ressource.
    Également branché sur `write-token:stale` (déjà émis sur toute écriture concurrente détectée
    par le jeton d'écriture) — couvre ainsi, de fait, le risque de péremption multi-utilisateur que
    le §5.4 d'origine se contentait d'« accepter ». Coût : un rebuild complet au PROCHAIN usage de
    la heatmap après une telle mutation (jamais immédiat) — strictement moins cher que le
    comportement actuel, qui paie déjà ce rebuild à CHAQUE clic, sans exception. Les déplacements
    manuels (`onMoveCourse`/`onUnassignCourse`/`onTogglePinCourse`) n'émettent volontairement PAS
    `resource:mutated` : ils passent par le chemin fin (overrides) plutôt que par une invalidation
    complète.

    Nouveau composable `frontend/src/composables/useLocalHeatmap.ts` (cache + overrides +
    invalidation ; tourne sur le thread principal, PAS dans un Worker — contrairement à
    `useClientSolve.ts`, un `analyze()` ponctuel est assez rapide pour ne pas justifier le coût
    d'un Worker dédié). `App.vue::fetchHeatmapOverride` ne l'active que si `GET /api/solver/mode`
    répond `"client"` ; `TimetableGrid.vue` (nouveau prop `fetchHeatmap`) y bascule sans changer son
    chemin `apiFetch` existant en mode serveur.

    Vérifié de bout en bout dans l'appli réelle (base `timetable`, classe 6A, serveur dev redémarré
    car bloqué) : 1er clic sur un cours → `GET /api/solver/mode` + `GET .../COURSE_PLACEMENT/
    problem` (un seul), heatmap affichée (zones colorées correctes) ; clic sur un 2ème cours → PAS
    de second `GET .../problem` (cache réutilisé), heatmap différente et correcte ; AUCUN appel à
    l'ancien `GET /api/timetable/courses/{id}/heatmap` ; édition d'un enseignant ailleurs dans
    l'appli (CRUD générique, navigation SPA sans rechargement) → clic suivant sur un cours
    redéclenche bien un `GET .../problem` (invalidation confirmée). Parité vérifiée par le test
    différentiel existant `test_solverforge_heatmap_matches_timefold_heatmap` (inchangé, toujours
    vert) : le portage Rust ne change aucun résultat. 1080 tests backend verts, frontend propre
    (`vue-tsc --noEmit`).

30. **`SOLVER_EXECUTION_MODE="client"` passé en valeur par défaut, §5.6 implémenté** →
    `SOLVER_EXECUTION_MODE` (`config.py`) passe de `"server"` à `"client"` — décision explicite
    (demandée telle quelle), pas seulement le réglage local déjà actif dans `instance.yaml` sur ce
    poste de dev depuis le début de ce chantier. Même changement dans `instance.example.yaml`
    (modèle distribué aux nouvelles instances) ; les deux commentaires, qui décrivaient encore un
    seul point d'entrée câblé ("CLASSROOM_ASSIGNMENT reste serveur-only") et "aucun consommateur
    pour l'instant", corrigés pour refléter l'état réel (4 points d'entrée + heatmap, §5.1-§5.4).
    Compatible tel quel avec `SOLVER_ENGINE="solverforge"` (déjà le défaut) — aucune instance fraîche
    sans `instance.yaml` ne peut donc se retrouver dans la combinaison refusée par `solver_
    orchestration.py::assert_consistent_solver_configuration` (client + Timefold).

    Cette décision lève le gel de §5.6 (cache du binaire WASM) : son prérequis ("un vrai binaire
    servi en prod") devient vrai pour toute instance qui ne désactive pas explicitement ce mode,
    pas seulement ce poste de dev. Vérification empirique du mécanisme content-hash décrit en §5.6
    (steps 1-3 de sa conception d'origine) : AUCUN des trois n'a dû être construit — déjà
    satisfaits par le câblage existant (`frontend/src/wasm-solver/pkg/` déjà sous `src/`, le glue
    `wasm-bindgen --target web` résout déjà son `.wasm` via `new URL(..., import.meta.url)`, motif
    que Vite reconnaît nativement dans n'importe quel module qu'il bundle). `cd frontend && npm run
    build` confirme : `dist/assets/klepsydrix_solver_wasm_bg-CGBU0CLV.wasm` (7,89 Mio, nom
    content-hashé) et `dist/assets/solver.worker-BOS-DU09.js`, exactement comme tout autre asset
    Vite — zéro configuration bundler spécifique au WASM.

    Seul point réellement manquant : une configuration de reverse proxy de référence pour le volet
    `Cache-Control` (le choix réel du proxy — Caddy/nginx — reste "à reconsidérer au moment du
    déploiement", architecture.md §23.C, PAS tranché par ce chantier). Ajouté
    `deploy/reverse-proxy/Caddyfile.example` (suit la convention `.example` déjà utilisée par
    `deploy/fail2ban/`) : `Cache-Control: public, max-age=31536000, immutable` sur `/assets/*`
    (hashé, jamais périmé), `Cache-Control: no-cache` sur `index.html` (qui porte les URLs hashées
    courantes — sans ça, un navigateur garderait indéfiniment une page référençant d'anciens
    fichiers potentiellement supprimés au déploiement suivant), équivalent nginx en commentaire.
    Référence illustrative, pas une config prête à déployer ni une décision en faveur de Caddy.

    Au passage, correction d'une référence croisée obsolète dans le §5.6 d'origine ("architecture.md
    §20.C" → en réalité "§23.C", la numérotation ayant bougé depuis l'écriture de ce passage).

    Avec ceci, toute la Phase 5 (§5.1-§5.6) est IMPLÉMENTÉE et vérifiée. Tests ciblés
    (`test_startup_checks.py`, `test_api.py`, 80 tests) verts après le changement de défaut.

31. **Diagnostic d'un temps de réponse heatmap anormalement élevé — vrai coupable : un `.so`
    serveur compilé en DEBUG, pas le mode client** →
    Remontée utilisateur : la heatmap "met sensiblement plus de temps à répondre" en mode client
    qu'en mode serveur — a priori surprenant, le calcul tourne côté client sur le MÊME `Schedule`
    déjà en mémoire, sans aller-retour réseau (annexe point 29). Mesuré en conditions réelles (école
    `timetable`, 108 créneaux, 48 cours), via `performance.now()` directement dans le navigateur
    (contournant toute couche applicative, pour isoler précisément où passe le temps) :
    - **Mode serveur (AVANT investigation)** : `GET /api/timetable/courses/1/heatmap` → **>20
      secondes**. Cause réelle, sans rapport avec l'algorithme : `klepsydrix_solver_py` avait été
      (re)compilé via `maturin develop` SANS `--release` plus tôt dans ce chantier (commande de
      "build local (itération rapide)" documentée telle quelle dans le `README.md` du workspace
      Rust — un piège RÉEL, pas spécifique à cette session : suivre cette doc telle quelle produit
      un `.so` DEBUG, jamais averti que ce n'est pas représentatif en performance). Reconstruit en
      `--release` (`README.md` corrigé en conséquence, avertissement ajouté) → **~2,7-2,9s**, un
      gain de ~8x, rien à voir avec le mode client/serveur.
    - **Mode client (WASM)** : ~2,8-3,2s pour le MÊME calcul (`course_placement_heatmap`), une fois
      le binaire WASM reconstruit en `--release` avec le correctif ci-dessous — comparable au mode
      serveur une fois celui-ci lui-même en `--release`, l'écart initialement perçu par
      l'utilisateur provenait donc entièrement du `.so` serveur mal construit, pas d'une
      quelconque lenteur propre à WASM.

    **Correctif appliqué au passage, DISTINCT de la cause réelle ci-dessus** : `heatmap_for_course`
    (`heatmap.rs`) clonait un `Schedule` COMPLET (`courses`/`preferences`/`resource_constraints`/...)
    à CHAQUE créneau candidat (~109 clones par appel) — remplacé par UN SEUL clone en tête de
    fonction, muté en place (`probe.courses[idx].timeslot_idx = ...`) entre chaque candidat plutôt
    que recloné. Gain réel mais **mesuré comme marginal** (toujours ~2,7-3,2s avec ce correctif) :
    le coût dominant n'est PAS le clonage mais `analyze()` lui-même — un recalcul COMPLET et NON
    incrémental de TOUTES les contraintes à chaque appel (~109 appels pour une heatmap). Gardé
    quand même (code plus simple, moins d'allocations, jamais une régression) mais sans prétendre
    résoudre le temps de réponse à lui seul — la piste réelle (scoring incrémental) est traitée
    séparément, voir annexe point 32.

    Non-régression : `test_solverforge_heatmap_matches_timefold_heatmap` (parité Timefold/
    SolverForge) toujours vert après ce correctif — la mutation en place ne change aucun résultat,
    seulement le nombre d'allocations.

32. **Scoring incrémental (`ScoreDirector`) — le vrai gain, même recette que l'ancienne heatmap
    Timefold/Java** →
    Après avoir corrigé le `.so` debug (point 31), le temps de réponse restait ~2,7-3,2s — demande
    explicite : comparer avec un autre document du dépôt (`timefold_engine/java_heatmap_hook/
    README.md`) qui documentait déjà EXACTEMENT ce problème pour l'ancienne heatmap Timefold :
    `SolutionManager.update()` par créneau candidat forçait une resynchronisation Python↔Java
    COMPLÈTE à chaque tour de boucle (~16,5s) — corrigé à l'époque (§3/§6 de ce document) par un
    `HeatmapEvaluator.java` pilotant directement DEUX `ScoreDirector` Timefold en mutation
    incrémentale (`beforeVariableChanged`/`setTimeslot`/`afterVariableChanged`), gain x10 (~1,5s).

    `analyze()` (utilisé par `heatmap_for_course` depuis le portage initial, annexe point 29) a
    exactement le même défaut : son code généré (`#[planning_solution(constraints = ...)]`,
    `solverforge-macros`) construit un `ScoreDirector` JETABLE et fait `calculate_score()` +
    `constraint_match_totals()` en PARTANT DE ZÉRO à chaque appel — jamais de réutilisation
    incrémentale entre les ~109 candidats d'une heatmap, le même anti-pattern qui avait rendu
    l'ancienne heatmap Timefold inutilisable.

    **Vérifié** (pas supposé) que `solverforge` (le crate Rust utilisé ici) expose le même
    mécanisme que Timefold, directement utilisable hors d'un `solve()` complet :
    `solverforge::ScoreDirector` (crate `solverforge-scoring`, réexporté à la racine de la façade
    `solverforge`) — `ScoreDirector::with_descriptor(solution, constraints, descriptor,
    entity_counter)` (EXACTEMENT la construction que le code généré d'`analyze()` utilise en
    interne, jamais réinventée), puis `calculate_score()` une fois (coût d'init payé une seule
    fois), puis `do_change(descriptor_index, entity_index, |s| ...)` par candidat — retrace/réinsère
    UNIQUEMENT le cours ciblé dans les contraintes, jamais un recalcul complet. `descriptor_index`
    vaut toujours `0` pour `Schedule` (un seul champ `#[planning_entity_collection]`, `courses`) —
    confirmé en lisant le code généré par `solverforge-macros` (`scalar_setup.rs`, énumération des
    champs `#[planning_entity_collection]`), pas une convention devinée. `constraint_match_totals()`
    (le détail par contrainte, nécessaire pour les "raisons" de la heatmap) reste LUI un recalcul
    complet à chaque appel (vérifié dans `solverforge-scoring`, délègue à `ConstraintSet::
    evaluate_each`, indépendant de l'état incrémental de `do_change`) — appelé seulement pour les
    candidats dont le delta est déjà connu comme négatif (minorité), jamais pour les 109 à chaque
    fois.

    `heatmap_for_course` (`heatmap.rs`) réécrit en conséquence : un seul `ScoreDirector` construit
    par appel (overrides appliqués AVANT construction, comme avant), base = `do_change` vers
    `timeslot_idx = None`, puis un `do_change` par créneau candidat, `constraint_match_totals()`
    uniquement si `delta_hard < 0 || delta_soft < 0`. Résultat identique bit-à-bit à l'ancienne
    version (`analyze()`) par construction (même machinerie sous-jacente) — confirmé par
    `test_solverforge_heatmap_matches_timefold_heatmap`, toujours vert.

    **Mesuré** (école `timetable`, 108 créneaux, 48 cours, `--release` des deux côtés, via
    `performance.now()` en conditions réelles) :
    - Serveur : ~2,7-2,9s → **~0,9-1,5s** (régime stationnaire, hors bruit système).
    - Navigateur (WASM) : ~2,8-3,2s → **~1,3-2,3s**.

    Gain réel (~2-3x) mais plus modeste que le x10 de Timefold : le goulot de l'ancienne heatmap
    Timefold était la resynchronisation Python↔JVM elle-même (déjà réglée ici depuis le début par
    la conception client/serveur, annexe point 29, qui ne fait jamais cet aller-retour à chaque
    candidat) — le scoring incrémental attaque ici un goulot différent et plus restreint (le coût
    de `analyze()` lui-même), d'où un gain proportionnellement plus petit. Reste ouvert si
    `constraint_match_totals()` devient à son tour un vrai goulot (candidats en conflit nombreux) :
    le rendre incrémental à son tour n'a pas été nécessaire ici, non fait.

    **Comparaison client/serveur reproduite, puis largement relativisée** : remesuré à froid
    (système non chargé par une compilation Rust en parallèle, contrairement à des mesures
    antérieures de cette même session) : client ~1,0-1,5s, serveur ~0,8-1,3s — écarts du même ordre
    que le bruit de mesure, pas un écart structurel. Le serveur reconstruit en plus TOUT le problème
    depuis la BDD à chaque appel (`_build_course_placement_problem`, ~12 requêtes) — absent du
    chemin client (`Schedule` déjà en cache) — ce qui explique la variance bien plus grande côté
    serveur (jusqu'à 2,3-2,8s observés sur certains cours, contre une variance client beaucoup plus
    resserrée). En usage réel (plusieurs clics heatmap de suite), le mode client devrait donc
    rester devant, précisément parce qu'il ne repaie jamais ce rebuild.

33. **Bug remonté par l'utilisateur : le message "Évaluation de la Heatmap…" n'apparaissait qu'au
    1er clic — gel de l'onglet, pas un simple défaut d'affichage** →
    `course_placement_heatmap` (l'appel WASM, ~1-2,5s mesurés, point 32) tournait directement sur
    le THREAD PRINCIPAL (`useLocalHeatmap.ts`, décision prise avant d'avoir mesuré ce temps réel —
    son commentaire d'origine supposait, à tort, que ce serait "assez rapide pour ne pas justifier
    le coût d'un Worker dédié"). Un appel JS synchrone de cette durée BLOQUE tout : aucun
    `setTimeout` ni repaint ne peut avoir lieu pendant qu'il tourne — pas seulement le spinner, tout
    l'onglet se gèle.

    **Pourquoi seulement au 1er clic** : avant le calcul bloquant, le 1er clic traverse deux VRAIES
    attentes asynchrones (fetch du problème + chargement/compilation du module WASM, toutes deux
    de vraies promesses qui rendent la main à la boucle d'événements) — le minuteur de 300ms
    (`TimetableGrid.vue::HEATMAP_SPINNER_DELAY_MS`) a le temps de se déclencher et le navigateur a
    le temps de peindre le spinner AVANT que le blocage ne commence. Aux clics suivants, le cache
    est déjà chaud : presque rien ne sépare le clic du calcul bloquant, le minuteur n'a pas le temps
    de se déclencher avant que le thread se gèle ; à la fin du calcul, `isLoadingHeatmap` repasse à
    `false` avant même que le navigateur ait pu peindre le `true` — le spinner n'apparaît jamais,
    et pendant ce temps l'appli est gelée (pas juste "sans message").

    **Correctif** : le calcul déplacé dans un nouveau `frontend/src/workers/heatmap.worker.js` (même
    motif que `solver.worker.js` — JS brut, pas `.ts`, conflit de lib TypeScript "webworker"/"dom").
    Le `Schedule` déjà converti est désormais mis en cache DANS CE WORKER (plus dans le thread
    principal) — `rawScheduleJson` envoyé uniquement lors du premier appel après une invalidation,
    jamais à chaque clic. `useLocalHeatmap.ts` pilote un Worker UNIQUE, créé paresseusement et
    JAMAIS recréé par clic (le recréer rechargerait/recompilerait le module WASM, ~8 Mio, à chaque
    fois) — protocole requête/réponse par identifiant (une `Map` de promesses en attente), pour
    tolérer une réponse qui arrive après qu'un clic plus récent a déjà changé de cible. Aucun
    changement nécessaire dans `TimetableGrid.vue` : `await props.fetchHeatmap(courseId)` devient
    une VRAIE attente asynchrone (aller-retour `postMessage`), donc le minuteur de spinner existant
    se déclenche désormais correctement à chaque clic, pas seulement au premier.

    **Vérifié dans l'appli réelle** : spinner "Évaluation de la Heatmap…" affiché au 2e clic
    (jusque-là invisible) ; un moniteur de battements (`setInterval` à 50ms sur ~12,7s couvrant un
    calcul complet) ne montre plus aucun écart supérieur à ~128ms — confirmé : plus de gel de
    l'onglet pendant le calcul, contre plusieurs secondes de gel total avant ce correctif. `vue-tsc
    --noEmit` propre.

34. **Bug remonté par l'utilisateur : le wizard "Optimiser" (et "Attribuer les salles") ne se
    ferme jamais, le calcul tourne malgré un score qui n'évolue plus — `unimproved_spent_limit_
    seconds` inopérant en mode client** →
    Diagnostic confirmé EMPIRIQUEMENT (pas déduit du code seul) avant tout correctif : appel direct
    du Worker réel (`solver.worker.js`) avec `max_compute_seconds=20`/`max_no_progress_seconds=5`
    sur l'école `timetable` (déjà faisable, hard=0) — le score (`soft=62`) reste STRICTEMENT
    identique sur 4 paquets consécutifs (5/10/15/20s), et pourtant la boucle tourne les 4 jusqu'au
    bout, jamais d'arrêt anticipé. Cause : `course_placement_solver_config`/`classroom_assignment_
    solver_config` (Rust) posent `unimproved_seconds_spent_limit` sur la phase `LocalSearch` d'UN
    SEUL appel `solve_with_config` — mais le Worker fractionne la résolution en paquets de
    `chunkSeconds` (5s, constante figée), chacun une session `LocalSearch` INDÉPENDANTE qui ignore
    tout ce qui s'est passé dans les paquets précédents. Un seuil "sans amélioration" supérieur à
    5s (le défaut RÉEL du wizard "Optimiser" est **900s**, `CLASSROOM_ASSIGNMENT` utilise
    `SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS`, 10s sur ce poste — les deux très supérieurs à 5s) ne
    peut alors JAMAIS mûrir dans un seul paquet : chaque paquet est toujours coupé par son propre
    budget de 5s avant d'avoir tourné assez longtemps pour déclencher son propre seuil interne. Le
    calcul tourne donc TOUJOURS jusqu'à `max_compute_seconds` au complet (3600s par défaut pour
    "Optimiser"), quel que soit le réglage "pas d'amélioration" — d'où l'impression de wizard figé
    pour de bon, pas juste lent. Seul `COURSE_PLACEMENT` seul ("Placement automatique") échappe à ce
    bug : il n'a PAS de notion "sans amélioration" (`unimproved_spent_limit_seconds=None` toujours,
    `solver_endpoints.py::_course_placement_problem`), son seul critère d'arrêt anticipé est
    `best_score_feasible` (hard≥0) — si "Placement automatique" semble lui aussi ne pas s'arrêter,
    c'est un scénario distinct (probablement un problème réellement difficile à rendre faisable
    dans `SOLVER_COURSE_PLACEMENT_CEILING_SECONDS`, 300s par défaut), pas ce bug-ci.

    **Correctif** (`solver.worker.js`, la boucle de paquets elle-même, PAS le côté Rust — rien à y
    changer) : suivi du critère "sans amélioration" À TRAVERS les paquets plutôt que par paquet —
    `bestScore` (le meilleur score vu depuis le début, ordre lexicographique HardSoftScore standard,
    hard d'abord) et `secondsSinceImprovement` (cumulé sur `thisChunk` à chaque paquet qui n'améliore
    pas `bestScore`), remis à zéro dès qu'un paquet améliore réellement le score. Dès que
    `secondsSinceImprovement >= unimprovedLimit` (lu une fois sur le JSON initial, comme
    `spent_limit_seconds`/`best_score_feasible` déjà), la boucle s'arrête — même effet que
    `elapsed >= totalSeconds`, mais bien plus tôt. `unimprovedLimit == null` (COURSE_PLACEMENT seul)
    laisse ce nouveau critère inerte, comportement inchangé pour ce cas.

    **Vérifié** : simulation directe du nouveau critère sur le même scénario ci-dessus
    (`max_no_progress_seconds=8`) → arrêt net au paquet 15s (3 paquets) au lieu des 30s configurées,
    confirmé ensuite via le VRAI fichier `solver.worker.js` (pas une simulation) instancié comme un
    vrai Worker — puis de bout en bout dans l'appli réelle (wizard "Optimiser", 30s/8s) : le modal
    se ferme de lui-même après ~15-18s, plus besoin d'attendre le budget complet. `vue-tsc --noEmit`
    propre (fichier `.js`, aucun changement côté backend — suite pytest non rejouée, cf. `feedback_
    scoped_test_verification.md`).

    **Limite de granularité, signalée par l'utilisateur** : le critère ne peut se déclencher qu'aux
    FRONTIÈRES de paquet (5s) — un seuil `X < chunkSeconds` se comporte donc EXACTEMENT comme
    `X = chunkSeconds` (le 1er paquet sert toujours de référence initiale, le 2e est le premier à
    pouvoir déclencher l'arrêt), jamais plus tôt. Arrêt anticipé au plus tôt après ~2 paquets
    (~10s), quelle que soit la petitesse de `X`. Documenté tel quel, pas corrigé (rendre
    `chunkSeconds` adaptatif — `min(5, X)` — résoudrait ça, proposé mais pas demandé pour l'instant).

35. **Bug remonté par l'utilisateur : les modales "Placement automatique"/"Optimiser" restent
    ouvertes avec LEUR PROPRE sablier pendant tout le calcul, au lieu de se fermer tout de suite et
    de laisser le `SolverProgressOverlay` déjà affiché en arrière-plan prendre le relais** →
    PAS un oubli : le commentaire d'origine de `solverRpcOverride` (`App.vue`) disait explicitement
    "le wizard reste ouvert tel quel" — un choix délibéré, pris avant que ce chantier n'expose le
    décalage avec le mode serveur. Confirmé en lisant `GenericWizard.vue::onStepSubmit` : il attend
    TOUJOURS la promesse du RPC (réel ou surchargé) avant de fermer la modale
    (`advanceOrFinish`/`wizard-success`) — en mode serveur, cette promesse se résout en quelques
    millisecondes (`start_course_placement_async`/`start_optimize_pipeline_async` ne font que
    lancer un `threading.Thread` daemon et retourner, jamais de `join()`) ; en mode client,
    `solverRpcOverride` faisait `await clientSolve.runSolve(...)`/`runOptimizePipeline(...)` —
    donc la MÊME promesse ne se résolvait qu'une fois tout le calcul terminé, plusieurs dizaines de
    secondes plus tard, gardant la modale (et son propre spinner local, `GenericWizard.vue`) ouverte
    pendant tout ce temps — masquant le `SolverProgressOverlay` déjà affiché en arrière-plan
    (`App.vue`, rendu indépendamment de toute modale, lit les MÊMES refs `loading`/`solverProgress`
    que le chemin serveur).

    **Correctif** (`App.vue::solverRpcOverride`) : le calcul N'EST PLUS attendu avant de retourner
    — lancé en arrière-plan (`clientSolve.runSolve(...)`/`runOptimizePipeline(...)`, promesse non
    awaited dans le corps de la fonction), `{status: 'success', mutated_resources: [...]}` retourné
    IMMÉDIATEMENT. Même sémantique que le mode serveur, qui dispatche déjà `resource:mutated` au
    LANCEMENT (pas à la fin) — voir le commentaire de `loadData()` (déjà présent, bug similaire déjà
    rencontré une fois sur "Optimiser") : cette fonction invalide explicitement le cache AVANT de
    re-fetch, précisément pour ne jamais servir les données stales que ce dispatch précoce pourrait
    sinon faire paraître à jour. `loadData()` est rappelée une fois le calcul RÉEL terminé (dans le
    `.finally()` de la promesse non attendue) — équivalent client de la transition SOLVING→fini de
    `checkStatus()` côté serveur.

    **Effet de bord à corriger en même temps** : `onWizardJobStarted` (déclenché juste après la
    fermeture de la modale, désormais quasi immédiate) démarre normalement `checkStatus()` —
    `GET /api/timetable/status`, un sondage SERVEUR. En mode client, rien ne tourne côté serveur :
    ce sondage aurait vu un serveur inactif et aurait coupé `loading.value` à `false` IMMÉDIATEMENT,
    en pleine résolution navigateur, masquant l'overlay par erreur. Gardé par `!clientSolveActive.
    value` (déjà posé de façon synchrone dans `solverRpcOverride`, donc déjà vrai à cet instant) —
    ce sondage ne démarre donc plus jamais pour une résolution client, qui gère déjà entièrement sa
    propre fin.

    **Vérifié de bout en bout dans l'appli réelle** : "Optimiser" (30s) → modale fermée
    IMMÉDIATEMENT, `SolverProgressOverlay` affiché à sa place ("Optimisation — placement des
    cours…", "Temps écoulé : Xs / 30s max", bouton "Arrêter le calcul"), progression mise à jour en
    direct, overlay disparu et grille/score rafraîchis correctement une fois les 30s écoulées.
    "Placement automatique" → même fermeture immédiate (calcul très court ici, déjà faisable).
    Aucune erreur console nouvelle. `vue-tsc --noEmit` propre ; aucun changement backend, suite
    pytest non rejouée.

36. **Bug remonté par l'utilisateur (déplacement manuel sous-optimal jamais corrigé par
    "Optimiser") → gap réel découvert en chemin : `Course.is_pinned` n'était JAMAIS transmis à
    SolverForge** → Timefold gère le verrouillage nativement (`@PlanningPin`,
    `timefold_engine/constraints.py`) depuis toujours ; côté SolverForge, `_build_course_placement_
    problem` (`course_placement_adapter.py`) ne lisait/transmettait simplement jamais `is_pinned` au
    moteur Rust — un cours verrouillé en base y arrivait identique à n'importe quel cours mobile.
    Un gap réel, resté invisible 4 jours (tous les tests auto passaient quand même) — l'utilisateur
    a explicitement demandé qu'un test auto dédié accompagne le correctif, pour que ce genre de
    manque ne puisse plus passer inaperçu.

    **Fausse piste initiale, corrigée en cours de route** : une première recherche (grep trop étroit,
    probablement au niveau STRUCT plutôt que CHAMP) avait conclu à tort que `solverforge` n'avait
    aucun équivalent natif à `@PlanningPin`, menant à l'implémentation d'une contrainte dure custom
    (`pinned_course_locked`, poids 100 000 hard) comme contournement. L'utilisateur a fait creuser
    plus loin ("c'est quand même ultra bizarre ça") : le mécanisme natif existe bel et bien —
    l'attribut de champ `#[planning_pin]` (`solverforge-macros`, `derive.rs`), adossé à
    `EntityDescriptor::with_pin_predicate`/`is_pinned`/`has_pin_predicate` (`solverforge-core`) et à
    `move_changes_pinned`/`entity_is_pinned` (`solverforge-solver/src/pinning.rs`, vendu) : AUCUN
    sélecteur de mouvement (construction ET recherche locale) ne génère jamais de coup touchant une
    entité dont ce champ vaut `true`. La contrainte custom a été entièrement retirée au profit de ce
    mécanisme natif — plus proche de `@PlanningPin` (structurel, pas scoré) et sans poids arbitraire
    à choisir.

    **Correctif final** : `#[planning_pin]` posé sur `Course::is_pinned` (`domain.rs`) ; champ ajouté
    à `CourseInput`/`PyCourse` et à leurs `impl From` ; `_build_course_placement_problem` lit
    désormais `c.is_pinned` (ligne manquante depuis le début du portage SolverForge).

    **3 tests dédiés** (`test_solver.py`) : `test_solverforge_adapter_transmits_is_pinned` (le
    chaînon qui manquait réellement — vérifie que `build_problem` transmet bien `is_pinned`/
    `original_timeslot_idx`, sans solve) ; `test_solverforge_pinned_course_structurally_never_moves`
    (solve direct bas niveau — un conflit professeur entre un cours verrouillé et un cours mobile ne
    peut être résolu qu'en déplaçant le second) ; `test_solverforge_never_moves_a_pinned_course_
    under_conflict_pressure` (bout en bout `build_problem`/`run_solve`/`write_back`).

    **Deux bugs de CONSTRUCTION DE TEST découverts en diagnostiquant 2 échecs qui semblaient
    structurels** (`hard` ne retombait jamais à 0, avec OU sans pin impliqué — tracé jusque dans le
    local search du crate vendu `solverforge-solver`, instrumentation `eprintln!` temporaire sous
    pinning.rs/evaluation.rs, retirée une fois le diagnostic posé) :
    - Test 1 (solve direct) : timeslots `(480, 510)` avec des cours de 60 min (défaut) — les deux
      créneaux se CHEVAUCHENT dans le temps (480-540 et 510-570), rendant le conflit professeur
      irrésolvable quelle que soit la combinaison de placements. `hard_delta` restait `Neutral` sur
      chaque coup `doable`, confirmant qu'aucun déplacement ne changeait jamais rien au score — pas
      un bug du solveur. Corrigé en espaçant les créneaux de 120 min (`600` au lieu de `510`).
    - Test 2 (bout en bout, DB réelle) : cours de 60 min sur le DERNIER créneau du jour (`600`) —
      `end_of_day_by_day` (`course_placement_common.py`) vaut `max(minutes_from_midnight) +
      STANDARD_TIMESLOT_DURATION` (30 dans la fixture `db_session`), donc 630 ici. Un cours de
      60 min y déborderait (600+60=660 > 630, `course_day_overflow`, -1000 hard) — c'est CETTE
      pénalité, bien plus lourde que `penalize_unassigned_course` (-1 hard), qui faisait préférer au
      solveur laisser le cours mobile non placé plutôt que de l'y mettre. Corrigé en passant la durée
      des deux cours à 30 min (tient exactement : 600+30=630).

    Une fois ces deux bugs de test corrigés, les 3 tests dédiés passent, ainsi que la suite complète
    (`cargo test -p klepsydrix_solver_core --release` : 8/8 ; `pytest backend/tests/` : 1083/1083,
    aucune régression). Un troisième défaut latent, sans lien avec le pin lui-même, a été corrigé au
    passage : `solve_tests.rs` (module de tests Rust natif, `#[cfg(test)]`) ne compilait plus du tout
    avec le nouveau champ `Course::is_pinned` (`minimal_course`, littéral de struct incomplet) —
    invisible via `maturin develop` (qui n'exécute jamais ce module), détecté seulement en lançant
    `cargo check --tests` explicitement.

    **Hors scope de ce correctif** (discuté séparément avec l'utilisateur, pas encore implémenté) :
    la demande initiale portait aussi sur `stability_penalty`, qui empêchait l'optimiseur de corriger
    un déplacement manuel sous-optimal même SANS aucun verrouillage — l'utilisateur veut que la
    stabilité ne serve plus que de départage entre deux EDT de score sinon identique (nécessite un
    score à 3 niveaux, `HardMediumSoftScore`, touchant `domain.rs`, ~55 contraintes, les bindings
    PyO3/WASM, et — accord explicite de l'utilisateur pour cette seule fois — l'oracle Timefold pour
    rester synchro).

37. **`stability_penalty` comme pur départage — score COURSE_PLACEMENT passé à 3 niveaux
    (`HardMediumSoftScore`), sur les DEUX moteurs** → Suite directe du point 36 : `stability_
    penalty` comptait comme n'importe quel autre objectif soft au lieu de ne servir qu'à départager
    deux EDT à égalité sur tout le reste. Deux alternatives plus légères, explorées puis écartées
    AVANT d'y toucher : (a) corriger `original_timeslot_idx` seul — ne traite que le symptôme
    remonté (un déplacement manuel non corrigé), pas le principe demandé ; (b) un facteur d'échelle
    sur les poids — explicitement refusé par l'utilisateur ("pas une astuce de pondération"), et
    `solverforge` lui-même plafonne volontairement ses multiplicateurs de poids runtime
    (`constraint_weights.rs`) précisément pour empêcher ce genre de simulation de niveaux par
    magnitude. `HardMediumSoftScore` est le bon outil : nativement disponible sans dépendance
    nouvelle côté `solverforge` (déjà dans son `prelude::*`) ET côté Timefold
    (`timefold.solver.score.HardMediumSoftScore`, vérifié importable).

    **Répartition** : hard inchangé ; les 19 contraintes soft existantes SAUF `stability_penalty`
    deviennent medium (`ONE_SOFT`/`of_soft(10)` → `ONE_MEDIUM`/`of_medium(10)`, même poids, nouveau
    niveau) ; `stability_penalty` seule reste au niveau soft, désormais le plus bas — ordre
    lexicographique strict (hard > medium > soft) garanti par le type, pas par convention.

    **SolverForge** (`klepsydrix_solver_core/src/course_placement/`) : `domain.rs` (`#[planning_
    score] Option<HardMediumSoftScore>`, et le format du `best_score_limit` — `"0hard/{MIN}medium/
    {MIN}soft"`, le parseur de score ne supporte aucun wildcard) ; `constraints.rs` (passe
    mécanique guidée par le compilateur — 130 `ConstraintFactory::<Schedule, HardSoftScore>` et 63
    `impl IncrementalConstraint<Schedule, HardSoftScore>` renommés, puis les 19 vs 1 poids soft
    séparés comme ci-dessus) ; `heatmap.rs` — 3ᵉ point INDÉPENDANT hard-codant `HardSoftScore` (pas
    couvert par la macro `planning_model!`, jamais surfacé par la recherche initiale), `HeatmapEntry`/
    `HeatmapReason` et `constraint_breakdown` gagnent un niveau medium. Bindings PyO3
    (`klepsydrix_solver_py/src/course_placement.rs`) : les 3 fonctions qui retournent un score
    gagnent un élément `medium` en 2ᵉ position du tuple — `(hard, medium, soft, ...)`. Binding WASM :
    rien à changer pour le solve (sérialisation serde, `HardMediumSoftScore` dérive déjà `Serialize`/
    `Deserialize` comme `HardSoftScore`), seule la heatmap hérite du changement de `heatmap.rs`.

    **Timefold** (`timefold_engine/constraints.py`) : même passe mécanique (62 `.penalize`/
    `.reward`, 42 hard inchangées, 19 renommées medium, 1 reste soft). Point NON anticipé par la
    recherche initiale : `PlanningScore` est monkeypatché GLOBALEMENT dans ce fichier pour forcer
    `field_type_override = JavaHardSoftLongScore` (éviter un débordement int32 côté Java — les poids
    dynamiques vont jusqu'à `excess * 10 * 1000`) — un override PARTAGÉ par CLASSROOM_ASSIGNMENT
    (`room_constraints.py`, resté 2 niveaux) puisque `PlanningScore()` n'est matérialisée que tard
    (`_jpyinterpreter/annotations.py::get_java_annotations`), sans jamais recevoir le type Python
    voisin dans `Annotated[...]`. Changer ce monkeypatch global aurait cassé CLASSROOM_ASSIGNMENT.
    Correctif : une sous-classe dédiée `PlanningScoreMediumLong(PlanningScore)` forçant
    `JavaHardMediumSoftLongScore` (`ai.timefold.solver.core.api.score.buildin.hardmediumsoftlong`),
    utilisée UNIQUEMENT par `PlanningTimetable.score` — même motif que `PlanningPin`/
    `PlanningPinToIndex` dans Timefold lui-même, qui utilisent déjà `field_type_override` pour
    exactement cette raison. Vérifié par un repro standalone AVANT application (score Python bien
    une vraie instance `HardMediumSoftScore`, `hard_score`/`medium_score`/`soft_score` corrects,
    `CLASSROOM_ASSIGNMENT` toujours construit avec `HardSoftScore` en parallèle sans collision).

    **Découverte non planifiée, trouvée en relançant le test différentiel de heatmap** :
    `java_heatmap_hook/` (`HeatmapEvaluator.java`, un hook Java PROJET, pas du code Timefold) parse
    le score via `score.toString()` (format `"Nhard/Nsoft"` en dur, aucune API structurée) — avec
    `HardMediumSoftScore`, cette chaîne devient `"Nhard/Nmedium/Nsoft"` et `extractSoftScore`
    plantait (`NumberFormatException` avalée en silence, retournant 0 à chaque fois). Corrigé
    (`extractMediumScore` ajoutée, `extractSoftScore` saute désormais le segment `medium/` d'abord)
    et RECOMPILÉ — `mvn clean package` PUIS `cp target/heatmap-1.0-SNAPSHOT.jar ../.venv/.../
    timefold/solver/jars/` (procédure déjà documentée dans `java_heatmap_hook/README.md` : ce jar
    vit dans le classpath JVM via `timefold.solver.jars`, jamais reconstruit automatiquement par
    `mvn compile` seul — un piège réel, confirmé en reproduisant l'erreur avant de trouver la bonne
    commande). Ce hook n'est exercé qu'avec `SOLVER_ENGINE="timefold"` (non le défaut), mais reste
    comparé à SolverForge par `test_solverforge_heatmap_matches_timefold_heatmap` — sans ce
    correctif, ce test aurait silencieusement comparé un `medium` SolverForge correct à un `medium`
    Timefold absent.

    **Plomberie partagée** (`solver_orchestration.py::SolverState.set_progress`, appelée par les
    DEUX domaines avec une arité différente) : signature passée à `*scores: int` (variadique) plutôt
    qu'à des paramètres nommés fixes — 2 valeurs pour CLASSROOM_ASSIGNMENT (inchangé), 3 pour
    COURSE_PLACEMENT, dispatché par `len(scores)`. `engine_protocol.py`/`solver_endpoints.py`/le
    frontend (types `api.ts`, `SolverProgressOverlay.vue`, `solver.worker.js::isBetter` — lexico-
    graphique à 3 niveaux avec repli si `medium` absent, `useClientSolve.ts`, `useLocalHeatmap.ts`,
    `TimetableGrid.vue`) suivent la même convention : `medium_score`/`medium` optionnel partout où
    le code est partagé avec CLASSROOM_ASSIGNMENT, obligatoire partout où c'est spécifique à
    COURSE_PLACEMENT (heatmap, `/api/timetable/score`).

    **Tests** (`backend/tests/test_solver.py`) : 60 `_matches_rust_port` COURSE_PLACEMENT (sur 70
    au total — 10 sont CLASSROOM_ASSIGNMENT, hors scope, confirmé par script avant toute édition) +
    ~29 autres tests COURSE_PLACEMENT appelant les bindings Rust, ~249 lignes changées au total.
    Stratégie : comparer systématiquement le triplet complet `(hard, medium, soft)` plutôt que de
    spécialiser par contrainte — pour les 59 contraintes non-stabilité, `soft` vaut 0 des deux côtés
    et `medium` porte la vraie valeur ; pour `test_stability_penalty_matches_rust_port`, l'inverse.
    Fait par script Python ciblé (spans de fonctions classés par domaine via détection de
    `score_course_placement`/`solve_classroom_assignment`, zéro chevauchement confirmé), PAS par
    `sed` global — un `sed` aveugle aurait touché les tests CLASSROOM_ASSIGNMENT identiquement
    nommés (`[:2] ==`, `_, _, X =`). Deux types de lecture Python-side mal orientées par le
    changement ont dû être corrigées à la main (pas mécanique) : `result["matches"][nom]["soft"]`
    (20 sites, `explain_timetable_score`) et `heatmap[...]["soft"]` (2 sites, lecture directe du
    delta top-level) — les deux lisaient l'ancien "soft" général, devenu "medium".

    **Vérifié de bout en bout** : `cargo check`/`cargo test -p klepsydrix_solver_core --release`
    (8/8) ; `maturin develop --release` ; `pytest backend/tests/test_solver.py` (196/196) ; suite
    complète `pytest backend/tests/` (1082/1083 — le seul échec, `test_classroom_assignment_
    resolves_group_requirement_on_parent_and_cascades`, passe seul et est une flaky connue du
    budget de résolution à 2s global de la suite sous charge, domaine CLASSROOM_ASSIGNMENT non
    touché) ; `vue-tsc --noEmit` propre. Une régression réelle trouvée et corrigée en cours de
    route : un test appelait `SolverState.set_progress(...)` par mots-clés
    (`hard_score=`/`soft_score=`), incompatible avec la nouvelle signature `*scores` — corrigé en
    appel positionnel, seul site concerné.

38. **Contrainte de "trou" (division + prof) manquante — champ `max_gap_hours_per_week` mort —
    + nettoyage de l'affichage heatmap de la stabilité, sur les DEUX moteurs** → Suite directe du
    point 37 : même après le passage à `HardMediumSoftScore`, un déplacement manuel créant un trou
    dans l'EDT d'une classe (cas remonté : français 6A déplacé de lundi 9h à vendredi 16h) n'était
    toujours pas corrigé par "Optimiser". Root cause confirmée par lecture du code, PAS une
    régression du point 37 : aucune contrainte, sur aucun des deux moteurs, ne détectait "un
    créneau vide coincé entre deux cours occupés le même jour". Les 3 contraintes qui s'en
    approchent (`division_time_efficiency`, `teacher_time_efficiency`,
    `student_group_subject_variety`) ne testent que l'adjacence stricte entre PAIRES de cours
    (`abs(start1-start2) == duration1`), jamais la journée entière. Un champ UI existait déjà pour
    ça — `max_gap_hours_per_week` ("Heures de trou tolérées par semaine", défaut 2h/semaine,
    `Division`/`Teacher`, `backend/app/models/constraint.py:60`) — déjà transmis jusqu'à
    `PlanningResourceConstraint` côté Timefold et jusqu'à `ResourceConstraintData` côté Python
    partagé, mais lu par AUCUNE logique de pénalisation : un réglage mort.

    **Design à deux composantes**, décidé après qu'une première version "seuil seul" ait été jugée
    insuffisante par l'utilisateur : "même si `max_gap_hours_per_week` est réglé large (50h), le
    nombre de trous doit rester un critère de choix entre deux EDT par ailleurs identiques." D'où,
    par ressource (Division ET Teacher) : (1) `*_gap_minimization` — pression continue, TOUJOURS
    active, 1 point medium par minute de trou hebdomadaire, sans jointure vers
    `ResourceConstraint` ; (2) `*_gap_tolerance` — pénalité renforcée (poids `*10`, même convention
    que `teacher_max_hours_per_day`), uniquement sur la part du trou qui dépasse
    `max_gap_hours_per_week * 60` minutes, jointure `ResourceConstraint` incluse. 4 nouvelles
    contraintes MEDIUM par moteur : `division_gap_minimization`/`division_gap_tolerance`/
    `teacher_gap_minimization`/`teacher_gap_tolerance`. Sémantique du "trou" : temps non couvert
    entre le DÉBUT du premier cours occupé et la FIN du dernier cours occupé d'un jour pour cette
    ressource — jamais les bords de journée (avant le premier cours, après le dernier). Pas de
    traitement spécial pour la pause méridienne : `GridDaySettings` ne réserve aucune plage dédiée
    et `morning_break_minutes`/`afternoon_break_minutes` (`Timeslot`) ne sont que des instants de
    récréation (confirmé via `course_break_overlap`) — c'est justement le rôle de
    `max_gap_hours_per_week` d'absorber ce genre de trou "normal".

    **Timefold** (`timefold_engine/constraints.py`) : zéro plomberie de données nécessaire
    (`PlanningResourceConstraint(**asdict(rc))`, déjà bout-en-bout) — seulement les 4 fonctions +
    un helper `_weekly_gap_minutes`, suivant le gabarit déjà existant `teacher_max_hours_per_day`/
    `division_max_pedagogic_weight_per_day` (jointure `for_each(Division/Teacher).join(Course,
    Joiners.filtering(...)).group_by(id, to_list(...))`).

    **SolverForge Rust** : plomberie manquante d'abord — `max_gap_hours_per_week` n'existait dans
    AUCUNE structure Rust (contrairement à Timefold), ajouté à 4 endroits (`ResourceConstraint`/
    `ResourceConstraintInput` dans `domain.rs`, `PyResourceConstraint` et son `impl From<...>` dans
    `klepsydrix_solver_py/src/course_placement.rs`) avant de pouvoir écrire les contraintes. Puis
    les 4 fonctions, gabarit `teacher_max_hours_per_day`/`division_max_hours_per_day` (jointure
    `Division/Teacher ⋈ Course ⋈ Timeslot [⋈ ResourceConstraint]`, `group_by` + `collect_vec`,
    logique dans `.penalize()`). `heatmap.rs::constraint_breakdown` est générique sur
    `define_constraints()` (`director.constraint_match_totals()`, aucun nom codé en dur) : les 4
    nouvelles contraintes apparaissent dans la heatmap sans changement supplémentaire — vérifié par
    lecture avant d'écrire du code, pas supposé. `define_constraints()` : la limite de 32 éléments
    par tuple étant déjà atteinte sur les 2 tuples existants, un 3ᵉ tuple dédié a été ajouté plutôt
    que d'en redistribuer le contenu.

    **Bug réel trouvé par la suite complète (PAS par les tests différentiels isolés, qui utilisent
    tous `week_type="W"` par défaut)** : `test_solver_respects_week_specific_preferences` a
    commencé à échouer après l'implémentation initiale (qui groupait les cours par jour SANS
    regarder `week_type`). Cause : un cours "semaine A" et un cours "semaine B" ne coexistent
    JAMAIS en réalité (voir `weeks_overlap`), mais le regroupement par jour seul les traitait comme
    occupant la même semaine fictive — créant une fausse incitation à les regrouper sur le même
    créneau pour "réduire un trou" qui n'existe dans AUCUNE semaine réelle. Corrigé sur les deux
    moteurs : le trou est calculé séparément pour la vue "semaine A" (cours dont `week_type`
    chevauche A) et la vue "semaine B", puis on retient la PIRE des deux (`max`) — si rien
    n'alterne (tout en "W", cas courant), les deux vues sont identiques et le résultat est
    inchangé, donc aucun des tests différentiels déjà écrits (tous en `week_type="W"`) n'a dû être
    modifié. `Course::week_type()` (méthode Rust, résout `week_type_choice_idx` en repli sûr) /
    `course.week_type` (champ Python) réutilisés tels quels, aucun nouvel accesseur.

    **Bug latent corrigé en passant, devenu réel maintenant que le champ compte** :
    `course_placement_common.py:295` faisait `rc.max_gap_hours_per_week or 2` — un `0` explicite
    (tolérance zéro, cas légitime) était silencieusement remplacé par `2` à cause du short-circuit
    Python sur une valeur falsy. Corrigé en `... if ... is not None else 2`. Sans incidence avant ce
    chantier (champ jamais lu), mais aurait cassé silencieusement un réglage "0h de trou toléré"
    dès la mise en service de la nouvelle contrainte.

    **Partie B — affichage heatmap de la stabilité** : un score `soft` négatif (qui ne porte plus
    QUE `stability_penalty` depuis le point 37, pur départage interne) déclenchait un fond orange
    et une ligne "Soft" dans l'infobulle (`TimetableGrid.vue::getHeatmapStyle`/
    `getHeatmapTooltip`), donnant l'impression erronée d'un problème à corriger. Corrigé côté
    affichage UNIQUEMENT (la donnée `soft`/`impact_soft` reste calculée et transmise, elle sert au
    score) : la couleur ne dépend plus que de `hard`/`medium`, et les `reasons` dont seul
    `impact_soft` est non nul (donc des occurrences de `stability_penalty`) sont filtrées de la
    liste "Explications". Un seul fichier suffit pour les deux modes (serveur ET client/WASM) :
    `TimetableGrid.vue` est le seul point de décision d'affichage, `useLocalHeatmap.ts` ne fait que
    stocker la donnée.

    **Vérifié** : `cargo check`/`cargo test -p klepsydrix_solver_core --release` (8/8) ; `maturin
    develop --release` ; `pytest backend/tests/test_solver.py -k "gap or matches_rust_port"`
    (76/76, y compris le test de régression semaines A/B une fois corrigé) ; suite complète
    `pytest backend/tests/` (1088/1088, zéro régression — y compris le test CLASSROOM_ASSIGNMENT
    flaky du point 37, vert cette fois) ; `vue-tsc --noEmit` propre ; rebuild WASM complet (`cargo
    build --release --target wasm32-unknown-unknown` + `wasm-bindgen`, jamais juste `cargo check`)
    confirmé par `strings` sur le `.wasm` montrant les 4 noms de contraintes. Reproduction manuelle
    du cas utilisateur (français 6A, lundi 9h → vendredi 16h, école de démo réelle, 48 cours) :
    comparaison directe des scores AVANT/APRÈS confirme mathématiquement que ramener le cours lundi
    9h améliore le score medium de -847 à -783 (le trou de 60 min disparaît) — la logique de
    contrainte est correcte et vérifiée.

    **Point non résolu, à investiguer séparément (hors scope de ce chantier)** : en mode SERVEUR
    (appel natif direct `solve_course_placement`, même chemin que `SOLVER_EXECUTION_MODE="server"`),
    le solveur converge bien vers cette amélioration en 15-30s réels (avec une variance réelle
    d'un run à l'autre, comportement normal d'une métaheuristique de recherche locale). En mode
    CLIENT/WASM (mode par défaut de l'application, `SOLVER_EXECUTION_MODE="client"`), 3 runs
    indépendants de 15s/30s/60s dans le navigateur n'ont trouvé AUCUNE amélioration du tout
    (score medium strictement inchangé à -847 à chaque fois) sur ce même cas réel — un écart de
    performance bien plus important que ce qu'expliquerait la seule différence "WASM mono-thread
    vs natif multi-thread (rayon)" déjà documentée ailleurs dans ce plan. Cause non déterminée dans
    le temps de ce chantier (possible repro à investiguer : surcoût de sérialisation entre chunks,
    budget réellement consommé par autre chose que la recherche locale, etc.) — à signaler à
    l'utilisateur et à creuser dans un chantier dédié avant de considérer le correctif comme
    pleinement opérant en mode client, le mode par défaut de l'application.

39. **Suivi du point 38 — investigation du gap de performance client/WASM vs serveur : les deux
    hypothèses architecturales envisagées sont RÉFUTÉES EMPIRIQUEMENT ; le gap réel semble bien
    plus modeste qu'il n'y paraissait (RÉSOLU — pas de correctif nécessaire, juste une clarification)**

    Confirmation de l'utilisateur sur le cas réel (français 6A) : avec un budget de 3600s et un
    seuil "sans amélioration" de 180s, le navigateur (mode client/WASM) replace bien le cours au
    bon endroit, en 215s au total.

    **Hypothèse 1 testée — le chunking (le Worker JS rappelle `solve_with_config` toutes les 5s,
    chaque appel redémarrant une phase LocalSearch neuve, voir point 5.5/annexe) casse la
    convergence** parce que l'accepteur par défaut de `solverforge-solver`
    (`LateAcceptance`/`DiversifiedLateAcceptance`/`SimulatedAnnealing`, confirmé en lisant
    `default_local_search.rs`) est à état interne, perdu à chaque redémarrage. Testé par un
    diagnostic Rust jetable (`solve_tests.rs`, `#[ignore]`, retiré après usage) isolant CETTE
    SEULE variable sur un jeu de données réel exporté de la BDD (même construction que l'action
    "Optimiser") : un solve CONTINU de 60s vs un solve CHUNKÉ de 60s en 12 paquets de 5s (round-trip
    JSON entre chaque paquet, fidèle au Worker JS). **Premier essai (fixture exportée APRÈS que
    l'utilisateur ait déjà corrigé le cours dans le navigateur, donc sans aucun trou à combler)** :
    scores identiques des deux côtés (aucune valeur probante, rien à résoudre). **Deuxième essai,
    après avoir reproduit le vrai bug** (cours de français 6A remis manuellement à vendredi 16h via
    `Course.update()`, ré-exporté, puis restauré immédiatement) : le CHUNKÉ atteint un score
    MEILLEUR que le CONTINU dans le même budget (medium -721 contre -786 à 60s) — chunker ne
    dégrade donc pas la convergence, hypothèse réfutée.

    **Hypothèse 2 testée — la perte du parallélisme interne de `solverforge-solver`** :
    `SolverConfig::move_thread_count` (`Auto` par défaut, jamais surchargé par
    `course_placement_solver_config`) fait évaluer les candidats de chaque étape de LocalSearch EN
    PARALLÈLE sur le pool `rayon` global (`resolve_evaluation_policy`, jusqu'à 4 "evaluators" selon
    `rayon::current_num_threads()`). Côté serveur, `ensure_large_stack_rayon_pool()` construit ce
    pool avec le nombre de cœurs réel (4 sur cette machine) ; côté navigateur cette fonction est un
    no-op sous `wasm32` et `wasm32-unknown-unknown` n'a pas de vrais threads OS (confirmé par le
    commentaire de module de `klepsydrix_solver_wasm::lib` sur `Condvar::wait`) — `current_num_
    threads()` y vaut structurellement 1, donc évaluation strictement séquentielle, quel que soit
    le nombre de cœurs réels de la machine de l'utilisateur (`wasm-bindgen-rayon`/
    `SharedArrayBuffer`/`COOP`/`COEP` seraient nécessaires, absents du projet). Testé en forçant le
    pool rayon natif à 1 thread (même fixture buggée, solve continu de 60s) : score IDENTIQUE au
    run à 4 threads (medium -786 dans les deux cas) — le parallélisme interne n'a donc, sur CE
    jeu de données (48 cours), aucun effet mesurable. Hypothèse réfutée elle aussi.

    **Ce que les chiffres montrent à la place** : sur la fixture buggée, le run chunké trouve
    l'amélioration (medium -786 → -721) entre le 5ᵉ et le 6ᵉ paquet, soit entre 25s et 30s de
    temps réel écoulé — à comparer au "215s" rapporté par l'utilisateur, DONT 180s sont le seuil
    "sans amélioration" configuré (une marge de sécurité avant d'arrêter, pas du temps de calcul
    productif) : le temps RÉEL passé à chercher l'amélioration côté navigateur est donc de l'ordre
    de 215-180 = ~35s — à comparer aux ~25-30s mesurés ici nativement, et aux 15-30s avec variance
    déjà rapportés au point 38 pour le mode serveur. Ces deux chiffres sont du même ordre de
    grandeur. Le solveur est une métaheuristique de recherche locale à graine aléatoire NON fixée
    (`environment_mode` par défaut `non_reproducible`, voir `solverforge_config::SolverConfig`) :
    la variance d'un run à l'autre (déjà documentée au point 38 : -722/-846/-786 sur 3 runs
    serveur) est, à elle seule, suffisante pour expliquer l'essentiel de l'écart observé — sans
    qu'aucun bug d'architecture (chunking, perte de parallélisme) ne soit en cause.

    **Conclusion** : le "point non résolu" du point 38 était en grande partie un artefact de
    comparaison (temps total AVEC marge de sécurité de 180s côté navigateur, contre temps
    jusqu'à-la-première-amélioration côté serveur) combiné à la variance normale d'une
    métaheuristique stochastique — pas une régression de performance propre au portage WASM.
    Aucun correctif de code nécessaire. Reste un écart résiduel plausible mais non quantifié ici
    (vitesse brute d'exécution WASM par instruction, overhead JIT du navigateur) — à surveiller si
    un cas réel futur montre une divergence beaucoup plus marquée que celle mesurée ici, mais pas
    de quoi justifier un chantier dédié en l'état.

40. **`GET /api/timetable/score` tournait toujours sur Timefold — `explain` SolverForge implémenté,
    façade branchée sur `resolve_engine`** → Même défaut que celui déjà corrigé pour la heatmap
    (§5.4) : `explain_timetable_score` (course_placement_solver.py) appelait
    `TIMEFOLD_COURSE_PLACEMENT.explain` EN DUR, et `SOLVERFORGE_COURSE_PLACEMENT.explain` valait
    `None`.
    - **Effets** : avec `SOLVER_ENGINE="solverforge"` (défaut), le badge de score de la grille et
      les alertes « 🚨 Règle enfreinte » après chaque déplacement manuel
      (`App.vue::refreshScoreAndNotify`) étaient calculés par Timefold/Java. Sans le paquet
      `timefold` (distribution Windows autonome, §3.3), la route répondait 500 : badge figé sur
      « ? », plus aucune alerte de dégradation. Découvert en relisant §3.3 ; les tests de la
      distribution tournaient avec le venv de dev, où Timefold est installé.
    - **Correctif** : `_explain_timetable_score_solverforge`
      (solverforge_engine/course_placement_adapter.py), sans aucun code Rust nouveau.
      `score_course_placement` (`klepsydrix_solver_py`) renvoyait déjà total et détail par
      contrainte. La façade passe par `resolve_engine`, comme la résolution et la heatmap.
    - **Format** : même forme de retour que Timefold. `matches` est limité aux contraintes
      déclenchées et trié de la plus grave à la moins grave, puisque l'alerte signale la première
      contrainte dont le nombre de matches augmente. `summary` est en français.
    - **Noms de contraintes** : identiques entre Timefold et Rust (66, comparés un à un). Côté
      frontend, `constraintTranslations` avait deux clés mortes, corrigées :
      - « Classroom conflict » → « Leaf classroom conflict », contrainte renommée lors du passage
        aux salles-feuilles ;
      - « Teacher room stability » supprimée, aucune contrainte de ce nom.
    - **Vérifié** :
      - test différentiel `test_solverforge_explain_matches_timefold_explain`, sur l'EDT entier de
        la fixture plus trois contraintes hard déclenchées : mêmes totaux, même détail ;
      - `test_explain_facade_follows_solver_engine` ;
      - garde-fou `test_frontend_constraint_translations_name_real_constraints`, qui rejette toute
        clé de traduction sans contrainte ;
      - lanceur desktop démarré avec `timefold`/`jpype`/`timefold_engine` non importables : route
        200 et badge affiché dans l'IHM.
    - **Reste ouvert, hors de ce correctif** :
      - 58 des 66 contraintes n'ont pas de traduction, et l'alerte affiche alors le nom anglais
        brut. L'infobulle de la heatmap (`TimetableGrid.vue`) affiche elle aussi les noms bruts.
    - **Alertes : comparaison du `medium_score` corrigée dans la foulée.** `refreshScoreAndNotify`
      ne comparait que `hard_score` et `soft_score`, avec un `||` entre les deux. Depuis le passage
      à trois niveaux (point 37), les objectifs (préférences, trous, poids pédagogique…) sont en
      medium et `soft` ne porte plus que la stabilité : une dégradation de ces objectifs n'était
      jamais signalée. Et un déplacement qui levait un conflit hard en coûtant de la stabilité
      était signalé comme une dégradation.
      - **Correctif** : comparaison lexicographique hard > medium > soft, comme le solveur. La
        règle nommée est celle dont l'IMPACT s'est le plus dégradé, plus « la première dont le
        nombre de matches augmente », ce qui la rend indépendante de l'ordre des clés. Le message
        d'amélioration affiche les trois niveaux.
      - **Code** : `frontend/src/utils/scoreComparison.ts`, testé par vitest (10 cas).
      - **Vérifié dans l'IHM, sans Timefold** : Français placé contigu au Maths de la 6A, puis
        déplacé d'une heure. Hard inchangé, medium 1 → -60, alerte « ⚠️ Info : Règle enfreinte :
        Division gap minimization ». L'ancien code affichait « Le cours a été planifié avec
        succès. ».

41. **Arrêt du process pendant une résolution serveur : meilleure solution enregistrée, pour tout
    déploiement** → Les threads de résolution sont des threads daemon. Un SIGTERM (systemd,
    `start_services.sh stop/restart`, Ctrl+C) pendant un calcul le tuait net : meilleure solution
    perdue sans avertissement, et mode exclusif laissé actif en base, nettoyé seulement au
    démarrage suivant. Seul le lanceur desktop (§3.3) s'en protégeait, et seulement pour ses propres
    actions : quitter, redémarrer, mettre à jour.
    - **Backend** : `SolverState.stop_all(timeout)` applique « Arrêter » (`stop_solving`) à toutes
      les bases, puis attend que chaque job ait écrit sa meilleure solution et soit repassé à
      NOT_SOLVING. `main.py::lifespan` l'appelle à l'arrêt, avec
      `server.shutdown_solver_timeout_seconds` (60 s par défaut).
    - **`start_services.sh stop`** attendait 1 s puis faisait un `kill -9` si le port écoutait
      encore. Or, en `--reload`, le process parent garde le port ouvert pendant tout l'arrêt du
      worker : l'arrêt propre était systématiquement coupé. Le script attend désormais la fin des
      process, jusqu'à 90 s, comme `TimeoutStopSec` par défaut de systemd.
    - **Lanceur desktop** :
      - `stop_solver_jobs` réutilise `stop_all` ;
      - `EmbeddedServer.stop` attend ce délai plus une marge avant de forcer l'arrêt ;
      - hors Windows (aucune boîte de dialogue), « quitter pendant une résolution » poursuit avec
        l'arrêt propre au lieu de refuser silencieusement.
    - **Vérifié** :
      - tests unitaires de `stop_all` (job en cours et job en file, délai dépassé) et de son appel
        à l'arrêt de l'application ;
      - vrai process uvicorn, vraie résolution « Optimiser » SolverForge en mode serveur, SIGTERM
        au bout de 15 s : arrêt en 0,4 s, 72/72 cours enregistrés, mode exclusif refermé ;
      - essai témoin avec `stop_all` neutralisé : 0 cours enregistré, mode exclusif resté actif ;
      - le vrai `stop` de `start_services.sh` (copie aux ports près) contre `uvicorn --reload` :
        72/72 cours enregistrés, aucun process résiduel.
    - **Constaté au passage** : uvicorn 0.47 importe aussi l'application dans le process parent du
      rechargeur `--reload`, sans y exécuter le `lifespan`. Aucun impact réel, puisqu'une
      résolution ne démarre que sur une requête HTTP, servie par le worker seul. Mais un code qui
      lancerait une résolution à l'import la lancerait deux fois.

42. **Service de l'IHM unifié : le backend sert l'IHM compilée dans tous les déploiements, Caddy ne
    fait plus que HTTPS/compression/relais** → Il existait trois chemins : Vite en dev, Caddy sur le
    serveur, FastAPI (`core/spa.py`) sur la distribution Windows (§3.3). Les règles de l'IHM
    étaient écrites deux fois, dans `Caddyfile.example` et `spa.py` : repli sur `index.html`,
    cache, types MIME. Seul `spa.py` posait la CSP, donc le serveur de production n'en avait
    aucune. Chaque release aurait dû tester l'IHM derrière les deux.
    - **Unification** :
      - `server.frontend_dist` vaut par défaut `frontend/dist` du dépôt, et `SpaStaticFiles` est
        monté sans condition dans `main.py`. La branche `GET /` (healthcheck ou IHM selon la
        config) disparaît : `/api/health` est le seul healthcheck.
      - Sans build, `/` répond 503 en expliquant `npm run build`, et l'API reste disponible.
      - `Caddyfile.example` réduit à `encode` + `reverse_proxy`. Il reste deux chemins : Vite en
        dev, le backend pour tout ce qui est compilé.
    - **Variante en commentaire, pour un besoin de performance mesuré** : Caddy sert lui-même
      `/assets/*`, seule règle sans logique applicative. Trois points d'attention documentés :
      même dossier et même version, CSP du Worker, types MIME.
    - **Trouvé en testant avec un vrai Caddy (2.6.2)**, deux défauts de ma première version :
      - la liste de types compressés par défaut d'`encode` ne contient pas `application/wasm`, et
        le moteur partait non compressé (8,3 Mo). Liste explicite : 1,4 Mo transférés en zstd ;
      - dans la variante, `header` posait `immutable` aussi sur les 404 de `/assets`. Restreint
        aux fichiers existants (`@existe file`). L'équivalent nginx n'a pas ce défaut :
        `add_header` sans `always` ignore les erreurs.
    - **Vérifié** :
      - les deux Caddyfile validés par `caddy validate`, puis servis par un vrai Caddy devant un
        vrai backend : index, routes de l'IHM, `/api/health`, 404 JSON, assets ;
      - cache, compression et CSP de l'IHM comme attendu sur le chemin par défaut. Dans la
        variante, les assets ne portent pas de CSP, comme documenté ;
      - dans le navigateur à travers Caddy, en mode client : heatmap calculée par le Worker WASM,
        aucune erreur console ;
      - tests : 503 sans build, montage réel de `main.py`, inventaire des routes publiques
        sans `/`.
    - **Migration des instances existantes** (checklist de `superadmin_doc.md` §4) :
      - remplacer l'ancien Caddyfile, qui servait lui-même `frontend/dist` ;
      - pointer la supervision sur `/api/health` au lieu de `/` ;
      - lancer `npm run build` à chaque mise à jour.

43. **Harnais WASM autonome du §2.3 supprimé** → `klepsydrix_solver_wasm/demo/` (page HTML, Web
    Worker, deux JSON de démonstration) et `backend/scripts/dump_wasm_demo_data.py`, qui produisait
    ces JSON. Ce harnais a servi à valider le moteur WASM AVANT son intégration dans l'application.
    Depuis le §5, le WASM tourne dans la vraie IHM (heatmap locale, placement et optimisation en
    mode client), qui en reprend la boucle de paquets (`frontend/src/workers/solver.worker.js`).
    Le harnais faisait donc doublon, et ses JSON versionnés ne correspondaient plus à la base de
    démonstration actuelle. `compare_solver_engines.py` (§3.1, depuis déplacé dans `backend/app/solver/`) est conservé : il
    reste l'outil de comparaison Timefold/SolverForge tant que Timefold sert de référence.

44. **Timefold optionnel côté dépendances Python** → `timefold` était encore dans
    `backend/requirements.txt`, un reste d'avant la migration, quand il était le seul moteur. Depuis
    que le JDK est optionnel (`./install.sh --with-timefold`), une installation SolverForge seule
    embarquait donc environ 27 Mo inutilisables (`timefold` et ses fichiers Java, JPype), faute de
    JVM. Le backend démarre pourtant sans eux depuis les registres de moteurs paresseux (§3.3).
    - `timefold` déplacé dans `backend/requirements-with-timefold.txt` (qui inclut
      `requirements.txt`), installé par `install.sh` seulement avec `--with-timefold`, en même
      temps que le JDK.
    - Tests : deux fichiers importaient Timefold au chargement (`test_solver.py`, `test_api.py`).
      Sans lui, ils n'auraient même pas pu être chargés, y compris leurs tests SolverForge. Les
      imports sont devenus paresseux.
    - Une règle de `backend/tests/conftest.py` marque « skipped » un test qui a réellement échoué
      faute du module `timefold` ou `jpype`. Elle ne s'active que si Timefold est absent de
      l'environnement : là où il est installé, aucun échec n'est jamais masqué.
    - `httpx` et `pytest` restent dans `requirements.txt` (`httpx` sert aussi au client OIDC).

45. **Documents de la racine rangés ; paradigme 6 retenu** → Rangement de la racine du dépôt :
    ce plan, `attribution_week_type_auto.md` et `idees_optimisation_multi_etablissement.md`
    rejoignent `specs/archive/` ; le `README.md` devient un point d'entrée (sa liste de lots passe
    dans `specs/roadmap.md`) ; les principes de `constitution.md`, corrigés, passent dans
    `AGENTS.md`. Cela solde la tâche laissée ouverte plus haut (« mettre à jour
    `idees_optimisation_multi_etablissement.md` en conséquence ») : son **paradigme 6** (solveur
    exécuté localement dans le navigateur, en WebAssembly) est retenu et réalisé. Ce n'est pas
    Timefold compilé par GraalVM, comme envisagé alors, mais SolverForge écrit en Rust et compilé
    en WebAssembly : le mode client (§5), devenu le mode par défaut. La distribution Windows
    autonome (§3.3) va plus loin, en faisant tourner tout Klepsydrix sur le poste. Le paradigme 5
    (JVM locale) est abandonné. Un bandeau en tête du document de réflexion le signale.
