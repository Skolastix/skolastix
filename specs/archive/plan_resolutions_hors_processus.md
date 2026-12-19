# Plan : sortir les résolutions du processus web

> **Statut : terminé le 18 décembre 2026** (lots 1 à 4), archivé. Conclusions durables dans
> [architecture.md](../architecture.md) §9.J (et §9.G, §15.T, §16.C, §27.D mis à jour) ; guide
> super-admin §2.8. Reste à observer sur un vrai Windows : desktop/README.md, point 10.

## 1. L'essentiel

**Objectif.** Pouvoir lancer Klepsydrix avec plusieurs workers uvicorn (`--workers N`) sans rien
casser au suivi des résolutions, et pouvoir isoler les calculs les uns des autres. Aujourd'hui
c'est impossible : tout l'état d'une résolution vit dans la mémoire du processus web qui l'a
lancée, et chaque calcul tourne dans un thread de ce processus (§2).

**Les acteurs.**

- **Le site** : les workers web (uvicorn). Ils répondent aux clics, affichent les pages, impriment.
- **L'exécuteur** : le chef de file des calculs, toujours **unique** par instance. Il tient la
  liste d'attente, démarre un calcul quand une place se libère, et sait où en est chacun (score,
  temps écoulé, phase).
- **Les calculs** : les résolutions en cours, `max_concurrent_solves` au plus en même temps.

**Deux réglages indépendants**, ajoutés à la section `timetable_solver` d'`instance.yaml`, celle
qui porte déjà le choix du moteur et du mode d'exécution :

```yaml
timetable_solver:
  engine: solverforge          # existant : solverforge ou timefold
  execution_mode: server       # existant : client (navigateur, défaut) ou server
  max_concurrent_solves: 8     # existant : calculs serveur simultanés
  server_executor: in_web      # NOUVEAU : où vit l'exécuteur, in_web (défaut) ou separate
  server_calculations: thread  # NOUVEAU : comment tourne chaque calcul, thread (défaut) ou process
```

**Ces deux réglages ne concernent que les calculs faits sur le serveur.** En `execution_mode:
client` (le défaut), le placement, l'attribution des salles et l'optimisation tournent dans le
navigateur : l'exécuteur n'a rien à faire. Il démarre quand même (en `in_web`, il ne coûte qu'un
thread qui attend), pour qu'un passage en `server` n'ait rien d'autre à changer.

- **`server_executor`** : `in_web`, l'exécuteur est logé dans le processus web, rien d'autre à installer,
  mais le site n'a alors qu'**un seul** worker. `separate`, l'exécuteur est un programme à part (son
  service systemd), le site peut avoir autant de workers qu'on veut, tous à égalité, qui lui parlent
  par un canal local (§5.5).
- **`server_calculations`** : `thread`, les calculs tournent dans le processus de l'exécuteur, économe en
  mémoire, mais un plantage de moteur emporte tous les calculs. `process`, chaque place de calcul a
  son processus, un plantage n'emporte que son calcul, au prix de la mémoire.

