[Architecture technique](../architecture.md) › § 17

## 17. Utilisateurs, Fournisseurs d'Identité et Authentification

### A. `User`/`UserIdentityProvider`/`Parent` et le mixin `HasUserAccount`

`User` (`backend/app/core/models/user.py`) est le compte d'authentification — rattaché à **au plus un**
objet-personne (`Teacher`/`NonTeachingStaff`/`Student`/`Parent`) et à un ou plusieurs
`UserIdentityProvider` (une ligne par fournisseur utilisé pour se connecter, unique sur
`(provider_key, external_subject)`). `Parent` (nom/prénom/email/téléphone) est nouveau ;
`Student.parent1_id`/`parent2_id` (`ondelete="SET NULL"`) le rattachent à un ou deux responsables
légaux.

Le mixin `HasUserAccount` (même fichier) factorise, pour les 4 modèles-personnes :
- **Synchro nom/prénom/email → User, sens unique** (`create()`/`update()` surchargés) : l'objet-
  personne reste seul autoritaire, jamais l'inverse. Ne propage jamais une valeur `None` (`Teacher.
  first_name` est nullable, `User.first_name` ne l'est pas) et s'adapte aux champs réellement
  déclarés par la sous-classe (`_user_mirror_fields()`, `hasattr` — `Student` n'a pas de colonne
  `email`, donc ne la synchronise jamais).
- **Un `User` ne peut être pointé que par un seul objet-personne** (`@constrains("user_id")`,
  recherche croisée dans les 3 autres modèles).
- **Supprimer l'objet-personne supprime son `User`** ; `user_id` porte `ondelete="RESTRICT"` — la
  garantie inverse (impossible de supprimer un `User` encore référencé) vient gratuitement du
  mécanisme générique `CRUDMixin._cascade_delete_dependents` (§H), aucun code dédié.
- Déclaration : `class Teacher(HasUserAccount, Base)` — le mixin **avant** `Base` dans les bases de
  la classe, pour que `super().update()`/`super().delete()` délèguent correctement à `CRUDMixin`
  plutôt qu'à `object`.

`Course.student_ids` (`@exposed @property`, `course.py`) : élèves du cours calculés à la demande
(union via `class_parts`/`divisions`) — confort d'affichage, indépendant du moteur de droits (qui
traverse ces mêmes relations directement, voir un lot suivant). ⚠️ `@exposed` doit **toujours** être
couplé à `@property` en dessous — sans lui, `sqla_to_dict()` sérialise la méthode elle-même (non
appelée), provoquant une erreur de sérialisation Pydantic à la première requête.

### B. Champ `info={"private": True}` — exclusion totale de l'API générique

`UserIdentityProvider.password_hash` ne doit **jamais** transiter par une réponse HTTP générique
(`/api/generic/*` construit son `MODEL_MAP` sur tous les mappers — sans exclusion explicite, ce
champ fuiterait dès sa création). `info={"private": True}` sur la colonne, honoré à deux endroits de
`generic.py` :
- `sqla_to_dict()` : exclu de la liste des champs sérialisés.
- `make_pydantic_model()` : exclu des schémas Create/Update/Read — n'existe tout simplement pas
  pour `/api/generic/*`, ni en lecture ni en écriture.

Un champ `private` reste lisible/modifiable par du code Python interne (ORM direct) ou une méthode
RPC dédiée (`UserIdentityProvider.register_local_password`/`verify_local_password`, voir C) —
l'exclusion est une frontière de l'API générique, pas une restriction au niveau du modèle.

### C. Provider "local" — Argon2id, jamais de serveur OIDC maison

Pas de serveur OpenID Connect local (endpoint d'autorisation, JWKS, consentement représenterait une
surface de sécurité disproportionnée pour un aller-retour du process vers lui-même). Le provider
"local" est une simple stratégie identifiant/mot de passe :
- **Argon2id** (`argon2-cffi`, recommandation OWASP) : mémoire-difficile (coûteux à paralléliser sur
  GPU/ASIC, contrairement à un simple SHA-256), sel et paramètres de coût gérés par la bibliothèque
  — jamais de sel géré à la main. `UserIdentityProvider.register_local_password`/
  `verify_local_password`/`set_local_password` (classmethods/method) encapsulent tout le cycle de
  vie ; `verify_local_password` ré-empreinte silencieusement (`check_needs_rehash`) si les
  paramètres de coût par défaut ont changé depuis le dernier hachage stocké.
- `verify_local_password` ne distingue jamais "identifiant inconnu" de "mot de passe incorrect"
  dans son retour (`None` dans les deux cas) — pas d'énumération de comptes.

### D. Session instance vs. base courante — deux cookies distincts

Deux notions séparées, deux cookies séparés (voir §16 pour le cookie de base) :
- **`skolastix_session`** (`core/instance_session.py`) : prouve QUI l'utilisateur prétend être
  (identité vérifiée par un fournisseur), indépendamment de toute base. Cookie **signé**
  (`itsdangerous.URLSafeTimedSerializer`, `settings.secret_key`), **HttpOnly** (jamais lu par le
  JS). Pas de table des sessions ouvertes : le cookie porte tout. Il porte un **identifiant de
  session** tiré au hasard à chaque connexion (`sid`, `InstanceSession.session_id`), qui sert à le
  révoquer (voir « Révocation » ci-dessous).
- **`skolastix_db`** : quelle base est active (§16), non-HttpOnly (lu par `apiFetch()`).

**Deux échéances.** Une durée de vie **absolue**, `auth.session_absolute_timeout_minutes`
(instance.yaml, défaut 12 heures = 720 minutes), comptée depuis la vraie connexion (`logged_in_at`) :
au-delà, il faut se reconnecter même en restant actif, et le cookie est posé avec un `Max-Age` qui
ne la dépasse jamais. Et une **fenêtre d'inactivité** glissante, ci-dessous. Un cookie sans
identifiant de session (émis avant le 2026-12-30) est refusé : une reconnexion, une fois.

**Expiration par INACTIVITÉ, pas par durée fixe depuis la connexion** — `auth.
session_idle_timeout_minutes` (instance.yaml, défaut 12 heures = 720 minutes depuis le lot sécurité,
30 jours avant, voir instance.example.yaml) : `require_instance_session` réémet le cookie (nouvel horodatage signé, même
identité) une fois le jeton courant plus vieux que `_REFRESH_THRESHOLD_SECONDS` (5 minutes). La
fenêtre glisse donc au fil de l'activité ; seule une période d'inactivité ININTERROMPUE supérieure à
la valeur configurée laisse le cookie expirer et force une reconnexion. Lu dynamiquement à chaque
appel (`_max_age_seconds()`, pas une constante figée au chargement du module) — cohérent avec le
reste de la config (ex: `master_auth.py` relit `settings.master_db_local_auth` à chaque appel).

⚠️ **Course avec un `/logout` concurrent, trouvée par Playwright, pas par raisonnement a priori** :
une première version réémettait le cookie à CHAQUE requête, sans seuil. `frontend/e2e/auth.spec.ts`
("se déconnecter efface la session...") a alors échoué — plusieurs requêtes authentifiées restent en
vol au moment du clic sur "Se déconnecter" (chargement initial de page encore en cours) ; si l'une
d'elles répond APRÈS que `/logout` a supprimé le cookie, son propre `Set-Cookie` (jeton encore
valide) écrase la suppression et ressuscite silencieusement la session. Le seuil de 5 minutes rend
cette course impossible en pratique (un jeton tout juste émis à la connexion ne déclenche plus aucun
`Set-Cookie` lors des requêtes qui suivent immédiatement), tout en restant largement dominé par
`session_idle_timeout_minutes` — le comportement de fenêtre glissante réel n'en est pas affecté.

**Révocation** (audit d'architecture du 2026-12-29, SEC-5 point 5 ; `core/session_revocation.py`).
Le cookie signé reste valable cryptographiquement jusqu'à son échéance ; trois mécanismes le font
tomber avant :

- **Liste des sessions révoquées, dans chaque base** (table `revoked_sessions` : `session_id`,
  `logged_in_at`, `revoked_at` ; table hors ORM comme `exclusive_mode_state`, jamais exposée par
  l'API générique, créée dans les bases existantes par la détection des ajouts du socle,
  `modules/upgrade.py::detect_core_changes`). `POST /api/auth/logout` y inscrit la session courante :
  le même cookie, recopié sur un autre poste, ne sert plus. Chaque inscription purge les entrées dont
  la session aurait de toute façon expiré (`logged_in_at` antérieur à maintenant moins la durée de vie
  absolue, réglage courant) : la table garde la taille des déconnexions du dernier jour. **Le
  démarrage du serveur purge aussi** (décision du 2026-12-30) : `main.py::lifespan`, juste après la
  mise à niveau des bases, passe la même règle dans chaque base déclarée prête
  (`session_revocation.py::purge_at_startup`) — une base où plus personne ne se déconnecte ne garde
  pas ses entrées indéfiniment. Une seule fonction porte la règle, `purge_expired`, appelée par la
  déconnexion (`record_revocation`) et par le démarrage : une entrée dont la session vit encore n'est
  jamais supprimée. Une base en échec de mise à niveau n'est pas touchée ; une base où la purge
  échoue est journalisée et sautée, le démarrage continue. Chaque worker uvicorn la passe à son
  démarrage : sans danger, elle est idempotente. L'exécuteur des calculs à part (§ 9.J) ne la passe
  pas : il ne lit ni n'écrit cette liste, et le site démarre toujours. **Pourquoi dans la base** : elle est
  déjà partagée par toutes les copies du serveur (workers uvicorn, et machines avec PostgreSQL), et
  `current_db_user` y lit déjà l'identité à chaque requête ; la vérification est une colonne
  `EXISTS` de CETTE lecture (`session_revocation.py::lookup_identity`), sans requête de plus
  (`test_query_budgets.py` inchangé : 12 requêtes pour une lecture simple). Identité locale : sa
  base (`db_slug`). Identité fédérée : chacune des bases où elle a un compte (même parcours que le
  sélecteur, `instance_admin.py::databases_for_identity`). Une base illisible au moment de la
  déconnexion est journalisée et sautée.
- **`User.session_epoch`** (§ 24.C) : toute session ouverte avant cette date est refusée. Avancée
  par toute pose de mot de passe, et par `POST /api/auth/logout-everywhere` (« Me déconnecter de tous
  mes appareils », menu du compte), dans chaque base où l'identité a un compte ; ce dernier n'est pas
  réémis pour l'appelant (contrairement au changement de mot de passe) : tout le monde se
  reconnecte. Refusé sur l'instance de démonstration (compte partagé).
- **Console d'instance : `run/console_session_epoch`.** Le mot de passe maître et le droit de
  super-administrateur (paires `super_admins` d'instance.yaml) ne vivent dans aucune base : pas de
  table où inscrire leur session. Une date, comme `session_epoch`, dans le répertoire d'exécution de
  l'instance (partagé par les copies du serveur, comme `run/secret_key` ; écriture atomique par
  `os.replace`). Se déconnecter d'une session de console l'avance : toutes les sessions de console
  ouvertes avant perdent leurs droits de console (`require_instance_session` refuse la session du mot
  de passe maître, `instance_admin.py::is_super_admin` ne reconnaît plus la paire). Le mot de passe
  maître est un secret partagé, sans compte : fermer « sa » session, c'est fermer toutes les siennes.
  Un super-administrateur fédéré garde ses bases et se reconnecte pour revenir à la console.

La console vérifie aussi la révocation dans chaque base qu'elle consulte (`is_db_admin`,
`identity_exists_in`) : une session révoquée n'administre plus la base ni ne la voit dans le
sélecteur. Elle lit la liste seulement si la table existe (une base dont la mise à niveau a échoué
doit rester restaurable). Limites connues : une base restaurée depuis une sauvegarde antérieure
perd les révocations inscrites depuis ; une base hors service au moment de la déconnexion n'en
reçoit pas ; la durée de vie absolue borne ces deux cas. Tests : `tests/test_session_revocation.py`.

`require_instance_session` (dépendance FastAPI) décode et valide le cookie, lève `401
{code: "NOT_AUTHENTICATED"}` sinon. `current_db_user` (`database.py`) compose dessus : résout **ou
crée** le `User` de la base courante pour cette identité (`db.skolastix_user_id` posé — drapeau
ambiant, §15.V — lu par le futur moteur de droits, absent = mode système) — un utilisateur inconnu
de cette base précise est créé **sans aucun droit**, `first_name`/`last_name` repris des claims OIDC
portés dans la session (`None` → `"?"` faute de mieux pour le provider local, qui ne fournit pas ces
informations avant qu'un admin les édite).

`api_router`/`generic_router` (`main.py`) exigent désormais `Depends(current_db_user)` **et**
`Depends(check_write_token)` — toute route applicative (générique ou non, RPC compris) requiert une
session ET une base valides. Test : `app.dependency_overrides[current_db_user] = lambda: None`
(remplace la dépendance en entier, comme pour `get_db` — voir §16.A) reste suffisant pour les tests
existants, aucune session à simuler.

### E. Fournisseurs OIDC (Authlib) — ⚠️ non vérifié contre un vrai fournisseur

`core/oidc.py` enregistre un client Authlib (`OAuth().register(...)`) par provider `protocol: oidc`
de `identity_providers:` (instance.yaml) au chargement du module — sans appel réseau (le document de
découverte n'est récupéré qu'à l'usage réel), donc un provider "fictif" (EduConnect, métadonnées non
joignables, voir instance.example.yaml) ne casse rien tant qu'il n'est pas réellement sollicité.
`claim_mapping` (config par provider) associe chaque claim du fournisseur à nos champs
(`external_subject`/`first_name`/`last_name`/`email`, et `email_verified` si le fournisseur nomme
autrement cette revendication) — lu par `/api/auth/oidc/callback/{provider}`.

**Adresse garantie (`email_verified`)** — audit d'architecture du 2026-12-29, SEC-5 point 2. Le
callback range dans la session (`InstanceSession.email_verified`, reportée à chaque réémission du
cookie) si le fournisseur se porte garant de l'adresse : revendication `email_verified` vraie (le
booléen JSON, ou la chaîne `"true"` que certains envoient, `oidc.py::claim_is_true`), ou fournisseur
déclaré `trust_email: true` (`config.py::IdentityProviderConfig`, faux par défaut,
`oidc.py::provider_trusts_email`) — réservé à un annuaire qui n'émet que des adresses qu'il gère,
JAMAIS à un fournisseur où chacun déclare la sienne. Sans adresse, rien n'est garanti. Seule une
adresse garantie promeut un compte « en attente » (`database.py::current_db_user`, §24.B) ; un cookie
émis avant ce champ vaut « non garanti » (une reconnexion suffit). L'auto-création
(`auth.auto_provision_users`) n'en dépend pas : elle ne donne aucun droit.

Une `SessionMiddleware` Starlette (`itsdangerous` en interne aussi) est nécessaire UNIQUEMENT pour
qu'Authlib sécurise l'aller-retour vers le fournisseur (`state`/`nonce`) — cookie distinct de
`skolastix_session`, aucun rapport avec l'authentification de l'utilisateur elle-même.

**Non vérifié** : aucun vrai fournisseur OIDC disponible en local pour tester le round-trip complet
(redirection → consentement → callback → échange de code). Implémentation Authlib standard, mais à
valider dès qu'un vrai fournisseur (EduConnect réel ou tout autre) est disponible.

**Destination après connexion (`next`) — une seule règle, côté serveur et côté front** (audit
d'architecture du 2026-12-29, SEC-4 « redirection ouverte »). Avant : `oidc_callback` faisait
`RedirectResponse(url=next)` sans contrôle (`…/oidc/login/…?next=https://site-piege.example`
renvoyait l'utilisateur fraîchement connecté vers un site qui imite Skolastix) ; `oidc_login`
collait `next` sans l'encoder dans l'adresse de retour envoyée au fournisseur (un `&` y ajoutait des
paramètres) ; côté front, `Login.vue` suivait `window.location.href = next` après une connexion
locale, et `PasswordChange.vue` mettait `next` dans un lien (`javascript:` y exécutait du code).
Règle : `next` est un chemin de l'application — il commence par `/`, mais ni par `//` ni par `/\`
(lus par les navigateurs comme une adresse d'un autre site), et ne contient aucun caractère de
contrôle (le navigateur retire tabulations et sauts de ligne : `/<tab>/site` deviendrait `//site`) ;
sinon, il est remplacé par la destination par défaut (`/`, ou `/admin` pour le mot de passe maître).
Côté serveur, `auth_endpoints.py::safe_next()` ; côté front, `utils/safeNext.ts::safeNext()` (et
`nextFromLocation()`), appliquée par toutes les pages qui lisent `?next=` (`Login.vue`,
`MasterLogin.vue`, `PasswordChange.vue`, `SelectDatabase.vue`). Les deux suites de tests portent les
mêmes cas (`backend/tests/test_auth_redirect.py`, `frontend/src/utils/safeNext.test.ts`). Pendant
l'aller-retour OIDC, `next` attend, contrôlé, **dans la session** (`request.session["oidc_next"]`,
le cookie signé qu'Authlib utilise déjà pour `state`), et `oidc_callback` le relit (et le recontrôle)
au retour ; l'adresse de retour enregistrée chez le fournisseur reste fixe, et un `next` passé au
callback n'a plus d'effet. Vérifié par un fournisseur simulé (`test_auth_redirect.py`).

### F. Routes `/api/auth/*` et flux de connexion — pourquoi le provider local a besoin d'un champ "base"

Toutes publiques (`/logout` y compris — déconnecter un utilisateur déjà déconnecté doit rester un
no-op réussi, pas une 401), sauf `POST /password/change` et `POST /logout-everywhere`, qui exigent
un utilisateur connecté :
- `GET /providers` : fournisseurs actifs de l'instance (jamais `params`, qui porte les secrets
  client OIDC).
- `POST /login/local {identifier, password}` : voir ci-dessous.
- `GET /oidc/login/{provider_key}` / `GET /oidc/callback/{provider_key}` : Authlib standard.
- `POST /password-reset/request {identifier}` / `POST /password-reset/confirm {token,
  new_password}` : voir §17.G.
- `POST /logout` : efface le cookie et révoque la session (§ 17.D, « Révocation »).
- `POST /logout-everywhere` : « Me déconnecter de tous mes appareils » (§ 17.D).

**Tension découverte à l'implémentation, pas anticipée en conception** : la spécification initiale
prévoyait une authentification "au niveau instance" (avant tout choix de base, pour ne pas exposer
la liste des bases à un anonyme) — cohérent pour un provider OIDC fédéré (l'identité est vérifiée
indépendamment de toute base), mais **pas pour le provider local**, dont le mot de passe est stocké
dans `user_identity_providers` d'**une base précise**. Il n'y a donc pas de base contre laquelle
vérifier un mot de passe local avant qu'une base soit choisie.

**Résolution retenue** (décision explicite, pas la seule possible) : le champ "base" fait partie du
formulaire de connexion locale lui-même (`pages/Login.vue`), pré-rempli depuis `?db=` si présent —
pas une étape séparée avant le formulaire. `apiFetch()` (`services/api.ts`) redirige vers
`/login?next=<page d'origine>&db=<base déjà sélectionnée>` dès qu'une réponse `401
{code: "NOT_AUTHENTICATED"}` est reçue (même mécanisme que la redirection 428/404 vers
`/select-database`, voir §16.D) — le champ "base" du formulaire est donc déjà rempli dans le cas le
plus courant (l'utilisateur a déjà une base sélectionnée, juste pas de session valide). Le frontend
envoie l'en-tête `X-Skolastix-Database` pour cette requête depuis la valeur du **champ du
formulaire**, pas depuis le cookie `skolastix_db` habituel (`apiFetch()` n'est délibérément pas
utilisé ici). Succès : le backend pose **les deux cookies en une seule réponse**
(`skolastix_session` ET `skolastix_db`) — l'utilisateur a déjà choisi les deux dans le même
formulaire, inutile de le refaire passer par `/select-database`.

Conséquence : un provider OIDC fédéré n'a jamais besoin de connaître la base à l'avance (la session
s'établit avant tout choix de base, comme prévu initialement) ; seul le provider local en a
structurellement besoin, et c'est le formulaire lui-même qui la porte plutôt qu'une étape de
sélection préalable dédiée.

⚠️ **Conclusion trop large, corrigée au lot sécurité (§24)** : de cette tension on avait aussi
déduit qu'il fallait une route PUBLIQUE listant toutes les bases de l'instance (`GET
/api/instance/databases`), abandonnant l'intention initiale de ne pas exposer cette liste à un
anonyme. Or la contrainte ne portait que sur le FORMULAIRE : la base y est un **champ de saisie
libre**, que l'utilisateur remplit avec le nom de son établissement — qu'il connaît par ailleurs.
Rien n'a jamais exigé de lui servir la liste des autres. La route publique a donc été supprimée au
profit de `GET /api/instance/my-databases`, sous session et filtrée sur l'identité connectée ;
l'intention de conception d'origine est ainsi rétablie sans rien retirer au raisonnement ci-dessus.

Deuxième conséquence, celle-là restée implicite et bien plus grave (voir §24) : l'identité locale
posée dans la session ne retenait QUE l'identifiant saisi, jamais la base dans laquelle le mot de
passe avait été vérifié — elle valait donc comme identité d'INSTANCE. Corrigé par `db_slug`
(`core/instance_session.py`), et par une règle unique, `identity_valid_in(session, slug)`, appliquée
aux données (`current_db_user`) comme à la console d'instance (§19.E).

### G. Réinitialisation de mot de passe (provider "local" uniquement)

Deux entrées, un seul mécanisme sous-jacent : le self-service classique (`/password-reset/request`,
lien "Mot de passe oublié ?" sur `Login.vue`) et la création de base via la console d'administration
avec la case "Envoyer un lien de réinitialisation de mot de passe" (`AdminConsole.vue`, visible
seulement si `local` est actif sur l'instance) — cette dernière ajoutée précisément pour combler un
trou : sans elle, un admin désigné à la création d'une base où `local` est le SEUL provider n'aurait
jamais eu aucun moyen de définir un premier mot de passe (`verify_local_password` exige déjà un
`password_hash`, rien ne permettait jusque-là de le créer soi-même en self-service).

**`PasswordResetToken`** (`models/password_reset_token.py`) : jeton haché (`hashlib.sha256`, jamais
en clair en base) — un simple hachage rapide suffit ici, contrairement à Argon2id pour un mot de
passe : le jeton est un aléatoire cryptographique de 256 bits (`secrets.token_urlsafe(32)`), pas un
secret à faible entropie qu'il faudrait ralentir pour résister au brute-force ; on se protège
seulement contre une lecture directe de la base, pas contre une attaque par force brute sur le jeton
lui-même. Expiration (`auth.password_reset_ttl_minutes`, 60 par défaut), usage unique (`used_at`).
`info={"private": True}` sur `token_hash` (même mécanisme que `UserIdentityProvider.password_hash`,
§17.B) — un admin de base a pourtant `perm_read`/`perm_write` sur ce modèle comme sur tout autre
(`seed_admin_access`), rien d'autre ne l'en empêcherait.

⚠️ **Piège de fuseau horaire, vérifié avant d'écrire le code définitif** : SQLite (et une colonne
`DateTime` "naïve", le choix fait ici plutôt que `DateTime(timezone=True)`) ne conservent PAS l'info
de fuseau horaire au sein d'une colonne — une valeur écrite avec `datetime.now(timezone.utc)` revient
**naïve** à la lecture (`row.dt.tzinfo is None`), reproduit et confirmé avant l'implémentation. Une
comparaison directe (`record.expires_at < datetime.now(timezone.utc)`) lève alors `TypeError: can't
compare offset-naive and offset-aware datetimes`. Toujours écrite en UTC ici (jamais autre chose),
donc toujours sûr de réattacher `tzinfo=utc` explicitement avant de comparer (`_as_utc()`, dans le
même fichier).

**`core/mailer.py`** : enveloppe fine autour de `fastapi-mail`. `settings.smtp` (`config.py`) absente
ou incomplète (host/user/password/from_address) = envoi IMPOSSIBLE, `RuntimeError` explicite au
moment de l'envoi — **jamais** de repli silencieux (journaliser le lien à la place enverrait un
signal dangereux si oublié actif en production). Config de dev volontairement **fictive**
(`instance.yaml`, `smtp.example.com`) — aucun serveur réel derrière, l'échec de connexion
(`aiosmtplib.errors.SMTPConnectError`) est attrapé et journalisé (voir plus bas) sans jamais faire
échouer la requête HTTP appelante. Sur une instance de démonstration (`demo_instance: true`,
§27.I), `_connection_config()` refuse tout envoi avant même de lire `smtp:`, et les trois routes de
mot de passe (`/password-reset/request`, `/password-reset/confirm`, `/password/change`) répondent
`403` (`auth_endpoints.py::_refuse_on_demo_instance`).

**`POST /api/instance/admin/databases`** (voir §19) : nouveau champ `send_password_reset: bool`. Si
vrai, au lieu du pré-appariement habituel (`provider_key="pending"`), crée directement un compte
`local` **sans mot de passe** pour `admin_email`, émet un jeton, envoie l'email. Un échec d'ENVOI
(SMTP mal configuré, indisponible...) **ne fait jamais échouer la création de la base** — celle-ci
est déjà entièrement réussie à ce stade (schéma créé, compte local créé, jeton émis) ; seul le champ
`password_reset_email_sent` de la réponse distingue les deux issues, pour que l'admin sache s'il doit
relancer l'envoi ou communiquer le lien autrement. Même logique dans `password_reset_request` (self-
service) : l'échec d'envoi est journalisé (`logger.exception`) mais la réponse HTTP reste `{"status":
"success"}` — comme pour l'énumération ci-dessous, l'appelant ne doit jamais pouvoir distinguer un
échec d'envoi d'un identifiant inconnu.

**Énumération** : `password_reset_request` retourne **toujours** la même réponse générique, qu'un
compte local corresponde ou non à l'identifiant fourni — un email n'est envoyé que si un compte
existe réellement, mais rien dans la réponse HTTP ne permet à l'appelant de le déduire. Même
principe pour `password_reset_confirm` : jeton invalide, expiré, ou déjà utilisé produisent tous le
même message générique (`PasswordResetToken.consume` ne distingue jamais la raison précise).

**Ni par le temps de réponse** (audit d'architecture du 2026-12-29, BACK-8 point 2) : la route
attendait l'envoi du courriel (`await send_password_reset_email`) seulement quand le compte
existait — quelques centaines de millisecondes de plus, qui révélaient l'existence du compte. Le
courriel part désormais **après** la réponse (`BackgroundTasks` de FastAPI,
`_send_reset_email_after_response`, qui journalise un échec d'envoi). La route est passée en `def` :
son SQL ne tourne plus sur la boucle d'événements (§18.K). Reste une différence de quelques
millisecondes (écriture du jeton, une ligne) ; l'écrire dans la tâche de fond demanderait une
session à part, la session de la requête étant fermée avant les tâches de fond. `create_database`,
elle, garde l'envoi dans la requête (le résultat est rapporté par `password_reset_email_sent`, et
seul un super-administrateur l'appelle) : passée en `def`, elle envoie depuis son fil par sa propre
boucle (`asyncio.run`).

**Bug réel trouvé en vérifiant ce mécanisme en conditions réelles** (pas par pytest seul) : voir
§16.F — la trace de l'échec SMTP attendu (config fictive de dev) était elle-même remplacée par une
erreur de FORMATAGE de log, masquant le message qu'on cherchait justement à lire.

### H. Journalisation de la connexion locale — fail2ban en première ligne, plancher applicatif depuis le lot sécurité (§24)

Contrairement au mot de passe maître (`core/master_auth.py`, voir §19.A), `login_local` (`api/
auth_endpoints.py`) ne journalisait RIEN jusqu'ici — un compte local pouvait être brute-forcé sans
laisser aucune trace. Corrigé : chaque ÉCHEC est journalisé en `WARNING` (jamais un succès — le flux
normal et quotidien de l'application, le journaliser en `WARNING` noierait le signal utile).
`core/client_ip.py` (extrait de `master_auth.py`, réutilisé ici) résout l'IP réelle du client, avec
la même prudence vis-à-vis d'un reverse proxy (voir §19.A).

**Verrouillage applicatif ajouté PUIS retiré dans la même session, après discussion explicite avec
l'utilisateur — raisonnement consigné ici tel qu'il a été formulé.** Un premier passage avait ajouté
un verrouillage par IP (5 tentatives / 15 min, symétrique à un mécanisme équivalent alors présent
dans `master_auth.py`) en plus des filtres fail2ban ci-dessous. Question posée en relecture : *"Est-ce
que c'est pertinent d'avoir deux systèmes complémentaires sur le même sujet ? Ne faut-il pas déléguer
la gestion complète de la sécurité brute-force à fail2ban ?"*

Réponse initiale de l'assistant, listant plusieurs arguments en faveur des deux couches
(non-instantanéité de fail2ban — délai de lecture de log —, protection contre l'épuisement de
ressources avant le rejet applicatif, agrégation multi-workers manquante côté fail2ban). **Décision
finale de l'utilisateur, qui l'emporte sur cette réponse initiale** :
- La latence de réaction de fail2ban (quelques centaines de ms à quelques secondes) est un faux
  sujet — négligeable face à la fenêtre de 15 minutes d'un brute-force réel.
- **Un système applicatif "dégradé" en plus de fail2ban est PLUS DANGEREUX qu'utile** : sa seule
  présence peut laisser croire à un administrateur qu'une protection existe déjà, et donc le pousser
  à ne pas prendre au sérieux la mise en place de fail2ban — alors que, comme établi ci-dessous,
  fail2ban reste indispensable dans tous les cas. Mieux vaut une seule ligne de défense clairement
  identifiée comme non-optionnelle que deux, dont l'une donne un faux sentiment de sécurité si
  l'autre n'est pas déployée.
- Contrepartie explicitement acceptée par l'utilisateur pour que ce choix soit sûr : un test
  automatisé (`backend/tests/test_fail2ban_filter_contracts.py`, voir plus bas) doit vérifier en
  continu que le FORMAT des lignes de log correspond bien aux filtres fail2ban réellement déployés —
  répond au risque de "dérive silencieuse" (un message de log modifié plus tard casse fail2ban sans
  qu'aucune erreur ne le signale).

**Conséquence (jusqu'au lot sécurité)** : `login_local` et `verify_master_password` (§19.A) n'ont
eu, pendant toute cette période, AUCUN verrouillage propre — `core/rate_limit.py` (le module
`IpLockout` introduit puis retiré) avait été supprimé, et les filtres fail2ban portaient la
**totalité** de la protection.

⚠️ **REVENU DESSUS au lot sécurité (§24), après audit — décision de l'utilisateur, sur proposition
argumentée.** Ce qui a fait changer d'avis n'est pas un contre-argument technique à ce qui précède
(le raisonnement ci-dessus reste juste, et fail2ban reste préférable : il agit plus tôt et couvre
toute la machine), mais le caractère **binaire** de la conclusion : *là où fail2ban n'est pas
déployé, il ne restait rien du tout*. Or ces cas sont ordinaires et, surtout, INVISIBLES —
conteneur sans accès aux journaux de l'hôte, instance de démonstration, hébergement sans main sur
le pare-feu, ou fail2ban mal configuré qui ne trouve pas son fichier de log et échoue en silence.
Un service sans anti-brute-force se comporte exactement comme un service protégé.

La crainte d'origine (« un système applicatif dégradé peut faire croire qu'une protection existe
déjà, et faire prendre fail2ban moins au sérieux ») est traitée par l'écrit plutôt que par
l'absence : `core/rate_limit.py`, les deux filtres `.conf` et leurs jails d'exemple disent tous
explicitement que le limiteur applicatif ne remplace pas fail2ban. `core/rate_limit.py` est donc
réintroduit — fenêtre glissante en mémoire, quota par (IP + identifiant visé), **seuls les échecs
comptés** pour les connexions — sur `login_local`, `verify_master_password` et, nouveauté,
`password-reset/request` (voir plus bas). Les filtres fail2ban restent **non optionnels** en
production, et le contrat de format ci-dessous reste vérifié en continu.

**`backend/tests/test_fail2ban_filter_contracts.py`** — le garde-fou contre la dérive silencieuse
demandé explicitement par l'utilisateur : lit les VRAIS fichiers `.conf` déployés (`configparser`,
jamais une copie du regex dupliquée dans le test, qui pourrait dériver indépendamment du filtre réel)
et les confronte à de vraies lignes de log produites en appelant `verify_master_password`/
`login_local` tel quel (même `Formatter`/`Filter` que `main.py`). Vérifié en le cassant
délibérément : reformuler un seul message de log fait échouer le test immédiatement, avec un message
d'erreur montrant la ligne réelle qui ne matche plus aucune `failregex` — exactement le signal qui
manquait avant.

⚠️ **Bug de propagation trouvé en vérifiant ce mécanisme en conditions réelles, depuis corrigé**
(pas par pytest seul, initialement) : le champ `[db=...]` en DÉBUT de ligne de log
(`core/log_context.py::current_db_slug`) affichait **"-"** même quand une base était bel et bien
résolue pour la requête — vérifié avec une vraie requête `X-Skolastix-Database: timetable` avant
d'écrire le filtre fail2ban définitif, sans quoi ce bug serait passé inaperçu. Cause confirmée
empiriquement (pas juste supposée) : `current_db_slug` était initialement posé dans
`resolve_database`, une dépendance FastAPI SYNCHRONE (`def`, pas `async def`) — FastAPI dispatche
chaque dépendance synchrone via `anyio.to_thread.run_sync`, qui copie le `contextvars.Context`
ambiant dans CHAQUE thread de threadpool séparément ; une mutation faite via `ContextVar.set(...)`
dans la copie utilisée par une dépendance ne se propage donc JAMAIS à la copie (différente) utilisée
par la dépendance/l'endpoint suivant, contrairement à ce qu'un `ContextVar` laisse supposer à
première vue (l'idiome marche pour du code qui reste dans le MÊME contexte asyncio, pas across
plusieurs dispatches threadpool indépendants). **Corrigé** en posant `current_db_slug` au niveau
middleware ASGI (`core/log_context.py::DbSlugContextMiddleware`, enregistré dans `main.py`) — voir
§16.G pour le détail complet du correctif et sa vérification (test + `curl` en conditions réelles).
`login_local` continue par ailleurs d'inclure la base explicitement dans le TEXTE de ses propres
messages de log ("base : `<slug>`") — désormais redondant avec le `[db=...]` externe, corrigé, mais
laissé tel quel (inoffensif) ; les filtres fail2ban continuent eux aussi d'accepter n'importe quelle
valeur pour le `[db=...]` externe (`\[db=\S+\]`), par robustesse, sans plus en dépendre pour la
raison qui avait initialement motivé ce choix.

**Trois compteurs, temps constant, compteur borné** (audit d'architecture du 2026-12-29, SEC-4
« limitation de débit contournable »). Trois faiblesses du plancher applicatif, trois corrections :

- **la pulvérisation passait** : le seul compteur était tenu par `ip|base|identifiant` — essayer UN
  mot de passe courant sur mille comptes, depuis une adresse, ne touchait jamais deux fois la même
  clé. `login_local` tient désormais trois compteurs d'échecs à la fois (`_login_counters`), tous
  contrôlés avant le calcul Argon2 et incrémentés à chaque échec : `login_local` (`ip|base|
  identifiant`, `auth.rate_limit_attempts`, 10), `login_local_ip` (l'adresse seule, tous comptes,
  `auth.rate_limit_attempts_per_ip`, 50 — plus large, un établissement sortant souvent par une seule
  adresse) et `login_local_account` (`base|identifiant`, toutes adresses,
  `auth.rate_limit_attempts_per_account`, 20 — protège un compte visé depuis plusieurs adresses ;
  revers assumé, le compte est alors bloqué pour tous le temps de la fenêtre, titulaire compris) ;
- **le temps de réponse révélait les comptes** : pour un identifiant inconnu (ou un compte local
  sans mot de passe), `verify_local_password` répondait sans calculer d'Argon2, des dizaines de
  millisecondes plus tôt. Il vérifie désormais le mot de passe contre une empreinte factice
  (`models/user.py::_DUMMY_PASSWORD_HASH`, calculée une fois au chargement) : les deux cas prennent
  le même temps. La réinitialisation du mot de passe vise le même objectif par l'envoi différé du
  courriel (BACK-8, chantier distinct) ;
- **le compteur grossissait sans limite** : un dictionnaire avec une entrée par clé, jamais retirée,
  même vide. Désormais (`core/rate_limit.py`) : un compteur vidé par la fenêtre est **retiré** ; les
  compteurs sont rangés par dernière tentative (`OrderedDict`), et chaque enregistrement balaie en
  tête ceux qui ont expiré ; au-delà de `MAX_KEYS` (100 000), le moins récemment touché est oublié.
  `enforce` ne crée plus jamais d'entrée (l'ancien `defaultdict` en créait une à chaque contrôle,
  succès compris). Accès sous verrou : les routes `def` tournent dans un pool de threads.

**Plusieurs workers : compteur non partagé, fenêtre d'une heure — décision de l'utilisateur du
2026-12-30** (audit d'architecture, BACK-8 point 1). L'audit posait en préalable aux workers
multiples un compteur partagé (en base, dans un fichier commun ou dans Redis). Écarté : chaque
worker garde ses compteurs en mémoire, et **ses plafonds sont donc multipliés par le nombre de
workers** — 4 au plus avec le paquet Debian (§27.J), soit au pire 40 essais par heure sur un compte
depuis une adresse, 80 sur un compte toutes adresses confondues, 200 depuis une adresse tous comptes
confondus. En contrepartie, la fenêtre passe de 15 minutes à **1 heure**
(`auth.rate_limit_window_minutes: 60`), ce qui divise par quatre le rythme soutenable d'une attaque
lente. **fail2ban**, qui lit le journal commun à tous les workers, reste la protection principale.
Ses jails d'exemple gardent `findtime = 15m` : elles comptent par adresse, tous comptes confondus,
et un établissement sort souvent par une seule adresse — sur une heure, quelques fautes de frappe
de toute une salle des professeurs banniraient l'établissement entier ; l'attaque lente, sous le
seuil de la jail, est arrêtée par le plancher applicatif, qui compte par compte sur l'heure. Le
message de refus dit « Réessayez plus tard » (l'attente peut atteindre la fenêtre). Tests : `test_local_login_security.py::
TestRateLimitCounters` (pulvérisation arrêtée, compte visé depuis six adresses protégé, Argon2
factice appelé et de même durée, compteur plafonné, compteur expiré retiré).

### I. Désactivation de compte (`User.active`) et robustesse des mots de passe locaux

`User.active` (bool, défaut `True`) : coupe l'accès d'un compte sans le supprimer — conserve
l'historique et les rattachements (`Teacher`, cours, vœux…), utilisable aussi bien pour un compte
local que fédéré OIDC (un compte OIDC n'a pas de mot de passe à invalider, la désactivation est donc
la SEULE coupure possible pour lui). Point d'application unique : `current_db_user` (`database.py`)
— le même point que celui qui résout `idp`/`idp.user` pour les deux familles de provider, `raise
HTTPException(403, {"code": "USER_INACTIVE"})` juste avant de retourner l'utilisateur. `login_local`
ajoute un rejet **immédiat**, avant même de poser la session (meilleure UX qu'attendre le premier
appel applicatif) — mais `current_db_user` reste la protection FAISANT AUTORITÉ : elle seule couvre
OIDC (dont la session s'établit via `oidc_callback`, hors de portée d'un contrôle à la connexion) et
les sessions déjà ouvertes au moment où le compte est désactivé.

`_validate_password_strength` (`models/user.py`) : longueur minimale (`auth.password_min_length`,
8 par défaut) **et** diversité de caractères (au moins 3 des 4 catégories majuscule/minuscule/
chiffre/spécial) — la longueur seule laisserait passer des mots de passe triviaux. Point
d'application unique, à la RACINE (`UserIdentityProvider.register_local_password`/
`set_local_password`), jamais dupliqué endpoint par endpoint : tout appelant (reset par email,
changement volontaire — voir J — création du compte admin initial d'une base) passe forcément par
l'un des deux.

`User.update()` refuse désormais de vider un email déjà renseigné (`if 'email' in vals and not
vals['email'] and self.email: raise ValueError(...)`) — comparaison faite contre l'état AVANT
délégation à `super().update()`, donc contre l'ancienne valeur. Un email peut toujours être
**remplacé** par un autre, ou posé pour la première fois (`self.email` alors `None`, donc falsy —
la condition ne se déclenche pas) ; seul un RETRAIT pur est bloqué. `HasUserAccount.
_sync_user_account` (§17.A) ne propage jamais `None`, donc aucun conflit avec la synchro Teacher/
Student → User existante.

⚠️ **Piège de `server_default` sur une colonne booléenne, trouvé en vérifiant en conditions
réelles** (invisible à `pytest`, qui écrit toujours via l'ORM) : `server_default="false"` (une
chaîne Python passée telle quelle) se compile en le littéral SQL **`DEFAULT 'false'`** — une chaîne
de texte, pas un booléen. `init_demo.py`/`init_db.py` seedent `res_groups`/`user_identity_providers`
en **SQL brut** (`db.execute(text("INSERT INTO ..."))`), qui ne passe jamais par le `default=`
Python-côté-ORM ; une ligne insérée sans lister explicitement une nouvelle colonne NOT NULL retombe
sur ce `server_default`, et SQLite stocke alors la chaîne non-vide `"false"` — relue par l'ORM,
n'importe quelle chaîne non-vide est *truthy*. Résultat observé : `must_change_password` valait
`True` pour TOUT compte fraîchement seedé, y compris `demo@skolastix.app`, provoquant une
redirection forcée vers `/password-change` dès la première connexion. Corrigé avec
`sqlalchemy.true()`/`false()` (`from sqlalchemy import true as sa_true, false as sa_false`), qui
compilent vers le littéral correct par dialecte (`1`/`0` sur SQLite, `true`/`false` sur PostgreSQL).

### J. Changement de mot de passe — volontaire et forcé (`must_change_password`)

**Volontaire** : `POST /api/auth/password/change` (`auth_endpoints.py`), `{current_password,
new_password}`, exige une session déjà ouverte (`user=Depends(current_db_user)` posé directement sur
la route, comme `whoami`/`get_menus` — voir §18.H — pas au niveau routeur, `auth_router` restant
public par ailleurs). Vérifie le mot de passe actuel (`UserIdentityProvider.verify_password`,
factorisé hors de `verify_local_password` pour être appelable sur une identité déjà résolue plutôt
que sur un identifiant à chercher depuis zéro), puis délègue à `set_local_password` (robustesse +
purge de `must_change_password`, voir I).

**Bypass DÉLIBÉRÉ et ÉTROIT du moteur de droits**, documenté dans le code : la plupart des
utilisateurs (un enseignant, par ex.) n'ont structurellement aucun droit d'écriture sur
`user_identity_providers` — ce n'est pas censé être le cas, changer SON PROPRE mot de passe doit
rester possible quel que soit le profil de droits. `db.skolastix_user_id` est mis à `None`
temporairement (drapeau ambiant restauré dans un `finally` — même idiome que `HasUserAccount.
_sync_user_account`/`db._syncing_user_account`, §17.A) autour de `verify_password`/
`set_local_password` — la légitimité de cette écriture précise est déjà entièrement vérifiée par le
code AVANT le bypass (`idp.user_id == user.id`, mot de passe actuel contrôlé), pas une ouverture
générale du moteur de droits.

**Forcé** : `UserIdentityProvider.must_change_password` (bool, défaut `False`) — posé par un admin
(via le CRUD générique sur `user_identity_providers`, aucun endpoint dédié, voir §18.L), jamais côté
`User` : conceptuellement lié au provider "local" uniquement (comme `password_hash`), un compte
purement OIDC n'a pas de mot de passe à forcer. Vérifié dans `current_db_user`, juste après
`USER_INACTIVE` : `if idp.provider_key == "local" and idp.must_change_password and request.url.path
not in _PASSWORD_CHANGE_GATE_EXEMPT_PATHS: raise HTTPException(403, {"code":
"PASSWORD_CHANGE_REQUIRED"})`. Deux routes exemptées, et seulement deux : `/api/auth/password/
change` (la route qui permet d'en sortir) et `/api/ui/whoami` (seul moyen pour le frontend de
DÉTECTER l'état — sans cette exemption, `whoami` elle-même serait bloquée et le frontend n'aurait
aucun moyen de savoir pourquoi). `set_local_password` purge systématiquement le drapeau, quel que
soit le chemin qui pose effectivement un nouveau mot de passe (changement volontaire ci-dessus,
reset par email — §17.G — ou tout code interne) : la seule chose qui compte est qu'un nouveau mot de
passe ait été choisi.

**Frontend** (`pages/PasswordChange.vue`, route `/password-change`) : formulaire unique réutilisé
pour les deux cas (mot de passe actuel + nouveau + confirmation), différencié par `?forced=1` pour
le message/la redirection post-succès. Défense en profondeur à deux niveaux, cohérente avec le
principe déjà en place pour `NOT_AUTHENTICATED`/`DATABASE_REQUIRED` (§16.D) : `NotebooksTree.vue`
redirige dès que `fetchWhoAmI()` renvoie `must_change_password: true` (avant que l'utilisateur ait
l'occasion d'interagir avec le reste de l'IHM) ; `apiFetch()` intercepte en plus le code
`PASSWORD_CHANGE_REQUIRED` sur N'IMPORTE QUEL appel ultérieur — couvre le cas où le drapeau est posé
PENDANT une session déjà ouverte, que le premier mécanisme ne peut pas anticiper. `USER_INACTIVE`
(voir I) suit le même patron d'interception dans `apiFetch()`, avec retour vers `/login?reason=
inactive` plutôt que `/password-change` — aucune échappatoire prévue pour un compte désactivé,
contrairement à `must_change_password`.
