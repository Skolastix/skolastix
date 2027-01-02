[Architecture technique](../architecture.md) › § 26

## 26. Architecture Multi-Moteur de Résolution (SolverForge / Timefold)

Synthèse du chantier de migration de décembre 2026 (journal complet :
`specs/archive/plan_migration_multi_solver.md`). Les sections antérieures (§8, §9, §12, §13, §14)
ont été écrites quand Timefold était le seul moteur ; elles restent justes sur les **règles**
(contraintes, verrouillage, cours composés, surcontrainte), qui sont portées à l'identique dans
les deux moteurs, mais c'est ici que se trouve l'architecture actuelle.

### A. Vue d'ensemble

```mermaid
graph TD
    EP["Points d'entrée<br/>course_placement_solver.py<br/>classroom_assignment_solver.py<br/>optimize_pipeline_solver.py"]
    ORCH["Orchestrateur générique<br/>solver_orchestration.py"]
    COMMON["Collecte et écriture communes<br/>course_placement_common.py<br/>classroom_assignment_common.py"]
    SF["solverforge_engine/<br/>(Rust, par défaut)"]
    TF["timefold_engine/<br/>(Java via JPype, optionnel)"]
    WASM["Navigateur : WASM dans un Web Worker<br/>(mode client, par défaut)"]
    EP -->|resolve_engine| SF
    EP -->|resolve_engine| TF
    EP --> ORCH
    SF --> COMMON
    TF --> COMMON
    WASM -->|/api/solver/{kind}/problem et /result| COMMON
```

```text
backend/app/modules/timetable_solver/models/     (module timetable_solver, § 28.H)
├── config.py                       # réglages : section `timetable_solver:` d'instance.yaml
├── engine_protocol.py              # contrat SolverEngine, TerminationPolicy, registre unique des moteurs
├── solver_orchestration.py         # SolverState (état par base), file, mode exclusif, _run_job
├── course_placement_solver.py      # point d'entrée « Placement automatique » (+ score, heatmap)
├── classroom_assignment_solver.py  # point d'entrée « Attribuer les salles »
├── optimize_pipeline_solver.py     # point d'entrée « Optimiser » (pipeline à 2 phases)
├── course_placement_common.py      # collecte en DTOs neutres + écriture en base, partagées
├── classroom_assignment_common.py  # idem pour l'attribution des salles
├── solverforge_engine/             # adaptateurs Python + workspace Rust
│   └── rust/  klepsydrix_solver_core (modèle + contraintes), klepsydrix_solver_py (PyO3),
│              klepsydrix_solver_wasm (wasm-bindgen), build_solverforge.sh
└── timefold_engine/                # adaptateurs Timefold, constraints.py, room_constraints.py,
│                                   # java_heatmap_hook/
```

L'outil de comparaison des deux moteurs (§26.F) est un outil de développement : il vit hors du
module, dans `backend/tools/compare_solver_engines.py` (audit MOD-4).

L'affectation des enseignants (algorithme classique, hors moteurs, §20) vit dans le module
`timetable_preparation` (`models/teacher_assignment_solver.py`).

Deux domaines de résolution, chacun implémenté par les deux moteurs : **COURSE_PLACEMENT**
(créneau et semaine A/B de chaque cours) et **CLASSROOM_ASSIGNMENT** (salle précise, §12). Le
pipeline « Optimiser » enchaîne les deux.

### B. Contrat `SolverEngine` et chargement à la demande

`engine_protocol.SolverEngine` décrit ce que l'orchestrateur appelle, quel que soit le moteur :
- `build_problem(db, school_id, **scope)` : construit le problème propre au moteur ;
- `run_solve(problem, policy, on_progress, on_started)` : résout ; `on_started(handle)` remonte un
  objet annulable (`terminate_early()`), `on_progress(*scores)` chaque amélioration ;
- `write_back(db, school_id, solution, **scope)` : écrit le résultat en base ;
- `explain` et `compute_heatmap`, optionnels : score détaillé et heatmap, utilisés par
  COURSE_PLACEMENT seulement.

`TerminationPolicy` (budget total, arrêt dès la première solution faisable, arrêt sans
amélioration) est neutre : chaque moteur la traduit dans son propre mécanisme.