**Les quatre combinaisons** (exemple : 8 calculs au plus, 3 workers web quand c'est possible) :

| | `server_calculations: thread` | `server_calculations: process` |
|---|---|---|
| **`server_executor: in_web`** (1 worker) | **A** : 1 processus en tout, **exactement aujourd'hui** | **B** : 1 processus web + jusqu'à 8 processus de calcul |
| **`server_executor: separate`** (N workers) | **C** : 3 web + 1 exécuteur | **D** : 3 web + 1 exécuteur + jusqu'à 8 processus de calcul |

Le détail de chaque case (plantage, redémarrage, installation, usage recommandé) est au §5.4.

**Ce qui va en base.** Uniquement les **changements d'état** (demandée, en cours, terminée), dans la
table qui porte déjà le verrou d'écriture, `exclusive_mode_state` (§3). Ce qui bouge pendant un
calcul (score, temps écoulé, phase, place dans la file) reste dans la mémoire de l'exécuteur. Dans
les quatre cases, une résolution coûte **une seule écriture de plus qu'aujourd'hui**, au lancement
(§4).

**Isofonctionnalité.** La case A, valeur par défaut, est le fonctionnement d'aujourd'hui : mêmes
écrans, mêmes messages, même file d'attente, même bouton « Arrêter », arrêt immédiat. Un seul écart,
voulu et à accepter explicitement : une résolution en file **survit** au redémarrage du serveur,
alors qu'aujourd'hui elle est perdue sans prévenir (§4.4). Les cases B, C et D donnent à
l'utilisateur exactement le même comportement que A.

Le frontend n'est pas modifié. Les deux moteurs (SolverForge, Timefold) sont traités de la même façon :
tout se joue au-dessus de `SolverEngine`. Le mode client (WebAssembly) n'est pas concerné, il n'a
aucun état côté serveur.

## 2. Situation actuelle

Tout est dans `backend/app/modules/timetable_solver/models/solver_orchestration.py` :

- chaque résolution tourne dans un **thread** du processus web (`start_*_async` → `_run_job`) ;
- la file d'attente est un **sémaphore** du processus, `_SOLVE_SEMAPHORE`, de taille
  `timetable_solver.max_concurrent_solves`, toutes bases confondues (architecture.md §9.G) ;
- l'état de chaque base (statut, progression, temps écoulé, poignée `terminate_early`, demande
  d'arrêt) est un **dictionnaire en mémoire**, `SolverState._states` (architecture.md §16.C) ;
- seul le **verrou d'écriture** (le « mode exclusif ») est en base : `exclusive_mode_state`,
  dans `backend/app/core/exclusive_mode.py` (architecture.md §15.T).

Avec deux workers, les requêtes se répartissent au hasard entre deux processus qui ne partagent
rien :

1. **Suivi** : une fois sur deux, `/status` arrive au worker qui ne calcule pas et répond « pas de
   résolution » ; la barre de progression clignote.
2. **Arrêt** : « Arrêter » arrivé au mauvais worker n'interrompt rien, alors que l'interface
   annonce « Résolution annulée ». C'est le défaut le plus grave.
3. **Double lancement** : le test « déjà en cours ? » (`SolverState.get_status`) ne voit que son
   processus ; deux clics peuvent lancer deux calculs sur la même base.
4. **File** : chaque worker a son sémaphore, la limite de calculs simultanés est multipliée par N.
5. **Timefold** : chaque worker démarre sa propre JVM.

Trois autres points empêchent aussi `--workers N`, hors du solveur :

6. **Nettoyage au démarrage** : `main.py::lifespan` lève le mode exclusif à chaque démarrage, au
   motif qu'« aucune résolution n'est en cours juste après un boot ». C'est faux dès que les
   calculs ne vivent plus dans le processus web : un worker relancé lèverait le verrou d'un calcul
   qui tourne ailleurs.
7. **Mise à niveau des bases au démarrage** (`ensure_database_ready`) : N workers la lanceraient en
   même temps sur la même base.
8. **Limiteur de débit** de l'authentification (`core/rate_limit.py`) : compteur en mémoire,
   la limite devient N fois plus permissive.

Et, indépendamment du nombre de workers : un plantage de moteur (code natif Rust, JVM) pendant un
calcul fait tomber tout le processus, donc le site et tous les autres calculs.

Le pool d'impression, lui, ne pose pas de problème : il ne garde aucun état (architecture.md §22.J).

## 3. La table : `exclusive_mode_state`

### 3.1 Ce qu'elle contient aujourd'hui

Une table SQLAlchemy Core (pas un modèle ORM), **une seule ligne par base** (`id = 1`), dans
chaque base d'établissement :

| Colonne | Rôle |
|---|---|
| `exclusive_active` | Le verrou : vrai pendant qu'une résolution écrit dans la base |
| `exclusive_user` | Qui l'a posé |
| `exclusive_started_at`, `exclusive_ended_at` | Début et fin du dernier verrou |
| `write_token` | Jeton changé à chaque résolution terminée : les navigateurs savent qu'ils doivent recharger |

Le garde-fou `before_flush` refuse toute écriture ORM (HTTP 423) pendant que le verrou est posé, sauf
pour la session du solveur et les modèles exemptés (comptes, droits).

### 3.2 Pourquoi l'étendre, plutôt que créer une table

- **Même portée** : une ligne par base, exactement comme l'état d'une résolution (`SolverState`
  est déjà indexé par base).
- **Pas d'écriture en plus** : la prise en charge d'une demande pose le verrou, et la fin du calcul
  le lève. Ces deux écritures existent déjà ; le statut s'y ajoute **dans le même `UPDATE`**. Il
  devient du même coup impossible d'avoir un calcul « en cours » sans verrou, ou l'inverse.
- **Invisible de l'API générique** : table Core, donc jamais exposée par `/api/generic/*`. Les
  nouvelles colonnes en héritent sans liste d'exclusion à tenir.

### 3.3 Les colonnes ajoutées

Noms génériques (`job_*`) : la table appartient au socle (`core`), qui ne doit rien savoir du
solveur. Le socle décrit « un travail de fond qui tient le verrou d'écriture » ; le module
`timetable_solver` en est aujourd'hui le seul utilisateur, et les types de travail (`job_kind`)
sont les siens.

| Colonne | Type | Rôle |
|---|---|---|
| `job_status` | texte, défaut `idle` | `idle`, `queued`, `running` |
| `job_kind` | texte | Type de la demande : `COURSE_PLACEMENT`, `CLASSROOM_ASSIGNMENT`, `OPTIMIZE_COURSE_PLACEMENT` |
| `job_params` | JSON | Paramètres de la demande : `school_id`, budgets de temps, `replace_rooms_with_groups`… (§5.6) |
| `job_requested_at` | date | Heure de la demande : fixe l'ordre dans la file, toutes bases confondues |
| `job_requested_by` | texte | Compte qui a lancé (journal) |
| `job_outcome` | texte | Issue du dernier travail : `done`, `stopped`, `failed`, `interrupted` |

C'est tout. **Rien de ce qui change pendant un calcul** : ni score, ni temps écoulé, ni phase, ni
place dans la file, ni demande d'arrêt, ni signe de vie. Tout cela vit dans l'exécuteur (§5.1).

Toutes facultatives ou avec une valeur par défaut en base. Une base existante les reçoit par
l'ajout automatique de colonnes du socle (`core/modules/schema.py::add_missing_schema`). **À
vérifier au lot 1** : qu'il couvre bien cette table Core et pas seulement les modèles ORM. Sinon,
un script de migration du socle.

Le nom de la table ne change pas : la renommer imposerait un script de migration pour un gain de
lisibilité seulement. La docstring de `core/exclusive_mode.py` dira ce qu'elle porte désormais.

## 4. Les écritures en base

Identiques dans les quatre combinaisons. Chaque écriture est un `UPDATE … WHERE` conditionnel
(compare-and-set) : si une autre requête, d'un autre processus, a changé la ligne entre-temps, la
condition ne correspond plus, l'`UPDATE` ne touche aucune ligne, et l'appelant le sait
(`rowcount == 0`). Cela fonctionne entre processus, sous SQLite comme sous PostgreSQL.

| Moment | Qui | Condition (`WHERE`) | Écriture | Aujourd'hui |
|---|---|---|---|---|
| Lancer | site | `job_status = 'idle'` | → `queued`, `job_kind`, `job_params`, `job_requested_at`, `job_requested_by` | **nouvelle** |
| Prendre en charge | exécuteur | `job_status = 'queued'` | → `running`, verrou posé | existe (`enter_exclusive_mode`) |
| Fin de chaque phase | calcul | — | résultats de la phase | existe |
| Terminer | calcul | — | → `idle`, `job_outcome`, verrou levé, nouveau jeton, résultats : **un seul commit** | existe |
| Échouer, plantage | calcul ou exécuteur | — | → `idle`, `job_outcome = 'failed'`, verrou levé sans nouveau jeton | existe (`clear_exclusive_mode`) |
| Annuler une demande en file | site | `job_status = 'queued'` | → `idle`, `job_outcome = 'stopped'` | **nouvelle**, rare |

Soit **une écriture de plus par résolution**, au lancement. Elle apporte deux choses qu'on
n'obtiendrait pas sans elle : le refus d'un double lancement entre processus (§4.1) et la survie
d'une demande en file à un redémarrage (§4.4).

### 4.1 Lancer deux fois

Le second lancement ne trouve plus `idle` : il ne fait rien, comme aujourd'hui (`start_*_async`
revient sans rien dire si la base est déjà en file ou en cours). Mais cette fois c'est vrai entre
processus.

