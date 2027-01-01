[Architecture technique](../architecture.md) › § 24

## 24. Lot Sécurité — Audit et Durcissement

Chapitre issu d'un audit demandé explicitement (« Klepsydrix est-il sensible aux attaques CSRF ? et
plus globalement quels sont les points faibles en termes de sécurité ? »), puis de sa mise en œuvre
complète. Il consigne ce qui a été trouvé, ce qui a été changé, et — surtout — les décisions
antérieures sur lesquelles ce lot revient, avec leur raison.

### A. CSRF : de trois coïncidences à une règle

**Verdict de l'audit** : l'application n'était pas exploitable en CSRF, mais par accumulation
d'effets de bord, sans aucun mécanisme dédié (ni jeton, ni contrôle d'origine). Trois barrières,
chacune héritée d'une autre décision :

1. `SameSite=Lax` sur le cookie de session ;
2. l'en-tête `X-Skolastix-Database`, obligatoire sur toutes les routes applicatives — un en-tête
   personnalisé force un préflight CORS qu'une origine étrangère ne passe pas ;
3. le corps JSON : FastAPI ne désérialise un corps que si `Content-Type: application/json`, type
   non « simple » qui force lui aussi un préflight — un `<form>` HTML ne peut donc rien livrer.

Aucune n'était testée en tant que protection, et chacune avait son angle mort — notamment
`SameSite=Lax`, inopérant face à un attaquant « same-site » (autre sous-domaine du même domaine
enregistrable) ou à un déploiement en HTTP clair.

**`core/csrf.py::OriginCheckMiddleware`** transforme ces coïncidences en règle unique : sur toute
méthode d'écriture, `Origin` (à défaut `Referer`) doit appartenir aux origines autorisées ou à
l'origine de l'application elle-même. Absence des DEUX en-têtes = requête acceptée : ce n'est alors
pas un navigateur (curl, script, sonde, `TestClient`), donc pas de cookie ambiant qu'un tiers
pourrait faire jouer — refuser casserait tout l'outillage sans rien protéger. Testé par
`tests/test_csrf.py`, qui fixe la frontière dans les deux sens.

**La seule route réellement CSRF-able** était `POST /api/instance/admin/databases/{slug}/restore` :
envoi multipart (type de contenu « simple », donc aucun préflight), `confirm` en paramètre d'URL,
aucun en-tête personnalisé — un `<form>` sur un site tiers suffisait, et son effet est le plus
destructif de l'application. Le contrôle `confirm != slug` n'y changeait rien : il protège d'une
erreur humaine, pas d'un attaquant, qui recopie le slug (public à l'époque, cf. §24.C). Elle prend
désormais un **corps JSON avec le fichier en base64**, convention déjà utilisée par tous les champs
binaires du produit (`{filename, mime_type, data_base64}`). Effet de bord : plus aucun `UploadFile`
dans le projet, `python-multipart` retiré des dépendances.

### B. Ce qui n'était pas du CSRF, et qui était pire