`**scope`, facultatif, porte un périmètre propre au domaine : aujourd'hui `course_ids` pour
COURSE_PLACEMENT (placement d'une sélection, § D). Une phase le déclare sous la clé `scope`
(`build_course_placement_phases`), et l'orchestrateur le passe tel quel aux deux appels sans le
connaître. Sans lui, les appels restent ceux d'origine.

**Registre unique des moteurs** (audit d'architecture du 2026-12-29, MOD-3, en place depuis le
2026-12-30). Chaque moteur s'inscrit lui-même, pour chaque domaine qu'il traite, dans le
`__init__.py` de son paquet :
`register_engine(domain, name, ref, requires=…)`, où `ref` vaut « module.chemin:NOM » et
`requires` liste les modules Python dont il a besoin (`klepsydrix_solver_py`, `timefold.solver`).
`models/__init__.py` importe chaque sous-paquet `*_engine/` qu'il trouve : un moteur absent de
l'installation (Timefold, retiré du paquet `.deb` et de la distribution Windows) n'est simplement
pas inscrit. Les points d'entrée n'ont plus de dictionnaire de moteurs : ils appellent
`resolve_engine(COURSE_PLACEMENT)` ou `resolve_engine(CLASSROOM_ASSIGNMENT)`, qui lit
`timetable_solver.engine` et charge le moteur **au premier usage** (chargement paresseux
conservé : Timefold et sa JVM ne sont jamais chargés si on ne les choisit pas). Ajouter un moteur
ou un domaine ne touche donc plus aux points d'entrée.

Deux contrôles **au démarrage**, au lieu d'une erreur devant un utilisateur au premier calcul :
- `engine` est un `Literal["solverforge", "timefold"]` (`engine_protocol.EngineName`) : une faute
  de frappe est refusée à la lecture d'`instance.yaml`, avec les valeurs possibles ;
- `assert_engine_available` (appelée par `assert_consistent_solver_configuration`, donc au
  démarrage du site comme de l'exécuteur séparé) vérifie que le moteur choisi est inscrit pour
  **chaque** domaine, et que ses modules sont installés, par `importlib.util.find_spec`, sans rien
  charger. `engine: timefold` sans le paquet `timefold` arrête le démarrage avec ce qui manque. La
  présence d'un JDK n'est pas vérifiée (il faudrait démarrer la JVM) : elle reste une erreur du
  premier calcul.

Timefold reste un moteur à part entière, avec la parité complète des règles (décision du
2026-12-29) ; les règles réglées par les données ne sont pas retenues pour le moment.

### C. Orchestrateur générique (`solver_orchestration.py`)

Partagé par les trois points d'entrée, indépendant du moteur et du domaine :
- **`SolverState`** : état par base (statut, progression, phase du pipeline, handle annulable),
  `stop_solving` (bouton « Arrêter » : la meilleure solution trouvée est écrite), `stop_all` (même
  chose pour toutes les bases, appelé à l'arrêt du process — §27.D), `active_jobs`.
- **File d'attente** : un sémaphore global (`timetable_solver.max_concurrent_solves`) borne les résolutions
  serveur simultanées ; les suivantes attendent en statut `QUEUED` (§9.G).
- **Mode exclusif** pendant une résolution, serveur ou navigateur (§9.K) : les écritures
  concurrentes sont refusées, et le jeton d'écriture tourne à la fin.
- **`_run_job`** exécute une ou plusieurs phases (le pipeline « Optimiser » en a deux, avec une
  mutation intermédiaire des exigences de salle).
- **`assert_consistent_solver_configuration`** refuse de démarrer avec le mode client et le moteur
  Timefold, qui ne peut pas tourner dans un navigateur, ou avec un moteur indisponible pour l'un
  des domaines (§ B, registre unique).

### D. Collecte et écriture communes aux deux moteurs

La lecture de la base (`gather_course_placement_data`, `gather_classroom_assignment_data`)
produit des DTOs neutres que chaque adaptateur traduit dans sa propre forme : zéro requête
SQLAlchemy dupliquée. L'écriture des résultats en base est elle aussi mutualisée
(`write_back_course_placement_assignments`, …) : un adaptateur ne fait que traduire sa solution
vers la forme commune `{course_id: (timeslot_id, week_type)}`. Côté SolverForge, le verrouillage
passe par `#[planning_pin]`.

**Périmètre du placement (`PlacementScope`, `course_placement_common.py`).** Un seul objet dit
quels cours un calcul COURSE_PLACEMENT a le droit de déplacer : ceux de l'établissement
`school_id` (§12.E) et, pour le placement d'une sélection (spec.md, « Placer une sélection de
cours »), ceux de `course_ids`, ramenés à leur cours de premier niveau. La collecte et l'écriture
l'utilisent toutes les deux (`is_movable`) :
- un cours hors périmètre **placé** entre dans le problème épinglé : il occupe ses ressources ;
- un cours hors périmètre **non placé** est laissé hors du problème, et les contraintes entre cours
  ne gardent que les cours présents (une contrainte réduite à moins de deux cours disparaît).
  Épinglé « à vide », il serait compté par la contrainte dure des cours non placés
  (`penalize_unassigned_course`, qui ne regarde pas l'épinglage) : aucune solution ne serait jamais
  faisable, et un calcul réglé sur « première solution faisable » tournerait jusqu'à son plafond.
  Ce défaut existait déjà, en sommeil, pour les cours non placés d'un autre établissement : la
  même règle le corrige. Le choix de filtrer côté Python plutôt que de modifier la contrainte Rust
  vaut pour les deux moteurs et pour le calcul dans le navigateur, sans recompiler le WebAssembly ;
- `write_back` ne réécrit jamais un cours hors périmètre (filet de sécurité, indépendant de toute
  garantie interne au moteur).

**Gel souple** (`soft_freeze`, case de l'assistant). Un cours placé hors sélection de
l'établissement (et non épinglé) n'est plus épinglé mais `move_penalized` : la contrainte
« Frozen course moved » lui coûte `SOFT_FREEZE_MOVE_PENALTY` (100 000, niveau moyen) s'il quitte son
créneau ou sa semaine d'origine, et « Frozen course unplaced » `SOFT_FREEZE_UNPLACED_PENALTY`
(1 000 000, niveau dur) s'il finit non placé — les deux dans SolverForge (`constraints.rs`, 3ᵉ
groupe du tuple de contraintes, les deux premiers étant pleins) et Timefold (`constraints.py`), mêmes
constantes. Le niveau dur domine toujours : déplacer pour placer un cours de plus est accepté ;
déplacer pour un objectif ne l'est jamais. Quatre choix, chacun imposé par un essai :
- **deux passes** : le gel souple lance d'abord une passe stricte (cours gelés épinglés), puis la
  passe souple seulement s'il reste des cours sélectionnés non placés (`selection_has_unplaced`).
  Calcul serveur : deux phases, la seconde conditionnelle (`run_if(db)`, lu par
  `_run_job_phases`, `total_steps` = 2) ; navigateur : `useClientSolve.runSolve` enchaîne les deux
  aller-retours `problem`/`result` (`selectionHasUnplaced` sur le résultat de la première). Une
  passe souple seule échouait sur SolverForge là où la passe stricte réussit (deux cours en
  quinzaine sur un même créneau : 5 échecs sur 6), et quand la passe stricte place tout, aucun
  cours non sélectionné n'a bougé, garanti ;
- **point de départ des cours gelés souples, propre à chaque moteur** :
  - SolverForge (défaut, seul moteur du navigateur) : ils partent **à leur place**, et sa recherche
    locale sait faire de la place. Partis non placés, sa construction « first fit » prenait le
    premier créneau venu (tout vaut mieux que la pénalité d'un cours gelé non placé), conflits
    compris, et la recherche locale, partie de scores très bas, ne s'en remettait pas — constaté
    dans le navigateur sur le jeu de démo (deux cours d'une même classe sur le même créneau) ;
  - Timefold : ils partent **non placés** (son adaptateur ; créneau d'origine dans
    `original_timeslot_id`), la sélection en tête de la liste. Laissés à leur place, ils ne
    bougeaient jamais : faire de la place commence par un pas qui dégrade le score, que sa
    recherche locale refuse. Sa construction, qui choisit le meilleur créneau de chaque cours, les
    reconstruit après la sélection : chacun retrouve sa place si elle est libre ;
- **pas d'arrêt à la première solution faisable** en gel souple : elle peut porter un déplacement
  inutile de cours gelé (Timefold : la sélection a pris son créneau alors qu'un autre était libre),
  et seule la recherche locale le remet en place. L'arrêt est donc « sans amélioration » ;
- **`write_back` ne retire jamais un cours gelé souple** de la grille (filet de sécurité derrière
  la pénalité dure).

Arrêt « sans amélioration » d'une sélection (`max_no_progress_seconds`, réglé dans l'assistant,
défaut `SELECTION_DEFAULT_MAX_NO_PROGRESS_SECONDS` = 30 s, borné par
`course_placement_ceiling_seconds`) : `TerminationPolicy.unimproved_spent_limit_seconds`, combiné
à la première solution faisable en gel strict. Côté Timefold, `_termination.py` ajoute ce troisième
critère à la composition « OU » ; côté navigateur, le Worker le suit déjà d'un paquet à l'autre.

**Bilan de fin de calcul** (`frontend/src/modules/timetable_solver/placementReport.ts`) : une photo
des cours (créneau et semaine) est prise avant le lancement, dans `solver.ts::rpcOverride`, puis
comparée aux cours relus à la fin — à la fin du Worker en mode navigateur, à la fin du calcul suivi
par `checkStatus` en mode serveur (la photo n'y devient « en attente » qu'une fois le lancement
confirmé par `backgroundJobStarted`). Même code pour les deux modes, aucun champ de plus côté
serveur.

`movable_selected_course_ids` refuse une sélection sans cours déplaçable (tous épinglés). Elle est
appelée par les deux chemins : la méthode de l'assistant (calcul sur le serveur, `course_ids` dans
la demande enregistrée, puis la phase) et `GET /api/solver/COURSE_PLACEMENT/problem?course_ids=…`
(calcul dans le navigateur, même forme compacte que le filtre `?ids=` de l'API générique). Le
navigateur renvoie `course_ids` avec le résultat (`POST …/result`), comme `id_by_index`, pour le
filet de sécurité de l'écriture.

**Masques de périodes : un bit par tranche de calendrier, pas par période**
(`timetable_solver/models/period_masks.py`, depuis le 2026-12-18). Les moteurs testent la
coexistence de deux éléments dans l'année (cours, vœu, besoin en salle) par
`periods_overlap(mask_a, mask_b)` : un ET binaire, un masque nul valant « toute l'année ». La
collecte construit ces masques avec `build_period_masks` : l'année est découpée aux dates de début
et de fin de toutes les périodes, chaque tranche couverte par au moins une période reçoit un bit,
et une période allume les bits des tranches qu'elle couvre. Le masque d'un élément rattaché à
plusieurs périodes est l'union (`combined_period_mask`, un OU et non une somme, puisque des
périodes qui se recouvrent partagent des bits). Deux masques se recoupent donc si et seulement si
les dates se recoupent, quel que soit le type de période.

Avant, chaque période avait son propre bit : le trimestre 1 et le semestre 1, une période
« Année » et le semestre 2, ou les semestres 1 du collège et du lycée d'une cité scolaire (mêmes
dates, deux périodes) ne partageaient aucun bit. Les moteurs les croyaient incompatibles dans le
temps et pouvaient enregistrer une même ressource sur les deux au même créneau. Les moteurs
eux-mêmes (`periods_overlap` en Python et en Rust) n'ont pas changé.

Le placement manuel (`Course.validate_placement_conflicts`, règle 3) compare lui aussi les
dates : deux cours coexistent si l'un est sans période (annuel) ou si une période de l'un
recoupe une période de l'autre. Il comparait auparavant les types puis les identifiants, ce qui
se trompait dans les deux sens : deux types différents étaient toujours en conflit (même T3 et
S1, qui ne se recoupent jamais), deux périodes de même type jamais, sauf identité (les deux S1
d'une cité scolaire passaient).

Le masque traverse PyO3 vers un `i64` : au plus 63 tranches,
`build_period_masks` lève une erreur explicite au-delà. Tests : `tests/test_period_masks.py`.

**Demi-pension (BR-006) : modes d'évaluation et capacité** (choix arrêtés le 2026-12-18, revus le
2026-12-24 ; règle 1 implémentée le 2026-12-24, règle 2 à venir). Les deux règles sont deux
contraintes du même calcul de placement. Ces choix gardent les calculs bornés :

- **Données et moteur.** Les services (`timetable_base/models/half_board.py`, `HalfBoardService` :
  début + durée, jours, publics, capacité) et leurs contrôles de conformité (`service_problems`,
  appelée à la saisie, par l'assistant « Grille horaire » et avant tout calcul, dans
  `executor.request_solve`) vivent dans `timetable_base` ; la collecte
  (`timetable_solver/models/half_board_collection.py`) produit les profils et leurs places par jour.
  Côté SolverForge, un seul objet `HalfBoardInput` (services, profils et leurs cours, dispenses, pas
  horaire) traverse PyO3 (paramètre facultatif `half_board`) et le bundle JSON du navigateur ;
  `impl From<ScheduleInput> for Schedule` en tire les fenêtres `(début, fin, masque des jours)` posées
  sur les enseignants, les classes et les faits `HalfBoardProfile`, et l'appartenance des cours aux
  profils (`Course::half_board_profile_ids`). Les contraintes `Division half board` et `Teacher half
  board` regroupent les cours placés d'une ressource et appellent `half_board_penalty` (service le
  moins occupé, pire tranche de calendrier et pire semaine, 1000 points par pas) ; les fenêtres et le
  pas sont dans la clé de regroupement, faute d'accès aux autres faits dans la pénalité. Le repas est
  déduit du trou par `weekly_gap_minutes_of_with_half_board`, partagée par les quatre contraintes de
  trous et le tableau de bord (`quality.rs`). Timefold a les mêmes contraintes, sous les mêmes noms,
  avec des fenêtres à plat (`[début, fin, masque, …]`) et des boucles simples : sa traduction en Java
  ne connaît ni la vérité d'une liste (`list.__bool__`), ni une fonction globale appelée depuis une
  expression génératrice. Tests : `test_half_board_engines.py` (scénarios dans les deux moteurs,
  parité, vraie résolution), tests unitaires Rust `half_board_tests`.

- **Deux modes, un seul code moteur.** Le mode (paramètre système `CLASS_EVALUATION_MODE`, nommé
  `HALF_BOARD_EVALUATION_MODE` jusqu'à timetable_base 1.9.0, `auto` / `division` / `students`,
  commun à la base et aux sites distants de BR-007, lu par `class_evaluation_setting`) est
  résolu une fois par la collecte, pour l'établissement de chaque classe, et seule la collecte en
  dépend
  (`course_placement_common.py`). En mode « par classe », chaque classe donne un seul « profil » :
  tous ses cours, classe entière et groupes, avec son effectif prévisionnel
  (`Division.total_forecast_student_count`, à défaut `student_count`). En mode « par élèves », la
  collecte reprend les profils réels du tableau de bord de qualité
  (`timetable_quality.py::student_profiles`, §28.Q) : une combinaison de parties de classe
  réellement suivie, avec, pour la capacité, son nombre de demi-pensionnaires par jour (régime et
  jours de demi-pension de chaque élève). Le moteur ne fait pas la différence : il reçoit, par
  classe, des listes de cours et des effectifs par jour, et ne voit jamais les élèves.
- **Nombre de profils borné par la réalité.** Il n'y a plus d'énumération des combinaisons
  permises par la structure : un profil réel est une combinaison suivie par au moins un élève,
  quelques-unes par classe. Aucun garde-fou n'est donc nécessaire. Les profils qui suivent
  exactement les mêmes cours sont fusionnés à la collecte ; ces ensembles de cours ne dépendent que
  des données, pas du placement, et se calculent une fois.
- **Mode automatique.** `auto` se résout, établissement par établissement, en `students` quand
  l'établissement compte au moins un élève et aucun élève sans classe, en `division` sinon ; une
  position forcée vaut pour tous les établissements. Une seule fonction fait cette résolution,
  appelée par la collecte : calcul, score, heatmap et tableau de bord passent tous par elle et ne
  peuvent donc pas diverger. Un élève sans classe a `Student.division_id` vide (spec.md §6ter).
- **Capacité regroupée par jour.** La contrainte `half_board_capacity` dépend des cours de tous
  les élèves d'un même jour : c'est la seule contrainte de demi-pension qui n'est pas propre à une
  ressource. Elle regroupe les cours par jour (`group_by` sur le jour du créneau, dans les deux
  moteurs) et calcule, pour chaque groupe, le flot maximal de chaque tranche et de chaque semaine.
  Un déplacement de cours ne recalcule ainsi que la journée quittée et la journée d'arrivée, et
  non toute la semaine. Le flot reste petit : quelques services, quelques centaines d'unités de
  répartition. Mise en œuvre : un fait `HalfBoardDay` par jour qui a un service pour les classes,
  produit seulement si un service a une capacité, porte les services du jour `(début, fin,
  capacité)` et les places des profils ce jour-là ; la pénalité n'ayant pas accès aux autres faits,
  ces données font partie de la clé de regroupement. Le flot maximal se calcule par la coupe
  minimale : arêtes centrales infinies, il vaut le minimum, sur les ensembles X de services, de
  « capacité de X + places des unités qui ont un service libre hors de X » — avec 2 à 4 services
  par jour, l'énumération des 2^K ensembles est instantanée (`half_board_unplaced`, K limité à
  16). Une unité sans aucun service libre est laissée à la règle 1.
- **Équilibrage des services** (paramètre `HALF_BOARD_BALANCE`, contrainte souple `Half board
  balance`, niveau medium). Même flux et même fait `HalfBoardDay` que la capacité (produit aussi,
  sans capacité, dès que l'équilibrage est activé ; champ `balance`), avec la même découpe en unités
  par semaine et par tranche (`half_board_day_units`, partagée). Pour une semaine et une tranche,
  `half_board_min_max_load` cherche par dichotomie la plus petite charge `c` telle que plafonner
  chaque service à `min(c, capacité)` ne laisse pas plus d'élèves sans place que la règle 2 seule
  (même `half_board_unplaced`) ; l'écart à l'équilibre (`half_board_balance_excess`) est cette charge
  moins celle obtenue avec des unités libres partout, ce qui tient compte des capacités. Pénalité :
  `HALF_BOARD_BALANCE_WEIGHT` (2) points medium par élève, pire semaine et pire tranche par jour.
  Coût : une dizaine de flots par jour évalué au lieu d'un, toujours sur 2^K ensembles. La
  restitution (`half_board_distribution.py`) plafonne les services de la même façon
  (`balanced_capacities`, sur son propre flot `assign_seats`) quand le paramètre est activé.
- **Paramètres système.** Le mode et l'équilibrage sont déclarés par `timetable_base`
  (`models/half_board.py`, `declare_setting(..., value_type=...)`, §28.I), lus par
  `class_evaluation_setting` (ex-`half_board_evaluation_setting`) et `half_board_balance_enabled`
  (repli sur les valeurs par défaut sans ligne). Migration 1.8.0 (`pre_half_board_settings.py`) :
  recopie du mode s'il était le même pour tous les établissements, puis `drop_column` sur
  `schools.half_board_evaluation_mode`.

**Sites distants (BR-007) : préparation des données** (`timetable_solver/models/sites_collection.py`,
lot 2, 2026-12-24 ; les contraintes des moteurs viennent aux lots 3 et 4).

- **Des segments plutôt qu'un site par cours.** Le moteur ne place que les cours de premier niveau,
  mais une ressource est sur le site du cours ENFANT qui la porte. La collecte donne donc à chaque
  `CourseData` des `site_segments` : (type de ressource, ressource, décalage et durée relatifs au
  début du cours, site ou `None`). Décalage = `parent_timeslot_offset` cumulé × pas horaire. Un
  enseignant ou un personnel prend les enfants qui le portent, à défaut le parent ; le moteur n'a
  qu'à ajouter l'heure du cours placé, sans rien savoir des cours composés.
- **Site effectif** (`_SiteResolver`) : le site commun à toutes les salles-feuilles demandées (les
  feuilles d'un groupe par `leaf_classroom_ids_under`, en cache) ; `None` sans salle, avec une salle
  sans site ou avec des salles de plusieurs sites. Un segment `None` interrompt l'enchaînement.
- **Unités de classe**, numérotées à part des profils de demi-pension (`SiteUnitData`) : la classe
  entière en mode « par classe » (tout cours qui touche la classe, prudent) ; en mode « par
  élèves », les profils de `student_profiles`, fusionnés quand ils suivent exactement les mêmes
  couples (cours de premier niveau, cours enfant). Les profils fusionnés de la demi-pension ne
  conviennent pas : deux demi-groupes d'un même cours composé y sont confondus, alors qu'ils ne
  sont pas forcément sur le même site. Le mode est celui de `resolve_half_board_mode`
  (`CLASS_EVALUATION_MODE`), établissement par établissement.
- **Rien sans donnée déclenchante** (`SitesData.active`) : sans temps de trajet non nul, sans
  changement « aux pauses » et sans maximum saisi, aucun segment n'est produit, et les moteurs
  restent identiques (scénario 11). Autres données : matrice des trajets (`travel_between`, une
  ligne par couple, défaut « durée nulle, à tout moment »), maximums des enseignants et des
  classes, instants de pause (récréations et césure de midi), pas horaire, cours de site inconnu
  (message des assistants, lot 3). Tests : `timetable_solver/tests/test_sites_collection.py`.
- **Contraintes (lot 3, 2026-12-25)** : « Site travel time » et « Site change moment », dans les
  deux moteurs. Une vue commune (`site_engine_view`) donne à chaque ressource une clé et met les
  segments à plat. SolverForge : fait `SiteResource` (trajets vus par son public, pauses, pas,
  maximums), `Course::site_segments` `(clé, décalage, durée, site ou -1)`, construits par
  `impl From<ScheduleInput>` depuis `SitesInput` (paramètre `sites` du binding PyO3, clé `sites` du
  paquet JSON du navigateur) ; Timefold : `PlanningSiteResource` et `PlanningCourse.site_segments`
  à plat. Même enchaînement des deux côtés (`site_chain_penalties` / `_site_chain_penalties`) : un
  cours suit un autre s'il commence à sa fin ou après sans autre début entre les deux ; par jour, pire
  semaine et pire tranche ; délai 1000 points par pas manquant arrondi au supérieur, moment 1000
  points par changement hors pause. Règle 2 (lot 4, « Site max changes ») : la même fonction compte
  les changements ; maximum par jour = pire dépassement (semaine, tranche) de chaque jour, sommé ;
  maximum par semaine = pire dépassement du total ; 1000 points par changement au-delà. Tests :
  `test_sites_engines.py` (scénarios, parité, vraie résolution) et `site_tests` (Rust).
  Mesure sur le jeu de démonstration (117 segments, 2026-12-25) : score détaillé 110 → 163 ms
  (SolverForge) et 331 → 487 ms (Timefold), collecte comprise ; résolution SolverForge 5,3 → 5,7 s,
  même score strict.
- **Affichage (lot 5, 2026-12-25)** : l'interface charge les sites avec les autres listes du
  visualiseur (`timetable.ts`, facultatif : sans droit de lecture, la grille s'affiche sans) et
  calcule le site d'un cours par `dataStore.courseSiteId` (site commun des salles demandées, même
  règle que la collecte). `CourseCard.vue` lit directement les réglages `courseColorMode` et
  `showSiteOnCards` (`modules/timetable_base/stores/grid.ts`, mémorisés dans le navigateur, proposés dans
  `GridSettingsPanel.vue` seulement s'il existe au moins deux sites) ; la Fiche T
  (`CoursePopin.vue`) affiche une ligne « Site » en lecture seule.

### E. Les deux moteurs

- **SolverForge** (`solverforge_engine/`, **par défaut**) : moteur de recherche locale en Rust (crate
  `solverforge`), avec un workspace à trois crates :
  - `klepsydrix_solver_core` : modèle et contraintes, sans dépendance à l'OS ;
  - `klepsydrix_solver_py` : module Python (PyO3, compilé par maturin) pour le serveur ;
  - `klepsydrix_solver_wasm` : binaire WebAssembly (wasm-bindgen) pour le navigateur.

  Les contraintes sont portées **une à une** depuis Timefold, sous les **mêmes noms** (`.named()`
  côté Rust, `.as_constraint()` côté Python) ; des tests différentiels comparent chaque contrainte
  aux deux moteurs (§9).
- **Timefold** (`timefold_engine/`, **optionnel**) : la version d'origine, via JPype et une JVM.
  Installé seulement avec `./install.sh --with-timefold` (`backend/requirements-with-timefold.txt`
  et un JDK). Il reste la référence des tests différentiels et de l'outil de comparaison, et peut
  être choisi par `timetable_solver.engine: timefold` en mode serveur.

### F. Pourquoi SolverForge par défaut

Mesures de l'outil `python -m backend.tools.compare_solver_engines` (plan §3.1), même jeu
de données et même budget pour les deux moteurs :

| Domaine | Moteur | Temps moyen | Score final |
|---|---|---|---|
| COURSE_PLACEMENT, jeu de démo réel (48 cours) | Timefold | 0,978 s | 0 hard / 64 soft |
| COURSE_PLACEMENT, jeu de démo réel (48 cours) | SolverForge | 0,018 s | 0 hard / 64 soft |
| COURSE_PLACEMENT, jeu synthétique (25 cours) | Timefold | 1,568 s | 0 hard / 18 soft |
| COURSE_PLACEMENT, jeu synthétique (25 cours) | SolverForge | 0,330 s | 0 hard / 17 soft |
| CLASSROOM_ASSIGNMENT, jeu synthétique | Timefold | 13,5 s | 0 / 0 |
| CLASSROOM_ASSIGNMENT, jeu synthétique | SolverForge | 10,1 s | 0 / 0 |

(Mesures antérieures au passage au score à 3 niveaux, d'où les colonnes hard/soft.) À qualité
égale, SolverForge est nettement plus rapide, n'exige ni JVM ni JDK, et surtout **peut tourner
dans un navigateur** (§26.H), ce que Timefold ne peut pas. Bascule : commit `30bc31b`.

### G. Score à 3 niveaux pour COURSE_PLACEMENT

Le placement des cours utilise un score `HardMediumSoftScore` :
- **hard** : contraintes dures (conflits, indisponibilités strictes, cours non placé à -1, toutes
  les autres à -1000, voir §14) ;
- **medium** : les objectifs — vœux (créneaux indésirables pénalisés, préférés récompensés),
  regroupement des cours (`Teacher/Division time efficiency`), variété des matières, trous
  (§8.B), et la version **facultative** (« Optional ») des contraintes entre cours et entre matières
  (leur version obligatoire, « Mandatory », est dure) ;
- **soft** : uniquement `Minimize timetable disruption` (stabilité, -1 par cours déplacé de son
  créneau d'origine), qui ne sert plus qu'à **départager** deux solutions égales sur tout le reste.

Avant ce changement, stabilité et objectifs partageaient le niveau soft : un objectif pouvait
être sacrifié pour éviter de déplacer un cours. CLASSROOM_ASSIGNMENT reste à deux niveaux
(hard/soft). Côté interface, les scores s'affichent en `H / M / S`, et les alertes après un
déplacement manuel comparent les trois niveaux dans cet ordre (§13).

### H. Mode d'exécution client : la résolution dans le navigateur

`timetable_solver.execution_mode` (`instance.yaml`) vaut **`client` par défaut** ; `server` reste possible.
Ce réglage est orthogonal à `timetable_solver.engine`, qui ne pilote que le mode serveur.

1. L'interface lit le mode par `GET /api/solver/mode` avant chaque action, sans le coder en dur.
2. En mode client, elle prend d'abord le verrou de la base (`POST /api/solver/{kind}/claim`, avec la
   version du moteur WASM, §9.K), puis récupère le problème sous ce bail par
   `GET /api/solver/{kind}/problem?lease=…`. Le JSON est exactement celui que consomme le module
   Python : la conversion vers le modèle Rust n'existe qu'une fois, dans `klepsydrix_solver_core`.
3. Un **Web Worker** (`workers/solver.worker.js` du module frontend
   `frontend/src/modules/timetable_solver/`, orchestré par `useClientSolve.ts`) instancie le moteur
   WASM et résout par **paquets** de quelques secondes (boucle dans `solveLoop.ts`). Chaque paquet
   est un appel Rust synchrone : la progression et l'annulation ne s'appliquent qu'entre deux
   paquets. L'arrêt « sans amélioration » est géré de la même façon. Un Worker est créé pour une
   passe et terminé ensuite (sa mémoire de travail, qui ne rétrécit jamais, est rendue au système).
   **Le moteur n'est compilé qu'une fois par page** (audit d'architecture
   [FRONT-6](../archive/audit_architecture.md#front-6) point 5, `wasmModule.ts`) : au premier besoin, le fil
   principal le compile par `WebAssembly.compileStreaming(fetch(url))` (compilation pendant le
   téléchargement ; repli sur `WebAssembly.compile` après téléchargement si le type
   `application/wasm` manque), garde le `WebAssembly.Module` pour la durée de la page et le transmet à
   chaque Worker par un premier message `init` (`createEngineWorker`) ; le Worker appelle
   `init({ module_or_path: module })`, une simple instanciation. Les Workers de calcul (une ou deux
   passes) et le Worker de la heatmap (§26.I) partagent ainsi la même compilation. Si la compilation
   échoue, chaque Worker compile sa propre copie, comme avant. Garder le Worker d'un calcul à l'autre
   a été écarté (sa mémoire resterait à la taille du plus gros calcul).
4. Le résultat repart par `POST /api/solver/{kind}/result`, avec le bail, et passe par la même
   écriture en base que le mode serveur (§26.D), dans le commit qui lève le verrou. Pour
   « Optimiser », la réponse indique la phase suivante (`next`), que le navigateur enchaîne sous le
   même bail.

**En mode client, le serveur ne calcule pas** (22 décembre 2026). L'interface détourne les trois RPC
de lancement (`rpc_start_course_placement`, `rpc_start_classroom_assignment`, `rpc_start_optimize`)
vers le navigateur (`solver.ts::rpcOverride`) ; une requête forgée qui les appellerait directement
est refusée (`400`) par leur point de passage commun, `executor.py::request_solve`, avant toute
écriture. Sans ce refus, une instance réglée en mode client pour épargner son serveur (instance de
démonstration publique, §27.I) calculerait quand même pour qui le demande à
la main.

**Le calcul dans le navigateur prend le verrou de la base** (2026-12-29, §9.K ; jusque-là, il n'en
prenait aucun, pour qu'un onglet fermé en plein calcul ne bloque personne — au prix d'un résultat
écrit par-dessus les modifications faites pendant le calcul). Le bail renouvelé toutes les 60 s, à
expiration paresseuse, et la demande envoyée à la fermeture de la page (`sendBeacon`) limitent le
blocage d'un onglet disparu à 3 minutes au plus, et seulement si quelqu'un a besoin de la base.

**Fermeture et reprise** (2026-12-29, §9.K, points 7 et 8) : tant que le calcul tourne, le navigateur
demande confirmation avant de fermer ou de rafraîchir la page. Si l'utilisateur confirme, le calcul
n'est pas perdu : le Worker l'a sauvegardé dans IndexedDB (quand le score progresse, au plus toutes
les 30 s), et à la réouverture — même après un redémarrage du navigateur — l'application propose de
le reprendre, si personne n'a modifié la grille entre-temps. La boucle repart alors du `Schedule`
sauvegardé, avec le budget restant.

**Mise en veille** (2026-12-23, [plan_pwa_mobile.md](../archive/plan_pwa_mobile.md), « Hors lots ») : une veille
du poste suspend la page et son Worker, donc le calcul. `useClientSolve.ts` prend un verrou d'écran
(*Screen Wake Lock API*, `composables/useScreenWakeLock.ts`) pour toute la durée d'un calcul, sur tous
les appareils, et le rend dans le `finally` de chaque point d'entrée (fin, arrêt, échec). Le
navigateur relâche ce verrou dès que la page est masquée : le composable le reprend au retour sur la
page (`visibilitychange`) tant qu'il est tenu, et rend un verrou accordé après coup. Sans prise en
charge, il est sans effet. `SolverProgressOverlay.vue` affiche un bandeau (« gardez cet onglet
ouvert et l'ordinateur allumé », ou « ne quittez pas l'application » sur un appareil tactile,
`pointer: coarse`) tant que `clientSolveActive` est vrai. Tests : `useScreenWakeLock.test.ts`.

**Limites assumées** : le serveur ne connaît d'un calcul dans le navigateur que sa ligne de verrou
(auteur, bail) : pas de progression, pas d'entrée dans `SolverState` (le lanceur Windows ne peut que
prévenir avant un arrêt). Fermer l'onglet interrompt le calcul ; il ne peut reprendre que dans le
navigateur qui l'a lancé (la sauvegarde est locale), et seulement si personne n'a écrit entre-temps.
Le contenu du résultat n'est pas revérifié. Les endpoints `/api/solver/*`
sont toujours SolverForge.

Le binaire WASM est servi par le backend avec un cache d'un an (nom de fichier versionné), voir
§23.C.

### I. Heatmap et score détaillé, selon le moteur

- **Heatmap** (aide au placement, §13) :
  - en mode serveur avec SolverForge, `heatmap_for_course` (Rust) évalue chaque créneau candidat
    en un seul appel ; le score de chaque règle y est suivi en incrémental, raisons comprises
    (§26.O) ;
  - en mode client, la même fonction Rust tourne dans un Worker dédié
    (`workers/heatmap.worker.js` et `useLocalHeatmap.ts`, module frontend `timetable_solver`), en scoring
    **incrémental** (`ScoreDirector`, environ 2,7 s ramenées à 1 s) et avec un cache local ; ce
    Worker, gardé pour toute la page, reçoit le moteur déjà compilé par la page (`wasmModule.ts`,
    §26.H), le même que les Workers de calcul ;
  - le hook Java (`timefold_engine/java_heatmap_hook/`) ne sert plus qu'au moteur Timefold.
- **Score détaillé** (badge de la grille et alertes après une modification à la main) :
  - en mode serveur, `GET /api/solver/score` passe par `resolve_engine` comme le reste.
    SolverForge le calcule avec `score_course_placement` ; le détail par contrainte est trié de la
    plus grave à la moins grave, sans les contraintes non déclenchées ;
  - en mode client (2026-12-29, audit d'architecture
    [BACK-1](../archive/audit_architecture.md#back-1)), le score passe **aussi par le Worker de la heatmap** :
    plus aucune requête de score au serveur à chaque glisser-déposer (environ 10 000 requêtes SQL
    et 2,5 s de calcul serveur évitées par dépôt). Le branchement `fetchScore` (`solver.ts`)
    choisit la source selon le mode, comme `fetchHeatmap` ; le Worker reçoit un message `score`
    à côté de `heatmap`, sur le même `Schedule` en cache et les mêmes surcharges ;
  - **un seul code de score pour les deux chemins** :
    `klepsydrix_solver_core::course_placement::score::score_detail` (un `analyze()`, détail
    agrégé par nom de règle, les doublons de nom sommés), appelé par `score_course_placement`
    (serveur) et par `course_placement_score` (WASM). Le score du mode client est donc identique,
    par construction, à celui du serveur ;
  - les surcharges sont appliquées par la même fonction que la heatmap
    (`heatmap::apply_overrides`). La place surchargée y devient aussi la place « d'origine »
    (`original_timeslot_idx`, `original_week_type_choice_idx`), comme sur le serveur, qui
    reconstruit le problème depuis la base : sans cela, un cours déplacé compterait localement
    pour « Minimize timetable disruption » (−1 soft) et pas sur le serveur ;
  - `scoreDetail.ts` met le détail brut du moteur dans la forme de la route serveur (`matches`
    sans les règles non déclenchées, de la plus grave à la moins grave, nom en dernier critère
    comme le tri Python) et **rédige le résumé de l'infobulle du badge avec `$gettext`**, dans les
    deux modes : il suit la langue de l'interface. Le résumé rédigé par le serveur n'est plus
    affiché ;
  - si le calcul local échoue (problème refusé, par exemple services de demi-pension non conformes
    à la grille, ou Worker en panne), `fetchScore` se replie sur la route serveur ;
  - l'outil `get_score` de l'assistant passe aussi par `fetchScore`.
- **Tenue du cache local** (heatmap et score). Chaque modification de la grille déclare son delta
  ou vide le cache (`timetable_base/timetable.ts`) :
  - delta (`courseMoved` : cours, créneau, semaine) : dépôt, retrait, échange de deux cours,
    inversion des semaines A et B, placement avec retrait des cours gênants, annulation d'un geste ;
  - vidage (`dataChanged`) : changement de durée (bords du cours, fenêtre de conflit, annulation
    d'un changement de durée — la durée entre dans des données dérivées du problème, poids
    pédagogique, présences sur les sites, hors du delta), vidage de la grille, modification d'un
    cours depuis la fiche T, tout rechargement de la grille (`loadData` : création et duplication
    de cours, fin d'un calcul, retour sur la grille), toute ressource enregistrée
    (`resource:mutated`, y compris les vœux peints dans `PreferenceGrid.vue`) et toute écriture
    concurrente (jeton d'écriture périmé) ;
  - le verrouillage ne touche pas le cache : le verrou ne fige le cours que pour le calcul
    automatique, il ne change pas le score ;
  - deux appels simultanés (le score au chargement de la grille, une heatmap demandée aussitôt)
    partagent une seule requête du problème ; un problème invalidé pendant sa requête sert à
    l'appel en cours, mais le Worker ne le garde pas (`cacheSchedule`) ;
  - un cache vidé se reconstruit par `GET /api/solver/COURSE_PLACEMENT/problem`, aussi coûteux
    aujourd'hui qu'un score serveur : ce coût n'est plus payé qu'après une modification sans
    delta. Tests : `scoreDetail.test.ts`, `solver.test.ts` (`fetchScore`),
    `useLocalHeatmap.test.ts`, `timetable.cache.test.ts`.

### J. Compilation du moteur

`backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh` compile :
- le module serveur pour la machine courante (`maturin develop`, installé dans le venv) ;
- un wheel pour une cible explicite (`--target`, par exemple `x86_64-pc-windows-msvc` via
  cargo-xwin pour la distribution Windows) ;
- le binaire WASM (`--wasm`, vers `frontend/src/modules/timetable_solver/wasm-solver/pkg/`,
  ignoré par git).

`install.sh` l'appelle (natif puis WASM). **Toujours en release** : en debug, une vraie résolution
peut planter (dépassement de pile), et un module serveur compilé en debug rend la heatmap
anormalement lente (plan, points 31 et 38).

---

### K. Ordre de construction : les cours les plus contraints d'abord (lot 3)

**Ce que fait la construction de chaque moteur** (vérifié dans leur code le 2026-12-27 : sources
Rust de `solverforge-solver` 0.32, classes compilées de `timefold-solver-core` 1.24.0 lues avec
`javap`) :

| | Ordre des cours | Créneau retenu pour chaque cours |
|---|---|---|
| SolverForge, `FirstFit` (notre réglage jusqu'au 2026-12-28) | ordre de la liste | **le premier** dont le score est strictement meilleur que « non placé » (`decision.rs::is_first_fit_improvement`), sans regarder les suivants |
| SolverForge, `CheapestInsertion` (notre réglage depuis le 2026-12-28, `domain.rs::course_placement_solver_config`) | ordre de la liste | **le meilleur** (`BestFitForager`) |
| Timefold, réglage par défaut (aucune phase déclarée : `ALLOCATE_ENTITY_FROM_QUEUE`) | ordre de la liste (aucun ordre de difficulté déclaré) | **le meilleur** : `DefaultConstructionHeuristicForager` en `NEVER`, score maximal sur tous les créneaux |

Même nom, sens différent : le « first » de `FirstFit` porte, chez SolverForge, sur le créneau ;
toutes les variantes de Timefold (`FIRST_FIT`, `FIRST_FIT_DECREASING`…) ne diffèrent que par
l'ordre de parcours et gardent le meilleur créneau. SolverForge offre aussi `FirstFitDecreasing`
(clé `construction_entity_order_key` sur la variable, ordre décroissant, recalculée en cours de
construction).

**`CheapestInsertion` adopté** (2026-12-28, après la correction de la recherche locale, § M) :
mesuré sur les quatre jeux, tous les cours retirés, il reproduit **au point près** la construction
de Timefold — même méthode — 30 à 70 fois plus vite. Construction (« dur / objectifs », durée) :

| Jeu | `FirstFit` | `CheapestInsertion` | Timefold |
|---|---|---|---|
| petit 1 | 0 / -2486, 0,5 s | 0 / -797, 1,0 s | 0 / -797, 32 s |
| petit 2 | -1 / -1883, 0,4 s | -1 / -498, 1,0 s | -1 / -498, 34 s |
| moyen 1 | -3 / -3649, 1,1 s | 0 / -1234, 2,6 s | 0 / -1234, 76 s |
| moyen 2 | -2 / -3460, 1,1 s | -2 / -987, 2,6 s | -2 / -987, 81 s |

La première solution faisable, celle que rend le « Placement automatique », a donc environ trois
fois moins de trous ; sur moyen 1, elle est faisable dès la fin de la construction. Au bout de 180 s
de recherche locale, l'écart se resserre et n'est pas concluant sur une mesure par jeu (+182 contre
+60, +118 contre +177, +117 contre -3, -1 / -186 contre 0 / -364).

**Le tri** (`course_placement_common.py::order_courses_for_construction`, appliqué en fin de
`gather_course_placement_data`, interrupteur `ORDER_COURSES_BY_DIFFICULTY`) : les cours du
problème sont rangés du plus contraint au moins contraint (`construction_order_key`) — nombre de
créneaux de début encore possibles (le cours tient dans la journée, aucune de ses ressources n'est
« Indisponible » pendant sa durée), puis durée décroissante, puis nombre de ressources
décroissant ; en gel souple, la sélection reste en tête. Trier la liste côté Python équivaut à une
clé `FirstFitDecreasing` fixe, et vaut pour les deux moteurs et pour le calcul dans le navigateur,
sans recompiler. Estimation volontairement simple (semaines A/B et périodes ignorées) : elle
ordonne, elle ne décide d'aucun placement.

**Mesures** (`backend/tools/bench_construction_order.py`, 2026-12-27, SolverForge, deux calculs par
variante et par jeu). Jeux générés : 6 ou 12 classes, 126 ou 252 cours de 1 h ou 2 h, 27 h par
classe sur 40 h ouvertes, enseignants à 18 h au plus avec une ou deux demi-journées
d'indisponibilité. Cours encore non placés en fin de calcul :

| Jeu | 15 s, sans tri | 15 s, avec tri | 90 s, sans tri | 90 s, avec tri |
|---|---|---|---|---|
| petit 1 | 82, 91 | 51, 58 | 0 (en 40 et 67 s) | 0 (en 46 et 47 s) |
| petit 2 | 70, 68 | 43, 52 | 2, 2 | 1, 1 |
| petit 3 | 71, 100 | 48, 51 | 1, 1 | 2, 2 |
| moyen 1 | 239, 239 | 238, 230 | 178, 170 | 152, 153 |
| moyen 2 | 245, 246 | 207, 206 | 217, 219 | 126, 138 |

**Décision : tri adopté** (activé par défaut). À temps égal, il laisse nettement moins de cours non
placés (25 à 40 % de moins sur les petits jeux, jusqu'à 40 % sur le moyen 2), sans être jamais
nettement moins bon ; les 464 tests du module passent avec lui. Le critère prévu — le temps jusqu'à
une première solution faisable — n'a pas pu trancher : un seul jeu en atteint une en 90 s (médiane
46 s avec tri, 53 s sans). Le score des objectifs ne se compare pas d'une variante à l'autre : plus
de cours placés, c'est aussi plus de pénalités de trous.

### L. Lenteur de la construction : les règles de matière partaient des cours (2026-12-28)

**Le symptôme** (constaté au lot 3, § K) : la construction de SolverForge ralentissait très fort
avec la taille du problème — 15 à 76 s pour 126 cours, pas terminée en 300 s pour 252 cours —
alors que le jeu de démonstration (50 cours) se construit en quelques centièmes de seconde.

**La cause.** 23 règles de matière (`subject_*` : incompatibles la même demi-journée, le même jour
ou deux jours de suite, pas consécutives, ordre dans la semaine, écart maximal, demi-journées
libres entre deux matières, ordre des cours de groupe, annulation de la règle par défaut « pas deux
fois le même jour ») formaient d'abord **toutes les paires de cours de même semaine** (ou de même
matière) — **tous les triplets** de cours d'une matière pour les quatre règles d'ordre des cours de
groupe « avant ou après » —, résolvaient leurs créneaux, et ne cherchaient qu'à la fin une règle de
matière correspondante, **même quand aucune n'est saisie**. Chaque créneau essayé pour un cours
créait ou supprimait ainsi des dizaines de lignes intermédiaires par règle. Les deux moteurs avaient
ce défaut ; Timefold l'atténuait un peu en indexant la paire sur la semaine.

**Comment on l'a trouvée.** Le profil `perf` (module compilé avec ses symboles) montrait presque
tout le temps dans la machinerie de jointure de `solverforge-scoring` (stockage des lignes, index),
mais l'attribution à une règle n'était pas fiable : le compilateur fusionne le code générique
identique, et `perf` ne sait pas remonter les chaînes d'appel avec des noms Rust aussi longs.
Une première piste — les règles de conflit deux à deux sans index sur le jour — n'a presque rien
changé (voir plus bas). La preuve est venue d'une mesure directe : sans ces 23 règles, 126 cours se
construisent en 0,3 s et 252 cours en 1 s.

**Le correctif : partir des règles, pas des cours** — dans les deux moteurs, motif déjà employé par
les règles entre cours (`course_to_course_*`) :
- Rust : macros `subject_rule_pairs!` (19 règles à deux cours) et `subject_group_triples!` (4 règles
  à trois cours), `constraints.rs` ; Timefold : `_subject_rule_courses`, `constraints.py`.
- Le flux part des lignes `ResourceConstraint` de type `"Subject"` qui ont le drapeau de la règle
  (et le bon caractère obligatoire ou facultatif), puis ne joint que les cours de leurs matières A ou
  B (`course_in_subject_rule`), puis l'autre cours, puis les créneaux.
- Les filtres finaux sont **inchangés** (anti-doublon `c1.id < c2.id` ou `!=` compris) : tout cours
  qu'une de ces règles compte porte la matière A ou B, donc les correspondances sont exactement les
  mêmes. Tests de parité des deux moteurs (`*_matches_rust_port`) au vert.
- Sans règle de matière, ces règles ne coûtent plus rien ; avec des règles, le coût se limite aux
  cours des matières visées. La règle par défaut « pas deux fois la même matière le même jour »
  (`subject_default_incompatible_same_day`, sans ligne de règle) garde sa forme : elle s'applique
  à toutes les matières.

**Suite, avec des règles saisies** (2026-12-28, lycée de démonstration, § 34) : partir des règles
ne suffisait pas quand des règles de matière existent sur des matières à plusieurs centaines de
cours (« pas de maths juste après l'EPS », « pas d'anglais juste avant le français ») — le lycée ne
plaçait que 85 de ses 318 cours en 300 s. Deux corrections, dans les deux moteurs, sans changer les
paires comptées :
- **classe commune dès la jointure** du second cours (`courses_match_rc_divisions`, déjà exigée par
  le filtre final de chaque règle) : plus de paires entre classes différentes ;
- **jointure indexée sur la matière** du second cours : il porte la matière partenaire du premier
  (`partner_subject` : B si le premier porte A, A sinon, A si A = B), au lieu d'un filtre sans
  index qui parcourait, à chaque essai de créneau, toutes les lignes « (règle, premier cours) » —
  32 % du temps au profil. Règles à trois cours : jointures indexées sur la matière commune.

Résultat : le lycée est placé, faisable, en 75 s ; la construction du jeu moyen (sans règle) reste
à 2,5 s.

**Au passage, index sur le jour des règles deux à deux** (`PlacedCourse`, `placed_courses!`,
`constraints.rs`) : les conflits de ressources (enseignant, personnel, élève détaché, classe, salle)
et les trois règles « cours consécutifs » comparaient chaque cours à tous les autres, non placés
compris, par une auto-jointure sans index. Ils projettent maintenant chaque cours placé en une
ligne qui porte son jour, puis apparient les lignes par jour (`.join(equal(...))` sur le flux
projeté), comme le `Joiners.equal(day_of_week)` de Timefold ; même score, gain propre faible.

**Contrôles.** Score incrémental comparé au recalcul complet sur 480 créneaux (carte de chaleur, qui
utilise le même `ScoreDirector` que la recherche locale) : aucun écart.

**Mesures** (2026-12-28, jeux du § K, tous les cours retirés, 180 s par calcul ; « construction » :
fin de la phase de construction, où chaque cours a été **essayé** — le moteur peut en laisser un
sans créneau si tous ses créneaux créeraient un conflit ; score final « dur / objectifs », un cours
non placé = -1 dur, un conflit = -1000, objectifs = surtout -1 par minute de trou hebdomadaire des
classes et des enseignants, +1 par paire de cours bout à bout) :

| Jeu | Timefold avant | Timefold après | SolverForge avant | SolverForge après |
|---|---|---|---|---|
| petit 1 (126 cours), construction | 82 s | 32 s | 15 à 29 s | **0,4 s** |
| petit 2 (126 cours), construction | 69 s | 34 s | 18 à 76 s | **0,6 s** |
| moyen 1 (252 cours), construction | non finie (231 cours placés) | 76 s | non finie | **1,0 s** |
| moyen 2 (252 cours), construction | non finie (235 cours placés) | 81 s | non finie | **1,0 s** |
| petit 1, score à 180 s | 0 / -738 | 0 / -714 | 0 / -2486 | 0 / -2486 |
| petit 2, score à 180 s | -1 / -437 | -1 / -437 | -1 / -1883 | -1 / -1883 |
| moyen 1, score à 180 s | -2020 / -1391 | **0 / -1144** | -10 / -3238 | -3 / -3649 |
| moyen 2, score à 180 s | -1017 / -772 | -2 / -927 | -10 / -2868 | -2 / -3460 |

Timefold évalue 2,5 fois plus de coups par seconde (environ 125 → 320 sur 126 cours, 105 → 260 sur
252 cours).

**Nouveau constat ouvert : la recherche locale de SolverForge n'améliore rien.** Sur ces jeux, le
score final de SolverForge est exactement celui de sa construction : 0 / -2486 sur le petit 1, que
le calcul dure 30 ou 180 s, avec ou sans arrêt « sans amélioration ». Pourtant, sur cette
solution, 30 cours sur 126 gagneraient à être déplacés seuls (jusqu'à 243 points d'objectifs,
d'après la carte de chaleur). Timefold, qui garde le meilleur créneau à la construction (§ K) et
dont la recherche locale progresse, finit trois fois meilleur sur les objectifs. Le calcul
incrémental étant juste (contrôle ci-dessus), la piste est la recherche locale de SolverForge
elle-même : sélecteurs de coups, acceptation, ou phases réellement exécutées. Voir `roadmap.md`.

Conséquence directe sur le menu **« Optimisation »** (`optimize_pipeline_solver.py`, recherche
locale seule depuis l'emploi du temps en place) : sur le petit 1 placé (0 / -2486), SolverForge
s'arrête au bout des 30 s « sans amélioration » sans avoir rien changé, quand Timefold descend à
0 / -2229 en 60 s. Le « Placement automatique » (arrêt à la 1re solution faisable) en souffre
aussi, de deux façons : la solution rendue a la qualité de la construction `FirstFit` (trois fois
plus de trous que celle de Timefold), et un cours laissé non placé par la construction n'est jamais
rattrapé — le calcul tourne alors jusqu'au plafond de 300 s pour rien (moyen 1 : 3 cours).
Corrigé le même jour, voir § M.

### M. Recherche locale de SolverForge : réglage explicite (2026-12-28)

**Diagnostic** (télémétrie `SolverTelemetry` du crate, lue par un petit programme d'essai qui
résout un problème JSON au format navigateur) : sur 15 s d'optimisation de 126 cours placés,
62 000 coups évalués, 30 000 pas… et **aucun** qui améliore la meilleure solution. Deux causes :
- **Des coups de semaine sans effet.** La variable `week_type_choice_idx` admet `None`
  (`allows_unassigned`, ajouté au portage pour qu'une construction arrêtée tôt ne fasse pas paniquer
  le crate) : pour un cours hebdomadaire, « W » et « non choisi » (que `week_type()` lit comme
  « W ») étaient deux valeurs légales de même score. La recherche locale acceptait ces bascules
  comme des pas neutres — jusqu'à 25 000 pas sur 30 000. Timefold n'a pas ce défaut : sa variable
  de semaine n'admet pas de valeur vide et sa plage ne contient que « W ».
- **La recherche locale par défaut du crate**, choisie d'après la forme du modèle : recuit simulé,
  toutes les familles de coups (dont les échanges de semaine). Même sans les coups de semaine, elle
  progressait à peine (-2486 → -2366), là où l'acceptation tardive descend à quelques centaines.

**Correctif** (`domain.rs`) :
- Un cours à semaine unique n'expose plus de choix : plage `week_type_choices` vide et variable à
  `None` (`impl From<CourseInput> for Course`, même règle dans `heatmap.rs::apply_overrides`). La
  semaine rendue ne change pas : `week_type()` lit `None` comme la seule semaine possible, et
  `parse_course_placement_solution` (chemin navigateur) applique la même règle.
- Recherche locale toujours explicite (`COURSE_PLACEMENT_LOCAL_SEARCH_TOML`, auparavant seulement
  avec un arrêt « sans amélioration ») : acceptation tardive (400), chaque pas retenant le meilleur
  de **4** coups acceptés, coups « déplacer un cours », « échanger deux créneaux », « changer la
  semaine » (cours de quinzaine).
- **Passe souple du gel** (des cours portent `move_penalized`) : recuit simulé, mêmes coups. Placer
  la sélection y exige souvent un pas qui dégrade d'abord le score (déplacer un cours gelé), que
  l'acceptation tardive refuse sur un palier.

**Choix du réglage** (programme d'essai ; « quinzaines » et « gel souple » : les cas de
`test_placement_scope.py` ; optimisation : 126 cours placés à 0 / -2486, 30 s ; placement : 252
cours, 180 s) :

| Réglage | Quinzaines | Gel souple | Optimisation | Placement |
|---|---|---|---|---|
| Défaut du crate (recuit simulé, tous les coups) | — | réussi | -2486 | -3 / -3649 |
| Acceptation tardive, premier coup accepté | échec | échec | -309 | 0 / +58 |
| Acceptation tardive, premier coup qui améliore | réussi | échec | -68 | 0 / -374 |
| Acceptation tardive, meilleur de 50 | réussi | échec | -128 | -1 / -439 |
| **Acceptation tardive, meilleur de 4 (retenu)** | **réussi (5/5)** | échec | **-250** | **0 / +63** |
| Recuit simulé, meilleur de 4 (retenu pour la passe souple) | réussi | **réussi (5/5)** | -2457 | — |

« Premier coup accepté » se laisse piéger par les changements de semaine neutres d'un cours de
quinzaine pas encore placé ; « premier coup qui améliore » balaie tout le voisinage à chaque pas
sur un palier, d'où quatre fois moins de pas sur 252 cours.

**Résultat** (même campagne qu'au § L : tous les cours retirés, 180 s, une mesure par jeu ; score
« dur / objectifs » ; Timefold inchangé depuis le § L ; construction encore en `FirstFit`, passée
ensuite en `CheapestInsertion`, voir § K) :

| Jeu | SolverForge avant | SolverForge corrigé | Timefold |
|---|---|---|---|
| petit 1 (126 cours) | 0 / -2486 | **0 / +120** (faisable dès 0,4 s) | 0 / -714 |
| petit 2 (126 cours) | -1 / -1883 | **0 / +120** (faisable à 13 s) | -1 / -437 |
| moyen 1 (252 cours) | -3 / -3649 | -2 / -126 | 0 / -1144 |
| moyen 2 (252 cours) | -2 / -3460 | **0 / -182** (faisable à 44 s) | -2 / -927 |

Les objectifs deviennent positifs quand les bonus des cours bout à bout dépassent les trous
restants. La recherche a sa part de hasard : sur moyen 1, un essai précédent avec le même réglage
avait tout placé (0 / +63). Optimisation de 126 cours placés (menu « Optimisation », 30 s) :
-2486 → -250, quand Timefold atteint -2229 en 60 s.

**Test de non-régression** : `test_solverforge_optimisation_improves_a_placed_timetable`
(`test_solver.py`) — trois cours d'un enseignant séparés par des trous, déjà placés ;
l'optimisation doit les remettre bout à bout et garder la semaine « W ».

### N. Suivi d'un calcul : chiffres métier et bilan (2026-12-29)

Fonctionnel : spec.md, « Suivre un calcul, puis son bilan » ; maquettes dans `specs/archive/overlay_calcul/`.
L'écran de calcul ne montre plus de score `H/M/S` mais des chiffres métier, calculés **par le cœur
Rust**, la même fonction pour le serveur et pour le navigateur.

**Mesure** (`klepsydrix_solver_core`) : `course_placement::quality::progress_metrics(&Schedule)` et
`classroom_assignment::progress::progress_metrics(&Schedule)` rendent un `ProgressMetrics` :
cours à placer (non épinglés) et figés (épinglés), placés, en conflit, et pour le placement des cours
les trous moyens par enseignant et par élève et les cours sur un créneau à éviter.
- **En conflit** : même méthode que `placement_issues` (§28.Q) — on retire chaque cours placé et on
  regarde si le score dur s'améliore —, sans le détail par contrainte. Sautée quand le score dur ne
  compte que des cours non placés.
- **Trous** : `timetable_quality`, la fonction du tableau de bord, sur les profils d'élèves portés
  par le `Schedule` lui-même (`quality_profiles`, champ simple, `serde(default)`, rempli par
  `_build_course_placement_problem_for_solve` — le `build_problem` du moteur, pas celui du score ni
  de l'aide au placement, qui n'en ont pas besoin — à partir de `timetable_quality.student_profiles`,
  avec l'effectif de chaque profil pour la moyenne pondérée). Les deux chemins les ont donc sans paramètre de plus :
  le JSON de `GET /api/solver/COURSE_PLACEMENT/problem` les contient.
- **Créneaux à éviter** : nombre de correspondances de la contrainte `Resource preference
  undesirable`, lu sur le même `ScoreDirector`.

**Serveur.** `solve_course_placement` et `solve_classroom_assignment` (PyO3) prennent un rappel
`on_metrics(dict)` : appelé sur l'état de départ, puis au plus toutes les 2 s sur une nouvelle
meilleure solution, et sur la solution finale ; la mesure tourne GIL relâché. `SolverEngine.run_solve`
le reçoit en argument nommé facultatif (`on_metrics=None`) : l'adaptateur Timefold l'ignore, d'où un
écran sans chiffres avec ce moteur. `SolverState` garde la première mesure de la phase
(`initial_metrics`) et la dernière (`metrics`), l'instant de la dernière amélioration, la règle d'arrêt
de la phase (`TerminationPolicy` : plafond, arrêt sans amélioration, arrêt à la première solution
faisable), et, une fois le calcul fini, un **bilan** (`report` : nature, issue, durée, mesures) qui
survit au retour au repos jusqu'au calcul suivant. `/status` expose le tout. Processus de calcul
(`server_calculations: process`) : un événement `metrics` de plus dans le tube.

**Tests** : Rust `progress_metrics_*` (`course_placement/solve_tests.rs`,
`classroom_assignment/solve_tests.rs`) ; Python `test_solve_reports_progress_metrics_with_dashboard_gaps`
et `test_solver_state_keeps_metrics_and_a_report_after_the_job` (`test_timetable_quality.py`) ;
interface `progress.test.ts`, `solver.tracking.test.ts`.

**Navigateur.** Le Web Worker appelle `course_placement_progress_metrics` /
`classroom_assignment_progress_metrics` (WASM) avant le premier paquet puis après chaque paquet, et
les joint au message de progression ; le bilan est fait localement.

**Interface** (`SolverProgressOverlay.vue`, avec `SolverProgressBar.vue`, `SolverQualityTable.vue`
et la mise en forme de `progress.ts`) : une carte au centre d'un voile gris foncé
(`--color-overlay-strong`, plus sombre que celui des modales : l'application est inutilisable
pendant le calcul), sans flou (§30, R3). L'onglet qui suivait un calcul serveur
affiche le bilan à la transition « en cours → au repos » de `/status` ; un calcul dans le navigateur
le construit à sa fin. Le lien « Voir les N cours non placés » ouvre l'écran `courses_list_tab`
filtré sur `timeslot_id = null` et `parent_id = null` (`IS NULL` ; `false` serait comparé à 0).
Depuis le 2026-12-29 (§9.K), le voile n'apparaît que chez l'auteur du calcul ; les autres voient le
bandeau `SolverRunningBanner.vue`. Un calcul navigateur interrompu (bail repris, moteur refusé) a
l'issue `interrupted` : « Calcul interrompu », le message du serveur, sans chiffres de phase. Un
résultat qui attend le retour du réseau le dit dans la carte (`solverNotice`).

### O. Carte de chaleur : les raisons aussi en incrémental (2027-01-01)

**Constat.** Sur la démonstration (710 cours de premier niveau, dont 467 placés), la carte de
chaleur d'un cours prenait **8,1 s** au serveur (médiane de 28 cours, machine au repos), dont 7,6 s
dans `heatmap_for_course`. Le score de chaque créneau était bien incrémental (`ScoreDirector`), mais
les **raisons** (le détail par règle d'un créneau pénalisé) passaient par
`constraint_match_totals()`, qui réévalue toutes les règles à partir de rien, et compte en plus
leurs correspondances. Sur une vraie base, presque chaque créneau dégrade au moins un objectif : ce
recalcul tombait pour ~108 créneaux sur 108. Sur une grille vide, il tombait rarement, d'où 1,2 s
seulement, ce qui avait masqué le défaut.

**Correctif.** `constraints.rs::constraint_list()` donne les mêmes règles que `define_constraints`,
dans le même ordre, mais chacune à part (`Box<dyn IncrementalConstraint>`) ; le test Rust
`constraint_list_matches_define_constraints` vérifie que les deux listes ont les mêmes noms, dans le
même ordre. La carte (`heatmap.rs`, `PerConstraintScores`) suit chaque règle avec ses propres
`on_retract` / `on_insert`, la séquence même de `ScoreDirector::do_change` : le score de chaque
règle est connu après chaque déplacement, le total est leur somme, les raisons leur écart au score
du cours non placé. Mêmes chiffres par construction : le contrat d'`IncrementalConstraint` impose
qu'`initialize` plus les deltas égalent `evaluate`, ce que lisait `constraint_match_totals()`.
Le recalcul de la solution n'est pas touché : seule la carte change, serveur et navigateur (même
fonction, binaire WebAssembly recompilé).

Côté Python, la collecte des sites (`sites_collection.py::gather_sites_data`, spec.md BR-007) relisait
les classes et parties de chaque cours pour chaque classe ou profil d'élèves (212 × 710 cours) :
elle les lit maintenant une fois par cours. Cette collecte sert à chaque construction du problème,
calcul compris : 1,4 s → 0,5 s sur la démonstration (mesuré sous profileur, qui grossit le temps du Python).

**Contrôles.** 28 cartes de la démonstration (cours placés, non placés et composés), figées avant le
changement à partir du code commité, puis recalculées après : **identiques** (créneaux, deltas des
trois niveaux, raisons). Données du problème (`gather_course_placement_data`) identiques octet pour
octet avant et après. Tests Rust du cœur, tests Python du module `timetable_solver` (dont la parité
du score entre le navigateur et le serveur).

**Mesures** (démonstration, serveur, médiane de 28 cours) :

| | Avant | Après |
|---|---|---|
| carte de chaleur d'un cours, total | 8,1 s | **0,73 s** |
| dont `heatmap_for_course` (Rust) | 7,6 s | 0,27 s |
| dont collecte des sites (Python, sous profileur) | 1,4 s | 0,5 s |

Le reste (≈ 0,45 s, hors profileur) est la relecture de la base par `gather_course_placement_data` à chaque appel.


### P. Calcul par séance, étape 1 : trous justes, réservation inchangée (2027-01-01)

Lot 3 bis de `specs/proposition_decomposition_cours.md`, découpé en trois étapes (figure 8 de la
proposition) ; celle-ci est la première. Le moteur ne place que les cours de premier niveau et
réserve chaque ressource d'un cours composé sur **tout son bloc** : cette réservation ne change pas
(règles de conflit, règles de charge, demi-pension, sites, contrôle d'intégrité
`validate_placement_conflicts`). Seuls les **trous** se comptent désormais séance par séance : une
ressource qui n'a cours que pendant une partie du bloc attend le reste du temps.

**Collecte** (`occupancy_collection.py`, sur le modèle de `sites_collection.py`) : pour chaque cours
de premier niveau dont au moins une séance ne couvre pas tout le bloc toutes les semaines (décalage,
durée plus courte, ou semaine A/B dans un cours hebdomadaire), des **plages** relatives au début du
cours :

- `teacher_segments` : par enseignant, les séances qui le portent. Un enseignant qu'aucune séance ne
  porte (cours pas entièrement décomposé) n'en a pas : il garde le bloc entier ;
- `audience_segments` : par séance, son public — toutes les classes touchées (directes, par les
  parties et par les groupes), les classes entières, et les parties de classe (même calcul que
  `CourseData.class_part_ids`).

Semaine d'une plage : celle de la séance si elle est A ou B dans un cours hebdomadaire, sinon `""`
(la semaine du cours, choisie par le calcul pour une quinzaine). Un cours simple, et un cours composé
« côte à côte » sur tout le bloc, n'ont aucune plage : rien ne change pour eux, ni en score ni en
temps de calcul.

**Moteurs.** Les plages voyagent à plat (`occupancy`, paramètre facultatif des fonctions PyO3 et champ
du bundle JSON du navigateur ; `OccupancySegmentInput` → `Course::teacher_segments` /
`audience_segments`, `impl From<ScheduleInput> for Schedule`). Les quatre règles de trous
(`Division/Teacher gap minimization/tolerance`) rassemblent, pour chaque cours, les lignes de la
ressource — ses plages si elle en a, sinon le bloc entier (`teacher_gap_rows`, `division_gap_rows`,
`constraints.rs`) — puis le calcul du trou (`weekly_gap_minutes_of_with_half_board`) est inchangé.
Chaque cours fournit au collecteur un `GapRows` : `One` (le bloc entier, sans allocation de plus
qu'avant, pour tout cours sans plage) ou `Many` (ses plages). Une première version rendait toujours
une liste : le jeu moyen, sans aucun cours composé, y perdait 13 % (SolverForge) à 18 % (Timefold) ;
le raccourci l'a ramené au niveau d'avant (voir les mesures ci-dessous).
Timefold fait de même (`_gap_rows`, listes à plat `teacher_segments` / `division_segments` sur
`PlanningCourse`, la règle de classe lisant les séances qui touchent la classe). Statistiques
(`quality.rs`, tableau de bord, suivi d'un calcul) : mêmes lignes pour les enseignants ; pour un
profil d'élèves, les séances de sa classe entière ou de l'une de ses parties (`profile_gap_rows`).
La carte de chaleur lit les mêmes règles : rien à y faire.

**Assistant.** La succession seule (« Les unes en dessous des autres ») devient le mode 10
(`CompositionModes.SUCCESSION_MODE`, `_mode_10`) : une séance par ligne, à la suite, la durée
partagée en heures de grille ; un bandeau (nœud `alert`, désormais accepté par `GenericWizard`)
prévient que chaque ressource reste réservée sur tout le bloc.

**Contrôles** : `test_per_session_gaps.py` (trous d'enseignants et de classes des deux ordres d'une
succession, accord des deux moteurs, collecte, statistiques), `test_composition_wizard.py` (mode
10), parité du score entre le navigateur et le serveur.

**Mesures** (banc `bench_per_session_occupancy.py`, protocole et chiffres dans la proposition, lot
3 bis) : aucun changement de score ; jeux synthétiques sans dégradation mesurable ; démonstration +3 %
sur le placement automatique « existant » de SolverForge (27,3 → 28,2 s), le reste dans le bruit ;
carte de chaleur et statistiques inchangées.

### Q. Liaison Python : PyO3 0.22 → 0.30 (2027-01-01)

**Pourquoi.** La première publication (« Publier une version », `release.yml`) a échoué sur le runner
`ubuntu-latest`, passé à Ubuntu 26.04 : son `python3` est le 3.14, et PyO3 0.22 s'arrête au 3.13
(`the configured Python interpreter version (3.14) is newer than PyO3's maximum supported version`).
Une installation par `install.sh` sur une Ubuntu 26.04 neuve échouait de la même façon. La CI ne le
voyait pas : elle impose Python 3.12 (`actions/setup-python`). PyO3 0.30.1 accepte Python 3.11 à
3.15 et corrige les trois avis de sécurité de la 0.22 (RUSTSEC-2025-0020, RUSTSEC-2026-0177,
GHSA-36hh-v3qg-5jq4), retirés de `security/exceptions.yaml`. Toutes les autres dépendances Python
verrouillées s'installent sous 3.14 (paquets précompilés, sauf `odfpy`, en Python pur).

**Changements** (`klepsydrix_solver_py` seulement, le cœur n'a pas de PyO3) : `PyObject` →
`Py<PyAny>` (alias déprécié en 0.26), `Python::allow_threads` → `Python::detach` (renommé en 0.26).
Les `#[derive(FromPyObject)]` par attribut, `#[pyo3(attribute("type"))]` et la classe `SolveHandle`
passent tels quels. Depuis la 0.29, PyO3 lie en `raw-dylib` sous Windows : l'option
`generate-import-lib` de la compilation croisée Linux → Windows n'a plus d'effet et a été retirée
(`klepsydrix_solver_py/Cargo.toml`) ; `maturin build -i <version>` reste nécessaire (§ J,
`build_solverforge.sh`). Depuis la 0.28, un module PyO3 se déclare compatible avec le Python sans
GIL ; sans effet sur le CPython habituel (3.12 du développement, 3.14 d'Ubuntu 26.04).

**Version des règles.** `RULES_VERSION` (§ 9.K) prend l'empreinte du `Cargo.lock` : le changer impose
de recompiler aussi le binaire WASM (`build_solverforge.sh --wasm`, que lance `install.sh`), sinon
`test_wasm_score_parity.py` échoue et le serveur refuse les calculs faits dans le navigateur.

**Version de Python des paquets.** Les paquets `.deb` et Windows embarquent un CPython autonome de la
version mineure du venv qu'`install.sh` crée avec le `python3` du runner. Les `.deb` étaient déjà
construits sur `ubuntu-24.04` (glibc plus ancienne) ; la compilation Windows, sur `ubuntu-latest`, est
désormais fixée elle aussi sur `ubuntu-24.04` (`windows-package.yml`) : ses dépendances
(`desktop/requirements-windows.txt`) sont verrouillées pour Python 3.12. Les deux paquets restent
donc en 3.12 ; le job `prepare` de `release.yml` (tests sur machine neuve) tourne, lui, en 3.14.

**Contrôles.** Tests de `timetable_solver` (539, dont la parité du score entre navigateur et serveur)
verts ; `cargo audit` sans avis ; roue `cp314` construite (`maturin build -i python3.14`), chargée
dans un venv 3.14 neuf : même `RULES_VERSION`, mêmes réponses des fonctions utilitaires qu'en 3.12.

**Mesures** (banc `bench_per_session_occupancy.py`, protocole du lot 3 bis, SolverForge seul,
médianes de 3 calculs, machine au repos ; « avant » = PyO3 0.22 au commit `e0f1a542`) :

| Jeu | Scénario | Avant (s) | Après (s) |
|---|---|---|---|
| démonstration (710 cours) | existant, jusqu'à faisable | 26,8 | 25,8 |
| démonstration | à partir de rien, jusqu'à faisable | 64,9 | 60,4 |
| petit (126 cours) | à partir de rien | 1,02 | 0,94 |
| moyen (252 cours) | à partir de rien | 2,55 | 2,44 |
| démonstration | carte de chaleur d'un cours (ms) | 777 | 691 |
| démonstration | statistiques de qualité (ms) | 598 | 565 |

Mêmes scores (dur, objectifs) sur tous les scénarios jusqu'à faisable. Seuil fixé avant le travail :
pas plus de 5 % de dégradation ; respecté. Le léger gain est à lire comme du bruit : les autres
programmes occupaient 0,5 cœur pendant la mesure « avant », 0,1 pendant la mesure « après ». Une
première mesure « après », faite pendant qu'une autre tâche chargeait la machine (1,2 cœur), donnait
30,7 s sur « existant » ; elle a été refaite au calme.