### 4.2 Annuler, arrêter

`POST /api/timetable/stop` essaie d'abord d'annuler une demande encore en file, directement en base
(transition conditionnelle `queued → idle` : aucune donnée lue, aucun verrou posé, comme
aujourd'hui). L'exécuteur, au moment de la prendre en charge, voit que la condition `queued` ne
correspond plus et passe à la suivante. Il est aussi prévenu (`wake`) pour la retirer tout de suite
de sa file.

Si la demande était déjà en cours, l'arrêt est transmis à l'exécuteur (appel direct en `in_web`,
canal en `separate`), qui le transmet au calcul : appel direct de `terminate_early()` en `thread`,
message sur le tube en `process` (§5.3). **Aucun délai en plus** par rapport à aujourd'hui, aucune
écriture en base. Le pipeline à 2 phases garde son drapeau d'arrêt en mémoire, consulté entre les
phases et avant la mutation intermédiaire, comme `is_stop_requested` aujourd'hui.

### 4.3 Lire l'état

`/api/timetable/status` demande l'état à l'exécuteur et répond **le même JSON qu'aujourd'hui**
(statut, score, temps écoulé, budget, phase, place dans la file). Rien n'est lu en base.

En `separate`, si l'exécuteur ne répond pas, le site répond avec ce que dit la base (`job_status`),
sans progression, et l'écrit dans le journal (§5.2).

### 4.4 Reprise après un arrêt brutal

L'exécuteur, à son démarrage, et lui seul (jamais le site en `separate`, voir §2 point 6), lit une
fois la ligne de chaque base de l'instance :

- **`running`** : c'est forcément le reste d'un exécuteur mort, puisqu'il est unique (§5.2).
  Verrou levé sans nouveau jeton (`clear_exclusive_mode`, inchangé), `job_outcome = 'interrupted'`,
  retour à `idle`. C'est le comportement d'aujourd'hui, déplacé.
- **`queued`** : remis dans sa file, dans l'ordre de `job_requested_at`, et calculé normalement.
  **Écart avec aujourd'hui**, où une demande en file était perdue au redémarrage.

## 5. L'exécuteur

### 5.1 Son rôle

Un objet `SolveExecutor` (module `timetable_solver`), qui reprend ce que font aujourd'hui
`_run_job`, le sémaphore et `SolverState` :

- la **file globale**, toutes bases confondues, dans l'ordre de `job_requested_at`, en mémoire ;
- la **limite** `max_concurrent_solves` (le sémaphore devient interne à l'exécuteur : comme il est
  unique, la limite redevient vraie) ;
- la prise en charge (« en file » → « en cours », verrou posé), puis le lancement du calcul, en
  thread ou en processus (§5.3) ;
- l'**état en mémoire** de chaque calcul : c'est l'actuel `SolverState` (statut, score limité à une
  mise à jour par seconde, temps écoulé, phase, moyen d'arrêter le calcul) ;
- la reprise au démarrage (§4.4) et l'arrêt propre (`stop_all`, §27.D d'architecture.md, déplacé).