**Usurpation inter-établissements par le provider local.** La session ne retenait que
`(provider_key="local", subject=<identifiant saisi>)` — jamais la base où le mot de passe avait été
vérifié — tandis que `current_db_user` cherchait ce couple dans la base désignée par l'en-tête,
choisi librement par l'appelant. Un admin de n'importe quelle base (droit `create` sur
`user_identity_providers`, normal pour le groupe « Admin ») pouvait donc s'y créer un compte local
portant l'identifiant d'un utilisateur d'une AUTRE base, s'y connecter, changer d'en-tête, et
devenir cette personne avec tous ses droits. Le raisonnement était **déjà écrit** dans
`config.py::SuperAdminPair` — mais sa conclusion n'avait été tirée que pour `super_admins`, pas pour
les comptes ordinaires. Fermé par `InstanceSession.db_slug`, scellé dans le cookie signé.
**Complété le 2026-12-29** (audit d'architecture, SEC-1) : la console d'instance ne l'appliquait
pas, l'administrateur d'une base pouvait encore sauvegarder, restaurer ou supprimer une autre base
par ce même détour. La règle est désormais une seule fonction, partagée par les données et la
console (`identity_valid_in`, §19.E).

**Pré-appariement par email détournable.** Même cause : pour le provider local, `session.email` vaut
l'identifiant saisi. La promotion d'une ligne `pending` (admin désigné à la création d'une base)
n'accepte donc plus que les providers **fédérés**.

**Complété le 2026-12-29** (audit d'architecture, SEC-5 point 2) : un fournisseur fédéré ne vérifie
pas forcément l'adresse qu'il renvoie. Chez un fournisseur où l'on déclare une adresse sans la
prouver, quiconque déclarait celle de l'administrateur désigné prenait sa place, groupe « Admin »
compris. La promotion exige donc en plus une adresse **garantie** (`InstanceSession.email_verified`) :
revendication `email_verified` vraie au retour du fournisseur, ou fournisseur déclaré
`trust_email: true` dans `identity_providers:` (désactivé par défaut, pour un annuaire qui fait
autorité sans envoyer la revendication) — voir §17.E. Les adresses sont comparées après
normalisation (`models/user.py::normalize_email` : espaces retirés, minuscules), et la ligne
`pending` est écrite sous cette forme par `create_database`. Tests :
`tests/test_oidc_email_verified.py`, `test_instance_admin.py::TestPendingPairingPromotion`.

**XSS stocké dans les rapports d'assistant.** Les champs `type: "html"` sont rendus via `innerHTML`
(`GenericForm.vue`) et interpolaient sans échappement des libellés venus de la base — et, pour
l'import STS-web, directement du fichier XML fourni. Un nom d'enseignant valant `<img src=x
onerror=…>` exécutait du JavaScript dans la session de l'administrateur qui lance l'assistant.
`core/html_text.py::esc` + `tests/test_wizard_html_escaping.py`, qui vérifie la propriété (aucune
balise active ne ressort) plutôt que la présence de l'appel.

**`secret_key` de démonstration — supprimée.** Publique (elle est dans le dépôt) : la connaître
suffisait à forger une session pour n'importe quelle identité, mot de passe maître compris. Une
première correction refusait de démarrer avec elle quand `server.public_base_url` désignait un hôte
non local ; mais ce réglage décrit l'adresse **affichée**, pas celle **écoutée**, et
`start_services.sh` écoutait sur `0.0.0.0` : un poste de développement joignable sur le réseau
acceptait une clé connue de tous (audit d'architecture du 2026-12-29, SEC-5 point 3). Désormais
(`core/secret_key.py::instance_secret_key()`, seule source de la clé, lue par
`instance_session.py` et la `SessionMiddleware` de `main.py`) :
- `secret_key` renseignée : elle sert telle quelle. `install.sh` la tire au hasard en créant
  `instance.yaml` (fichier en 0600), comme le paquet `.deb` (`deploy/deb/postinst`) et la version
  de bureau ;
- absente, vide (`${env:…}` sans variable) ou égale à l'ancienne valeur de démonstration : une clé
  est tirée au hasard au premier démarrage, rangée dans le répertoire d'exécution
  (`run/secret_key`, §9.J), créée en 0600 (droits resserrés si quelqu'un les a élargis), puis
  réutilisée. Création atomique (fichier temporaire puis `os.link`, qui échoue si la clé existe) :
  deux workers qui démarrent ensemble gardent la même. L'ancienne valeur ne signe plus jamais rien ;
- `core/startup_checks.py` calcule la clé dès le démarrage (un répertoire non inscriptible arrête
  le service avec un message clair), signale une ancienne valeur de démonstration encore écrite, et
  rappelle, hors poste local, qu'une même clé doit être renseignée sur chaque machine si plusieurs
  servent l'instance ;
- `start_services.sh` écoute sur `127.0.0.1` par défaut (backend et Vite, qui relaie `/api`) ; sur
  le réseau seulement si on le demande (`start --network` ou `SKOLASTIX_LISTEN_HOST=0.0.0.0`, voir
  §27.B). Le relais de Vite vise `127.0.0.1` (`localhost` peut se résoudre d'abord en `::1`).
Effacer `run/secret_key` déconnecte tout le monde au redémarrage suivant : c'est aussi la façon de la
renouveler. Tests : `tests/test_secret_key.py`, `tests/test_startup_checks.py`.

**Joker CORS.** `CORSMiddleware` est monté avec `allow_credentials=True` (indispensable : toute
l'authentification est par cookie). Dans cette combinaison, Starlette ne renvoie pas `*` mais
**l'origine appelante** — un `allowed_origins: ["*"]` écrit pour « débloquer » un déploiement aurait
donc annulé d'un coup les trois barrières de §24.A. Refusé par un validateur pydantic.

### C. Ce que l'audit a fait remonter comme conclusions trop larges

- **Liste publique des bases** : voir §17.F. La contrainte du provider local portait sur le
  formulaire, pas sur l'existence d'une route publique. `GET /api/instance/databases` supprimée,
  remplacée par `my-databases` sous session et filtrée sur l'identité.
- **Auto-création d'utilisateurs** : `current_db_user` créait silencieusement un `User` dans toute
  base dont on nommait le slug. Sain pour une instance mono-établissement fédérée, mais sur une
  instance multi-établissements fédérée par le même OIDC académique, n'importe quel enseignant de
  l'académie pouvait faire apparaître une ligne `users` dans CHAQUE base. Désormais
  `auth.auto_provision_users`, **faux par défaut**, avec un refus structuré (`NOT_PROVISIONED`) que
  le frontend traduit par un retour au sélecteur — plus utile à l'utilisateur qu'une application
  vide.
- **Anti-brute-force entièrement délégué à fail2ban** : voir §17.H pour l'historique complet de
  l'aller-retour. Le raisonnement d'origine reste valable ; seule sa conclusion binaire est
  corrigée.
- **Sessions non révocables** : le cookie signé n'a aucun état serveur, donc un mot de passe changé
  après une compromission laissait l'intrus connecté — le geste même censé couper l'accès ne coupait
  rien. `User.session_epoch` (colonne privée, jamais exposée par l'API générique) est avancée par
  toute pose de mot de passe et comparée au `logged_in_at` scellé dans le cookie. La session de
  celui qui fait le changement est réémise dans la foulée : les autres navigateurs tombent, le sien
  continue — sans quoi le parcours `must_change_password` deviendrait une impasse. Durée
  d'inactivité par défaut ramenée de 30 jours à 12 heures.
  **Depuis le 2026-12-30** (audit d'architecture, SEC-5 point 5), les sessions sont révocables une
  à une : identifiant de session dans le cookie, liste des sessions révoquées dans chaque base
  (« Se déconnecter »), bouton « Me déconnecter de tous mes appareils » qui avance `session_epoch`,
  durée de vie absolue (12 heures par défaut) — voir § 17.D, « Révocation ».

  ⚠️ **Seule nouveauté de schéma de ce lot, et donc seule action de déploiement.** Une base CRÉÉE
  après ce lot porte la colonne d'office (`init_db.py::init_prod_data` appelle
  `Base.metadata.create_all`, qui construit les tables depuis les modèles) — rien à modifier dans
  `init_db.py` ni dans les seeds (`init_demo.py` insère `users` en SQL brut avec une liste de
  colonnes explicite : `session_epoch` y reste `NULL`, ce qui est bien le sens voulu, « aucune
  session révoquée »). Mais `create_all` fonctionne en `checkfirst` : il crée les tables MANQUANTES
  et ignore en silence celles qui existent déjà — il ne compare jamais les colonnes et n'émet jamais
  d'`ALTER`. Une base EXISTANTE ne se met donc pas à jour au démarrage, et l'absence de la colonne
  ne se manifesterait qu'à la première requête, par une erreur SQL. En l'absence d'outil de
  migration (choix assumé du projet), la mise à niveau est à jouer une fois par base de l'instance :

  ```sql
  ALTER TABLE users ADD COLUMN session_epoch TIMESTAMP;  -- DATETIME en SQLite
  ```

### D. Plafonds, formats, et le reste

- **Aucune limite de taille n'existait nulle part** — ni photo d'enseignant, ni fichier STS-web, ni
  restauration. Un « portrait » de 500 Mo était stocké en base64 dans la base (+33 %) et rechargé
  en mémoire à chaque ouverture de la fiche. `core/upload_limits.py` : un middleware sur
  `Content-Length` (avant lecture du corps, couvre tout endpoint présent et futur),
  `server.max_upload_mb` / `max_restore_upload_mb`, un contrôle par champ pour le message
  utilisateur, et un garde côté `BinaryFileField.vue` — ce dernier purement de confort, alimenté par
  la valeur réelle du serveur (servie par `whoami`) plutôt que recopiée en dur.
  **Depuis l'audit d'architecture du 2026-12-29 (SEC-4), les octets sont comptés**, pas seulement
  annoncés : le middleware enveloppe le canal `receive` et, dès que le total reçu dépasse la limite
  de la route, lève `RequestBodyTooLarge` (une `HTTPException` 413 — FastAPI la laisse passer telle
  quelle pendant l'analyse du corps, où une autre exception deviendrait un 400) ; le middleware la
  rattrape sinon et répond 413 lui-même. La lecture s'arrête là, la suite du corps est ignorée. Cela
  vaut pour un corps envoyé par morceaux (`Transfer-Encoding: chunked`, sans `Content-Length`), qui
  passait auparavant sans aucun plafond — lu en mémoire par FastAPI, y compris avant toute
  authentification, sur la route de connexion. L'en-tête, quand il est présent, permet toujours de
  refuser sans rien lire. En défense supplémentaire, `deploy/reverse-proxy/Caddyfile.example` pose
  `request_body { max_size 500MB }` (= `max_restore_upload_mb`), et l'équivalent nginx
  `client_max_body_size`. Tests : `test_upload_limits.py::TestBytesAreCounted` (corps par morceaux
  au-delà de la limite → 413 sur une route JSON, une route qui lit les octets bruts et la vraie route
  de connexion ; en deçà → accepté ; au niveau ASGI, un en-tête menteur et la lecture arrêtée au
  premier morceau en trop).
- **Restauration : contrôle du format avant écriture** (`SQLite format 3` / `PGDMP`). Ce n'est pas
  une protection contre un attaquant (l'appelant est admin de la base) mais contre l'erreur la plus
  banale et la plus coûteuse : se tromper de fichier, ce qui détruisait la base sans autre signal
  qu'une application illisible à la requête suivante.
- **XML durci** : `defusedxml` sur le flux STS-web. Pas de XXE en Python 3, mais l'expansion
  d'entités internes (« billion laughs ») transforme quelques kilo-octets en gigaoctets de mémoire —
  que le plafond de taille ne peut pas voir passer, puisqu'il mesure le fichier.
- **Bombe ZIP sur l'import SIECLE** (audit d'architecture du 2026-12-29, SEC-5 point 1). Un export
  SIECLE peut arriver zippé (`base_school_french/models/zip_xml.py::extract_xml`). Le membre XML
  était décompressé **en entier** (`archive.read`) avant le contrôle de taille : un `.zip` de
  quelques dizaines de kilo-octets contenant un XML de plusieurs gigaoctets, très compressible,
  épuisait la mémoire avant le refus. Désormais `_read_member` refuse d'emblée un membre dont la
  taille **annoncée** (`file_size`) dépasse `server.max_upload_mb`, puis lit le membre **par
  morceaux** (`archive.open`, 256 Kio) en comptant les octets décompressés, et s'arrête dès que le
  compte dépasse la limite : la taille annoncée peut mentir, le comptage est la vraie garde. Une
  taille annoncée trop petite donne un fichier illisible (le `zipfile` de Python tronque à la taille
  annoncée, puis le contrôle CRC échoue). Le nombre de membres reste plafonné (50). Tests :
  `base_school_french/tests/test_zip_xml.py` (bombe fabriquée de 20 Mo dans 20 Ko : refusée sans
  décompression ; taille annoncée falsifiée ; flux sans fin arrêté au premier morceau en trop).
- **En-têtes de sécurité** (`core/security_headers.py`), avec une **portée honnête** : ce module
  ne protège que les réponses d'API. La CSP qui protège l'IHM doit être servie avec `index.html` :
  c'est `core/spa.py` qui la pose, puisque le backend sert l'IHM compilée dans tous les
  déploiements (§23.C) — en développement, Vite n'en pose aucune. Ce qui est posé ici a un sens propre aux réponses
  d'API : `nosniff`, `frame-ancestors 'none'`, `default-src 'none'` — sauf sur `/api/docs`, page
  HTML réelle qui charge ses scripts depuis un CDN et que cette CSP rendrait blanche. **La
  documentation interactive n'est pas masquée** : la proposition initiale de l'audit (la fermer)
  a été écartée — aucune protection réelle, et c'est un outil de travail quotidien du projet.
- **RPC générique** : les méthodes préfixées `_` ne sont plus appelables à distance. Le refus
  précède le contrôle de droits — ce n'est pas une question d'habilitation mais de surface exposée.
- **Mode système hors requête** (`tests/test_system_mode_sessions.py`) : pendant de
  `assert_all_routes_scoped`, côté sessions ouvertes hors HTTP. N'interdit rien — exige que chacune
  soit assumée par écrit, pour que la prochaine soit une décision et non un réflexe.
- **`timetable.db` n'est plus versionnée** : base de démonstration, mais elle porte des empreintes de
  mots de passe et sert de modèle mental à qui déploie. Elle se régénère par
  `backend/.venv/bin/python -m backend.app.demo.init_demo`.

### E. Ce qui reste ouvert, sciemment

- **Compteurs de limitation de débit en mémoire du process** : un redémarrage les remet à zéro (un
  attaquant ne peut pas le provoquer), et chaque worker a les siens : avec N workers (4 au plus avec
  le paquet), chaque plafond est multiplié par N. Décision de l'utilisateur du 2026-12-30 : pas de
  compteur partagé, fenêtre portée à une heure, fail2ban comme protection principale (§17.H).
- ~~**`Content-Length` absent** (corps en `chunked`) : le middleware ne peut rien contrôler sans
  consommer le flux~~ — **résolu** (audit d'architecture, SEC-4) : les octets reçus sont comptés,
  voir §24.D.
- ~~**La CSP de l'IHM** reste à poser au niveau du serveur qui sert `index.html`~~ — **résolu** :
  le backend sert désormais l'IHM compilée dans tous les déploiements et `core/spa.py` y pose la
  CSP (§23.C). Seul le développement (Vite) reste sans CSP.
- **Le parcours OIDC n'est toujours pas vérifié contre un vrai fournisseur** (aucun disponible en
  dev, voir §17.F) : les changements de ce lot qui le touchent — `db_slug` laissé à `None`,
  promotion `pending` réservée aux fédérés, `auto_provision_users` — sont couverts par des tests
  unitaires, pas par un aller-retour réel.

### F. Requêtes sortantes vers une adresse choisie par un utilisateur (SSRF, `core/outbound.py`)

Audit d'architecture du 2026-12-29, SEC-4. Deux usages font envoyer au serveur des requêtes vers une
adresse qu'un utilisateur a choisie : le **fournisseur de l'assistant IA** (`LLM_ENDPOINT`, réglé par
l'administrateur d'UN établissement, §28.P) et les **notifications Web Push** (adresse d'abonnement
fournie par le navigateur de n'importe quel utilisateur connecté, §32.E). Avant : `http://localhost:
5432`, `http://169.254.169.254/…` (métadonnées d'un hébergeur en nuage) ou un service du réseau
interne étaient acceptés, et l'erreur de l'assistant reprenait jusqu'à 300 caractères de la réponse
— de quoi explorer le réseau de l'instance, qui héberge aussi les autres établissements. Deux
barrières, dans cet ordre :

1. **une liste blanche d'hôtes fixée au niveau de l'instance** (`outbound.host_allowed` : nom exact,
   ou `*.domaine` pour ses sous-domaines, jamais le domaine nu ; l'hôte est lu par `httpx.URL`, comme
   le client le contactera, ce qui neutralise `https://hôte-autorisé@127.0.0.1/` et
   `https://hôte-autorisé.site-piege.example/`) — `llm_base.allowed_hosts` (Albert par défaut) et
   `push.allowed_hosts` (Chrome `fcm.googleapis.com`, Firefox `updates.push.services.mozilla.com`,
   Safari `web.push.apple.com`, Edge `*.notify.windows.com`). Vérifiée à l'enregistrement (paramètre
   système, abonnement) **et** à chaque envoi : une adresse enregistrée avant la liste, ou retirée
   de la liste depuis, n'est plus contactée ;
2. **en défense supplémentaire, le refus des adresses non publiques au moment de la connexion** :
   `GuardedTransport` / `AsyncGuardedTransport` remplacent le réseau de `httpcore` par un
   `NetworkBackend` qui résout le nom UNE fois, refuse s'il a **une seule** adresse non publique
   (`is_public_address` : ni boucle locale, ni réseau privé, ni lien local — donc ni métadonnées —,
   ni adresse partagée `100.64/10`, réservée, multidiffusion ; IPv4 encapsulée dans IPv6, 6to4 et
   Teredo comprises), et se connecte **à l'adresse vérifiée** — jamais à une seconde résolution. Un
   nom qui changerait d'adresse entre le contrôle et la connexion (« DNS rebinding ») ne passe pas.
   TLS reste vérifié contre le nom demandé (httpcore passe l'hôte d'origine en SNI).
   `llm_base.allow_private_addresses: true` lève cette seconde barrière pour un fournisseur hébergé
   sur le réseau interne, décision du super-administrateur. Limite : derrière un mandataire sortant
   (`HTTPS_PROXY`), c'est lui qui résout et se connecte ; la liste blanche s'applique toujours.

Refus : `BlockedDestination` (une `httpx.ConnectError`). L'assistant affiche « L'adresse du
fournisseur mène à un réseau interne » ; une erreur du fournisseur ne reprend plus le texte de sa
réponse, qui part au journal (`provider_reason`, clé d'accès retirée). Tests :
`test_push_notifications.py` (adresses internes, métadonnées, sosies et hôte en `user@` refusés ;
services des navigateurs acceptés ; envoi refusé hors liste et vers un nom autorisé résolu en adresse
privée), `llm_base/tests/test_llm_relay.py` (mêmes attaques sur `LLM_ENDPOINT`, adresse enregistrée
hors liste jamais contactée, nom d'Albert résolu en `127.0.0.1` refusé, raison du fournisseur au
journal et non à l'écran), `test_outbound.py` (règles de la liste et des adresses).

### G. HSTS, CSP sans tiers, données personnelles des journaux et de l'assistant

Audit d'architecture du 2026-12-29, SEC-5 points 4 et 8 (mis en place le 2026-12-30).

- **HSTS** (`Strict-Transport-Security: max-age=31536000`, un an). Posé par
  `core/security_headers.py` sur **toutes** les réponses (le middleware enveloppe aussi
  `core/spa.py`), seulement quand `server.public_base_url` est en `https` — même source que le
  drapeau `Secure` des cookies (`instance_session.cookies_secure`). Jamais en développement : HSTS
  sur `localhost` gênerait tous les autres projets servis sur la même machine. Le Caddyfile
  d'exemple le pose aussi, en `defer` (il remplace la valeur reçue du backend au lieu de la
  doubler). Ni `includeSubDomains` ni `preload` : ils engagent tout le domaine, décision de
  l'hébergeur. Test : `test_security_headers.py::test_hsts_only_when_the_instance_is_published_in_https`.
- **CSP de l'IHM sans aucun tiers** (`spa.py::UI_CSP`) : `fonts.googleapis.com` et
  `fonts.gstatic.com` retirés, l'interface ne chargeant plus aucune police chez Google (Inter est
  livrée avec elle). Une autorisation inutilisée aurait servi au prochain ajout sans que personne
  ne le remarque. Test : `test_spa_and_lazy_engines.py::test_ui_csp_allows_no_third_party_origin`.
  Même occasion : la mesure de largeur des colonnes de liste (`utils/measureText.ts`) lit la police
  dans le jeton `--font-sans` au lieu de nommer « Outfit », qui n'était plus chargée (le navigateur
  mesurait avec une police de remplacement).
- **Empreinte de l'identifiant dans les journaux** (`core/log_privacy.py::identifier_fingerprint`) :
  HMAC-SHA256 de l'identifiant normalisé (espaces, casse) avec la clé secrète de l'instance
  (`core/secret_key.py`), 8 caractères hexadécimaux. Remplace l'adresse e-mail dans les échecs de
  connexion locale, les demandes de réinitialisation et les échecs d'envoi du courriel
  (`auth_endpoints.py`, `instance_endpoints.py`). On relie les tentatives sur un même compte ; sans
  la clé, un dictionnaire d'adresses ne sert à rien. Les filtres fail2ban n'en dépendent pas (seule
  l'IP compte) : ils acceptent le nouveau format et l'ancien (`(?:empreinte de l'identifiant|identifiant)`),
  vérifié par `test_fail2ban_filter_contracts.py` (classe `TestNoIdentifierInSecurityLogs` en plus).
  La version de bureau n'écrit plus l'adresse du compte créé au premier lancement. Durée de
  conservation : six mois (`deploy/deb/logrotate`, `rotate 26` ; `superadmin_doc.md` § 10).
- **Minimisation des données envoyées au fournisseur de l'assistant**
  (`frontend/src/modules/llm_base/tools/generic.ts`) : les résultats des outils partent chez le
  fournisseur du modèle. Sans `fields` explicite, `search_records` ET `get_record` (qui renvoyait
  jusqu'ici **tous** les champs) omettent les données personnelles (`isPersonalField` : état civil,
  coordonnées, photo, compte, responsables, projets d'accompagnement, sortie, scolarité
  antérieure) et le disent au modèle (`omitted_personal_fields`), qui peut les demander champ par
  champ. La minimisation ne repose plus sur la seule consigne du prompt (`llm_base/prompt.py`).
  Les utilisateurs en sont informés dans le panneau (avant la première question, et dans la
  dernière ligne) et dans le guide du chef d'établissement (§ 13). Le registre RGPD (journaux,
  assistant et son sous-traitant) est rédigé dans `superadmin_doc.md` § 4.
