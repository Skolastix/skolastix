[Architecture technique](../architecture.md) › § 9

## 9. Stratégie de Test et Prévention des Régressions (Moteurs & Core)

Les tests des moteurs vivent dans `backend/app/modules/timetable_solver/tests/test_solver.py` (environ 200 tests), complétés par
`test_api.py` pour les routes et par les tests Rust du crate `klepsydrix_solver_core`.

### A. Isolation Totale en Mémoire Vive (SQLite RAM)
Pour éliminer les effets de bord et garantir des temps d'exécution extrêmement rapides, les tests n'utilisent pas la base de données physique.
* Une base de données **SQLite en mémoire** (`sqlite:///:memory:`) est instanciée à chaque test.
* Une fixture pytest (`db_session`) s'occupe de créer les tables à blanc, d'injecter les données de socle obligatoires (structure de l'établissement, matières, disciplines) et de purger intégralement la mémoire après chaque exécution.

### B. Ce que vérifient les tests des moteurs
* **Règles métier, de bout en bout** : insertion d'objets ORM (`Teacher`, `ResourceConstraint`, `Course`…), résolution par le point d'entrée réel, puis assertions sur ce qui a été écrit en base (aucun chevauchement de professeur ou de classe, sous-groupes incompatibles jamais en parallèle, semaines A/B qui coexistent, vœux respectés…).
* **Tests différentiels Rust / Timefold** : pour chaque contrainte portée, le même scénario est évalué par les deux moteurs (`score_course_placement` côté Rust, `explain_timetable_score` ou la heatmap côté Timefold), qui doivent donner le même impact. Idem pour les adaptateurs complets (`test_solverforge_explain_matches_timefold_explain`, `test_solverforge_heatmap_matches_timefold_heatmap`). C'est ce qui garantit que les deux moteurs appliquent les mêmes règles.
* **Hiérarchie du score** : par exemple, un vœu (medium) l'emporte toujours sur la stabilité (soft, simple départage, §26.G).

### C. Timefold optionnel dans les tests
Timefold n'est installé qu'avec `./install.sh --with-timefold`. Sans lui, les tests qui en ont besoin sont marqués « skipped » par `backend/conftest.py` au lieu d'échouer, et seulement si Timefold est réellement absent : là où il est installé, aucun échec n'est masqué. Les imports de Timefold dans les tests sont donc paresseux (dans les tests qui l'utilisent, jamais en tête de fichier).

### C bis. Tests de bout en bout du placement : sur SolverForge
Les tests de règles métier du placement automatique (`test_solver.py`, utilitaire
`_solve_course_placement` : objets ORM → `build_problem` → `run_solve` → `write_back` → assertions
sur la base) tournent sur **SolverForge**, le moteur par défaut. Ils passaient auparavant par
l'adaptateur Timefold, importé en dur : sans Timefold, comme dans l'Action « Publier une version »
(`./install.sh` seul), ils étaient tous ignorés, et les règles du moteur réellement livré n'étaient
pas vérifiées de bout en bout. Timefold reste couvert par les tests différentiels (§9.B).

Le budget est celui de conftest.py (`time_limit_seconds` = 2 s, `unimproved_time_limit_seconds`),
pas l'arrêt à la 1re solution faisable de la production : celui-ci couperait la recherche locale
des tests qui vérifient l'optimisation des vœux (par exemple
`test_solver_preference_overrides_stability`, dont le cours est déjà placé au départ).

*Leçon du passage* : sur Timefold, ce budget de 2 s englobait la phase de construction (§12.A), que
les contraintes Python évaluées par JPype (environ 300 coups par seconde) rendaient longue de 1 à
2 s pour 12 cours. Sous charge, elle était interrompue (« DefaultConstructionHeuristicPhase terminated
early ») et les derniers cours restaient non placés : `test_course_to_course_constraints` échouait
par intermittence sans que le moteur ni la contrainte soient en cause. SolverForge construit le
même problème en une fraction de ce budget.

### D. Comparer les deux moteurs
`python -m backend.tools.compare_solver_engines` résout plusieurs fois le même jeu de données (synthétique, ou la base de démonstration avec `--real-demo-data`) avec les deux moteurs, à budget égal, et affiche temps et scores (hard, medium, soft) côte à côte. Il exige Timefold. Résultats de référence : §26.F. Outil de développement, il vit dans `backend/tools/`, hors de `backend/app` : jamais livré, sans exclusion à écrire dans les scripts de paquetage (audit MOD-4).

### E. Mesure de couverture
Possible avec `coverage.py` et `pytest-cov` (non installé par défaut). Les anciens chiffres (88 % du backend, 98 % de `constraints.py`) datent de l'époque où Timefold était le seul moteur et ne sont plus à jour.

> [!NOTE]
> **Limite technique de mesure JPype (JVM/Python)** : les petits segments Python appelés depuis les threads de la JVM (callbacks de Timefold) ne sont pas toujours tracés par `coverage.py` (`sys.settrace`), bien qu'ils soient exécutés et testés.

### F. Fichiers de crash JVM (`hs_err_pid*.log`) redirigés vers `logs/log_jvm/`

Timefold démarre la JVM (via JPype) implicitement, au premier `ensure_init()` réellement atteint —
vérifié empiriquement : `import timefold.solver`/`timefold.solver.config` seuls ne la démarrent
PAS (aucun appel Java à ce stade, uniquement des classes Python pures/énumérations), seul le
`ensure_init()` explicite en tête de `constraints.py` (juste avant le premier VRAI import Java,
`from ai.timefold... import HardSoftLongScore`) le fait. Sans configuration explicite, la JVM écrit
un `hs_err_pid<N>.log` en cas de crash natif (rare — jamais observé en usage normal, mais un bug de
la JVM elle-même ou de l'intégration Java expérimentale de la heatmap, § ci-dessus, resterait
possible) dans le répertoire COURANT du process — la racine du dépôt, puisque `start_services.sh`
lance uvicorn sans `cd` préalable dans `backend/` — jamais nettoyé automatiquement.

**Corrigé** : `constraints.py` appelle explicitement `timefold.solver.init(get_default_jvm_path(),
"-XX:ErrorFile=<repo_root>/logs/log_jvm/hs_err_pid%p.log", "-Xmx<timetable_solver.jvm_max_heap_mb>m")` AVANT le
premier `ensure_init()` (qui lève `RuntimeError` si appelé après coup, si la JVM est déjà démarrée —
d'où l'obligation de le poser strictement avant). `<repo_root>` est calculé depuis `Path(__file__)`
(pas depuis le `cwd` du process) — fiable quel que soit le répertoire d'où le backend est lancé.
Vérifié en conditions réelles (pas seulement supposé) : `ManagementFactory.getRuntimeMXBean().
getInputArguments()` côté Java confirme bien `-XX:ErrorFile=.../logs/log_jvm/hs_err_pid%p.log` et
`-Xmx2048m` (valeur par défaut) une fois la JVM démarrée. Le répertoire `logs/log_jvm/` est créé à la
volée (`Path.mkdir(parents=True, exist_ok=True)`) ; son contenu (`*.log`) est déjà couvert par la règle `*.log` du
`.gitignore` racine, aucune entrée dédiée nécessaire. Le `-Xmx` (`timetable_solver.jvm_max_heap_mb`,
défaut 2048 Mo, `.env`) protège contre l'épuisement de la RAM de l'hôte si plusieurs résolutions
volumineuses tournaient en même temps — voir § G ci-dessous pour la limite qui borne justement ce
risque en amont.

### G. Concurrence des résolutions — sémaphore global, file d'attente

> **Mis à jour le 2026-12-18 (§9.J).** Le sémaphore `_SOLVE_SEMAPHORE` et l'attente de `_run_job`
> ont été remplacés par l'**exécuteur des calculs**, unique par instance : `max_concurrent_solves`
> est devenu le nombre de ses places, la file vit dans sa mémoire (dans l'ordre des demandes), et
> l'état d'une demande (en file, en cours) passe en base. Les règles de ce paragraphe restent
> vraies — limite globale toutes bases confondues, données lues et verrou posé seulement quand une
> place se libère, annulation d'une demande en file sans rien lire ni verrouiller — et valent
> désormais aussi avec plusieurs workers uvicorn.

Timefold s'arrête sur un budget de **temps** (`timetable_solver.time_limit_seconds`/
`timetable_solver.unimproved_time_limit_seconds`), pas un nombre d'itérations, et chaque résolution est
mono-thread côté JVM mais CPU-intensive pendant toute sa durée. Sans limite, une dizaine de bases
qui demandent une résolution à la même seconde lanceraient une dizaine de threads Java concurrents,
qui se partageraient les mêmes cœurs CPU — la résolution ne durerait pas plus longtemps (le budget
de temps reste fixe), mais chacune recevrait proportionnellement moins de calcul RÉEL dans ce même
budget, donc un score final probablement moins bon pour tout le monde (vérifié empiriquement avant
d'écrire ce correctif : JPype libère le GIL Python pendant un appel Java bloquant — 4 `Thread.sleep`
concurrents prennent bien ~2s au total, pas 8s — donc rien n'empêchait techniquement la contention
CPU réelle de s'installer sans un tel garde-fou).

**`_SOLVE_SEMAPHORE`** (`solver_orchestration.py`) : sémaphore global (toutes bases confondues, pas par base),
taille `timetable_solver.max_concurrent_solves` (défaut : nombre de cœurs de la machine, `.env`) —
créé une fois au démarrage du process, comme `_SOLVER_FACTORY_CACHE`. Au-delà de cette limite, une
nouvelle demande passe en file d'attente plutôt que de démarrer immédiatement.

**À quel moment les données sont-elles lues, et l'écriture bloquée ?** — question posée explicitement
avant l'implémentation, tranchée ainsi : **seulement une fois un emplacement du sémaphore réellement
obtenu, jamais à l'entrée dans la file.** `_run_job` (`solver_orchestration.py`, anciennement `_solve_timetable_job` dans `solver.py`) enregistre d'abord le
statut `QUEUED` (`SolverState.enqueue`), puis attend le sémaphore (boucle `acquire(timeout=0.5)`,
voir plus bas pour l'annulation) — `enter_exclusive_mode`/`_build_planning_problem` ne sont appelés
qu'APRÈS cette attente, jamais avant. Deux raisons :
1. Une base dont la résolution est seulement en attente reste **normalement modifiable** — aucune
   raison de bloquer l'écriture d'une base qui n'a même pas commencé à résoudre, juste parce que
   d'autres bases occupent tous les emplacements du sémaphore. Vérifié en conditions réelles (pas
   seulement supposé) : avec `timetable_solver.max_concurrent_solves=1`, deux bases en concurrence, un
   `PATCH /api/generic/teachers/1` sur la base encore `QUEUED` répond bien `200 OK` pendant que
   l'autre `SOLVING` bloquerait la même requête avec `423`.
2. Une fois la résolution effectivement lancée, elle travaille toujours sur les données les plus
   FRAÎCHES à cet instant précis — jamais un instantané pris au moment de la demande, potentiellement
   périmé après une longue attente derrière d'autres bases.

**Annulation d'une résolution encore en file** (`SolverState.stop_solving`) : `POST /api/solver/
stop` essaie d'abord `request_cancel_queued(slug)` — si la base est encore dans `_queue_order`, son
attente est interrompue (la boucle `acquire(timeout=0.5)` sort dès que `is_cancel_requested` devient
vrai) SANS jamais avoir lu la base ni bloqué son écriture ; sinon (déjà en cours), retombe sur
`active_solver.terminate_early()` (comportement inchangé). Vérifié en conditions réelles : annuler une
base encore `QUEUED` la ramène directement à `NOT_SOLVING`, sans qu'aucune ligne `Solving started`
n'apparaisse jamais pour elle dans les logs Timefold.

**IHM** (`App.vue::checkStatus`, `TimetableGrid.vue`) : `/api/solver/status` expose désormais
`queue_position`/`queue_length` en plus de `status` (`NOT_SOLVING`/`QUEUED`/`SOLVING`). L'overlay de
chargement affiche « En file d'attente... » + la position pendant `QUEUED`, bascule sur le message de
calcul + score/temps écoulé une fois `SOLVING`. Un bouton « Arrêter le calcul » apparaît directement
sous cette information (pas seulement dans la barre d'outils, potentiellement masquée par l'overlay
lui-même) — émet le même événement `stop-solve` que le bouton « Arrêter » existant, fonctionne aussi
bien pour annuler une attente que pour interrompre une résolution en cours.

⚠️ **Ce que cette limite NE garantit PAS** : c'est un simple compteur, pas une priorité OS. Tous les
threads (requêtes API comme résolutions) restent égaux devant l'ordonnanceur Linux — rien n'empêche
`timetable_solver.max_concurrent_solves` résolutions simultanées de ralentir l'API par contention CPU (pas de
blocage dur, juste une latence accrue). Une garantie dure ("l'API reste réactive quoi qu'il arrive")
nécessiterait d'isoler les résolutions dans un process séparé (cgroups/`nice`, applicables au niveau
process, jamais à des threads individuels d'un même process) — décision explicite de ne PAS faire ce
choix pour l'instant, tout reste dans le même process.
Revu depuis (§9.J) : avec `timetable_solver.server_executor: separate`, les calculs tournent dans le
service de calcul, à qui son unité systemd donne une priorité plus basse (`Nice=`, `CPUWeight=`).

**La heatmap (`GET /api/solver/courses/{id}/heatmap`, `calculate_course_heatmap`) NE PASSE JAMAIS par
`_SOLVE_SEMAPHORE`/cette file d'attente** — délibéré, question posée explicitement avant de conclure
(pas juste supposé) : elle n'exécute aucune résolution complète (jamais `solver.solve()`), seulement
un calcul de score répété sur chaque créneau candidat via `HeatmapEvaluator.
calculateIsofunctionalHeatmap` — nettement moins coûteux qu'une résolution, et surtout SYNCHRONE
dans le thread de la requête HTTP (pas un thread d'arrière-plan comme `_solve_timetable_job`) : la
mettre derrière la même file qu'un solve de plusieurs minutes la ferait attendre potentiellement
aussi longtemps, alors qu'elle doit rester réactive (appelée en direct par l'IHM au survol/à la
sélection d'un cours). **Deux queues séparées n'ont donc pas été nécessaires : il n'y en a qu'une
seule, et la heatmap n'y entre jamais.** Elle reste néanmoins soumise à la contention CPU RÉELLE
d'une résolution concurrente sur une AUTRE base (même JVM partagée par tout le process) — ralentie
le cas échéant, jamais mise en attente.

### H. Écritures exemptées du mode exclusif — gestion des comptes et de la sécurité

**Erreur commise puis corrigée, à ne pas reproduire** : une première version faisait échapper
`last_login_at` (voir § G, le "bug" alors documenté ici) en l'IGNORANT purement et simplement
pendant le mode exclusif — silencieusement, sans jamais écrire la donnée. Signalé comme faux dès la
relecture : le mode exclusif protège les données de PLANNING dont le solveur dépend (cours,
contraintes, préférences...), pas la gestion des comptes ou de la sécurité — ce sont deux
préoccupations orthogonales. Une connexion, un jeton de réinitialisation de mot de passe, un
changement d'appartenance à un groupe doivent rester des écritures RÉELLES, y compris pendant une
résolution en cours ailleurs — jamais des écritures silencieusement perdues.

**Corrigé à la racine** : `__exclusive_mode_exempt__ = True`, posé sur les modèles
`User`/`UserIdentityProvider` (`models/user.py`), `PasswordResetToken` (`models/
password_reset_token.py`), `ResGroup`/`IrModelAccess` (`models/access.py`) — lu par
`core/exclusive_mode.py::_check_exclusive_mode` (le listener `before_flush`, voir § D/§16.F) :
```python
pending = list(session.new) + list(session.dirty) + list(session.deleted)
if all(getattr(obj, "__exclusive_mode_exempt__", False) for obj in pending):
    return  # tout écrit normalement, mode exclusif ou pas
```
Exemption **tout ou rien PAR FLUSH**, pas par écriture individuelle : si TOUS les objets en attente
sont exemptés, le flush entier passe sans même consulter `is_exclusive_mode_active` ; dès qu'UN SEUL
objet ne l'est pas (une écriture mêlant, par exemple, une donnée de compte et une donnée de
planning dans le même flush), le blocage habituel s'applique à tout le flush — plus sûr que de
trier écriture par écriture au sein d'un même flush.

Vérifié en conditions réelles (pas seulement supposé) : une écriture sur un modèle exempté (voir §I
juste en dessous — `login_local`, qui met à jour `last_login_at`) réussit bien pendant qu'une
résolution est active sur cette même base ; aucune `ExclusiveModeActiveError`/500 sur ce chemin.

### I. `last_login_at` — date du dernier PARCOURS DE CONNEXION, pas de la dernière requête

**Deuxième erreur, distincte de celle du § H, sur le même champ** : le correctif du § H avait bien
réglé le blocage par le mode exclusif, mais laissait intacte la cause racine du problème —
`current_db_user` (`database.py`) mettait à jour `last_login_at` sur **CHAQUE requête authentifiée**
pour une identité déjà connue de la base, y compris un simple `GET /api/solver/status` pollé
toutes les 3 secondes. Signalé en relecture : `last_login_at` désigne la date du dernier PARCOURS DE
CONNEXION (soumission du formulaire local, ou retour du fournisseur OIDC) — jamais une date
"dernière requête vue", que `current_db_user` (une dépendance qui tourne sur PRESQUE toutes les
routes, voir `main.py`) n'a de toute façon aucune raison de connaître.

**Décalage constaté ensuite entre local et OIDC, et corrigé à la racine** : une première version de
ce correctif faisait avancer `last_login_at` directement dans `login_local` — correct pour le
provider local (qui connaît la base dès la connexion, voir §17.F), mais sans aucun équivalent pour
OIDC, qui authentifie au niveau INSTANCE, avant tout choix de base (`oidc_callback` ne touche jamais
le `UserIdentityProvider` d'une base précise). Signalé comme un décalage à ne pas garder tel quel —
corrigé en unifiant les deux providers derrière **un seul mécanisme, porté par la session
elle-même** plutôt que dupliqué par provider :

- `InstanceSession` (`core/instance_session.py`) porte désormais un champ `logged_in_at` — fixé
  **une seule fois**, par `set_session_cookie`, au moment du VRAI parcours de connexion
  (`login_local`, `oidc_callback`, `login_master`). La fenêtre glissante (§17.D) le REPORTE tel quel
  à chaque réémission du cookie (`require_instance_session`) — un glissement d'inactivité n'est pas
  une reconnexion, `logged_in_at` ne doit pas en être affecté.
- `current_db_user` (`database.py`), pour une identité déjà connue de la base, compare
  `idp.last_login_at` à `session.logged_in_at` : si plus ancien (ou `None`), il avance
  `last_login_at` sur la valeur de la SESSION (pas `datetime.now()`, pour que l'horodatage reflète
  le moment réel du login, pas celui — potentiellement un peu plus tardif — de la première
  résolution sur cette base précise) — une seule fois par connexion, quelle que soit la base,
  **local et OIDC traités de façon identique**, sans code séparé pour chacun.
- `login_local` n'écrit donc plus RIEN elle-même : dès la requête suivante sur cette base (le
  rechargement de page qui suit immédiatement le login), `current_db_user` s'en charge via le
  mécanisme générique ci-dessus.

**Corrigé au passage, trouvé en creusant ce décalage** : `oidc_callback` déclarait `db: Session =
Depends(get_db)` sans jamais l'utiliser dans son corps — vestige qui exigeait l'en-tête
`X-Skolastix-Database` (`resolve_database`, sinon `428`) alors que ce callback est atteint par une
redirection NAVIGATEUR classique (retour du fournisseur d'identité), qui ne peut porter aucun
en-tête personnalisé. Ce chemin était donc structurellement inatteignable tel quel. Retiré — ce
callback n'a de toute façon besoin d'aucune base (il opère au niveau instance). Vérifié en
conditions réelles : `curl` direct sur `/api/auth/oidc/callback/educonnect` échoue désormais sur
`MismatchingStateError` (Authlib, attendu — CSRF `state` absent hors du vrai flux de redirection),
plus sur le `428 DATABASE_REQUIRED` d'avant ce correctif.

Vérifié en conditions réelles (provider local, le seul testable sans dépendance externe) :
`last_login_at` avance à la connexion, reste STRICTEMENT identique après plusieurs requêtes
authentifiées supplémentaires sans nouvelle connexion, puis avance de nouveau après une seconde
connexion réelle.

### J. Exécuteur des calculs serveur — un chef de file unique, deux réglages, l'état en base

Chantier du 2026-12-18 (suivi : [archive/plan_resolutions_hors_processus.md](../archive/plan_resolutions_hors_processus.md)).
Ne concerne que les calculs **serveur** (`execution_mode: server`). Un calcul fait dans le navigateur
(mode client, WebAssembly) prend depuis le 2026-12-29 le même verrou, sur la même ligne, avec un bail
(§9.K) ; l'exécuteur n'y prend aucune part.

**Le problème.** Tout l'état d'une résolution vivait dans la mémoire du processus web qui l'avait
lancée (`SolverState`, sémaphore, thread) : avec plusieurs workers uvicorn, `/status` et
« Arrêter » arrivaient une fois sur deux au mauvais processus (progression qui clignote, faux
« Résolution annulée »), deux clics pouvaient lancer deux calculs sur la même base, et la limite
de calculs simultanés était multipliée par N. Et un plantage du moteur emportait le site entier.

**Les acteurs.** Le **site** (workers uvicorn) ; l'**exécuteur** (`models/executor.py`,
`SolveExecutor`), chef de file **unique par instance** : il tient la file de toutes les bases,
démarre un calcul quand une place se libère (`max_concurrent_solves`) et sait où en est chacun
(`SolverState`, dans SA mémoire) ; les **calculs**. Le site ne parle à l'exécuteur qu'à travers un
client (`get_client()`) : `status`, `wake`, `stop`, `active_jobs`.

**Deux réglages indépendants** (`timetable_solver`, `models/config.py`) :

| | `server_calculations: thread` (défaut) | `server_calculations: process` |
|---|---|---|
| **`server_executor: in_web`** (défaut, 1 worker) | A : un processus, le fonctionnement d'avant | B : le site + un processus par place de calcul |
| **`server_executor: separate`** (N workers) | C : N web + l'exécuteur | D : N web + l'exécuteur + un processus par place |

- `in_web` : l'exécuteur démarre avec le site (`hooks.py::on_startup`), appelé directement
  (`LocalClient`). `separate` : programme à part, `python -m backend.app.modules.timetable_solver.executor`
  (`models/executor_service.py`, unité `deploy/systemd/skolastix-solver.service.example`), joint par
  un canal local (`RemoteClient`).
- **Unicité** : verrou de fichier `run/solver_executor.lock` (`core/runtime_files.py`, `fcntl.flock` /
  `msvcrt.locking`), libéré par le système à la mort du processus. En `in_web`, un deuxième worker
  qui ne l'obtient pas (après 15 s d'attente, le temps qu'un prédécesseur se ferme au rechargement)
  **refuse de démarrer** avec un message qui dit quoi faire : jamais de worker « plus égal que les
  autres », ni de reprise du rôle d'un worker à l'autre. Le dossier `run/` est à côté du fichier de
  configuration (`SKOLASTIX_CONFIG`), ou `SKOLASTIX_RUNTIME_DIR` (la suite de tests s'en sert). Il
  garde aussi la clé de session générée (`run/secret_key`, 0600) quand la configuration n'en
  donne pas (§24.B).

**Ce qui va en base : les changements d'état seulement** (`core/exclusive_mode.py`, colonnes `job_*` de
`exclusive_mode_state`, une ligne par base — §15.T). Chaque transition est un `UPDATE … WHERE`
conditionnel (compare-and-set), correct entre processus sous SQLite comme sous PostgreSQL :

| Moment | Qui | Écriture | Avant le chantier |
|---|---|---|---|
| Lancer (`request_job`, `idle → queued`) | site | type, paramètres JSON, date et auteur | **nouvelle** |
| Prendre en charge (`claim_job`, `queued → running`) | exécuteur | statut ET verrou dans le même `UPDATE` | existait (`enter_exclusive_mode`) |
| Fin de chaque phase | calcul | résultats | existait |
| Terminer / échouer | calcul | `idle`, issue (`done`, `stopped`, `failed`), verrou levé, nouveau jeton (sauf échec) | existait |
| Annuler une demande en file (`cancel_queued_job`) | site ou exécuteur | `queued → idle`, issue `stopped` | **nouvelle**, rare |

Une seule écriture de plus par résolution, au lancement ; **aucune pendant le calcul** (score,
temps écoulé, phase, place dans la file restent dans la mémoire de l'exécuteur — vérifié par
`test_nothing_is_written_in_base_while_calculating`). Elle apporte le refus d'un double lancement
entre processus, et la **survie d'une demande en file à un redémarrage** (seul écart visible avec
l'avant, voulu). Un calcul ne transporte que des données (`job_kind`, `job_params`) : ses phases
sont rebâties au moment du calcul par `models/job_kinds.py` (registre `kind → constructeur de
phases` des trois fichiers d'entrée).

**Reprise au démarrage** (`SolveExecutor.recover`, l'exécuteur seul — plus jamais `main.py`, qui ne
sait pas si un calcul tourne ailleurs) : une ligne `running` (ou un verrou resté posé) est le reste
d'un exécuteur mort → verrou levé sans nouveau jeton, issue `interrupted` ; une ligne `queued` est
remise en file, dans l'ordre des demandes. À la fin de chaque calcul, l'exécuteur relit aussi la
ligne de la base : une nouvelle demande arrivée pendant qu'il rangeait le calcul fini n'attend pas
le prochain démarrage.

**Arrêt.** « Arrêter » sur une demande en file l'annule en base ; sur un calcul en cours, il est
transmis tout de suite à l'exécuteur, qui appelle `terminate_early()` (en `process`, par le tube du
processus de calcul) — aucun délai de plus qu'avant, aucune écriture. Un arrêt cliqué pendant la
préparation du calcul, avant que le moteur ait rendu sa poignée, est appliqué dès qu'elle existe
(`SolverState.set_solving`) au lieu d'être perdu. « Arrêter » est réservé, depuis le 2026-12-29, à
l'auteur du calcul et aux membres du groupe « Admin » de la base (§9.K). Arrêt de l'exécuteur (`SolverState.stop_all`) :
les calculs en cours enregistrent leur meilleure solution ; les demandes en file restent demandées,
et plus aucune ne démarre pendant l'arrêt (`_dispatch_paused`).

**Canal local** (`models/executor_channel.py`, `separate` seulement) : `multiprocessing.connection`,
socket Unix (tube nommé sous Windows), adresse et clé tirée au hasard à chaque démarrage dans
`run/solver_executor.json` (mode 0600). Authentification HMAC de la bibliothèque, messages **JSON**
(`send_bytes`/`recv_bytes`, jamais pickle), opérations et nom de base validés, réponse attendue 2 s.
Exécuteur injoignable : `/status` répond avec la base, sans progression ; « Arrêter » annule en base
une demande en file, mais répond **503 explicite** pour un calcul en cours (jamais un faux
« annulée ») ; le journal le signale (au plus une fois par minute), et dès le démarrage du site.

**Processus de calcul** (`models/executor_processes.py`, `server_calculations: process`) : un processus
par place, `spawn`, créé à la demande puis gardé (ni Python ni JVM à redémarrer à chaque calcul),
remplacé après `RECYCLE_AFTER` (20) calculs. Pas de `ProcessPoolExecutor`, qui déclare tout le pool
cassé à la mort d'un seul processus : chaque place a son `multiprocessing.Process` et deux tubes
privés (ordres : lancer/arrêter/quitter ; événements : phase, score au plus une fois par seconde,
fin). Le processus de calcul ouvre sa propre session (la fabrique de sessions de l'exécuteur doit
donc être transmissible : `_default_session`, fonction de module), ignore SIGINT/SIGTERM (c'est
l'exécuteur qui l'arrête proprement ; `KillMode=mixed` dans les unités systemd). Plantage : le tube
se ferme, l'exécuteur lève le verrou de la base (`failed`), remplace le processus, les autres calculs
continuent. Mémoire : environ 200 Mo par processus de calcul (mesuré avec SolverForge sur la base
de démonstration, 190 à 205 Mo pendant le calcul ; 98 Mo pour l'exécuteur à part), d'où les « 150 à
250 Mo » de la documentation. À l'inverse, un processus de calcul dont l'exécuteur meurt sans prévenir sort aussitôt, sans rien
écrire : le nouvel exécuteur marque le calcul interrompu et lève le verrou, et un orphelin qui
écrirait ensuite dans une base redevenue modifiable serait pire que tout perdre. Avec Timefold, une JVM par processus : `jvm_max_heap_mb` borne alors chaque calcul (le
total possible est écrit dans le journal au démarrage).

**Interface** : la réponse de `/status` est inchangée, aux champs « qui calcule » près (§9.K, 2026-12-29). Trois retouches, venues de la vérification
dans le navigateur avec l'exécuteur à part : le sondage du statut continue après une erreur passagère
pendant un calcul affiché (site qui redémarre — le calcul, lui, continue ; avant, l'affichage restait
figé jusqu'au rechargement de la page) ; la place dans la file n'est affichée que si elle est connue
(exécuteur injoignable : pas de « Position sur 0 ») ; l'échec de « Arrêter » affiche le message du
serveur (`modules/timetable_solver/solver.ts`, `SolverProgressOverlay.vue`, `api.ts`).

**Plusieurs workers : les autres points traités** — la mise à niveau automatique des bases au
démarrage passe par un verrou de fichier d'instance (`core/modules/upgrade.py::_instance_upgrade_lock`) :
un seul worker met une base à niveau, les autres attendent puis la trouvent prête. Restent par
processus, sans dommage : le cache d'engines de `db_registry`, le pool d'impression (N × `printing.workers`
processus, à compter en mémoire). Reste par processus, par décision (2026-12-30) : le limiteur de débit
de la connexion (§17.H), dont les plafonds sont multipliés par le nombre de workers — fail2ban reste
la protection principale. L'exécuteur à part met aussi à niveau les bases en retard avant de les
reprendre (`executor_service.py::_upgrade_databases`, même verrou) : démarré avant le site après une
mise à jour, il les lisait dans leur ancien schéma. Défaut du paquet Debian depuis le 2026-12-30 :
`separate` et un worker par cœur, 4 au plus (§27.J). Revue des états en mémoire d'un worker et
limite connue (restauration ou suppression d'une base SQLite pendant que d'autres processus y
tiennent des connexions) : entrée 29 de `specs/archive/suivi_audit_architecture.md`.

**Tests** : `timetable_solver/tests/test_executor.py` (écritures conditionnelles, file, capacité,
arrêt, reprise, nombre d'écritures, unicité, processus de calcul : plantage isolé, `kill -9`,
arrêt par le tube, remplacement), `test_executor_channel.py` (exécuteur dans un autre processus,
deux « workers » qui partagent sa file, client sans clé, messages non JSON, exécuteur absent puis
démarré, exécuteur tué puis remplacé, case D). Calcul factice `TEST_SCRIPTED`
(`tests/executor_test_kinds.py`), reconnu seulement quand la suite l'active
(`SKOLASTIX_TEST_JOB_KINDS`).

### K. Calcul dans le navigateur : le même verrou, avec un bail (2026-12-29)

Audit d'architecture du 2026-12-29, [SEP-1](../archive/audit_architecture.md#sep-1) (première partie : verrou,
bail, version du moteur, voile et bandeau ; seconde partie : confirmation avant de fermer la page et
reprise du calcul après la fermeture de son onglet, point 8 du parcours ci-dessous). Avant, le calcul fait dans le
navigateur ne prenait aucun verrou : un collègue pouvait déplacer un cours pendant le calcul, et le
résultat, calculé sur l'ancien état, était écrit par-dessus sans contrôle (chevauchement possible).
**Un seul mécanisme d'intégrité pour les deux chemins : le mode exclusif** (§15.T). Le contenu du
résultat, lui, n'est pas revérifié (décision du 2026-12-29, SEP-1 point 5 : on fait confiance au
navigateur ; l'empreinte des données, alternative au verrou, est écartée).

**Le bail** (`core/exclusive_mode.py`, colonnes de `exclusive_mode_state`, toutes facultatives et
ajoutées aux bases existantes par la détection des ajouts du socle, §28.C) :

| Colonne | Rôle |
|---|---|
| `lease_id` | identifiant du bail (UUID tiré au hasard, connu du seul onglet qui calcule) |
| `lease_expires_at`, `lease_renewed_at` | échéance (3 min après le dernier renouvellement) et dernier renouvellement, en UTC sans fuseau |
| `last_lease_id`, `last_lease_outcome` | dernier bail terminé et son issue (`done`, `stopped`, `failed`, `interrupted`) |
| `last_lease_taken_by`, `last_lease_taken_at` | qui a repris ce bail échu, et quand |
| `job_stop_requested_by` | qui a demandé l'arrêt du calcul serveur en cours (nommé dans la notification) |

Un calcul navigateur occupe la ligne comme un calcul serveur : `job_status = running`, `job_kind =
client:COURSE_PLACEMENT` (préfixe `client:`), `job_requested_by`, verrou posé.

**Le parcours** (`timetable_solver/solver_routes.py`, `useClientSolve.ts`, `workers/solver.worker.js`) :

1. **Prise du verrou, avant de lire le problème** : `POST /api/solver/{kind}/claim`
   `{engine_version, params}` → `claim_lease`, le même `UPDATE` conditionnel que `claim_job` (travail
   « en cours » et verrou d'un seul geste), plus le bail. 423 `SOLVE_IN_PROGRESS` (« Un calcul lancé
   par … est déjà en cours ») si un calcul serveur ou navigateur est demandé ou en cours. L'interface
   la fait dans `rpcOverride`, avant de fermer l'assistant : un refus s'y affiche.
2. **Version du moteur** : `klepsydrix_solver_core::RULES_VERSION`, empreinte calculée à la compilation
   (`build.rs` : FNV-1a des sources du cœur, du fork `vendor/solverforge-solver…` et du `Cargo.lock`,
   fins de ligne normalisées), exposée par `klepsydrix_solver_py.rules_version()` et par la fonction
   WASM `rules_version()`. Le Worker la donne (message `version`), le navigateur l'envoie avec la
   prise du verrou et avec le résultat ; un écart → 409 `SOLVER_ENGINE_OUTDATED` avant tout calcul (le
   verrou est rendu s'il était pris), et le bandeau « nouvelle version » (§32.D). Les deux binaires
   doivent donc être recompilés ensemble (`build_solverforge.sh`, puis `--wasm`) ;
   `test_wasm_score_parity.py::test_wasm_engine_has_the_rules_version_of_the_server` le vérifie.
3. **Problème sous bail** : `GET /api/solver/{kind}/problem?lease=…` (409 `SOLVE_LEASE_LOST` si le bail
   n'est plus là). Sans bail, 422 `SOLVE_LEASE_REQUIRED`, sauf `preview=true` : l'aide au placement et
   le score calculés dans le navigateur (`useLocalHeatmap.ts`) lisent le même problème sans verrou,
   puisqu'ils n'enregistrent rien.
4. **Renouvellement** toutes les 60 s, **par le Worker lui-même** entre deux paquets de 5 s
   (`POST /api/solver/lease/renew`, en-têtes fournis par la page : base, type) — un onglet en
   arrière-plan ralentit ses minuteries, pas son Worker. Une petite écriture conditionnelle par minute
   et par base (`renew_lease`), sans toucher au jeton. Réseau absent : nouvel essai au paquet suivant,
   et aussitôt au retour du réseau (`online` → message `renew_now`). 409 `SOLVE_LEASE_LOST` : le
   Worker s'arrête sans résultat (message `lease_lost`).
5. **Résultat** : `POST /api/solver/{kind}/result` avec `lease_id`, `engine_version`, `cancelled`,
   `step` et, pour une passe suivie d'une autre, `keep_lease`. Bail repris → 409 `SOLVE_LEASE_LOST`,
   rien d'écrit. Sinon, comme la fin de `_run_job_phases` : `bypass_exclusive_mode`, `write_back`,
   puis `settle_lease` (verrou levé, nouveau jeton, dernier bail noté) dans **le même commit** ; si
   l'`UPDATE` conditionnel ne trouve plus le bail, `rollback`. Le pipeline « Optimiser » (réponse
   `next`) et la passe souple d'un placement de sélection (`keep_lease`) gardent le même bail jusqu'au
   dernier calcul ; un résultat intermédiaire change déjà le jeton. **« Déjà enregistré »** : un
   renvoi du résultat final (réponse perdue) trouve son bail en `last_lease_id` avec une issue
   enregistrée ; un renvoi d'une étape intermédiaire trouve `settled_step` dans `job_params` (la
   mutation « salles → groupes » du pipeline n'est pas idempotente) — réponse `{"status":
   "already_saved"}`, avec le `next` d'alors. Réseau coupé à l'envoi : le navigateur garde le
   résultat et le renvoie au retour du réseau (au plus toutes les 15 s), en le disant dans la fenêtre
   de calcul (`solverNotice`).
6. **Échec ou abandon** : `POST /api/solver/lease/release` (`release_lease`, sans nouveau jeton).
   « Arrêter » enregistre le meilleur résultat, ce qui rend le verrou (issue `stopped`).
7. **Fermeture de la page** : `pagehide` → `navigator.sendBeacon('/api/exclusive-mode/lease/stale',
   {database, lease_id})` en texte (un `Blob` JSON est refusé par certains navigateurs). Route du
   socle (`core/api/exclusive_mode_endpoints.py`), montée hors des dépendances des routes applicatives
   puisque `sendBeacon` n'envoie aucun en-tête personnalisé : base dans le corps, session d'instance
   exigée (`identity_valid_in`), bail exigé. Le bail est **marqué échu sans être rendu**
   (`mark_lease_stale`) : le premier qui a besoin de la base le reprend aussitôt. Sa réception n'est
   pas garantie (constaté en vérifiant : une fois sur deux dans le navigateur intégré) ; à défaut, le
   bail échoit au bout de 3 minutes. **Avant la fermeture**, tant que le calcul tourne, le navigateur
   demande confirmation (fermeture, rafraîchissement, changement d'adresse) : le calcul est inscrit
   dans la garde des modifications non enregistrées (§15.AI) comme une source **« page seule »**
   (`pageOnly`) — elle compte pour `beforeunload`, jamais pour `confirmLeave()` : changer d'écran dans
   l'application n'arrête pas le calcul. Le texte de la boîte est celui du navigateur, et elle n'est
   pas garantie (fermeture du navigateur entier, téléphone).
8. **Reprise après la fermeture de l'onglet** (point 7 de SEP-1, décision du 2026-12-29). Le calcul
   meurt avec son Worker, mais le moteur sait repartir d'un `Schedule` fourni : chaque paquet reçoit
   le `Schedule` laissé par le précédent. La boucle des paquets vit dans `solveLoop.ts` (sortie du
   Worker pour être testée), qui accepte un `Schedule` déjà converti (sans `*_schedule_from_raw`) et
   les compteurs atteints (temps écoulé, meilleur score, temps sans amélioration) : un calcul repris
   ne consomme que le **budget restant**.
   - **Sauvegarde** (`solveCheckpoint.ts`), **par le Worker**, dans IndexedDB (base
     `skolastix-solver`, magasin `checkpoints`, clé = nom de la base ; IndexedDB survit au redémarrage
     du navigateur, `localStorage` serait trop petit : le `Schedule` pèse 0,8 à 1,1 Mo sur la base de
     démonstration) : bail, base, utilisateur, version du moteur, lancement (`SolveLaunch` : placement
     avec sa sélection et son gel souple, ou « Optimiser » avec ses budgets), étape (`step`) et nombre
     d'étapes, domaine et gel souple de la passe, `id_by_index`, `Schedule`, règles d'arrêt et
     compteurs. La page fournit sa partie (`CheckpointMeta`) avec chaque passe ; le Worker n'écrit que
     **quand le meilleur score progresse, et au plus toutes les 30 s** (`createCheckpointWriter`) : une
     reprise perd au plus 30 s de calcul. Une écriture en échec n'arrête pas le calcul. La page
     l'efface dès que le résultat est enregistré (chaque passe), refusé ou abandonné, et sur un échec.
   - **Verrou du navigateur** (Web Locks, `navigator.locks`, nom `skolastix-solve:<base>`) : l'onglet
     qui calcule le tient du `claim` à la fin du calcul. À l'ouverture, `probeResume` le tente **sans
     attendre** (`ifAvailable`) : tenu, le calcul vit dans un autre onglet de ce navigateur (rien à
     proposer : le bandeau « Votre calcul tourne dans un autre onglet » de `/status` suffit) ; libre,
     l'onglet qui calculait est mort, et la reprise peut être proposée sans attendre l'échéance. Le
     verrou est alors **gardé** pendant toute la proposition : un second onglet ouvert en même temps
     ne propose pas la même reprise. Sans Web Locks, on fait comme si le verrou était libre.
   - **Échange du bail** : `POST /api/solver/lease/resume` `{lease_id, engine_version}` →
     `resume_lease`, `UPDATE` conditionnel sur l'ancien identifiant qui pose un **nouvel identifiant**
     et repousse l'échéance (sans toucher au jeton) ; de deux reprises simultanées, une seule réussit.
     Accepté si le bail est toujours là — même échu : avec l'expiration paresseuse, c'est vrai tant
     que personne n'a écrit ni lancé de calcul — et si l'utilisateur est l'auteur du calcul. Réponses :
     `resumed` (nouveau bail, `kind`, `params`) ; `already_saved` (le résultat était parti juste avant
     la fermeture : sauvegarde effacée) ; 409 `SOLVE_LEASE_LOST` avec `taken_by_name`/`taken_at` ;
     403 `SOLVE_RESUME_FORBIDDEN` (calcul d'un autre compte : rien ne change) ; autre moteur : verrou
     rendu (issue `interrupted`) puis 409 `SOLVER_ENGINE_OUTDATED`. La sauvegarde reçoit aussitôt le
     nouveau bail. Une sauvegarde d'un autre compte du même navigateur n'est jamais proposée
     (`userId`, d'après `whoami`) ; serveur injoignable : rien n'est proposé, la sauvegarde est gardée.
   - **Proposition** (`solver.ts::offerResume`, appelé par le branchement `start` avant le premier
     sondage de `/status`, bandeau `SolverResumeBanner.vue`) : « Votre calcul a été interrompu à
     6 min 40 s (onglet fermé). Personne n'a modifié la grille depuis. [Reprendre le calcul]
     [Abandonner] ». Pendant la proposition, `checkStatus` ne montre pas le bandeau « calcul en
     cours » (c'est le calcul de cet onglet), et fermer la page marque le nouveau bail échu.
     **Reprendre** (`useClientSolve.resume`) : le bail est d'abord renouvelé (la proposition a pu
     rester affichée plus de 3 minutes ; repris entre-temps → bilan « interrompu »), puis le Worker
     repart du `Schedule` sauvegardé (message `resume` + `limits`, aucun `GET .../problem` pour cette
     passe), avec le voile ; la suite s'enchaîne comme d'habitude (passe souple d'une sélection, phase
     « salles » d'« Optimiser »), sous le même bail. **Abandonner** : `release` (issue
     `interrupted`), sauvegarde effacée. **Reprise impossible** : « Claire Martin a modifié la grille
     à 20:34 : le calcul ne peut pas reprendre » avec [Relancer] (le même lancement, depuis le début,
     sur les données du jour), ou « une nouvelle version est disponible : rechargez la page, puis
     relancez le calcul » ; la sauvegarde est déjà effacée, le verrou rendu ou repris. Sans
     sauvegarde (autre ordinateur, données du site effacées), le calcul est perdu : le bail échoit et
     la première écriture le reprend (bilan « interrompu » côté serveur).

**Expiration paresseuse.** Un bail échu reste à son titulaire tant que personne n'a besoin de la base :
seuls la prise d'un autre calcul (`claim_lease`, `request_job`, qui tentent `reclaim_stale_lease` quand
la ligne est occupée — pas une écriture de plus dans le cas courant) et une **écriture confirmée** le
reprennent ; `/status` ne fait que le lire. Le garde-fou `before_flush` lève, pour une écriture sur un
bail échu, `StaleSolveLeaseError` (sous-classe d'`ExclusiveModeActiveError`, 409 `SOLVE_LEASE_STALE`
avec `{code, message}` — `error_handlers.py` donne cette forme à toute exception qui déclare un `code`) ;
`apiFetch` ouvre la boîte de confirmation (`askSaveConfirmation`, « Continuer et annuler ce calcul »)
et rejoue la requête avec `X-Skolastix-Take-Over-Solve: 1`, que `get_db` traduit en
`session.info["take_over_stale_solve"]`. La reprise (`reclaim_stale_lease` : issue `interrupted`,
`last_lease_taken_by/at`, sans nouveau jeton) part **dans la transaction de l'écriture** : si
l'écriture échoue, le bail reste. Un onglet qui retrouve son bail sait donc que personne n'a écrit.
Les huit cas du tableau de SEP-1 sont couverts : renouvellement après coupure sans écriture (cas 1),
refus 423 avant l'échéance (2, 5), écriture ou calcul pendant la coupure qui reprend le bail et fait
échouer le renouvellement puis le résultat (3, 4), renvoi au retour du réseau (6), « déjà enregistré »
(7), onglet disparu qui bloque au plus 3 minutes (8). L'exécuteur ne touche jamais un bail
(`recover_job` ignore une ligne qui en porte un).

**Voile chez l'auteur, bandeau ailleurs, dans les deux modes.** `/status` ajoute `mode` (`client` ou
`server`), `is_mine` (`job_requested_by` = utilisateur courant), `requested_by_name`, `requested_at`,
`lease_stale`, `silent_seconds` et `can_stop` ; un calcul navigateur y est « en cours », sans
progression (`executor_channel._status_from_base`, préfixe `client:` retiré). L'interface
(`solver.ts::checkStatus`) n'ouvre le voile que pour un calcul serveur de l'utilisateur courant
(tous ses onglets) ; le calcul navigateur n'a de voile que dans l'onglet qui calcule. Ailleurs : le
bandeau `SolverRunningBanner.vue` (registre des modules, nouvelle entrée `banners`, montés sous la
barre du haut par `NotebooksTree.vue`), sondé toutes les 45 s, qui recharge les données à la fin.
**Arrêt** : `POST /api/solver/stop` accepte l'auteur et, en recours, les membres du groupe « Admin »
de la base (`user_has_group(db, "Admin")`), 403 `SOLVE_STOP_FORBIDDEN` sinon, et toujours pour un calcul
navigateur ; il note `job_stop_requested_by`, que `_notify_job_end` nomme (« calcul arrêté par … »)
quand ce n'est pas l'auteur. Le bandeau porte, pour l'administrateur, « Arrêter le calcul de … » avec
confirmation.

**Bilan** : issue `interrupted` (`SolverReport.outcome`) quand le bail a été repris ou le moteur refusé :
« Calcul interrompu », le message du serveur (qui a repris la main), aucun chiffre de phase (rien
n'est enregistré).

**Tests** : `timetable_solver/tests/test_client_solve_lease.py` (35 : écriture concurrente refusée, moteur
périmé, double prise, problème sans bail, résultat et levée du verrou dans le même commit, « déjà
enregistré » final et intermédiaire, bail gardé entre deux passes, rendu sans nouveau jeton, bail échu
renouvelé puis résultat enregistré, écriture qui demande confirmation puis reprend le bail et fait
refuser le résultat, reprise annulée avec l'écriture, autre calcul ou demande serveur qui reprend un
bail échu, exécuteur qui ignore un bail, `sendBeacon`, `/status` et `/stop` selon l'auteur, notification
qui nomme l'administrateur ; reprise acceptée si personne n'a écrit, avec un nouveau bail qui rend
l'ancien inutilisable, refusée après une écriture ou un autre calcul, une seule de deux reprises
simultanées, « déjà enregistré », calcul d'un autre, moteur périmé, abandon) ; `test_api.py`
(aller-retours mis à jour) ; front : `useClientSolve.lease.test.ts`, `useClientSolve.resume.test.ts`
(confirmation à la fermeture, sauvegarde transmise et effacée, verrou du navigateur, reprise qui
enchaîne la passe suivante, reprise impossible, abandon), `solveLoop.test.ts` (la boucle reprise
consomme le budget restant), `solveCheckpoint.test.ts` (rythme des sauvegardes, Web Locks simulés ;
happy-dom n'a pas d'IndexedDB : stockage en mémoire de même interface), `solver.resume.test.ts`
(proposition et bandeau), `solver.author.test.ts`, `SolverRunningBanner.test.ts`,
`services/api.solveLease.test.ts`.

### L. Budgets de requêtes SQL des routes chaudes (2026-12-29)

Audit d'architecture du 2026-12-29, [TRANS-1](../archive/audit_architecture.md#trans-1). Les lenteurs relevées
par l'audit (score après chaque dépôt, ouverture de la grille, listes des grosses ressources,
problème du solveur) viennent de requêtes faites ligne par ligne (N+1). Les tests fonctionnels ne
les voient pas : ils tournent sur quelques lignes. `backend/tests/test_query_budgets.py` les borne,
sur le modèle de `test_list_prefetch.py` (§ 18.M, « Coût d'une liste »).

**La mesure.** Un même établissement est construit à deux tailles, 2 puis 4 « unités » (une unité :
une classe, 8 élèves, 2 parties de classe et leurs liens élève–partie, un groupe, 2 professeurs, une
salle, 5 cours dont 3 placés et un avec une salle demandée). Chaque route est appelée une première
fois pour rien (caches et droits de l'administrateur amorcés), puis ses requêtes sont comptées par
l'écouteur `before_cursor_execute` du moteur de test. Des deux comptes, le test tire deux nombres :

- le **coût fixe** : ce que la route coûte quelle que soit la taille (authentification, droits,
  paramètres, réglages de la grille…) ;
- le **coût par unité** : la pente entre les deux tailles. C'est lui qui trahit un N+1 : une
  requête de plus par cours en ajoute 5 par unité, une de plus par classe en ajoute 1.

**Les routes.** Les huit listes de l'ouverture de la grille (`timetable.ts::loadData` : `teachers`,
`classrooms`, `divisions`, `non_teaching_staffs`, `courses`, `timeslots?active=true`,
`course_classroom_requirements`, `sites`) et la liste des élèves (filtre par élève), à la taille de
page du front (500) ; `GET /api/solver/score` ; `GET /api/solver/COURSE_PLACEMENT/problem`
(lecture sans bail, `preview=true`).

**Les bornes** (`BUDGETS`) sont celles **mesurées le 2026-12-29**, plus une marge de 3 requêtes sur le
coût fixe et d'une demi-requête sur la pente : elles empêchent toute régression sans rien exiger de
plus. Mesures de départ (fixe + par unité) : score 36 + 45, problème 41 + 54, `teachers` 28 + 51,
`courses` 45 + 42, `divisions` 25 + 15, `course_classroom_requirements` 18 + 2, les autres listes
de 16 à 27 sans pente. Les étapes suivantes du plan d'action (BACK-1 collecte en lot, BACK-2 champs
calculés par lot, BACK-8 surcoût fixe, SEP-5 projection) **resserrent** ces bornes : quand une borne
dépasse la mesure d'au moins une requête par unité ou de 10 requêtes fixes, le test l'écrit (sans
échouer). Contre-épreuve faite : une requête de plus par classe sérialisée fait échouer le test de la
liste `divisions` (« N+1 ? … par unité 16 ; budget 15,5 »).

Mesuré sur SQLite (le moteur de la CI), dans la configuration complète des modules : ignoré sous
PostgreSQL et dans la passe « sans module ». L'administrateur de test (`make_admin_user_override`)
n'est pas la chaîne d'authentification réelle : le coût fixe d'une requête authentifiée a son propre
test, `test_simple_read_fixed_overhead_with_real_authentication` (§ N, « Surcoût fixe »).

**Bornes resserrées le 2026-12-30** (BACK-1 point 2, BACK-8 point 3, § N) : score `53 + 0,5`
(mesuré 50 + 0), problème `60 + 0,5` (57 + 0) — plus aucune pente, le coût fixe monte d'une requête
par relation chargée en lot ; les listes perdent 4 requêtes fixes chacune (surcoût fixe). `teachers`
(51 par unité) et `courses` (42) gardent leur pente : champs calculés ligne par ligne, BACK-2.

**Bornes resserrées le 2026-12-30** (BACK-2, GEN-6 point 3, § 5.H) : **plus aucune liste n'a de
pente**, toutes bornées à 0,5 par unité. Mesures (fixe + par unité) : `teachers` 28 + 51 → 31 + 0,
`courses` 45 + 42 → 50 + 0, `divisions` 25 + 15 → 26 + 0, `course_classroom_requirements` 18 + 2 →
19 + 0 ; le fixe monte d'une requête par relation chargée en lot. Nouvelle route mesurée : la
projection de la grille (`courses?projection=grid`), 34 + 0. Score 48 + 0 et problème 55 + 0
(bornes 51 et 58). Contre-épreuve : sans le calcul par lot (chaque ligne calcule ses champs), la
liste `courses` échoue (« N+1 ? … par unité 50 ; budget 0,5 »), comme `divisions` (1 par unité).

**Recherche au serveur** (SEP-5 temps 2, § 5.I, 2026-12-30) : trois routes de plus, sans pente. La
liste des cours filtrée par un domaine (relation traversée `teacher_ids.first_name`, recherche par
nom d'un lien `subject_id ilike`) et triée sur le nom de la matière : 22 + 0 (borne 25) ;
`read_group` des cours par matière (many2one) et par enseignant (many2many), avec la somme des
durées : 15 + 0 chacun (borne 18).
Le même `read_group` avec `expand` (premières lignes de chaque groupe, toutes ici, lignes complètes :
décision n° 16 du suivi de l'audit, § 5.I) : 50 + 0 chacun (borne 53), soit le `read_group` et une
page de la liste des cours, sans pente ni par groupe, ni par ligne.

**Champs calculés stockés** (§ 5.I, point 5, 2026-12-30) : deux **écritures** mesurées (un `PATCH`
amorcé par une première écriture différente) qui déclenchent un recalcul — un élève qui change de
classe, 43 + 0 (borne 46 ; 35 sans les écouteurs du recalcul), la durée d'un cours non placé, 65 + 0
(borne 68 ; 53 sans eux). Les listes ne chargent plus ce que lisaient ces champs : `teachers` 31 → 28,
`divisions` 26 → 25, `courses` 50 → 48 (bornes resserrées à 31, 28, 51). Le geste de la grille
(`set_placement`, 69 + 0 à sa création) mesure 74 + 0 depuis le contrôle des parties de classe au
placement (commit `a56c056a`), à l'identique sans les écouteurs : sa borne passe à 77.

**Champ calculé à méthode de recherche** (§ 5.I, point 6, décision n° 20 du suivi de l'audit,
2026-12-30) : le comptage du point à traiter « Projets d'accompagnement dont des cours n'ont aucun
accompagnant » (`student_accompaniment_projects?domain=[["unaccompanied_course_count", ">", 0]]&fields=id&limit=1`),
sur l'établissement de test augmenté d'un projet par unité (un accompagnant actif, affecté au premier
cours de la classe) : 29 + 0 (borne 32). La méthode calcule tous les projets lisibles en lot.

### M. Analyseurs statiques : un cliquet, seules les nouvelles erreurs bloquent (2026-12-29)

Audit d'architecture du 2026-12-29, [TRANS-2](../archive/audit_architecture.md#trans-2) point 1. Quatre
analyseurs, introduits « en commençant doux » sur un code qui avait déjà des erreurs :

| Analyseur | Portée | Configuration | Au départ |
|---|---|---|---|
| `ruff` | tout le Python du dépôt | `pyproject.toml` (racine) : `F` (vraies erreurs : noms indéfinis, imports et variables inutilisés, redéfinitions), `I` (ordre des imports), `BLE001` (`except Exception:` trop large) | 1 150 (dont 651 `I001`, 241 `F401`, 138 `F821`, 70 `BLE001`) |
| `mypy` | `backend/app/core` seulement, progressif (`follow_imports = silent`, `ignore_missing_imports`, fonctions sans annotation non vérifiées) | `pyproject.toml` | 204, dans 33 fichiers |
| ESLint | frontend | `frontend/eslint.config.js` : recommandées de JavaScript, de typescript-eslint, et le jeu `essential` d'eslint-plugin-vue ; `no-explicit-any` en avertissement | 1 451, dont 1 385 `any` explicites |
| `knip` | dépendances du frontend (inutilisées, absentes de `package.json`, binaires, imports introuvables) | détection automatique (Vite, Vitest, Playwright, ESLint) | 0 (`vue3-swatches`, seule erreur de départ, retiré le 2026-12-30 : [FRONT-6](../archive/audit_architecture.md#front-6), point 4) |

Le jeu `essential` d'eslint-plugin-vue est celui des erreurs ; ses jeux `strongly-recommended` et
`recommended` ajoutent des conventions de présentation (ordre des attributs, retours à la ligne)
qui noieraient le signal. `no-undef` est coupé pour TypeScript et Vue (vue-tsc vérifie déjà les
noms, et connaît les types du DOM). La mise en forme (`ruff format`) n'est pas imposée : elle
réécrirait tout le dépôt.

**Le cliquet** (`tools/quality/ratchet.py`). Tout corriger d'un coup n'était ni sûr (un import
« inutilisé » peut enregistrer un modèle ; réordonner les imports touche 400 fichiers en cours de
modification) ni utile. Pour chaque analyseur, le script compte les erreurs **par fichier et par
règle**, et compare ce compte à une référence versionnée (`tools/quality/baselines/<outil>.json`) :

- un compte en **hausse** fait échouer la commande, avec la liste des erreurs du couple concerné
  (annotations GitHub en CI) ;
- un compte en **baisse** est signalé : on resserre la référence (`--update`), qui devient le
  nouveau plafond — le seuil ne fait que baisser ;
- `BLE001` (ruff) est seulement signalé, jamais bloquant, comme le demandait l'audit ; un `any`
  explicite de plus, lui, bloque (« le nombre de `any` ne doit plus augmenter »).

Pourquoi des comptes par (fichier, règle) plutôt que des lignes : une erreur existante qui se
déplace parce qu'on a ajouté du code au-dessus ne doit pas passer pour nouvelle ; et pourquoi une
référence versionnée plutôt qu'une comparaison avec la branche principale : un seul passage, sur un
seul arbre, le même en local et en CI, sans dépendre de l'historique Git.

    backend/.venv/bin/python tools/quality/ratchet.py all              # les quatre, comme la CI
    backend/.venv/bin/python tools/quality/ratchet.py eslint --update  # après avoir corrigé
    cd frontend && npm run lint                                        # ESLint seul, tout afficher

Un fichier renommé ou une règle ajoutée fait monter des comptes : `--update` l'accepte en le
signalant, et le changement de la référence se voit dans la demande de fusion. Outils installés par
`backend/requirements-dev.txt` (ruff, mypy) et les `devDependencies` du frontend (ESLint,
typescript-eslint, eslint-plugin-vue, knip). Test du mécanisme : `test_quality_ratchet.py`.

**Au commit** (décision du 2026-12-31). Les nouvelles erreurs ne se découvraient qu'en CI, une heure
après le commit, souvent d'une autre session du même dépôt. Le crochet avant commit
(`tools/git-hooks/check_quality.py`, branché par `install.sh --dev` avec celui du contrat de l'API,
§ 5.J) lance le cliquet ruff et ESLint sur les seuls fichiers ajoutés ou modifiés par le commit
(`ratchet.py <outil> --files …`, qui ne compare que leurs comptes), en une ou deux secondes. Comme
pour le contrat, il lit l'index, extrait dans un dossier temporaire, et pas le disque : une erreur
non indexée d'une autre session ne bloque pas. Une nouvelle erreur arrête le commit, avec sa liste ;
passer outre une fois : `SKOLASTIX_SKIP_QUALITY=1 git commit …`. knip reste à la CI.

**mypy au commit** (décision du 2027-01-02). mypy s'est ajouté au crochet après un commit qui
avait cassé la CI sur un type. Il ne peut pas se limiter aux fichiers indexés : un changement de
signature dans un fichier casse un appel dans un autre. Le crochet lance donc `ratchet.py mypy` sur
toute sa portée (`[tool.mypy]` de `pyproject.toml`), mais seulement si le commit touche du Python
de `backend/app` hors des tests, `pyproject.toml` ou `tools/quality/stubs/`. Son cache est gardé
d'un commit à l'autre dans le dossier git commun (`.git/skolastix-mypy-cache`, par la variable
`MYPY_CACHE_DIR`) : le dossier temporaire change à chaque commit, mais mypy reconnaît un fichier
inchangé à son contenu. Environ dix secondes la première fois, une seconde ensuite.

**Corrigé en passant**, sans risque : cinq boucles `for _ in …` qui masquaient la fonction de
traduction `_` (ruff `F402` : un `_("…")` ajouté plus tard dans ces fonctions aurait levé
`UnboundLocalError`) ; deux f-strings sans paramètre ; un caractère NUL littéral dans
`GenericList.vue` (`NULL_GROUP_BUCKET_KEY`, écrit désormais `'\u0000__null__'`, même valeur : c'est
lui qui faisait passer le fichier pour binaire à `grep`) ; une propriété `isDetailedView` de
`TimetableGrid.vue` morte, en conflit avec celle du store (`vue/no-dupe-keys`).

**`ruff` ramené à zéro (2026-12-31).** Corrections sûres de ruff d'abord (`I001`, `F401`), puis le
reste à la main, sans changer le comportement. Les règles qui en sortent, pour tout code nouveau :

- **Annotation d'un modèle d'un autre fichier** (`Mapped["Subject"]`, `db: "Session"`) : le nom
  s'importe sous `if TYPE_CHECKING:`, jamais à l'exécution (les modèles se référencent en cycle ;
  SQLAlchemy résout ces noms par son registre, pas par l'import). Aucun des 136 `F821` n'était un
  vrai nom manquant à l'exécution.
- **Fichiers d'enregistrement dont l'ordre d'import compte** : `# ruff: noqa: I001` en tête, avec
  un commentaire qui dit pourquoi. C'est le cas de `core/models/__init__.py` (Base et modèles du
  socle, puis modules à effets de bord, puis `load_modules`) et des `models/__init__.py` de
  `base_school`, `base_school_french`, `timetable_base` et `timetable_preparation` : leur ordre est
  celui de définition des tables (`Base.metadata.tables`), que suit la suppression en cascade
  (`_cascade_delete_dependents`), et, pour `timetable_base`, celui des paramètres système de la
  page Réglages. Les autres `__init__.py`, `main.py` et `conftest.py` ont été triés : une empreinte
  de l'application (tables et colonnes dans l'ordre, relations, paramètres système, rubriques,
  rapports, champs stockés, règles d'unicité, routes, schéma OpenAPI) est restée identique avant et
  après, à l'ordre près de deux dictionnaires lus seulement par clé (codes d'erreur, propriétaires
  des champs d'extension).
- **Import gardé pour son effet de bord** : `# noqa: F401` avec la raison ; les modèles du socle
  que donne `core/models/__init__.py` sont listés dans son `__all__`.
- **`except Exception` voulu** (une base en panne ne bloque pas les autres, arrêt « au mieux »
  d'un calcul, erreur de code métier rendue au formulaire…) : `# noqa: BLE001 — <raison>`, raison
  obligatoire ; sinon, l'exception attrapée est restreinte (`inspect.signature` : `TypeError`,
  `ValueError` ; `python_type` d'un type SQLAlchemy : `NotImplementedError`). Le script de la vidéo
  de démonstration (`user_doc/demo_video/`), fait d'étapes « au mieux », porte un
  `# ruff: noqa: BLE001` de fichier.

**`mypy` ramené à zéro (2026-12-31)**, sur sa portée inchangée (`backend/app/core`, fonctions
annotées seulement) : 198 erreurs, dont 70 `attr-defined`, 46 `union-attr`, 32 `assignment`, 28
`arg-type`, 13 `var-annotated`. Sans changement de comportement ; aucun `None` non traité ne s'est
révélé atteignable (chaque garde ajoutée s'appuie sur une validation ou un filtre déjà là). Les
règles qui en sortent, pour tout code nouveau du socle :

- **Ce que SQLAlchemy ou le socle posent à l'exécution sur un modèle** (`__table__`,
  `__tablename__`, `id`, `_fields`, `_extra_fields`, drapeaux `_via_crud_mixin_*`) est déclaré
  sur `CRUDMixin` dans un bloc `if TYPE_CHECKING:` — vu de mypy seul, jamais des annotations que
  lit le déclaratif. Une fonction générique qui reçoit un modèle SQL l'annote
  `type[CRUDMixin]` (`relation_names.py`, `ReportDef.model`), pas `type`. Même procédé pour un
  mixin qui suppose des colonnes (`HasUserAccount` : `user_id`, `user`, et `CRUDMixin` comme base
  pour mypy seulement, d'où ses `super().create()`).
- **Le mapper d'un modèle** : `model_mapper(model)` (`core/models/base.py`), typé `Mapper[Any]` ;
  `sqlalchemy.inspect(cls)` sur une classe quelconque est annoté `Optional[Any]` par SQLAlchemy.
- **INSERT, UPDATE, DELETE sur une table** : `sql_table(Model.__table__)` (ou
  `sql_table(relation.secondary)`) rend la `Table`, vérifiée, que SQLAlchemy annote `FromClause`
  (sans `insert`/`update`/`delete`) ; `execute_dml(db, instruction)` rend le `CursorResult` dont on
  lit `rowcount` ou `inserted_primary_key` (`Session.execute` est annoté `Result`).
- **Attributs ambiants d'une session** (`skolastix_user_id`, `skolastix_audit_user_id`,
  `klepsydrix_language`, gardes `_syncing_…`) : lus par `getattr(db, nom, None)` (absents d'une
  session neuve), écrits par `ambient(db).nom = …` (`core/system_mode.py`, protocole
  `AmbientSession`) ; pas de sous-classe de `Session`, que `sudo` recopie par `vars()`.
- **Valeur `Optional` qu'un invariant rend présente** : `assert x is not None` suivi de l'invariant
  en commentaire (« `_collect` écarte les colonnes « id » », « clé étrangère RESTRICT »…), ou une
  propriété qui porte l'assertion une fois pour toutes quand le cas revient
  (`ExchangeField.relation_key`, `RelationField.link_key`, `DatabaseConfig.sqlite_directory` /
  `postgresql_host`, que la validation de `instance.yaml` exige selon le moteur). Un paramètre qui
  vaut `None` par défaut s'annote `Optional[…]`.
- **`cast` et `# type: ignore`** : seulement avec un code d'erreur et la raison. Il reste quatre
  `ignore` : trois `[valid-type]` dans `api/generic.py` (`List[row_schema]` et les paramètres
  `payload: payload_schema` des routes de création et de modification : schémas pydantic créés à
  l'exécution, que FastAPI lit dans l'annotation ; dans le corps, `body: BaseModel = payload`
  retrouve un vrai type) et un `[list-item]` dans `mailer.py` (`recipients=[adresse]` : pydantic
  valide le texte en `NameEmail`). Deux `cast` : le `CursorResult` de `execute_dml` et
  `ambient(db)`.

**`mypy` étendu aux modules (2026-12-31), premier lot** : `base_school` (51 erreurs : 24
`arg-type`, 12 `assignment`, 7 `prop-decorator`, 4 `attr-defined`, 3 `override`, 1
`var-annotated`), `base_school_french` (123 : 56 `attr-defined`, 34 `assignment`, 12 `override`, 7
`arg-type`, 6 `var-annotated`, 5 `misc`, 2 `union-attr`, 1 `index`), `timetable_french` (28) et
`llm_base` (7), tous à zéro et ajoutés à `files` (`pyproject.toml`), sans leurs tests. Les erreurs
nées d'un motif propre aux modules se règlent une fois pour toutes, de la même façon partout :

- **`ModelExtension`** (la plupart des `attr-defined` et des `misc` « `create` undefined in
  superclass ») : mypy ne voit pas `apply_extension`, ni dans l'extension (`self` n'a pas les champs
  du modèle étendu, `super().create()` n'existe pas) ni ailleurs (`School.uai` est inconnu). Il ne
  sait ni fusionner deux classes ni calculer une classe de base ; un greffon de mypy qui ajouterait
  au modèle les champs de ses extensions a été écarté (il modifierait le type d'un autre fichier,
  ce que le cache incrémental de mypy ne suit pas). Deux déclarations, vues de mypy seul et
  décrites dans `core/modules/extension.py` (« Typage ») : la classe de base de l'extension est,
  sous `TYPE_CHECKING`, la classe étendue (`_SchoolExtension = School`, `ModelExtension` à
  l'exécution) ; un fichier qui lit un champ ajouté importe, sous `TYPE_CHECKING`, l'extension sous
  le nom du modèle (`from …base_school_french.models.school import SchoolFrench as School`). Une
  extension qui a besoin de ce qu'ajoute un module dont elle dépend part de son extension
  (`SystemSettingSiecle` de `SystemSettingSchool`, `CourseSts` de `CoursePlanning` de
  `timetable_preparation`) ; une relation vers un modèle étendu se redéclare sous `TYPE_CHECKING`
  avec le type de l'extension (`CourseSts.modality: Mapped[Optional[ModalitySts]]`) — sauf une
  liste, invariante pour mypy, lue alors par un `cast` (`Course.divisions`).
- **Surcharges de `create`/`update`** (`override`) : une surcharge de module relaie les options par
  `**kwargs` (règle 2 des extensions) ; `SystemSetting.create/update` déclaraient
  `bypass_grid_checks` en position, que mypy refusait de voir disparaître. Il est devenu un
  paramètre nommé (`*, bypass_grid_checks=False`) : personne ne le passait en position.
  `TransientModel.read` redéfini par un assistant reprend les `Optional` du socle.
- **`@exposed` au-dessus de `@property`** (`prop-decorator`) : mypy refuse tout décorateur posé
  sur `@property`. L'ordre ne peut pas s'inverser (`@exposed` remplace la propriété par une
  sous-classe qui porte `info`, que lit le schéma de l'API) : le code d'erreur est coupé dans
  `pyproject.toml` (`disable_error_code`), la propriété reste vue comme telle.
- **Variable réutilisée** d'une étape à l'autre d'un import (`existing`, `occupant` : une matière,
  puis un MEF, puis un enseignant ; 17 erreurs dans `wizards/sts_import.py`) : `allow_redefinition = true`, mypy retype la
  variable à chaque affectation, et vérifie la suite avec ce type.
- **Mixin qui suppose un CRUD** (`StsComplianceMixin`, `HasDocumentLanguage`) : comme
  `HasUserAccount`, `CRUDMixin` pour base sous `TYPE_CHECKING`, ou la colonne attendue déclarée
  sous `TYPE_CHECKING`.
- **Divers, dans le socle** : `string_length(Model.__table__.c.nom)` (`core/models/base.py`) lit la
  longueur d'une colonne `String(n)` (le type d'une colonne est annoté `TypeEngine`) ;
  `execute_dml` pour un `rowcount` ; `Optional` explicites (champs des `dataclass` des flux
  SIECLE et STS-web, paramètres) ; `.tuples()` pour un `dict(...)` construit sur des lignes.

**Un vrai bogue** trouvé (`arg-type`) : `Student._close_class_part_links_outside_division`
filtrait sur `ClassPart.division_id`, un champ lié (propriété Python) ; lue sur la classe, la
comparaison valait `True` (`WHERE true`). Changer la classe d'un élève et lui ajouter une partie de
la nouvelle classe dans le même enregistrement supprimait ce nouveau lien. Le filtre passe par la
partition (`Partition.division_id`) ; test `test_changer_de_classe_garde_les_liens_de_la_nouvelle_classe`
(`backend/tests/test_student_without_division.py`), qui échouait avant. Les trois `union-attr`
étaient des invariants (`assert` commenté) ou un effet de la variable réutilisée. Aucun
`# type: ignore` dans ces modules ; un `cast` (`Course.divisions`, ci-dessus).

**Deuxième lot (2026-12-31)** : `timetable_base` (163 erreurs : 59 `attr-defined`, 28 `arg-type`,
17 `assignment`, 17 `misc`, 17 `var-annotated`, 8 `union-attr`, 6 `index`, 6 `override`, 3
`list-item`, 1 `no-redef`, 1 `operator`) et `timetable_preparation` (146 : 61 `attr-defined`, 23
`assignment`, 21 `override`, 15 `union-attr`, 9 `arg-type`, 9 `var-annotated`, 5 `misc`, 3
`operator`), à zéro et ajoutés à `files`. Mêmes règles que le premier lot (toutes les extensions de
ces deux modules prennent la classe étendue pour base sous `TYPE_CHECKING` ; `TeacherPlanning` part
de `TeacherTimetable`), plus :

- **Le pas horaire** : `standard_timeslot_duration(db) -> int` (`timetable_base/models/system_settings.py`)
  remplace les `int(SystemSetting.get_system_setting_value(db, "STANDARD_TIMESLOT_DURATION"))` de
  `timetable_base` (créneaux, composition, multiples du pas, assistant « Grille horaire ») ; la
  surcharge du module lève toujours la `ValueError` d'une valeur absente ou non numérique.
- **Lecteur d'un champ ajouté dans le fichier même de l'extension** (`service_planning.py`, dont
  les fonctions lisent `alignment_id`, `repartitions`… du service) : le nom du modèle y désigne la
  classe de base de l'extension, il ne peut pas être réimporté sous un autre type. Un alias de fin
  de fichier, `_PlannedService` (l'extension pour mypy, `Service` à l'exécution), sert aux
  fonctions écrites plus haut ; une relation vers le modèle étendu déclarée dans ce fichier
  (`service` d'une répartition, `services` d'un alignement) se déclare sous `TYPE_CHECKING` avec le
  type de l'extension, et dans le `else` telle quelle, pour SQLAlchemy.
- **Une relation du module lui-même** vers un modèle qu'il étend (`Course.teachers`) : l'import
  d'annotation, déjà sous `TYPE_CHECKING`, prend l'extension sous le nom du modèle
  (`TeacherTimetable as Teacher`) ; SQLAlchemy lit le nom écrit dans `relationship("Teacher")`.
- **Mixin de méthodes d'un seul modèle** (`CoursePlacementActions`, première base de `Course`) :
  `CRUDMixin` pour base sous `TYPE_CHECKING`, colonnes lues déclarées sous `TYPE_CHECKING`, et
  `_as_course(self)` (un `cast` documenté) là où le cours lui-même est passé à une fonction qui
  attend un `Course` — mypy refuse d'annoter `self` d'une sous-classe.
- **Gardes de réentrance d'un module** posées sur la session : un protocole local et sa vue
  (`_PlanningGuards`, `_guards(db).nom = …`), comme `AmbientSession` dans le socle, qui ne connaît
  pas les noms des modules.
- **`__actions__`** est déclaré sur `CRUDMixin` sous `TYPE_CHECKING`
  (`ClassVar[list[dict[str, Any]]]`) : une extension le complète (`Service.__actions__ + […]`).
- **Divers** : `Student.gender` annoté `Mapped[Optional[Gender]]` (la colonne est un `Enum(Gender)`) ;
  une fonction générique de l'impression reçoit `type[Base]` ; une variable qui change de forme
  d'une branche à l'autre (`ResourcePreference`, grille par période ou par semaine) prend un nom par
  forme ; `.tuples()` pour un `dict(...)` construit sur des lignes ; un marqueur du registre de
  SQLAlchemy écarté par `isinstance(model, type)`.

Chaque `union-attr` a été vérifié : tous étaient des invariants (`assert` commenté : liens MEF ↔
classe, les sept lignes de `GridDaySettings` et le pas horaire posés à l'installation, cours placés
filtrés sur `timeslot_id`, élèves sans classe écartés en amont, service lié à un groupe, ligne
enregistrée…) ou un effet du typage (dictionnaires non annotés). Les champs liés (propriétés
Python, dont les `related_field`) ont été recherchés dans les requêtes des deux modules : aucun n'y
figure, pas de nouveau `WHERE true`. Restent un `# type: ignore[no-redef]` (`Timeslot.active`,
expression SQL du même nom, idiome de SQLAlchemy) et trois `cast` (`_guards`, `_as_course`, les
lignes de discipline d'un enseignant, liste invariante comme `Course.divisions`).

**Troisième lot (2026-12-31)** : `timetable_solver`, hors moteur Timefold (98 erreurs dans 14
fichiers : 28 `assignment`, 18 `override`, 12 `attr-defined`, 10 `arg-type`, 10 `var-annotated`, 7
`index`, 6 `union-attr`, 2 `misc`, 2 `truthy-function`, 1 `call-arg`, 1 `operator`, 1
`return-value`), à zéro et ajouté à `files`. Mêmes règles que les deux premiers lots (lecteurs d'un
champ ajouté par `timetable_base` : `DivisionTimetable`, `TeacherTimetable`, `SchoolTimetable`,
`SubjectTimetable` importés sous `TYPE_CHECKING` sous le nom du modèle ; `Optional` des
`TransientModel.read` redéfinis ; `.tuples()` pour un `dict(...)` construit sur des lignes ;
`rows: list` pour les lignes d'un modèle virtuel, comme `StsAuditLine`), plus :

- **Moteur Timefold exclu pour l'instant** (lot 4, à traiter, avec diagnostic) : 511 erreurs, dont
  490 dans `timefold_engine/constraints.py` et 18 dans `room_constraints.py` (170 `attr-defined`,
  166 `arg-type`, 136 `misc` « Cannot infer type of lambda » : mypy n'infère pas les lambdas des
  flux de contraintes de Timefold, typés par des variables génériques `A`, `B`…). Une section
  `[[tool.mypy.overrides]]` de `pyproject.toml` (`module =
  "backend.app.modules.timetable_solver.models.timefold_engine.*"`, `ignore_errors = true`) tait
  leurs erreurs ; les fichiers restent analysés, pour les types qu'y lisent les autres. Préférée à
  un motif de plus dans `exclude` : elle vise un nom de module plutôt qu'un chemin, et
  `warn_unused_configs` la signale si le module disparaît. Le code Java (`java_heatmap_hook/`)
  n'est pas concerné. Section retirée au quatrième lot (ci-dessous).
- **Le moteur compilé** (`klepsydrix_solver_py`, PyO3) est installé sans `.pyi` ni `py.typed` : il
  est vu `Any` par l'`ignore_missing_imports` général. Pas de fichier de types local : il recopierait
  à la main les signatures Rust et divergerait sans bruit ; l'interface est couverte par les tests
  des moteurs et de parité WASM.
- **Contrat `run_solve`** : un protocole, `RunSolve` (`engine_protocol.py`), avec `on_metrics`
  facultatif, que passe l'orchestrateur et qu'acceptent les deux moteurs ; le `Callable` figé à
  quatre arguments le refusait (`call-arg`).
- **Champ lié généré par un mixin** (`HasResourceConstraint`, posé par `__init_subclass__` avec
  `setattr`) : ceux que lit du code typé sont déclarés sur le mixin sous `TYPE_CHECKING`
  (`max_gap_hours_per_week: Optional[int]`). `Course.divisions` prend, comme `Course.teachers`,
  l'extension sous le nom du modèle (`DivisionTimetable as Division`).
- **Le pas horaire** : `standard_timeslot_duration(db)` dans `half_board_collection.py` et
  `sites_collection.py`, sans changement de comportement. Leur repli sur 30 minutes ne servait
  jamais : la surcharge de `timetable_base`, dont dépend le module, lève déjà la `ValueError` d'une
  valeur absente ou non numérique.
- **Divers** : `Sequence` pour une liste seulement lue (`divisions` de `gather_half_board_data` et
  `gather_sites_data`) ; `AuthenticationError` importé de `multiprocessing` (la même classe que celle
  de `multiprocessing.connection`, où typeshed ne la déclare pas) ; boucle de remontée au cours de
  premier niveau écrite avec `:=` pour garder un `int`.

Chaque `Optional` signalé (`union-attr`, `index`, `misc` « `None` not callable ») a été vérifié :
tous sont des invariants, `assert` commenté (fil du canal de l'exécuteur lancé après la création du
`Listener` ; bail « current » qui suppose la ligne du calcul, `lease_status` ; demande « en file »
lue en base ; salle-feuille lue dans la table de fermeture, dont les clés étrangères suppriment en
cascade ; `explain` et `compute_heatmap`, facultatifs dans le contrat, fournis par les deux moteurs
du placement). Dans `_notify_job_end`, une ligne de calcul absente sortait déjà (demandeur vide) :
le test `if not job: return` le dit. Les attributs lus dans les requêtes de tout le module, Timefold
compris (`filter`, `where`, `select`, `order_by`, `in_`…), ont été relevés et vérifiés un à un sur
les modèles chargés : tous sont des attributs SQL, aucun champ lié, pas de nouveau `WHERE true`.
Aucun `# type: ignore` ni `cast` dans ce lot.

**Quatrième lot (2026-12-31) : le moteur Timefold** (`timetable_solver/models/timefold_engine/`),
511 erreurs (490 dans `constraints.py`, 18 dans `room_constraints.py`, 3 dans les adaptateurs : 170
`attr-defined`, 166 `arg-type`, 136 `misc` « Cannot infer type of lambda », 18 `operator`, 10
`union-attr`, 6 `var-annotated`, 4 `assignment`, 1 `method-assign`), à zéro ; la section
`[[tool.mypy.overrides]]` (`ignore_errors`) est retirée. Le code Java (`java_heatmap_hook/`) n'est
pas touché.

*Diagnostic.* Ni nos fonctions de contraintes, déjà annotées (`ConstraintFactory` → `Constraint`),
ni le paquet `timefold`, typé (`py.typed`, flux génériques `UniConstraintStream[A]`…) :
`for_each(PlanningCourse)` donne bien un `UniConstraintStream[PlanningCourse]`, et les lambdas
passées directement aux flux (`.filter`, `.penalize`, clés de `.group_by`) s'infèrent. Les 442
erreurs de lambdas (136 `misc`, et les 170 `attr-defined` et 136 `arg-type` qui les accompagnent)
sont toutes dans un `Joiners.*(lambda …)` ou un `ConstraintCollectors.*(lambda …)` (196 appels).
Ces fonctions sont génériques (`equal(Callable[[A], A_]) -> 'BiJoiner[A, A]'`), et leur type de
retour est une classe **Java** (`BiJoiner`, `TriJoiner`, `UniConstraintCollector`…), que le paquet
importe de `ai.timefold.solver.core.api.score.stream.*` sous `TYPE_CHECKING` : un module que seul
JPype fournit, à l'exécution, sans fichier de types. Vu `Any` (`ignore_missing_imports`), ce retour
ne relie plus le joiner au flux qui le reçoit : les variables `A`, `B` restent libres, mypy vérifie
le corps de la lambda avec `A` pour type (« "A" has no attribute "timeslot" ») et aucune surcharge
ne convient (« Cannot infer type of lambda », `arg-type` sur la première surcharge).

*Options mesurées.* (a) Annoter nos fonctions avec les génériques de Timefold : 0 erreur en moins,
les flux sont déjà bien typés, c'est le joiner qui ne l'est pas. (b) Remplacer les lambdas par des
fonctions nommées typées : 196 fonctions à écrire, et jpyinterpreter, qui traduit en bytecode Java
toute fonction appelée depuis un flux, **lit leurs annotations** pour typer le code Java (fonction
`copy_type_annotations` du paquet `_jpyinterpreter`, installé avec Timefold) : écarté, risque de
comportement. (c) Un stub local minimal des classes Java génériques : **retenu**.
`tools/quality/stubs/ai/timefold/solver/core/api/score/stream/` (`uni.pyi`, `bi.pyi`, `tri.pyi`,
`quad.pyi`, `penta.pyi`), ajouté à `mypy_path`, déclare `BiJoiner[A, B]`, `TriJoiner[A, B, C]`,
`QuadJoiner`, `PentaJoiner` et les quatre `…ConstraintCollector`, sans méthode (le code Python ne
les appelle jamais). Mypy relie alors le joiner au flux par le contexte, et les lambdas s'infèrent :
511 → 85 erreurs, sans toucher une ligne de code. Pas de `disable_error_code` sur le module :
`arg-type` est justement ce qui détecte une lambda de joiner de la mauvaise arité. (d) Garder
`ignore_errors` : inutile.

*Les 85 restantes*, corrigées sans changer le bytecode d'une seule fonction ni lambda (vérifié en
compilant les deux versions : les 815 objets de code de `constraints.py` et les 72 de
`room_constraints.py` sont identiques, sauf le code de niveau module de `constraints.py`, qui
évalue les deux annotations `windows` ci-dessous) :

- **Annotations lues par jpyinterpreter, laissées telles quelles.** Règle du moteur Timefold : les
  annotations des classes de planification (`@planning_entity`, `@planning_solution`, faits) et des
  fonctions appelées depuis un flux typent le code Java généré ; on n'y ajoute pas d'`Optional` pour
  mypy. Seule exception, sans effet : `windows: list = None` devient `typing.Optional[list] = None`
  (`_gap_minutes_for_single_week_view`, `_weekly_gap_minutes`) — jpyinterpreter ajoute déjà
  `NoneType` au type d'un paramètre dont le défaut est `None`, le type Java est le même. Le score
  vide des deux solutions (`score: Annotated[HardMediumSoftScore, …] = None`, et `HardSoftScore`
  des salles) garde un `# type: ignore[assignment]` ; les deux adaptateurs ne passent plus
  `score=None`, le défaut du champ.
- **Invariants que mypy ne suit pas d'une lambda à l'autre** (`# type: ignore[code]` sur la ligne,
  avec la raison ; 52 lignes, expliquées en tête des règles de `constraints.py`) : « variables de
  planification renseignées (for_each) » — `for_each` ne garde que les entités dont chaque variable
  de planification est renseignée (docstring de `ConstraintFactory.for_each`), donc `timeslot` et
  `week_type` d'un cours ne sont jamais `None` dans ces flux (14 lignes,
  `weeks_overlap(c.week_type, …)` surtout) ; « None écarté par un filtre précédent du flux » — un
  `.filter(lambda rc: rc.x is not None)` plus haut, que la lambda suivante ignore (37 lignes :
  plafonds des contraintes de ressource, créneau, salle). La 52e : `_windows(windows)` (`_windows` accepte `None`, son corps le teste).
  Chacune a été relue contre son flux. L'alternative, des `assert` dans les lambdas, changerait le
  bytecode traduit en Java.
- **Divers** : annotations de variables locales (`by_demand_key`, `clusters`, `merged`, `bounds`,
  `totals`, `site_segments_by_course` ; sans bytecode) ; `PlanningScore.__init__ = …` (correctif posé
  à l'import) garde un `# type: ignore[method-assign]`.

*La CI n'installe pas Timefold* pour les analyseurs (décision du 2026-12-31 : le job `lint` de
`ci.yml` garde ses seuls fichiers `requirements.txt` et `requirements-dev.txt`). En CI, `timefold`
est donc vu `Any` (`ignore_missing_imports`) : mypy y passe à 0, mais les flux de contraintes ne sont
vérifiés contre les vrais types qu'en local, dans l'environnement Python de développement qui contient Timefold.

### N. SQLite, index des clés étrangères, collecte du solveur en lot, surcoût fixe des requêtes (2026-12-30)

Audit d'architecture du 2026-12-29, vague 1 : [BACK-3](../archive/audit_architecture.md#back-3),
[BACK-7](../archive/audit_architecture.md#back-7), [BACK-1](../archive/audit_architecture.md#back-1) point 2 et
[BACK-8](../archive/audit_architecture.md#back-8) point 3. Mesures sur une copie de la base de démonstration,
administrateur connecté par la vraie chaîne d'authentification (cookie signé), à chaud :

| Opération | Avant | Après |
|---|---|---|
| Lecture simple (`GET timeslots/1`) | 23 requêtes, dont 7 doublons exacts | **12**, aucune en double |
| Ouverture de la grille (8 listes) | 10 223 requêtes, 19,95 s | 10 124 requêtes, **3,0 s** |
| Liste `courses` (2 pages) | 6 244 requêtes, 14,9 s | 6 216 requêtes, **2,2 s** |
| Score (`GET /api/solver/score`) | 10 115 requêtes, 2,70 s | **99 requêtes, 0,80 s** |
| Problème du solveur (`preview=true`) | 11 114 requêtes, 2,47 s | **112 requêtes, 0,69 s** |
| Aide au placement serveur, un cours | 10 115 requêtes, 16,2 s | 99 requêtes, 9,5 s (le calcul domine) |

Les listes gardent leurs requêtes (champs calculés ligne par ligne : BACK-2, vague 2) ; c'est l'index
qui les rend rapides.

**1. Réglages des connexions SQLite** (`core/models/base.py`). Un écouteur `connect` sur toutes les
connexions SQLite du processus pose `foreign_keys = ON` et `busy_timeout = 10000` (10 s d'attente
d'un verrou au lieu de 5) ; `use_sqlite_wal(engine)`, appelé par `db_registry.engine_for` pour les
seules bases de l'instance, pose `journal_mode = WAL` et `synchronous = NORMAL`. Le WAL est un état
du fichier (il crée `-wal` et `-shm` à côté de la base, effacés à la fermeture de la dernière
connexion ; `delete_database` et la restauration les effacent aussi) : un fichier seulement
inspecté (sauvegarde à restaurer, `restore_check`) n'est pas converti. Il exige un disque local.

**Clés étrangères appliquées.** Les `ON DELETE CASCADE` / `SET NULL` du schéma s'appliquent désormais
sous SQLite comme sous PostgreSQL, et une référence vers une ligne absente est refusée. La cascade
Python (§ 15.H, `_cascade_delete_dependents`) reste la règle — elle passe avant SQLite, avec les
`@constrains` — ; la base devient le filet. Deux conséquences :

- **Recréer une table SQLite** (copie, `DROP TABLE` de l'ancienne, renommage : `rebuild_sqlite_table`,
  `relax_not_null`, `set_server_default`, `set_foreign_key_ondelete`, `drop_column`, `drop_columns` de
  la purge) déclencherait les `ON DELETE CASCADE` des tables qui la référencent : le `DROP TABLE` vide
  d'abord la table (vérifié : les enfants disparaissent). D'où
  `sqlite_foreign_keys_suspended(engine)`, la procédure documentée par SQLite : clés suspendues hors
  transaction, rétablies avant de rendre la connexion au pool. La mise à niveau des modules
  (`upgrade_database`, scripts `pre_`/`post_` compris) et la purge d'un module l'utilisent ; les
  fonctions qui recréent une table **refusent** de s'exécuter sans elle
  (`assert_sqlite_foreign_keys_suspended`), plutôt qu'une perte silencieuse. Un script de migration
  qui recrée une table n'a rien à faire de plus : il tourne déjà dans ce cadre. L'installation d'une
  base neuve, elle, garde les clés appliquées (vérifié par `init_demo.py` complet : aucune violation).
- **Les tests** : le moteur SQLite en mémoire partagé (`db_test_utils.make_test_engine`) garde les
  clés **suspendues**. Appliquées, elles font échouer 255 tests de `backend/tests` sur leur seule
  préparation : les jeux de données créent des cours sans les lignes de référence que supposent les
  valeurs par défaut (`Course.modality_id = 1`, `weighting_coefficient_id = 1`, posées par `init_db`
  dans une vraie base). Vérifié : avec ces deux lignes posées, les tests concernés passent (1 seul
  échec, un test qui insère après un retour arrière de sa propre préparation) — aucune suppression ni
  écriture de l'application ne viole une clé. `SKOLASTIX_TEST_SQLITE_FOREIGN_KEYS=1` les applique,
  pour refaire ce tri. Les tests qui créent leur propre moteur (fichiers temporaires) les ont, comme
  l'application. Reste à faire : poser ces lignes de référence dans les données de départ des tests,
  puis retirer l'exception.

**2. Index des clés étrangères** (BACK-3). Toute colonne `ForeignKey` est indexée par défaut
(`_index_foreign_key`, écouteurs `after_parent_attach` de `Table` et de `Column` : la table complète,
puis toute colonne ajoutée plus tard par l'extension d'un modèle). Pas d'index en plus pour une
colonne déjà en tête de la clé primaire (tables d'association), d'un index ou d'une contrainte
d'unicité, ni pour `index=True`/`unique=True`. **Dispense explicite** : `index=False` — utilisée par
les traces d'audit `create_user_id`/`write_user_id` de chaque table (jamais lues par clé, mises à jour
à chaque écriture ; seule la suppression d'un compte, rare, les parcourt). Nom : la convention de
SQLAlchemy, `ix_<table>_<colonne>`, tronquée avec une empreinte sous PostgreSQL. Les
`primary_key=True, index=True` (93 colonnes `id`) sont devenus `primary_key=True` : leur index
doublait celui de la clé primaire (ou le `rowid`) et ralentissait chaque écriture.

**Bases existantes.** `missing_schema` signale aussi les index déclarés absents (comparés sous leur
nom tronqué) et les index `ix_<table>_id` redondants que les modèles ne déclarent plus :
`detect_core_changes` y voit un ajout du socle, et la mise à niveau automatique (avec sa sauvegarde
préalable) crée les uns et supprime les autres (`add_missing_schema`). Seules les tables des modèles
chargés sont touchées. Mesure : la requête de composition des élèves passe d'un parcours complet de
`student_class_part_links` à un accès par index, et l'ouverture de la grille de 19,95 s à 3,0 s.

**3. Collecte du solveur en lot** (BACK-1 point 2, `course_placement_common.py`). Les cours du problème
sont lus avec leurs relations en une requête par relation (`course_placement_load_options()` :
enseignants, personnels, classes → partitions → parties de classe, groupes → parties de classe,
parties de classe, périodes, salles demandées → salle → sous-salles, et les mêmes pour les cours
enfants, lus par la collecte des sites) ; les classes avec leurs liens MEF ; les vœux avec leurs
périodes ; les contraintes avec leurs cours ou leurs classes ; le poids pédagogique de toutes les
matières en une requête ; les salles-feuilles de tous les groupes de salles en une requête
(`classroom_closure.leaf_classroom_ids_under_many`) ; les élèves des profils avec leurs parties de
classe et leur classe (`timetable_quality.student_profiles`) ; les lignes d'aménagement avec leur
dispositif (`student_timetable.active_adjustments`). Le score serveur, la lecture du problème
(calcul, score et aide au placement du navigateur) et l'aide au placement serveur en profitent. Test
de parité WASM / serveur inchangé et vert ; budgets resserrés (§ L).

**4. Surcoût fixe d'une requête** (BACK-8 point 3). Les 12 requêtes restantes, toutes distinctes :
l'identité et son compte (une jointure), le jeton d'écriture, les modules inactifs, le compte et ses
groupes vus par la session système (1 + une par niveau de groupes impliqués), deux lectures de droits,
la ligne demandée, et pour un créneau les deux paramètres de la grille (une requête) et l'heure
d'ouverture la plus matinale. Ce qui a changé :

- **plus de commit au milieu de la requête** : `get_write_token` lit le jeton par la connexion de la
  session, hors de l'ORM, sans commit. Le commit qu'il faisait expirait tous les objets de la
  session, et la session système (§ 18.M) était jetée avec la transaction : le compte et ses cinq
  requêtes de groupes étaient relus à l'identique. Une lecture sur la connexion de la session plutôt
  que sur une connexion à part (`engine.connect()`, proposée par l'audit) : sous SQLite en mémoire
  (`StaticPool`, les tests), une seconde connexion est la même connexion du pilote, et la rendre au
  pool annulerait la transaction de la requête ; une lecture sans commit suffit à ne rien expirer ;
- **la ligne `exclusive_mode_state` naît avec sa table** (écouteur `after_create`), et une base plus
  ancienne qui ne l'a pas la reçoit à sa mise à niveau (`row_missing`, ajout du socle ;
  `ensure_row` dans `apply_plan`) : la lecture du jeton ne la vérifie plus (une requête au lieu de
  deux). Les fonctions qui écrivent la ligne (demande d'un calcul, bail…) gardent leur filet ;
- **groupes chargés par niveau** : `lazy="selectin"` sur `User.groups` et sur
  `ResGroup.implied_groups` (`join_depth=4`, au-delà chargement à la demande), au lieu d'une requête
  par groupe. `current_db_user` lit l'identité avec son compte en une jointure, sans ses groupes
  (`lazyload`) : les droits les lisent sur la session système, les charger aussi dans la session de
  la requête doublerait ces requêtes ;
- **paramètres d'une même route en une requête** : `SystemSetting.get_system_setting_values(db, keys)`
  (`key IN (...)`), utilisé par le contexte de la grille des créneaux (`Timeslot._grid_context`) et
  par la collecte du solveur (pas horaire et récréations).

Test : `test_query_budgets.py::test_simple_read_fixed_overhead_with_real_authentication` (cookie de
session signé, `current_db_user` et `check_write_token` réels, groupes de `sync_rights`) : au plus 12
requêtes, et aucune refaite à l'identique. `test_sqlite_connection.py` vérifie les réglages des
connexions, la cascade appliquée par SQLite, la suspension des clés, les index (tous présents, aucun
doublon de clé primaire, colonnes d'audit sans index, colonne ajoutée par une extension, mise à niveau
d'une base ancienne) et la ligne du mode exclusif (créée avec la table, jeton lu sans valider la
transaction).

### O. Le dossier d'architecture vérifié : un fichier par section, renvois et chemins testés, listes générées (2026-12-30)

Audit d'architecture du 2026-12-29, [TRANS-2](../archive/audit_architecture.md#trans-2) point 3. Le dossier
faisait près de 13 000 lignes d'un seul tenant, et dérivait du code sans que rien ne le signale (des
routes `PUT` qui étaient des `PATCH`, « un seul `TransientModel` » quand on en comptait 21).

- **Un fichier par section, sans renuméroter.** `specs/architecture.md` n'est plus qu'un sommaire ;
  chaque section vit dans un fichier `NN-nom` de `specs/architecture/` et garde son numéro et ses lettres. Les
  renvois du code (« architecture.md § 16.F », plus de 600) restent justes sans être réécrits : on
  part du numéro dans le sommaire. Une section nouvelle prend le numéro suivant et son fichier ; une
  sous-section, la lettre suivante.
- **Les renvois et les chemins testés** (`backend/tests/test_architecture_docs.py`, dans la suite
  pytest, donc en CI sans étape de plus) : chaque fichier de section porte son numéro et figure au
  sommaire ; chaque « architecture.md § N » ou « § N.X » du dépôt (code, tests, documents) désigne
  une section et une sous-section (titre `### X.`) qui existent ; chaque chemin cité entre accents
  graves dans `specs/architecture/*.md` existe encore — chemin complet ou fin de chemin
  (`core/api/generic.py`, `GenericForm.vue`). Un chemin cité volontairement alors qu'il n'existe
  plus (ancien nom décrit comme tel, fichier produit à la construction, fichier d'Odoo) va dans
  `CITED_PATH_EXCEPTIONS`, avec sa raison ; une exception devenue inutile fait échouer le test.
  Un fichier simplement déplacé ne s'y ajoute pas : on corrige le texte.
- **Les listes générées.** Les listes qui suivent le code — modules et dépendances, routes
  (génériques et spécifiques, par module), ressources virtuelles `TransientModel`, paramètres
  système — ne s'écrivent plus à la main : `tools/docs/architecture_reference.py` les écrit dans
  [`reference-genere.md`](reference-genere.md), commité. Le même test vérifie qu'il suit le code
  (même principe que le contrat de l'API, § 5.J) ; la passe « socle » de la CI, qui charge moins de
  modules, saute cette vérification (les modules de la référence sont notés dans le fichier). Le
  texte des sections décrit les mécanismes et leurs raisons, et renvoie à la référence plutôt que de
  recopier une liste ou un nombre.