Le site ne parle à l'exécuteur qu'à travers une interface, `ExecutorClient`, avec deux réalisations :
un appel direct en `in_web`, le canal du §5.5 en `separate`. Le code des routes et des assistants
est le même dans les deux cas.

| Ce que le site demande | Réponse |
|---|---|
| `status(slug)` | Le JSON de `/status` |
| `wake(slug)` | Rien : une demande vient d'être enregistrée (ou annulée) en base, relire la ligne |
| `stop(slug)` | Rien : arrêter le calcul en cours de cette base |
| `active_jobs()` | Les calculs en cours ou en file (lanceur de la version de bureau, arrêt du service) |

### 5.2 Réglage `server_executor` : où vit l'exécuteur

**`in_web`** (défaut). L'exécuteur démarre avec le processus web (point d'entrée de démarrage du
module `timetable_solver`) et s'arrête avec lui. Le site l'appelle directement, sans canal. C'est
le fonctionnement d'aujourd'hui.

- Un seul worker web. Relancer le site interrompt les calculs en cours, comme aujourd'hui.
- Rien d'autre à installer : version de bureau, développement, petit serveur.

**`separate`**. L'exécuteur est un programme à part,
`python -m backend.app.modules.timetable_solver.executor`, avec son unité systemd
(`deploy/systemd/klepsydrix-solver.service.example`). Le site ne démarre aucun exécuteur : tous ses
workers sont des clients, à égalité, par le canal local (§5.5).

