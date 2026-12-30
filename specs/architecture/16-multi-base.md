[Architecture technique](../architecture.md) › § 16

## 16. Architecture Multi-Base et Routage HTTP

Une même instance Skolastix peut héberger plusieurs bases indépendantes (une par établissement/
client). Aucun registre à maintenir : les bases sont **découvertes** (`backend/app/core/
db_registry.py`) — SQLite : chaque fichier `*.db` du répertoire `database.directory` (voir §3.C),
le nom de fichier est le slug ; PostgreSQL : chaque base du serveur dont le nom commence par
`database.database_prefix`. Conséquence directe : renommer une base n'a pas de sens (le nom EST
l'identité physique) — créer/dupliquer/supprimer une base (console d'administration, lot à venir)
revient à créer/copier/supprimer un fichier ou une base PostgreSQL, sans synchronisation
supplémentaire.

### A. Résolution de la base par requête — dépendances FastAPI, pas de middleware

`resolve_database` (`backend/app/core/database.py`) lit l'en-tête **`X-Skolastix-Database`** (ou,
pour une route dont l'adresse porte la base, le paramètre `{db_slug}` : l'avatar d'un enregistrement,
demandé par une balise `<img>` qui ne sait pas envoyer d'en-tête, § 15.AR),
valide le slug contre le registre (`db_registry.is_known_slug`, avec un chemin rapide pour un slug
dont l'existence a déjà été constatée par ce process — évite un `glob`/une requête PostgreSQL à chaque
requête), échoue en
`428 {code: "DATABASE_REQUIRED"}` ou `404 {code: "DATABASE_UNKNOWN"}`, et échoue l'en-tête en
retour. `get_db(slug: str = Depends(resolve_database))` s'appuie dessus explicitement — le graphe de
dépendances FastAPI garantit l'ordre d'exécution, aucun middleware ASGI n'est nécessaire, et
`app.dependency_overrides[get_db]` (déjà utilisé par tous les tests, `backend/conftest.py` et
chaque fichier de test) continue de fonctionner tel quel : substituer `get_db` en entier substitue
aussi sa propre dépendance déclarée (`resolve_database` n'est alors jamais appelée), donc aucune
migration des tests existants n'a été nécessaire.

`check_write_token` (même fichier) remplace l'ancien `WriteTokenMiddleware` — même comportement
(jeton d'écriture, voir §11), mais comme dépendance FastAPI plutôt que middleware, posée en
dépendance de routeur (`app.include_router(generic_router, dependencies=[Depends(check_write_token)])`,
`main.py`) : puisqu'elle dépend elle-même de `get_db`, elle impose du même coup l'en-tête de base à
toute l'API générique et non-générique, sans rien écrire par endpoint. Une dépendance FastAPI peut
déclarer un paramètre `response: Response` et modifier ses en-têtes directement (`resolve_database`
et `check_write_token` l'utilisent tous les deux) — c'est ce qui permet de se passer de middleware
pour cette logique : un simple middleware ASGI minimal subsiste, purement passif, pour injecter
`[db=<slug>]` dans les logs applicatifs (voir C ci-dessous ; le format des logs d'accès uvicorn
lui-même n'est pas encore repris — limite connue, pas encore traitée).

### B. Registre d'engines et portée des routes

`db_registry.py` maintient un cache `{slug: (engine, sessionmaker)}` en mémoire process, créé
paresseusement (`engine_for`/`sessionmaker_for`) et libéré explicitement (`dispose`, à la
suppression d'une base). `SLUG_PATTERN` (alphanumérique/`_`/`-` seulement, ancré par `\A…\Z` : `$`
accepterait un saut de ligne final) empêche un slug fourni par le client de s'injecter dans un
chemin de fichier ou une URL de connexion (`build_database_url`, §3.C).

**Aucune connexion vers une base inconnue** (audit d'architecture du 2026-12-29, SEC-2).
`engine_for` valide le nom **avant** de créer un moteur — forme (`SLUG_PATTERN`) puis existence
(`is_known_slug`) — et lève sinon `UnknownDatabaseError`, traduite en 404 (`error_handlers.py`).
C'est le dernier rempart : les routes vérifient le nom elles-mêmes avant (réponse propre), mais un
oubli ne rouvre plus rien. Auparavant, le moteur était créé d'abord ; en SQLite, la première
connexion créait le fichier : `GET /api/instance/admin/databases/zz_fantome/modules`, appelé par
n'importe quelle session, fabriquait `zz_fantome.db`, un nom hors motif rendait ensuite la liste des
bases inutilisable (500), et le cache des moteurs grossissait sans limite. Conséquences :
- le cache de `is_known_slug` est l'ensemble des slugs **dont l'existence a été constatée**
  (`_verified`), et non plus le cache des moteurs : un moteur en cache ne prouve pas qu'une base
  existe ;
  `dispose` retire le slug des deux, pour qu'une base supprimée ne soit plus jamais rouverte ;
- `known_slugs` écarte tout nom hors motif (fichier déposé à la main, base PostgreSQL créée hors de
  Skolastix), et refiltre le préfixe en Python (dans `LIKE`, le `_` de `skolastix_` est un joker) ;
- les chemins qui créent une base la créent **physiquement d'abord** (`db_admin_ops.create_database`
  crée le fichier SQLite vide, `duplicate_database` la copie), puis l'ouvrent : elle est alors connue ;
- seule exception, explicite : la base par défaut des usages mono-base (`DEFAULT_DB_NAME`, ouverte à
  l'import de `database.py` avec `allow_missing=True`), que `init_db`, `init_demo` et le premier
  lancement de l'application de bureau créent justement en s'y connectant. Une requête HTTP qui la
  vise passe par `resolve_database`, qui exige qu'elle existe.

Deux endpoints n'exigent PAS l'en-tête de base : `GET /api/health` (healthcheck — `/` sert l'IHM
compilée, voir §23.C) et `GET /api/instance/
my-databases` (`instance_endpoints.py`), qui alimente le sélecteur *avant* qu'une base soit
sélectionnée. Ces routes ne sont volontairement rattachées à aucun routeur portant
`check_write_token`.

⚠️ **`GET /api/instance/databases` (liste brute, publique) a été SUPPRIMÉE** (lot sécurité, §24) :
elle divulguait à n'importe quel anonyme la liste de tous les établissements hébergés sur
l'instance. `my-databases` la remplace, **sous session**, et ne renvoie que les bases où l'identité
connectée a réellement un compte (`instance_admin.py::databases_for_identity`). Plus aucune
ressource non authentifiée ne divulgue cette liste.

### C. `SolverState` par base

`SolverState` (aujourd'hui `backend/app/modules/timetable_solver/models/solver_orchestration.py`, alors `solver.py`) était un singleton process-wide : une résolution sur
une base aurait à tort bloqué l'IHM de toutes les autres. Chaque méthode de classe prend désormais
un `slug` explicite et va chercher/crée son propre état isolé (`_PerDbSolverState`, verrou compris)
dans un dict `{slug: état}`. Un appelant qui ne connaît pas le slug (tests, tout code interne
n'ayant qu'une `Session` déjà ouverte) retombe sur `db_registry.slug_for_session(db)` — retrouve le
slug via l'identité du moteur lié à la session, ou `DEFAULT_DB_NAME` ("timetable", la base
historique mono-base) si ce moteur n'a jamais été enregistré dans le registre (cas de tous les
moteurs de test, isolés par construction).

**Limite assumée** : cet état reste en mémoire process, contrairement à `exclusive_mode_state` (une
vraie table, voir §11) — insuffisant si Skolastix tournait un jour en plusieurs processus/instances
en parallèle (répartition de charge). Acceptable tant qu'un seul process tourne par déploiement,
l'hypothèse implicite de toute l'architecture actuelle du solveur (thread du même process). À
reconsidérer sur le même modèle qu'`exclusive_mode_state` si ce besoin devient réel.
Fait le 2026-12-18 (§9.J) : `SolverState` vit dans l'exécuteur des calculs, unique par instance ;
les changements d'état passent dans `exclusive_mode_state`, et les workers web interrogent
l'exécuteur (appel direct en `server_executor: in_web`, canal local en `separate`).

### D. Frontend — cookie, écho d'en-tête, sélecteur de base

`apiFetch()` (`frontend/src/services/api.ts`) pose l'en-tête `X-Skolastix-Database` sur chaque
requête, depuis la **base de l'onglet** (`services/dbSession.ts` : celle du cookie `skolastix_db`,
`SameSite=Lax`, non-HttpOnly, au chargement de la page, gardée ensuite en mémoire — voir § 16.H) —
extension directe du mécanisme déjà en place pour `X-Write-Token` (même wrapper, même fichier), pas
un nouveau pattern. Deux anomalies distinctes, deux réactions distinctes :
- Le backend rejette explicitement la base (corps `{"detail": {"code": "DATABASE_REQUIRED" |
  "DATABASE_UNKNOWN"}}`, jamais déduit du seul code HTTP — un 404 "élément introuvable" ordinaire
  ne doit pas déclencher cette branche) : cookie effacé, redirection vers `/select-database`.
- L'en-tête écho ne correspond pas à ce qui a été envoyé (ex: un autre onglet a changé la base
  entretemps) : `CustomEvent('database:mismatch')` puis rechargement forcé, pas de tentative de
  réconciliation côté JS.

`main.ts` introduit `vue-router`, strictement limité aux pages **hors** de l'application principale
(`/select-database` pour l'instant) — `App.vue`/`NotebooksTree.vue` gardent leur navigation interne
existante (`urlState.ts`, arborescence de menus) inchangée, montés derrière une route générique
(`/:pathMatch(.*)*`) qui capture tout le reste. `RouterView` est utilisé directement comme
composant racine (`createApp(RouterView)`), pas un gabarit de chaîne compilé au runtime : ce build
de Vue est *runtime-only* (voir `vite.config.ts`), un template compilé en JS au moment du build.

`SelectDatabase.vue` (`frontend/src/pages/`) appelle `GET /api/instance/my-databases` en `fetch()`
direct (pas `apiFetch()` — c'est justement la page où aucune base n'est encore sélectionnée). Une
réponse `401` y renvoie vers `/login` : sans session, aucune liste n'est servie, et c'est le champ
« base » du formulaire de connexion — saisi par l'utilisateur, qui connaît son établissement — qui
porte l'information (§17.F, §24). Une seule base disponible : sélection automatique, l'utilisateur
ne voit jamais l'écran. Le référent
HTTP n'étant pas fiable (absent sur `pushState`, tronqué par les `Referrer-Policy` par défaut, non
lisible en JS), la page de provenance est portée explicitement via `?next=<url encodée>`, à travers
chaque redirection. `App.vue` redirige vers `/select-database` dès son montage si aucun cookie
n'est présent, avant tout appel API (sans quoi ces appels échoueraient en boucle en 428).

La base courante s'affiche et se change par le sélecteur en tête du menu latéral
(`DatabaseSwitcher.vue`, § 16.H) ; « Toutes mes bases… » ouvre `/select-database?all=1`, qui ne
sélectionne alors pas automatiquement une base unique.

### E. Tests frontend (Vitest + Playwright) — lot 6

Deux outils, deux rôles distincts (voir plan "Multi-SGBD, Multi-Base, Utilisateurs/IDP, Droits,
Console Admin", lot 6) — aucun des deux ne remplace l'autre :

**Vitest** (`frontend/vitest.config.ts`, `npm run test:unit`) : tests unitaires purs, sans serveur ni
navigateur (`happy-dom`). `src/services/api.test.ts` couvre `apiFetch()` — le cœur du mécanisme
multi-base/jeton d'écriture — en isolant chaque cas par `vi.resetModules()` (l'état, jeton d'écriture
courant, vit dans une variable de module) : écho de l'en-tête `X-Skolastix-Database`, redirection
401 `NOT_AUTHENTICATED` (mais pas un 401 quelconque), redirection 404/428 `DATABASE_UNKNOWN`/
`DATABASE_REQUIRED` (mais pas un 404 applicatif quelconque — distinction cruciale depuis que
`instance_endpoints.py` renvoie aussi des 404 en texte libre), rechargement forcé sur désaccord
d'écho, `write-token:stale` uniquement quand le jeton était déjà connu. `src/services/dbSession.
test.ts` couvre le cookie `skolastix_db` lui-même. ⚠️ Bug trouvé PAR ce test (pas par l'usage réel) :
`getSelectedDatabase()` traitait un cookie présent mais vidé (`Max-Age=0`, non évincé immédiatement
par tous les environnements) comme une chaîne vide plutôt que `null` — corrigé pour traiter toute
valeur vide comme "aucune base sélectionnée", jamais un slug valide de toute façon (voir
`db_registry.py::SLUG_PATTERN`).

**Playwright** (`frontend/e2e/`, `frontend/playwright.config.ts`, `npm run test:e2e`) : parcours
navigateur réels que Vitest/pytest ne peuvent pas vérifier honnêtement (redirections, cookies,
aller-retours multi-pages). Pas de CI pour ce chantier (voir §20.B) — lancé manuellement contre les
serveurs déjà démarrés par `start_services.sh`, sans serveur dédié au test (`workers: 1` — un seul
serveur de dev partagé, plusieurs workers en parallèle contre la même instance/le même compte de
démo se sont révélés sources de flakiness sans rapport avec le code testé).
- `e2e/database-selection.spec.ts` : sélection automatique sur base unique, cookie posé, changement
  de base.
- `e2e/auth.spec.ts` : formulaire de connexion locale, échec d'authentification, déconnexion.
- `e2e/admin-console.spec.ts` : cycle complet créer→sauvegarder→dupliquer→supprimer une base
  JETABLE (jamais "timetable") via le compte de démo promu super-admin de l'instance de dev
  (`instance.yaml::super_admins`, évite de dépendre du mot de passe maître désactivé par défaut) ;
  garde de confirmation (ressaisie exacte du nom) vérifiée à la fois refusée et acceptée ; masquage
  des actions réservées au super-admin pour un simple admin de base (réponse `/admin/databases`
  interceptée via `page.route()`, pas de second compte de test à maintenir).
- `e2e/helpers.ts::loginAsDemo` authentifie directement via l'API pour les tests qui ne portent pas
  sur le flux de connexion lui-même.

⚠️ Deux pièges rencontrés en écrivant `admin-console.spec.ts` (aucun des deux une régression
applicative — corrigés dans le TEST, pas dans le code produit) :
1. **Créer une base recrée tout le schéma** (`Base.metadata.drop_all()`+`create_all()`, voir
   `init_db.py::init_prod_data`) — mesuré à ~3s en local contre <200ms pour dupliquer/supprimer
   (VACUUM INTO/DROP DATABASE, bien moins coûteux). Le timeout par défaut de Playwright (5s) était
   parfois insuffisant ; élargi explicitement (`{timeout: 10000}`) autour de cette seule étape, pas
   globalement — pour ne pas masquer une vraie régression de lenteur ailleurs.
2. **`BaseInput.vue` ne permet pas `getByLabel()`** : son `<label>` est un frère du `<input>`, pas un
   parent ni lié par `for`/`id` (aucune association ARIA) — localisation par `getByPlaceholder()` à
   la place. Boutons de formulaire dans une modale (`BaseModal.vue`) : toujours scopés à
   `.modal-container`, jamais par texte seul — une ligne de tableau et la modale ouverte au-dessus
   partagent souvent le même libellé ("Dupliquer", "Supprimer"), une recherche non scopée est
   ambiguë en mode strict.

⚠️ **Environnement de développement contraint (RAM)** : exécuter plusieurs suites Playwright
complètes coup sur coup (chacune lançant plusieurs process Chromium) a fait apparaître un swap
totalement épuisé et des `page.goto()` expirant après 30s sur ce poste de dev à ~5 Go de RAM —
reproductible en isolant CHAQUE fichier de spec séparément juste après (tous passent alors en
quelques secondes). Confirmé environnemental, pas applicatif : le débogage direct (script Playwright
autonome, hors du test-runner) reproduisait le flux "changer de base" avec succès à chaque essai
pendant l'investigation. Ne pas enchaîner plusieurs `npx playwright test` complets sans laisser la
charge système redescendre entre deux — cohérent avec `workers: 1` (déjà en place pour la même
raison, un seul niveau de contention en moins).

⚠️ **`database-selection.spec.ts` suppose une instance de dev à UNE SEULE base** (voir son propre
commentaire d'en-tête) : dès qu'un second fichier `*.db` traîne dans `database.directory` (créé
manuellement en testant la console d'administration, par exemple), les 3 tests échouent tous de
façon **déterministe**, pas par flakiness — `/select-database` cesse de sélectionner automatiquement
puisque `known_slugs()` en renvoie alors plusieurs. Vérifié en le reproduisant à volonté avec deux
`*.db` présents, puis en confirmant que les 3 tests repassent au vert dès qu'un seul fichier reste.
Pas un bug de l'application ; juste une précondition d'environnement à surveiller avant de lancer
cette suite précise.

### F. Logs contextualisés par base — piège du filtre posé au mauvais endroit

`core/log_context.py::attach_to_handlers(logger)` pose un `DbContextFilter` sur chaque **HANDLER**
du logger passé, jamais sur le logger lui-même — appelé une fois dans `main.py` avec le logger
racine. Point de vigilance découvert tardivement (pas en conception, en vérifiant un cas réel — voir
§17.G, échec d'envoi d'email) : la première version posait le filtre via `logging.getLogger().
addFilter(...)`, ce qui semble équivalent mais NE L'EST PAS — un filtre posé sur un **logger**
(`Logger.filters`) ne s'applique qu'aux enregistrements qui ORIGINENT de CE logger précis
(`Logger.handle()` ne consulte `self.filters` que pour le logger appelé directement) ; il n'est
JAMAIS re-consulté pour les enregistrements propagés depuis un logger enfant qui remontent la
hiérarchie (`Logger.callHandlers()` ne vérifie que les filtres des HANDLERS traversés). Concrètement
: tout appel `logging.getLogger(__name__).info/warning/exception(...)` fait depuis n'importe quel
module applicatif (la quasi-totalité des appels réels du code, jamais depuis le logger racine
lui-même) échouait silencieusement à se formater (`KeyError`/`ValueError` sur le champ `db_slug`
manquant) — remplaçant le message réellement utile par une trace de formatage de `Handler.
handleError` (écrite sur stderr, jamais levée comme une exception Python normale : Python avale
délibérément les erreurs de formatage de log pour ne jamais faire planter l'application à cause
d'un problème de journalisation). Corrigé en posant le filtre sur le(s) HANDLER(S) du logger racine
à la place — un handler traité pendant la propagation applique bien ses propres filtres, quelle que
soit l'origine de l'enregistrement. Testé en isolation complète (`backend/tests/test_logging.py`,
un `logging.Logger` frais à chaque cas, jamais le registre global `logging.getLogger()` que
n'importe quel autre test de la suite peut muter) — y compris un test qui reproduit délibérément
l'ancienne forme fautive pour servir de garde-fou si quelqu'un « simplifie » `attach_to_handlers`
par erreur plus tard.

### G. `[db=...]` toujours "-" malgré une base résolue — corrigé (`DbSlugContextMiddleware`)

Second bug de contextualisation des logs, distinct du précédent (§F) — trouvé lui aussi en
vérifiant un cas réel (voir §17.H, jamais par pytest seul) : `current_db_slug` (le `ContextVar`
lu par `DbContextFilter`) restait à sa valeur par défaut `"-"` même quand une base était bel et bien
résolue pour la requête (`X-Skolastix-Database: timetable` envoyé et accepté). **Corrigé** —
`current_db_slug` est désormais posé par `core/log_context.py::DbSlugContextMiddleware`, un
middleware ASGI enregistré dans `main.py`, plutôt que dans `database.py::resolve_database` (une
dépendance FastAPI, l'endroit initialement choisi).

**Cause exacte, vérifiée empiriquement avant d'écrire le correctif** (pas supposée) : FastAPI exécute
chaque dépendance SYNCHRONE (`def`, pas `async def` — `resolve_database`/`get_db`/`login_local` en
sont) via `anyio.to_thread.run_sync`, qui copie le `contextvars.Context` ambiant dans un THREAD
SÉPARÉ à CHAQUE dépendance dispatchée. Une mutation faite via `ContextVar.set(...)` dans la copie
utilisée par une dépendance ne se propage donc JAMAIS à la copie (différente) utilisée par la
dépendance ou l'endpoint suivant — même au sein d'une seule et même requête. Reproduit avec un cas
minimal avant toute correction :
```python
def dep_a(request: Request):
    current_slug.set("resolved-in-dep-a")
    return "a"

def dep_b(a=Depends(dep_a)):
    return current_slug.get()   # renvoie "-", PAS "resolved-in-dep-a"
```
Un middleware ASGI, à l'inverse, reste dans un SEUL contexte asyncio cohérent pour toute la durée
d'une requête — un `ContextVar.set(...)` posé là est visible partout en aval, dépendances sync
comme async, sans exception. Vérifié avec le même cas minimal, cette fois avec le `.set(...)` posé
au niveau middleware : `dep_b` reçoit alors bien la valeur posée.

**`DbSlugContextMiddleware`** (`core/log_context.py`) : middleware ASGI "brut" (pas `starlette.
middleware.base.BaseHTTPMiddleware`, délibérément — pour rester cohérent avec `SessionMiddleware`
déjà présent et éviter tout risque d'interaction avec une réponse en flux/tâche d'arrière-plan, ex:
`FileResponse`+`BackgroundTask` sur la sauvegarde de base, voir §19.C). Lit l'en-tête
`X-Skolastix-Database` directement depuis le scope ASGI, AVANT même la résolution des dépendances
FastAPI. Ne fait AUCUNE validation d'EXISTENCE de la base (pas son rôle — `resolve_database`
continue seule de porter cette responsabilité et de répondre 428/404) : seulement une validation de
FORME (`db_registry.SLUG_PATTERN`) avant d'injecter la valeur dans les logs — sans ça, une valeur
arbitraire dans cet en-tête (entièrement contrôlé par l'appelant) s'injecterait telle quelle dans
chaque ligne de log (ex: un saut de ligne pour fabriquer une fausse entrée de log).

`database.py::resolve_database` ne pose donc plus `current_db_slug` lui-même (mort code retiré) —
garde `request.state.db_slug` (qui, lui, fonctionnait déjà correctement : `request` est un objet
partagé par référence, pas sujet au même problème de copie de contexte) et sa responsabilité de
validation/réponse 428/404.

Vérifié à la fois par des tests (`backend/tests/test_db_slug_context_middleware.py` — reproduit le
bug d'origine avec un cas minimal en garde-fou, puis vérifie que le middleware le corrige ; en-tête
absent laisse la valeur par défaut ; en-tête malformé (ex: contenant un saut de ligne) rejeté avant
d'atteindre les logs) ET en conditions réelles (`curl` contre le serveur de dev, avant/après) :
```
# Avant :
WARNING [db=-] backend.app.core.api.auth_endpoints: Échec de connexion locale depuis 127.0.0.1 (base : timetable, ...)
# Après (même requête, X-Skolastix-Database: timetable) :
WARNING [db=timetable] backend.app.core.api.auth_endpoints: Échec de connexion locale depuis 127.0.0.1 (base : timetable, ...)
```
Note : `login_local` continue d'inclure explicitement la base dans le TEXTE de son message
("base : `<slug>`", voir §17.H) — désormais redondant avec le `[db=...]` externe, corrigé, mais
laissé tel quel (pas de risque à le garder, la duplication est inoffensive) plutôt que retouché
sans nécessité.

### H. Sélecteur de base, base de l'onglet, nom et résumé d'une base

- **Résumé d'une base** (`core/database_summary.py`) : `{slug, label, schools, school_year}`. Le
  socle ne connaît ni les établissements ni l'année scolaire : chaque module enregistre
  `register_database_summary(module, fonction(db, résumé))` (base_school : `schools`, `SCHOOL_YEAR` ;
  base_school_french : UAI de chaque établissement), appelée seulement si le module est actif dans la
  base ; un échec (base pas encore mise à niveau) est journalisé sans empêcher les autres.
  `GET /api/instance/my-databases` renvoie les résumés des bases de `databases_for_identity`, plus
  `local_identity` (compte local : une seule base, le sélecteur l'explique). Une session par base lue,
  comme `databases_for_identity` : à remplacer par le catalogue d'instance (plan de montée en charge,
  lot 3), qui portera aussi l'état des bases (en service, en préparation, archivée).
- **Nom de la base** : paramètre système du socle `DATABASE_LABEL`, déclaré `read_only` (lecture
  seule à l'écran) ; écrit en SQL direct par `set_database_label` (console, sans utilisateur de la
  base) : `POST /api/instance/admin/databases` et `…/duplicate` (champ `label`, absent : la copie garde
  celui de la source), `PUT …/{slug}/label` ; tous réservés au super-administrateur, comme la
  création. `GET /api/instance/admin/databases` renvoie aussi `labels`.
- **Base de l'onglet** (`services/dbSession.ts`) : `getSelectedDatabase()` lit le cookie au premier
  appel puis garde la valeur ; `setSelectedDatabase`/`clearSelectedDatabase` changent les deux. Un
  autre onglet ne change donc que le cookie (`getCookieDatabase()`), jamais l'en-tête des requêtes de
  cet onglet. `databaseChangedElsewhere()` détecte l'écart : `apiFetch` refuse alors toute écriture
  (`POST`/`PUT`/`PATCH`/`DELETE`) sans l'envoyer, par une `ApiError` 409 `DATABASE_CHANGED_ELSEWHERE`
  fabriquée sur place, dont le message s'affiche comme une erreur serveur, et émet
  `database:changed-elsewhere` ;
  `DatabaseChangedBanner.vue` (sous la barre du haut) écoute cet évènement, `focus` et
  `visibilitychange`, et « Revenir à cette base » (`restoreTabDatabase`) remet le cookie sur la base
  de l'onglet. Les lectures continuent vers la base de l'onglet.
- **`DatabaseSwitcher.vue`** (sur `PopoverMenu`, § 15.AP) : libellés, initiales, regroupement et
  recherche dans `services/databases.ts` (aussi utilisé par `SelectDatabase.vue`). Changer de base :
  `confirmLeave()` (§ 15.AI), `setSelectedDatabase`, puis `location.href = pathname` (même écran,
  sans la fiche : la requête porte les identifiants d'enregistrements). Menu replié : pastille seule,
  menu ouvert à droite (`right-start`, composant remonté par `:key` quand le repli change).