- Autant de workers web qu'on veut.
- Relancer le site n'interrompt aucun calcul.
- La JVM de Timefold ne vit plus dans le site.
- On peut donner aux calculs une priorité plus basse (`Nice=`, `CPUWeight=`) pour que le site reste
  réactif. Cela règle la limite que §9.G d'architecture.md notait : l'API restait exposée à la
  contention CPU des calculs.

En `separate`, si l'exécuteur ne répond pas :

- `/status` répond avec la base, sans progression (§4.3) ;
- « Arrêter » un calcul en cours répond une **erreur explicite** (« le service de calcul ne répond
  pas »), jamais un faux « Résolution annulée » ;
- le journal le signale, pour que l'oubli de l'unité systemd se voie.

**L'exécuteur est unique**, garanti par un **verrou de fichier** sur
`<répertoire de l'instance>/solver_executor.lock` (`fcntl.flock` sous Linux, `msvcrt.locking` sous
Windows, une vingtaine de lignes, pas de dépendance). Le système le libère tout seul si le processus
meurt, ce qu'aucun verrou en base ne sait faire. Celui qui démarre l'exécuteur (le processus web en
`in_web`, le programme à part en `separate`) prend ce verrou, en attendant quelques secondes au plus
qu'un prédécesseur en cours d'arrêt le libère (rechargement de `start_services.sh`). S'il ne l'obtient
pas, il **refuse de démarrer**, avec un message clair :

- en `in_web`, c'est qu'un deuxième worker web a été lancé : « `server_executor: in_web` n'accepte qu'un
  worker web ; passez à `server_executor: separate` pour en avoir plusieurs » ;
- en `separate`, c'est qu'un exécuteur tourne déjà pour cette instance.

Il n'y a donc jamais de worker web « plus égal que les autres », ni de reprise du rôle d'exécuteur
d'un worker à l'autre.

### 5.3 Réglage `server_calculations` : comment tourne chaque calcul

**`thread`** (défaut). Chaque calcul est un thread du processus de l'exécuteur, comme aujourd'hui.

- Les 8 calculs d'une instance réglée à `max_concurrent_solves: 8` occupent bien 8 cœurs : aucun
  des deux moteurs ne garde le verrou global de Python pendant le calcul (`py.allow_threads` dans
  l'adaptateur SolverForge, JPype pour Timefold, §9.G d'architecture.md).
- Le moins de mémoire.
- Un plantage de moteur (code natif Rust, JVM) emporte le processus de l'exécuteur et **tous** ses
  calculs ; en `in_web`, le site avec.

**`process`**. L'exécuteur a un processus par place de calcul (`max_concurrent_solves` au plus).

- Un plantage n'emporte que **son** calcul.
- La mémoire d'un interpréteur Python par place de calcul, plus une JVM par place avec Timefold.
  Ordres de grandeur à mesurer au lot 3 avant d'écrire une recommandation dans le guide super-admin.

**Attention à `jvm_max_heap_mb` avec Timefold.** Ce réglage existant borne le tas de la JVM
(`-Xmx`). Il ne borne pas la même chose selon `server_calculations` :

- en `thread`, tous les calculs partagent **une seule** JVM : le réglage borne la mémoire de tous les
  calculs ensemble (c'est son sens aujourd'hui, architecture.md §9.F) ;
- en `process`, chaque processus de calcul a **sa** JVM : le réglage borne chaque calcul, et le total
  peut atteindre `max_concurrent_solves × jvm_max_heap_mb`, plus la mémoire propre de chaque JVM.

Le sens du réglage ne change pas en silence : son commentaire dans `instance.example.yaml` et le
guide super-admin donneront les deux lectures, et l'exécuteur écrit dans le journal, au démarrage en
`process` avec Timefold, le maximum que les calculs peuvent atteindre (« jusqu'à 8 × 2048 Mo de tas
Java »). Aucun calcul automatique d'une valeur par processus : le super-admin choisit, en
connaissance de cause.

Fonctionnement en `process` :

- Les processus sont créés avec `spawn` partout (jamais `fork`, mêmes raisons que le pool
  d'impression, architecture.md §22.J), à la première demande, puis gardés : un calcul suivant n'a
  pas à repayer le démarrage de Python ni, pour Timefold, celui de la JVM. Chacun est remplacé après
  un nombre fixe de calculs, pour borner la mémoire qui grossit.
- **Pas de `ProcessPoolExecutor`** : quand l'un de ses processus meurt, il déclare tout le pool cassé
  et fait échouer tous les calculs en cours, exactement ce que ce mode doit éviter. L'exécuteur gère
  lui-même ses processus (`multiprocessing.Process`), chacun relié à lui par un **tube privé**.
- L'exécuteur fait la prise en charge en base, puis envoie au processus la demande (`slug`,
  `job_kind`, `job_params`). Le processus ouvre sa propre session, rebâtit les phases (§5.6), exécute
  `_run_job_phases` et fait les commits existants (fins de phase, fin du calcul).
- Le processus renvoie par le tube ce qui alimente `/status` : début de phase, budget, score (au plus
  une fois par seconde, comme aujourd'hui). L'exécuteur le range dans son état en mémoire.
- **Arrêt** : l'exécuteur envoie `stop` par le tube, un thread du processus appelle aussitôt
  `terminate_early()`. Si le processus ne répond plus, l'exécuteur le tue.
- **Plantage** : le tube se ferme, l'exécuteur le voit aussitôt. Il lève le verrou de cette base
  (sans nouveau jeton, comme une erreur de calcul aujourd'hui), note `job_outcome = 'failed'`, remplace
  le processus et prend la demande suivante. Les autres calculs continuent.
- **Arrêt du service** : `stop` à tous les processus, attente de `shutdown_timeout_seconds` (chaque
  calcul enregistre sa meilleure solution), puis arrêt forcé de ceux qui restent.

Le tube est privé entre l'exécuteur et les processus qu'il a créés : aucun autre programme ne peut s'y
connecter, contrairement au canal du §5.5.

### 5.4 Les quatre combinaisons

Exemple : 8 calculs au plus, 3 workers web quand c'est possible.

| Case | Réglages | Processus | Un calcul plante | On relance le site | À installer |
|---|---|---|---|---|---|
| **A** | `in_web` + `thread` | 1 | Tout tombe : site et tous les calculs | Calculs perdus | Rien de plus |
| **B** | `in_web` + `process` | 1 web + jusqu'à 8 | Seul ce calcul est perdu | Calculs perdus | Rien de plus |
| **C** | `separate` + `thread` | 3 web + 1 exécuteur | Tous les calculs perdus, le site reste debout | Les calculs continuent | Le service de calcul |
| **D** | `separate` + `process` | 3 web + 1 exécuteur + jusqu'à 8 | Seul ce calcul est perdu | Les calculs continuent | Le service de calcul |

Dans les quatre cases, l'utilisateur voit la même chose (écrans, progression, « Arrêter », arrêt
immédiat) et la base reçoit les mêmes écritures (§4).

Usage recommandé :

- **Version de bureau** : A. Un seul utilisateur, le moins de mémoire, rien à installer. Le gabarit
  `instance.yaml` de la version de bureau n'a rien à régler : ce sont les valeurs par défaut.
- **Petit serveur** : A, ou B pour qu'un plantage de moteur n'emporte pas tout.
- **Serveur avec plusieurs workers** : D, le plus robuste ; C si la mémoire est comptée.

### 5.5 Le canal local (`server_executor: separate` seulement)

L'exécuteur écoute sur un canal de `multiprocessing.connection` (bibliothèque standard) : un socket
Unix sous Linux, un tube nommé sous Windows. Son adresse et une clé tirée au hasard à chaque
démarrage sont écrites dans `<répertoire de l'instance>/solver_executor.json`, lisible seulement par
le compte du service. Un client qui n'a pas la clé est refusé à la connexion (authentification HMAC
de la bibliothèque).

Les messages sont ceux du §5.1, en **JSON** (`send_bytes`/`recv_bytes`), jamais des objets Python
sérialisés par pickle : même un client local qui aurait la clé ne peut rien faire exécuter à
l'exécuteur.

Une connexion par message, délai de 2 s. Les messages sont rares et légers : un `/status` toutes
les 3 s par onglet ouvert sur un calcul, qui ne fait que lire la mémoire de l'exécuteur.

### 5.6 Rebâtir un calcul à partir de la ligne

Aujourd'hui, `start_*_async` construit les phases en mémoire (moteur, `TerminationPolicy`, fonction de
mutation) et les passe au thread. Une ligne en base ne peut porter que des données : la ligne garde
le **type** et les **paramètres** (`job_kind`, `job_params`), et le calcul rebâtit ses phases
avec un registre `kind → fonction qui construit les phases`. Les trois `start_*_async` sont coupés
en deux :

- la construction des phases (`build_course_placement_phases(params)`…), appelée par le calcul ;
- la demande (`request_job(slug, kind, params)`), appelée par les assistants : la transition
  « Lancer » en base, puis `wake(slug)`.

Le moteur (`SOLVER_ENGINE`) est résolu au moment du calcul : c'est la configuration de l'exécuteur
qui compte.

## 6. Ce qui ne change pas

- **Les moteurs** : `SolverEngine`, les adaptateurs SolverForge et Timefold, `_run_job_phases`,
  `_run_solve_phase` ; seul l'endroit où ils sont appelés change.
- **Le mode exclusif** : même garde-fou, même code HTTP 423, même jeton d'écriture.
- **Le moment où les données sont lues** : à la prise en charge, jamais à la demande (§9.G
  d'architecture.md, choix conservé).
- **Le nombre d'écritures pendant un calcul** : aucune de plus qu'aujourd'hui.
- **Le mode client** (WebAssembly) : il n'a pas d'état serveur.
- **Le frontend** : aucune modification.

## 7. Les autres blocages de `--workers N`

Ils ne concernent que `server_executor: separate`, seul réglage qui accepte plusieurs workers.

| Blocage | Traitement |
|---|---|
| Nettoyage du verrou au démarrage du web (§2 point 6) | Retiré de `main.py` dès le lot 1 : la reprise est faite par l'exécuteur |
| Mise à niveau des bases au démarrage (§2 point 7) | Entourée d'un verrou de fichier d'instance, le même mécanisme qu'au §5.2 : le premier worker met à niveau, les autres attendent puis constatent que c'est fait |
| Limiteur de débit (§2 point 8) | Hors périmètre. Limite documentée (« N fois plus permissive avec N workers ») ; fail2ban reste la protection recommandée. Un compteur partagé viendra si le besoin apparaît |
| Pool d'impression | Rien à faire, mais la mémoire se multiplie : N × `printing.workers` processus. Le guide super-admin le dira |
| Cache d'engines de `db_registry` | Rien à faire : un cache par processus est correct |

## 8. Les lots

Chaque lot se termine avec la suite de tests complète verte et l'application identique pour
l'utilisateur (à l'écart du §1 près).

### Lot 0 : ce document

Validation des choix du §1.

### Lot 1 : l'exécuteur, case A

- colonnes du §3.3 et écritures du §4 dans `core/exclusive_mode.py` (API générique, sans rien du
  solveur) ; « Prendre en charge » et « Terminer » fusionnées avec les écritures existantes du
  verrou ;
- `SolveExecutor` (§5.1) avec `server_executor: in_web` et `server_calculations: thread`, registre des kinds
  (§5.6), verrou d'unicité et refus de démarrer d'un deuxième worker (§5.2), `ExecutorClient` avec sa
  réalisation directe ;
- les assistants ne créent plus de thread : ils appellent `request_job` ;
- reprise au démarrage dans l'exécuteur, retirée de `main.py` ; `stop_all` déplacé dans l'exécuteur ;
- la version de bureau : `tray.py` et `server.py` interrogent l'exécuteur au lieu de `SolverState`.

**Effet** : comportement identique à aujourd'hui, une demande en file survit au redémarrage, un
deuxième worker refuse de démarrer au lieu de casser le suivi en silence.

**Tests** : chaque écriture conditionnelle, y compris quand la condition ne correspond plus ;
ordre de la file entre plusieurs bases ; demande en file qui survit au redémarrage ; reprise d'un
calcul interrompu ; deuxième processus refusé ; nombre d'écritures en base pendant un calcul, compté
(aucune en plus d'aujourd'hui entre la prise en charge et la fin).

### Lot 2 : l'exécuteur à part, case C

- `server_executor: separate` : programme `python -m …executor`, canal du §5.5, réalisation distante
  d'`ExecutorClient`, fichier `solver_executor.json` ;
- réponses quand l'exécuteur est injoignable (§5.2) ;
- verrou autour de la mise à niveau des bases au démarrage (§7) ;
- unité systemd d'exemple, `start_services.sh` qui lance l'exécuteur en développement si
  `separate` est choisi.

**Effet** : tous les points 1 à 7 du §2 sont réglés avec `--workers N`.

**Tests** : `status`, `stop`, `wake` depuis un **autre processus** (sous-processus `spawn`, comme les
tests du pool d'impression) ; client sans clé refusé ; message non JSON refusé ; limite
`max_concurrent_solves` respectée avec deux workers ; un calcul survit au redémarrage du site ; arrêt
propre du service de calcul (meilleure solution enregistrée). Vérification dans le navigateur avec
deux workers : lancement, progression sans clignotement, arrêt, file d'attente sur deux bases.

### Lot 3 : un processus par calcul, cases B et D

- `server_calculations: process` : processus de calcul de l'exécuteur et leur tube (§5.3) ;
- mesure de la mémoire par processus, avec SolverForge et avec Timefold ;
- `jvm_max_heap_mb` appliqué à la JVM de chaque processus de calcul, et le maximum total écrit dans
  le journal au démarrage (§5.3).

**Tests** : un calcul dont le processus est tué (`kill -9`) finit `failed` avec son verrou levé, les
autres calculs continuent et la place est de nouveau disponible ; arrêt d'un calcul par le tube ;
arrêt du service avec plusieurs calculs en cours ; mêmes réponses de `/status` qu'en `thread` ; les
deux cases B et D.

### Lot 4 : documentation et clôture

- les deux réglages, les quatre cases et `--workers` dans `instance.example.yaml`, `deploy/` et le
  guide super-admin, avec ce qu'il faut savoir sur la mémoire (pool d'impression, JVM, processus de
  calcul, les deux lectures de `jvm_max_heap_mb`) et le limiteur de débit ;
- mise à jour d'architecture.md : §9.G, §16.C (`SolverState` vit dans l'exécuteur), §27.D (arrêt),
  §15.T (la table du mode exclusif) ; le présent document rejoint `specs/archive/`.

## 9. Risques et questions ouvertes

- **Sécurité du canal** : clé tirée à chaque démarrage, fichier lisible par le seul compte du
  service, messages JSON seulement. À relire au lot 2 comme une surface d'attaque locale.
- **Windows** : verrou de fichier (`msvcrt.locking`) et `server_calculations: process` à vérifier sur la
  version de bureau, comme le pool d'impression (desktop/README.md). Le canal n'y sert pas : la
  version de bureau est en `in_web`.
- **Paramètres sérialisables** : toute demande future devra passer par `job_params` (JSON). Une
  fonction ou un objet ne peut plus être passé au calcul ; le registre des kinds (§5.6) est le seul
  chemin.
- **Autres calculs longs** : l'affectation automatique des enseignants (`timetable_preparation`)
  tourne aujourd'hui dans la requête. Elle pourra devenir un `job_kind` de plus. Le jour où un
  deuxième module en a besoin, l'exécuteur ira dans le socle.

## 10. Avancement

| Lot | État |
|---|---|
| 0 — ce document | Validé le 18 décembre 2026 (aucune écriture de progression en base ; deux réglages `server_executor` et `server_calculations`) |
| 1 — exécuteur, case A | Fait le 18 décembre 2026. En plus du plan : création concurrente de la ligne du verrou rendue sûre (`INSERT … ON CONFLICT DO NOTHING`), un « Arrêter » cliqué pendant la préparation du calcul n'est plus perdu |
| 2 — exécuteur à part, case C | Fait le 18 décembre 2026, avec le verrou de mise à niveau des bases (§7) avancé depuis le lot 4 |
| 3 — un processus par calcul, cases B et D | Fait le 18 décembre 2026. En plus du plan : une demande arrivée pendant que l'exécuteur range un calcul fini est rattrapée (relecture de la ligne à chaque fin de calcul). Mémoire par processus non mesurée avec un vrai moteur |
| 4 — documentation et clôture | Fait le 18 décembre 2026 : architecture.md §9.J, guide super-admin §2.8 et §10, instance.example.yaml, deploy/systemd/, desktop/README.md point 10. Vérifié dans le navigateur en case D (2 workers, exécuteur à part, processus de calcul, SolverForge) ; écart avec « frontend inchangé » : trois retouches de l'interface trouvées à cette occasion (sondage qui survit à une relance du site, position inconnue non affichée, message d'erreur de l'arrêt), et un processus de calcul qui sort sans rien écrire quand son exécuteur meurt |
