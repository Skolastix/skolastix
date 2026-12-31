# Suivi de la mise en œuvre de l'audit d'architecture

Document de suivi du chantier ouvert par [audit_architecture.md](audit_architecture.md) (audit du
2026-12-29). Les recommandations y sont mises en œuvre une par une, dans l'ordre du tableau de
correspondance de la section 10 de l'audit (vague 0, vague 0 bis, puis vagues 1, 2 et 3).

**Méthode.** Pour chaque recommandation :

1. relire le constat et la recommandation dans l'audit, puis le code concerné ;
2. implémenter, en suivant les principes d'`AGENTS.md` (code typé, mécanismes génériques, tests,
   documentation dans `architecture.md` ou `spec.md` selon le cas) ;
3. lancer les tests concernés : `pytest` du back si le back a changé, toute la suite `vitest` du
   front si le front a changé, et `npm run typecheck` ;
4. noter ici ce qui a été fait, les fichiers touchés, les tests, et tout écart avec l'audit.

Rien n'est commité pendant le chantier : les changements restent dans l'arbre de travail, pour être
relus avant d'être commités.

**État de référence avant le chantier** (2026-12-29) : voir « Tests de référence » ci-dessous.

## Tests de référence

Avant toute modification, sur le commit `d3984d3` :

- back : `pytest` — 2 071 réussis, 2 ignorés, en 8 min 51 ;
- front : `vitest run` — 630 réussis, 112 fichiers.

## Journal

### 1. BACK-1 — score calculé dans le Worker WASM (vague 0) — fait

- **Fait.** Score détaillé dans le cœur Rust commun (`score.rs`, `score_detail`), utilisé à la fois
  par la liaison Python (`score_course_placement`) et par une nouvelle fonction WASM
  `course_placement_score(json, overrides_json)`. Message `score` dans le Worker de la heatmap,
  `getScore()` dans `useLocalHeatmap.ts`, choix de la source dans `fetchScore` (Worker en mode
  client, serveur sinon, repli sur le serveur si le calcul local échoue). Résumé rédigé côté front
  (`scoreDetail.ts`), traduisible, dans les deux modes.
- **Écart de parité trouvé et corrigé :** une place surchargée devient aussi la place d'origine
  (sinon −1 soft « Minimize timetable disruption » en local, et rien au serveur). La heatmap locale
  en profite aussi.
- **Tenue du cache local** vérifiée geste par geste ; ajouts : vidage au changement de durée, au
  vidage de la grille, à une modification depuis la fiche T, à la création ou duplication d'un
  cours, à tout rechargement de la grille ; `resource:mutated` émis par `PreferenceGrid.vue`.
- **Tests :** 17 tests front nouveaux, test de parité `test_wasm_score_parity.py` (binaire WASM
  réel sous Node, comparé au score serveur avant et après un déplacement). Vitest : 647 réussis ;
  typecheck OK ; pytest complet : 2 072 réussis, 2 ignorés. Vérifié dans le navigateur : plus aucun
  `/api/timetable/score` à l'ouverture du visualiseur.
- **Documentation :** `architecture.md` § 26.I et § 13.B.
- **Limite constatée, non traitée :** `GET .../problem` ne s'exécute pas en mode système,
  contrairement à `/score` ; pour un utilisateur à droits restreints, le problème local (donc la
  heatmap et le score locaux) peut être partiel. À trancher : lire le problème en mode système,
  comme le score serveur.
- **Non lancé :** `cargo test` (la fonction partagée est couverte par pytest et par la parité).

### 2. SEC-1 et SEC-2 — console d'instance (vague 0) — fait

- **SEC-1 :** une seule règle, `identity_valid_in(session, slug)` (`instance_session.py`) : identité
  locale valable seulement dans sa base, identité fédérée partout, mot de passe maître nulle part.
  Appelée avant d'ouvrir la base par `current_db_user`, `is_db_admin` et `identity_exists_in` ;
  `administrable_databases`, `databases_for_identity` et `require_admin_of` en héritent.
- **SEC-2 :** `engine_for` valide le nom (motif `\A…\Z`, au lieu de `^…$` qui laissait passer un
  saut de ligne) et son existence avant de créer un moteur (`UnknownDatabaseError` → 404) ; cache
  des bases constatées ; `known_slugs` filtré (et `_` de `LIKE` refiltré sous PostgreSQL) ;
  `require_admin_of` répond 403 aux non-super-admins sur une base inconnue (pas de sondage des noms)
  et 404 au super-admin ; liste des bases tolérante à une base illisible ; URL PostgreSQL par
  `URL.create`. Chemins légitimes conservés (création, duplication, restauration, suppression ;
  base par défaut `timetable` créée au premier lancement).
- **Tests :** `test_instance_console_isolation.py` (35 tests, deux vraies bases), test symétrique
  dans `test_instance_admin.py` ; contre-épreuve faite (6 tests sur 7 échouent sans la garde).
  pytest complet : 2 108 réussis, 2 ignorés.
- **Documentation :** `architecture.md` §§ 3.C, 16.A, 16.B, 17.F, 19 (dont le nouveau § 19.E),
  24.
- **Restent à décider :** supprimer à la main les bases fantômes créées avant le correctif ;
  limite de longueur des noms de base (63 octets sous PostgreSQL) ; pas de cache négatif pour un
  nom inconnu (une découverte complète par requête).


### 3. SEC-4 (premier point), FRONT-6 point 1, SEP-5 temps 1 (« noms dans les lignes ») — vague 0 — fait

- **Serveur :** chaque ligne de l'API générique porte `relation_names` — `[id, nom]` pour une
  valeur simple, la liste des paires pour une valeur multiple, comme Odoo. **Forme choisie :** les
  champs gardent leur valeur (`teacher_id: 5`, `teacher_ids: [1, 2]`) et la paire va dans une clé
  voisine, pour ne rien casser du front (grille, domaines, charges utiles lisent des nombres) ;
  déclarée `hidden` dans le seul schéma de lecture. Champs nommés : ceux que le schéma publie avec
  une `resource` (clé étrangère, champ lié ou calculé, vrai many2many, champs d'audit), pas une
  relation possédée. Noms lus en mode système, en lot, pour les seuls identifiants des lignes
  renvoyées (`core/api/relation_names.py`, `generic.py::serialize_records`), utilisés aussi par la
  lecture, la création, la modification, la duplication, les résultats de RPC et les cours renvoyés
  par la grille (`timetable_routes.py`). Pour un utilisateur restreint, les identifiants d'un
  many2many sont relus en mode système (sans quoi le professeur illisible disparaissait de la
  relation, point d'attention de l'audit).
- **Pas de N+1 :** une requête par modèle cible et par page. Le nom d'une cible qui lit des
  relations (« 6e A - Allemand ») les charge en lot grâce à une déclaration nouvelle,
  `_display_name_depends` (le `@api.depends` d'Odoo), posée sur 12 modèles ; sans elle, 55 requêtes
  pour 500 cours, 77 pour 500 élèves ; avec, 12 et 8 (15 à 25 ms et 10 ms sur la base de démo).
- **Supprimés :** la route `/{ressource}/{id}/display_name`, `make_display_name_endpoint`,
  `access_control.get_display_name_unchecked`, `services/displayNames.ts` (vérifié par `git grep`).
- **Front :** `utils/relationNames.ts` ; `widgets/registry.ts` passe les noms de la fiche ou de la
  ligne aux widgets de relation (`relation.labels`, lus par `useRelationAutocomplete.labelOf` dans
  `SearchableSelect`, `SearchableMultiSelect`, donc many2one, étiquettes et avatars) ;
  `Many2ManyOrderedList` ; regroupement de `GenericList` (`rowRelationLabels`) et texte d'une
  cellule (`getDisplayValue`) ; formulaire de modification groupée. Repli « Élément n° 12 ».
  « Rechercher plus… » : `GenericListModal` émet aussi les lignes choisies, dont le nom sert de
  libellé.
- **Tests :** `backend/tests/test_relation_names.py` (17 : contrat, compte sans groupe, professeur
  illisible nommé, seuls les identifiants des lignes lisibles nommés, coût constant pour 2 ou 32
  lignes et pour 2 ou 22 cibles, déclarations valides) ; contre-épreuves faites (sans la relecture
  système des many2many : 4 échecs ; sans `_display_name_depends` : 24 requêtes au lieu de 4).
  `TestDisplayNameUnchecked` retiré de `test_access_control.py` ; `TestListSerializationCost` passe
  par `serialize_records`. Front : `utils/relationNames.test.ts`, `GenericList.groupLabels.test.ts`,
  `SearchableSelect.relation.test.ts`, `SearchableMultiSelect.relation.test.ts`,
  `widgets/registry.test.ts`, `GenericListModal.selection.test.ts`. Vitest : 657 réussis ;
  typecheck OK ; pytest complet : 2 123 réussis, 2 ignorés. Vérifié dans le navigateur (instance de
  démonstration, compte partagé) : écran Aménagements regroupé par élève, noms affichés, champ
  « Cours » hors liste nommé, aucune requête `display_name`, route en 404.
- **Documentation :** `architecture.md` § 18.D réécrit, §§ 18.M, 15.Z, 15.AN et 31.E.
- **Limite connue, inchangée :** à l'écriture, un many2many ne rattache que des cibles lisibles ; un
  lien vers une cible illisible n'est ni ajouté ni retiré par le formulaire. Poids : les noms
  ajoutent environ 8 % à la réponse de la liste des cours (166 ko pour 500 lignes, avant
  compression).

### 4. SEC-3 et SEC-4 (SSRF, redirection, débit, corps de requête) — vague 0 — fait

- **SEC-3, restauration :** `db_admin_ops.restore_database` restaure **à côté** de la cible (fichier
  `.<base>.restore.<hasard>.tmp`, base `<base>.restore.<hasard>`, noms hors `SLUG_PATTERN`), contrôle,
  puis échange (`os.replace` ; double `ALTER DATABASE … RENAME`) ; tout échec laisse la cible intacte.
  PostgreSQL : rôle `skolastix_db_<base>` (`NOLOGIN`, sans `CREATEDB`/`CREATEROLE`/super-utilisateur,
  propriétaire de la base, rôle applicatif membre), créé avec la base (création, duplication) et, pour
  une base existante, à sa première restauration ; supprimé avec la base ; `pg_restore
  --role=… --no-owner --no-privileges --exit-on-error`, base temporaire depuis `template0`. Contrôle du
  schéma (`core/restore_check.py`) : code toujours refusé (déclencheurs, vues, règles, fonctions,
  extensions, schémas, politiques, domaines, index sur expression ou partiels, colonnes générées,
  tables virtuelles, valeurs par défaut et `CHECK` inconnues en PostgreSQL) ; tables, colonnes et
  index inconnus (modèles chargés + base remplacée) refusés pour une sauvegarde de la même génération,
  tolérés et journalisés pour une sauvegarde d'une autre génération (`ir_modules`) ; sauvegarde plus
  récente que les modules refusée avant écriture. SQLite : `PRAGMA integrity_check`, fichier inspecté
  en `query_only`, `PRAGMA trusted_schema = OFF` sur toute connexion du processus
  (`models/base.py`). Annulation d'une mise à niveau ou d'une purge : `trusted=True` (pas de contrôle
  du schéma, rôle dédié facultatif).
- **SEC-4, SSRF :** `core/outbound.py` — liste blanche (`host_allowed`, nom exact ou `*.domaine`) et
  transport `httpx` gardé (`GuardedTransport`, `AsyncGuardedTransport`) : résolution unique, refus si
  une adresse n'est pas publique, connexion à l'adresse vérifiée (pas de « DNS rebinding »).
  Assistant : `llm_base.allowed_hosts` (Albert par défaut) et `allow_private_addresses` (faux),
  `llm_base/config.py` ; vérifiés au réglage de `LLM_ENDPOINT` et à chaque appel ; la raison du
  fournisseur part au journal, plus dans le message. Web Push : `push.allowed_hosts` (Chrome, Firefox,
  Safari, Edge), vérifié à l'abonnement et à l'envoi, envoi par le transport gardé.
- **SEC-4, redirection :** `auth_endpoints.safe_next()` et `utils/safeNext.ts::safeNext()` (même
  règle : `/` en tête, ni `//` ni `/\`, aucun caractère de contrôle) ; `next` gardé dans la session
  pendant l'aller-retour OIDC, adresse de retour fixe. Front : appliquée à toutes les pages qui
  lisent `?next=` (`Login`, `MasterLogin`, `PasswordChange` — où `next` finissait dans un lien —,
  `SelectDatabase`).
- **SEC-4, débit :** trois compteurs d'échecs pour la connexion locale (`ip|base|identifiant`, IP
  seule `auth.rate_limit_attempts_per_ip` = 50, `base|identifiant` `auth.rate_limit_attempts_per_account`
  = 20) ; Argon2 factice (`models/user.py::_DUMMY_PASSWORD_HASH`) pour un identifiant inconnu ou un
  compte sans mot de passe ; `core/rate_limit.py` borné (compteur vide retiré, balayage des expirés,
  `MAX_KEYS` = 100 000, plus de `defaultdict` qui créait une entrée à chaque contrôle, verrou).
- **SEC-4, corps :** `ContentLengthLimitMiddleware` compte les octets reçus en enveloppant `receive`
  (`RequestBodyTooLarge`, 413), en plus du refus immédiat sur `Content-Length` ;
  `request_body { max_size 500MB }` dans `Caddyfile.example` (validé par `caddy validate`, Caddy
  2.6.2) et `client_max_body_size` dans l'équivalent nginx.
- **Tests :** `test_restore_safety.py` (23, dont 9 sur un vrai PostgreSQL local : attaques refusées
  par `pg_restore` — `dblink`, déclencheur d'événement — ou par le contrôle — fonction et déclencheur,
  `DEFAULT pg_read_file(...)`, table inconnue —, cible intacte, aucune base temporaire restante) ;
  `test_outbound.py` (31) ; `test_auth_redirect.py` (aller-retour OIDC simulé) ; ajouts à
  `test_push_notifications.py`, `test_llm_relay.py` (le test « raison affichée » devient « raison au
  journal »), `test_local_login_security.py::TestRateLimitCounters`,
  `test_upload_limits.py::TestBytesAreCounted` ; front `utils/safeNext.test.ts`. Contre-épreuve du
  comptage des octets faite (3 échecs avec l'ancien middleware). `test_modules_upgrade.py` supprime
  aussi le rôle dédié de ses bases PostgreSQL. Vitest : 675 réussis (117 fichiers) ; typecheck OK ;
  pytest complet : 2 236 réussis, 2 ignorés, en 9 min 43.
- **Documentation :** `architecture.md` §§ 17.E (redirection), 17.H (débit), 19.C et nouveau 19.F
  (restauration), 24.D et 24.E (corps), nouveau 24.F (SSRF), 28.P (assistant), 32.E (notifications) ;
  `superadmin_doc.md` §§ 3 (PostgreSQL : `CREATEDB` et `CREATEROLE`), 4 (débit, taille, liste de
  contrôle), 7 (restauration), 11 (`llm_base.allowed_hosts`), 13 (`push.allowed_hosts`) ;
  `instance.example.yaml` (sections `llm_base:`, `push.allowed_hosts`, nouveaux compteurs `auth:`).
- **Restes et points à trancher :**
  - **mise à jour d'une instance** : une base dont l'assistant ne pointe pas vers Albert cesse de
    fonctionner tant que son hôte n'est pas ajouté à `llm_base.allowed_hosts` ; sous PostgreSQL, le
    rôle applicatif doit recevoir `CREATEROLE`, sinon la restauration est refusée (création et
    duplication continuent, sans rôle dédié) ;
  - les objets d'une base créée par l'application (schéma joué par `init_prod_data`, colonnes
    ajoutées par une mise à niveau) restent au rôle applicatif ; seuls ceux d'une restauration
    appartiennent au rôle dédié. Sans effet sur la protection (la restauration se fait dans une base
    neuve, sous ce rôle) ; prendre le rôle dédié à chaque connexion (`SET ROLE`) serait une défense
    de plus, non faite ;
  - derrière un mandataire sortant (`HTTPS_PROXY`), seule la liste blanche s'applique (le mandataire
    résout et se connecte lui-même) ;
  - le compteur par compte permet de bloquer un compte 15 minutes en échouant 20 fois depuis
    plusieurs adresses (revers assumé par l'audit) ;
  - une base temporaire PostgreSQL (`<base>.restore.…`, `<base>.old.…`) laissée par un arrêt brutal
    est invisible dans la console et reste à supprimer à la main ;
  - non vérifié dans le navigateur (changements couverts par les tests ; la page de changement de
    mot de passe n'affiche son lien qu'après un changement réussi).

### 5. SEC-5 (bombe ZIP, `email_verified`, clé de démonstration), BACK-8 point 2, MOD-4 point 5 — vague 0 — fait

- **SEC-5, bombe ZIP :** `base_school_french/models/zip_xml.py::_read_member` refuse d'emblée un
  membre dont la taille annoncée (`file_size`) dépasse `server.max_upload_mb`, puis lit le membre
  par morceaux (`archive.open`, 256 Kio) en comptant les octets décompressés, et s'arrête dès que le
  compte dépasse la limite (même message que `assert_within_limit`). Taille annoncée trop petite :
  le `zipfile` de Python tronque, le CRC échoue, le fichier est « illisible » (plus d'exception
  `BadZipFile` non traduite).
- **SEC-5, `email_verified` :** `InstanceSession.email_verified` (cookie, reporté à chaque
  réémission ; faux pour un cookie antérieur) ; `oidc_callback` le calcule : revendication
  `email_verified` vraie (booléen ou chaîne `"true"`, `oidc.py::claim_is_true`, ou le claim que
  `claim_mapping` associe à `email_verified`), ou fournisseur `trust_email: true`
  (`IdentityProviderConfig`, faux par défaut, `oidc.py::provider_trusts_email`) ; sans adresse,
  jamais garanti. `database.py::current_db_user` ne promeut un compte `pending` que si l'adresse
  est garantie, comparaison normalisée (`models/user.py::normalize_email`, `lower(trim(...))` côté
  SQL) ; `create_database` écrit la ligne `pending` normalisée.
- **SEC-5, clé de démonstration :** `core/secret_key.py::instance_secret_key()`, seule source de la
  clé (lue par `instance_session.py`, dont le signataire devient paresseux, et la
  `SessionMiddleware` de `main.py`). `secret_key` absente, vide ou égale à l'ancienne valeur de
  démonstration → clé tirée au hasard au premier démarrage dans `run/secret_key` (0600, création
  atomique par `os.link`, droits resserrés si élargis, fichier vide remplacé), réutilisée ensuite.
  `secret_key` devient `Optional[str] = None` (`DEMO_SECRET_KEY` ne sert plus qu'à reconnaître
  l'ancienne valeur). `startup_checks.py` : plus de refus sur la valeur de démonstration (elle ne
  signe plus rien) ; la clé est calculée au démarrage (répertoire non inscriptible →
  `ConfigurationError`), avertissement si l'ancienne valeur est encore écrite, rappel « même clé sur
  chaque machine » hors poste local. `install.sh` tire la clé en créant `instance.yaml` (fichier en
  0600, vérifié par `grep`). `start_services.sh` écoute sur `127.0.0.1` (backend ET Vite), sur le
  réseau seulement avec `start --network` / `restart --network` ou `SKOLASTIX_LISTEN_HOST=0.0.0.0` ;
  le proxy de Vite vise `127.0.0.1` (`frontend/vite.config.ts`).
- **BACK-8 point 2 :** `create_database` passe en `def` (le courriel, asynchrone, part depuis son
  fil par `asyncio.run`, `password_reset_email_sent` inchangé) ; `password_reset_request` passe en
  `def` et envoie le courriel **après** la réponse (`BackgroundTasks`,
  `_send_reset_email_after_response`, qui journalise l'échec) ; `generate_report` lisait les modules
  inactifs sur la boucle : passé par `run_in_threadpool`. Test d'architecture
  `tests/test_async_routes.py`, sans liste d'exceptions : dans une route `async def`, la session de
  `Depends(get_db)` ne sert que d'argument à `run_in_threadpool(...)` (`db.get_bind()` toléré), et
  aucune session n'est ouverte à la main (`sessionmaker_for`, `Session(...)`) hors de lui ; le test
  vérifie qu'il voit les routes des rapports et de l'assistant, et qu'il attrape deux routes
  fautives fabriquées.
- **MOD-4 point 5 :** l'adaptateur Timefold journalise (`logger.exception`) et lève
  `HeatmapUnavailableError` (`engine_protocol.py`, `HTTP_EXCEPTIONS = [(…, 500)]` du module
  `timetable_solver`) : 500 au format habituel (`detail` générique, traduit). Le front l'affichait
  auparavant comme une aide au placement (réponse 200 `{error, traceback}`) ; il rend maintenant
  `null` (« aide indisponible »). Java et `java_heatmap_hook/` non touchés (le commentaire de
  `heatmap_proxy.py` qui parle de `{"error", "traceback"}` est donc resté tel quel).
- **Tests :** nouveaux `base_school_french/tests/test_zip_xml.py` (7), `tests/test_oidc_email_verified.py`
  (19), `tests/test_secret_key.py` (11, dont un second processus qui relit la clé),
  `tests/test_async_routes.py` (4) ; ajouts à `test_instance_admin.py::TestPendingPairingPromotion`
  (`email_verified` faux ou absent, normalisation), `test_password_reset.py` (courriel après la
  réponse, réponse qui n'attend pas un serveur lent, route `def`), `test_startup_checks.py`
  (réécrit : valeur de démonstration ignorée partout, répertoire non inscriptible),
  `test_solver.py` (erreur journalisée, message sans pile ; 500 au format `detail`) ;
  `test_fail2ban_filter_contracts.py` adapté à la route `def`. Contre-épreuves : ancien code de
  `zip_xml` → 3 échecs ; `inactive_modules(db)` remis sur la boucle → le test d'architecture le
  nomme. pytest complet : 2 285 réussis, 2 ignorés, en 9 min 52 ; vitest : 675 réussis
  (117 fichiers) ; typecheck OK.
- **Documentation :** `architecture.md` §§ 9.J (`run/secret_key`), 17.E (adresse garantie,
  `trust_email`), 17.G (courriel après la réponse), 18.J (`HeatmapUnavailableError`, jamais de pile
  d'appels), 18.K (routes `async` et session SQL), 24.B (pré-appariement complété, clé de
  démonstration supprimée), 24.D (bombe ZIP), 23.C (HTTPS : écoute locale), 27.B (écoute locale de
  `start_services.sh`), 27.J (table des fichiers du paquet) ; `superadmin_doc.md` §§ 2.5, 2.6
  (`--network`), 3, 4 (clé générée, renouvellement, plusieurs machines, liste de contrôle), 5
  (`email_verified`, `trust_email`), 7 (admin désigné) ; `instance.example.yaml` (`secret_key`,
  `trust_email`) ; nouveau texte traduit dans `timetable_solver/i18n/en.po`.
- **Restes et points d'attention :**
  - **poste de développement :** au rechargement du serveur, `run/secret_key` a été généré (le
    `instance.yaml` du dépôt n'a pas de `secret_key`) : les sessions ouvertes sont à rouvrir. Au
    prochain `./start_services.sh restart`, l'application n'écoute plus que sur `127.0.0.1` :
    `restart --network` pour la joindre depuis la machine hôte ou une tablette ;
  - **mise à jour d'une instance OIDC :** un administrateur désigné « en attente » n'est plus
    rattaché si son fournisseur n'envoie pas `email_verified: true` ; ajouter `trust_email: true`
    au fournisseur s'il fait autorité (à vérifier pour EduConnect, jamais testé contre un vrai
    fournisseur) ;
  - **plusieurs machines** sans `secret_key` commune auraient chacune leur clé générée : documenté,
    pas détecté ;
  - `password_reset_request` écrit encore le jeton dans la requête quand le compte existe (quelques
    millisecondes d'écart, contre quelques centaines avant) ; le faire en tâche de fond demanderait
    une session à part ;
  - `lower()` de SQLite ne met en minuscules que l'ASCII : une adresse à majuscules accentuées
    n'est pas normalisée côté SQL (l'écriture de la ligne `pending`, elle, l'est en Python) ;
  - non vérifié dans le navigateur (couvert par les tests ; l'aide au placement Timefold n'est
    joignable qu'avec Timefold comme moteur serveur).

### 6. SEP-1, première partie (points 1 à 4, 6 hors reprise, 8 et 9), avec le bandeau de nouvelle version de SEP-3 — vague 0 — fait

- **Verrou du calcul navigateur (points 1, 3, 4) :** même ligne `exclusive_mode_state`, même `UPDATE`
  conditionnel que `claim_job`, plus un bail (`core/exclusive_mode.py` : `claim_lease`, `renew_lease`,
  `settle_lease`, `release_lease`, `mark_lease_stale`, `reclaim_stale_lease`, `lease_status` ;
  colonnes `lease_id`, `lease_expires_at`, `lease_renewed_at`, `last_lease_id`, `last_lease_outcome`,
  `last_lease_taken_by`, `last_lease_taken_at`, `job_stop_requested_by`, toutes facultatives et
  ajoutées aux bases existantes par la détection des ajouts du socle — vérifié sur une copie de la
  base de démonstration). `job_kind` préfixé `client:`. Routes : `POST /api/solver/{kind}/claim` (423
  `SOLVE_IN_PROGRESS`), `GET …/problem?lease=` (422 `SOLVE_LEASE_REQUIRED` sans bail, sauf
  `preview=true` pour l'aide au placement et le score locaux), `POST /api/solver/lease/renew`,
  `POST /api/solver/lease/release`, `POST …/result` (bail, version du moteur, `keep_lease`,
  `cancelled`, `step` ; écriture et levée du verrou dans le même commit, `rollback` si le bail n'y est
  plus ; « déjà enregistré » pour le résultat final et pour une étape intermédiaire déjà enregistrée).
  Expiration paresseuse : 3 min, renouvellement 60 s par le Worker entre deux paquets et au retour du
  réseau ; reprise par un autre calcul (`claim_lease`, `request_job`, tentée seulement si la base est
  occupée : le test « une seule écriture de plus » reste vrai) ou par une écriture confirmée (garde-fou
  `before_flush` : 409 `SOLVE_LEASE_STALE`, confirmation dans `apiFetch` pour toute l'application,
  rejeu avec `X-Skolastix-Take-Over-Solve`, reprise dans la transaction de l'écriture). `/status` ne
  reprend rien. `recover_job` ignore un bail.
- **Version du moteur (point 2) :** `RULES_VERSION` calculée à la compilation (`klepsydrix_solver_core/build.rs`,
  empreinte FNV-1a des sources du cœur, du fork `vendor/` et du `Cargo.lock`, fins de ligne
  normalisées), exposée par `klepsydrix_solver_py.rules_version()` et la fonction WASM
  `rules_version()` ; vérifiée à la prise du verrou et au résultat (409 `SOLVER_ENGINE_OUTDATED`).
  Module Python et WASM recompilés (release). **Bandeau de nouvelle version (SEP-3 point 3)** :
  `dist/build-id.txt` écrit par `vite build`, en-tête `X-Skolastix-Build` (`core/build_id.py`),
  comparaison dans `apiFetch` (`services/appVersion.ts`), `NewVersionBanner.vue` ; le calcul navigateur
  attend le rechargement.
- **Fermeture et échec (point 6, sans la reprise) :** `release` sur échec ; `pagehide` →
  `sendBeacon` vers `POST /api/exclusive-mode/lease/stale` (route du socle, montée hors des
  dépendances applicatives, base dans le corps, session d'instance et bail exigés) ; réseau coupé à
  l'envoi : le résultat est renvoyé au retour du réseau (message dans la fenêtre de calcul).
- **Voile chez l'auteur, bandeau ailleurs (point 8) :** `/status` ajoute `mode`, `is_mine`,
  `requested_by_name`, `requested_at`, `lease_stale`, `silent_seconds`, `can_stop` ; `solver.ts` n'ouvre
  le voile que pour l'auteur (calcul serveur : tous ses onglets ; navigateur : l'onglet qui calcule),
  sinon `SolverRunningBanner.vue` (nouvelle entrée `banners` du registre des modules), sondé toutes
  les 45 s ; `/stop` réservé à l'auteur et au groupe « Admin » (403 `SOLVE_STOP_FORBIDDEN`, toujours
  pour un calcul navigateur), arrêt noté et nommé dans la notification de fin ; bouton « Arrêter le
  calcul de … » avec confirmation pour l'administrateur. Bilan `interrupted` (« Calcul interrompu »).
  Les codes suivent le format actuel (`detail: {code, message}`) ; `error_handlers.py` donne cette
  forme à toute exception qui déclare un `code`.
- **Tests :** `timetable_solver/tests/test_client_solve_lease.py` (26), `test_wasm_score_parity.py`
  (+1 : même version des règles pour les deux binaires), `tests/test_build_id.py` (4), aller-retours
  de `test_api.py` mis à jour ; front : `useClientSolve.lease.test.ts` (7), `solver.author.test.ts` (5),
  `SolverRunningBanner.test.ts` (6), `services/api.solveLease.test.ts` (5), `solver.selection.test.ts`
  (+1). Vitest : 699 réussis (121 fichiers) ; typecheck OK ; pytest complet : 2 315 réussis,
  2 ignorés, 1 échec (`test_system_mode_sessions` : justification « mode système » manquante sur la
  session de la route `sendBeacon`), corrigé puis relancé seul : réussi. Vérifié dans le navigateur
  (copie de la base de démonstration, deux comptes) : placement réel dans le navigateur avec prise du
  verrou, renouvellement observé en base, écriture d'une autre utilisatrice refusée (423), `/stop`
  refusé (403), « Arrêter » qui enregistre et rend le verrou (issue `stopped`) ; bandeau « Calcul en
  cours, lancé par … », puis « ne donne plus de nouvelles depuis 4 min » ; boîte « Calcul sans
  nouvelles » puis écriture qui reprend le bail (`interrupted`, repris par l'utilisatrice) ; bandeau
  disparu au sondage suivant ; bandeau de nouvelle version avec une interface compilée d'une autre
  version.
- **Documentation :** `architecture.md` nouveau § 9.K, §§ 9.J, 15.T, 26.C, 26.H (le paragraphe « ne
  prend aucun verrou » réécrit), 26.N, 28 (entrée `banners`), 32.D (nouvelle version), 32.E ;
  `spec.md` (mode client, « Les autres pendant un calcul », arrêt réservé, bilan, notification) ;
  `user_doc/chef_etablissement_doc.md` (§ 8, lecture seule, bandeau, arrêt), `superadmin_doc.md`
  (§ 3, les deux binaires du moteur ensemble) ; traductions anglaises (front et back).
- **Restes et points d'attention :**
  - **partie B, non faite** (point 7 et fin du point 6) : reprise après fermeture (IndexedDB, Web
    Locks, `POST …/resume`), confirmation `beforeunload` ; le terrain est prêt (`step`, `job_params`,
    `last_lease_*`) — faite depuis, voir l'entrée 7 ;
  - le module Python et le WASM doivent être recompilés ensemble à chaque changement du cœur Rust
    (sinon tout calcul navigateur est refusé) — `install.sh` le fait ; en développement, penser à
    `build_solverforge.sh` puis `--wasm` ;
  - la lecture du problème sans bail (`preview=true`) reste ouverte à qui a le droit de lire les
    cours : elle n'enregistre rien, mais elle n'est pas « exigée sous bail » au sens strict ;
  - un « Arrêter » cliqué pendant la prise du verrou, avant que le Worker démarre, est ignoré (comme
    avant) ;
  - constaté en vérifiant, sans rapport avec ce chantier : `GET /api/generic/teachers` et `divisions`
    répondent 500 pour un compte du groupe « Gestionnaire » (`prefetch_for_serialization`,
    `selectinload` sur une `property`, cf. BACK-5) ; `test_instance_restore.py` laisse un fichier vide
    `college-a.db` à la racine du dépôt.

### 7. SEP-1, seconde partie (point 7 et fin du point 6 : reprise après fermeture, confirmation à la fermeture), avec FRONT-6 point 5 — vague 0 — fait

- **Confirmation avant de fermer la page (fin du point 6) :** le calcul s'inscrit dans
  `useUnsavedChanges.ts` comme une source **« page seule »** (`pageOnly`, nouveau) : `isDirty` vrai tant
  qu'un calcul tourne dans l'onglet ; elle compte pour `beforeunload` (`hasUnsavedChangesOnPage`), pas
  pour `confirmLeave()` — changer d'écran n'arrête pas le calcul et ne doit rien demander.
- **Sauvegarde (point 7) :** boucle des paquets sortie du Worker dans `solveLoop.ts` (testable sans
  moteur), qui accepte un `Schedule` déjà converti et les compteurs (temps écoulé, meilleur score,
  temps sans amélioration) et ne consomme que le budget restant. Le Worker écrit la sauvegarde dans
  IndexedDB (`solveCheckpoint.ts` : base `skolastix-solver`, magasin `checkpoints`, clé = base ; bail,
  utilisateur, version du moteur, lancement `SolveLaunch`, étape, domaine et gel souple de la passe,
  `id_by_index`, `Schedule`, règles d'arrêt, compteurs) seulement quand le meilleur score progresse et
  au plus toutes les 30 s ; la page l'efface après chaque résultat enregistré, sur un refus, un échec ou
  un abandon. Stockage derrière l'interface `CheckpointStore` (IndexedDB dans l'application, mémoire
  dans les tests : `fake-indexeddb` n'est pas installé, et happy-dom n'a pas d'IndexedDB).
- **Web Locks :** verrou `skolastix-solve:<base>` tenu par l'onglet qui calcule (du `claim` à la fin) ;
  à l'ouverture, `probeResume` le tente avec `ifAvailable` — tenu : calcul vivant ailleurs, rien à
  proposer (le bandeau « Votre calcul tourne dans un autre onglet » existe déjà) ; libre : il est gardé
  pendant toute la proposition (un second onglet ne propose pas la même reprise).
- **Serveur :** `exclusive_mode.resume_lease` (`UPDATE` conditionnel sur l'ancien bail, nouvel
  identifiant, échéance repoussée, jeton inchangé) et `POST /api/solver/lease/resume`
  `{lease_id, engine_version}` : `resumed` (+ `kind`, `params`), `already_saved`, 409 `SOLVE_LEASE_LOST`
  (avec `taken_by_name`, `taken_at`), 403 `SOLVE_RESUME_FORBIDDEN` (calcul d'un autre compte), autre
  moteur → verrou rendu (`interrupted`) puis 409 `SOLVER_ENGINE_OUTDATED`. `release` accepte aussi
  l'issue `interrupted` (« Abandonner »). Pas de changement de schéma.
- **Interface :** `solver.ts::offerResume` (branchement `start`, avant le premier sondage de `/status`,
  qui reste muet pendant la proposition), bandeau `SolverResumeBanner.vue` (entrée `banners` du
  module) : « Votre calcul a été interrompu à 6 min 40 s (onglet fermé). Personne n'a modifié la grille
  depuis. [Reprendre le calcul] [Abandonner] » ; reprise impossible : « Claire Martin a modifié la
  grille à 20:34 : le calcul ne peut pas reprendre » [Relancer] [Fermer], ou nouvelle version
  [Fermer]. « Reprendre » (`useClientSolve.resume`) renouvelle d'abord le bail, relance le Worker depuis
  la sauvegarde (message `resume` + `limits`, sans `GET …/problem`), avec le voile, puis enchaîne la
  suite (passe souple, phase « salles ») sous le même bail. Une sauvegarde d'un autre compte n'est
  jamais proposée (`whoami`) ; serveur injoignable : rien n'est proposé, la sauvegarde est gardée.
- **FRONT-6 point 5 :** `wasmModule.ts` compile le moteur une fois par page
  (`WebAssembly.compileStreaming`, repli sur `WebAssembly.compile`) et `createEngineWorker` transmet le
  `WebAssembly.Module` en premier message (`init`) aux Workers de calcul et de la heatmap, qui
  appellent `init({ module_or_path: module })` ; repli sur une compilation propre au Worker si la
  page n'a pas pu compiler. Chaque Worker de calcul reste créé pour une passe et terminé ensuite.
- **Tests :** back : `test_client_solve_lease.py` +9 (reprise acceptée sans écriture, nouveau bail et
  ancien inutilisable, puis résultat enregistré ; refusée après une écriture confirmée ou un autre
  calcul, avec qui et quand ; une seule de deux reprises simultanées — deux fils, barrière — ;
  `resume_lease` compare-and-set ; « déjà enregistré » ; calcul d'un autre ; moteur périmé ; abandon
  `interrupted`), 35 au total. Front : `solveLoop.test.ts` (9 : la boucle reprise consomme le budget
  restant, garde ses compteurs…), `solveCheckpoint.test.ts` (5 : rythme des sauvegardes, échec
  d'écriture, effacement conditionnel, Web Locks simulés), `useClientSolve.resume.test.ts` (16 :
  `beforeunload` pendant un calcul et pas après, `confirmLeave` non bloqué, module compilé transmis,
  sauvegarde transmise puis effacée, verrou du navigateur, reprise qui enchaîne la passe souple,
  reprise de la phase « salles », bail repris pendant la proposition, reprise impossible, autre
  compte, serveur injoignable, abandon, `pagehide` pendant la proposition), `solver.resume.test.ts` (4 :
  bandeau et boutons), `wasmModule.test.ts` (2) ; mocks de `useClientSolve`, `useLocalHeatmap.test.ts`
  et `useClientSolve.lease.test.ts` adaptés (message `init`). **Suite complète du back :
  2 325 réussis, 2 ignorés, 0 échec, en 10 min 26** (première suite complète depuis le dernier
  correctif de la partie A). **Vitest : 735 réussis, 126 fichiers ; typecheck OK.** `vite build`
  vérifié (un seul `.wasm` empaqueté, Workers avec leurs imports TypeScript). Traductions anglaises
  ajoutées (front et back ; le relevé avait pré-rempli des traductions floues fausses, corrigées).
- **Vérifié dans le navigateur** (copie de la base de démonstration, compte de test à mot de passe
  généré) : placement lancé dans le navigateur, verrou du navigateur tenu, sauvegardes écrites par le
  Worker dans IndexedDB (0,8 Mo, à 5 s puis 35 s), `beforeunload` bloqué pendant le calcul ; page
  quittée → bail marqué échu par `sendBeacon` ; réouverture → bandeau « interrompu à 35 s… », bail
  échangé en base ; « Reprendre » → voile, reprise à 40 s écoulées, puis « Arrêter » : résultat
  enregistré sous le nouveau bail (issue `stopped`), sauvegarde et verrou du navigateur rendus. Second
  essai (« Optimiser ») : page quittée, bail repris par une écriture simulée de Claire Martin →
  bandeau « Claire Martin a modifié la grille à 20:34… » [Relancer] [Fermer], sauvegarde effacée. Un
  seul téléchargement du `.wasm` par page (les Workers n'en font plus).
- **Documentation :** `architecture.md` § 9.K (introduction, point 7 complété par la confirmation à la
  fermeture, nouveau point 8 « Reprise après la fermeture de l'onglet », tests), § 15.AI (source
  « page seule »), § 26.H (compilation unique du moteur, « Fermeture et reprise », limites), § 26.I
  (Worker de la heatmap) ; `spec.md` (mode client : confirmation, sauvegarde, bandeau de reprise,
  reprise impossible, autre onglet, sans sauvegarde ; correction de « fermer l'onglet libère la base
  aussitôt ») ; `user_doc/chef_etablissement_doc.md` (§ 8, reprise).
- **Restes et points d'attention :**
  - `sendBeacon` n'est pas garanti : dans le navigateur intégré, il est arrivé une fois sur deux. Sans
    lui, la reprise reste possible (le bail est seulement plus long à échoir pour les autres) ;
  - Web Locks et IndexedDB ne valent que pour un même navigateur et un même profil : un calcul lancé
    ailleurs ne se reprend pas (prévu par l'audit) ;
  - « Reprendre » cliqué sans réseau : le renouvellement échoue, le calcul se termine en échec et la
    sauvegarde est effacée (on pourrait la garder et proposer de réessayer) ;
  - la confirmation `beforeunload` n'a été vérifiée que par l'événement (le navigateur intégré n'affiche
    pas sa boîte) ;
  - non vérifiés dans le navigateur, couverts par les tests : second onglet pendant le calcul
    (`elsewhere`), « Abandonner », « Relancer », moteur périmé à la reprise ;
  - le coût réel de la compilation WASM évitée (FRONT-6) n'a pas été mesuré.

### 8. Fin de la vague 0 : SEP-2, SEP-4, MOD-1, BACK-4, BACK-5, bogues de la section 1.4 — fait

- **SEP-2 — conditions d'écran déclaratives, plus aucun `new Function`.** `'unsafe-eval'` n'est pas
  ajouté. Une condition (`invisibleExpr`, `requiredExpr`, `readOnlyExpr`, `invisible` / `required` /
  `readOnly` d'un `ui.json`, décorations, drapeaux `create` / `edit` / `delete`) est un booléen ou un
  **domaine**, évalué par `utils/domain.ts` via `utils/fieldExpressions.ts::evaluateCondition` ;
  la `condition` d'une action porte sur la sélection : un domaine (au moins un enregistrement le
  vérifie) ou `{domain, min_records, max_records}` (`selectionConditionMet`) ; une valeur calculée
  s'écrit `{"field": "parent.id"}`. Trois ajouts propres à l'interface : `parent.<champ>`,
  `<champ>.count` (« une seule matière »), `id` faux pour une ligne « new_… » (et texte vide = vide).
  Les 12 `new Function` ont disparu (`GenericForm` ×6, `GenericList` ×3, `GenericPivot`,
  `Many2ManyOrderedList`, `fieldExpressions`). **Toutes** les expressions migrées : 10 dans
  `ui.json` (dont 5 `readOnly` de colonnes ou de mise en page), et dans le Python
  `system_setting.py` (`_keys_condition`), `student.py` ×2, `constraint.py` ×4, `course.py` ×5,
  `course_classroom_requirement.py` ×2, `grid_day_settings.py` ×2, `timetable_base/student.py` ×2,
  `grid_settings.py`, `service_planning.py` ×2, `course_placement.py` ×6. Compatibilité : les clés
  `*Expr` restent lues ; une chaîne JavaScript (module tiers) n'est jamais évaluée — signalée une
  fois dans la console, elle vaut « faux », ce qu'elle valait déjà en production ; `{expr}` est encore
  lu s'il s'agit d'un simple chemin.
- **Deux évaluateurs d'accord.** Jeu de cas commun `backend/tests/domain_parity_cases.json` (34 cas :
  comparaisons, valeurs vides, `in` / `not in`, `like` / `ilike`, `&` `|` `!`, many2many), rejoué
  contre `compile_domain` (`test_domain_parity.py`) et contre le navigateur
  (`utils/domain.parity.test.ts`, qui rejoue aussi les cas comme conditions d'interface). **Écart
  trouvé et corrigé côté serveur** : 7 cas divergeaient — `= false` comparait à 0 au lieu de
  « vide », `!=` et `not in` écartaient les valeurs vides. Le serveur suit désormais la sémantique
  d'Odoo, celle du navigateur (`access_control._scalar_clause`). La négation `!` reste la négation
  SQL (logique à trois valeurs), pour ne pas rouvrir les conditions « inconnues » des droits
  (`_unknown_clause`). Différence restante, documentée : `like` est insensible à la casse sous
  SQLite seulement.
- **Bout en bout sur le bundle servi par `spa.py`.** `test_spa_bundle_e2e.py` (+ `spa_bundle_bootstrap.py`,
  `spa_bundle_harness.mjs`) : instance temporaire, `vite build`, uvicorn, Chromium du système piloté
  par `playwright-core` ; vérifie l'en-tête exact de `spa.py` (sans `'unsafe-eval'`), qu'il est
  appliqué (script inline refusé), aucune violation pendant le parcours, et la condition du « Motif
  de sortie » d'un élève (lecture seule sans date de sortie, modifiable dès qu'on en saisit une).
  **Contre-épreuve faite** : le bundle construit depuis `HEAD` (avec `new Function`) et l'ancienne
  expression → quatre violations `script-src eval`, test en échec ; le bundle actuel → réussi.
  Opt-in (`SKOLASTIX_E2E_BUNDLE=1`, bundle désigné par `SKOLASTIX_E2E_DIST`) : un bundle plus ancien
  que le code donnerait un faux échec.
- **Garde-fou** : `test_ui_conditions.py` parcourt tous les `ui.json`, les `info` de champs, les
  actions et les assistants des modules chargés : aucune chaîne JavaScript, domaines bien formés.
- **SEP-4 — suppression avec impact en une transaction.** Règle dans le `delete()` des modèles :
  extensions `timetable_base` de `Teacher`, `NonTeachingStaff`, `Division`, `Group`, et `Classroom`
  (`placement_impact.py` : `unplace_courses`, en mode système comme une cascade). Impact annoncé par
  le mécanisme générique : `CRUDMixin.delete_confirmations` (+ `merge_confirmations`),
  `generic.py::require_delete_confirmation` sur `DELETE /{id}` et `bulk_delete` → 409
  `confirmation_required` sans `?confirmations=` ; cours lisibles nommés (nom, créneau), les autres
  comptés. Front : `api.deleteGenericItem(s)` ouvre `SaveConfirmationDialog` (effets sans choix en
  liste, `danger` → bouton d'alerte), rejoue, renvoie `confirmed: true` ; `App.vue` recharge alors la
  grille ; `ConfirmationCancelledError` pour un refus. **Supprimés** (inutiles, vérifié par
  `git grep`) : routes `simulate-change` et `apply-change` (GEN-5 les citait : il ne reste que les
  6 routes de placement et l'emploi du temps d'un élève), crochet `deleteImpact`, type `DeleteImpact`,
  `ImpactConfirmDialog.vue`, `api.simulateChange` / `applyChange`, l'ancien test
  `test_structures_simulate_and_apply_change`. L'écart `NonTeachingStaff` d'`apply-change` et
  `diagnostic_history_id: 42` disparaissent avec elles. **Choix d'interface** : la confirmation
  générique reste demandée d'abord ; une suppression à impact demande donc deux validations (la
  seconde montre les cours touchés). Vérifié dans le navigateur (bundle servi par `spa.py`) :
  corbeille d'un professeur dont un cours est placé → confirmation → « Cours retirés de la grille »
  (« Mathématiques - 6e A - LOVELACE, Lundi 08h00 ») → « Supprimer et retirer de la grille » →
  professeur supprimé, cours non placé.
- **MOD-1 — module inactif.** `_run_constraints` cherche chaque `@constrains` couche par couche et saute
  celles d'un module inactif (`base.py::_active_constraint_methods` ; ne regarde plus que les
  fonctions, sans évaluer propriétés ni relations — même ensemble de 99 contrôles vérifié sur tous
  les modèles, modules tous actifs). Surcharges `create`, `update`, `delete`, `copy`, `default_get`,
  `delete_confirmations` d'une extension : enveloppées à l'application de l'extension
  (`extension.py::_gate_by_activation`), elles passent la main à `super(couche, …)` si le module est
  inactif dans la base de la session. Docstring d'`activation.py` et § 28.M mis à jour (la limite
  restante : les autres méthodes d'un module sur un modèle partagé).
- **BACK-4** : `limit` ≤ 1 000 (`MAX_LIST_LIMIT`, 422 au-delà) ; front compatible (pages de 500, défaut
  de `fetchGenericList` à 1 000 ; deux tests Playwright de `frontend/e2e/` demandent 1 000).
- **BACK-5** : `prefetch_for_serialization` ne précharge que `sa_inspect(cls).relationships` ;
  `constraint_record` (propriété) est lue ligne par ligne. Les deux groupes restreints du socle
  (« Consultation » et « Gestionnaire », lecture filtrée des filtres enregistrés) avaient l'erreur.
- **Section 1.4** : dédoublonnage `session.id` / `session_id` — le code fautif a disparu avec
  l'orchestration front (le serveur dédoublonne par clé `course:<id>`) ; tri des relations par
  libellé — `GenericList.vue::sortsByLabel` (liste de choix, many2one, et many2many, dont le tri
  faisait `NaN` sur des tableaux), au clic comme pour `defaultOrder` ; le many2one était déjà trié
  par nom depuis l'entrée 3 quand les options manquaient, le many2many ne l'était pas.
- **Hygiène** : `test_instance_restore.py` travaillait sur le dossier des bases de la configuration
  (la racine du dépôt) — la route vérifie la base après la restauration substituée, ce qui ouvrait
  `college-a.db` ; le test pointe désormais `settings.database.directory` sur `tmp_path` et oublie
  l'état de la base avant et après. Le fichier vide `college-a.db` a été retiré de la racine.
- **Tests :** back — `test_restricted_lists.py` (3 : toutes les listes pour Consultation et
  Gestionnaire, plafond de `limit` ; contre-épreuve : `teachers` et `divisions` en 500 sans le
  correctif), `test_modules_activation.py::TestInactiveModuleRules` (5 ; contre-épreuve : 3 échecs
  sans le correctif), `test_delete_impact.py` (16), `test_domain_parity.py` (34 ; contre-épreuve :
  7 échecs sans `_scalar_clause`), `test_ui_conditions.py` (7), `test_spa_bundle_e2e.py` (1,
  opt-in, réussi). Front — `fieldExpressions.test.ts` (réécrit + 10), `domain.parity.test.ts` (68),
  `GenericList.relationSort.test.ts` (3 ; contre-épreuve : many2many en échec sans le correctif),
  `api.saveConfirmation.test.ts` (+4), `SaveConfirmationDialog.test.ts` (+1) ; tests existants
  passés aux domaines (`GenericList.actionsMenu`, `GenericList.subListOptions`,
  `GenericForm.foldableGroup`, `Many2ManyOrderedList`, `OwnedRelationField`). **Suite complète du
  back : 2 389 réussis, 3 ignorés (dont le test de bout en bout du bundle, opt-in), en 11 min 54.
  Vitest : 821 réussis, 128 fichiers ; typecheck OK.** Catalogues : `npm run i18n:extract`
  (chaînes retirées en obsolètes, « Suppression annulée. » traduite) ; 4 entrées ajoutées au `.po`
  de `timetable_base`.
- **Documentation :** `architecture.md` § 5.F (conditions d'interface déclaratives, condition des
  actions), § 15.X (« Tri sur ce que la colonne affiche »), § 15.AJ (« Suppression avec impact, en
  une seule transaction »), § 15.AO (valeurs vides côté serveur, jeu de cas commun), § 18.F (routes
  de changement de structure supprimées), § 18.M (plafond de `limit`, préchargement restreint),
  § 23.C (test de bout en bout du bundle servi), § 28.M (règles d'un module inactif), § 31.E
  (`{field}`, domaines), § 33.F (confirmation à la suppression) ; `spec.md` (suppression d'une
  ressource utilisée par des cours placés, FR-021, modules actifs par base).
- **Restes et points d'attention :**
  - **droits écrits à la main** : `!=` et `not in` incluent maintenant les lignes où le champ est vide
    (sémantique d'Odoo) ; aucune règle livrée n'en utilise, mais une règle d'établissement écrite
    avec `!=` s'élargit à ces lignes ;
  - le test de bout en bout du bundle n'est pas lancé par la suite ordinaire : à brancher dans la CI
    (TRANS-1) après `vite build` ;
  - une suppression à impact demande deux validations (générique, puis impact) : à fusionner en une
    seule si l'on préfère, par une route de lecture préalable (non faite, la recommandation
    demandait le 409) ;
  - SEP-2 ne couvre que les conditions des écrans : l'audit ne demandait pas de changer
    `CustomFilter` ni les domaines enregistrés, déjà déclaratifs ;
  - `[["active_ids", "!=", false]]` diffère de l'ancien `!!model.active_ids` pour une liste vide
    (`[]` vaut « vide ») — sans cas réel, l'assistant reçoit `null` hors sélection.

### 9. Vague 0 bis — dépendances vulnérables, avec SEC-5 point 7 (dépendances Python verrouillées) — fait

- **Audit initial, avec le réseau** (détail et chiffres : section 12 de l'audit, « Dépendances »).
  `osv-scanner` 2.8.1 (binaire officiel arm64, empreinte vérifiée contre `SHA256SUMS`, dans le
  dossier temporaire de la session), `pip-audit` 2.10.1 dans un venv à part, `npm audit` (front et
  site, avec et sans `--omit=dev`), `cargo audit` 0.23.0 (`cargo install --locked`). Cas manuels :
  la copie de `solverforge-solver` 0.32.0 (aucun avis RustSec ni OSV pour les crates SolverForge),
  et le Java, **sans modification** : le `pom.xml` ne déclare que `timefold-solver-core` ; les jars
  réellement chargés viennent de la wheel `timefold`, lus un par un (`pom.properties`) et interrogés
  dans OSV (Micrometer, Logback, AssertJ : avis présentés pour décision).
- **Montées de version.** Python (fichier verrouillé, les autres versions inchangées) : Authlib
  1.7.2 → 1.9.12, joserfc → 1.7.7, WeasyPrint 69 → 70, Pillow 11.3 → 13.0, cryptography 49 → 50.0.2
  (d'où fastapi-mail 1.6.5 → 1.6.8, qui bornait cryptography), pydantic-settings → 2.14.2, anyio →
  4.14.2, dnspython → 2.9.2, brotli → 1.2.1, certifi → 2026.11.20 ; installées dans `backend/.venv`.
  Front : Vite 5.4.21 → 6.4.6 (faille critique du serveur de développement exposé au réseau, le cas
  de `start_services.sh --network`), Vue → 3.5.48, Vitest → 4.1.12 (tourne désormais sur le Vite du
  projet), happy-dom 20 → 21.0.4, et `npm audit fix` pour les dépendances indirectes. Site :
  `overrides.vite` à `^6.4.6` sous VitePress 1.6.4. Rust : serde 1.0.229 (retirée par son auteur) →
  1.0.230 (`cargo update -p serde -p serde_core -p serde_derive`, `cargo check --workspace` réussi).
- **Exceptions** : `security/exceptions.yaml` (11 : Pillow sans correctif, trois avis PyO3, glob et
  minimatch des outils du front, KaTeX du site, et les trois bibliothèques Java en `pending`),
  chacune justifiée, réexamen au 2027-03-31. `security/audit_exceptions.py` : `check` (forme et
  échéances, code 1 sinon), et les options d'exclusion de `pip-audit`, `cargo audit`, osv-scanner
  (fichier de configuration), plus la liste brute pour comparer `npm audit`. **Résultat final avec
  ces exceptions : osv-scanner sur les 9 fichiers de verrouillage, 0 faille ; `pip-audit` sur
  chaque fichier Python verrouillé, 0 ; `cargo audit`, 0 et plus aucune crate retirée.**
- **Verrouillage Python (SEC-5 point 7).** `backend/requirements.in` (dépendances directes ;
  `cryptography` ajoutée, importée directement par Web Push ; `pytest` et `maturin` sortis ;
  `httpx` gardé, avec la raison) → `requirements.txt` universel avec empreintes ;
  `requirements-dev.in/.txt` (pytest), `requirements-build.in/.txt` (maturin),
  `requirements-with-timefold.in/.txt`, tous contraints par `requirements.txt` ;
  `desktop/requirements-windows.in` → `.txt` pour `x86_64-pc-windows-msvc`. `install.sh` installe
  avec `--require-hashes` (build sauf `--skip-build`, nouvelle option `--dev` pour pytest ; la CI de
  publication passe à `./install.sh --dev`). Paquets `.deb` et Windows : installation depuis le
  fichier verrouillé (`--require-hashes --only-binary :all:`), odfpy construit depuis ses sources
  vérifiées (`--no-binary`, liste dans `backend/tools/sdist_only_packages.sh`, qui remplace
  `pure_python_wheels.sh` et le `pip freeze` du venv), moteur SolverForge installé à part
  (`--no-deps`). **Bogue trouvé et corrigé** : `nh3` manquait au paquet Windows alors que
  `api/generic.py` l'importe au démarrage (depuis l'éditeur de texte mis en forme).
- **Dependabot** : `.github/dependabot.yml` préparé (pip, npm front et site, cargo sans les crates
  SolverForge, actions GitHub), sans workflow d'audit (vague 1, TRANS-1).
- **Tests :** `test_security_exceptions.py` (3 : forme du fichier versionné, échéance, options par
  outil ; contre-épreuve : un fichier avec un écosystème et des dates mal écrits est refusé). Venv
  neuf (Python 3.12) installé depuis les fichiers verrouillés avec `--require-hashes` (exécution,
  dev, build, Timefold) : `pip check` sans erreur ; PDF, rapports, OIDC, Web Push, texte mis en forme,
  import-export, connexion locale, vérifications de démarrage : 157 réussis, 2 ignorés. Simulation des
  deux installations des paquets (`--target`, Linux et `x86_64-pc-windows-msvc`) : réussies, odfpy
  compris. **Suite complète du back après les montées : 2 389 réussis, 3 ignorés** (en 28 min 30,
  machine saturée par une compilation Rust et le site en parallèle ; `test_security_exceptions.py`,
  écrit pendant la suite, passé à part : 3 réussis). **Vitest : 821 réussis, 128 fichiers ;
  typecheck OK ; `vite build` réussi (le moteur WASM inclus, glob et minimatch absents du code
  livré) ; serveur de développement Vite 6 vérifié.** Site : `vitepress build` et `vitepress dev`
  réussis avec Vite 6.
- **Documentation :** `architecture.md` § 27.A (dépendances verrouillées, tableau des fichiers,
  paquets, audit et exceptions), § 27.G (Vite imposé au site), § 27.J (le paquet installe le fichier
  verrouillé) ; `audit_architecture.md` section 12 « Dépendances » (et renvoi depuis la section 11) ;
  `superadmin_doc.md` (option `--dev`, installation verrouillée) ; `desktop/README.md`.
- **Restes et points d'attention :**
  - **décision attendue sur le Java** (avis de la wheel `timefold`, `status: pending`) ;
  - **PyO3 0.22 → 0.29** : chantier à planifier (migration de la liaison Python) pour lever deux
    exceptions ;
  - `backend/.venv` contient des outils étrangers à Skolastix (`edge-tts`, `moviepy`, `markitdown`,
    `playwright`…) qui tirent des paquets vulnérables (aiohttp, urllib3, soupsieve…) ; `moviepy`
    exige Pillow < 12 et est désormais en conflit (`pip check`) : à sortir dans un venv à part pour
    `user_doc/demo_video/` ;
  - le paquet `.deb` et le paquet Windows n'ont pas été reconstruits de bout en bout (compilations
    Rust et WASM, plusieurs Go) : seules leurs étapes d'installation Python ont été rejouées ;
  - Dependabot sur des fichiers produits par `uv pip compile` : à vérifier à sa première
    exécution ; `desktop/requirements-windows.txt` est à régénérer à chaque changement de
    `backend/requirements.txt` (la CI de la vague 1 peut le vérifier) ;
  - `desktop/windows/smoke/requirements.txt` (outillage du test de fumée sur la CI Windows) reste
    sans versions figées ;
  - npm 11.19 n'exécute plus les scripts d'installation non approuvés (`esbuild`, `vue-demi`) :
    sans effet constaté (construction, tests et serveur de développement réussis).

### 10. TRANS-1 (CI, passe « sans module », bout en bout du bundle, budgets de requêtes), TRANS-2 point 1 (analyseurs), audit des dépendances en CI (vague 0 bis point 5) — vague 1 — fait

- **CI à chaque poussée** : `.github/workflows/ci.yml`, sur `push` (toutes les branches) et
  `pull_request` (seulement depuis un fork : une branche du dépôt est déjà vérifiée par sa poussée),
  avec annulation de la vérification précédente de la même branche. Cinq travaux : `engine` (moteur
  SolverForge construit une fois par `build_solverforge.sh` — roue du serveur et binaire WASM —, mis
  en cache par l'empreinte du dossier `rust/` et de `requirements-build.txt`, compilation
  incrémentale par `Swatinem/rust-cache` sinon, transmis en artefact) ; `backend` en deux passes,
  `complet` et `socle` (`base_school` et `timetable_base` seulement, la passe « sans module » du
  § 28.D) ; `bundle-e2e` (`vite build`, Chromium de Playwright, `SKOLASTIX_E2E_BUNDLE=1`) ;
  `frontend` (`typecheck`, `test:unit`) ; `lint` (cliquet des analyseurs, `actionlint`).
  Installation commune (action locale `.github/actions/setup-skolastix`) : Python 3.12, Node 24,
  `./install.sh --dev --skip-build --skip-system` (fichiers verrouillés, `--require-hashes`,
  `npm ci`), bibliothèques de WeasyPrint par `apt`, roue et binaire de l'artefact. Les binaires
  téléchargés (osv-scanner, actionlint) ont une version et une empreinte SHA-256 fixées dans le
  workflow.
- **Bogue de CI trouvé et corrigé** : importer l'application lit `STANDARD_TIMESLOT_DURATION` dans la
  base par défaut de l'instance ; sur une machine neuve (sans base), la collecte des tests échoue
  (36 erreurs `no such table: system_settings`, reproduit avec un dossier de bases vide). La CI crée
  donc la base (`python -m backend.app.core.init_db`) avant `pytest` ; `release.yml` avait le même
  défaut (son étape « Tests backend » précédait toute création de base) : même correction.
- **Passe « sans module » rendue verte.** Elle échouait : 105 tests (11 fichiers) supposaient un
  module absent — `School(uai=…)` (ajouté par `base_school_french`), événements de notification
  du module de calcul, routes de l'assistant IA, et un import de `timetable_solver` en tête de
  `test_spa_and_lazy_engines.py` (refusé par le garde-fou des extensions). Marqueurs
  `requires_modules` ajoutés : au niveau du fichier pour `test_orm_read_rules`,
  `test_data_exchange_import/export/rights`, `test_export_templates`, `test_external_ids`,
  `test_database_summary`, `test_course_constraint_ids` ; au niveau du test pour trois tests de
  `test_gestionnaire_group`, trois de `test_push_notifications` (et la classe `TestSolverJobEnd`), un
  de `test_async_routes`, un de `test_spa_and_lazy_engines` (import déplacé dans le test).
  § 28.D le documente.
- **Audit des dépendances en CI** : `.github/workflows/dependency-audit.yml`, chaque lundi, et à chaque
  poussée ou demande de fusion qui touche un fichier de dépendances ou `security/`. Il lance
  `audit_exceptions.py check` (exception mal formée ou échue : échec), puis osv-scanner 2.8.1 sur les
  dix fichiers de verrouillage (Python ×6, `package-lock.json` ×2, `Cargo.lock`, `pom.xml`) avec la
  configuration tirée de `security/exceptions.yaml`. **Choix** : osv-scanner seul (une base pour les
  cinq familles, une configuration) plutôt que `pip-audit` + `npm audit` + `cargo audit` ; et toute
  faille non justifiée bloque, quelle que soit sa gravité (osv-scanner n'a pas de seuil ; l'état de
  référence est à zéro ; une faille faible se justifie par une exception). `audit_exceptions.py`
  écrit désormais `effectiveUntil` (osv-scanner 2.8 signale `ignoreUntil` comme obsolète ; vérifié :
  une exclusion échue n'est plus appliquée, code 1). PyYAML du travail : `security/requirements-audit.in`
  → `.txt` (empreintes). Simulé localement (binaire arm64 de la même version, empreinte vérifiée) :
  `check` réussi, osv-scanner « No issues found » sur les dix fichiers, 15 failles filtrées par les
  exceptions, dont aucune venue des nouveaux outils.
- **Budgets de requêtes SQL** : `backend/tests/test_query_budgets.py` (11 tests), sur le modèle de
  `test_list_prefetch.py` : un établissement à 2 puis 4 unités, coût fixe et coût par unité de
  chaque route, bornés aux mesures du 2026-12-29 plus une marge (3 requêtes fixes, ½ par unité).
  Mesures (fixe + par unité) : score 36 + 45, problème du solveur 41 + 54, `teachers` 28 + 51,
  `courses` 45 + 42, `divisions` 25 + 15, `course_classroom_requirements` 18 + 2 ; `classrooms`,
  `non_teaching_staffs`, `timeslots`, `sites`, `students` sans pente (16 à 27 fixes). Comptes
  identiques d'une exécution à l'autre et quel que soit l'ordre. **Contre-épreuve** : une requête
  de plus par classe sérialisée → échec « N+1 ? … par unité 16 ; budget 15,5 ». Ignoré sous
  PostgreSQL (l'établissement de test n'y crée pas toutes les lignes de référence des cours) et dans
  la passe « sans module ».
- **Analyseurs (TRANS-2 point 1)** : `pyproject.toml` à la racine (ruff `F`, `I`, `BLE001` ; mypy
  progressif sur `backend/app/core`), `frontend/eslint.config.js` (recommandées JS, typescript-eslint,
  eslint-plugin-vue `essential`, `no-explicit-any` en avertissement), knip limité aux dépendances.
  **Mécanisme « seules les nouvelles erreurs bloquent »** : `tools/quality/ratchet.py`, comptes par
  (fichier, règle) comparés à `tools/quality/baselines/<outil>.json` (versionnés) ; hausse = échec avec
  annotations GitHub, baisse = invitation à `--update` ; `BLE001` seulement signalé. Références :
  ruff 1 150, mypy 204 (33 fichiers), ESLint 1 451 (dont 1 385 `any`), knip 1 (`vue3-swatches`).
  Vérifié que mypy donne le même résultat dans un venv neuf installé depuis les fichiers verrouillés
  (comme la CI) que dans `backend/.venv`. Outils : `ruff` 0.17.8 et `mypy` 2.5.0 dans
  `requirements-dev.in/.txt` (régénéré par `uv pip compile --generate-hashes`, les autres versions
  inchangées) ; `eslint` 10, `@eslint/js`, `typescript-eslint` 8.79, `eslint-plugin-vue` 10.14,
  `vue-eslint-parser`, `globals`, `knip` 6.59 en `devDependencies` (`npm run lint`, `npm run lint:deps` ;
  `package-lock.json` : 160 paquets ajoutés, `picomatch` 4.0.5 → 4.0.7 et `tinyexec` 1.3 → 1.6 par
  déduplication, aucun retiré).
- **Corrigé en passant (trivial et sûr)** : cinq `for _ in …` qui masquaient la fonction de traduction
  `_` (ruff `F402` ; `group.py`, `course_generation.py` ×2, `student_class_assignment.py`,
  `executor.py` — aucun `_()` dans ces fonctions aujourd'hui, mais un ajout aurait levé
  `UnboundLocalError`) ; deux f-strings sans paramètre (`test_api.py`) ; le caractère NUL littéral de
  `GenericList.vue` (`'\u0000__null__'`, même valeur ; c'est lui qui faisait sauter le fichier par
  `grep`) ; la propriété morte `isDetailedView` de `TimetableGrid.vue`, doublon de celle du store
  (`vue/no-dupe-keys`) ; `install.sh --help` coupait sa dernière ligne. **Non corrigé** (à trier
  plus tard, dans la référence) : 241 imports « inutilisés » (un import peut enregistrer un modèle),
  651 blocs d'imports non triés (réordonner toucherait 400 fichiers en cours de modification),
  138 `F821` (annotations SQLAlchemy entre guillemets), les 204 erreurs de mypy.
- **Tests :** `test_query_budgets.py` (11), `test_quality_ratchet.py` (3 : lecture des quatre
  sorties, seules les nouvelles erreurs bloquent, déplacement de ligne non compté, `BLE001` non
  bloquant, références bien formées ; contre-épreuve manuelle : un `import os` inutilisé et un `any`
  ajoutés font échouer `ratchet.py ruff` et `ratchet.py eslint`). `actionlint` 1.7.12 (empreinte
  vérifiée) : `ci.yml`, `dependency-audit.yml`, l'action locale et les workflows existants sans
  erreur (avec shellcheck : seulement trois remarques de style déjà présentes dans `release.yml`).
  Passe « sans module » en local : **671 réussis, 25 ignorés** (avant les marqueurs : 20 échecs,
  85 erreurs). Bout en bout du bundle (`vite build` neuf, Chromium du système) : réussi.
  Vitest : **821 réussis, 128 fichiers** ; typecheck OK. Suite complète du back : **2 406 réussis, 3 ignorés** (en 27 min 21, machine chargée par les autres vérifications).
- **Documentation :** `architecture.md` § 9.L (budgets de requêtes), § 9.M (analyseurs et cliquet),
  § 27.A (tableau des fichiers verrouillés, audit en CI), § 27.K (CI : travaux, installation, base
  par défaut, audit des dépendances), § 23.C (bout en bout lancé par la CI), § 28.D (passes de la
  CI, marqueurs) ; `superadmin_doc.md` (`--dev`) ; en-têtes de `install.sh`, `dependabot.yml`,
  `security/exceptions.yaml`, `audit_exceptions.py`.
- **Restes et points d'attention :**
  - **GitHub Actions n'a pas pu être exécuté ici** : les workflows sont vérifiés par `actionlint` et
    leurs étapes rejouées à la main (installation des outils depuis les fichiers verrouillés,
    analyseurs, passe « sans module », bout en bout avec un bundle neuf, osv-scanner), mais pas le
    travail `engine` sur un runner (compilation Rust, cache, artefact), ni le Chromium installé par
    Playwright (localement, celui du système), ni `install.sh --skip-system` sur Ubuntu 24.04. À
    surveiller au premier passage ;
  - **les étapes suivantes du chantier doivent tenir la CI verte** : relancer
    `backend/.venv/bin/python tools/quality/ratchet.py all` (une hausse se corrige, ou se justifie par
    `--update`), et resserrer les budgets de `test_query_budgets.py` quand elles les font baisser ;
  - les crates retirées par leur auteur (*yanked*) ne sont plus vérifiées en continu (`cargo audit`
    seul les voit) ;
  - `.github/dependabot.yml` ne couvre pas `security/requirements-audit.txt` (contraint par
    `backend/requirements.txt`, à régénérer avec lui) ;
  - le crochet `pre-commit` (facultatif dans l'audit) n'est pas installé ;
  - `ruff format` n'est pas imposé ; mypy reste sur `backend/app/core` (étendre module par module).

### 11. BACK-3 (index des clés étrangères), BACK-7 (SQLite), BACK-1 point 2 (collecte du solveur en lot), BACK-8 point 3 (surcoût fixe), problème du calcul en mode système (limite de l'entrée 1) — vague 1 — fait

- **Mesures** (copie de la base de démonstration dans un dossier temporaire, administrateur connecté
  par un vrai cookie de session, à chaud ; la vraie base n'a pas servi aux mesures) :

  | Opération | Avant | Après |
  |---|---|---|
  | Lecture simple (`GET timeslots/1`) | 23 requêtes (7 doublons exacts) | 12, aucun doublon |
  | Ouverture de la grille (8 listes) | 10 223 requêtes, 19,95 s | 10 124, 3,0 s |
  | Liste `courses` | 6 244 requêtes, 14,9 s | 6 216, 2,2 s |
  | Score | 10 115 requêtes, 2,70 s | 99, 0,80 s |
  | Problème du solveur (`preview`) | 11 114 requêtes, 2,47 s | 112, 0,69 s |
  | Aide au placement serveur, un cours | 10 115 requêtes, 16,2 s | 99, 9,5 s (calcul Rust) |

  Gain attendu par l'audit pour la grille (20,6 s → 3,8 s) atteint : 19,95 s → 3,0 s.
- **BACK-3 :** toute colonne `ForeignKey` indexée par défaut (`models/base.py::_index_foreign_key`,
  écouteurs `after_parent_attach` de `Table` et de `Column`, donc aussi les colonnes ajoutées par une
  extension), sauf tête de clé primaire, d'index ou d'unicité, et sauf dispense `index=False` —
  utilisée pour `create_user_id`/`write_user_id` (traces d'audit, deux index de plus par table pour
  rien). `index=True` retiré des 93 `id` clés primaires. **Le mécanisme des modules n'ajoutait PAS
  les index aux bases existantes** (vérifié : `missing_schema` ne regardait que tables et colonnes,
  et `add_missing_schema` ne tournait donc qu'à la montée de version d'un module) ; désormais
  `missing_schema` signale les index manquants (comparés sous leur nom tronqué, utile sous
  PostgreSQL) et les `ix_<table>_id` redondants, retirés par `add_missing_schema`. Vérifié sur une
  copie : mise à niveau automatique au premier accès, index créés, doublons retirés.
- **BACK-7 :** `busy_timeout = 10000` et `foreign_keys = ON` sur toute connexion SQLite ; `journal_mode
  = WAL` et `synchronous = NORMAL` sur les bases de l'instance (`use_sqlite_wal`, appelé par
  `engine_for` ; pas sur un fichier seulement inspecté avant restauration). `delete_database` efface
  aussi `-wal`/`-shm`. **Ce que `foreign_keys = ON` a révélé :**
  - **perte de données dans les migrations** : recréer une table SQLite (`rebuild_sqlite_table`,
    `relax_not_null`, `set_server_default`, `set_foreign_key_ondelete`, `drop_column`, et
    `drop_columns` de la purge) fait un `DROP TABLE` qui, clés appliquées, vide la table et déclenche
    les `ON DELETE CASCADE` des tables qui la référencent (vérifié : les enfants disparaissent). Corrigé
    par `sqlite_foreign_keys_suspended(engine)` (procédure documentée par SQLite), utilisé par
    `upgrade_database` et la purge ; les fonctions qui recréent une table refusent de tourner sans
    (`assert_sqlite_foreign_keys_suspended`) ;
  - **255 tests de `backend/tests` échouent** clés appliquées, tous sur la même cause : leurs jeux de
    données créent des cours sans les lignes de référence que supposent les défauts
    `Course.modality_id = 1` et `weighting_coefficient_id = 1`. Avec ces deux lignes posées (essai
    temporaire, retiré), les 12 fichiers concernés passent : 385 réussis, 1 échec (un test qui insère
    après le retour arrière de sa propre préparation) — **aucune suppression ni écriture de
    l'application ne viole une clé**. Décision : le moteur de test en mémoire garde les clés
    suspendues (`db_test_utils.make_test_engine`, documenté), `SKOLASTIX_TEST_SQLITE_FOREIGN_KEYS=1`
    les applique ; `init_demo.py` complet passe clés appliquées (aucune violation, base en WAL) ;
    la base de démonstration n'a aucune violation (`PRAGMA foreign_key_check`).
- **BACK-1 point 2 :** `course_placement_load_options()` (dix relations du cours et celles des cours
  enfants, en `selectinload`), classes avec leurs liens MEF, vœux avec leurs périodes, contraintes
  avec leurs cours ou classes, poids pédagogique de toutes les matières en une requête, salles-
  feuilles de tous les groupes en une requête (`leaf_classroom_ids_under_many`), élèves des profils
  avec leurs parties de classe et leur classe en une requête (`student_profiles`), lignes
  d'aménagement avec leur dispositif (`active_adjustments`), paramètres de la grille en une requête.
  Budgets resserrés : score 53 + 0,5 par unité (mesuré 50 + 0 ; avant 36 + 45), problème 60 + 0,5
  (57 + 0 ; avant 41 + 54) ; les listes −4 requêtes fixes. Parité WASM / serveur verte.
- **BACK-8 point 3 :** `get_write_token` lit le jeton sur la connexion de la session, sans ORM ni
  commit ; ligne `exclusive_mode_state` créée avec la table (`after_create`) et, pour une base plus
  ancienne, à la mise à niveau (`row_missing` détecté comme ajout du socle, `ensure_row` dans
  `apply_plan`) ; `lazy="selectin"` sur `User.groups` et `ResGroup.implied_groups` (`join_depth=4`) ;
  `current_db_user` lit identité et compte en une jointure, sans les groupes (sinon chargés deux
  fois : session de la requête et session système) ; `SystemSetting.get_system_setting_values`
  (`key IN (...)`). Test : `test_simple_read_fixed_overhead_with_real_authentication` (≤ 12, aucun
  doublon exact).
- **Problème du calcul en mode système (entrée 1) :** `GET .../problem` lu en mode système sous bail
  (le verrou exige un droit d'écriture sans domaine, et le résultat s'écrit sur tous les cours :
  comme un calcul serveur) et en aperçu quand le droit de lecture des cours n'a pas de domaine. Un
  lecteur restreint par domaine garde, en aperçu, un problème filtré : ce sont des données brutes
  des cours, pas un agrégat comme le score (§ 18.F) — l'aligner complètement sur `/score` lui
  donnerait la structure de tous les cours qu'il ne peut pas lire.
- **Tests :** nouveaux : `test_sqlite_connection.py` (12), `test_simple_read_fixed_overhead_with_real_authentication`,
  `test_solver_problem_is_read_in_system_mode_unless_course_read_carries_a_domain`,
  `test_rebuild_sqlite_table_keeps_foreign_keys_of_other_tables` étendu (refus sans suspension,
  enfants gardés) ; tests des fonctions de migration adaptés (`sqlite_foreign_keys_suspended`).
  Résultats : `backend/tests` **1 475 réussis, 2 ignorés** (bout en bout du bundle désélectionné) ;
  `timetable_solver/tests` + `test_llm_relay.py` **554 réussis** ; `base_school_french` +
  `timetable_french` **244 réussis** ; `timetable_preparation` + `llm_base` **195 réussis** ; après la
  dernière retouche de la collecte : budgets, parité WASM, demi-pension, qualité, sites… **170
  réussis**. `backend/tests` clés appliquées : voir plus haut. Cliquet : ruff 1 150 (= référence),
  mypy 203 (référence resserrée de 204 : `exclusive_mode.py`) ; ESLint et knip en hausse/baisse du
  fait du travail front en cours, non touchés.
- **Documentation :** `architecture.md` nouveau § 9.N (réglages SQLite, suspension des clés, index,
  collecte en lot, surcoût fixe, mesures), § 9.L (bornes resserrées), § 18.M (problème du calcul en
  mode système) ; `superadmin_doc.md` (fichiers `-wal`/`-shm`, pas de copie à chaud, disque local).
- **Écarts et restes :**
  - **connexion à part pour le jeton d'écriture** (audit) remplacée par une lecture sur la connexion de
    la session, sans commit : sous `StaticPool` (tests), une « seconde » connexion est la même
    connexion du pilote, et la rendre au pool annulerait la transaction de la requête ; l'effet
    recherché (aucune expiration) est obtenu ;
  - **moteur de test sans clés étrangères** : poser les lignes de référence par défaut (modalité 1,
    pondération 1) dans les données de départ des tests, puis retirer l'exception de
    `make_test_engine` ;
  - la **base de développement** `timetable.db` (racine du dépôt) a été ouverte par les tests le
    2026-12-29 à 23 h 26 avec le nouveau code : elle est passée en WAL et a reçu ses index (mise à
    niveau automatique, sauvegarde préalable) — c'est ce que fera tout démarrage ;
  - les tables orphelines d'anciennes versions (`missions`, `election_methods`) gardent leurs
    `ix_*_id` : seules les tables des modèles chargés sont touchées ;
  - restent ~100 requêtes fixes au score (paramètres lus un par un dans la demi-pension et les sites,
    comptes d'élèves par établissement) : sans pente, non traité ;
  - listes `teachers` et `courses` : toujours N+1 (champs calculés), BACK-2 en vague 2 ;
  - suite complète non lancée (consigne) ; `test_spa_bundle_e2e.py` non lancé.

### 12. FRONT-3, FRONT-2, FRONT-4 (court terme), FRONT-5, FRONT-6 points 2 à 4 — vague 1 — fait

- **Mesures avant / après.** Taille du chargement initial par `vite build` (fichiers référencés par
  `index.html`) ; temps de calcul mesurés sous Node 24 avec la réactivité réelle de Vue 3.5 et des
  cours synthétiques de 3 ko (l'audit mesurait 4,15 ko par cours, dans le navigateur) : ordres de
  grandeur, pas des mesures du navigateur. Script et sorties : non versionnés.

  | Mesure | Avant | Après |
  |---|---|---|
  | Chargement initial (entrée, `vendor`, CSS) | 432 ko, 134 ko compressés | 203 ko, 72 ko compressés |
  | dont fichier d'entrée | 273 ko (89 ko) | 98 ko (34 ko) ; `App.vue` à part : 124 ko (42 ko) + CSS 33 ko |
  | Page de connexion | 432 ko | 203 ko + 7 ko (`Login`) |
  | Dépôt d'un cours, 827 / 4 000 cours (FRONT-3) | 96 / 479 ms de copie | 0,2 / 0,1 ms |
  | Remplacement de la liste, 827 / 4 000 lignes (FRONT-2, `GenericList`) | 153 / 789 ms | < 0,02 ms |
  | Options many2one rechargées, 827 options × 30 cellules (FRONT-2) | 4,5 s (150 ms par cellule) | 0,1 ms |
  | Cours par case, 200 cases, 827 / 4 000 cours (FRONT-5) | 1,3 / 6,9 ms par rendu | 0,13 / 0,9 ms |
  | Schéma de l'interface (FRONT-6) | 2,2 Mo réencodés à chaque ouverture, téléchargé deux fois avec l'assistant | encodé et compressé une fois par processus, gardé par le navigateur (`immutable`), une seule requête par page |

- **FRONT-3 :** plus aucun `JSON.parse(JSON.stringify(courses))` dans `timetable.ts` (trois gestes :
  déplacer, retirer, verrouiller). `patchCourseOptimistically` remplace le cours touché par une copie
  modifiée et renvoie la fonction qui remet l'ancien objet, intact ; réponses du serveur appliquées en
  lot (`replaceCourses`, une seule table d'index).
- **FRONT-2 :** `watch` profonds retirés dans `SearchableSelect.vue` (options) et `GenericList.vue`
  (purge de la sélection : référence et longueur du tableau ; reconstruction des colonnes, dont
  `fields` porte les options de toutes les relations — ajouté au relevé de l'audit). `shallowRef` pour
  `genericItems` (et requête TanStack `shallow: true`), `openApiSpec`, `fkOptionsCache` (réécrit avec
  l'objet entier, et seulement quand les données de la requête changent) et les collections de
  `stores/data.ts`. La grille n'utilise plus `dataStore.courseMap` (`courseById` local).
- **FRONT-4 (court terme) :** `fetchAllGenericItems` : première page, puis les suivantes en parallèle,
  assemblées une fois ; `{ signal }` transmis à `fetch` par toutes les `queryFn` qui l'appellent.
- **FRONT-5 :** `coursesByTimeslot` (`Map`) dans `TimetableGrid.vue` ; volet virtualisé
  (`composables/useVirtualList.ts`, générique, hauteurs connues d'avance, `computeVirtualWindow`
  pure ; `composables/gridCellHeight.ts`, miroir réactif de `--grid-cell-height`) ; mise à jour
  ciblée : création en dessinant et duplication ajoutent les cours renvoyés (exigences de salle par
  `?ids=`), leur annulation les retire, `resourceMutated` ne relit que la ressource et les cours
  (`GRID_RELOAD_ON_MUTATION`) ; score relu après une duplication (le rechargement complet le faisait).
- **FRONT-6 point 2 :** `ui_endpoints.py::ui_schema` (JSON encodé et compressé une fois par schéma,
  modules inactifs et langue ; version = SHA-256 du JSON, 16 caractères), `whoami.ui_schema_version`,
  `GET /api/ui/schema?v=` (`immutable` si `v` est courante, sinon `no-cache` ; `ETag`, 304 ;
  gzip si accepté). Front : `services/uiSchema.ts` (requête `['uiSchema']`, `staleTime: Infinity`),
  `AppHost.loadUiSchema`, utilisé par `App.vue` et `llm_base/context.ts::loadSchema`.
- **FRONT-6 point 3 :** `routes.ts`, toutes les pages en `import()`, `App.vue` comprise.
- **FRONT-6 point 4 :** `vue3-swatches` retiré (`package.json`, `package-lock.json` — seul ce paquet,
  sans dépendance —, découpage `vendor` de `vite.config.ts`), commentaire de `GenericListRow.vue`
  corrigé ; référence `knip` resserrée à 0.
- **Tests :** front, 34 nouveaux : `timetable.targeted.test.ts` (8 : dépôt refusé remis tel quel sans
  toucher aux autres objets, retrait et verrou refusés, plus de copie dans le source, duplication sans
  relecture, annulation, ressource modifiée, rechargement complet avec `signal`),
  `api.fetchAll.test.ts` (3 : pages parties ensemble, ordre, une seule requête, annulation),
  `Sidebar.virtual.test.ts` (6), `TimetableGrid.cells.test.ts` (3), `uiSchema.test.ts` (4),
  `routes.test.ts` (2), `data.shallow.test.ts` (2), `GenericList.itemsWatch.test.ts` (3),
  `SearchableSelect.optionsWatch.test.ts` (3 ; contre-épreuve : avec `deep` remis, le test du champ
  modifié sur place échoue). Back : `test_ui_schema_cache.py` (5 : adresse versionnée gardée, gzip,
  `ETag`/304, `no-cache` sans version ou périmée, encodé une seule fois, version qui suit les modules
  et la langue) ; `test_instance_admin.py::TestWhoAmI` adapté (`whoami` reçoit la requête).
  **Vitest : 855 réussis, 137 fichiers ; typecheck OK.** Pytest ciblé (`test_ui_schema_cache`,
  `test_instance_admin`, `test_modules_activation`, `test_i18n`, `test_auth_endpoints`,
  `test_data_exchange_rights`, `test_spa_and_lazy_engines`) : 140 réussis. Cliquet : ruff 1 150,
  mypy 203 (inchangés), ESLint 1 451 → 1 449 et knip 1 → 0 (références resserrées).
- **Documentation :** `architecture.md` § 15.AQ (nouveau), § 15.N (pages en parallèle, `signal`),
  § 15.C (volet virtualisé), § 15.AL (renvoi), § 6.A (sélecteur de couleurs maison), § 9.M (knip à 0).
- **Écarts et restes :**
  - **`markRaw` sur `rawData` non appliqué** : ces objets sont ceux du cache TanStack, partagés avec la
    grille qui les rend réactifs et les modifie ; les marquer couperait sa réactivité. Le `shallowRef`
    de `fkOptionsCache` suffit à ne plus les envelopper ;
  - **champs calculés lourds retirés des listes : impossible côté front** tant que la route de liste
    n'accepte pas `fields=` (`student_previews`, 2,5 ko par cours) — reporté à SEP-5 temps 1 (vague 2) ;
  - `onCoursePopinCourseUpdated` (fiche T) et la fin d'un calcul gardent leur relecture complète des
    cours (`invalidateResource` forcé, `reloadData`) : l'invalidation forcée relève de FRONT-1 (vague 2),
    et un calcul réécrit tous les cours ;
  - `timetable.ts::courses` reste un `ref` profond (réactivité fine voulue : un geste ne redessine que
    le cours touché) ;
  - mesures sous Node, pas dans le navigateur ; le gain réel du schéma mis en cache (retéléchargement
    évité) et de la virtualisation n'a pas été mesuré dans un navigateur ;
  - **non vérifié dans le navigateur** (machine à ménager) : glisser-déposer, volet virtualisé au
    défilement, schéma servi en cache (`?v=` et 304), pages chargées à la demande ; couvert par les
    tests, par `vite build` et par le bout en bout du bundle (`test_spa_bundle_e2e.py`, Chromium du
    système, bundle neuf, CSP de production : réussi — l'application chargée à la demande s'ouvre) ;
  - suite complète du back non lancée (consigne).

### 13. FRONT-7 — photos hors des listes, vignette, adresse d'avatar allégée — vague 1 — fait

- **Mesures avant / après** (copie de la base de démonstration dans un dossier temporaire, une photo
  JPEG de 22 361 octets — 29 816 en base64 — posée sur chacun des 89 enseignants et des 957 élèves ;
  « avant » : le code du commit `abf39a0` ; « après » : la même copie, mise à niveau automatiquement au
  premier accès ; administrateur connecté par un vrai cookie de session ; la vraie base n'a pas servi) :

  | Mesure | Avant | Après |
  |---|---|---|
  | Liste `teachers` (89 lignes) | 2,934 Mo | 0,277 Mo |
  | Liste `students` (957 lignes) | 29,833 Mo | 1,261 Mo |
  | Liste `courses` (827 lignes, sans photo) | 3,689 Mo | 3,689 Mo |
  | Écran Cours › Liste (les trois listes) | 36,5 Mo | 5,2 Mo |
  | Requêtes des listes `teachers` / `students` | 3 285 / 1 159 | 3 285 / 1 159 |
  | Un avatar (vignette) | — (la photo voyageait dans les lignes) | 5 228 octets, 8 requêtes, < 10 ms, `immutable` |
  | Mise à niveau de la copie (vignettes de 1 046 photos, sauvegarde comprise) | — | 1,5 s |

  Les mesures « avant » retrouvent celles de l'audit (2,9 Mo et 29,8 Mo). Photo de synthèse : du
  bruit, qui se compresse mal — sa vignette (5,2 ko) est le pire cas.
- **Back :** `core/images.py` (nouveau) : colonne binaire (`info["type"] == "binary"`) chargée à la
  demande ; colonne image (`widget: "image"`) avec deux colonnes compagnes, `<champ>_128` (vignette
  128 px, JPEG ou PNG, `LargeBinary` privée et chargée à la demande) et `<champ>_128_version`
  (empreinte, 12 caractères, champ de support publié `hidden`) — posées par `Base.__init_subclass__`
  et par `apply_extension` (champ ajouté par un module) ; calcul à l'enregistrement par un écouteur
  `before_flush`, qui recalcule aussi une valeur envoyée par un client ; `backfill_thumbnails` pour les
  bases existantes. `api/generic.py` : `serialize_records` sans colonnes binaires (`binaries=True` pour
  la fiche, `sqla_to_dict`), lecture d'un enregistrement avec `undefer`, schéma de ligne
  `<ressource>_ListRow` pour la route de liste d'un modèle qui a une colonne binaire (sinon la
  validation remettait `photo: null` dans chaque ligne, et une ligne renvoyée telle quelle par
  l'interface aurait effacé la photo) ; `_ListRow` ajouté aux suffixes filtrés par modules inactifs
  (`activation.py`). `api/avatar_endpoints.py` (nouveau) : `GET /api/avatar/{db_slug}/{ressource}/{id}/{champ}?v=`,
  `current_db_user` sans `check_write_token`, une seule requête de lecture filtrée par les droits
  (`load_only`, `undefer`, `lazyload("*")`), `Cache-Control: private, max-age=31536000, immutable` avec
  l'empreinte courante, `private, no-cache` sinon, `ETag` et 304, 404 sans distinction.
  `database.py::resolve_database` : base lue dans le paramètre d'adresse `db_slug` quand la route en a
  un. `data_exchange/fields.py` : colonnes compagnes jamais échangées (marqueur `thumbnail_of`).
  Migration `base_school` 1.11.0 (`post_photo_thumbnails.py`), manifeste monté après l'écriture du
  script. Pillow déclarée en dépendance directe (`requirements.in` ; `requirements.txt` : seul le
  commentaire `# via` change, version et empreintes identiques).
- **Front :** `utils/avatarUrl.ts` (nouveau : adresse depuis la ligne, base de l'onglet, `null` sans
  photo) ; `RecordAvatar.vue` : prop `src` au lieu de la valeur binaire, `<img loading="lazy"
  decoding="async">`, initiales si la vignette ne se charge pas ; `SearchableSelect.vue`
  (`many2one_avatar`) et `SearchableMultiSelect.vue` (`many2many_tags_avatar`) : vignette par
  l'adresse, d'après l'empreinte de l'option ; `GenericListRow.vue` : colonne photo d'une liste par
  l'adresse (ressource de la liste ajoutée au contexte des lignes, `resourceKey`) ; `GenericForm.vue` :
  une fiche ouverte sur une ligne de liste lit les champs binaires absents sur l'enregistrement, comme
  état enregistré (ni onchange, ni « Modifié »), et ne les envoie jamais tant qu'elle ne les a pas.
- **Tests :** back, `test_avatar.py` (31 : vignette — taille, proportions, transparence, images
  illisibles, empreinte ; calcul à la création, à la modification, à l'effacement, empreinte
  falsifiée recalculée ; colonnes chargées à la demande ; liste sans photo et fiche avec, photo lue
  avec la ligne en une requête ; schémas publiés `ReadPayload`/`ListRow`/`ListResponse` ; colonnes
  jamais échangées ; route : cache `immutable` avec la bonne empreinte, `no-cache` sinon, 304, 404 dans
  cinq cas, droits d'une lecture ordinaire — sans droit, hors règle, dans la règle —, une seule lecture
  de la table et sans la photo ; base dans l'adresse ; route authentifiée ; migration et rejeu ;
  migration qui couvre tous les modèles à photo) ; `test_query_budgets.py` : taille des listes
  `teachers`, `students`, `non_teaching_staffs` avec des photos (16 octets au plus par ligne, même
  nombre de requêtes, aucun `data_base64`) et requêtes d'un avatar avec la vraie authentification
  (8) ; `test_relation_names.py` adapté (la liste diffère de la fiche par la seule photo). Front :
  `RecordAvatar.test.ts` (réécrit, 4), `utils/avatarUrl.test.ts` (3), `widgets/avatarWidgets.test.ts`
  (2, composants réels : valeur, options et étiquettes, jamais d'adresse `data:`),
  `GenericForm.binaryFields.test.ts` (3), `GenericList.subListOptions.test.ts` adapté.
  Pytest ciblé (avatar, budgets, échange, capacités, plafonds d'envoi, générique, API, enseignants,
  duplication, modules — montée de version, mécanisme, activation —, schéma, garde des routes, listes
  restreintes, préchargement, noms des liens, audit, architecture, droits, contexte des journaux,
  authentification) : **433 réussis, 1 ignoré**, puis `test_relation_names.py` corrigé : 17 réussis ;
  `base_school_french` + `timetable_preparation` : **329 réussis** ; `test_i18n.py` : 26 réussis
  (catalogue du socle : « Aucune image. », « Vignette », « Version de la vignette » traduits). **Vitest : 864 réussis, 140
  fichiers ; typecheck OK.** Cliquet : ruff 1 150, mypy 203, ESLint 1 449 (inchangés).
- **Documentation :** `architecture.md` § 15.AR (nouveau), § 15.Q (renvoi), § 16.A (base dans
  l'adresse).
- **Écarts et restes :**
  - **route allégée, pas affranchie du contexte de l'utilisateur** : elle ne fait plus que 8 requêtes
    (12 pour une lecture ordinaire), mais garde la résolution de l'identité et des droits — la
    contourner reviendrait à réécrire le moteur de droits pour cette seule route ; le cache du
    navigateur ne fait payer ce coût qu'une fois par photo et par navigateur ;
  - adresse `/api/avatar/{base}/{ressource}/{id}/{champ}` (le champ dans le chemin, l'audit
    suggérait `…/{id}?v=`) : une ressource pourrait avoir plusieurs images ;
  - sans droit de lecture sur la ressource, la route répond 404 et non 403 : `CRUDMixin.read` ne
    trouve rien (filtre `false()`), comme pour une fiche hors règle ;
  - un avatar dont la valeur n'est pas parmi les options (hors domaine, liste restreinte) montre les
    initiales : `relation_names` ne porte que le nom, pas l'empreinte ;
  - un champ binaire non image n'a pas d'empreinte : son badge « Fichier » de cellule de liste ne voit
    le fichier que dans une ligne complétée par la fiche — aucun modèle persistant n'en a aujourd'hui ;
  - `photo_diffusion_authorized` (« Autorisation de diffuser la photo ») n'est pas consulté par la
    route : la photo s'affiche dans l'application comme avant, à qui peut lire la fiche ;
  - **non vérifié dans le navigateur** (machine à ménager) : couvert par les tests et la mesure par
    `TestClient` ; `test_spa_bundle_e2e.py` non lancé ; suite complète du back non lancée (consigne).

### 14. SEP-6 points 1 à 3 (textes traduits, classes sémantiques, `warnings_html`), GEN-6 points 1 et 5 (`PeriodTransitionManager`, `GenericPivot`) — vague 1 — fait

- **SEP-6 point 1 — textes traduits.** Passés par `_()`, `N_()` ou `ngettext()` (textes français
  inchangés, pluriels convertis gardant « (s) ») : le HTML des assistants `eleves_import`,
  `eleves_export` (et les motifs d'exclusion de `models/eleves_export.py`), `sts_import`, `sts_export`,
  `specialty_group_generation`, `student_class_assignment`, `teacher_assignment`, `course_generation`,
  `grid_settings`, `omogen_settings` ; les messages de l'audit STS-web (`timetable_french/models/sts_audit.py` :
  messages des contrôles, gravités, lignes « … et N autres ») ; les avertissements des calculs de
  `specialty_group_generation`, `student_class_assignment` et `teacher_assignment_solver` ; les libellés
  de bouton (`submitLabel`) de tous les assistants, dont « Lancer la simulation » et « Générer
  l'aperçu » ; « Résolution annulée. » ; « Élément N de X supprimé avec succès. » (`generic.py`) ; le
  libellé par défaut du fournisseur « Compte local » (`config.py`, traduit à la sortie par
  `/api/auth/providers`). La liste d'impact d'une suppression (« Sans Prof », « Créneau Inconnu »…)
  n'existe plus : SEP-4 l'a remplacée (entrée 8). **Défaut trouvé en chemin** : `submitLabel` n'était pas
  dans `DISPLAY_KEYS` — même `N_("Suivant")` du socle n'était jamais traduit à la sortie ; ajouté, avec
  `selectionLabel` (GEN-6 point 5). Coquille corrigée : « débuteront» + « lorsque » collés dans le texte
  OMOGEN. Catalogues relevés (`python -m backend.app.core.i18n extract`, `npm run i18n:extract`) et
  traduits en anglais (environ 180 textes serveur, 2 interface) ; `stats` : tous les `.po` à 100 %.
  **Test** `backend/tests/test_untranslated_texts.py` (arbre syntaxique) : refuse une chaîne non
  traduite (1) dans les clés `label`, `title`, `submitLabel`, `help`, `message`, y compris en argument
  positionnel d'une fonction du même fichier dont le paramètre porte ce nom (`_anomalie(…, message)`),
  (2) dans une fonction qui produit un champ `*_html`, (3) dans un fragment HTML porteur de texte
  (constantes de module comprises) ; exceptions : `demo/`, `core/i18n/`, `core/init_db.py`,
  `compare_solver_engines.py` (argparse), manifestes et `__main__.py`, plus deux exceptions motivées
  (`ALLOWED` : unité « {} min » évaluée au chargement, code technique `SPEC_{}`), elles-mêmes vérifiées.
- **SEP-6 point 2 — classes sémantiques.** `sk-callout is-info | is-warning | is-danger | is-success`
  et `sk-danger-text`, définies une seule fois dans `GenericForm.vue` (`.form-html-content`), aux jetons
  `--color-<kind>` / `-bg` (thème sombre compris). Les huit styles en ligne (bleu `#3B82F6`/`#EFF6FF`,
  rouges et orangés) d'`eleves_export`, `eleves_import`, `sts_import`, `sts_export` remplacés : encadrés
  d'information des quatre assistants « Fonction expérimentale », encadré de danger / d'avertissement
  de l'audit STS, `sk-danger-text` pour « Génération impossible », encadré d'avertissement pour les deux
  fichiers SIECLE de dates différentes. **Bogue `wizard-danger-text`** (grille horaire, sans style) :
  devenu `sk-danger-text` ; « Aucun cours ne sera dépositionné » n'est plus marqué comme une alerte.
- **SEP-6 point 3 — `warnings_html`.** `core/html_text.py::warnings_html(messages)` (pluriel traduit,
  encadré d'avertissement, messages échappés) et `callout_html(kind, body_html)` ; les trois
  `_render_warnings_html` supprimées (`teacher_assignment` lui passe `[w["message"] for w in …]`).
  Règle d'échappement précisée dans le module : un texte traduit est du HTML de confiance, les valeurs
  qu'on lui passe passent par `esc()`.
- **GEN-6 point 1 — `PeriodTransitionManager`.** **Bogue probable vérifié** sur une copie de la base de
  démonstration (`timetable.db` copiée dans le dossier temporaire) : un type « Trimestre essai » avec
  `P1` pour le collège, puis `P1` pour le lycée → `IntegrityError: UNIQUE constraint failed:
  periods.code` ; après migration de la copie, les deux passent. Corrigé : index unique
  `uq_periods_type_school_code` (type, établissement, code), migration `base_school` 1.12.0
  (`pre_period_code_unique_per_calendar.py`, écrite avant de monter le manifeste) qui retire l'ancien
  index unique ; l'ajout automatique du schéma crée les deux nouveaux index ; rejeu sans effet.
  **Règles au serveur** (`models/period.py`) : `@constrains` de `Period` (dates dans l'ordre, continuité,
  bornes de la rentrée à la sortie quand la fiche les porte), contrôle du reste du calendrier à la
  suppression (sauf cascade), et `@constrains` de `School` qui recale première et dernière période
  quand la rentrée ou la sortie change. **`PeriodType.set_calendar(school_id, periods)`** : supprime,
  modifie, crée, contrôle une fois à la fin (contrôle suspendu par `period_calendar_batch`), une
  transaction par la route d'appel de méthode ; droit de lecture sur le type, droits des périodes pour
  chaque écriture. **Composant** : un seul appel au lieu de N, brouillon sur une copie des lignes du cache
  (il modifiait les lignes du cache partagé en place), `alert()` remplacés par les notifications de
  l'application ; reste spécialisé, sa déclaration comme panneau de module attend MOD-2.
- **GEN-6 point 5 — `GenericPivot`.** `selectedServiceIds` → `selectedRecordIds` ; compteur neutre
  « %{count} ligne sélectionnée / lignes sélectionnées », ou `pivotConfig.selectionLabel` (clé traduite,
  `%{count}` remplacé) — posé à « Services sélectionnés : %{count} » sur les trois tableaux de services
  de `timetable_preparation/ui.json`, qui gardent ainsi leur texte.
- **Tests adaptés** (données devenues invalides au regard de la règle des périodes) :
  `test_composition_mode.py` (N périodes identiques → consécutives), `test_period_masks.py` (le S1 du
  lycée appartient au second établissement, comme dans la vraie cité scolaire), `test_alternation.py` et
  `test_sts_export.py` (périodes isolées ou hors année posées sous `period_calendar_batch`, motif écrit),
  `test_teacher_assignment_html_escaping.py` (passe par `rpc_simulate`, donc par `warnings_html`).
- **Tests et résultats.** Nouveaux : `test_untranslated_texts.py` (16), `test_period_calendar.py` (28 :
  code par calendrier, règles, suppression et cascade, `set_calendar` direct et par la route — refus
  400 sans écriture partielle —, dates de l'établissement, migration et rejeu),
  `test_wizard_html_escaping.py` étendu (`warnings_html`, `callout_html`, plus aucun style en ligne ni
  `wizard-danger-text` dans le Python, classes définies une fois côté front), `PeriodTransitionManager.test.ts`
  (3), `GenericPivot.selection.test.ts` (2). Pytest ciblé : i18n, textes non traduits, périodes, échappement,
  grille horaire, alternances, modes de composition, modules `base_school_french`, `timetable_french`,
  `timetable_preparation`, masques de périodes, sessions système, architecture : **632 réussis** ; puis
  montée de modules, avatars, API, copie, aménagements, impact de suppression, affectation des
  enseignants : **249 réussis** ; mécanisme des modules, authentification : réussis ; trois tests du
  solveur sur les périodes (`-k`) : 3 réussis. **Vitest : 869 réussis, 142 fichiers ; typecheck OK.**
  Cliquet : ruff 1 138 (référence resserrée de 1 150), mypy 203, ESLint 1 445 (resserrée de 1 449), knip 0.
- **Documentation :** `architecture.md` § 10.E (nouveau : calendrier des périodes), § 15 « Encadré
  sémantique », § 15.L `GenericPivot` (`selectionLabel`), § 28.L « Textes non traduits » ; `spec.md`
  « 14. Period » (code unique par calendrier) et « 14bis. PeriodType » (règles tenues par le serveur,
  enregistrement en une fois, dates de l'établissement).
- **Écarts et restes :**
  - contrôle **immédiat** et non à la validation de la transaction : `get_db` valide après l'envoi de la
    réponse, une erreur à ce moment donnerait une réponse 200 sur une écriture annulée (essai fait) ;
    conséquence assumée et documentée : un calendrier de plusieurs périodes ne s'importe pas ligne à
    ligne, il se saisit à l'écran (ou par `set_calendar`) ;
  - index unique plutôt que `UniqueConstraint` (l'ajout automatique du schéma ne crée que des index) ;
  - le texte du bouton « Enregistré avec succès ! » devient « Calendrier des périodes enregistré. » ;
  - `init_demo.py` garde ses codes `S1_CLG`/`S1_LYC` (insertion SQL brute, rien ne l'oblige à changer) ;
  - « (s) » gardés dans les pluriels convertis (règle d'isofonctionnalité, § 28.L) ; les traductions
    anglaises, faites à la main pour ce lot, attendent la relecture humaine comme les autres ;
  - les textes français des `raise ValueError(...)` déjà non traduits ailleurs ne sont pas couverts par
    le test (hors des trois règles) — l'enveloppe d'erreur de SEP-6 point 4 (vague 2) les reprendra ;
  - **non vérifié dans le navigateur** (machine à ménager : ni serveur ni Vite lancés) ; suite complète
    du back non lancée (consigne), ni PostgreSQL.

### 15. Fin de la vague 1 : SEC-5 points 4 et 8, TRANS-2 points 2 et 3 (dérives), MOD-3, SEP-1 (double réservation des salles) — fait

- **SEC-5 point 4 — HSTS, CSP, police de mesure.** `core/security_headers.py` pose
  `Strict-Transport-Security: max-age=31536000` sur toutes les réponses (IHM comprise) quand
  `server.public_base_url` est en `https` (`hsts_enabled`, même source que `cookies_secure`), jamais en
  développement. `deploy/reverse-proxy/Caddyfile.example` le pose aussi, bloc `header { … defer }`
  (remplace la valeur du backend au lieu de la doubler ; configuration validée par `caddy validate`,
  `caddy adapt` montre `deferred: true`) ; variante nginx en commentaire (`proxy_hide_header` +
  `add_header … always`). `spa.py::UI_CSP` : `fonts.googleapis.com` et `fonts.gstatic.com` retirés.
  `App.vue` : la mesure des colonnes passe par `utils/measureText.ts`, qui lit la pile de polices dans
  `--font-sans` (repli Inter) au lieu de nommer « Outfit ».
- **SEC-5 point 8 — journaux.** `core/log_privacy.py::identifier_fingerprint` : HMAC-SHA256 de
  l'identifiant normalisé avec `instance_secret_key()`, 8 caractères hexadécimaux. Utilisé dans
  `auth_endpoints.py` (échec de connexion locale, demande de réinitialisation, échec d'envoi du
  courriel) et `instance_endpoints.py` (échec d'envoi du courriel à l'administrateur d'une nouvelle
  base) ; `desktop/…/first_run.py` n'écrit plus l'adresse du compte créé. Aucun autre journal n'écrit
  d'identifiant (`git grep` des appels `logger.*` : l'assistant journalise l'utilisateur par son numéro).
  Format : « … (empreinte de l'identifiant : 3fa9c21b) ». Filtres fail2ban
  `skolastix-local-login.conf` et `skolastix-password-reset.conf` : acceptent le nouveau et l'ancien
  format ; exemples de ligne mis à jour. **Durée de conservation : six mois** — `deploy/deb/logrotate`
  passe de `rotate 8` à `rotate 26` (hebdomadaire), même règle dans le commentaire de
  `deploy/systemd/skolastix.service.example`, fourchette CNIL (six mois à un an) citée.
- **SEC-5 point 8 — assistant IA.** Minimisation dans `frontend/src/modules/llm_base/tools/generic.ts`
  (seul endroit qui lit des enregistrements arbitraires ; `get_timetable`, `find_free_rooms`, le score et
  l'aide au placement ne renvoient déjà que des noms, créneaux et chiffres) : **`get_record` sans
  `fields` renvoyait tous les champs, données personnelles comprises** — il applique maintenant la même
  exclusion que `search_records` ; liste `PERSONAL_FIELD` étendue (`mobile`, `parent`, `guardian`,
  `legal_`, `accompaniment` — projets PAP/PPS/PAI, données de santé —, `exit_`, `last_year_`) ; chaque
  résultat signale au modèle `omitted_personal_fields`, qu'il peut demander par `fields`. Information
  des utilisateurs : paragraphe dans le panneau avant la première question (avec le nom du
  fournisseur) et mention dans la dernière ligne du panneau (« questions et données consultées
  transmises au fournisseur ») ; catalogue anglais relevé et traduit ; guide du chef d'établissement
  § 13 « Confidentialité ». **Registre RGPD** : `superadmin_doc.md` § 4, deux tableaux (journaux de
  sécurité des accès ; assistant IA avec Albert/DINUM comme sous-traitant, article 28) ; § 10 « Durée de
  conservation des journaux » ; § 11 « Données transmises au fournisseur » ; checklist complétée.
- **TRANS-2 point 2 — médias.** Vérifié : la capture brute (`temp_video/*.webm`) et la vidéo finale
  sont produites par `generate_demo_edgetts.py` (mode capture complète ; la sortie s'appelle
  désormais `DEMO_SKOLASTIX_EDGETTS_*.mp4`). Supprimées de l'arbre de travail **sans toucher à l'index**,
  avec `last_meta_edgetts.json` (état de la dernière capture, qui pointait vers la vidéo supprimée, chemin
  absolu compris) ; `.gitignore` : `temp_video/`, `last_meta_edgetts.json`, `DEMO_*.mp4`. Publication de
  la vidéo finale documentée dans le docstring du script (pièce jointe de version GitHub,
  `gh release upload`). Ni `oxipng` ni `pngquant` installés : **`tools/media/compress_png.py`**
  (Pillow) — palette de 256 couleurs, coupe médiane + k-moyennes, sans tramage, gardée seulement si
  PSNR ≥ 40 dB, ≤ 0,1 % de pixels écartés de plus de 32/255, gain ≥ 20 %. Essais écartés à l'œil
  (comparaisons côte à côte) : `FASTOCTREE` (37 dB, ombres des cartes effacées), coupe médiane seule
  (40,7 dB mais pastilles rouges et liens bleus assombris). Passe initiale : les **20 PNG suivis de
  plus de 500 Ko**, 10,2 Mo de moins (PSNR 42,5 à 49,6 dB) ; les 3 de `specs/proposition_pre_rentree/`
  laissés de côté (dossier d'une autre session) ; les 3 figures de `specs/audit_architecture/` aussi
  compressées en essayant l'appel depuis Node (0,3 Mo). Scripts de capture adaptés :
  `tools/media/compress_png.mjs` (n'échoue jamais : sans `backend/.venv`, avertissement),
  appelé par `frontend/scripts/doc-screenshots/lib.mjs::capture` et par les 9 `capture.mjs` de
  `specs/audit_architecture/` et `specs/archive/*/` (pas ceux de `proposition_pre_rentree/` ni de
  `reflexion_annees_versions_edt_quotidien/`, autres sessions). **Git LFS non ajouté** : une règle sur
  `*.png` toucherait les 136 images existantes, une règle sur les vidéos ne servirait à rien (ignorées) ;
  démarche documentée (`architecture.md` § 27.L). Historique **non réécrit**.
- **TRANS-2 point 3 — dérives.** `architecture.md` § 5.B : les routes réelles (`GET` liste et lecture,
  `POST`, `PATCH /{id}`, `DELETE /{id}`, routes annexes), plus de `PUT` ; « `trmd_syntheses` est le seul
  `TransientModel` » remplacé par une formulation sans nombre. § 18.D : vérifié, déjà corrigé (« Historique :
  la route supprimée », le front l'utilisait depuis le 2026-12-23).
- **MOD-3 — registre unique des moteurs.** `engine_protocol.py` : `EngineName =
  Literal["solverforge", "timefold"]`, `register_engine(domain, name, ref, requires=())`,
  `resolve_engine(domain, engine_name=None)` (lit `solver_config.engine` à chaque appel, charge le module
  au premier usage), `missing_requirements`, `assert_engine_available`, `EngineUnavailableError`
  (sous-classe de `NotImplementedError`, appelants inchangés) ; `lazy_engine` et l'ancien
  `resolve_engine(registry, name)` supprimés. Chaque moteur s'inscrit dans le `__init__.py` de son
  paquet, pour COURSE_PLACEMENT et CLASSROOM_ASSIGNMENT (`requires` : `klepsydrix_solver_py`,
  `timefold.solver`) ; `models/__init__.py` importe chaque sous-paquet `*_engine/` trouvé (Timefold,
  absent du `.deb` et de la distribution Windows, n'y est simplement pas inscrit). Les quatre
  dictionnaires `_ENGINES` / `_COURSE_PLACEMENT_ENGINES` / `_CLASSROOM_ASSIGNMENT_ENGINES` et la constante
  `SOLVER_ENGINE` ont disparu. `SolverConfig.engine` : `EngineName` (`str` auparavant) → valeur inconnue
  refusée à la lecture d'`instance.yaml`. `assert_consistent_solver_configuration` (site et exécuteur
  séparé) appelle `assert_engine_available` : moteur inscrit pour chaque domaine et installé, cherché par
  `find_spec` sans rien charger (vérifié dans un processus neuf : ni `timefold` ni `jpype` dans
  `sys.modules`). Le JDK n'est pas vérifié (il faudrait démarrer la JVM). Java non touché.
- **SEP-1 — double réservation des salles.** Test écrit d'abord : **le contrôle manquait** pour une
  salle-feuille ajoutée seule à un cours placé (`POST /api/generic/course_classroom_requirements` →
  200, double réservation enregistrée ; le commentaire de `test_wasm_score_parity.py` le disait déjà).
  Par la fiche du cours (`classroom_requirement_ids`), `validate_placement_conflicts` refusait déjà
  (400 par l'API générique). Ajouté : `CourseClassroomRequirement._check_room_not_double_booked`
  (`@constrains('course_id', 'classroom_id')`), même requête `_conflict_query_builder` restreinte à la
  salle, même `PlacementConflictError`. Exclus : groupe de salles, cours non placé, ligne écrite par un
  calcul — attribut transitoire `_solver_result`, posé par `write_back_classroom_assignment_requirements`
  (le contrôle à l'enregistrement d'un calcul est **écarté**, SEP-1), jamais accepté de l'API (vérifié).
  Quatre fixtures de tests qui fabriquaient volontairement une double réservation pour tester le score
  passent `_solver_result` ; deux autres (semaines A/B, périodes disjointes) passent sans, ce qui
  vérifie au passage l'orthogonalité.
- **Tests et résultats.** Nouveaux : `test_security_headers.py::test_hsts_only_when_…`,
  `test_spa_and_lazy_engines.py` (CSP sans tiers ; registre : résolution paresseuse, inscription des
  moteurs sans charger Timefold en processus neuf, refus des noms inconnus et des conflits),
  `test_fail2ban_filter_contracts.py` (`TestNoIdentifierInSecurityLogs` : 3 ; nouveaux et anciens
  formats acceptés par les filtres), `test_solver_config.py::TestEngineCheckedAtStartup` (4),
  `test_compress_png_tool.py` (4), `test_api.py::test_room_*` (5), `measureText.test.ts` (3),
  `generic.test.ts` (minimisation, 1). Pytest ciblé : en-têtes, SPA et moteurs, fail2ban, authentification,
  réinitialisation, console d'instance, journaux, clé secrète, démarrage, configuration du solveur,
  exécuteur, `llm_base`, outil PNG : **280 réussis** ; `test_api.py`, fermeture des salles, modes de
  composition, copie, impact de suppression, budgets de requêtes, noms des relations, parité du score
  WASM, périmètre de placement, masques de périodes : **286 réussis** (après correction de la fixture de
  parité) ; `test_solver.py` + sites : 263 réussis, puis les 3 échecs liés aux fixtures corrigés (7
  réussis en relance ciblée) ; **1 échec préexistant sans rapport** :
  `test_solverforge_handles_the_real_demo_dataset_without_crashing` lit la vraie `timetable.db`, qui n'a
  pas la colonne `teachers.photo_128_version` (base de démo antérieure à FRONT-7, à régénérer par
  `init_demo`) ; textes non traduits, architecture, i18n, mécanisme des modules : réussis ;
  `desktop/tests/test_first_run.py` : réussi. **Vitest : 873 réussis, 143 fichiers ; typecheck OK.**
  Cliquet : ruff 1 138, mypy 203, ESLint 1 445, knip 0 (inchangés).
- **Documentation :** `architecture.md` § 5.B (dérives), § 15 O bis (salle ajoutée seule), § 24.G
  (nouveau : HSTS, CSP, empreinte, minimisation), § 26.A et § 26.B (registre unique), § 26.C, § 27.L
  (nouveau : médias) ; `spec.md` BR-001 (saisie manuelle d'une salle) ; `audit_architecture.md` SEP-1
  (vérification notée) ; `superadmin_doc.md` §§ 4, 10, 11 et tableau des erreurs (moteur refusé au
  démarrage, faute de frappe) ; `chef_etablissement_doc.md` § 13 ; `instance.example.yaml`
  (`engine`) ; `requirements.in` (commentaire).
- **Écarts et restes :**
  - durée de conservation fixée à six mois (choix dans la fourchette CNIL, à confirmer par
    l'utilisateur) ; une instance `.deb` déjà installée garde son `logrotate` (fichier de configuration
    conservé par `dpkg`), noté dans le guide ;
  - le registre RGPD est une base à adapter par chaque établissement et son DPD, pas une validation
    juridique ; « Albert : pas de conservation des contenus » reprend ce que disaient déjà les guides ;
  - liste des champs personnels par **préfixe de nom** (mécanisme existant étendu), pas par une
    déclaration dans les modèles : un futur champ personnel mal nommé passerait ; une marque
    `info={"personal": True}` publiée par le schéma serait plus sûre (vague 2, avec GEN-4) ;
  - les PNG recompressés ajoutent leurs nouvelles versions à l'historique (les anciennes y restent) :
    le gain porte sur l'arbre et les clones futurs superficiels, pas sur `.git` ;
  - `last_meta_edgetts.json` supprimé en plus des deux vidéos (état périmé de la capture) ;
  - le contrôle de salle ne couvre que les salles-feuilles d'un cours placé, comme
    `validate_placement_conflicts` ; un conflit **déjà en base** (créé avant ce contrôle) n'est pas
    signalé tant qu'on ne retouche pas la ligne (le score le montre) ;
  - **non vérifié dans le navigateur** (machine à ménager) : panneau de l'assistant, mesure des colonnes ;
    suite complète du back non lancée (consigne), ni PostgreSQL ; Caddy validé mais pas servi.

### Clôture de la vague 1 — 2026-12-30

Suites complètes après l'entrée 15, sur le commit `74307f1` (base de démo mise à niveau au
préalable par `ensure_database_ready`, avec sauvegarde) :

- back : `pytest` — 2 540 réussis, 3 ignorés, en 9 min 33 ;
- front : `vitest run` — 873 réussis, 143 fichiers ; `npm run typecheck` sans erreur.


### 16. SEP-5 temps 1 (côté serveur), BACK-2, GEN-6 point 3 (mixin `HasResourceConstraint`) — vague 2 — fait

- **Projection `?fields=`** (`core/api/generic.py` : `requested_fields`, `serialization_loader_options`,
  `serialize_records(…, fields=…)`, `_record_to_dict`) sur la liste et la lecture : seuls les champs
  demandés sont sérialisés, un champ calculé non demandé n'est pas évalué, une collection non demandée
  n'est pas chargée ; `id` et `relation_names` (des seuls liens demandés, `attach_relation_names(…,
  fields=…)`) toujours fournis ; nom inconnu → 400. Réponse projetée encodée sans le schéma complet
  (`_projected_response`), qui exigerait les champs obligatoires et remettrait les autres à `null` ;
  sans `fields`, réponse inchangée (vérifié à l'octet sur la base de démo, 8 listes).
- **Projection nommée** `?projection=<nom>` (`_projections` du modèle) ; `Course._projections["grid"]`,
  projection légère de la grille (27 champs : placement, durée, semaines, périodes, ressources,
  statut, nom). 827 cours : 3,6 Mo → 680 ko, 74 → 48 requêtes. Non utilisée par le front (étape
  suivante).
- **Champs calculés par lot et dépendances** (`core/models/base.py`) : `@exposed(depends=…)` (chemins
  des relations lues, chargées en lot avec la page ; un champ lié dépend de sa relation, le nom de
  `display_name_depends`) et `@exposed(batch="_methode")` (méthode de classe `(cls, db, records,
  fields) → {champ: {id: valeur}}`, appelée une fois par page par `serialize_records` ; la propriété
  appelle la même méthode pour son seul enregistrement, `batch_value`). Appliqués : `Course.student_ids`
  et `student_previews` (`_compute_rosters` sur `student_timetable.effective_rosters`, calcul unique
  partagé ; `effective_roster` en est le cas d'un cours), `Course.course_constraint_ids`,
  `Division.total_computed_student_count` et `MefDivision.computed_student_count` (une requête
  groupée) ; `depends` sur les heures enseignées des professeurs, les durées pondérées, la pondération
  hétérogène, « remonté vers STS », les salles à attribuer d'un cours, `classroom_is_group`,
  `criterion_city_id` ; `active_adjustments` charge aussi cours, périodes et créneau de ses lignes.
  Pas de cache maison (écarté).
- **`name_search`** : `GET /api/generic/{ressource}/name_search?q=&limit=&domain=` → `[[id, nom]]`,
  mot à mot dans `_rec_names_search` (à défaut `name` ; sinon filtre Python sur `display_name`),
  `domain` JSON compilé comme les droits, filtre de lecture ordinaire, nom lu par `_read_names`.
  Déclarée avant `/{id}`, absente des ressources virtuelles.
- **GEN-6 point 3 — `HasResourceConstraint`** (`timetable_base/models/constraint.py`) : relation
  `constraint_record` (`viewonly`, `uselist=False`, jointure sur type et identifiant), champs liés
  générés à partir des colonnes de `ResourceConstraint` marquées `info["resources"]` (libellé propre
  dans `info["related_info"]` ; clés non publiées), `_ensure_constraint_record`, suppression de la
  ligne avec la ressource (écouteur `after_delete`). Le mixin pose ses membres sur la classe de
  l'extension (`__init_subclass__`), une extension n'apportant au modèle que son propre `__dict__`.
  `TeacherTimetable` et `DivisionTimetable` en héritent (18 et 14 champs). Schémas publiés
  (lecture, création, modification de `teachers`, `divisions`, `resource_constraints`) identiques à
  avant, ordre compris (comparés). **Risque de l'audit vérifié** : ligne orpheline, et SQLite réattribue
  l'identifiant le plus haut — le nouvel enseignant héritait des contraintes (test ; contre-épreuve :
  sans l'écouteur, le test échoue). Migration `timetable_base` 1.12.0
  (`post_delete_orphan_resource_constraints`) : orphelines et doublons retirés (la plus ancienne
  gardée). La base de démo n'a aucune ligne de contraintes (vérifié). En passant :
  `_required_relation_keys` ne retient plus que les vrais many2one ; l'import générique type
  désormais les champs liés des contraintes (la relation est connue de l'ORM).
- **Mesures** (copie de la base de démo, administrateur de test, à chaud ; avant = commit `7453cfe`
  dans un arbre de travail séparé, sur une seconde copie) :

  | Liste | Avant | Après |
  |---|---|---|
  | `courses`, page 1 (500) | 3 854 requêtes, 1,27 s | 58, 0,19 s |
  | `courses`, page 2 (327 ; audit 2 368 / 15 s) | 2 374, 1,01 s | 57, 0,15 s |
  | `teachers` (89 ; audit 3 292) | 3 291, 0,55 s | 40, 0,07 s |
  | `divisions` (33) | 544, 0,15 s | 43, 0,09 s |
  | `students`, pages 1 et 2 | 682 et 489 | 183 et 35 |
  | `mef_divisions` (41) | 109 | 23 |

  Réponses identiques à l'octet avant et après. `name_search` : 17 requêtes pour 20 noms.
- **Budgets** (`test_query_budgets.py`) : toutes les listes à 0,5 par unité ; `teachers` 31 + 0
  (avant 28 + 51), `courses` 50 + 0 (45 + 42), `divisions` 26 + 0 (25 + 15),
  `course_classroom_requirements` 19 + 0 (18 + 2), nouvelle route `courses?projection=grid` 34 + 0 ;
  score 48 et problème 55 (bornes 51 et 58). Contre-épreuve : calcul par lot désactivé → `courses`
  « par unité 50 », `divisions` « par unité 1 », échec.
- **Tests :** nouveau `backend/tests/test_generic_projection.py` (22 : projection, champs non évalués,
  projection complète = liste sans projection, lecture projetée, refus, grille, filtres ; valeurs par
  lot = valeurs d'un enregistrement isolé, méthode appelée une fois par page, effectifs ;
  `name_search` mot à mot, `limit`, `domain`, modèle sans colonne de nom, droits ; mixin : champs
  générés, ligne créée à l'écriture et lue en lot, supprimée avec l'enseignant et la classe, non
  héritée, migration). `test_relation_names.py` : l'espion d'`attach_relation_names` relaie les
  arguments nommés ; `test_related_field_types.py` : commentaire (la cible se lit désormais par la
  relation). Résultats (pytest ciblé, un lot à la fois) : projection, noms des liens, coût des listes,
  budgets, listes restreintes, aménagements, `test_api.py`, types des champs liés, i18n, droits :
  **286 réussis** ; avatars, duplication, import/export (4 fichiers), impact des suppressions, noms
  d'usage, modèles d'export, identifiants externes, `test_generic.py`, demi-pension, règles de lecture
  de l'ORM, texte mis en forme, sites, résumé des contraintes, comptes, activation des modules :
  **334 réussis, 1 ignoré** ; `timetable_preparation`, `timetable_french`, `base_school_french`,
  `base_school` : **390 réussis** ; `timetable_solver` (collecte demi-pension et sites, qualité,
  parité du score WASM, périmètre, masques de périodes, règles des deux moteurs) : **126 réussis** ;
  `test_solver.py` et moteurs demi-pension et sites : **294 réussis** (dont le test sur la vraie base
  de démo, en échec à l'entrée 15) ; i18n, textes non traduits, architecture, mécanisme et mise à
  niveau des modules : 131 réussis + catalogue relancé après extraction, réussi. Front non touché :
  vitest et typecheck non relancés (aucun contrat changé sans `fields`). Cliquet : ruff 1 131
  (référence resserrée de 1 138), mypy 203 (= référence), ESLint 1 445 et knip 0 (inchangés).
- **Documentation :** `architecture.md` nouveau § 5.H, § 9.L (bornes), § 18.D (projection,
  `name_search`), § 18.M (coût d'une liste, champ lié, préchargement) ; `audit_architecture.md` GEN-6
  point 3 (vérification notée) ; catalogue anglais du socle (4 messages).
- **Écarts et restes :**
  - **front non touché** : `fields=`, `projection=grid` et `name_search` ne sont pas encore utilisés
    (étape suivante : FRONT-1, fin de l'invalidation forcée) ;
  - `Student.unaccompanied_courses` et les heures accompagnées restent calculés élève par élève (une
    quarantaine de requêtes par élève accompagné, deux dans la base de démo : 183 requêtes pour la
    page 1 des élèves) ; la projection les évite dans une liste qui ne les affiche pas ;
  - la projection `grid` est une liste explicite : un champ dont la grille a besoin s'y ajoute ;
  - pas de contrainte d'unicité `(resource_type, resource_id)` sur `resource_constraints` (GEN-6
    point 2, unicité déclarative, vague 2) : la migration retire les doublons existants ;
  - une ressource supprimée hors de l'ORM (SQL brut) laisse sa ligne de contraintes ;
  - `name_search` sur un modèle sans colonne de nom lit tous ses enregistrements lisibles (petites
    tables de liaison) ;
  - la mesure passe par l'administrateur de test, pas par la chaîne d'authentification réelle (coût
    fixe de l'ordre de 16 requêtes, voir § 9.N) ; suite complète du back non lancée (consigne).

### 17. SEP-5 temps 1 (côté front), FRONT-1, GEN-2 — vague 2 — fait

- **GEN-2 — service de schéma** (`frontend/src/services/resourceSchema.ts`, nouveau) : `useResourceSchema()`
  et clé d'injection typée `RESOURCE_SCHEMA_KEY` (posée par `App.vue::provideResourceSchema` ; service
  vide hors application) ; fonctions pures `schemaOf`, `nonNullBranch`, `relationTarget`, `jsonTypeOf`,
  `interfaceTypeOf`, `relationFieldsOf` ; `listProperties` (schéma `_ListRow` quand il existe). Plus
  aucune relecture du motif `schemas[`${r}_CreatePayload`]` / `anyOf.find(o => o.resource)` ni
  d'`inject<any>('openApiSpec')` : `App.vue` (6 endroits), `GenericListModal`, `OwnedRelationField`,
  `GenericPivot`, `Many2ManyOrderedList`, `useRelationAutocomplete`, `CoursePopin`,
  `llm_base/tools/generic.ts` (la seconde lecture de `llm_base`, `context.ts`, passait déjà par
  l'hôte). Les trois dérivations de champs (fiche, fenêtre, liste intégrée) passent par
  `interfaceTypeOf` : la fenêtre et la liste intégrée reconnaissent désormais une date facultative, et
  un choix multiple parmi des valeurs fixes y reste multiple (écart assumé, aligné sur la fiche).
- **FRONT-1 — choix par `name_search`** : `fkOptionsCache` (et son abonnement au cache),
  `loadFkOptionsForModel`, `refreshFkOptionsForResource`, `invalidateFkCache`, `ensureResourceOptions`
  supprimés ; les champs de relation n'ont plus d'`options`. `useRelationAutocomplete.ts::useRemoteRelationOptions`
  (rien tant que la liste est fermée ; ouverture sans attendre ; frappe après 250 ms, requête
  précédente annulée ; 9 demandés, 8 montrés, « Rechercher plus… » ; domaine du champ, valeurs choisies
  d'un many2many et fiche elle-même — `excludeValues` — envoyés au serveur), utilisé par
  `SearchableSelect`/`SearchableMultiSelect` quand le registre marque la relation `remote` (aucune
  option fournie) ; les listes fournies (modules, valeurs fixes, `dynamicOptionsFilter`) inchangées.
  `Many2ManyCheckboxes` : `name_search` du domaine résolu (200 au plus). « Rechercher plus… » : lu à
  l'ouverture de la fenêtre (le seul nom sans colonnes d'écran), domaine évalué sur les lignes (prop
  `domain`). Bandeau « lier un élément existant », valeurs d'une relation dans le filtre personnalisé :
  mêmes widgets. `any` du filtre : ressource liée lue une fois, quand le filtre s'applique
  (`loadResourceRecords`) ; « contient le texte » lit `relation_names`.
- **Enregistrements liés par identifiants** (`services/relatedRecords.ts`, nouveau) : toutes les
  demandes d'un tour, une requête par ressource (`?ids=…&fields=display_name,…`, 200 identifiants au
  plus), cache par ressource vidé par `resource:mutated`, réponse périmée ignorée, champs publiés
  seulement. Sert à la couleur des étiquettes, aux vignettes, aux colonnes de `Many2ManyOrderedList`
  (colonnes déclarées et décorations, noms des relations par `relation_names` de la ligne lue), au nom
  des étiquettes d'une relation possédée (absentes de `relation_names`), au nom d'une valeur qu'aucune
  ligne ne porte (assistants, défauts, `list_preview`), au pré-remplissage `prefillFromField` (lu sur
  le seul enregistrement source).
- **Fin de l'invalidation forcée** : `invalidateResourceCache` (invalidation TanStack par préfixe ;
  seules les listes affichées se rechargent).
- **Listes projetées** (`utils/listFields.ts`, nouveau ; `App.vue::listProjection`) : colonnes déclarées
  (visibles ou non) + ce que lisent la configuration, l'état de la liste et le maître d'une liste détail ;
  `GenericList` émet `needed-fields` (colonne montrée, filtre, regroupement, tri, conditions des actions
  du modèle) et l'écran relit avec les champs manquants (clé de cache propre, `placeholderData` pour la
  même ressource). Sans colonnes déclarées : pas de projection. Fiche jamais nourrie d'une ligne projetée
  (`readFullRecords` : ouverture, rafraîchissement, fiche groupée ; une requête `?ids=`, dédoublonnée).
  Grille : `projection=grid` (`GRID_FILTERS.courses`) ; sélecteur d'élèves : quatre champs.
- **Mesures** (copie de la base de démo dans un dossier temporaire, serveur uvicorn lancé sur la copie
  avec le bundle construit — avant : le code du commit `6961397`, après : l'arbre de travail —,
  administrateur local ajouté à la copie et connecté par un vrai cookie, Chromium du système sans tête
  piloté par `playwright-core`, chargement à froid, octets décodés ; un seul serveur à la fois, arrêté
  ensuite ; scripts non versionnés) :

  | Écran | Avant | Après |
  |---|---|---|
  | Cours › Liste : requêtes d'API / octets | 59 / 10,98 Mo | 45 / 6,05 Mo |
  | dont `/api/generic` | 38 / 7,16 Mo | 24 / 2,24 Mo |
  | dont liste des cours (2 pages) | 3,69 Mo | 0,76 Mo |
  | dont ressources liées | 23 entières, élèves deux fois | 3 lectures par identifiants, 2,8 ko |
  | Ouverture d'une fiche de cours | 0 requête | 1 (`?ids=`) |
  | « Matière » : ouverture puis « fran » | préchargée | 2 `name_search`, ≈ 300 octets chacune |
  | Grille : requêtes d'API / octets | 37 / 9,65 Mo | 37 / 5,55 Mo |
  | dont `/api/generic` | 21 / 5,84 Mo | 21 / 1,73 Mo |
  | dont cours / élèves | 3,69 / 1,25 Mo | 0,70 / 0,14 Mo |

  Parcours vérifiés dans ce navigateur, sans erreur de console : liste des cours (noms des matières,
  classes, enseignants, salles requises), fiche ouverte et relue, liste de choix « Matière » (ouverture,
  frappe), fiche groupée sur deux cours, entonnoir « Matière » du filtre personnalisé, assistant
  « Générer les groupes de spécialité » (choix du niveau par `name_search`), grille ; vingt écrans
  visités (dont enseignants, classes, groupes, salles, matières, services, TRMD, élèves, sites,
  périodes, comptes) : lignes affichées, aucun « Élément n° … » de repli, fiche ouverte sur une ligne.
  Le premier passage a trouvé une erreur 400 sur les enseignants (`photo`, absente du schéma de ligne
  `_ListRow`, demandée en projection) : corrigé (`listProperties`).
- **Tests :** front, nouveaux : `services/resourceSchema.test.ts` (7), `services/relatedRecords.test.ts`
  (6), `SearchableSelect.remote.test.ts` (5), `widgets/registry.remote.test.ts` (2),
  `utils/listFields.test.ts` (5), `GenericList.neededFields.test.ts` (1) ; complétés :
  `GenericList.columnFilter.test.ts` (sans options : « contient le texte » par `relation_names`,
  « correspond à » lu une fois au filtre appliqué), `GenericListModal.selection.test.ts` (lecture à
  l'ouverture, seul nom, domaine), `Many2ManyOrderedList.test.ts`, `Many2ManyCheckboxes.test.ts`,
  `OwnedRelationField.test.ts`, `timetable.targeted.test.ts` (projection `grid`) ; schéma fourni par la
  clé typée dans les tests existants. **Vitest : 906 réussis, 149 fichiers ; typecheck OK.**
  Bout en bout du bundle (`SKOLASTIX_E2E_BUNDLE=1 … test_spa_bundle_e2e.py`, bundle neuf, CSP de
  production : condition d'écran sur la fiche d'un élève, relue complète) : **1 réussi**. Back non
  touché : pytest non relancé. Catalogue anglais : 2 textes (« Recherche… », « Valeur de « %{label} » »).
  Cliquet : ruff 1 131, mypy 203 (inchangés), ESLint 1 445 → 1 393 (référence resserrée), knip 0.
- **Documentation :** `architecture.md` § 15.AS (nouveau) ; renvois et corrections : § 5.H (projection
  `grid` et `name_search` utilisés), § 15.J.1 (bandeau « lier »), § 15.T (miroir supprimé), § 15.AO
  (contexte d'un `any`), § 15.AQ, champs techniques (« Créé par »), options des widgets relationnels
  (`domain`, recherche, « Rechercher plus… »).
- **Écarts et restes :**
  - **reste lourd sur Cours › Liste, hors relations** : le module de la grille charge ses données au
    démarrage quel que soit l'écran (cours en projection `grid`, enseignants, salles requises, classes,
    élèves, créneaux…) et le problème du calcul pour le score local (1,1 Mo) ; le schéma (2,5 Mo
    décodés) est gardé par le navigateur (§ 15.AQ) ;
  - **tableau de bord et rubriques guidées du menu** (Pré-rentrée) : leurs tuiles chargent encore cours,
    élèves et services en entier (≈ 7,6 Mo sur une copie de la démo) pour compter en mémoire — c'est le
    `read_group` de SEP-5 temps 2, pas une liste de choix ;
  - « Rechercher plus… » et un sous-filtre « correspond à » lisent encore la ressource entière, mais
    seulement sur un geste de l'utilisateur (temps 2 : pagination au serveur) ;
  - la projection d'une liste repose sur ce que la liste annonce lire : un nouvel usage d'un champ de
    ligne dans `GenericList` doit passer par `listReadFields` ; un champ lu mais non annoncé serait
    vide. Une liste sans colonnes déclarées n'est pas projetée ;
  - une fiche ouverte sur une ligne projetée coûte une requête (≈ 50 ms) ; pendant ce temps, la fiche
    précédente reste affichée ;
  - les avatars d'une liste de choix demandent l'empreinte des vignettes des résultats (une lecture
    par identifiants en plus, seulement pour les widgets avatar) ;
  - `GenericPivot` et les tuiles lisent toujours des ressources entières (hors périmètre de FRONT-1) ;
  - suite complète du back non lancée (back non touché, consigne).

### 18. SEP-5 temps 2 (côté serveur) : `?domain=` et `order=` sur la liste, `read_group`, inventaire des champs calculés — vague 2 — fait

- **Domaine de recherche sur la route de liste** (`?domain=<json>`, `core/api/search.py`,
  `access_control.compile_search_domain`) : même compilateur que les droits, avec une garde
  (`ListDomainGuard`) : champs **publiés filtrables** seulement (capacités relevées sur le schéma de la
  ligne de liste, `register_capabilities`) — un champ privé (`password_hash`), non publié ou calculé
  sans expression SQL est refusé (400) ; une relation traversée (`a.b`, `any`, recherche par nom d'un
  lien) est limitée aux lignes lisibles de la cible. **Constat en chemin** : les règles de lecture de
  l'ORM (`system_mode`, § 18.M) ne filtrent pas les sous-requêtes `EXISTS` (`any`/`has`) — sans la
  garde, un utilisateur qui ne lit pas la matière LATIN trouvait les enseignants de latin par
  `subject_ids any [["code", "=", "LATIN"]]` (test). Combiné à `ids`, `school_id`, aux égalités, à
  `fields`/`projection`, `order`, `limit` (≤ 1 000), `skip` ; `total` exact. Ajouts au langage :
  many2one désigné par sa clé étrangère (`subject_id.name`, `subject_id any …`, `subject_id ilike …`
  = recherche par nom), champs calculés à expression SQL, `display_name ilike` (recherche par nom),
  valeurs converties (date, date-heure, heure, énumération), domaine mal formé → 400 (plus d'erreur
  interne : terme incomplet, `any` sans liste…). Ressource virtuelle : `domain` refusé (400).
- **Ordre** (`parse_order`, `order_clauses`, `search.check_order`) : champs publiés triables (colonne ou
  champ calculé à expression SQL) ; un lien (clé étrangère, champ lié qui en recopie une) se trie sur
  le **nom** de l'enregistrement lié (`name_order_keys` : `name`, sinon colonnes directes de
  `_rec_names_search`, sinon `__default_order__`), lu sur un alias de table hors règles de lecture
  (le nom reste visible, § 18.D) ; vides en dernier, `id` départage. **Bogue corrigé** : une
  énumération recevait la collation du texte, refusée par PostgreSQL (`order=gender` échouait).
- **`read_group`** (`core/api/read_group.py`, `GET /api/generic/{ressource}/read_group`) : `groupby`
  (lien → `[id, nom]`, many2many par la table d'association puis la cible, date `:day|week|month|year`
  — mois par défaut, semaine du lundi —, booléen vide = faux, valeur vide = groupe `null`), `fields`
  (`champ` ou `champ:sum|avg|min|max|count`, champs déclarés agrégeables : capacité `aggregator`
  publiée, `sum` par défaut pour une colonne numérique hors clé et identifiant), `orderby`
  (regroupement, `__count`, agrégat), `lazy` (vrai : premier regroupement seulement), `limit` (≤ 1 000,
  défaut 1 000), `offset`, `length` ; `__domain` de chaque groupe (rejoué par les tests : il rend
  exactement les lignes comptées). Une requête groupée (regroupement par position, pour PostgreSQL),
  une pour le nombre de groupes, une par modèle cible pour les noms. Droits ordinaires.
- **Champs calculés** (`models/base.py::field_sql_expression`) : expression SQL pour une colonne, un
  champ lié (sous-requête scalaire corrélée sur la relation, jointure complète, alias de table : hors
  règles de lecture comme le champ lié, D11), `@exposed(sql=lambda cls: …)` (nouveau), une
  `hybrid_property` à expression, le `display_name` générique (colonne `name`). **Sans expression
  SQL : ni triable, ni filtrable, ni regroupable** (`_publish_capabilities(…, sql=False)`, un `info`
  ne peut pas le rendre capable ; `display_name` reste filtrable par nom). Inventaire complet dans
  `architecture.md` § 5.I : 42 champs liés (expression automatique), 3 `sql=` déclarés
  (`total_weekly_duration_minutes` des services et gabarits, avec agrégat `sum` ;
  `end_minutes_after_midnight` des services de demi-pension), `display_name` générique de 44 modèles ;
  43 champs calculés et 49 `display_name` redéfinis sans capacité (effectifs des classes et liens
  MEF : lignes soumises aux droits ; résumé d'une règle entre matières : texte traduit ; dates et
  état des aménagements : projet soumis aux droits et jour courant ; listes calculées ; heures des
  enseignants, durées pondérées des cours, créneaux, calendrier). Ressources virtuelles inchangées.
- **Mesures** (copie de la base de démo dans le dossier temporaire de la session, administrateur de
  test, à chaud) : cours filtrés `subject_id ilike "fran"`, triés sur la matière (118) : 12 requêtes,
  10 ms ; `read_group` des cours par matière + somme des durées (31 groupes) : 12 requêtes, 11 ms ; par
  enseignant (85 groupes) : 12 ; services par classe (champ lié) + somme : 12.
- **Budgets** (`test_query_budgets.py`) : liste des cours filtrée (relation traversée, recherche par nom
  d'un lien) et triée sur un lien 22 + 0 (borne 25) ; `read_group` many2one et many2many 15 + 0 (borne
  18). Bornes existantes inchangées (mesures identiques).
- **Tests :** nouveau `backend/tests/test_generic_search.py` (79) : le jeu commun
  `domain_parity_cases.json` rejoué **à travers la route de liste** (34), combinaison avec les autres
  filtres, many2one par sa clé, `display_name`, dates, champ lié (filtre, tri, regroupement), 9
  domaines mal formés, champ privé et non publié, ressource virtuelle, tri (vides en dernier, lien sur
  le nom, 4 refus), pagination stable et total exact, `read_group` (many2one avec noms et `__domain`,
  agrégats, many2many, date ×4 et période par défaut, `lazy`, ordre, limite, domaine, 9 refus), droits
  (liste, `read_group`, relations traversées, noms visibles, sans droit → aucun groupe), capacités
  publiées des champs calculés, et **invariant sur tous les modèles** : tout champ publié triable se
  trie, filtrable se filtre, regroupable se regroupe, agrégeable s'agrège, au serveur. **79 réussis sous
  SQLite et sous PostgreSQL.** Lots ciblés (pytest, un à la fois) : recherche, budgets, projection,
  capacités, noms des liens, filtres enregistrés, conditions d'interface, types des champs liés,
  règles de lecture de l'ORM, listes restreintes, préchargement, ordre par défaut, parité, relations
  des domaines, droits, textes non traduits, i18n, cache du schéma : **362 réussis** ; `test_api.py`,
  `test_generic.py`, demi-pension, architecture, mécanisme des modules, champs d'audit, noms d'usage,
  erreurs, validation, enseignants, `ui.json`, cliquet, import/export (4), impact des suppressions,
  duplication, modèles d'export, activation des modules, aménagements, sites, identifiants externes,
  texte mis en forme, réglages, résumé des contraintes, nom des cours, tests de
  `timetable_preparation` : **642 réussis, 1 ignoré** ; ordre par défaut, parité et capacités sous
  PostgreSQL : 54 réussis. Front non touché (consigne) : vitest et typecheck non relancés, jeu commun
  inchangé. Catalogue anglais du socle : 19 messages. Cliquet : ruff 1 131, mypy 203, ESLint 1 393,
  knip 0 (inchangés).
- **Documentation :** `architecture.md` nouveau § 5.I (domaine, ordre, `read_group`, champs calculés,
  inventaire, mesures), § 5.B (routes), § 9.L (budgets), § 15.X (capacités d'un champ calculé : comme
  Odoo désormais, l'écart voulu est abandonné), § 15.AO (domaine de recherche côté serveur).
- **Écarts et restes :**
  - **effet visible dès maintenant**, avant le mode serveur du front : les colonnes calculées sans
    expression SQL ne se trient plus au clic, ne sont plus proposées au filtre personnalisé ni au
    regroupement (effectifs des classes, colonnes par défaut de Classes ; résumé des règles entre
    matières ; heures des enseignants) — conséquence voulue de la consigne « une colonne non triable au
    serveur ne se présente plus comme triable ». Un filtre enregistré qui porterait sur un tel champ
    sera refusé (400) par le serveur en mode serveur ;
  - **front non touché** : `GenericList` filtre, trie et regroupe encore en mémoire (étape suivante :
    mode serveur unique, `read_group` pour les groupes, les tuiles et le tableau croisé) ;
  - **date-heure** comparée en UTC au serveur ; le front devra envoyer les bornes du jour local ;
  - **ressources virtuelles** (TRMD…) : ni `domain`, ni `order`, ni `read_group` — elles restent une
    autre source de données (décision à confirmer à l'étape du front) ;
  - pas de regroupement par trimestre, ni d'agrégat `count_distinct`, ni de regroupement sur un chemin
    (`subject_id.discipline_id`) ; `lazy` ne renvoie pas de contexte des regroupements restants ;
  - effectifs des classes et liens MEF sans capacité : les stocker si le tri par effectif est demandé ;
  - le jeu de cas commun n'a pas de cas pour `any`, la recherche par nom ni les clés étrangères :
    l'évaluateur du navigateur a besoin d'un contexte pour eux (`DomainContext`) ; ils sont couverts
    côté serveur par `test_generic_search.py` ;
  - suite complète du back non lancée (consigne : le coordinateur la lance une fois par vague).

### 19. SEP-5 temps 2 (côté front) : toutes les listes d'une ressource servies par le serveur, `read_group` pour les tableaux de bord et le tableau croisé — vague 2 — fait

- **Une interface de source de données, deux implémentations** (`composables/listData.ts`,
  `useServerListData.ts`, `useMemoryListData.ts`, nouveaux ; architecture.md § 15.AT). `GenericList`
  décrit son état (domaine, tri ou `defaultOrder`, page, regroupement, arbre, sous-totaux, nœuds
  dépliés) et lit les mêmes sorties (page, total, groupes, arbre, `allIds`, `loadMore`) ; elle porte les
  deux sources (`pickListData`), seule la source active travaille. **Serveur** (prop `source`) : toute
  liste d'une ressource, petites tables comprises, sans seuil — page (`?domain=&order=&skip=&limit=&fields=`,
  « Tout » par pages de 1 000), groupes et sous-totaux par `read_group`, sous-groupes et lignes d'un
  groupe au dépliage (80 lignes, « Voir plus »), vue arbre (racines de la page dont le parent est vide ou
  hors filtre, enfants au dépliage, `read_group` sur le parent pour savoir qui a des enfants), date-heure
  filtrée par jour envoyée en bornes UTC du jour local. **Mémoire** (prop `items`) : liste intégrée d'un
  formulaire, lignes d'un assistant, ressource virtuelle (TRMD, qualité, audit STS — pas de route
  `read_group`, `ResourceSchema.isSearchable`). Le choix attend le schéma (`useSchemaReady`, état
  `pending` de la liste principale) : sans lui, une ressource réelle aurait été prise pour une virtuelle
  et lue entière (constaté pendant les mesures, corrigé).
- **Cache** : clés `['genericList', r, {…}]` (page, `readGroup`, `tree`, `total`, `count`), toutes sous le
  préfixe de la ressource (l'invalidation existante couvre tout) ; page affichée gardée pendant le
  chargement (`keepPreviousData`, même ressource), page suivante préchargée, `staleTime` de 30 s ; pas de
  `signal` sur les pages (une liste démontée puis remontée au chargement réutilise la requête au lieu d'en
  relancer une — doublon constaté puis supprimé) ; première requête après la lecture des filtres
  enregistrés appliqués d'office (`filtersReady`). Relectures en double après une écriture supprimées
  (`refreshActiveGenericPanelIfMatches`, suppression, création, duplication s'en remettent à
  `resource:mutated`) : une suppression relit la page une fois (trois avant ce correctif).
- **Sélection sur le domaine** : « Sélectionner les N lignes correspondantes » (et Ctrl+A sur la liste
  active) lit les identifiants du filtre (`fields=id`) ; suppression et duplication reçoivent les lignes
  non chargées comme `{id}`, la modification groupée relit jusqu'à 200 fiches (au-delà : pas de valeur
  commune affichée), export et impression reçoivent les identifiants (sans sélection : tout le filtre),
  copie Ctrl+C relue par identifiants ; sélection vérifiée au serveur après une écriture (au lieu d'être
  purgée à chaque page). Ligne modifiée : patch des pages en cache (`services/listCache.ts`), puis la page
  relue peut la faire sortir — comportement d'Odoo, documenté (§ 15.AT, FR-025).
- **Capacités et filtres** : colonne non triable au serveur (sans champ, champ calculé sans SQL) plus
  présentée comme triable ; sous-totaux seulement pour un champ publié agrégeable (`aggregator`, ajouté
  aux champs par `App.vue`) ; pas de trimestre au regroupement (prop `granularities` du sélecteur) ;
  « correspond à » proposé seulement pour une liste servie par le serveur ; filtres enregistrés envoyés tels
  quels ; facettes en OU ramenées chacune à une expression (`normalizeDomain` — corrige `[A, B] | C`
  évalué `(A | B) & C`) ; **filtre refusé (400)** : « Ce filtre ne peut pas être appliqué : <message> » et
  « Retirer les filtres » à la place des lignes (`ApiRequestError`).
- **Listes de l'application** : liste principale (`masterListSource`, lignes de la page remontées par
  `rows-change` dans `genericItems`, brouillons `mainDraftRows`, `updateMainRow`, relecture par
  identifiant par paquets de 200), liste détail (`detailListSource`, domaine des valeurs du maître),
  `GenericListModal` (cellule de pivot, enfants, « Rechercher plus… » avec recherche par nom après
  300 ms de pause). Inchangées (mémoire) : `OwnedRelationField`, `ListPreviewField`, brouillons de la
  fenêtre. La grille n'est pas touchée.
- **Tableaux de bord, menu guidé, tableau croisé** : une étape ou un point à traiter ne lit qu'un nombre
  de lignes (`utils/tiles.ts::tileCountRequests`, `stepState`/`stepDetail` sur `countOf`), demandé au
  serveur (`services/tileData.ts::countQueryOptions`, `?domain=&fields=id&limit=1`) ; repli sur les seules
  colonnes du domaine (champ calculé non filtrable, ou 400), ressource virtuelle lue entière ; anneau et
  statistiques (ressources virtuelles) inchangés. `useMenuGuidance` : mêmes comptages par `useQueries`.
  `GenericPivot` : pivot informatif entièrement par `read_group` (croisements et lignes, `lazy: false`),
  pivot avec sélection ou couleurs par les seules colonnes utiles (`?fields=`), noms par `relation_names` —
  plus aucune ressource liée chargée entière.
- **`utils/domain.ts` réduit** aux conditions sur un enregistrement en mémoire (formulaire, source mémoire,
  repli des tuiles) : `DomainContext` ne garde que `isDateTime`, `any` n'est plus évalué dans le navigateur,
  `utils/domainContext.ts` et l'injection `loadResourceRecords` supprimés ; types de l'éditeur
  (`ResolveResourceFields`) rangés dans `domain.ts`. Retirés de `GenericList` : `filteredItems`, le
  regroupement, l'arbre et les sous-totaux en mémoire (déplacés dans la source mémoire), la lecture des
  ressources liées d'un `any`.
- **Mesures** (copie de la base de démo dans le dossier temporaire de la session, uvicorn sur la copie
  avec le bundle construit — avant : front du commit `6375bd4` extrait par `git archive`, après : l'arbre
  de travail —, administrateur local ajouté à la copie, Chromium du système sans tête, chaque écran dans un
  contexte neuf, octets décodés ; un seul serveur à la fois, arrêté ensuite ; scripts non versionnés) :

  | Écran | Avant | Après |
  |---|---|---|
  | Cours › Liste : requêtes d'API / octets | 45 / 6,38 Mo | 47 / 5,67 Mo |
  | dont API générique | 24 / 2,24 Mo | 26 / 1,53 Mo |
  | dont la liste des cours | 2 pages, 757 Ko | 1 page (30 racines), 27 Ko |
  | premières lignes / réseau calme | 4,0 s / 6,7 s | 2,5 s / 6,4 s |
  | Élèves : requêtes d'API / octets | 47 / 11,62 Mo | 53 / 5,67 Mo |
  | dont API générique | 29 / 7,48 Mo | 35 / 1,52 Mo |
  | dont la liste des élèves | 2 pages, 175 Ko | page et suivante, 10 Ko |
  | dont le menu guidé | cours, élèves, services… entiers, ≈ 6 Mo | 13 comptages (0,6 Ko), 2 replis (2 × 5 Ko) |
  | premières lignes / réseau calme | 1,6 s / 5,7 s | 1,05 s / 4,5 s |
  | Tableau de bord : requêtes d'API / octets | 48 / 11,94 Mo | 60 / 6,33 Mo |
  | dont API générique | 32 / 7,80 Mo | 44 / 2,19 Mo |
  | chiffres du tableau de bord | — | identiques (texte du panneau comparé avant / après) |

  Parcours vérifiés dans ce navigateur, sans erreur de console : Cours › Liste (arbre, liste plate, tri,
  page suivante, regroupement par matière et dépliage, sélection des 827 lignes et menu « Actions »),
  filtre enregistré rendu invalide (inséré dans la copie : message, puis retrait), Élèves, Salles (arbre),
  Services par classe (détail filtré par le maître), MEF (deux niveaux de regroupement), TRMD (mémoire),
  Enseignants (fiche ouverte depuis une ligne, y compris page 2), Civilités (ajout en saisie directe,
  suppression), tableau de bord, trois des quatre tableaux croisés (le quatrième, « Répartitions par
  discipline / division », suit le même chemin que le troisième).
- **Tests** : nouveaux `composables/listData.test.ts` (7), `components/GenericList.server.test.ts` (8),
  `services/tileData.test.ts` (5), `components/GenericPivot.readGroup.test.ts` (2) ; complétés
  `GenericListModal.selection.test.ts` (source serveur, recherche après une pause), `utils/tiles.test.ts`
  (comptages), `utils/domain.test.ts` (évaluateur réduit), `GenericList.columnFilter.test.ts` (« correspond
  à » absent d'une liste en mémoire). **Vitest : 928 réussis, 153 fichiers ; typecheck OK.** Bout en bout du
  bundle (`SKOLASTIX_E2E_BUNDLE=1 SKOLASTIX_E2E_DIST=<bundle neuf> … test_spa_bundle_e2e.py`) : **1 réussi**.
  Back non touché : pytest non relancé. Catalogue anglais : 7 textes. Cliquet : ruff 1 131, mypy 203
  (inchangés), ESLint 1 393 → 1 369 (référence resserrée), knip 0.
- **Documentation** : `architecture.md` § 15.AT (nouveau) ; renvois et corrections : § 5.I (le front
  utilise la recherche, bornes du jour local), § 15.AO (`any` au serveur seulement), ordre côté interface,
  § 15.R (regroupement en mémoire seulement, effectif en lignes), mailles du sélecteur, liste détail,
  § 28.Q (tuiles et menu guidé par comptages) ; `spec.md` FR-025 (comportement visible).
- **Écarts et restes** :
  - **groupes dépliés d'office** (`autoExpandLevel`, ex. Cours › Liste regroupée : 2 niveaux) : une
    requête par groupe déplié (30 groupes de matières = 30 requêtes de 80 lignes au plus), là où Odoo 17 lit
    les lignes des groupes ouverts avec les groupes ; un `read_group` qui renverrait les premières lignes de
    chaque groupe ouvert le réglerait (côté serveur) ;
  - **champs calculés sans SQL** : leurs colonnes ne se trient plus, n'ont plus de sous-total ; un point à
    traiter qui porte dessus (heures des enseignants, salles à attribuer, élèves d'une classe, « conforme »
    d'un service de demi-pension, cours d'accompagnement) est compté dans le navigateur sur ses colonnes
    (≈ 200 Ko au tableau de bord) — une expression SQL ou une valeur stockée (inventaire § 5.I) les ferait
    compter au serveur ;
  - une fiche groupée de plus de 200 lignes n'affiche pas de valeur commune ; la condition d'une action
    groupée n'est évaluée que sur les lignes chargées ;
  - le regroupement d'une date-heure se fait par période UTC au serveur ; pas de trimestre ;
  - l'arbre lit au plus 1 000 enfants par nœud et repère au plus 1 000 parents ;
  - **reste lourd hors listes** (déjà noté à l'entrée 17) : schéma 2,9 Mo à froid, problème du calcul
    1,1 Mo, données de la grille chargées au démarrage quel que soit l'écran (≈ 1,4 Mo) ;
  - le menu guidé lit deux fois la même colonne de repli (`divisions?fields=id,student_ids`, 5 Ko) : non
    expliqué, sans effet sur les chiffres ;
  - ressources virtuelles toujours lues entières (TRMD, qualité, audit STS, lignes de demi-pension :
    ≈ 400 Ko au tableau de bord), décision de l'entrée 18 confirmée : une autre source de données ;
  - suite complète du back non lancée (back non touché, consigne).

### 20. SEP-6 point 4 (enveloppe d'erreur unique, codes déclarés, `ApiError` et comportements par code), GEN-5 (routes de placement remplacées par des méthodes de `Course`) — vague 2 — fait

- **Serveur — enveloppe unique** (`core/errors.py`, nouveau ; `core/error_handlers.py` réécrit) : toute
  réponse en échec est `{"code", "message", "details", "detail"}` (`detail` = message, clé de
  transition), message traduit. Classe `AppError(message, code=, details=)`, statut tiré de la
  **déclaration** du code (`declare_error_code(code, statut, description)`, sur le modèle de
  `declare_setting` ; la description sert de message par défaut). Héritent d'`AppError` :
  `AccessDeniedError` (`ACCESS_DENIED`), `UnsupportedOperationError` (`UNSUPPORTED_OPERATION`),
  `ExclusiveModeActiveError` (`SOLVE_IN_PROGRESS`, 423), `StaleSolveLeaseError` (`SOLVE_LEASE_STALE`),
  impression (`PRINT_QUEUE_FULL`, `PRINT_TIMEOUT`, `PRINT_ENGINE_ERROR`), `UnknownDatabaseError` (404
  `NOT_FOUND`, et non `DATABASE_UNKNOWN`, qui renverrait l'interface au sélecteur de base),
  `CompositionError` (`COMPOSITION_ERROR`), `HeatmapUnavailableError` (`HEATMAP_UNAVAILABLE`), et
  `PlacementConflictError(AppError, ValueError)` → 409 `PLACEMENT_CONFLICT` avec `details.conflicts` et
  `details.course` (cours refusé et place demandée ; absent pour un cours que la requête créait), **y
  compris par le PATCH générique** (avant : 400 sans liste). Nouvelles `RecordNotFoundError` (404) et
  `ConfirmationRequiredError` (409 `CONFIRMATION_REQUIRED`, `details.confirmation_required`, pour la
  confirmation à l'enregistrement et la suppression avec impact de SEP-4). `ValueError` →
  `VALIDATION_ERROR` 400 ; `IntegrityError` → `INTEGRITY_ERROR` 400 ; Pydantic → `VALIDATION_ERROR` 422
  avec `details.fields: [{field, label, message}]` (libellés de `_describe_validation_error`) et
  `details.errors` ; `HTTPException` garde son code (`detail={"code", "message", …}`, le reste en
  `details`) et ses en-têtes, ou reçoit un code dérivé du statut (`NOT_FOUND`, `CONFLICT`,
  `UNAUTHORIZED`… — `UNAUTHORIZED` distinct de `NOT_AUTHENTICATED`, sinon un mot de passe refusé aurait
  redirigé vers la connexion) ; levée sans texte, la description du code remplace la formule anglaise
  de Starlette ; toute autre exception → `INTERNAL_ERROR` 500 (ajouté : avant, réponse texte de
  Starlette). Codes SEP-1 repris : `SOLVE_LEASE_LOST` (`details.taken_by_name/taken_at`),
  `SOLVE_LEASE_REQUIRED`, `SOLVER_ENGINE_OUTDATED`, `SOLVE_RESUME_FORBIDDEN`, `SOLVE_STOP_FORBIDDEN`
  levés en `AppError` ; `WRITE_TOKEN_STALE` (n'existait pas : le 409 du jeton n'avait pas de code),
  `MODULE_INACTIVE`, `CROSS_ORIGIN_REFUSED`, codes d'identité et de base, `DATABASE_UPGRADE_*`
  déclarés. Middlewares (`csrf.py`, `upload_limits.py`) : `error_response()`. Le mécanisme
  `HTTP_EXCEPTIONS` des modules et `BUSINESS_EXCEPTIONS` ont disparu. Liste des codes :
  architecture.md § 18.J.
- **Codes déclarés, testés** : `tests/test_error_codes.py` importe les fichiers qui déclarent un code ou
  une `AppError`, puis vérifie que toute sous-classe d'`AppError` a un code déclaré et que tout code
  écrit en toutes lettres (`detail={"code": …}`, `code="…"`, `error_response(…, "…")`) l'est ; le
  gestionnaire journalise en plus un code non déclaré.
- **Front — une seule lecture** (`services/apiError.ts`, nouveau) : `apiFetch` **lève** une
  `ApiError {status, code, message, details}` pour toute réponse en échec (après les redirections par
  code, la confirmation `SOLVE_LEASE_STALE` et le jeton d'écriture ; `wasWriteAttempt` = code
  `WRITE_TOKEN_STALE`). `ApiError.fromBody` lit l'enveloppe et toutes les anciennes formes. Supprimés :
  toutes les branches `if (!response.ok)` et lectures de `.detail` de `services/api.ts` (dont les cinq
  copies du formatage de Pydantic, `requestError`, `readPlacementResponse`), `AdminConsole.vue`,
  `PasswordChange.vue`, `Login.vue` et `PasswordResetConfirm.vue` (appels directs : `ApiError.fromResponse`),
  `llm_base/api.ts`, `pwa.ts`, `relatedRecords.ts`, `uiSchema.ts`, `access.ts`, `PreferenceGrid.vue`,
  `timetable_solver/api.ts` (`solverError` → `solverFetch`, qui annonce la nouvelle version sur
  `SOLVER_ENGINE_OUTDATED`) ; classes `ApiRequestError`, `SolverRequestError` et `PlacementConflictError`
  (front) retirées. Le Worker du calcul transmet le corps du refus de renouvellement (`ApiError.fromBody`).
  Reste lu (aucun `.detail`) : les appels directs qui ne regardent que le statut (`MasterLogin.vue`,
  `databases.ts`, `i18n.ts`, fournisseurs d'identité).
- **Comportements par code** (`services/errorBehaviors.ts`, nouveau) : registre `code → comportement`,
  alimenté par le socle (`App.vue` : `WRITE_TOKEN_STALE` → notification « Votre action n'a pas été
  appliquée… », le rechargement reste fait par l'évènement du jeton) et par le nouveau branchement
  `AppHooks.errorBehaviors` (enregistré par `activateModules`) : `timetable_base` → `PLACEMENT_CONFLICT`
  ouvre la fenêtre de conflit (`timetable.ts::openPlacementConflict`, d'après `details`) ;
  `timetable_solver` → `SOLVE_LEASE_LOST` et `SOLVER_ENGINE_OUTDATED` pris en charge (le bilan « Calcul
  interrompu » le dit déjà). Lancé par `showError(error, repli)` (store des notifications) /
  `AppHost.notifyError` (nouveau) : chemins d'enregistrement d'`App.vue` (11 notifications d'erreur),
  `SingleRecordForm`, `GenericListModal`, Fiche T (`CoursePopin` émet l'erreur elle-même), gestes de la
  grille, fin d'un calcul navigateur. La fenêtre de conflit est montée à la racine par une couche du
  module (`PlacementConflictOverlay.vue`) et non plus par `TimetableView.vue` (elle s'ouvre aussi hors
  de la grille, et n'est plus montée deux fois quand la grille est aussi dans une fiche).
- **GEN-5** : les six routes (`reset`, `PUT courses/{id}`, `place-displacing`, `swap`, `swap-weeks`,
  `restore-places`) deviennent des méthodes `@requires_access("write")` de `Course`
  (`models/course_placement_actions.py`, mixin `CoursePlacementActions`) appelées par le mécanisme
  générique : `set_placement`, `place_displacing`, `swap_with` (instance) ; `swap_weeks`,
  `restore_places`, `reset_placements` (classe). Plus aucun `try/except/rollback` ni `_conflict_response` :
  l'erreur à charge utile remonte au gestionnaire, la transaction est annulée par l'appel générique /
  `get_db`. `set_placement` n'accepte que les champs de placement. `_require_course_access` devient
  `models/course_access.py::require_course_access` (lève `AccessDeniedError`), utilisé par
  `reset_placements` et les routes du calcul. Front : `api.updateCourse`, `resizeCourse`,
  `placeCourseDisplacing`, `swapCourses`, `swapCourseWeeks`, `restoreCoursePlaces`, `resetTimetable`
  appellent `callInstanceMethod` / `callClassMethod` (même signature pour la grille, le visualiseur et la
  Fiche T). Jeton d'écriture et mode exclusif : ceux du routeur générique (testés).
  **Non migrés, par décision absente** : l'emploi du temps d'un élève (`GET /api/timetable/students/{id}/
  timetable`) — une lecture calculée, que la recommandation de GEN-5 (« méthodes `@requires_access("write")`
  de `Course` ») ne couvre pas ; il reste la seule route de `timetable_base/timetable_routes.py`.
  `simulate-change` et `apply-change` n'existent plus depuis l'entrée 8 (SEP-4).
- **Changements de comportement visibles** : un chevauchement enregistré depuis la fiche d'un cours (ou
  une liste intégrée des salles) ouvre la fenêtre « Ce créneau est occupé » au lieu d'un message (spec.md
  « Déposer un cours sur un créneau occupé ») ; une erreur de validation d'un geste de la grille est un
  400 et non plus un 409 (même message) ; un 500 inattendu a un corps JSON.
- **Tests** : back — `test_error_handlers.py` réécrit en tests de contrat (21 : chaque type d'erreur,
  `HTTPException` avec et sans code, en-têtes, 401 sans code, Pydantic, 500), `test_error_codes.py` (3,
  nouveau), `test_api.py` (gestes passés aux méthodes ; +3 : même 409 par le PATCH générique, cours en
  création sans `details.course`, droit d'écriture exigé ; refus d'un cours épinglé, semaine Q,
  débordement, récréation : 409 → 400 ; salle en conflit par la fiche ou la liste intégrée : 400 → 409),
  `test_client_solve_lease.py` (+1 : un geste garde le jeton d'écriture et le mode exclusif ; lectures
  `detail` → `code`/`details`), `test_query_budgets.py` (+1 : `set_placement`, 69 requêtes sans pente,
  budget 72 ; l'ancienne route n'a pas été mesurée — copie de la tête dans un arbre de travail sans
  configuration d'instance utilisable, abandonné), `test_access_control.py` (`reset_placements`,
  `AccessDeniedError`), `test_instance_console_isolation.py`, `test_auth_endpoints.py`, `test_csrf.py`,
  `test_delete_impact.py`, `test_save_confirmations_api.py`, `test_validation_errors.py`, `test_i18n.py`,
  `test_solver.py` adaptés. Lancés : ce lot de 17 fichiers (385 réussis) et `test_solver.py`,
  `test_executor.py`, `test_llm_relay.py` (288 réussis). Suite complète non lancée (consigne).
  Front — `services/apiError.test.ts` (13, nouveau : chaque forme lue, `fromResponse`, comportements,
  `showError`), `modules/timetable_base/timetable.conflict.test.ts` (5, nouveau : fenêtre ouverte depuis
  la grille et depuis un formulaire, sans `details.course`, autre erreur, « Retirer et placer » puis
  conflit restant), `timetable_solver/api.test.ts` (+1 : moteur périmé), `api.test.ts`,
  `api.solveLease.test.ts`, `useClientSolve.*.test.ts`, `tileData.test.ts`,
  `GenericList.server.test.ts`, `relatedRecords.test.ts`, `registry.test.ts` adaptés. **Vitest : 947
  réussis, 155 fichiers ; typecheck OK.** Bout en bout Playwright adaptés (non lancés) :
  `e2e/mobile.spec.ts` (le geste appelle `set_placement`), `e2e/detached-students.spec.ts` (enveloppe).
  Catalogues : back (core 340/340, timetable_base 652/652, timetable_solver 132/132), front (1 texte).
  Cliquet : ruff 1 131 → 1 121, ESLint 1 369 → 1 358 (références resserrées), mypy 203 (inchangé), knip 0.
- **Vérifié dans le navigateur** (copie de la base de démo dans le dossier temporaire de la session,
  bundle construit à part, uvicorn seul sur la copie, administrateur local ajouté à la copie ; serveur
  arrêté ensuite) : fiche d'un cours (FRANCAIS 3E1, mardi 8h) passée à jeudi 8h et enregistrée → PATCH
  409 → fenêtre « Ce créneau est occupé » (le cours de BOYER qui gêne, enseignant et classe partagés),
  sans notification d'erreur ; « Échanger les deux cours » → `swap_with` 200, places échangées en base ;
  « Annuler » de la notification → `restore_places` 200, places d'origine ; verrouillage d'un cours sur
  le visualiseur → `set_placement` 200. **Non vérifié dans le navigateur** : le conflit au glisser-déposer
  de la grille (le glisser HTML5 ne part pas avec les évènements simulés du navigateur intégré ; couvert
  par `timetable.conflict.test.ts`), le 409 `WRITE_TOKEN_STALE`.
- **Documentation** : `architecture.md` § 18.J réécrit (enveloppe, `AppError`, codes déclarés, table des
  codes), § 15.AU (nouveau : `ApiError`, registre des comportements), § 15.O bis (gestes = méthodes de
  `Course`, fenêtre ouverte d'où que vienne le refus), § 18.F (contournements : méthodes, route élève
  restante, `require_course_access`), § 16 (`DATABASE_CHANGED_ELSEWHERE`), § 33.F et § 15.AJ
  (`CONFIRMATION_REQUIRED`), jeton d'écriture (`WRITE_TOKEN_STALE`), § 28 (fin d'`HTTP_EXCEPTIONS`) ;
  `spec.md` § 7 de la grille (« La même fenêtre, d'où que vienne le refus »).
- **Écarts et restes** :
  - `detail` reste dans l'enveloppe (transition) ; à retirer quand plus aucun client ne le lit (tests de
    bout en bout `account-management.spec.ts` le lisent encore) ;
  - depuis un formulaire, « Retirer et placer » ne pose que la place (créneau, semaine, durée) : les autres
    champs modifiés de la fiche restent à enregistrer de nouveau (documenté dans spec.md) ;
  - les écrans qui affichent une erreur sans passer par `showError` (DataExportDialog, actions de liste,
    assistants…) affichent `error.message` sans comportement par code : sans conséquence aujourd'hui
    (aucun comportement ne les concerne), à brancher si un code les touche ;
  - `VALIDATION_ERROR` sert à 400 (métier) et 422 (Pydantic) : la déclaration porte 400 ;
  - `details.fields` n'est pas encore affiché champ par champ par `GenericForm` (le message reste la liste
    des phrases) ;
  - suite complète du back non lancée (le coordinateur la lance).

### 21. GEN-1, première partie (étape 2 : contrôleur d'écran sorti d'App.vue, registre de panneaux unique), MOD-2 (métier sorti du socle front, test des imports) — vague 2 — fait

- **Contrôleur d'écran** (`composables/useListFormScreen.ts`, nouveau ; architecture.md § 15.AV) : tout ce
  qu'`App.vue` tenait pour les écrans génériques — feuille et classement page de module / écran générique,
  liste maître (source serveur ou mémoire, projection, brouillons), fiche (création, modification,
  modification groupée, `relationName`), liste détail ou annexe, suppression (confirmation, impact,
  `deleteRecordsFor` pour `AppHost.deleteRecords`), duplication, état d'URL et retour navigateur, fiches
  ouvertes par les relations. Créé une fois par `App.vue`, posé par une clé typée (`LIST_FORM_SCREEN_KEY`),
  lu par `useScreen()`. Conversion du schéma en champs et colonnes en fonctions pures
  (`composables/screenFields.ts` : `buildFormFields`, `buildColumnsConfig`, champs techniques, droits
  fusionnés). Fenêtres du contrôleur montées à la racine par `components/ScreenDialogs.vue`. Code repris à
  l'identique (mêmes watchers, `flush: 'sync'` compris) ; deux nettoyages sans effet : `schoolOptions` /
  `periodTypeOptions` calculés et jamais utilisés supprimés, une centaine de lignes de styles d'`App.vue` qui ne visaient
  aucun élément supprimées. **`App.vue` : 2 451 → 305 lignes** (coquille : `NotebooksTree`, couches,
  assistant lancé du menu, boîtes de confirmation, notifications, schéma, activation des modules, `AppHost`,
  évènements globaux).
- **Registre de panneaux unique** (`modules/registry.ts::registerPanels`, `getPanel` — `getModulePanel`
  renommé) : le socle s'y enregistre comme un module (`components/panels/index.ts::registerCorePanels`,
  appelé par `App.vue` avant l'activation des modules) ; un nom déjà pris est refusé (avertissement, le
  premier gagne). Panneaux du socle : `ListPanel.vue` (`GenericList`, maître ou détail), `FormPanel.vue`,
  `SingleRecordPanel.vue`, `PivotPanel.vue`, `DashboardPanel.vue`, plus `PanelPlaceholder.vue` (« Sélectionnez
  un élément », auparavant écrit deux fois). La cascade de `v-if` a disparu ; `ModulePanel.vue` devient
  `ScreenView.vue` (rend tout panneau d'après son nom, dans un écran comme dans un onglet de fiche —
  `GenericForm.vue` : import et `h()` seulement).
- **MOD-2 — le métier quitte le socle** :
  - vers `modules/timetable_base/` : `stores/data.ts`, `stores/grid.ts` (et leurs tests),
    `composables/useTimeslotGrid.ts`, `components/BaseGrid.vue` (seule la grille s'en servait) ; types
    métier de `types/index.ts` → `types.ts` (le socle garde le descripteur de panneau) ; gestes de la grille
    et emploi du temps d'un élève de `services/api.ts` → `api.ts` (après l'entrée 20 il restait 8 fonctions,
    dont la seule route `/api/timetable/*`) ; `utils/resourceFormatters.ts` scindé : noms des ressources de la
    grille → `resourceNames.ts` (lisent le magasin du module), glisser d'une étiquette → `utils/resourceDrag.ts`
    (socle, sans `useDataStore`) ; widget `timeslot_picker` (`TimeslotPickerField.vue`) déclaré dans les
    `widgets` du module et retiré du registre du socle ;
  - `DurationInput.vue` (socle) ne lit plus le pas de la grille : `composables/useDurationStep.ts` (30 min
    par défaut) et nouveau branchement `AppHooks.durationStep`, fourni par `timetable_base`
    (`durationStep.ts` : `STANDARD_TIMESLOT_DURATION`, même entrée de cache que `useTimeslotGrid`, lue par
    un `QueryObserver` créé au premier besoin) ;
  - **`PeriodTransitionManager`** : son module réel est `base_school` (panneau de son `ui.json`) → nouveau
    module frontend `modules/base_school/` (`index.ts`, `PeriodTransitionPanel.vue` qui lit la sélection par
    l'hôte, charge les établissements et relit la liste voisine après l'enregistrement),
    `"frontend_depends": ["base_school"]` ajouté au manifeste (sans changement de version : rien en base).
    `App.vue` ne charge plus `schools` ni `period_types` ; `AppHost.schools` / `periodTypes` retirés, chargés
    par `timetable_base` (`useTimetableLists.ts` : `useSchoolsList`, types de période pendant l'affichage
    de la grille, comme avant) ;
  - **`NotebooksTree.vue`** ne nomme plus `wizard_grid_settings` : mécanisme déclaratif
    `action.autoOpenWhenEmpty: "<ressource>"` dans `ui.json` (`timetable_base/ui.json` :
    `"timeslots"`), `menuTree.ts::autoOpenActionNodes`.
  - Les données de la grille restent chargées au démarrage (branchement `reloadData`, inchangé).
- **Test des imports** (`src/architecture.test.ts`, pendant de `test_architecture.py`) : le socle n'importe
  jamais `modules/<x>/` ; un module n'importe que lui et ses dépendances transitives (`depends` lus dans les
  manifestes du serveur) ; tout dossier de module du front a son module serveur ; code et tests analysés
  (`import`, `export … from`, `import()`, `vi.mock()`), `import.meta.glob` exclu (mécanisme d'optionnalité).
  **Liste d'exceptions vide** : le seul import restant du socle vers un module (`services/uiSchema.test.ts` →
  `llm_base/context`) a été déplacé dans `modules/llm_base/context.test.ts`. Le test a été éprouvé par deux
  violations volontaires (socle → module, `timetable_base` → `timetable_solver`), détectées puis retirées.
- **Tests** : nouveaux `composables/useListFormScreen.test.ts` (9 : classement de la feuille, liste maître et
  champs, maître/détail relu par identifiant, fiche relue puis création, suppression confirmée, brouillon,
  suppression pour un module, duplication, URL et retour navigateur), `composables/screenFields.test.ts` (3),
  `composables/useDurationStep.test.ts` (2), `components/menuTree.autoOpen.test.ts` (1),
  `src/architecture.test.ts` (5), `modules/llm_base/context.test.ts` (1, déplacé) ; `modules/registry.test.ts`
  (+2 : panneau du socle par le même registre, nom déjà pris refusé) ; tests des gestes de la grille
  (`timetable.*.test.ts`, `TimetableView.form.test.ts`) : simulation de `./api` au lieu de `services/api`.
  **Vitest : 969 réussis, 161 fichiers ; typecheck OK.** `vite build` (dans un dossier à part) puis bout en
  bout du bundle (`SKOLASTIX_E2E_BUNDLE=1 SKOLASTIX_E2E_DIST=<ce bundle>`) : **1 réussi**. Back (manifeste et
  `ui.json` seulement) : `test_architecture.py`, `test_modules_activation.py`, `test_modules_mechanism.py`
  (85 réussis), `test_ui_menu_access.py` (13 réussis). Catalogues : 23 textes passent au nouveau catalogue
  `base_school`, ceux de la grille au catalogue `timetable_base`, traductions reprises de l'ancien catalogue
  (6 traductions devinées par `msgmerge`, fausses, remplacées par les bonnes ; aucune entrée `fuzzy`).
  Cliquet : ruff 1 121, mypy 203, knip 0 (inchangés) ; **ESLint 1 358 → 1 245** (référence resserrée ; les
  « hausses » signalées sont les fichiers déplacés, mêmes erreurs sous un autre chemin, et l'alias
  `ScreenRecord` qui remplace une centaine de `any` d'`App.vue`).
- **Vérifié dans le navigateur** (copie de la base de démo dans le dossier temporaire de la session, bundle
  construit à part, uvicorn seul sur la copie, port 8765, administrateur local ajouté à la copie ; serveur
  arrêté ensuite) : tableau de bord ; Enseignants (liste, fiche ouverte depuis une ligne, onglet « Emploi du
  temps » de la fiche — panneau de module dans un onglet, `BaseGrid` déplacée) ; Services par classe (maître
  puis détail filtré, 15 services de 6E1) ; Paramètres › Périodes (calendrier « Semestre » affiché,
  « Enregistrer » → `set_calendar` 200 puis liste des types de période relue) ; Visualiseur (grille,
  cours à placer). Aucune erreur de console liée au changement (seul l'enregistrement du service worker
  échoue dans le navigateur intégré, sans rapport).
- **Documentation** : `architecture.md` § 15.AV (nouveau : contrôleur, registre unique, structure du front,
  règle des imports) ; renvois mis à jour § 15.A, § 15.P, § 15.AL, § 15.AQ, § 28.G (panneaux, hôte,
  branchement `durationStep`, règle des imports), § 28.J, test du calendrier des périodes (§ GEN-6).
- **Écarts et restes** :
  - `GenericList.vue` et `GenericForm.vue` ne sont pas découpés (étapes suivantes de GEN-1) ; seuls des
    commentaires qui renvoyaient à `App.vue::…` et l'import de `ScreenView` y ont changé ;
  - les types de champ restent définis deux fois (`FormField` de `GenericList` et de `GenericForm`) ;
    `ScreenFieldType` en prend l'intersection en attendant GEN-4 ;
  - le pas des durées n'a pas pu être observé dans le navigateur (aucune cellule de durée ouverte pendant
    la vérification) : couvert par `useDurationStep.test.ts` ; l'ouverture d'office de l'assistant « Grille
    horaire » non plus (la démo a des créneaux) : couverte par `menuTree.autoOpen.test.ts` ;
  - les déplacements faits par `git mv` sont **indexés** (non commités) ;
  - suite complète du back non lancée (consigne).

### 22. GEN-1, étape 4 (fiche générique découpée), GEN-3 (types simples dans le registre de widgets), GEN-6 point 4 (`renderMarkdown` unique) — vague 2 — fait

- **GEN-1 étape 4 — `GenericForm.vue` : 3 253 → 679 lignes** (462 hors style), orchestrateur sans changement
  de comportement (props, évènements, DOM et classes inchangés ; architecture.md § 15.AX). Sortis dans
  `components/form/` : `FormHeader.vue` (en-tête, menu « Actions », Annuler / Enregistrer, Fermer),
  `FormLayoutGrid.vue` (**vrai composant SFC**, récursif, à la place des ≈ 650 lignes de `h()`),
  `FormNotebook.vue` (onglets, page active rendue par la grille par l'emplacement `page`),
  `FormFieldCells.vue` (libellé + widget d'un champ, contrat d'accessibilité, erreur, case en ligne),
  `useFormState.ts` (brouillon, édition groupée, défauts, état enregistré, `onchange`, champs binaires,
  validation des requis, contenu envoyé), `useFormActions.ts` (actions du modèle, impression, duplication,
  suppression, assistant ouvert d'office ; type `ModelAction`), `formLayout.ts` (analyse de la mise en page,
  ex-`parseLayoutElement` dont les trois branches « champ » identiques sont fusionnées ; fonctions pures),
  `formContext.ts` (`FORM_CONTEXT` : l'état que l'ancien `FormLayoutGrid` lisait par fermeture ; un widget
  écrit par `setFieldValue`, plus en modifiant une prop), `formTypes.ts` (`FormField`, `LayoutElement`,
  `FormConfig`, `FormRecord`).
- **Styles tous limités (`scoped`)**. Le `.modal-overlay` global de la fiche devient `.generic-form-overlay`
  (vérifié : seul `BaseModal` utilise `.modal-overlay`, en style limité ; `PreferenceGrid` a sa propre
  `.legend-modal-overlay` ; aucun test ni e2e ne lit la classe de la fiche). Règles de l'ancienne feuille
  globale qui servaient ailleurs, relogées : `.form-input:disabled` / `.form-select:disabled` /
  `.select-custom:disabled`, états de l'édition groupée (`.form-input-divergent`…) et `.glass-morphism`
  → `main.css` ; `.switch-divergent` / `.switch-modified` → `BaseToggle.vue` ; `.btn-close` (aussi posée par
  `CoursePopin`, dont les règles plus précises l'emportaient déjà sur tout sauf la transition) → `FormHeader`.
  Les règles `.form-body:has(…)` de l'onglet occupé par un panneau restent dans `GenericForm.vue`, en style
  limité (le compilateur place l'attribut avant `:has()`, vérifié avec `compileStyle`).
  **Deux règles mortes supprimées** : `.form-body :deep(.duration-select, .clock-time-input,
  .timeslot-picker-select)` et `.form-html-content :deep(p)`, écrites dans la feuille sans portée où `:deep()`
  reste littéral (vérifié dans le bundle construit : sélecteur invalide, sans effet). Les passer en style
  limité les aurait activées (durée et créneau bordés dans une fiche, marges des paragraphes du HTML des
  assistants) : **changement visible écarté, à décider** (l'intention d'origine, audit § 3.7 R3, était le
  champ bordé).
- **GEN-3 — types simples dans le registre** (architecture.md § 15.AW ; `widgets/registry.ts`,
  `widgets/fields/`). Un éditeur par type, pour la fiche ET la cellule (`inline`) : `TextField`,
  `NumberField`, `DateField`, `BooleanField` (+ widget `boolean_toggle`), `SelectField`, `MultiSelectField`,
  `ColorField`, `DurationField`, `JsonField`, `HtmlField` ; `binary` → `BinaryFileField`, `richtext` →
  `RichTextField` (chargé à la demande) ; **variantes de cellule** (`cell`, comme `list.<widget>` d'Odoo) :
  `BinaryBadge`, `RichTextCell`, `ImageThumbnail` (photo). `resolveWidget` : widget déclaré, sinon nature
  relationnelle, **sinon type** (`TYPE_DEFAULTS`) ; en cellule, colonne sans type devinée par la valeur
  (`listCellType`, ordre de l'ancienne cascade). Drapeau `fieldState` (état de saisie : `inline`,
  `required`, `placeholder`, `divergent`, `modified`, `dynamicSource` ; variantes de cellule : ressource et
  nom de la ligne) — les autres widgets reçoivent exactement ce qu'ils recevaient. **Plus aucun `if/else`
  par type** dans `FormFieldCells` ni dans `GenericListRow` (une seule `<component :is>`, contexte
  `cellWidget(clé, ligne)` à la place de `getWidgetComponent` / `getWidgetName`) ; `GenericListRow.vue` :
  655 → 369 lignes. Les enveloppes many2one / many2many prennent en charge ce que la fiche faisait à part :
  fiche exclue de ses propres choix (par `parentResource`, jamais posé en cellule), invite « Valeurs
  différentes », `itemModeOptions`, titre de la relation (libellé de la colonne en cellule).
  **`Many2ManyOrderedList.vue`** : l'audit ne dit rien de plus que « dessine sa propre table » ; sa table
  reste (liste en lecture avec poignée et retrait, ni fiche ni `GenericList` : la remplacer changerait son
  rendu), mais ses valeurs passent par l'**afficheur commun** `widgets/fieldDisplay.ts::formatFieldValue`
  (même texte qu'avant), partagé avec le résumé d'un groupe replié de la fiche.
- **GEN-6 point 4** : `utils/markdown.ts::renderMarkdown` (cache, HTML échappé d'abord), les deux copies
  (GenericForm, GenericList) supprimées ; `utils/markdown.test.ts` vérifie l'échappement (balises,
  attributs, HTML glissé dans gras / code / listes, lecture par `innerHTML`).
- **Écarts de comportement, invisibles en pratique** (alignement fiche = cellule) : un nombre saisi en
  cellule est arrondi au millième et suit `unitFactor` (aucune colonne de liste n'en déclare : seuls des
  champs d'assistant) ; une cellule texte, nombre ou liste obligatoire porte `aria-required` ; une durée
  sans libellé dans la fiche est nommée par `aria-label` ; un JSON en cellule reçoit `unitLabel` ; une fiche
  de case/interrupteur sans libellé est nommée par `ariaLabel`. Quelques attributs parasites ne sont plus
  posés sur le DOM (`inputid`, `arialabel` sur des racines de widgets qui ne les déclaraient pas).
- **Tests** : nouveaux `widgets/fields/fieldWidgets.test.ts` (13 : fiche / cellule pour texte, texte long,
  nombre et unité, liste de choix, booléen et interrupteur, couleur, fichier, texte mis en forme ;
  accessibilité ; afficheur), `utils/markdown.test.ts` (4), `GenericForm.modal.test.ts` (1) ;
  `widgets/registry.test.ts` (« ne donne rien pour un champ simple » remplacé : type par défaut ; +4 :
  cellule, colonne sans type, interrupteur, libellé en haut). Les onze fichiers `GenericForm.*.test.ts`
  **inchangés et verts**. **Vitest : 991 réussis, 164 fichiers ; typecheck OK.** `vite build` (dans un
  dossier à part) puis bout en bout du bundle (`SKOLASTIX_E2E_BUNDLE=1 SKOLASTIX_E2E_DIST=<ce bundle>`) :
  **1 réussi**. Back : `test_wizard_html_escaping.py` lit désormais les classes `sk-callout` dans
  `HtmlField.vue` ; avec `test_ui_json.py` : **26 réussis** (le reste du back : commentaires seulement).
  Catalogue anglais régénéré : mêmes 564 textes, mêmes traductions, 0 retiré (références de lignes
  seulement). Cliquet : ruff 1 121, mypy 203, knip 0 (inchangés) ; **ESLint 1 245 → 1 153** (référence
  resserrée ; « hausses » sur `formTypes.ts`, `formLayout.ts`, `fieldWidget.ts` : `any` déplacés de
  `GenericForm.vue` — nœuds bruts de `ui.json`, valeurs de champ — en attendant les types de GEN-4).
- **Vérifié dans le navigateur** (copie de la base de démo dans le dossier temporaire de la session,
  bundle construit à part, uvicorn seul sur la copie, port 8766, administrateur local ajouté à la copie ;
  serveur arrêté ensuite, celui du port 8000 jamais touché) : Enseignants (vignettes de la colonne photo,
  fiche à onglets, onglet « Horaires » avec listes intégrées et durées, onglet « Emploi du temps » occupé par
  un panneau : marge et espace de la fiche à 0, panneau en flex, calculé) ; Matières (texte, couleur, liste
  native, cases, nombre ; case cochée → Enregistrer / Annuler apparaissent, Annuler rétablit) ; **fiche en
  fenêtre** (discipline ouverte par la flèche d'un many2one : voile `.generic-form-overlay`, z-index 200,
  aucun `.modal-overlay`, focus sur le premier champ, Échap ferme) ; Vacances scolaires (**édition en
  ligne** du libellé et d'une date : PATCH 200, valeurs relues en base puis remises) ; assistant « Optimiser
  l'emploi du temps » (case en ligne, HTML du serveur avec encart et icônes, **groupe repliable** : résumé
  « jusqu'à 60 min… », déplié, nombres en minutes avec unité) ; projet d'accompagnement (**texte mis en
  forme**, dates, many2one avatar) ; **thème sombre** (fiche et liste). Aucune erreur de console liée au
  changement (seul le service worker échoue, comme avant).
- **Écarts et restes** :
  - les deux règles mortes ci-dessus (durée / créneau bordés dans la fiche, marges du HTML) : décision
    d'apparence non prise ;
  - en cellule, une durée de 0 sans `durationIncludeZero` n'a pas d'option (liste vide affichée) : constaté
    sur « Volumes par discipline », **antérieur** (même `includeZero`, même absence de `max` qu'avant) ;
  - le défaut d'un nouvel enregistrement par type (`useFormState.ts::initializeModel` : booléen, couleur,
    liste, durée, choix multiple) n'est pas porté par le registre ;
  - `labelInline` reste une variante de mise en page des booléens dans `FormFieldCells` (case avant le
    libellé), pas un widget ;
  - `GenericList.vue` n'est pas découpé (étape suivante), `useSearchableDropdown` et le cache des actions
    (GEN-6 point 4) non faits, consigne ;
  - suite complète du back non lancée (consigne).

### 23. GEN-1, étape 3 (liste générique découpée), GEN-6 point 4 (`useSearchableDropdown`, cache des actions des modèles) — vague 2 — fait

- **GEN-1 étape 3 — `GenericList.vue` : 3 827 → 582 lignes** (432 hors style), orchestrateur sans
  changement de comportement (props, évènements, DOM, classes et textes inchangés ; architecture.md
  § 15.AY). Sortis dans `components/list/` : `useListQuery.ts` (tri, page, taille de page, **la source de
  données de l'entrée 19** — `pickListData`, serveur ou mémoire, aucune seconde source —, total, erreur de
  filtre, lignes de la page et brouillons, lignes chargées par identifiant, fenêtrage virtuel de « Tout »),
  `useListGrouping.ts` + `useListTree.ts`, `useListSelection.ts` + `useListKeyboard.ts`, `useListColumns.ts`,
  `useInlineEdit.ts`, `ListToolbar.vue`, et pour le reste `ListHeader.vue` (en-tête, sur-en-têtes, sélecteur
  de colonnes, case indéterminée), `ListPagination.vue`, `useListFilters.ts`, `useListUrlState.ts` (état
  d'adresse), `useListTotals.ts`, `useListDataExchange.ts` (import/export, Ctrl+C, Ctrl+V), `useListActions.ts`
  (menu « Actions », actions par ligne), `useListFields.ts`, `listTypes.ts` (types, props et évènements
  — `defineProps<GenericListProps>()` / `defineEmits<GenericListEmits>()`). **Ordre de création des
  watchers gardé** (colonnes, regroupement, champs lus, état d'adresse, lignes annoncées, sélection) ; seul
  écart : la source de données est créée avant la restauration de l'adresse (elle en lit l'état) — inactive
  au serveur tant que `filtersReady` est faux, donc aucune requête de plus (Vacances scolaires : une
  seule lecture de la page au chargement). Les **dix-sept fichiers `GenericList.*.test.ts` passent sans retouche** ; un
  seul lit un détail interne (`GenericList.neededFields.test.ts` appelle `vm.toggleColumnVisibility`) :
  la fonction reste une liaison de premier niveau de l'orchestrateur pour lui. Imports morts retirés
  (`DurationInput`, `SearchableSelect`, `SearchableMultiSelect`, `BaseToggle`, `OwnedRelationField`, plus
  rendus par la liste depuis l'entrée 22). **Styles** : chaque règle suit son balisage (le badge de
  compte, commun aux deux barres, est écrit dans chacune ; `.btn-icon-only` des boutons de page dans
  `ListPagination.vue`, racine de `BaseButton`) ; règles mortes retirées, vérifiées sans élément du gabarit
  ni racine d'enfant direct : ancienne barre `.list-toolbar`/`.toolbar-title`/`.toolbar-left|right`/
  `.icon-selector`, ligne de filtres `.filter-*`, `.inline-switch`/`.inline-slider`/`.inline-color-select`/
  `.filter-color-select`/`.disabled-switch`, `.badge-*` (ils vivent dans `GenericListRow.vue` et les widgets).
  Les règles `.help-tooltip strong|em|code|ul|li` (contenu `v-html`, jamais atteint par un style limité)
  ont suivi telles quelles dans `ListHeader.vue` : déjà sans effet avant, non corrigées (changement visible).
- **GEN-6 point 4 — `composables/useSearchableDropdown.ts`** (architecture.md § 15.AZ) : ouverture,
  Échap, clic extérieur (capture), flèches avec défilement, Entrée, liste téléportée, défilement virtuel,
  options fournies / filtrées par un champ frère / cherchées au serveur, filtre, « Rechercher plus… »,
  création. Les composants gardent la valeur et son affichage : script de `SearchableSelect.vue` 454 → 208
  lignes, de `SearchableMultiSelect.vue` 470 → 249. Les différences d'avant sont des options
  (`query`, `filterOnlyWhenOpen`, `excluded`, `searchMoreOnQuery`, `selectTextOnFocus`, `onChoose`,
  `onCreated`, `afterCreate`). Deux alignements invisibles : les flèches qui rouvrent une liste fermée
  remettent la surbrillance en tête dans les deux (le choix unique y arrivait déjà par ses options
  recalculées) ; le repli d'une source filtrée compare les identifiants en texte dans les deux.
- **GEN-6 point 4 — `services/genericActions.ts`** : `useGenericActions(() => ressource)` (TanStack Query,
  clé `['genericActions', ressource]`, `staleTime`/`gcTime` infinis, sans nouvel essai, liste vide en cas
  d'erreur) pour `GenericList.vue`, `form/useFormActions.ts` (`ModelAction` y est réexporté, défini dans le
  service) et `GenericPivot.vue` (les actions ne sont plus lues après les lignes mais en parallèle).
  `invalidateGenericActions(queryClient)` : au changement de base (`DatabaseSwitcher.vue`) et à
  l'activation/désactivation d'un module (`AdminConsole.vue`) — tous deux suivis aujourd'hui d'un
  rechargement de page. `composables/currentQueryClient.ts` (client de l'application, sinon un client
  propre) sorti de `useServerListData.ts` et partagé. Seul effet de bord : l'avertissement de console de
  la fiche quand les actions ne se lisent pas a disparu (la liste et le tableau croisé n'en avaient pas).
- **Tests** : nouveaux `services/genericActions.test.ts` (3 : une requête pour plusieurs consommateurs,
  ressource changée et erreur, invalidation), `composables/useSearchableDropdown.test.ts` (4 : clavier en
  boucle et Entrée, filtre sans accents / Échap / clic extérieur, relation sans les valeurs choisies et
  entrées de pied au clavier, « Rechercher plus… » sur saisie selon l'option). Tests existants
  **inchangés** (GenericList, GenericForm, GenericPivot, SearchableSelect, SearchableMultiSelect).
  **Vitest : 998 réussis, 166 fichiers ; typecheck OK.** `vite build` (dans un dossier à part) puis bout en
  bout du bundle (`SKOLASTIX_E2E_BUNDLE=1 SKOLASTIX_E2E_DIST=<ce bundle>`) : **1 réussi**. Back non touché
  (commentaires des tests seulement lus) : pytest non relancé. Catalogues relevés : mêmes 564 textes
  communs et 288 de `timetable_base`, mêmes traductions (ordre et références seulement). Cliquet : ruff
  1 121, mypy 203, knip 0 (inchangés) ; **ESLint 1 153 → 1 061** (référence resserrée ; « hausses » sur
  `listTypes.ts` (2) et `useSearchableDropdown.ts` (6) : `any` déplacés — `ListItem`, `widgetParams`, valeur
  et enregistrement d'une option —, les autres remplacés par `ListItem`, `unknown` ou `errorMessage`).
- **Vérifié dans le navigateur** (copie de la base de démo dans le dossier temporaire de la session,
  bundle construit à part, uvicorn seul sur la copie, port 8767, administrateur local ajouté à la copie ;
  serveur arrêté ensuite, celui du port 8000 jamais touché) : Cours › Liste (vue arbre, page 2 et adresse
  `?page=2`, tri par matière `aria-sort`, « Tout » : 827 lignes en arbre puis fenêtre virtuelle de 34 lignes
  en liste, barre compacte, regroupement par matière : 30 groupes dépliés d'office, repli d'un groupe ;
  case de la page : 697 feuilles visibles, puis « Sélectionner les 827 lignes correspondantes » ; menu
  « Actions » : action groupée, Imprimer (827), Importer / Exporter (827), Dupliquer, Supprimer ; export CSV :
  `POST …/courses/export` 200 ; Ctrl+V simulé : assistant d'import ouvert avec `presse-papiers.txt`, annulé ;
  Ctrl+C : chemin atteint, le navigateur intégré refuse le presse-papiers — notification « Le navigateur a
  refusé l'accès au presse-papiers », comportement prévu) ; **une seule requête `courses/actions` pour la
  liste puis la fiche** (avant : deux), une seule `teachers/actions` pour la liste, la fiche et ses listes
  intégrées ; fiche d'un cours : many2one « Matière » (saisie « math », flèches, surbrillance, « Rechercher
  plus… » par Entrée : fenêtre avec la recherche, Annuler → valeur d'origine, fiche non modifiée),
  many2many « Classes / Divisions » (3E1 exclue des choix, entrées de pied, flèche haut en boucle, Échap) ;
  Salles (arbre : repli d'un nœud 69 → 47 lignes, dépli 69) ; Vacances scolaires (édition en ligne du
  libellé : un PATCH 200, puis remis) ; Enseignants › fiche › Horaires (deux listes intégrées en mémoire,
  cellule many2one en ligne : recherche, liste en ligne, Échap). Aucune erreur de console liée au
  changement (seul le service worker échoue, comme avant). Les vues arbre de la démo n'ont pas de cours
  composé à déplier (aucun cours n'a d'enfant dans la copie) : le dépli a été vérifié sur les salles.
- **Écarts et restes** :
  - `useListSelection.ts` (380 lignes) reste le plus gros composable : sélection à la souris, restaurée,
    sur le domaine et vérifiée au serveur sont liées par le même `selectedIds` ;
  - l'en-tête reçoit ses prédicats de colonne en props de fonction (`isColumnSortable`…), plutôt qu'un
    contexte : choix simple, à revoir si l'en-tête grossit ;
  - les règles `.help-tooltip strong|em|…` sans effet (contenu `v-html`) : décision d'apparence non prise ;
  - les types de champ restent définis deux fois (`ListField`, `FormField`) en attendant GEN-4 ;
  - le collage réel (Ctrl+V depuis un tableur) et la copie effective n'ont pas pu être faits dans le
    navigateur intégré (presse-papiers refusé) : couverts par `GenericList.dataExchange.test.ts` ;
  - suite complète du back non lancée (consigne).

### 24. SEP-3 points 1 et 2 (contrat typé de l'API, types générés, corps Pydantic), GEN-4 (schéma des `ui.json`, une seule définition des types d'écran, synonymes de libellé supprimés) — vague 2 — fait

- **SEP-3 point 1 — types générés** (architecture.md § 5.J). `openapi-typescript` **7.13.0** en dépendance
  de développement, version épinglée (pas de nouvelle vulnérabilité à `npm audit` : les 5 modérées
  restantes sont celles, antérieures, de `vue3-gettext`). Le schéma complet (3 Mo, 1 516 routes) n'est pas
  généré tel quel : `backend/app/core/api/contract.py::build_contract` en tire le **contrat**
  (`frontend/src/types/api.contract.json`, 92 ko, 46 routes, 53 schémas) — routes spécifiques (hors
  `/api/generic/`), schémas de lecture des ressources « cœur » (`TYPED_RESOURCES` : les 11 de
  `timetable_base/types.ts`), corps communs des routes génériques (`SHARED_SCHEMAS`) — sans textes des
  routes, titres, défauts, réponses d'erreur ni clés d'interface. Trois précisions sur les schémas de
  lecture typés : colonne `nullable: false` → obligatoire et non nulle ; relation possédée → identifiants ;
  champ calculé → type de l'annotation de retour de sa méthode. **Le schéma vivant n'est pas changé** :
  typer ses champs calculés (essayé puis retiré) changeait le rendu d'une vingtaine de champs
  (`interfaceTypeOf` : nombre, case à cocher, `array` sans widget…) — décision d'apparence, non prise.
  `npm run api:types` (`frontend/scripts/api-types.mjs`, sur l'environnement Python du dépôt) écrit le
  contrat et le JSON Schema des écrans, puis `src/types/api.generated.ts` et `src/types/ui.generated.ts`
  (`src/types/codegen.ts`, API Node d'openapi-typescript, `rootTypes`, `defaultNonNullable: false`).
  **Vérification de fraîcheur, la plus légère** : en deux moitiés dans les suites existantes, aucune
  étape de CI ajoutée (seulement documentée en tête de `ci.yml`) — `backend/tests/test_api_contract.py`
  compare le contrat commité au code (ignoré dans la passe « sans module », `x-skolastix-modules`),
  `src/types/codegen.test.ts` (Vitest, environnement node) régénère les types depuis les JSON commités.
  Le bundle ne contient pas openapi-typescript (vérifié).
- **Types écrits à la main remplacés** : `modules/timetable_base/types.ts` n'est plus que des alias des
  schémas de lecture générés (`ReadRecord<'teachers'>`…), précisés pour la grille par `Present` (relations
  de la projection `grid`) et `Provided` (`timeslot_id`), plus `student_piece` (propre à l'interface) et la
  forme de `underventilated_resource_ids`. **Dérives corrigées** : `Teacher.name` n'existait pas (seul
  `data.shallow.test.ts` l'employait, passé à `last_name`), `Group.school_id` non plus, `display_name` de
  `Group` / `ClassPart` déclaré obligatoire (le schéma le dit facultatif) ; `week_type`, `duration_minutes`, `is_pinned`
  correctement obligatoires. `types/index.ts` : `Panel` = `PanelConfig` généré + droits du serveur. Nouveau
  `types/api.ts` (`ApiSchema`, `ReadRecord`, `Present`, `Provided`). `timetable_solver/api.ts` : corps et
  réponses des 7 routes du calcul navigateur typés par le contrat (`SolverProblemKind` dérivé de
  l'énumération du serveur) ; `services/api.ts` : `CallPayload` pour `callInstanceMethod` /
  `callClassMethod` (deux `any` de moins).
- **SEP-3 point 2 — plus de `dict` libre** : `POST /api/solver/{kind}/result` reçoit `SolverResultBody`
  (`schedule`, `id_by_index` obligatoires ; `lease_id` facultatif dans le corps pour garder
  `SOLVE_LEASE_REQUIRED`) ; un corps incomplet ou mal typé est un 422 `VALIDATION_ERROR` avant toute
  écriture (avant : `KeyError` → 422 au message propre, `course_ids` converti à la main). Les 7 routes
  `/api/solver/*` du calcul navigateur déclarent leur réponse (`response_model`), `ClientSolveKind`
  (énumération) et `ReleaseBody.outcome` (énumération au lieu d'un motif). `simulate` / `apply` n'existent
  plus (entrée 8). **`args: Any` → `JsonValue`** : `CallPayload.args: List[JsonValue]`, `kwargs: Dict[str,
  JsonValue]` (la signature de chaque méthode reste son propre contrat : un type par méthode, non fait).
  `test_no_free_dict_request_body_left` vérifie qu'aucune route n'a plus de corps sans modèle nommé.
  Catalogue `timetable_solver` : le message « Champ manquant dans le corps de la requête » disparaît
  (132 → 131 textes).
- **GEN-4 — une seule définition** (architecture.md § 28.R). Modèles Pydantic `extra="forbid"`
  (`backend/app/core/modules/ui_schema.py`) pour chaque élément d'un écran, `Domain` / `Condition`
  vérifiés jusqu'aux opérateurs. Pas de bibliothèque JSON Schema ajoutée côté Python (`jsonschema`
  n'est pas installé) : **le JSON Schema est produit par ces modèles** (`ui.schema.json`, à côté de
  `ui.py`, générateur dédié sans `null` ni titres ni défauts parasites) et la validation est faite par
  les mêmes modèles — une seule source, pas de troisième définition : les types TypeScript sont générés
  depuis ce JSON Schema par le même openapi-typescript (présenté comme schémas d'un document OpenAPI
  3.1). `UiAssembler.validate()` → `validate_schema()` sur l'arbre **assemblé** ; `assemble()` vérifie
  l'enveloppe de chaque opération avant de l'appliquer. Messages : chemin lisible (ids des menus,
  panneaux, clés), module, clé, « Vouliez-vous dire … ? », clés permises, branches d'une union réunies,
  et le **module qui a écrit la faute** quand ce n'est pas celui de l'écran (réassemblage module par
  module, seulement en cas d'échec). Front : `types/ui.ts` reprend les types générés et définit
  **`FieldDef`** (`FormField` et `ListField` fusionnés ; 22 fichiers l'emploient), **`FieldType`**
  (`ScreenFieldType` retiré), `ListConfig` (+ `decorationParent`), `FormElement` ; reposent désormais sur
  le généré : `Panel`, `NotebookNode`, `TileConfig` (son `[key: string]: any` disparaît), `GuidedMenuNode`,
  la configuration de `GenericPivot`, `RelationColumn` (idem), `RowAction`, `ProjectedListConfig`,
  `ScreenPanelConfig`, `DetailPanelLike`. `formTypes.ts` ne garde que `LayoutElement` (nœud analysé),
  `listTypes.ts` les props et évènements.
- **Clés réellement lues** : le schéma a été construit en validant les `ui.json` réels et en relisant
  les lecteurs ; il ajoute aux types `filterByField`, `filters` (`listConfig`), `fixedFields`
  (`formConfig`), `rowActions` (déclarés par des modèles Python), `resource` / `type` / `emptyText` sur une
  colonne de widget relationnel (lus par `Many2ManyOrderedList` et `OwnedRelationField`, 23 + 1 + 1
  occurrences jusque-là hors de tout type). Aucune faute de frappe trouvée dans les `ui.json` livrés.
- **Synonymes supprimés — décision : `label`.** Odoo écrit `string` dans ses vues, mais ici le modèle
  déclare `info={"label": …}`, le schéma de l'API publie `label`, l'interface lit `FieldDef.label`, les
  colonnes des widgets et les tuiles disaient déjà `label` (et `label` était accepté en second recours sur
  un champ) : `label` domine. **249 occurrences migrées** (`string` 131, `overrideLabel` 118) dans les cinq
  `ui.json`, les mises en page Python de 4 assistants (`"label": N_(…)`), le test de
  `test_modules_mechanism.py`, le front (`formLayout.ts`, `FormLayoutGrid.vue`, `FormNotebook.vue`,
  `GenericForm.vue`, `SingleRecordForm.vue`, `GenericPivot.vue`, `useListColumns.ts`,
  `relationColumns.ts`) et 9 fichiers de tests. `string` / `overrideLabel` retirés de `DISPLAY_KEYS` ; une
  ancienne clé est refusée au démarrage avec la nouvelle. **Catalogues** : back (`python -m
  backend.app.core.i18n extract`) core 340/340, timetable_base 652/652 — mêmes textes, références
  seulement ; front (`npm run i18n:extract`) commun 563, timetable_base 287 — mêmes textes, références
  seulement (aucun texte retiré ni ajouté). `title` reste le titre des menus, panneaux et tuiles ; les
  clés `*Expr` restent acceptées (compatibilité de l'entrée 8).
- **Documentation** : architecture.md § 5.J (nouveau, contrat typé), § 28.R (nouveau, schéma des
  `ui.json`, clés canoniques, ajouter une clé), exemples passés à `label` (§ 5, § 15 : libellé nul, groupe
  repliable, onglets, colonnes de la fenêtre de liste, tableau croisé, champs techniques, collage),
  tableau de la structure du front (§ 15.AV/AX/AY) ; spec.md (§ 16 : structure vérifiée au démarrage,
  `label` ; clés de `listConfig` / `formConfig`) ; en-tête de `.github/workflows/ci.yml`.
- **Tests** : back — nouveaux `tests/test_ui_schema.py` (10 : tous les `ui.json` des modules, chargés ou
  non ; arbre assemblé ; schéma commité à jour ; faute de frappe avec chemin, suggestion et clés
  permises ; deux synonymes ; libellé nul permis, nombre refusé ; domaine mal formé ; clé d'opération ;
  module fautif nommé ; aucun synonyme restant), `tests/test_api_contract.py` (6), `test_client_solve_lease.py`
  (+1 : corps validé par son modèle, puis enregistré) ; `test_untranslated_texts.py` (2 titres de schéma
  admis). Lancés : `test_ui_json`, `test_ui_schema`, `test_api_contract`, `test_modules_mechanism`,
  `test_modules_activation`, `test_modules_upgrade`, `test_i18n`, `test_untranslated_texts`,
  `test_ui_conditions`, `test_ui_menu_access`, `test_ui_schema_cache`, `test_menu_help_links`,
  `test_settings_form`, `test_api`, `test_generic`, `test_error_codes`, `test_error_handlers`,
  `test_query_budgets`, `test_wizard_html_escaping`, `test_client_solve_lease` : **421 réussis** (dont
  `test_untranslated_texts` relancé seul après l'ajout du titre du contrat : 16 réussis) ;
  `test_solver_config`, `test_wasm_score_parity`, `test_access_control` : **76 réussis**. Front —
  nouveau `src/types/codegen.test.ts` (2) ; tests adaptés (`GenericForm.*`, `GenericWizard`,
  `OwnedRelationField`, `data.shallow`, `listFields`, `tiles`, `screenFields`, `useListFormScreen`).
  **Vitest : 1 000 réussis, 167 fichiers ; typecheck OK.** `vite build` (dans un dossier à part) puis bout
  en bout du bundle (`SKOLASTIX_E2E_BUNDLE=1 SKOLASTIX_E2E_DIST=<ce bundle>`) : **1 réussi**. Cliquet :
  ruff 1 121, mypy 203, knip 0 (inchangés) ; **ESLint 1 061 → 1 047** (référence resserrée ; « hausse »
  sur `types/ui.ts` : les deux `any` de `FieldDef` — `widgetParams`, valeur d'une option —, déplacés de
  `formTypes.ts` / `listTypes.ts`).
- **Vérifié dans le navigateur** (copie de la base de démo dans le dossier temporaire de la session,
  bundle construit à part, uvicorn seul sur la copie, port 8768, administrateur local ajouté à la copie ;
  serveur arrêté ensuite, celui du port 8000 jamais touché) : fiche MEF (groupes « Identification »,
  « Effectifs », onglets « Services MEF » / « Classes liées » — anciens `string` ; liste intégrée des
  services sans libellé, pleine largeur — ancien `overrideLabel: null`) ; tableau croisé « Heures par
  professeur / division » (en-têtes « Professeur », « Matière », « Temps / élève hebdo » — anciens
  `overrideLabel` de `row` et `columns`) ; TRMD (23 en-têtes de colonnes, sur-en-têtes compris — anciens
  `overrideLabel` de colonnes) ; assistant « Optimiser l'emploi du temps » (groupe repliable « Paramètres
  avancés » d'un assistant Python, ancien `string`), fermé sans lancer. Aucune erreur de console liée au
  changement (seules celles d'avant la connexion).
- **Écarts et restes** :
  - champs calculés non typés dans le schéma **vivant** (seulement dans le contrat) : les typer changerait
    le rendu d'une vingtaine de champs, décision d'apparence à prendre ;
  - les réponses des autres routes spécifiques (`whoami`, console d'instance, assistant IA, PDF…) n'ont pas
    de `response_model` : leurs types générés valent `unknown`. Leurs corps (`LocalLoginPayload`,
    `ChatPayload`…) sont générés mais pas encore employés par leurs appelants ;
  - l'appel de méthode reste typé « valeurs JSON » ; un type par méthode demanderait de publier chaque
    signature ;
  - les `widgetParams` déclarés par les modèles Python (`info={"widgetParams": …}`) ne passent pas par le
    schéma des écrans (seuls ceux des `ui.json`) ; les mises en page des assistants Python non plus ;
  - les messages de Pydantic dans les erreurs de type (« Input should be a valid boolean… ») restent en
    anglais (message de développeur, au démarrage) ;
  - suite complète du back non lancée (consigne).

### 25. MOD-4 points 1 à 5 (porte `core.models` réservée au socle, API publiques, routes en double, règle France, tests rangés, outil hors de `backend/app`) — vague 2 — fait

- **Point 1 — `core.models` réservé au socle.** Relevé par analyse `ast` : 59 instructions
  `from backend.app.core.models import …` donnaient **328 noms de modèles métier**, toutes dans des
  tests (47 fichiers, dont 12 dans les `tests/` des modules ; aucun code applicatif). Réécrites par un
  script (dans le dossier temporaire de la session, non versionné) : chaque nom part vers le fichier qui
  définit sa classe (`Base.registry`, aucun nom ambigu), les noms du socle restent, imports dans des
  fonctions compris (indentation gardée), parenthèses au-delà de 110 caractères ; aucun commentaire
  intérieur perdu (vérifié). `core/models/__init__.py::__getattr__` lève maintenant une **`ImportError`**
  qui donne le bon chemin (« Teacher est un modèle métier : l'importer depuis son module, « from
  backend.app.modules.base_school.models.teacher import Teacher »… ») ; `ImportError` et non
  `AttributeError`, que `from … import …` remplacerait par son message générique ; un nom inconnu
  reste un `AttributeError` (`hasattr` inchangé). Aucune chaîne ni `getattr` ne visait le paquet.
  **Cycle d'import trouvé et corrigé à la racine** : un fichier qui importe d'abord un modèle de module
  (`backend.app.modules.base_school.models.discipline`, premier import d'un test) échouait
  (`cannot import name 'Parent' from partially initialized module`), et `timetable_preparation` /
  `timetable_french` aussi (place des champs d'extension). `backend/app/modules/__init__.py` importe
  donc `backend.app.core.models` en premier (socle, puis modules de l'instance dans l'ordre des
  dépendances ; sans effet pendant `load_modules`, le paquet étant déjà dans `sys.modules`). Vérifié en
  processus neuf pour un modèle de chaque module, `timetable_solver.executor`, `backend.app.main` et
  `backend.app.core.models`. `test_architecture.py` voit de nouveau ces dépendances : celles des tests
  de modules sont conformes aux manifestes (test vert). Nouveaux tests : aucun modèle métier importé
  de `core.models` dans `backend/`, `desktop/`, `tools/` (imports non exécutés compris) ; refus à
  l'exécution avec le chemin.
- **Point 2 — API publiques et routes.**
  - `require_course_access` (timetable_base) devient le contrôle public du socle
    **`core/access_control.py::require_model_access(db, Model, operation)`** (mêmes règles :
    lecture permise malgré un domaine, écriture refusée si le droit a un domaine, `RuntimeError` sans
    drapeau d'utilisateur) ; appelé par `timetable_base/timetable_routes.py` (élève), `Course.reset_placements`,
    `timetable_solver/solver_routes.py` (×4) et `timetable_solver/timetable_routes.py` (×3) ;
    `timetable_base/models/course_access.py` supprimé. Messages : « Droit « {operation} » refusé sur
    {tablename}. » (texte du socle déjà traduit) et « Cette action porte sur tous les enregistrements
    de {tablename}, or votre droit « {operation} » y est restreint à une partie d'entre eux. »
    (nouveau, traduit) ; les deux textes propres aux cours quittent le catalogue `timetable_base`.
  - `base_school.models.group` : `_partition_code` → **`partition_code`**,
    `_find_or_create_specialty_partition` → **`find_or_create_specialty_partition`**, et aussi
    `_ensure_specialty_class_parts` → **`ensure_specialty_class_parts`** (importée elle aussi par
    `timetable_preparation`, non citée par l'audit) ; docstrings « API publique de `base_school` ».
    Le nouveau test a trouvé deux autres noms privés traversant une frontière : `exclusive_mode._utcnow`
    (lu par les routes du calcul et leurs tests) → **`utcnow`**, et `reports.base._stylesheet` (lu par
    les tests du rapport « Emploi du temps », une fois déplacés dans `timetable_base`) →
    **`report_stylesheet`**.
  - `test_no_private_name_imported_from_another_module` : refuse `from <autre module ou socle> import _x`
    dans tout `backend/app` (tests des modules compris ; `_` de la traduction permis). Contre-épreuve :
    un fichier de module qui importe `_subjects_discriminant` de `base_school`, et un test qui importe
    `Course` de `core.models`, sont nommés par les tests (fichiers retirés ensuite).
  - **Routes en double** : `core/route_guard.py::assert_unique_routes(app)`, appelé par le `lifespan`
    après `assert_all_routes_scoped` ; même méthode et même chemin (noms des paramètres ignorés) →
    refus de démarrer, avec les deux fonctions nommées. L'application réelle : 1 866 couples
    (méthode, chemin), aucun doublon. Tests dans `test_route_guard.py` (+3 : doublon de deux routeurs
    sous `/api/timetable`, même chemin autre méthode, application réelle).
  - **Préfixe par module (`/api/timetable_solver/…`) : non fait** (voir restes).
- **Point 3 — règle France** : `architecture.md` § 28.S, point 3 : tableau de ce qui est « socle
  scolaire » bien que d'origine française (MEF et `MefService`, nomenclatures au format SIECLE dans
  `base_school` ; TRMD, HSA, ARE, ARA, Pacte dans `timetable_preparation`) et pourquoi ; règle pour la
  suite (import/export avec un outil national, identifiants propres à ces échanges, règle
  réglementaire nouvelle → `*_french` ; une notion nouvelle : équivalent à l'étranger → socle, sinon
  `*_french`). Rien déplacé (décision de l'audit).
- **Point 4 — tests rangés.** Critère retenu (§ 28.S, point 4) : un test vit avec **le code qu'il
  vérifie**. 17 fichiers déplacés par `git mv` (indexés, non commités) : vers
  `timetable_base/tests/` `test_alternation`, `test_classroom_closure`, `test_composition_mode`,
  `test_course_constraint_ids`, `test_course_display_name`, `test_delete_impact`, `test_grid_settings`,
  `test_half_board`, `test_reports_timetable`, `test_sites`, `test_student_course_adjustment`,
  `test_subject_constraint_ids`, `test_subject_constraint_summary` ; vers `base_school/tests/`
  `test_period_calendar`, `test_ref_countries` (chemin du module relu par `__file__` corrigé),
  `test_student_class_part_link` ; vers `timetable_preparation/tests/` `test_teacher` (il lit
  `TeacherAra`/`TeacherAre`). Restent dans `backend/tests/` (87 fichiers sur 104) : le socle, y compris les
  tests du socle qui prennent des modèles métier comme cobayes (droits, ORM, API générique, import et
  export, rapports, modules, i18n, domaines…), et les transverses (`test_architecture`,
  `test_modules_activation`, `test_query_budgets`, `test_api`, `test_student_without_division`).
  **Écart avec l'audit** : il comptait « 47 des 76 fichiers » d'après leurs imports de modèles
  métier ; aujourd'hui, la plupart des fichiers qui importent un modèle métier testent un mécanisme
  du socle (le modèle y sert de cobaye) et restent ; seuls 17 testent le code d'un module. Découverte pytest : rien à
  changer (`pytest.ini` parcourt déjà `backend/app/modules`, `backend/conftest.py` couvre les deux
  arbres, `backend/app/modules/conftest.py` ignore les tests d'un module non chargé, les fixtures
  partagées s'importent de `backend.tests.db_test_utils` ; aucun test ne dépendait d'un autre fichier
  de `backend/tests/` sauf `test_ref_countries`). Les marqueurs `requires_modules("base_school_french")`
  des fichiers déplacés restent : leurs données de départ écrivent `School.uai`. **Passe « sans
  module » en CI** : elle existait déjà (entrée 10, travail `backend`, matrice `socle`) ; `ci.yml` non
  modifié.
- **Point 5 — outil hors de `backend/app`.** `timetable_solver/models/compare_solver_engines.py` →
  `backend/tools/compare_solver_engines.py` (`git mv`, à côté des autres bancs de mesure ;
  `backend/app` seul est copié dans les paquets), lancé par `python -m backend.tools.compare_solver_engines`
  (`--help` vérifié) ; exclusions et commentaires retirés de `deploy/deb/build_deb.sh` et
  `desktop/windows/build_windows_package.sh` ; exception de `test_untranslated_texts.py` retirée (le
  test ne parcourt que `backend/app`) ; renvois de `requirements-with-timefold.in` et
  `architecture.md` (§ 9.D, arbre du § 26, § 26.F) mis à jour. **Pile d'appels de
  `course_placement_adapter.py`** : déjà corrigée à l'entrée 5 (journalisée, `HeatmapUnavailableError`,
  500 générique), vérifiée ; le gestionnaire `INTERNAL_ERROR` n'envoie rien de l'exception. Java et
  `java_heatmap_hook/` non touchés.
- **Corrigé en passant** : `test_error_codes.py::test_every_literal_code_in_the_source_is_declared`
  échouait dans la passe « sans module » (antérieur à cette entrée, venu de l'entrée 20) : la
  docstring d'`AppError` (`core/errors.py`) écrivait `code="SOLVE_LEASE_LOST"`, un code déclaré par
  `timetable_solver`, absent de cette passe ; l'exemple est réécrit sans motif reconnu.
- **Tests et résultats.** Nouveaux : `test_architecture.py` (+3 : aucun modèle métier par
  `core.models`, refus avec le chemin, aucun nom privé d'un autre module), `test_route_guard.py` (+3,
  routes en double) ; adaptés : `test_access_control.py` (message du refus « tous les
  enregistrements de courses »), `test_untranslated_texts.py`, `test_client_solve_lease.py`
  (`utcnow`), `test_reports_timetable.py` (`report_stylesheet`), `test_ref_countries.py` (chemin).
  Lancés par petits lots, **après la dernière modification** : architecture, `base_school/tests`,
  `timetable_preparation/tests`, `test_sts_export`, quatre fichiers de `base_school_french/tests` :
  **411 réussis** ; `timetable_base/tests` (13 fichiers déplacés) : **306 réussis** ; droits, avatar,
  import/export, noms, domaines, modèles d'export, identifiants externes, projection, recherche,
  groupe Gestionnaire, préchargement : **317 réussis, 1 ignoré** ; activation et mécanisme des
  modules, lectures ORM, noms des relations, rapports, langue du destinataire, listes restreintes,
  garde des routes, confirmations, élève sans classe, menu, textes non traduits, utilisateurs, codes
  d'erreur, i18n : **269 réussis** ; `test_api`, `test_api_contract`, `test_client_solve_lease` :
  **134 réussis** ; `test_query_budgets`, `test_spa_and_lazy_engines`, `test_solver` : **249
  réussis** (budgets inchangés : aucune route n'a changé de nombre de requêtes). Avant la remise en
  ordre des imports (voir cliquet), les mêmes lots plus `test_modules_upgrade`, `test_pdf_pool`,
  `test_startup_checks`, `test_system_mode_sessions`, `test_ui_json`, `test_generic`, `test_ui_schema`
  étaient verts. **Passe « sans module »** en local (instance réduite à `base_school` et
  `timetable_base`, bases dans le dossier temporaire de la session, créées par `init_db`) : **789
  réussis, 37 ignorés, 1 échec** (le `test_error_codes` ci-dessus) ; relancée en entier après la
  correction et la dernière modification : **790 réussis, 37 ignorés, en 3 min 05** (671 réussis à
  l'entrée 10). Les bases de cette passe ont été créées dans le dossier temporaire, jamais celles du
  dépôt.
- **Cliquet** : ruff **1 121 → 1 108** (référence resserrée par `--update` : les « hausses » signalées
  sont les 17 fichiers déplacés et l'outil, mêmes erreurs sous un autre chemin, comparées une à une à
  leur ancienne entrée ; une seule vraie hausse, `test_sites.py`, corrigée). Les blocs d'imports
  réécrits par le script, souvent placés au milieu d'un bloc trié, ont été triés par `ruff --select I
  --fix` **dans les seuls fichiers où ils créaient une erreur** (13 fichiers de tests et
  `spa_bundle_bootstrap.py`) ; deux imports de code applicatif remis à leur place à la main. mypy
  203, ESLint 1 047, knip 0 (inchangés). Front non modifié (aucune route ni adresse changée) : ni
  vitest ni typecheck relancés.
- **Documentation** : `architecture.md` § 28.S (nouveau : les cinq points), § 28.D (renvoi), § 28.F
  (fin de la compatibilité de `core.models`), § 18.F, § 15.O bis et tableau des codes d'erreur
  (`require_model_access`), § 9.D, arbre du § 26 et § 26.F (outil de comparaison), chemins des tests
  déplacés (§ 10.E, § 15.AJ, § 28.I) ; `spec.md` (lot 1 des sites : chemin du test ;
  `partition_code` ×2) ; catalogues `core` (+1 texte, traduit) et `timetable_base` (−2). `AGENTS.md`
  non modifié (aucun renvoi vers un fichier déplacé).
- **Écarts et restes** :
  - **préfixe par module** (`/api/timetable_solver/…`, « à terme » dans l'audit) **non fait** : il
    change les adresses lues par `timetable_solver/api.ts`, le Worker du calcul et de l'aide au
    placement (`/api/solver/*`, bail renvoyé à la fermeture de la page), les tests de bout en bout,
    le contrat typé et les commentaires du code Rust ; il faut aussi décider du sort des onglets et
    applications installées encore sur l'ancienne interface (404 jusqu'au rechargement, ou anciennes
    adresses gardées un temps). Le risque réel qu'il visait — deux routes identiques dont l'une est
    ignorée en silence — est couvert par `assert_unique_routes` ;
  - **données de départ des tests** : la plupart des tests déplacés gardent
    `requires_modules("base_school_french")` parce que leur établissement de test porte `School.uai`
    (obligatoire quand ce module est chargé) ; une fabrique d'établissement qui n'écrirait `uai` que si
    le module est chargé les ferait tourner aussi dans la passe « sans module » (une trentaine de
    fichiers concernés, non fait) ;
  - le refus d'un modèle métier par `core.models` n'est plus une compatibilité : un module tiers ou un
    script local qui importait encore ainsi échoue, avec le bon chemin dans le message ;
  - les déplacements faits par `git mv` sont **indexés** (non commités) ;
  - suite complète du back non lancée (consigne).

### 26. GEN-6 point 2 — unicité déclarative (`_unique`), messages des contraintes existantes — vague 2 — fait

- **Mécanisme** (`core/models/unique.py`, nouveau ; architecture.md § 5.K). `_unique = [(nom, (colonnes…),
  N_(message))]` sur le modèle, l'équivalent des `_sql_constraints` d'Odoo. `Base.__init_subclass__`
  ajoute `UniqueConstraint(*colonnes, name=nom)` au `__table_args__` **avant** la construction de la
  table (tuple, dict ou tuple terminé par un dict ; nom déjà présent → refus) : l'indexation automatique
  des clés étrangères (BACK-3) voit la règle et ne pose plus d'index sur une clé étrangère placée en
  tête. Les règles sont inscrites par nom **et** par (table, ensemble des colonnes) ; deux règles sur les
  mêmes colonnes d'une table, un nom de plus de 63 caractères, une règle mal formée : refus à la
  déclaration. `ModelExtension` refuse `_unique` (une contrainte en base ne suit pas l'activation d'un
  module base par base).
- **Message.** `UniqueViolationError(AppError, ValueError)`, code déclaré **`UNIQUE_VIOLATION`** (400, comme
  `VALIDATION_ERROR` et `INTEGRITY_ERROR`), `details.constraint` et `details.columns`.
  `CRUDMixin.create()`/`update()` la lèvent à la place de l'`IntegrityError` (une autre violation d'intégrité
  est relancée telle quelle) ; le gestionnaire d'`IntegrityError` de l'API et l'import générique
  (`_error_message`, qui renvoyait le texte brut du moteur) font la même traduction. **Reconnaissance**,
  méthode retenue pour les deux moteurs : PostgreSQL — état `23505`, nom de la contrainte dans le
  diagnostic de psycopg (`diag.constraint_name`), à défaut table + clé (`Key (a, b)=`) ; SQLite — table et
  colonnes du message `UNIQUE constraint failed: t.a, t.b` (dans n'importe quel ordre), ou le nom pour un
  index sur une expression ; `sqlite_errorname` écarte `NOT NULL`, `CHECK`, clé étrangère. Unicité non
  déclarée (colonne `unique=True`) : message tiré des libellés (« La valeur du champ « Code Enseignant »
  est déjà utilisée par un autre enregistrement. ») ; sans modèle : description du code.
- **Contrôles remplacés** (plus de requête avant l'écriture) : les 8 de l'audit — `MefService` (MEF,
  matière), `Service` (service MEF, lien MEF/classe), `Teacher` (nom, prénom, date de naissance),
  `ServiceRepartition` (service, périodicité, regroupement, durée), `SpecialtyGroupConfig` (spécialité,
  niveau), `RefCity` de `base_school` **et** celui de `base_school_french` (supprimé : une seule règle,
  nom + code postal) — et **4 de plus, du même patron, non comptés par l'audit** : `MefDivision` (MEF,
  classe), `StudentSpecialtyChoice`, `StudentParentLink`, `StudentClassPartLink`. Plus la ligne de
  contraintes horaires d'une ressource (`resource_constraints`, reste de l'entrée 16). **Exception gardée**
  : la paire de sites garde `_refuse_duplicate_pair` (consigne) ; elle reçoit aussi un message en base.
  Constat : la paire est **déjà** rangée dans l'ordre des identifiants (`_order_sites`, CHECK
  `from_site_id < to_site_id`) — la condition que l'audit posait pour s'en passer est remplie ; le
  contrôle fait main est donc redondant (à retirer si on le décide).
- **Contraintes existantes** : les 14 `UniqueConstraint` réelles (l'audit en comptait 23 ; le décompte
  actuel donne 14 contraintes de table nommées, plus l'index unique des périodes) passent dans `_unique`
  **sous le même nom** (aucun renommage en base) et reçoivent un message ; l'index
  `uq_periods_type_school_code` (entrée 14) devient une règle du même nom. 25 règles en tout. Messages
  nouveaux, traduits : filtres, modèles d'export, correspondances d'import, identités de connexion, liens
  de parties de classe, contraintes entre matières, salles demandées, réglages d'un jour, créneaux,
  pondérations, préférences de niveau, budgets TRMD, code de période, ligne de contraintes.
- **Bases existantes** (`core/modules/schema.py`, architecture.md § 28.C). `missing_schema` signale une
  règle nommée absente (ni ce nom, ni une contrainte / un index unique sur les mêmes colonnes) ;
  `add_missing_schema` examine **d'abord toutes** les tables concernées (`check_no_duplicates`,
  `find_duplicate_rows` : lignes entièrement renseignées seulement), refuse s'il y a des doublons
  (`DuplicateRowsError` : table, colonnes, nom de la règle, nombre et identifiants — **jamais les valeurs**,
  qui finiraient dans le message 503 de la base), puis crée un **index unique du même nom** (SQLite
  n'ajoute pas de contrainte de table sans recréer la table ; une base neuve a la contrainte de table).
  Une règle sur une colonne ajoutée dans le même passage est examinée après l'ajout. **Migrations** (écrites
  avant de monter les manifestes) : `base_school` **1.13.0** et `timetable_preparation` **1.1.0**
  (`post_drop_foreign_key_indexes_covered_by_unique.py`, nouveau helper `drop_index_covered_by_unique`)
  retirent les index de clé étrangère que les règles rendent redondants (`ix_mef_services_mef_id`,
  `ix_mef_divisions_mef_id`, `ix_services_mef_service_id`, `ix_student_specialty_choices_student_id`,
  `ix_student_parent_links_student_id`, `ix_student_class_part_links_class_part_id`,
  `ix_service_repartitions_service_id`, `ix_specialty_group_configs_subject_id`), seulement si la règle est
  en base ; `timetable_base` 1.12.0 : `post_delete_orphan_resource_constraints` renommé **`pre_`** (`git
  mv`) pour retirer les doublons de lignes de contraintes avant que la règle ne soit créée.
- **Essai sur une copie de `timetable.db`** (dossier temporaire de la session, configuration d'instance
  pointant dessus, `python -m backend.app.core.modules sync --db demo`) : aucune des 11 tables n'avait de
  doublon ; mise à niveau faite (base_school 1.12.0 → 1.13.0, timetable_base 1.11.0 → 1.12.0,
  timetable_preparation 1.0.0 → 1.1.0), les 11 index uniques créés, les 8 index de clé étrangère retirés ;
  rejeu : « déjà à jour » (les 14 contraintes existantes reconnues par leur nom). Seconde copie avec un
  enseignant et un lien MEF/classe en double : « ✗ dup : échec, base restaurée (… - teachers (last_name,
  first_name, birth_date), contrainte uq_teachers_identity : 2 lignes identiques, id 1, 90 - mef_divisions
  (mef_id, division_id), contrainte uq_mef_divisions_mef_division : 2 lignes identiques, id 1, 42) »,
  versions inchangées. **La vraie `timetable.db` a été mise à niveau** par le serveur de développement
  lancé (`uvicorn --reload`) dès le changement des manifestes (base_school 1.13.0, timetable_base 1.12.0,
  timetable_preparation 1.1.0 constatés) — sans doublon, donc sans incident.
- **Vérifié** : import générique (message de la règle par ligne, au lieu de « Refusé par la base de
  données : UNIQUE constraint failed… ») ; écritures simultanées (une session vérifie, l'autre écrit et
  valide, la première écrit : refus par la base, SQLite fichier et PostgreSQL) ; route générique POST et
  PATCH (400 `UNIQUE_VIOLATION`, message français, anglais avec `Accept-Language: en`). **Assistant IA** :
  ses outils sont en lecture seule (`list_resources`, `describe_resource`, `search_records`, `get_record`,
  `aggregate`), il ne peut pas provoquer de doublon ; une erreur d'outil lui est transmise par
  `error.message` (le message de l'enveloppe, `harness.ts`), donc le message traduit s'il écrivait un jour.
- **Changements de comportement** (spec.md « RefCity », « Teacher », nouvel FR-023 bis) : une ville sans
  code postal et un enseignant sans prénom ne sont plus contrôlés (deux NULL distincts ; l'ancien contrôle
  comparait `IS NULL`) ; avec `base_school_french`, le code INSEE n'entre plus dans la règle des villes
  (deux homonymes au même code postal sont des doublons même de codes INSEE différents ; deux villes sans
  code postal de même nom et même INSEE ne le sont plus) ; le message des villes ne cite plus le nom ni le
  code postal (« Une ville du même nom avec le même code postal existe déjà. ») ; `MefDivision` passe à
  `__copyable__ = False` (sa copie violait toujours la règle ; `test_copy.py` l'a relevé) ; la violation
  arrive au premier vidage de session, **avant** les `@constrains` (un test de `test_service.py` qui
  créait un doublon pour tester une autre règle a été ajusté).
- **Tests.** Nouveaux : `backend/tests/test_unique_constraints.py` (56 : déclaration et refus, contrôles
  écrits à la main disparus, noms gardés, **chaque règle** reconnue sous SQLite — deux ordres de colonnes —
  et sous PostgreSQL, avec sa traduction anglaise ; repli PostgreSQL par table et clé ; autres violations
  non prises ; messages par libellés et par défaut, traduits ; ORM création et modification ; NULL ; plus
  de requête de vérification ; import ; écritures simultanées SQLite et PostgreSQL ; nom de la règle sous
  PostgreSQL ; API POST/PATCH, français et anglais ; mise à niveau SQLite et PostgreSQL avec refus des
  doublons, rejeu, reconnaissance par nom ou par colonnes), `base_school/tests/test_unique_rules_migration.py`
  (3, SQLite et PostgreSQL), `timetable_preparation/tests/test_unique_rules_migration.py` (2),
  `timetable_base/tests/test_resource_constraint_unique.py` (2). Adaptés : `test_error_handlers.py`
  (clé étrangère → `INTEGRITY_ERROR` ; règle déclarée et colonne `unique` → `UNIQUE_VIOLATION`, sans SQL
  ni valeur), `test_period_calendar.py` (`UniqueViolationError` et son message ; état « avant 1.12.0 » par
  `drop_sqlite_unique_constraint`, nouvel outil de `db_test_utils.py`, avec `postgres_server_available`),
  `test_wizard_eleves_import.py` (règle des villes), `test_service.py`, `test_generic_projection.py`
  (règle retirée avant d'insérer des doublons ; ce fichier ne passe pas sous PostgreSQL, antérieur : clés
  étrangères des données de départ). Résultats, **après la dernière modification**, par lots : unicité,
  migrations, gestionnaire et codes d'erreur, copie, import/export (5 fichiers), projection : **202
  réussis, 1 ignoré** (PostgreSQL non configuré pour un test d'import) ; `base_school`,
  `base_school_french`, `timetable_preparation` : **401 réussis** ; `timetable_base`, `timetable_french`,
  `llm_base` : **418 réussis** ; i18n, textes non traduits, architecture, budgets de requêtes, `test_api`,
  lectures ORM, utilisateurs, filtres, modèles d'export, authentification : **249 réussis** ; montée et
  mécanisme des modules, activation, connexion SQLite, identifiants externes : **136 réussis**. Avant la
  dernière retouche (forme des `except` de `create`/`update`, sans effet sur le comportement) : `test_solver.py`
  **216 réussis**, collecte et moteurs demi-pension et sites, règles des deux moteurs : **143 réussis**,
  `test_api`, contrat, `test_generic`, droits : **168 réussis**, quatorze autres fichiers du socle
  (confirmations, validation, élève sans classe, champs d'audit, restauration…) : **171 réussis**.
  **Budgets de requêtes** : inchangés (aucune route mesurée n'écrit dans une table concernée) ; le test
  `test_no_query_is_spent_on_a_check_before_writing` vérifie qu'une création ne lit plus la table.
  Catalogues : 18 textes nouveaux traduits en anglais (socle 7, `base_school` 3, `timetable_base` 5,
  `timetable_preparation` 3) ; `stats` : tous à 100 %. Cliquet : ruff 1 108, mypy 203, ESLint 1 047,
  knip 0 (= références). Front non modifié (aucun code ni message lu par l'interface : elle affiche
  `message`) : ni vitest ni typecheck relancés.
- **Documentation** : `architecture.md` § 5.K (nouveau), § 10.E (code de période), § 15.AM (lien MEF/classe
  non duplicable), § 18.J (table des codes : `UNIQUE_VIOLATION`, `INTEGRITY_ERROR` précisé), § 28.C
  (ajouts automatiques), renvoi `pre_delete_orphan_resource_constraints` ; `spec.md` FR-023 bis (nouveau),
  FR-023 (lien MEF/classe), « RefCity », « Teacher ».
- **Écarts et restes** :
  - **index unique et non `UniqueConstraint`** pour une base existante : la déclaration produit bien une
    `UniqueConstraint` nommée (base neuve), mais la mise à niveau crée un index unique du même nom
    (SQLite ne sait pas ajouter une contrainte sans recréer la table, ce qui perdrait les colonnes des
    modules non chargés) ; même nom, même protection, même reconnaissance ;
  - **doublons existants : refus**, pas de nettoyage d'office (sauf lignes de contraintes horaires, déjà
    décidé à l'entrée 16). Une base refusée reste indisponible (503) jusqu'à la correction des doublons
    en SQL, puis `sync` : aucun outil dans l'application pour les corriger ;
  - un **index de clé étrangère redondant** subsiste dans les bases anciennes pour `periods.period_type_id`
    (règle de l'entrée 14, hors de ce lot) ;
  - les messages ne citent plus de valeur (la violation reconnue par la base ne les donne pas de façon
    fiable) ;
  - la passe PostgreSQL complète de la suite n'a pas été lancée ; les tests PostgreSQL du mécanisme
    créent leur propre base jetable ;
  - suite complète du back non lancée (consigne) ; navigateur non utilisé.

### 27. TRANS-2 point 3 — `architecture.md` découpé sans renuméroter, test des renvois, listes générées — vague 2 — fait

- **Découpage.** `specs/architecture/` : 34 fichiers, un par section (`01-vision.md` … `34-jeu-demonstration.md`,
  noms courts sans accents, numéro sur deux chiffres pour l'ordre), coupés par script aux titres `## N.` hors
  des blocs de code ; contenu **identique** (vérifié : la concaténation des fichiers redonne l'ancien texte,
  aux seuls séparateurs `---` entre sections près), plus une ligne de retour au sommaire en tête de chaque
  fichier. `specs/architecture.md` (87 lignes au lieu de 12 886) : en-tête, vue d'ensemble, mode de lecture
  (on suit le numéro), une ligne « par numéro » (1 à 34), puis les sections par thème, comme l'audit —
  vue d'ensemble §§ 1, 2, 7, 23 ; socle §§ 5, 11, 16 à 19, 24, 25, 28, 29 ; calcul §§ 4, 8, 10, 12 à 14,
  20, 21, 26 ; interface §§ 6, 15, 30 à 32 ; exploitation §§ 3, 9, 22, 27 ; métier §§ 33, 34 (les 34
  sections existantes, aucune oubliée). **Liens** : aucun lien `#ancre` interne ni entrant
  (`architecture.md#…`) dans le dépôt ; les liens relatifs des sections (autres specs, archive, audit,
  `generic.py`) préfixés de `../`, tous vérifiés. Liens entrants vers `specs/architecture.md` (README,
  AGENTS, `user_doc/`, site, code) : toujours justes (le sommaire) ; README § 27.G pointe désormais
  sur `27-deploiement.md`. Le site VitePress ne dépend pas de `specs/` (seulement un lien GitHub vers
  `architecture.md`, toujours valide) ; l'assistant IA n'indexe que `user_doc/`. Aucun test ne lisait
  `architecture.md`.
- **Test des renvois** — `backend/tests/test_architecture_docs.py` (pytest, donc en CI sans étape de plus ;
  ~6 s) : (1) un fichier par numéro, titre `## N.` conforme, tous cités au sommaire, liens du sommaire
  valides ; (2) chaque « architecture.md § N » / « § N.X » (lettres, `J.1`, `C bis`) des fichiers suivis
  ou nouveaux non ignorés — code, tests, documents, archive comprise ; « audit_architecture.md § » exclu —
  renvoie à une section et une sous-section `### X.` existantes : **1 102 renvois dans 549 fichiers, un seul
  cassé** (`test_ui_menu_access.py` : § 31.F → § 31.E, corrigé) ; (3) chaque chemin cité entre accents graves
  dans `specs/architecture/*.md` (2 143 cités) existe, en chemin complet ou en fin de chemin, `x.py` pouvant
  être un paquet et `backend/requirements` la paire `.in`/`.txt` ; dossiers produits à l'exécution ou à la
  construction ignorés (`logs/`, `run/`, `dist/`, `pkg/`…). **49 chemins distincts introuvables au départ**, puis
  **corrigés** dans le texte : `backend/tests/conftest.py` → `backend/conftest.py`, tests des moteurs
  passés dans `timetable_solver/tests/`, `wizard_*.py` → `wizards/*.py` (5 assistants, dont un titre de
  § 21.C/D), `backend/app/models/wizard_teacher_assignment.py`, `timefold_engine/constraints.py`,
  `scoreComparison.ts`, `user_accounts.py` (`base_school`), gabarit `timetable_base/reports/timetable.html`,
  fixtures STS (`base_school_french/tests/fixtures/`), renvoi « §22 » → § 20 ; § 15.T décrivait encore
  `WriteTokenMiddleware` comme actuel (remplacé par `check_write_token`, § 16.A) et § 12 `solver.py` comme
  actuel (précisés) ; le renvoi à un fichier de mémoire d'agent hors du dépôt (`project_service_layer.md`)
  retiré. **Reste : 28 exceptions commentées** (`CITED_PATH_EXCEPTIONS`), toutes présentées comme telles par
  le texte : 19 anciens noms ou fichiers supprimés (« ex- », « supprimé », « anciennement »), 9 hors du
  dépôt (fichier d'Odoo, outil `coverage.py`, fichiers publiés par le site ou la version, gabarit de nom,
  exemple de lien). (4) une exception devenue inutile fait échouer le test. Ce n'est pas une exception
  temporaire : aucun renvoi cassé n'est toléré. **Non fait** : les **noms de fonctions** cités (la
  recommandation de l'audit les mentionne) — trop ambigus à vérifier sans faux positifs (méthodes d'Odoo,
  de SQLAlchemy, de Vue citées pour comparaison).
- **Listes générées** — `tools/docs/architecture_reference.py` écrit `specs/architecture/reference-genere.md`
  (commité, 171 lignes) : modules et dépendances, routes génériques (modèles de chemin communs aux 114
  ressources) et spécifiques par module, les 21 `TransientModel` (ressource, classe, module, fichier),
  les 24 paramètres système dans l'ordre de la page Réglages (type, rubrique, module, libellé). Fraîcheur
  vérifiée par le même test (`render()` comparé au fichier, ~5 s pour charger l'application), sautée si les
  modules chargés diffèrent de ceux notés dans le fichier (passe « socle » de la CI), comme le contrat de
  l'API (entrée 24). Le texte renvoie à la référence au lieu de compter : § 5.B (« leur nombre augmente
  avec les modules ») et § 28.Q (« Trois `TransientModel` » → ceux du tableau de bord, liste complète
  dans la référence).
- **Les trois dérives citées par l'audit** : vérifiées corrigées (entrée 15) — § 5.B : `GET`/`POST`/`PATCH`/
  `DELETE`, « il n'y a pas de `PUT` » (la référence générée le montre) ; plus d'affirmation d'un
  `TransientModel` unique ; § 18.D : « Historique : la route supprimée », usage par le front daté.
- **Documentation** : `architecture.md` (sommaire), § 9.O (nouveau : découpage, test, référence générée),
  en-tête de `ci.yml` (une ligne), `AGENTS.md` (une ligne), index de la mémoire du dépôt.
- **Tests** : `test_architecture_docs.py` 5 réussis ; avec `test_untranslated_texts.py`,
  `test_architecture.py`, `test_ui_menu_access.py` : **39 réussis**. `ratchet.py all` : ruff 1 108, mypy 203,
  ESLint 1 047, knip 0 — tous égaux à la référence. Suite complète non lancée (consigne).
- **Écarts et restes** : renvois **internes** « § N.X » sans « architecture.md » (entre sections) non
  vérifiés — beaucoup visent `spec.md` ou un plan, l'ambiguïté donnerait des faux positifs ; un renvoi
  suspect vu au passage (§ 3.C « voir §20.B », pas de CI pour PostgreSQL) laissé tel quel. Le découpage
  rend les sections longues (§ 15 : 3 200 lignes, § 28 : 1 735) plus faciles à ouvrir mais pas plus
  courtes : les découper davantage changerait les lettres, donc non fait.

### Clôture de la vague 2 — 2026-12-30

Suites complètes après l'entrée 27, sur le commit `7a721791` :

- back : `pytest` — 2 759 réussis, 3 ignorés, en 10 min 28 ;
- front : `vitest run` — 1 000 réussis, 167 fichiers ; `npm run typecheck` sans erreur.

**Décision du 2026-12-30 : BACK-6 écarté.** Le plan multi-base (lots 1 à 4 de
`plan_montee_en_charge_multi_base.md`), rangé en vague 3 par l'audit, ne sera pas réalisé dans ce
chantier ; l'utilisateur l'a refusé. La vague 3 se limite à SEC-5 et BACK-8, sous réserve de sa
décision sur ces deux points.

### 28. SEC-5 points 5 et 6 — sessions révocables, durée de vie absolue, « Me déconnecter de tous mes appareils », unités systemd durcies — vague 3 — fait

- **Identifiant de session.** Le cookie signé porte `sid` (`InstanceSession.session_id`, 128 bits tirés
  à chaque vraie connexion, reportés tels quels par les réémissions de la fenêtre glissante, nouveaux
  après un changement de mot de passe). Un cookie sans `sid` est refusé (401) : **tout le monde se
  reconnecte une fois** au déploiement, comme pour `db_slug`. `instance_session.py` : décodage commun
  `_decode_session`, `read_session` (sans lever, pour la déconnexion).
- **Stockage choisi : une table dans chaque base**, `revoked_sessions` (`session_id`, `logged_in_at`,
  `revoked_at` ; table Core hors ORM comme `exclusive_mode_state`, jamais exposée par l'API générique,
  créée dans les bases existantes par `detect_core_changes`, sans migration à écrire). Pourquoi : la base
  est déjà partagée par toutes les copies du serveur (workers, et machines avec PostgreSQL), aucun
  fichier ni service de plus, et `current_db_user` y lit déjà l'identité : la vérification est une
  colonne `EXISTS` de **la même requête** (`session_revocation.py::lookup_identity`). **Aucune requête
  de plus** : `test_query_budgets.py` mesure toujours 12 requêtes pour une lecture simple et 8 pour un
  avatar (les deux tests forgeaient un cookie daté du 2026-01-01 et sans `sid` : date passée à
  « maintenant », `sid` ajouté). Seul chemin à une requête de plus : identité encore inconnue de la base
  (pré-appariement, création automatique), rare. `POST /api/auth/logout` inscrit la session dans sa base
  (identité locale) ou dans chaque base où l'identité fédérée a un compte (`databases_for_identity`),
  puis purge les entrées dont la session aurait expiré (`logged_in_at` + durée absolue, réglage courant) ;
  une base en panne est journalisée et sautée, la déconnexion du navigateur réussit. `INSERT … ON
  CONFLICT DO NOTHING` (double déconnexion).
- **Console d'instance : une date dans `run/console_session_epoch`.** Le mot de passe maître et les
  paires `super_admins` ne vivent dans aucune base. Le plus simple : une date d'instance, comme
  `session_epoch`, écrite atomiquement (`os.replace`) dans `run/`, déjà partagé par les copies du serveur
  (`run/secret_key`). Se déconnecter d'une session de console l'avance : la session du mot de passe
  maître ouverte avant est refusée (`_decode_session`, lecture du fichier seulement pour elle), une paire
  `super_admins` n'est plus super-administrateur (`is_super_admin`) mais garde ses bases. Revers assumé :
  une déconnexion de console ferme toutes les sessions de console (secret partagé, sans compte).
  La console vérifie aussi la révocation dans les bases qu'elle ouvre (`is_db_admin`,
  `identity_exists_in`, via `lookup_identity(..., table_may_be_missing=True)` : une base dont la mise à
  niveau a échoué reste restaurable) — **ces deux fonctions ignoraient aussi `session_epoch`** : un
  cookie volé gardait les droits de console (sauvegarde, restauration, suppression) d'un administrateur
  de base après un changement de mot de passe ; corrigé au passage.
- **Durée de vie absolue** : `auth.session_absolute_timeout_minutes` (12 h par défaut, validé ≥ 1 avec
  l'inactivité), comptée depuis `logged_in_at`, refusée au-delà même en restant actif ; le cookie est posé
  avec `Max-Age` = min(inactivité, temps restant).
- **« Me déconnecter de tous mes appareils »** : `POST /api/auth/logout-everywhere` (utilisateur
  connecté, `current_db_user`) avance `User.session_epoch` dans chaque base de l'identité (et la date de
  console si super-administrateur), efface le cookie, ne le réémet pas (toutes les sessions, celle-ci
  comprise). Refusé sur l'instance de démonstration (403, compte partagé). La transaction de la requête
  est validée avant (SQLite refuserait la seconde écriture). Front : `AccountMenu.vue`, entrée sous « Se
  déconnecter » (icône Lucide `monitor-smartphone` ajoutée), absente sur l'instance de démonstration,
  `ConfirmModal` avant l'action, `services/api.ts::logoutEverywhere`, erreur par
  `notifications.showError` ; textes traduits (en).
- **Unités systemd** (`deploy/deb/*.service`, `deploy/systemd/*.service.example`) : même bloc dans les
  quatre, commenté dans les exemples — `ProtectSystem=strict`, `ReadWritePaths=` (paquet :
  `/var/lib/skolastix`, qui contient bases, `run/` et `HOME` ; exemples : `data/`, `run/`, `logs/` du
  dépôt, à créer, avec `database.directory` sur `data/`), `PrivateTmp`, `PrivateDevices`, `ProtectHome`
  (`true` pour le paquet, `read-only` pour un dépôt sous `/home`), `ProtectKernelTunables/Modules/Logs`,
  `ProtectControlGroups`, `ProtectClock`, `ProtectHostname`, `ProtectProc=invisible`,
  `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `RestrictNamespaces`, `RestrictRealtime`,
  `RestrictSUIDSGID`, `LockPersonality`, `CapabilityBoundingSet=` vide, `SystemCallFilter=@system-service`
  avec `SystemCallErrorNumber=EPERM`, `UMask=0027`, `MemoryMax=75%` ; exemples : `CacheDirectory` et
  `XDG_CACHE_HOME` (cache des polices). Écartés : `MemoryDenyWriteExecute` (JIT de la JVM),
  `ProcSubset=pid` (`/proc/meminfo`), `RemoveIPC` (site et calcul sous le même compte), `PrivateNetwork`.
  **`systemd-analyze security --offline=true` (systemd 259) : paquet 8,4 → 1,5 ; exemples 8,7 → 1,6.**
  `systemd-analyze verify` ne sert à rien ici (il exige que `ExecStart` existe sur la machine).
  **Vérifié en vrai** (pas de `sudo` sur la VM : unités transitoires `systemd-run --user` avec le même
  bloc) : site sur une copie de la base de démo (port 8765, arrêté ensuite), connexion, déconnexion,
  impression PDF (pool de 3 processus) ; tests Timefold avec une vraie JVM
  (`test_period_masks.py -k timefold`, 11 réussis) ; aucun nouveau `hs_err`. Le service de calcul à part
  (`executor`) n'a pas été lancé seul, mais il tournait dans le site (`in_web`, 4 places).
- **Navigateur** (même serveur durci, copie de la base, compte de démonstration du seed) : « Se
  déconnecter » puis rejeu de l'ancien cookie → 401 (et la ligne ajoutée dans `revoked_sessions`) ;
  deux sessions, « Me déconnecter de tous mes appareils » → confirmation affichée, retour à la connexion,
  l'autre session → 401, nouvelle connexion → 200. Vu : une requête encore en vol au moment de « Se
  déconnecter » reçoit 401 et renvoie vers `/login?next=…` au lieu de `/login` (même écran).
- **Tests** : nouveau `tests/test_session_revocation.py` (17, sur deux vraies bases SQLite : cookie
  rejoué refusé, autres sessions intactes, console, identité fédérée dans ses deux bases, purge, base
  sans table, tous les appareils, démonstration, cookie sans `sid`, durée absolue, `Max-Age`, `sid`
  reporté, mot de passe maître, super-administrateur nommé ; contre-épreuve : sans la vérification, 5
  échouent) ; nouveau `tests/test_systemd_units.py` (12 : bloc identique, options interdites, chemins
  inscriptibles, note de `systemd-analyze` si présent) ; `test_auth_endpoints.py` (la révocation écrit
  dans la base de test, jamais dans celle du dépôt) ; `topbarMenus.test.ts` (3). Pytest ciblé
  (révocation, systemd, authentification, console, restauration, connexion locale, OIDC, garde des
  routes, CSRF, codes d'erreur, réinitialisation, schéma, budgets de requêtes, clé secrète, démarrage,
  contrat de l'API, documentation, textes non traduits, i18n, fail2ban, routes `async`, démonstration,
  mise à niveau des modules, bail du calcul) : **398 réussis**. Vitest complet : **1 003 réussis,
  167 fichiers** ; typecheck sans erreur. Cliquet : ruff 1 106 (référence resserrée, 1 108 avant), mypy
  203, ESLint 1 047, knip 0.
- **Documentation** : `architecture.md` § 17.D (révocation, deux échéances ; « défaut 30 jours » périmé
  corrigé), § 17.F (routes), § 19.D (déconnexion de la console), § 24.C, § 27.C (unités durcies) ;
  référence générée et contrat de l'API régénérés ; `spec.md` (menu du compte, règles des sessions) ;
  `chef_etablissement_doc.md` § 3 ; `superadmin_doc.md` §§ 2.7 (dossiers à créer, `database.directory`),
  2.9 (surcharges `MemoryMax`, `ReadWritePaths`), 3 (réglages ; « 30 jours » périmé corrigé) ;
  `instance.example.yaml` ; `audit_architecture.md` SEC-5 points 5 et 6 (« Fait le 2026-12-30 »).
- **Écarts et restes** :
  - une base restaurée depuis une sauvegarde antérieure perd les révocations inscrites depuis, et une
    base hors service à la déconnexion n'en reçoit pas : la durée de vie absolue borne ces deux cas ;
  - `POST /api/solve/lease/stale` (marquer un bail de calcul sans nouvelles) ne lit que le cookie, pas
    la liste des révoquées : sans effet sur les données, laissé tel quel ;
  - installations existantes par le dépôt : le nouvel exemple d'unité exige `data/` (bases déplacées
    hors de la racine du dépôt), `run/` et `logs/` ; une unité recopiée sans ces étapes ne démarre pas
    ou ne peut plus écrire ses bases (documenté § 2.7) ;
  - `MemoryMax=75%` est un plafond générique, à ajuster par machine (surtout avec PostgreSQL local).

### 29. BACK-8 point 1 — exécuteur à part et plusieurs workers par défaut dans le paquet, limiteur de débit non partagé (décision), états en mémoire d'un worker — vague 3 — fait

Points 2 (routes `async` bloquantes, fuite par le temps) et 3 (surcoût fixe des lectures) : déjà faits,
entrées 5 et 11.

- **Décision de l'utilisateur du 2026-12-30, appliquée telle quelle : le limiteur de débit n'est PAS
  partagé** (ni table, ni fichier SQLite commun, ni Redis). `core/rate_limit.py` reste en mémoire de
  chaque worker ; ses plafonds sont multipliés par le nombre de workers (4 au plus avec le paquet : au
  pire 40 essais par heure sur un compte depuis une adresse, 80 sur un compte, 200 depuis une adresse),
  et c'est écrit (docstring, `config.py`, `instance.example.yaml`, § 17.H, § 24.E, § 9.J, guide § 2.8 et
  § 3, jails). **Fenêtre 15 → 60 minutes** (`auth.rate_limit_window_minutes`, une seule fenêtre pour les
  trois compteurs de la connexion locale, le mot de passe maître et la réinitialisation ; le seau de
  l'assistant IA garde sa minute). Le message de refus devient « Trop de tentatives. Réessayez plus
  tard. » (« dans quelques minutes » devenait faux ; `en.po` suivi). **fail2ban** reste la protection
  principale. **`findtime` des jails laissé à 15 minutes**, et dit pourquoi dans les jails et § 17.H :
  elles comptent par adresse, tous comptes confondus, et un établissement sort souvent par une seule
  adresse — sur une heure, quelques fautes de frappe d'une salle des professeurs banniraient tout
  l'établissement ; l'attaque lente, sous le seuil de la jail, est arrêtée par le plancher applicatif
  (par compte, sur l'heure). Les commentaires périmés des jails et du guide § 4 (« AUCUN verrouillage
  applicatif », « fail2ban est la SEULE protection », faux depuis le lot sécurité) sont corrigés. Le
  test de contrat fail2ban ne lit que les filtres : inchangé.
- **Paquet : exécuteur à part par défaut.** Gabarit `deploy/deb/instance.template.yaml` :
  `timetable_solver.server_executor: separate`. Le modèle (`SolverConfig`), `instance.example.yaml`,
  `start_services.sh` et la version de bureau Windows (mono-processus, gabarit sans la clé) gardent
  `in_web` et un worker : rien ne change pour eux.
- **Mise à jour d'une installation existante** (`postinst`) : nouvel outil générique
  `python -m backend.app.core.modules ensure-setting <instance.yaml> section.clé valeur [--comment]`
  (`instance_file.py::ensure_setting`, même esprit qu'`ensure-config` : texte modifié, commentaires
  conservés, relu par YAML avant d'écrire, section en ligne refusée avec un message) : ajoute
  `server_executor: separate` et un commentaire daté à une configuration qui n'en dit rien ; une valeur
  écrite, `in_web` comprise, n'est jamais touchée. Puis, si le site est activé, le service de calcul
  l'est aussi, et les deux sont relancés. Première installation : les deux services activés et
  démarrés.
- **Nombre de workers** : plus de `Environment=SKOLASTIX_WORKERS=1` dans `skolastix.service`. Sans
  `SKOLASTIX_WORKERS`, `skolastix serve` (`deploy/deb/skolastix::default_workers`) lance `nproc` workers
  (suit `CPUAffinity`), 4 au plus, si la configuration demande l'exécuteur à part, 1 sinon — calculé à
  chaque démarrage et écrit au début de `backend.log`. La configuration est lue par l'application :
  nouveau `python -m backend.app.modules.timetable_solver.executor --check` (0 avec `separate`, 1
  sinon, rien n'est démarré ; 1,2 s). Un `SKOLASTIX_WORKERS` posé l'emporte.
- **Services** : `skolastix.service` → `Wants=` et `After=skolastix-solver.service` (pas `Requires` :
  relancer l'un ne relance pas l'autre, un exécuteur arrêté n'arrête pas le site) ;
  `skolastix-solver.service` → `ExecCondition=… solver --check` (avec `in_web`, sauté sans erreur,
  « condition failed », au lieu d'une sortie 2 relancée toutes les 5 s) et `RestartPreventExitStatus=2`
  (configuration incohérente). Même chose dans les deux exemples de `deploy/systemd/` (le site garde
  `--workers 1` et dit quoi mettre avec `separate`, puisque l'`instance.yaml` d'une installation par le
  dépôt part de `in_web`).
- **Ordre et mises à niveau** : l'exécuteur à part ne mettait pas les bases à niveau ; démarré avant le
  site après une mise à jour, il les lisait dans leur ancien schéma pour les reprendre (« Reprise de la
  base impossible », demande en file oubliée jusqu'au clic suivant). Il fait désormais le même passage
  que `main.py` avant de démarrer (`executor_service.py::_upgrade_databases`, sous le verrou d'instance
  `run/database_upgrade.lock`) : l'ordre des deux services n'importe plus pour les mises à niveau.
- **Revue des états en mémoire d'un worker** (point 3 de la consigne) :
  - en base ou dans `run/`, donc communs : bail et file des calculs, mode exclusif et jeton d'écriture,
    bail du calcul dans le navigateur, sessions révoquées (`revoked_sessions`), date de la console
    (`run/console_session_epoch`), clé de session générée (`run/secret_key`, création atomique déjà
    sûre à plusieurs workers), abonnements Web Push (`push_subscriptions`), état OIDC (cookie signé de
    `SessionMiddleware`), activation des modules par base (relue par requête) ;
  - dans le seul exécuteur, unique par instance : `SolverState`, file, places de calcul ;
  - copies par worker, sans dommage : schéma de l'interface, arbres assemblés, traductions, index de la
    documentation de l'assistant (clé = dates des fichiers), fenêtre de contexte du fournisseur (1 h),
    identifiant de compilation (relu toutes les 10 s), registres de modules ;
  - par worker, multiplié, documenté : limiteur de débit (décision ci-dessus), y compris le seau de
    l'assistant IA (requêtes par minute et par utilisateur), pool d'impression
    (`printing.workers` « auto » = cœurs − 1 par worker : jusqu'à 4 × 3 processus de 100 à 200 Mo sur
    4 cœurs, créés à la première impression ; guide § 2.9) ;
  - **faux à plusieurs processus, corrigé : base SQLite restaurée ou supprimée par un autre processus.**
    La restauration remplace le fichier (`os.replace`), la suppression l'efface ; seul le processus qui
    le fait vidait son pool. Les connexions des autres workers et de l'exécuteur restaient attachées à
    l'ancien fichier : lectures de l'ancienne base et **écritures perdues** (reproduit : un `INSERT`
    d'un autre processus disparaît), indéfiniment (pool sans recyclage) ; après une suppression, une
    connexion neuve recréait un fichier vide (base fantôme). Déjà vrai avec l'exécuteur à part, devenu
    le défaut. Correctif dans `db_registry.engine_for` (`_follow_sqlite_file`) : chaque connexion note
    (périphérique, inode) du fichier ouvert ; à chaque emprunt au pool, un `stat` compare ; fichier
    remplacé → connexion jetée et rouverte (`DisconnectionError`), base revérifiée (mise à niveau) au
    prochain accès ; fichier disparu → `UnknownDatabaseError` (404), sans recréer de fichier. SQLite
    protège déjà le journal WAL du nouveau fichier (une ancienne connexion qui se ferme ne l'efface pas :
    vérifié). Aucune requête SQL de plus (`test_query_budgets.py` inchangé) ;
  - **signalé, non corrigé** : sous PostgreSQL, la restauration renomme la base ; les connexions des
    autres processus restent sur l'ancienne (renommée), et son `DROP DATABASE` échoue tant qu'elles
    vivent (journalisé, base retirée à supprimer à la main). À traiter avec une vraie instance
    PostgreSQL (par exemple `pg_terminate_backend` sur l'ancienne base avant le `DROP`, et
    `pool_pre_ping`) ; une transaction déjà en cours au moment d'une restauration SQLite reste hors
    d'atteinte ; mémo `upgrade._STATUS` « échec » par processus : à plusieurs workers, une mise à niveau
    qui échoue est retentée (sauvegarde, restauration) une fois par processus au démarrage — correct,
    seulement plus lent.
- **Vérifié en vrai** (copie de la base de démonstration dans un dossier temporaire, port 8791, rien sur
  le port 8000) : exécuteur à part + uvicorn `--workers 2` ; connexion du compte de démonstration du
  seed, lectures (`/api/generic/timeslots/1` : 200, 6 à 20 ms) ; placement automatique serveur lancé
  par l'assistant (`rpc_start_course_placement`) ; progression suivie sur 9 sondages répartis entre les
  deux workers (temps écoulé croissant 0,4 → 16,6 s, mesures : 507 placés sur 827) ; lectures pendant le
  calcul (200, 20 à 70 ms) ; « Arrêter » → `stopped`, état identique vu de chaque worker ; puis base
  remplacée par un autre processus (nom de l'établissement modifié) → les 6 lectures suivantes, sur les
  deux workers, voient la nouvelle base. Arrêt propre des deux programmes (SIGTERM), aucune erreur dans
  les journaux. `default_workers` du lanceur : 4 (4 cœurs, `separate`), 1 (`in_web`), 2 (`taskset -c
  0,1`). Paquet non construit ni installé (pas de `sudo` ni de conteneur systemd sur la VM) :
  `postinst`, `ExecCondition` et `Wants=` vérifiés par les tests statiques et `sh -n` seulement.
- **Tests** : `test_systemd_units.py` (+3 : le site entraîne le service de calcul, `ExecCondition` sur
  `--check`, sortie 2 sans redémarrage, dans le paquet et les exemples ; plus de workers figés, gabarit
  en `separate`, `postinst` qui ajoute le réglage, dépôt et bureau restés en `in_web`) ;
  `test_modules_upgrade.py` (+1 : `ensure_setting` sur l'ancien gabarit, valeur présente intouchée,
  fichier sans section ni fin de ligne, section en ligne refusée) ; `test_sqlite_connection.py` (+2 :
  fichier remplacé suivi et écriture dans le nouveau, fichier supprimé → base inconnue sans fichier
  recréé ; contre-épreuve : sans le correctif, les deux échouent) ; `test_executor_channel.py` (+1 :
  `--check`).
  Pytest ciblé, en quatre passes : exécuteur, canal, réglages du solveur **58 réussis** ; unités
  systemd, mise à niveau des modules, connexions SQLite **63 réussis** ; fail2ban, sécurité de la
  connexion locale, réinitialisation, démonstration, console d'instance, contrôles au démarrage,
  documentation d'architecture, textes non traduits, i18n, restauration (deux fichiers), budgets de
  requêtes, relais de l'assistant **248 réussis** ; bail du calcul dans le navigateur, portée du
  placement, routes `async`, avatar, résumé des bases, contexte de base des journaux, isolation de la
  console, notifications, révocation des sessions **190 réussis, 1 ignoré**. Cliquet : ruff 1 106,
  mypy 203, ESLint 1 047, knip 0 — égaux à la référence. Suite complète non lancée (consigne).
- **Documentation** : `architecture.md` § 27.C, § 27.J (tableau, commande, nouveau paragraphe « Exécuteur
  à part et plusieurs workers par défaut », `postinst`), § 9.J, § 17.H (décision), § 24.E ;
  `superadmin_doc.md` §§ 2.7, 2.8, 2.9 (mise à jour d'une installation d'avant le 2026-12-30, workers,
  impression), 3, 4 ; `instance.example.yaml` ; gabarit du paquet ; jails fail2ban ;
  `audit_architecture.md` BACK-8 point 1 (« Fait le 2026-12-30 », sans le préalable). Référence générée
  relancée : inchangée.
- **Écarts et restes** : PostgreSQL et restauration à plusieurs processus (ci-dessus) ; paquet non
  construit ni essayé sous systemd réel (`test_deb.sh` lance `skolastix serve` sans systemd : il
  prendra désormais un worker par cœur, 4 au plus, dans le conteneur) ; sur une petite machine, 4 workers
  × processus d'impression « auto » peuvent peser (documenté, réglable par `SKOLASTIX_WORKERS` ou
  `printing.workers`) ; une installation par le dépôt reste en `in_web` tant que l'administrateur ne
  change pas son `instance.yaml` (les exemples d'unités le guident).

### Clôture de la vague 3 — 2026-12-30

Suite complète du back après l'entrée 29, sur le commit `0b0fde8e` : `pytest` — 2 795 réussis,
3 ignorés, en 10 min 30. Front : `vitest run` — 1 003 réussis (entrée 28, dernier changement du
front) ; `npm run typecheck` sans erreur.

## Bilan de la mise en œuvre — 2026-12-30

### Ce qui est fait

Toutes les recommandations des vagues 0, 0 bis, 1, 2 et 3 de l'audit, **sauf BACK-6** (plan
multi-base, écarté par l'utilisateur le 2026-12-30), en 29 étapes (entrées 1 à 29) et une vingtaine
de commits sur la branche `005-improve-ui`, aucun poussé.

| | Début | Fin |
|---|---|---|
| Tests du back (`pytest`) | 2 425 réussis | 2 795 réussis |
| Tests du front (`vitest`) | 855 réussis | 1 003 réussis |
| ruff / ESLint (cliquet) | — / 1 393 (entrée 19) | 1 106 / 1 047 |

Mesures principales (détail dans chaque entrée) :

| Point | Avant | Après |
|---|---|---|
| Requêtes SQL d'une lecture minimale (surcoût fixe) | 23 | 12 |
| Liste des cours : requêtes SQL | 2 374 | 57 |
| Liste des cours : données de la liste | 757 Ko | 27 Ko |
| Liste des élèves (photos hors des listes) | 29,8 Mo | 1,26 Mo |
| Grille en mode système / requêtes du score | 20 s / 10 115 | 3 s / 99 |
| Morceau d'entrée du front | 432 Ko | 203 Ko |
| `App.vue` / `GenericForm.vue` / `GenericList.vue` (lignes) | 2 451 / 3 253 / 3 827 | 305 / 679 / 582 |
| `architecture.md` | 12 886 lignes | sommaire de 87 lignes + 34 fichiers |
| Note `systemd-analyze security` des unités du paquet | 8,4 | 1,5 |

### Décisions qui attendent l'utilisateur

#### Apparence

Rien n'a changé à l'écran. La question, pour chacun : faut-il l'activer ?

| N° | Sujet | État actuel | Si on l'active | Entrée |
|---|---|---|---|---|
| 1 | Deux règles CSS qui n'avaient jamais d'effet | Retirées — **décidé le 2026-12-30 : on les laisse retirées** ; rien à faire (vérifié le 2026-12-30 : `.form-body :deep(.duration-select…)` et `.form-html-content :deep(p)` n'existent plus dans le code) | Un cadre autour des champs durée et créneau dans la fiche ; d'autres marges pour les paragraphes du HTML des assistants | 22 |
| 2 | Type des champs calculés dans le schéma servi à l'interface | Non typés — **décidé le 2026-12-30 : tous typés, fait** (`generic.computed_return_type`, type de l'annotation de retour de la méthode ; le schéma valide aussi la réponse : suite complète 2 795 réussis) | L'affichage d'une vingtaine de champs change | 24 |
| 3 | Règles `.help-tooltip strong`, `em`… | Inactives, déplacées telles quelles — **décidé le 2026-12-30 : activées** (`:deep()`, alignées sur `BaseTooltip.vue`), commit `a1f7d0ef` ; seul composant concerné (relevé de tous les composants à `v-html`) ; vérifié par le CSS compilé et vitest, **non vu à l'écran** : aucune aide de colonne n'emploie encore de Markdown | La mise en forme des infobulles d'aide change | 23 |

#### Choix faits pendant la mise en œuvre, à valider

| N° | Sujet | Choix retenu | Entrée |
|---|---|---|---|
| 4 | Opérateurs `!=` et `not in` | Ils incluent les valeurs vides, comme dans Odoo, règles de droits comprises — **validé le 2026-12-30** | 8 |
| 5 | Colonnes calculées sans expression SQL | Elles ne se trient plus, ne se filtrent plus et n'ont plus de sous-total. **Conséquence (régression de l'entrée 19, trouvée le 2026-12-30)** : 5 liens « Ouvrir » du tableau de bord donnent une liste vide avec « Ce filtre ne peut pas être appliqué », car le serveur refuse un filtre sur ces champs alors que le tableau de bord compte les lignes dans le navigateur (le chiffre s'affiche, la liste ne s'ouvre pas) : cours placés en attente de salle (`unassigned_classroom_count`), enseignants en sous-service et en sur-service (`hsa_duration_minutes`), services de demi-pension non conformes (`is_conform`), projets d'accompagnement sans accompagnant (`unaccompanied_course_count`), classes sans élève (`student_ids`) — **décidé le 2026-12-30 : pas de doublon Python/SQL.** (1) Arithmétique sur les colonnes de la ligne : `hybrid_property`, un seul calcul valable en Python et en SQL (remplace les deux `sql=` existants, `total_weekly_duration_minutes` et `end_minutes_after_midnight`). (2) Champs calculés **stockés** (le `store=True` d'Odoo) comme mécanisme générique du socle, recalculés quand leurs `depends=` changent, activés champ par champ : effectifs des classes, heures des enseignants, et les cinq champs des liens « Ouvrir » ci-dessus, ce qui corrige la régression. Chantier à concevoir avant d'écrire du code (recalcul, migration de remplissage, écritures SQL brutes des données de démonstration) — **fait le 2026-12-30** (entrée 30) : les deux `sql=` sont devenus des `hybrid_property` (`sql=` retiré du mécanisme) ; `@exposed(store=True, depends=…)` stocke la valeur dans une colonne recalculée en lot, dans la transaction de l'écriture, sans les règles de lecture ; 13 champs stockés (effectifs des classes et des liens MEF–classe, 9 durées des enseignants, salles à attribuer, conformité demi-pension), remplis par les migrations et en fin de `init_demo.py`, commande `recompute` ; **4 des 5 liens « Ouvrir » marchent** (« Classes sans élève » porte sur l'effectif stocké). Le 5ᵉ (projets d'accompagnement sans accompagnant) **ne peut pas être stocké** (il dépend du jour) : proposition d'une méthode de recherche, le `search=` d'Odoo, **à décider** | 18-19, 30 |
| 6 | Unicité et valeurs vides | Deux valeurs vides sont distinctes (ville sans code postal, enseignant sans prénom) ; le code INSEE ne fait plus partie de la règle des villes ; un lien MEF/classe ne se duplique plus seul — **validé le 2026-12-30** | 26 |
| 7 | Base qui contient des doublons | Sa mise à niveau est refusée, avec la liste des doublons ; la correction se fait en SQL, l'application n'a pas d'outil — **validé le 2026-12-30** | 26 |
| 8 | Nom du libellé dans les `ui.json` | `label` seul ; `string` et `overrideLabel` sont refusés au démarrage — **validé le 2026-12-30** | 24 |
| 9 | Journaux et calendrier des périodes | Journaux gardés 6 mois ; le calendrier des périodes ne s'importe plus ligne par ligne — **validé le 2026-12-30** | 14-15 |
| 10 | Sessions | Chacun se reconnecte une fois au déploiement ; durée de vie absolue de 12 h ; avec la fenêtre d'une heure, 20 échecs sur un compte depuis plusieurs adresses le bloquent une heure — **validé le 2026-12-30** | 28-29 |
| 11 | « Retirer et placer » depuis une fiche | Seule la place est posée (`place_displacing` : créneau, semaine, durée) ; les autres champs modifiés de la fiche (enseignant, salles…) restent à enregistrer de nouveau, au risque d'être perdus si l'on quitte la fiche — décidé le 2026-12-30 : une seule transaction, tout passe ou rien — **fait le 2026-12-30** (entrée 31) : `place_displacing` reçoit `values` (la saisie de la fiche), validées par le chemin du PATCH générique désormais partagé (`form_update_values`) et écrites avec la place par un seul `update()` ; côté front, l'enregistrement refusé attend la décision prise dans la fenêtre (rattrapage `writeRecoveries`) et rend la fiche relue, ou échoue sans rien écrire | 20, 31 |

#### Non fait, à décider

| N° | Sujet | Pourquoi ce n'est pas fait | Entrée |
|---|---|---|---|
| 12 | Préfixe des routes par module (`/api/timetable_solver/…`) | Les onglets restés sur l'ancienne version recevraient des 404 ; le risque de collision est déjà couvert par un contrôle au démarrage — **à faire (décidé le 2026-12-30), sous une forme plus simple que l'audit** : pas de préfixe par module. Les 4 routes de `timetable_solver` encore sous `/api/timetable/` (`GET …/courses/{course_id}/heatmap`, `GET …/score`, `GET …/status`, `POST …/stop`) passent sous `/api/solver/`, son espace de noms ; `/api/timetable/` reste au seul `timetable_base`. Adapter les appels du front, le client du calcul, les tests et le contrat typé ; le bandeau de nouvelle version couvre les onglets restés ouverts. Les routes génériques (`/api/generic/{ressource}`) ne sont pas concernées — **fait le 2026-12-30** (entrée 32) : `GET /api/solver/status`, `GET /api/solver/score`, `GET /api/solver/courses/{course_id}/heatmap`, `POST /api/solver/stop` ; aucun recouvrement avec `/{kind}/…` (vérifié par un test de la route qui sert chaque adresse) ; pas d'alias, l'ancienne adresse répond 404 avec l'identifiant de compilation (bandeau) ; seul appelant hors de l'interface : le script de la vidéo de démonstration (`user_doc/demo_video/`) | 25, 32 |
| 13 | Route de l'emploi du temps d'un élève | C'est une lecture, hors du périmètre de GEN-5 — **à faire (décidé le 2026-12-30)** : `GET /api/timetable/students/{student_id}/timetable` devient une méthode de **lecture** de l'élève, appelée par le mécanisme générique (`/api/generic/students/{id}/call/timetable`, droit de lecture de `students`). Plus aucune route propre à `timetable_base` ; adapter `modules/timetable_base/api.ts` (`fetchStudentTimetable`), les tests et le contrat typé — **fait le 2026-12-30** (entrée 33) : méthode `Student.timetable` (`@requires_access("read")`, extension `StudentTimetable` de `timetable_base`), appelée par `POST /api/generic/students/{id}/call/timetable` ; contenu et droits inchangés (élève lu avec ses droits, 404 `NOT_FOUND` ; droit de lecture des cours) ; `routes.py` et `timetable_routes.py` de `timetable_base` supprimés, `/api/timetable` n'a plus aucune route (test) Décision du 2026-12-30 : l'appel reste en `POST` comme toute méthode (le choix d'Odoo), sans `GET` pour les méthodes de lecture — un décorateur `@requires_access("read")` posé par erreur sur une méthode qui écrit échapperait sinon au jeton d'écriture, au mode exclusif et à la protection CSRF. Conséquence acceptée : une lecture refusée pour jeton périmé affiche « Votre action n'a pas été appliquée » (cas rare). | 20, 33 |
| 14 | Erreurs de validation champ par champ dans la fiche (`details.fields`) | Le serveur les envoie, la fiche ne les affiche pas encore — **à faire (décidé le 2026-12-30)** : la fiche lit `details.fields` d'une erreur `VALIDATION_ERROR` et, pour chaque champ, l'entoure de rouge avec son message en dessous ; elle ouvre l'onglet du premier champ en erreur et y place le curseur, comme pour les champs obligatoires qu'elle vérifie elle-même avant l'envoi. Les erreurs métier sans champ (chevauchement, doublon, `@constrains`) restent en notification — **fait le 2026-12-30** (entrée 34) : le `saveHandler` des écrans (fiche en panneau, fiche en fenêtre, `SingleRecordForm`) lève le refus et `GenericForm` l'affiche ; chaque champ cité et affiché passe dans `fieldErrors` (même rendu, `aria-invalid`, `aria-describedby` que les champs obligatoires), onglet ou pli du premier ouvert et focus, erreur effacée quand on modifie CE champ ; notification courte (« Enregistrement refusé : un champ est à corriger. »), suivie des messages des champs non affichés ; aucun champ affiché ou erreur sans `fields` : notification inchangée. Édition en ligne d'une ligne de liste : notification gardée (la cellule reprend son ancienne valeur, pas de canal jusqu'à la cellule) — **fait le 2026-12-31** (entrée 41) : le parent offre le refus à la liste (`feedback.rejected` de `update-item`) ; la cellule de chaque colonne modifiable affichée garde la valeur refusée, bord rouge, message en infobulle (`aria-invalid`, `aria-describedby`), curseur dans la cellule ; correction renvoyée aussitôt, Échap rétablit la valeur d'avant ; ligne en erreur jamais renvoyée telle quelle, saisie abandonnée (avec notification) quand la liste disparaît | 20, 34, 41 |
| 15 | Restauration d'une base PostgreSQL avec plusieurs processus | Il faut une vraie instance PostgreSQL pour la traiter — **laissé de côté le 2026-12-30**, noté « à tester » dans `roadmap.md` (§ 11) | 29 |
| 16 | Groupes dépliés d'office | Une requête par groupe (≈ 30 sur Cours › Liste regroupée par matière) ; il faudrait faire évoluer `read_group` — **à faire (décidé le 2026-12-30)**, sur le modèle de `web_read_group(expand=…)` d'Odoo : (1) `listConfig.autoExpandLevel` reste l'option des `ui.json`, sans changement pour les écrans ; (2) `read_group` reçoit un paramètre `expand` et renvoie les groupes du premier niveau **avec leurs premières lignes, en une seule requête SQL** (fonction de fenêtre qui numérote les lignes de chaque groupe) ; le nombre de lignes par groupe est **la taille de page choisie dans la liste déroulante en bas de la liste** (et non une valeur fixe) ; « Voir plus » d'un groupe inchangé ; (3) garde-fou : au-delà d'un nombre de groupes (par exemple 50), pas de dépliage d'office ; plafond réglable dans le `listConfig` ; (4) sous-groupes et arbre : chargés au dépliage, comme aujourd'hui — **fait le 2026-12-30** (entrée 35) : `read_group(expand=true, expand_limit, expand_orderby, expand_fields, expand_max_groups)` renvoie avec chaque groupe de la page ses premières lignes (`__records`), lues pour tous les groupes en une requête SQL (`ROW_NUMBER() OVER (PARTITION BY …)`, SQLite et PostgreSQL ; many2one, sélection, booléen, date par période, champ lié et many2many), mêmes droits, projection et `relation_names` que la liste ; lignes par groupe = taille de page choisie (1 000 pour « Tout »), « Voir plus » aussi ; garde-fou `listConfig.autoExpandMaxGroups` (50 par défaut). Cours › Liste regroupée par matière : 32 → 2 requêtes HTTP, 1 010 → 52 requêtes SQL | 19, 35 |
| 17 | Purge de `revoked_sessions` sans déconnexion | Proposée (au démarrage ou par une tâche régulière) ; aujourd'hui, chaque déconnexion purge — décidé le 2026-12-30 : au démarrage du serveur, dans chaque base, avec la même règle que la purge d'une déconnexion — **fait le 2026-12-30** (entrée 36) : une seule fonction, `session_revocation.py::purge_expired`, appelée par la déconnexion et par `main.py::lifespan` juste après la mise à niveau des bases (`purge_at_startup`, bases prêtes seulement) ; une entrée dont la session vit encore n'est jamais supprimée, une base en panne est journalisée et sautée | 28, 36 |
| 18 | Contrôle de la paire de sites | Devenu redondant (la paire est toujours rangée dans le même ordre) ; il pourrait être retiré — **à faire (décidé le 2026-12-30)** : retirer le `@constrains` de la paire de sites (`site.py`) et le remplacer par une règle `_unique` sur la paire rangée (`_order_sites` et le CHECK garantissent déjà l'ordre), après avoir vérifié qu'aucune écriture ne passe à côté de ce rangement — **fait le 2026-12-30** (entrée 37) : la règle `uq_site_travel_pair` existait déjà (entrée 26), avec le même message ; seul `_refuse_duplicate_pair` (contrôle écrit à la main dans `create()`/`update()`, pas un `@constrains`) a été retiré. Toutes les écritures passent par `create()`/`update()` (route générique, import, listes intégrées ; copie interdite ; assistant IA en lecture seule ; SQL brut de la démonstration déjà rangé) et le CHECK `from_site_id < to_site_id` est en base depuis la création de la table (vérifié sur une copie de `timetable.db` et sur les 4 sauvegardes de `logs/db_backups/`) : aucune migration, aucune montée de version | 26, 37 |
| 19 | Fraîcheur des données en cache côté navigateur | **À faire (décidé le 2026-12-30)** : passer le `staleTime` des **données** (pages de liste, groupes, comptages : `LIST_STALE_TIME` de `composables/useServerListData.ts`, `COUNT_STALE_TIME` de `services/tileData.ts`, défaut de 60 s de `main.ts` pour les requêtes de données) à **0**, comme Odoo qui relit les données à chaque ouverture de vue : la version en mémoire s'affiche aussitôt, puis le serveur est relu en arrière-plan et l'écran mis à jour (plus de données vieilles de 30 à 60 s modifiées par un autre utilisateur). Les **métadonnées** (schéma, menus, actions : `staleTime: Infinity`) restent en cache pour la session — **fait le 2026-12-30** (entrée 38) : défaut du client à 0 (`services/queryClientConfig.ts`, lu par `main.ts`), `LIST_STALE_TIME` et `COUNT_STALE_TIME` à 0 ; schéma et actions gardent leur `Infinity` explicite (menus, traductions, droits ne passent pas par TanStack). Écran revisité affiché aussitôt depuis le cache puis relu (listes, sous-groupes, tableau de bord, tableau croisé), tableau grisé seulement quand il montre une autre vue ; page suivante préchargée fraîche 10 s (pas relue au clic) ; lectures de l'assistant IA gardées 60 s ; pas de relecture au retour sur l'onglet (comme Odoo). Mesuré : un retour sur une liste coûte 1 lecture de plus (4 pour la vue arbre des cours), un retour au tableau de bord 27 au lieu de 4. Reste antérieur, la première page lue deux fois au chargement de la page : **corrigé le 2026-12-31** (entrée 40), une seule lecture au démarrage | 38, 40 |
| 20 | Lien « Ouvrir » des projets d'accompagnement sans accompagnant | **À faire (décidé le 2026-12-30)**. `student_accompaniment_projects.unaccompanied_course_count` dépend du jour (accompagnants actifs, aménagements en cours) et de tout l'emploi du temps de l'élève : il ne peut pas être stocké (entrée 30), et le serveur refuse donc le filtre du point à traiter. Mécanisme générique, le `search=` d'Odoo : le champ déclare une **méthode de recherche** qui calcule en Python les enregistrements vérifiant la condition et rend `[("id", "in", ids)]` ; le champ devient **filtrable** (pas triable ni regroupable), publié comme tel dans ses capacités. Pas de calcul écrit en SQL — **fait le 2026-12-30** (entrée 39) : `@exposed(search="_search_x", search_operators=…)` (`core/models/computed_search.py`), méthode de classe `(cls, db, operator, value)` qui rend des identifiants (ou un domaine) ; la garde de la recherche (`ListDomainGuard.computed_clause`) remplace le terme par `id in (…)` (liste, `read_group`, comptage d'une tuile) ; publié filtrable seulement ; opérateur non accepté refusé (400) ; `!=`/`not in` et `!` gardent les valeurs vides ; la méthode lit **avec les droits de l'utilisateur** (valeur comparée = valeur affichée), et le terme est combiné au filtre de lecture. Premier usage : `unaccompanied_course_count` (`timetable_base`), calculé **en lot** avec les trois autres champs du suivi des heures (`effective_timetables`). Sur une copie de la démo : lien « Ouvrir » et tuile **200** (1 projet ; avant : 400), tuile comptée au serveur (`filterable`), liste des 3 projets 322 → 40 requêtes | 30, 39 |

### À faire ou à vérifier par l'utilisateur

- Redémarrer le serveur de développement (il écoute désormais `127.0.0.1` ; `--network` pour le
  réseau) et se reconnecter (nouvelle clé secrète, identifiant de session).
- La CI n'a jamais tourné sur GitHub (rien n'est poussé) ; le paquet `.deb` n'a été ni construit
  ni installé sous un vrai systemd ; les tests Playwright adaptés n'ont pas été relancés.
- Installation par le dépôt : créer `data/`, `run/` et `logs/` avant de reprendre les nouveaux
  exemples d'unités (guide super-admin § 2.7).
- PostgreSQL : donner `CREATEROLE` au rôle applicatif pour la restauration ; ajouter l'hôte d'un
  assistant IA autre qu'Albert à `llm_base.allowed_hosts`.
- Bases fantômes créées avant le correctif de SEC-2, à supprimer à la main ; `trust_email` à
  régler par fournisseur d'identité.
- Restes de dépendances : 3 alertes Java en attente, passage de PyO3 0.22 à 0.29, outils
  étrangers installés dans `backend/.venv`.
- Faire relire les traductions anglaises ajoutées par un humain.

### 30. Décision n° 5 — champs calculés : `hybrid_property` et champs stockés (`store=True`), liens « Ouvrir » du tableau de bord — suites du bilan — fait

- **Un seul calcul, en Python et en SQL : `hybrid_property`.** `total_weekly_duration_minutes` des services
  et des gabarits MEF (`timetable_preparation/models/mef.py::total_weekly_duration`, partagé) et
  `end_minutes_after_midnight` des services de demi-pension sont des `hybrid_property` ; `zero_if_null`
  (`models/base.py`) rend une valeur vide nulle des deux côtés. `field_sql_expression` reconnaissait
  seulement une `hybrid_property` à `@x.expression` : elle lit désormais aussi son corps sur la classe
  (sans erreur si ce corps ne donne pas d'expression SQL). Type publié inchangé (`int`, annotation du
  corps), agrégat `sum` gardé, schéma, tri et filtre vérifiés. **`@exposed(sql=…)` est retiré** (plus
  aucun utilisateur ; garder une porte vers un calcul écrit deux fois contredisait la décision).
- **Champs calculés stockés** (`core/models/stored.py`, nouveau ; architecture.md § 5.I point 5).
  `@exposed(store=True, depends=(…), depends_models=(…), batch=…)` sur une propriété : elle devient une
  **colonne** du même nom (type de l'annotation : `int`, `float`, `bool` ; non nulle, 0 ou faux par défaut
  en base ; `readOnly`, `copy: False`), déclarée par `Base.__init_subclass__` ou par `apply_extension`
  (champ ajouté par un module). Jamais une entrée : hors des schémas de création et de modification,
  ignorée par `create`/`update`/`clean_payload` et les commandes d'une liste intégrée, non importable ;
  exportée. Dépendances : chemins pointés de relations terminés au besoin par une colonne
  (`courses.duration_minutes`), résolus une fois en « déclencheurs » (attributs qui comptent à chaque
  maillon) ; `depends_models` pour une dépendance qui n'est pas un chemin (toute écriture du modèle
  recalcule tout). Écouteurs de session : `before_flush` (état d'avant : ancienne classe d'un élève,
  ligne supprimée — seulement si la ligne change de liens), `after_flush` (état d'après, lignes
  créées), `after_flush_postexec` (recalcul). Premier maillon d'un one2many lu sur la clé étrangère de la
  ligne, sans requête ; les suivants en une requête par maillon, sur la connexion. Recalcul **en lot**
  (`populate_existing`, `selectinload` des chemins, méthode `batch` en une requête), dans l'ordre de
  déclaration (un champ lit un champ stocké déclaré avant lui), valeurs changées écrites en **une**
  requête `UPDATE` à plusieurs jeux de paramètres, posées aussi sur les objets chargés ; **même
  transaction**. **Sans les règles de lecture** (comme Odoo) : la session elle-même pour un utilisateur
  sans restriction (suspendu), la seconde session du mode système sinon. Refusés à la déclaration ou à
  la résolution : `store=True` sans dépendance, type non pris en charge, chemin qui ne désigne pas des
  relations puis une colonne, dépendance à un champ stocké d'un autre modèle.
- **Écritures hors ORM** : `recompute_stored_fields(db, modèles)` (mode système, sans valider) — en fin de
  `init_demo.py`, dans les migrations, et commande `python -m backend.app.core.modules recompute --db <base>`
  (ou `--all`). Constat : toute écriture de l'application passe par `create`/`update`/`delete` (une
  écriture directe d'objet est refusée par `before_insert`/`before_update`), cascades de `delete` comprises.
  Vérifié : `init_demo.py` sur une base neuve du dossier temporaire (37 s) puis comparaison de chaque
  valeur stockée au calcul de la propriété — 0 écart (33 classes, 41 liens, 827 cours, 2 services, 89
  enseignants) ; `recompute --db` sur la copie migrée : « lignes réécrites — … 0 » partout.
- **Champs stockés, champ par champ** :

  | Champ | Dépendances déclarées |
  |---|---|
  | `divisions.total_forecast_student_count` | `mef_links.forecast_student_count` |
  | `divisions.total_computed_student_count` (`batch`, une requête de jointure élèves × liens MEF) | `mef_links.mef_id`, `students.mef_id` |
  | `mef_divisions.computed_student_count` (`batch`) | `mef_id`, `division_id`, `division.students.mef_id` |
  | `teachers` : 6 volumes (discipline, ARE, ARA, missions particulière et Pacte, autre établissement) | `<lignes>.duration_minutes` |
  | `teachers.taught_raw_duration_minutes`, `taught_weighted_duration_minutes` | durée, alternance, enfants, périodes et dates des périodes (du cours et de son type), pondération du cours |
  | `teachers.hsa_duration_minutes` | la réunion des précédentes (déclaré en dernier, lit les huit autres) |
  | `courses.unassigned_classroom_count` | `classroom_requirements.quantity`, `classroom_requirements.classroom.children_classrooms` |
  | `half_board_services.is_conform` | ses colonnes ; `depends_models` : `GridDaySettings`, `SystemSetting` (pas horaire) |

  **Non stockable : `student_accompaniment_projects.unaccompanied_course_count`** — il dépend du **jour**
  (accompagnants actifs, aménagements en cours) et de tout l'emploi du temps de l'élève : aucune écriture
  ne signale le passage d'un jour. Non fait, sans doublon SQL ; **proposition** (§ 5.I) : une méthode de
  recherche déclarée par le champ (le `search=` d'Odoo pour un champ non stocké), qui calcule en Python
  les projets qui vérifient la condition et rend `[("id", "in", ids)]` — filtrable, pas triable.
  **« Classes sans élève »** : un one2many n'est pas filtrable (§ 15.X) ; le point à traiter et l'étape
  « Élèves » portent désormais sur `total_computed_student_count` (`= 0`, `> 0`), ce qui compte tous les
  élèves de la classe puisque le MEF d'un élève est toujours un des MEF de sa classe
  (`Student._check_student_mef_matches_division`) — `base_school/ui.json`, `timetable_preparation/ui.json`.
- **Heures des enseignants : le contexte ambiant `db.filter_discipline_id` est retiré** (§ 15.V). Il changeait
  la valeur de six propriétés selon l'appelant, ce qu'une valeur stockée ne peut pas faire : les champs
  stockés totalisent toutes les disciplines, la part d'une discipline se demande par
  `Teacher.durations_for_discipline(discipline_id)` (mêmes règles : ligne à ligne, ou tout à la discipline
  majeure), appelée par `TrmdLine.read()` et `_teacher_capacity_by_discipline`. Les colonnes des enseignants
  passent en fin de liste des colonnes (`after: None` : une colonne ne se place pas après `display_name`).
- **Droits** : une valeur stockée est calculée sans les règles du lecteur et lisible par quiconque lit le
  modèle. Vérifié champ par champ : des nombres d'élèves, des sommes de durées, un nombre de salles, un
  booléen — aucun nom, aucune donnée d'une ligne illisible. Changement : un compte restreint à une partie
  des élèves voyait des effectifs partiels (comptés avec ses règles), il voit désormais l'effectif réel
  (test).
- **Schéma et migrations** (écrites avant la montée des manifestes) : `base_school` **1.14.0**
  (`post_fill_stored_student_counts`), `timetable_base` **1.13.0**
  (`post_fill_stored_course_and_half_board_fields`), `timetable_preparation` **1.2.0**
  (`post_fill_stored_teacher_hours`) : les colonnes sont ajoutées par les ajouts automatiques (§ 28.C),
  les scripts les remplissent (`recompute_stored_fields`). **Essai sur une copie de `timetable.db`**
  (dossier temporaire de la session, colonnes retirées pour retrouver l'état d'avant, configuration
  d'instance pointant dessus, `python -m backend.app.core.modules sync --db demo`) : « mise à niveau
  faite » (1,7 s) ; versions 1.14.0 / 1.13.0 / 1.2.0 ; 0 écart entre la valeur stockée et le calcul de la
  propriété sur les 33 classes, 41 liens MEF–classe, 827 cours, 2 services, 89 enseignants. **La vraie
  `timetable.db` a été mise à niveau par le serveur de développement** (`--reload`) : colonnes ajoutées à
  zéro dès le changement des modèles (détection des ajouts du socle), puis remplies à la montée des
  manifestes (versions constatées : 1.14.0 / 1.13.0 / 1.2.0 ; 85 enseignants sur 89 avec une HSA non
  nulle).
- **Les liens « Ouvrir » par l'API** (copie migrée, administrateur de test, `?domain=&fields=id&limit=1`) :
  cours placés en attente de salle **372** (= le calcul de la propriété en Python), enseignants en
  sous-service **0** et en sur-service **85** (= Python), services de demi-pension non conformes **0**,
  classes sans élève **0** (avec élèves 33) — **200** pour les quatre ; projets d'accompagnement sans
  accompagnant : **400** « ne se filtre pas côté serveur » (voir plus haut). Tri : `teachers?order=
  hsa_duration_minutes desc` (1 260, 1 200, 1 110), `divisions?order=total_computed_student_count` ;
  `read_group` des enseignants par établissement avec `hsa_duration_minutes:sum`. Front :
  `services/tileData.ts` passe de lui-même au comptage serveur (capacité `filterable` publiée) — seul son
  commentaire a changé ; contrat typé régénéré (`npm run api:types` : les 13 champs deviennent des
  colonnes `number` obligatoires).
- **Coût en écriture** (`test_query_budgets.py`, nouveau `test_stored_fields_write_query_budget`) : un élève
  qui change de classe 43 + 0 (borne 46 ; 35 sans les écouteurs), la durée d'un cours 65 + 0 (borne 68 ;
  53 sans eux). Listes resserrées : `teachers` 31 → 28, `divisions` 26 → 25, `courses` 50 → 48 (bornes 31,
  28, 51). **Hors de ce lot** : `set_placement` mesure 74 + 0 pour une borne de 72 depuis le commit
  `a56c056a` (contrôle des parties de classe au placement, autre session) — mesuré à l'identique sans les
  écouteurs des champs stockés ; borne portée à 77 avec cette explication.
- **Tests.** Nouveau `backend/tests/test_stored_fields.py` (15) : colonne typée et valeur par défaut, jamais
  une entrée (schémas, import), toutes les dépendances déclarées se résolvent, déclarations fautives
  refusées ; recalcul sur **chaque dépendance** — liens MEF–classe (création, prévision, suppression),
  élèves (création, changement de classe : ancienne **et** nouvelle classe, changement de MEF, sortie,
  suppression), exigences de salle et groupes de salles (trois maillons), heures des enseignants (lignes,
  cours many2many des deux côtés, durée, alternance, pondération et sa valeur, périodes et leurs dates,
  changement d'enseignant, suppression du cours, cours composé qui ne compte que par ses enfants),
  conformité demi-pension (jour de la grille, jours du service, pas horaire) ; valeurs écrites en base
  avant validation et annulées par un retour arrière ; **lot** (2 puis 8 classes touchées par un même
  vidage : seules les insertions s'ajoutent) ; **droits** (un compte restreint à un élève déclenche le
  recalcul : l'effectif compte les trois élèves) ; **recalcul complet** après du SQL brut (et rien à
  réécrire au second passage) ; **migrations** des trois modules sur des colonnes remises à zéro ; **API**
  (filtre, tri, `read_group` avec somme, valeur envoyée ignorée). **15 réussis sous SQLite et sous
  PostgreSQL.** Adaptés : `test_generic_search.py` (capacités : `unassigned_classroom_count` capable,
  `weighted_duration_minutes` sans capacité, `hybrid_property` agrégeable ; **79 réussis sous SQLite et
  sous PostgreSQL**), `test_api_contract.py` (champ stocké obligatoire et non nul dans le contrat),
  `test_query_budgets.py` (deux écritures mesurées, trois listes resserrées, `set_placement` voir plus
  haut), `timetable_preparation/tests/test_teacher.py` (part d'une discipline par
  `durations_for_discipline`). Résultats (pytest ciblé, un lot à la fois) : champs stockés, budgets,
  recherche **116 réussis** ; `base_school` et `timetable_preparation` **218** ; `timetable_base`,
  `base_school_french`, `timetable_french` **565** ; `timetable_solver` et `llm_base` **567** ;
  `test_api`, `test_generic`, copie, import/export (4), droits, règles de lecture de l'ORM, mode système,
  préchargement, noms des liens, listes restreintes, noms d'usage, types des champs liés **321 réussis, 1
  ignoré** (et `test_api` relancé depuis la racine du dépôt : son pool d'impression ne trouvait pas le
  paquet lancé depuis `backend/tests`) ; mise à niveau et mécanisme des modules, activation, `ui.json`,
  schéma des écrans, validation, gestionnaire d'erreurs, unicité, élève sans classe, champs d'audit,
  instance de démonstration, réglages, confirmations, identifiants externes, modèles d'export, filtres,
  relations des domaines, ordre par défaut, parité, conditions d'interface, cliquet, contrôles au
  démarrage **353 réussis** ; contrat, renvois de l'architecture, i18n, textes non traduits, architecture
  **57 + 6 réussis**. Front : **vitest 1 006 réussis (168 fichiers), typecheck sans erreur**. Cliquet :
  mypy 203, ESLint 1 047, knip 0 (= références) ; ruff 1 108 pour 1 106 — les **deux** erreurs de plus
  (`I001` dans `timetable_base/models/course.py` et `test_placement_class_parts.py`) viennent du commit
  `a56c056a` de l'autre session (vérifié sur `HEAD`), aucune de ce lot.
- **Documentation** : architecture.md § 5.H (champ par lot stocké), **§ 5.I** (point 4 : jamais de calcul
  écrit deux fois, `hybrid_property`, `sql=` retiré ; **point 5, nouveau : le mécanisme** ; inventaire mis
  à jour ; champs stockés ; proposition pour le champ non stockable ; coût), § 5.J (type d'un champ
  stocké), § 9.L (budgets), § 15.V (contexte ambiant retiré), § 15.X (capacités), § 18.M (drapeaux),
  § 20.C, § 28.Q (tuiles comptées au serveur) ; spec.md (points à traiter, `Division`, `MefDivision`,
  champs TRMD et HSA des enseignants, TRMD).
- **Écarts et restes** :
  - **lien « Ouvrir » des projets d'accompagnement sans accompagnant** toujours cassé (champ non
    stockable) : proposition `search=` à décider ;
  - un champ stocké ne suit pas une écriture faite hors de l'ORM (SQL brut, cascade de la base seule,
    restauration d'un fichier) : `recompute` après coup ; il ne dépend pas d'un champ stocké d'un autre
    modèle ;
  - `depends_models` recalcule **tout** le modèle à chaque écriture du modèle cité (ici, tout paramètre
    système recalcule les services de demi-pension : quelques lignes) ; à réserver aux petites tables ;
  - les caches du navigateur ne sont pas invalidés entre ressources (un élève écrit ne relit pas la
    liste des classes avant 30 s) — comme avant, où l'effectif était calculé à la lecture ;
  - les colonnes des enseignants changent de place dans le schéma (fin des colonnes) : sans effet sur
    les écrans déclarés ;
  - suite complète du back non lancée (consigne).

### 31. Décision n° 11 — « Retirer et placer » depuis une fiche : la place et la saisie en une transaction — suites du bilan — fait

- **Serveur — choix : élargir `place_displacing`** (`timetable_base/models/course_placement_actions.py`)
  d'un argument facultatif `values`, plutôt qu'une variante pour la fiche : un seul chemin pour retirer
  et placer ; la grille et la Fiche T l'appellent comme avant, sans `values`. `values` (ce qu'envoyait
  le PATCH refusé) passe par `core/api/generic.py::form_update_values` : schéma de mise à jour de la
  ressource (`UPDATE_SCHEMAS`, rempli avec les routes ; même 422 `VALIDATION_ERROR` champ par champ,
  libellés compris, que le PATCH — une `pydantic.ValidationError` relevée en `RequestValidationError`),
  puis **`prepare_update_values`, le chemin d'écriture du PATCH générique sorti de
  `make_update_endpoint` et désormais partagé** (nettoyage `clean_payload`, champs d'un module
  désactivé, masques renvoyés tels quels, confirmation à l'enregistrement : un modèle qui en demande
  une la verrait refusée en 409 `CONFIRMATION_REQUIRED` ; `Course` n'en demande pas). Les valeurs sont
  validées **avant** tout retrait, puis écrites avec la place par **un seul** `self.update()` (droits
  d'écriture du domaine, `@constrains`, champs stockés) ; la place demandée l'emporte sur la même clé
  de `values`. Une erreur annule toute la transaction (appel générique d'une méthode d'instance),
  retrait des cours gênants compris. Jeton d'écriture et mode exclusif : ceux du routeur générique.
  Signature publiée inchangée (corps `CallPayload` générique) : contrat typé non régénéré (test de
  fraîcheur vert).
- **Front — rattrapage d'un enregistrement refusé** (`services/errorBehaviors.ts`, nouveau registre à
  côté des comportements par code ; branchement `writeRecoveries` d'`AppHooks`, enregistré par
  `activateModules`). `updateGenericItem` (`services/api.ts`) le lance quand le PATCH est refusé, avec
  `RefusedWrite {resource, id, values}`, comme il lance déjà la confirmation à l'enregistrement : la
  promesse de l'enregistrement **attend** la décision de l'utilisateur. `timetable_base` enregistre
  `PLACEMENT_CONFLICT → timetable.ts::recoverCourseWrite` (cours existant, `details.course.id` = id
  écrit) : la fenêtre s'ouvre avec la saisie (`PendingConflict.values`, sans `id`). « Retirer N cours
  et placer » appelle `placeCourseDisplacing(…, values)` puis rend la fiche relue (`fetchGenericItem`,
  repli sur le cours rendu) : l'écran traite l'enregistrement comme réussi (fiche plus « modifiée »,
  ligne de liste à jour, « Ressource modifiée avec succès ! »), sans « Annuler » dans la notification
  (`restore_places` ne remettrait que des places). Conflit restant : la fenêtre se rouvre en gardant la
  saisie. Autre erreur : son message, et l'enregistrement échoue avec l'erreur d'origine marquée
  `handled` (aucun second message). « Annuler » et « Échanger » (qui ne pose que les places)
  n'enregistrent pas la fiche, qui garde sa saisie. Une seule fiche attend à la fois : un second refus
  pendant l'attente est un simple message. Les écrans (`useListFormScreen`, `SingleRecordForm`,
  `GenericListModal`, Fiche T) n'ont pas changé.
- **Changement de comportement visible** : tout enregistrement d'un cours existant par le PATCH générique
  en profite — formulaire, ligne de liste, fenêtre d'une fiche, **et un champ changé dans la Fiche T**
  (enseignant, salle… refusé pour chevauchement : « Retirer et placer » enregistre désormais ce champ,
  au lieu de ne reposer que la place). Les gestes de la grille et de la Fiche T (`set_placement`,
  `swap_with`…) ne changent pas.
- **Tests** : back — `test_api.py` (+3 : place et champs de la fiche en une transaction, `id`,
  `display_name` et place de `values` ignorés ou écrasés ; valeur mal formée → 422 `details.fields`
  « Durée », `@constrains` → 400, et dans les deux cas ni fiche, ni place, ni retrait ; lecteur → 403,
  rien d'écrit), `test_client_solve_lease.py` (+1 : `WRITE_TOKEN_STALE`, `SOLVE_IN_PROGRESS`, rien
  d'écrit). Lancés : `test_api.py`, `test_client_solve_lease.py`, `test_error_handlers.py`,
  `test_validation_errors.py`, `test_save_confirmations_api.py` **161 réussis** ; `test_generic.py`,
  `test_modules_activation.py`, `test_secret_settings.py`, `test_settings_form.py`,
  `test_stored_fields.py`, `test_unique_constraints.py`, `test_query_budgets.py`,
  `test_access_control.py`, `test_architecture.py` (chemin du PATCH partagé : masques, modules
  désactivés…) **214 réussis** ; `test_architecture_docs.py`, `test_api_contract.py`, `test_i18n.py`
  **37 réussis**. Suite complète non lancée (consigne). Front — `timetable.conflict.test.ts` (+5,
  « PLACEMENT_CONFLICT à l'enregistrement d'une fiche » : vrai `updateGenericItem` sur un `fetch`
  simulé — saisie envoyée avec la place et fiche relue rendue ; autre erreur : un message, échec
  `handled` ; conflit restant : saisie gardée puis enregistrée ; « Annuler », « Échanger » ; autre
  ressource ou autre cours non rattrapés). **Vitest : 1 011 réussis (168 fichiers) ; typecheck sans
  erreur.** Cliquet : mypy 203, ESLint 1 047, knip 0 (= références) ; ruff 1 108 pour 1 106 — les deux
  `I001` de plus sont ceux de l'autre session relevés à l'entrée 30 (`course.py`,
  `test_placement_class_parts.py`, fichiers non touchés ici).
- **Vérifié dans le navigateur** (copie de la base de démo par l'API de sauvegarde de SQLite dans le
  dossier temporaire de la session, bundle construit à part, uvicorn seul sur la copie, port 8771,
  administrateur local de test ajouté à la copie ; serveur arrêté ensuite, celui du port 8000 jamais
  touché) : fiche de « FRANCAIS - 3E1 - BOYER » (mardi 8h) — créneau passé à jeudi 8h **et**
  « Co-enseignement » coché, Enregistrer → PATCH 409, fenêtre « Ce créneau est occupé » (le cours du
  jeudi, enseignant et classe partagés), bouton Enregistrer en attente ; « Retirer 1 cours et placer »
  (replacement automatique décoché) → `place_displacing` 200 puis `GET courses/2` 200 ; fiche plus
  modifiée, « Ressource modifiée avec succès ! » ; en base : cours placé jeudi **avec** le
  co-enseignement, cours du jeudi retiré. Second cours (vendredi → jeudi, co-enseignement coché) :
  « Annuler » → fiche toujours modifiée, saisie gardée, rien en base ; puis « Retirer et placer » avec
  une durée de 7 min glissée dans `values` (requête modifiée dans la page) → un seul message « La durée
  du cours (7 min) doit être un multiple exact du créneau standard (30 min). », fiche toujours
  modifiée, et en base **rien** : ni place, ni co-enseignement, ni retrait du cours gênant. Console :
  seulement les 409/400 attendus. **Non vérifié** : le même chemin depuis la Fiche T et une ligne de
  liste (couverts par le mécanisme commun et les tests).
- **Documentation** : `spec.md` § 7 de la grille (« Depuis une fiche : la saisie part avec la place ») ;
  architecture § 15.O bis (« Retirer et placer depuis une fiche », choix et chemin partagé ; tests) et
  § 15.AU point 3 (rattrapage d'un enregistrement refusé, nouveau) ; ligne 11 du tableau des décisions.
- **Écarts et restes** :
  - « Échanger les deux cours » depuis une fiche ne pose toujours que les places (hors de la décision) :
    la fiche reste « modifiée », ses autres champs à enregistrer de nouveau ;
  - un modèle à confirmation à l'enregistrement n'est pas pris en charge par ce chemin (409
    `CONFIRMATION_REQUIRED` affiché comme un message) — sans objet pour `Course` aujourd'hui ;
  - l'édition groupée de plusieurs cours (`Promise.all`) : un seul conflit attend à la fois, les autres
    restent des messages ;
  - suite complète du back non lancée (consigne).

### 32. Décision n° 12 — les routes de `timetable_solver` sous `/api/solver`, `/api/timetable` au seul `timetable_base` — suites du bilan — fait

- **Serveur.** `timetable_solver/timetable_routes.py` change de préfixe (`/api/timetable` →
  `/api/solver`) ; fonctions, corps et réponses inchangés. Les quatre adresses : `GET /api/solver/status`,
  `GET /api/solver/score`, `GET /api/solver/courses/{course_id}/heatmap`, `POST /api/solver/stop`.
  Pas de préfixe par module (`/api/timetable_solver/…`), pas d'alias des anciennes adresses
  (décision). Le fichier garde son nom (`timetable_routes.py` : catalogues `.po`, cliquet ruff et
  renvois de la documentation le citent ; sa docstring dit ce qu'il sert).
- **Recouvrement avec `/api/solver/{kind}/…` : aucun.** Les routes de `solver_routes.py` ont deux
  segments après le préfixe (`POST /{kind}/claim`, `GET /{kind}/problem`, `POST /{kind}/result`,
  `POST /lease/renew|resume|release`) ou un nom fixe (`GET /mode`) : `{kind}` ne capte jamais
  `status`, `score` ni `stop`, et `/courses/{id}/heatmap` (trois segments) ne ressemble à aucune.
  L'ordre de déclaration (`routes.py` inclut `timetable_routes` avant `solver_routes`) n'a donc pas
  d'effet. `assert_unique_routes` ne voit que les doublons exacts (même méthode, même chemin) : il ne
  dirait rien d'une route à paramètre qui en capterait une autre ; sa docstring le précise désormais.
  D'où deux tests dans `test_route_guard.py` : pour huit adresses (les quatre déplacées et quatre de
  `solver_routes.py`), la route qui les sert vraiment — la première reconnue en entier, comme
  Starlette — est la bonne fonction de `timetable_solver` ; aucune route d'un autre module que
  `timetable_base` ne reste sous `/api/timetable/`.
- **Onglets restés sur l'ancienne interface** : vérifié par `TestClient`, `GET /api/timetable/status`
  répond 404 `NOT_FOUND` en JSON **avec** `X-Skolastix-Build` (posé sur toute réponse de `/api/…`) :
  `apiFetch` compare cet identifiant et affiche le bandeau « Une nouvelle version… [Recharger] »
  dès le premier appel (architecture § 32).
- **Appelants hors de l'interface** (cherchés par `git grep` : `deploy/` — Caddy, fail2ban, systemd,
  paquet —, `desktop/`, `frontend/e2e/`, `frontend/scripts/`, `site/`, `tools/`, scripts `.sh`, service
  worker) : un seul, `user_doc/demo_video/generate_demo_edgetts.py` (sondage de l'état et commentaire
  de l'arrêt), adapté. Les tests de bout en bout n'appellent ni ne simulent ces adresses.
- **Front** : `modules/timetable_solver/api.ts` (les quatre appels, en-tête) ; commentaires de
  `solver.ts`, `scoreDetail.ts`, `scoreComparison.ts`, `useLocalHeatmap.ts`,
  `workers/heatmap.worker.js`, `scoreDetail.test.ts`. Le Worker du calcul et `useClientSolve.ts`
  n'appelaient aucune de ces adresses (seulement `/api/solver/{kind}/…` et `/lease/…`), rien à
  changer. **Contrat typé régénéré** (`npm run api:types`) : seuls les quatre chemins et leurs
  `operationId` changent dans `api.contract.json` et `api.generated.ts` ; aucun code ne les lisait
  par leur chemin.
- **Commentaires du code** : `course_placement_adapter.py`, `course_placement_solver.py`, deux
  commentaires Rust (`klepsydrix_solver_core/.../score.rs`, `klepsydrix_solver_wasm/src/lib.rs`,
  commentaires seuls : ni recompilation, ni changement de `RULES_VERSION`), `core/route_guard.py`.
- **Tests adaptés** : `test_client_solve_lease.py` (10 appels à `status`/`stop`), `test_query_budgets.py`
  (score, budget inchangé), `test_route_guard.py` (exemple synthétique sous `/api/solver`, +9 cas),
  docstrings de `test_access_control.py`, `test_solver.py`, `test_wasm_score_parity.py`.
- **Tests et résultats** : `test_route_guard.py`, `test_api_contract.py`, `test_architecture_docs.py`,
  `test_modules_activation.py` **59 réussis** ; `test_client_solve_lease.py`, `test_access_control.py`,
  `test_query_budgets.py` **117 réussis** ; `backend/app/modules/timetable_solver/tests` (statut,
  arrêt, aide au placement, score, calcul) **519 réussis** ; `test_i18n.py`, `test_error_codes.py`,
  `test_spa_and_lazy_engines.py` **41 réussis** ; `test_api.py` **94 réussis**. Suite complète non
  lancée (consigne). Front : **vitest 1 011 réussis (168 fichiers), typecheck sans erreur.** Cliquet :
  mypy 203, ESLint 1 047, knip 0 (= références) ; ruff 1 108 pour 1 106, les deux `I001` de plus
  étant ceux de l'autre session déjà relevés aux entrées 30 et 31 (`course.py`,
  `test_placement_class_parts.py`), aucun dans les fichiers touchés ici.
- **Documentation** : architecture § 28 (liste des routes du module ; § 28.S « Routes en double »
  allégé et nouveau paragraphe « Un espace de noms par module, sans préfixe par module »), § 18.F et
  § 18 (contournements, score et carte de chaleur), § 4, § 9, § 13, § 26 (adresses) ;
  `reference-genere.md` régénéré ; ligne 12 du tableau des décisions.
- **Écarts et restes** :
  - un onglet ouvert sur l'ancienne interface, **sous Vite** (développement, pas de
    `build-id.txt`, donc pas d'en-tête), ne voit pas le bandeau : il reçoit des 404 jusqu'au
    rechargement ;
  - les documents d'archive et l'audit (`specs/archive/`, `audit_architecture.md`) gardent les
    anciennes adresses : ils racontent l'état d'alors ;
  - suite complète du back non lancée (consigne).

### 33. Décision n° 13 — l'emploi du temps d'un élève devient une méthode de lecture de `Student` ; plus aucune route sous `/api/timetable` — suites du bilan — fait

- **Serveur.** `GET /api/timetable/students/{student_id}/timetable` devient la méthode
  `timetable(self, db)` de l'élève, `@requires_access("read")`, ajoutée à `Student` (module
  `base_school`) par l'extension `StudentTimetable` de `timetable_base` (`models/student.py`, à côté
  de `rpc_assign_staff_to_course`). Appel : `POST /api/generic/students/{id}/call/timetable` (le
  mécanisme générique des méthodes n'a que des `POST`, entrée 20). Contenu renvoyé inchangé (`date`,
  `student` — id, nom, classe, groupes —, `fragments` de `student_timetable.fragment_rows`).
- **Droits, identiques à l'ancienne route.** L'appel générique lit l'élève par `Student.read()` (filtre
  de lecture du moteur de droits) : hors de portée **ou sans droit de lecture des élèves**, 404
  `NOT_FOUND` (« Instance introuvable »), comme l'ancienne route (`Student.read` vide → 404) ; puis
  `_check_rpc_access` exige le droit de lecture de `students` ; la méthode vérifie
  `require_model_access(db, Course, "read")` (403 `ACCESS_DENIED` sans droit de lecture des cours ;
  domaine de lecture des cours non appliqué, comme avant). La classe de l'élève est lue sous ses
  propres droits (nom affiché), comme avant. Module `timetable_base` désactivé : la méthode est
  refusée par `_check_rpc_access` (méthode apportée par un module inactif), là où la route l'était par
  `module_guard`.
- **Routeur retiré.** `timetable_base` n'a plus de `routes.py` ni de `timetable_routes.py` (un module
  sans `routes.py` est simplement ignoré par `include_module_routes`, rien d'autre à changer :
  manifeste, `assert_all_routes_scoped` et `assert_unique_routes` sont génériques). Entrée
  `« Élève non trouvé »` retirée à la main du catalogue `timetable_base/i18n/en.po` (texte qui
  n'existe plus). Docstring de `core/error_handlers.py::_resource_model_for_path` (exemple
  `/api/solver/courses/<id>/…` au lieu de `/api/timetable/<ressource>/…`).
- **Test de l'entrée 32 adapté (décision).** « Aucune route d'un autre module que `timetable_base`
  sous `/api/timetable` » n'a plus d'objet : il devient `test_plus_aucune_route_sous_api_timetable`
  (`test_route_guard.py`) — **aucune route** sous `/api/timetable` (ni le préfixe seul), quel que soit
  le module, et sans `requires_modules`. Le préfixe n'appartient plus à personne : une route qui y
  reviendrait doit être une décision, pas un oubli (et ne recevrait pas, sinon, les vieux onglets qui
  appelleraient encore les anciennes adresses). `test_modules_activation.py::
  test_schema_hides_routes_of_an_inactive_module` vérifiait qu'une route de `timetable_base` restait
  dans le schéma filtré : il vérifie désormais `/api/generic/courses` (ressource de `timetable_base`,
  actif).
- **Front.** `fetchStudentTimetable` (`modules/timetable_base/api.ts`) appelle
  `callInstanceMethod('students', id, 'timetable')` ; `apiFetch` n'y est plus importé ; filtre
  « Élèves » du visualiseur et onglet « Emploi du temps » de la fiche Élève inchangés
  (`studentTimetables.ts` n'a pas bougé). Nouveau `modules/timetable_base/api.test.ts`. **Contrat typé
  régénéré** (`npm run api:types`) : seul le chemin `/api/timetable/students/{student_id}/timetable`
  et son opération disparaissent (`api.contract.json`, `api.generated.ts`) ; `ui.schema.json`
  réécrit à l'identique.
- **Différence de comportement à connaître** : la lecture passe désormais par un `POST`, donc par les
  garde-fous des écritures, comme toute méthode appelée à distance (`ensure_related_record`
  aussi) : refusée en 409 `WRITE_TOKEN_STALE` si l'onglet envoie un jeton d'écriture périmé (calcul
  terminé ailleurs ; l'interface recharge alors ses données, avec la notification « votre action n'a
  pas été appliquée » propre à ce code), et refusée par `apiFetch` si la base a changé dans un autre
  onglet. Documenté au § 18.F.
- **Tests et résultats** : `test_access_control.py` — nouvelle classe `TestStudentTimetableMethod`
  (+4 : droits de lecture des élèves et des cours suffisent ; sans droit sur les cours 403 ; sans
  droit sur les élèves 404 ; élève hors du domaine de lecture 404) ; `test_api.py::
  test_student_timetable_for_the_viewer` (appel de la méthode : clés et contenu de la réponse, date
  de `timetable_date`, morceau attendu ; élève inconnu 404 `NOT_FOUND` ; ancienne adresse 404).
  `test_access_control.py`, `test_route_guard.py`, `test_modules_activation.py` **109 réussis** ;
  `test_api.py` **94 réussis** ; `test_route_guard.py`, `test_api_contract.py`,
  `test_architecture_docs.py`, `test_modules_activation.py`, `test_i18n.py`, `test_error_codes.py`,
  `test_spa_and_lazy_engines.py` **100 réussis** ; `test_access_control.py`, `test_query_budgets.py`,
  `test_generic.py`, `test_student_course_adjustment.py`, `test_student_without_division.py`
  **158 réussis** ; `test_delete_impact.py`, `test_reports_timetable.py` **62 réussis**. La route
  n'était pas dans `test_query_budgets.py`. Suite complète non lancée (consigne). Front : **vitest
  1 017 réussis (170 fichiers)**, typecheck sans erreur. Cliquet : mypy 203 (= référence), knip 0,
  ESLint : aucune erreur dans les fichiers touchés ici (les nouvelles erreurs relevées,
  `ListPreviewField.vue` et `ListPreviewField.crossRow.test.ts`, sont celles de l'autre session) ;
  ruff 1 107 pour 1 106 : les deux `I001` de l'autre session déjà relevés (`course.py`,
  `test_placement_class_parts.py`) et une erreur de moins ailleurs — référence **non** resserrée, pour
  ne pas y figer les deux `I001` de l'autre session.
- **Documentation** : architecture § 18.F (titre de la section, paragraphe « Emploi du temps effectif
  d'un élève » qui remplace « Ce qui reste dans `timetable_routes.py` »), § 15 (« Filtre « Élèves » »,
  tests ; ligne `timetable_base/api.ts` du tableau de MOD-2), § 28 (contenu de `timetable_base` dans
  le tableau des modules ; « Un espace de noms par module… », § 28.S) ; `reference-genere.md`
  régénéré ; ligne 13 du tableau des décisions. `spec.md` : rien à changer (il ne cite pas l'adresse).
- **Écarts et restes** :
  - **les deux suppressions de fichiers sont déjà dans un commit de l'autre session** : faites par
    `git rm`, donc indexées, elles ont été emportées par le commit `216cd323` (« Proposition
    pré-rentrée : plan détaillé du lot 4… »), passé pendant ce travail. Le reste (méthode, tests, front,
    contrat, documentation) n'est pas commité : tant qu'il ne l'est pas, `HEAD` n'a plus la route et le
    front l'appelle encore ;
  - les documents d'archive et l'audit gardent l'ancienne adresse (état d'alors) ;
  - suite complète du back non lancée (consigne).

### 34. Décision n° 14 — erreurs de validation du serveur affichées champ par champ dans la fiche (`details.fields`) — suites du bilan — fait

- **Qui affiche le refus.** Jusqu'ici, le `saveHandler` des écrans attrapait l'erreur et la passait à
  `showError` : la fiche ne la voyait jamais. Il la **lève** désormais, et `GenericForm::submitForm`
  l'affiche (contrat documenté sur la prop : `true` enregistré, `false` échec déjà signalé, erreur levée
  = à afficher par la fiche). Trois appelants, tous adaptés : `useListFormScreen.ts::onSubmitGeneric`
  (fiche en panneau et fiche en fenêtre de repli), `saveRecordDialog` (fiches ouvertes en fenêtre par un
  widget de relation), `SingleRecordForm.vue::save`. Le repli du message devient celui de la fiche
  (« Impossible d'enregistrer la ressource. ») ; la fenêtre d'une relation disait « Échec de
  l'enregistrement. » (repli seulement : une `ApiError` porte toujours son message). La garde des
  modifications non enregistrées passe par `submitForm` : même affichage.
- **Champs en erreur** (`useFormState.ts::showServerFieldErrors`). Pour une `ApiError`
  `VALIDATION_ERROR` non `handled` qui porte `details.fields` : les champs cités **que la fiche affiche**
  (`formLayout.ts::displayedFieldKeys`, nouveau : présents dans la mise en page, onglets et plis compris,
  non masqués par `invisibleExpr`) reçoivent leur message dans `fieldErrors`, le dictionnaire déjà
  utilisé par la validation des champs obligatoires — donc le **même rendu** (`FormFieldCells.vue` :
  message sous le champ avec l'icône, bord rouge par `.form-field-error-wrap`, `aria-invalid`,
  `aria-describedby` vers le message), aucun second style. Le chemin du premier champ dans l'ordre de la
  fiche est ouvert (onglet, groupe repliable) et il reçoit le focus : `findFirstInvalidRequiredField`
  est devenu un cas de `findLayoutFieldPath(éléments, prédicat)` (nouveau, même parcours), et
  l'ouverture du chemin est sortie dans `GenericForm::openLayoutPath`, partagée par les deux
  validations. Deux messages sur un même champ (lignes d'une liste intégrée, `loc` de Pydantic dont le
  premier segment est la collection) se suivent.
- **Effacement à la saisie.** Une erreur du serveur garde la valeur refusée (forme normalisée de la
  détection de saisie non enregistrée) et disparaît dès que la valeur du champ en diffère, sans toucher
  aux autres champs ; une valeur vide réécrite sous une autre forme par un widget qui se monte à
  l'ouverture de l'onglet ne l'efface pas. **Correction en passant** : l'écho de chaque saisie (la fiche
  remonte sa saisie au parent, qui la lui renvoie en props) rappelait `initializeModel`, qui effaçait
  **toutes** les erreurs — une frappe dans n'importe quel champ effaçait celle des autres. L'effacement
  général n'a plus lieu que pour un nouvel enregistrement chargé ; à l'écho, seules les erreurs de champs
  obligatoires sont effacées, comme avant (comportement d'origine gardé à l'identique pour elles).
- **Notification (choix).** Quand au moins un champ cité est affiché, la notification ne répète pas les
  messages placés sous les champs : « Enregistrement refusé : un champ est à corriger. » /
  « … %{count} champs sont à corriger. » (`$ngettext`, entrée ajoutée à la main à
  `frontend/src/i18n/en.po`). Raisons : le message détaillé est lu par les lecteurs d'écran avec le
  champ qui reçoit le focus (`aria-describedby`) ; la notification (`aria-live`) annonce le refus et le
  nombre de champs ; la répéter doublerait la lecture. Les champs cités que la fiche n'affiche pas
  (absents de la mise en page, ou masqués) n'ont pas d'autre place : leurs messages suivent la phrase,
  un par ligne (`white-space: pre-wrap` des notifications). Aucun champ affiché : `showError`, message
  complet du serveur, comme avant. (La validation des champs obligatoires, elle, répète toujours son
  message en notification : non modifiée.)
- **Sans changement** : les erreurs métier sans `details.fields` (`PLACEMENT_CONFLICT` et son rattrapage,
  `UNIQUE_VIOLATION`, `VALIDATION_ERROR` 400 des `@constrains`, `WRITE_TOKEN_STALE`…) passent par
  `showError` et le registre des comportements, exactement comme avant.
- **Édition en ligne d'une ligne de liste : non faite (pas simple).** La ligne refusée reprend son
  ancienne valeur (`onUpdateGenericInline`, `GenericListModal::onUpdateItem`) : une cellule en erreur
  afficherait un message à côté d'une valeur qui n'est plus celle refusée ; et rien ne descend une
  erreur de l'écran jusqu'à la cellule (écran → panneau → `GenericList` → `GenericListRow` → widget de
  cellule, aucun état d'erreur de cellule aujourd'hui). Le message reste une notification (documenté).
- **Fichiers** : `frontend/src/components/GenericForm.vue`, `components/form/useFormState.ts`,
  `components/form/formLayout.ts`, `components/SingleRecordForm.vue`, `composables/useListFormScreen.ts`
  (deux `try/catch` retirés, corps désindentés : `git diff -w` pour lire), `frontend/src/i18n/en.po`
  (une entrée) ; tests `components/GenericForm.serverErrors.test.ts` (nouveau),
  `components/SingleRecordForm.test.ts`.
- **Tests et résultats** : `GenericForm.serverErrors.test.ts` (7 : champ en erreur sur un onglet non
  affiché — rendu, `aria-invalid`, `aria-describedby`, onglet ouvert, focus, notification courte ;
  deux champs, focus au premier, effacement du seul champ modifié ; groupe repliable ouvert ; champ
  absent : son message dans la notification ; champ masqué par sa condition : message complet, rien sous
  les champs ; `UNIQUE_VIOLATION` : notification seule, onglet inchangé ; nouvel enregistrement chargé :
  erreurs effacées) ; `SingleRecordForm.test.ts` (+1 : refus levé par le vrai `saveHandler`, affiché
  sous le champ). **Vitest : 1 025 réussis (171 fichiers) ; typecheck sans erreur.** Pas de code
  serveur modifié : pas de pytest, sauf `test_architecture_docs.py` (4 réussis, 1 échec qui n'est pas
  de ce travail : `test_generated_reference_is_up_to_date`, le réglage
  `SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS` de l'autre session manque à `reference-genere.md`, non
  régénéré ici pour ne pas mêler les deux travaux). Cliquet : mypy 203 (= référence), knip 0 ; ESLint
  1 057 pour 1 047 — toutes les nouvelles erreurs sont dans `ListPreviewField.vue` (autre session),
  une de moins ici (`err: any` retiré de `SingleRecordForm.vue`) ; ruff 1 108 pour 1 106 (les `I001` de
  l'autre session, aucun fichier Python touché ici). Références **non** resserrées (elles figeraient
  les erreurs de l'autre session).
- **Vérifié dans le navigateur** (copie de la base de démo par l'API de sauvegarde de SQLite dans le
  dossier temporaire de la session, bundle construit à part, uvicorn seul sur la copie, port 8794,
  administrateur local de test ajouté à la copie ; serveur arrêté ensuite, celui du port 8000 jamais
  touché) : fiche en panneau de « Salle 101 » — nom modifié, onglet « Cours » affiché, `capacity`
  remplacée par `"abc"` dans le corps du PATCH (requête modifiée dans la page, pour contourner la
  vérification du champ nombre) → PATCH 422 ; l'onglet « Général » se rouvre, « Le champ « Capacité
  de places » attend un nombre entier. » sous le champ, bord rouge (`rgb(185, 28, 28)`, couleur
  danger), `aria-invalid="true"`, `aria-describedby` = id du message, focus dans le champ, notification
  « Enregistrement refusé : un champ est à corriger. » ; saisie de 31 → message et `aria-invalid`
  disparus. Code passé à « C102 » (doublon) → notification seule « La valeur du champ « Code de la
  salle » est déjà utilisée par un autre enregistrement. », aucun champ en erreur. Fiche en fenêtre
  (type de salle ouvert par la flèche du many2one), curseur dans « Libellé long », `code` remplacé par
  `123` → 422, « Valeur invalide pour le champ « Code ». » sous « Code », focus déplacé sur « Code »,
  fenêtre restée ouverte. Aucune donnée enregistrée (saisies remises à l'identique avant de quitter).
- **Documentation** : architecture § 15.AX (paragraphe « Refus du serveur : erreurs champ par champ »,
  lignes `useFormState.ts` et `formLayout.ts` du tableau), § 15.AU (point 2 : l'enregistrement d'une
  fiche passe par la fiche), § 18.J (`details.fields` placés par la fiche) ; `spec.md` :
  **FR-023 ter** (nouvelle ligne, juste après FR-023 bis — seul passage touché ici, le reste des
  modifications non commitées de `spec.md` est à l'autre session) ; ligne 14 du tableau des décisions.
- **Écarts et restes** :
  - édition en ligne d'une ligne de liste : notification gardée (ci-dessus) ;
  - les étapes d'un assistant (`GenericWizard`, évènement `submit`) affichent leurs erreurs elles-mêmes,
    non concernées ;
  - erreur d'une ligne d'une liste intégrée (one2many possédée) : le message va sous la liste entière
    (premier segment de `loc`), pas sous la cellule de la ligne ;
  - l'édition groupée affiche aussi les champs en erreur (le refus d'un des enregistrements) ;
  - `reference-genere.md` périmé par l'autre session (ci-dessus).

### 35. Décision n° 16 — groupes dépliés d'office : `read_group` avec `expand`, lignes de tous les groupes en une requête — suites du bilan — fait

- **Serveur** (`core/api/read_group.py`, sur le modèle de `web_read_group(expand=…)` d'Odoo). Nouveaux
  paramètres de `GET /api/generic/{r}/read_group` : `expand` (faux par défaut), `expand_limit` (lignes
  par groupe, 1 à 1 000, 80 par défaut), `expand_orderby` (ordre des lignes, validé comme `order=` de
  la liste : `check_order`, puis `order_clauses`, l'id départage), `expand_fields` (projection, validée
  comme `?fields=` contre la ligne de liste : `requested_fields`, `make_read_group_endpoint` reçoit
  désormais les champs et le schéma de la ligne), `expand_max_groups` (garde-fou, 50 par défaut).
  Chaque groupe de la page porte alors `__records`. **Une seule requête SQL pour les lignes**
  (`ranked_rows_query`) : sous-requête `id, clé du groupe, ROW_NUMBER() OVER (PARTITION BY clé ORDER BY
  ordre de la liste)` sur les lignes lisibles (filtre de lecture `_apply_access_read_filter`) qui
  vérifient le domaine (`search_clause`, même garde), restreinte aux clés des groupes de la page
  (`IN (…)` et `IS NULL` pour le groupe vide), puis `select(modèle, clé)` joint sur `rang <=
  expand_limit`, avec les options de chargement de la liste (`serialization_loader_options`). Les
  lignes passent par `prefetch_for_serialization` et `serialize_records` comme une page de la liste
  (projection, `relation_names`, champs calculés par lot) ; sans projection, par le schéma de la ligne
  (`row_schema.model_validate`), comme la réponse de la route de liste. **Types de regroupement** : la
  clé de partition est l'expression de regroupement elle-même — many2one, champ lié (sous-requête
  corrélée), sélection (énumération), booléen (`coalesce(…, false)`), date par période
  (`date_trunc`/`date()`), et **many2many** par les mêmes jointures que `read_group` (une ligne de deux
  groupes est numérotée dans chacun ; aucun cas laissé au dépliage). Un seul regroupement à la fois :
  `expand` avec `lazy=false` et plusieurs champs → 400 (message traduit, entrée ajoutée à la main à
  `core/i18n/en.po`). Au-delà de `expand_max_groups` groupes dans la page : aucune ligne lue, pas de
  `__records`.
- **Front.** `listConfig.autoExpandLevel` inchangé pour les écrans. Nouvelle clé typée
  **`listConfig.autoExpandMaxGroups`** (`ui_schema.py`, `ui.schema.json` et `ui.generated.ts` régénérés
  par `npm run api:types` ; le contrat de l'API n'a pas bougé : les routes génériques n'y sont pas). Le
  garde-fou est une seule règle dans `useListGrouping.ts::isPathExpanded(path, level, siblings)` :
  déplié d'office si `level < autoExpandLevel` **et** `siblings <= autoExpandMaxGroups` (`siblings` :
  nombre de groupes affichés ensemble, nouveau champ `ListGroupNode.siblings`, posé par les deux
  sources : page de groupes, ou sous-groupes d'un groupe). `ListDataState` reçoit `siblings` et
  `autoExpand()` (profondeur et garde-fou). `useServerListData.ts` : `expandOf(niveau)` ajoute `expand`
  (taille de page, ordre de la liste, `fields` de la source, garde-fou) au `read_group` d'un niveau qui
  est le **dernier** et déplié d'office — celui de premier niveau pour un regroupement à un niveau,
  **et aussi celui des sous-groupes lus au dépliage d'un groupe** quand ils sont le dernier niveau
  (même mécanisme, un appel de plus réduit : MEF par établissement puis niveau, une requête par
  établissement au lieu d'une plus une par niveau ; le premier niveau d'un regroupement à deux niveaux
  et l'arbre restent lus au dépliage, comme demandé). `nodeData(path, groupe)` choisit les données d'un
  groupe déplié : celles chargées au dépliage si elles sont de la génération courante (ou en cours),
  sinon les `__records` du groupe (même réponse que la génération, donc à jour), sauf si un « Voir
  plus » en avait chargé davantage (relu à la même taille) ; les nœuds à charger sont relevés pendant la
  construction des groupes (`groupTree`), plus par une seconde marche. **Taille par groupe** :
  `groupRowsLimit` = taille de page (10/20/30/50/100), **1 000 pour « Tout »** — la plus grande page que
  le serveur accepte (`MAX_LIST_LIMIT`) : « Tout » veut dire tout afficher, comme la liste plate qui lit
  alors toutes ses lignes par pages de 1 000, et un groupe plus grand garde « Voir plus » ;
  `GROUP_ROWS_LIMIT` (80) retiré. « Voir plus » ajoute une taille de page aux lignes affichées.
  **Cache TanStack** : les lignes reçues vivent dans l'entrée `{readGroup: …}` (clé avec les paramètres
  d'`expand`) ; un groupe déplié d'office ne fait jamais de seconde requête pour ses lignes (replier puis
  rouvrir : aucune requête), seul un groupe ouvert à la main (pas de `__records`) ou un « Voir plus » lit
  la route de liste. Aucune entrée par groupe n'est recopiée dans le cache des listes : elle ne serait
  jamais lue (un groupe pourvu de lignes n'en demande pas), choix expliqué au § 15.AT.
- **Mesures** (copie de la base de démo par l'API de sauvegarde de SQLite, dossier temporaire de la
  session, administrateur local de test ajouté à la copie). **SQL** (requêtes rejouées dans le processus
  par `TestClient` après amorçage, écouteur `before_cursor_execute`), Cours › Liste regroupée par
  matière, 30 groupes de la première page, 31 champs projetés comme l'interface :

  | | Requêtes HTTP | Requêtes SQL | Lignes | Octets | Traitement |
  |---|---|---|---|---|---|
  | avant (une lecture par groupe, 80 lignes) | 32 | 1 010 | 710 | 657 Ko | 572 ms |
  | avant, 30 lignes par groupe | 32 | 1 002 | 449 | 422 Ko | 527 ms |
  | après (`expand`, 30 lignes par groupe) | 2 | 52 | 449 | 422 Ko | 91 ms |
  | après (`expand`, 80 lignes par groupe) | 2 | 61 | 710 | 657 Ko | 128 ms |

  **Navigateur** (uvicorn seul sur la copie, port 8796, bundles construits à part — avant : front du
  dernier commit extrait par `git archive`, après : l'arbre de travail — ; même serveur, même base) :
  avant, 72 requêtes d'API pour l'ouverture de l'écran dont 32 pour la liste des cours (`read_group`,
  nombre de lignes, 30 lectures de groupe de 80 lignes, 654 Ko) ; après, 43 dont 2 (`read_group` avec
  `expand`, 422 Ko en 0,8 s, et le nombre de lignes).
- **Vérifié dans le navigateur** (même copie, serveur arrêté ensuite ; celui du port 8000 jamais
  touché) : Cours › Liste regroupée par matière : 30 groupes dépliés avec 449 lignes, aucune lecture
  par groupe ; replier puis déplier un groupe : aucune requête ; « Voir plus (14 autres lignes) » :
  une lecture de 60 lignes ; taille de page 10 : un seul `read_group` (`limit=10&expand_limit=10`) ;
  « Tout » : un `read_group` (`expand_limit=1000`), 31 groupes, les 827 lignes, aucun « Voir plus » ;
  regroupement par enseignant à 100 par page (85 groupes > 50) : `read_group` sans ligne (7 Ko), aucun
  groupe déplié, aucune lecture de groupe ; MEF (deux niveaux, `autoExpandLevel: 2`) : premier niveau
  sans `expand`, les sous-groupes de chaque établissement arrivent avec leurs lignes, aucune lecture de
  ligne par niveau. Aucune erreur de console liée (seuls le service worker et les 401 d'avant la
  connexion).
- **Fichiers** : `backend/app/core/api/read_group.py`, `backend/app/core/api/generic.py` (une ligne :
  arguments de `make_read_group_endpoint`), `backend/app/core/modules/ui_schema.py`,
  `backend/app/core/modules/ui.schema.json` (régénéré), `backend/app/core/i18n/en.po` (**une entrée
  ajoutée à la main**, après « Un même regroupement est demandé deux fois. » ; le reste des
  modifications non commitées du fichier est à l'autre session) ; `frontend/src/services/api.ts`,
  `composables/listData.ts`, `composables/useServerListData.ts`, `composables/useMemoryListData.ts`,
  `components/list/useListGrouping.ts`, `components/list/useListQuery.ts`, `components/GenericList.vue`,
  `types/ui.generated.ts` (régénéré) ; tests `backend/tests/test_generic_search.py`,
  `backend/tests/test_query_budgets.py`, `frontend/src/components/GenericList.server.test.ts`.
- **Tests et résultats** : `test_generic_search.py` (+14 : `expand` par many2one, sélection, booléen,
  date à la semaine, champ lié ; many2many ; limite et ordre par groupe, ordre par défaut = celui de la
  liste ; lignes identiques à celles de la route de liste, projetées ou non ; groupes de la page
  seulement et garde-fou ; 5 refus ; droits : lignes lisibles seulement, aucun groupe sans droit ;
  l'invariant `test_every_published_capability_works_on_the_server` exécute aussi la requête numérotée
  pour chaque champ regroupable de chaque modèle) : **93 réussis sous SQLite et sous PostgreSQL**
  (`SKOLASTIX_TEST_DB_BACKEND=postgres`). Budgets : `read_group courses (many2one, expand)` et
  `(many2many, expand)` mesurés **50 + 0**, bornes 53 + 0,5 ; `test_query_budgets.py` : 24 réussis.
  Voisins : `test_ui_json.py`, `test_ui_schema.py`, `test_api_contract.py`, `test_untranslated_texts.py`,
  `test_i18n.py` (avec la recherche : 159 réussis), `test_stored_fields.py`, `test_generic_projection.py`
  (37 réussis). `test_architecture_docs.py` : 4 réussis, 1 échec qui n'est pas de ce travail
  (`test_generated_reference_is_up_to_date` : l'assistant `wizard_specialty_group_creations` et le
  réglage `SPECIALTY_GROUP_DEFAULT_MAX_STUDENTS` de l'autre session manquent à `reference-genere.md` ;
  régénéré pour vérifier qu'aucune ligne ne venait d'ici, puis remis tel quel). Front :
  `GenericList.server.test.ts` (test des groupes ajusté : 30 lignes et « Voir plus » à 60 au lieu de 80
  et 160 ; +3 : groupes dépliés d'office par `expand` sans requête par groupe, repli et dépli sans
  requête, « Voir plus » et taille de page changée ; garde-fou ; deux niveaux). **Vitest : 1 029 réussis
  (171 fichiers) ; typecheck sans erreur.** Cliquet : mypy 203 (= référence), knip 0 ; ruff 1 112 pour
  1 106 et ESLint 1 057 pour 1 047, hausses toutes dans des fichiers de l'autre session (`I001`/`F401`
  de `course.py`, `test_placement_class_parts.py`, `test_specialty_groups.py`,
  `specialty_group_creation.py` ; `ListPreviewField.vue`), aucun fichier d'ici cité ; le cliquet
  signale aussi « 1 de moins » sur chacun : références **non** resserrées (elles figeraient les
  erreurs de l'autre session).
- **Documentation** : architecture § 5.I (point 3, paragraphe `expand`, et mesures), § 9.L (budgets),
  § 15.Z (`autoExpandMaxGroups`, règle de dépliage), § 15.AT (regroupement : taille de page, groupes
  dépliés d'office, `nodeData` ; cache ; tests), § 15.AY (ligne de `useListGrouping.ts`), § 28.R
  (exemple de clé ajoutée) ; `spec.md` FR-025, puce « Regroupement » (ligne 1282 : seul passage touché
  ici) ; ligne 16 du tableau des décisions.
- **Écarts et restes** :
  - `expand` aussi sur les sous-groupes du dernier niveau lus au dépliage (au-delà de la lettre de la
    consigne, même mécanisme ; à retirer d'une ligne dans `loadNode` si l'on n'en veut pas) ;
  - avec « Tout », un regroupement déplié d'office peut lire jusqu'à 50 × 1 000 lignes : la borne
    est celle d'une page de liste par groupe, et le garde-fou des 50 groupes s'applique ;
  - une ligne d'un many2many présente dans plusieurs groupes est sérialisée une fois, envoyée dans
    chacun ;
  - pas d'`expand` en mode `lazy=false` à plusieurs regroupements (refusé, 400) ;
  - le comptage des requêtes « avant » et « après » est fait dans le processus (sans le coût de
    l'authentification par requête) : il sous-estime l'écart réel de requêtes SQL par requête HTTP ;
  - suite complète du back non lancée (consigne).

### 36. Décision n° 17 — purge de `revoked_sessions` au démarrage du serveur — suites du bilan — fait

- **Une seule règle, une seule fonction.** `core/session_revocation.py::purge_expired(db, now=None)` :
  `DELETE` des entrées dont `logged_in_at` est antérieur à maintenant moins la durée de vie absolue
  (`auth.session_absolute_timeout_minutes`, réglage courant, via `instance_session.absolute_lifetime`) ;
  rend le nombre d'entrées supprimées, ne commite pas. C'est exactement la ligne qui terminait
  `record_revocation` (entrée 28) : la déconnexion l'appelle désormais (`purge_expired(db, now)`, même
  instant que `revoked_at`), le démarrage aussi. Une entrée dont la session vit encore n'est jamais
  supprimée : elle seule fait encore refuser un cookie recopié.
- **Au démarrage : `purge_at_startup(slugs)`**, appelée par `main.py::lifespan` juste après la boucle de
  mise à niveau, avec les seules bases que `ensure_database_ready` vient de déclarer prêtes (la boucle
  les note dans `ready`). Une base en échec de mise à niveau (ou « à mettre à niveau » sans mise à
  niveau automatique) n'est pas touchée : son motif est déjà journalisé, et sa table peut manquer. Une
  base où la purge échoue (ouverture, table absente, base verrouillée…) : `rollback`, `logger.exception`
  (« Base X : purge des sessions révoquées impossible »), base suivante ; le démarrage continue. Une
  purge non vide est journalisée en `INFO` avec son nombre d'entrées. Mode système assumé
  (`_open_base`, comme la déconnexion).
- **Site choisi : le `lifespan` du site seulement**, pas l'exécuteur à part (`executor_service.py::
  _upgrade_databases`, entrée 29) ni `ensure_database_ready`. Pourquoi : c'est le site qui lit
  (`current_db_user`) et écrit (déconnexion) cette liste ; il démarre toujours, avec ou sans exécuteur
  à part, version de bureau comprise ; l'exécuteur n'en a pas l'usage. Pas dans `ensure_database_ready`
  non plus : elle est aussi appelée au premier accès à une base (restauration, création, console), où
  la purge n'a rien à faire, et son résultat est mémorisé par processus. **Plusieurs workers** : chacun
  passe la purge à son démarrage, l'un après l'autre ou en même temps ; c'est un `DELETE` idempotent
  par une condition de date, sans verrou à prendre (la mise à niveau qui la précède est, elle, sous le
  verrou d'instance). Coût : une requête par base prête et par worker, au démarrage seulement ; la
  colonne `logged_in_at` est indexée.
- **Non concernée** : la date de la console d'instance (`run/console_session_epoch`), une seule date,
  rien à purger.
- **Tests** (`backend/tests/test_session_revocation.py`, classe `TestStartupPurge`, +4, sur de vraies
  bases SQLite d'un dossier temporaire) : démarrage réel (`with TestClient(app)`, donc tout le
  `lifespan`) dans deux bases garnies d'une entrée échue (une minute au-delà de la durée absolue), d'une
  tout juste vivante (une minute en deçà) et d'une récente → seules les deux dernières restent dans
  chaque base ; même règle que la déconnexion (base A purgée par `record_revocation`, base B, garnie à
  l'identique, par `purge_at_startup` : mêmes survivantes) ; base en échec de mise à niveau
  (`upgrade._STATUS` « failed ») → démarrage réussi, l'autre base purgée, la base en échec intouchée ;
  base sans la table → journalisée en `ERROR` et sautée, la suivante purgée. Contre-épreuve : sans
  l'appel dans le `lifespan`, les deux tests de démarrage échouent. Résultats :
  `test_session_revocation.py` **21 réussis** (17 existants + 4) ; avec `test_auth_endpoints.py` :
  **38 réussis**. Voisins du démarrage : `test_auth_endpoints.py`, `test_db_slug_context_middleware.py`,
  `test_stored_fields.py` (démarre l'application), `test_modules_upgrade.py`, `test_startup_checks.py`,
  `test_architecture_docs.py`, `test_solver.py::test_app_shutdown_stops_server_solves_with_the_configured_timeout`
  (démarre et arrête l'application) : **85 réussis, 1 échec qui n'est pas de ce travail**
  (`test_generated_reference_is_up_to_date` : 114 → 115 ressources, l'assistant de l'autre session
  manque à `reference-genere.md` ; non régénéré ici). Cliquet : mypy 203 (= référence, après un
  `cast(CursorResult, …)` pour `rowcount`), knip 0 ; ruff 1 110 pour 1 106 et ESLint 1 057 pour 1 047,
  hausses toutes dans des fichiers de l'autre session (`I001`/`F401` de `course.py`,
  `test_placement_class_parts.py`, `test_specialty_groups.py`, `specialty_group_creation.py` ;
  `ListPreviewField.vue`, `ListPreviewField.crossRow.test.ts`) ; les 7 `I001` de `main.py` existaient
  déjà. Références non resserrées. Suite complète non lancée (consigne).
- **Documentation** : architecture § 17.D (puce « Liste des sessions révoquées » : purge au démarrage,
  fonction unique, bases sautées, workers, exécuteur) ; docstring de `core/session_revocation.py`
  (point 1) ; ligne 17 du tableau des décisions.
- **Écarts et restes** : aucune tâche régulière (non retenue par la décision) : une instance qui ne
  redémarre jamais et où personne ne se déconnecte garde ses entrées jusqu'au prochain démarrage ou à
  la prochaine déconnexion — quelques lignes par déconnexion, sans effet sur la vérification (une
  colonne `EXISTS` sur la clé primaire).

### 37. Décision n° 18 — paire de sites : le contrôle écrit à la main retiré, la règle `_unique` seule — suites du bilan — fait

- **Ce qui existait.** La règle `uq_site_travel_pair` sur `(from_site_id, to_site_id)` était déjà déclarée
  dans `_unique` (entrée 26, contrainte existante reprise sous son nom), avec le message « Un temps de
  trajet existe déjà entre ces deux sites : il vaut dans les deux sens. » Le contrôle à retirer n'était
  pas un `@constrains` mais `SiteTravelTime._refuse_duplicate_pair`, une requête de recherche d'un doublon
  appelée par `create()` et `update()` avant l'écriture, avec le même texte. **Retiré** ; `create()` et
  `update()` ne font plus que ranger la paire (`_order_sites`) avant d'appeler le socle. Le doublon est
  désormais refusé par la base, au premier vidage de session : `UniqueViolationError` (code
  `UNIQUE_VIOLATION`, 400, `details.constraint` = `uq_site_travel_pair`), même message, traduit — y
  compris entre deux écritures simultanées, que l'ancien contrôle ne voyait pas. Une paire d'un seul site
  garde son propre refus dans `_order_sites` (« Un temps de trajet relie deux sites différents. »), avant
  le CHECK.
- **Vérifié avant de retirer : aucune écriture ne contourne le rangement.**
  - route générique `POST`/`PATCH` (`generic.py` : `model.create`, `item.update`), import générique
    (`importer.py` : `model.create`, `existing.update`), listes intégrées one2many
    (`_apply_owned_collection_commands` : `target_cls.create`, `child.update` — aucun modèle n'a d'ailleurs
    de one2many vers les temps de trajet) : tous passent par `SiteTravelTime.create()`/`update()`, donc
    par `_order_sites` ;
  - copie : `__copyable__ = False` (et `copy()` passe aussi par `create()`) ;
  - assistant IA : outils en lecture seule (constat de l'entrée 26, inchangé) ;
  - SQL brut : la seule écriture est celle de `init_demo.py` (`INSERT … VALUES (min, max)`), déjà rangée ;
    aucune autre écriture SQL ni `db.add(SiteTravelTime(…))` dans le code (`git grep`) ; aucune donnée de
    module ne crée de temps de trajet.
  - **CHECK en base** : `check_travel_site_order` (`from_site_id < to_site_id`) est déclaré depuis la
    création de la table (commit `b5f862c4`, 2026-05-17), donc présent dans toute base créée depuis.
    Constaté sur une copie de `timetable.db` (copie par l'API de sauvegarde de SQLite, journal WAL compris,
    dans le dossier temporaire de la session) : `CONSTRAINT uq_site_travel_pair UNIQUE (from_site_id,
    to_site_id)` et `CONSTRAINT check_travel_site_order CHECK (from_site_id < to_site_id)` dans le
    `CREATE TABLE`, une seule ligne (1, 2) ; de même dans les 4 sauvegardes de `logs/db_backups/`
    (`timetable` et `college-a`, avant les réparations des lots 4 et 5). Même une écriture qui
    contournerait `_order_sites` ne pourrait donc pas poser la paire à l'envers (test ci-dessous).
- **Aucune migration, aucune montée de version** : la contrainte et le CHECK existent déjà partout ; le
  serveur de développement n'a rien migré pour ce point. (Le manifeste de `timetable_base` est à 1.14.0
  dans l'arbre de travail : modification de l'autre session, pas de celle-ci.)
- **Tests** (`backend/app/modules/timetable_base/tests/test_sites.py`, +8) : doublon refusé avec le message
  et `details` de la règle, paramétré sur l'ordre des deux saisies (A→B puis B→A, B→A puis A→B, A→B deux
  fois), une seule ligne restante ; modification d'une ligne vers un couple existant saisi dans l'autre
  ordre refusée, la ligne intacte, une autre modification de la ligne toujours permise ; plus de méthode
  `_refuse_duplicate_pair` ni de `SELECT … WHERE site_travel_times.from_site_id …` avant l'écriture ; la
  base refuse une paire non rangée insérée en SQL brut (`IntegrityError`, CHECK) ; import générique
  (sites désignés par leur nom) : le doublon d'une ligne existante dans l'autre ordre et le doublon
  interne au fichier reçoivent le message de la règle, lignes 2 et 4 ; route générique : `POST` dans
  l'autre ordre → 400 `UNIQUE_VIOLATION`, message français, anglais avec `Accept-Language: en`, paire
  d'un seul site → 400 avec son message. Le test existant « paire identique refusée » est gardé.
  Résultats : `test_sites.py` **23 réussis** ; `test_unique_constraints.py`, `test_validation_errors.py`,
  `test_display_names.py` : **68 réussis** ; `test_sites_collection.py`, `test_sites_engines.py`,
  `test_half_board_collection.py` : **79 réussis** ; `test_i18n.py`, `test_architecture_docs.py`,
  `test_copy.py` : **44 réussis** ; `test_untranslated_texts.py`, `test_data_exchange_import.py` : **40
  réussis, 1 ignoré** ; tout `timetable_base/tests` : **348 réussis**. Cliquet : mypy 203 (= référence),
  knip 0 ; ruff 1 110 pour 1 106 et ESLint 1 057 pour 1 047, hausses toutes dans des fichiers de l'autre
  session (les mêmes qu'à l'entrée 36) ; références non resserrées. Suite complète non lancée (consigne).
- **Documentation** : architecture § 5.K (puce « Limites » : une unicité dans les deux sens se ramène à
  une règle quand la paire est rangée et que la base refuse une paire non rangée ; retrait du contrôle) ;
  docstring de `core/models/unique.py` (même point) ; commentaire de `SiteTravelTime._unique` ; docstring
  de `test_the_hand_written_checks_are_gone` (`test_unique_constraints.py`) ; ligne 18 du tableau des
  décisions. `spec.md` inchangé : le message visible ne change pas (§ 8b décrivait déjà la contrainte et
  l'unicité). Catalogue : `timetable_base/i18n/en.po`, seule la référence de l'entrée du message
  (`site.py:65` et `site.py:91` → `site.py:67`) ; texte et traduction inchangés.
- **Écarts et restes** : aucun. Le refus arrive désormais à l'écriture et non avant : la session est
  annulée (`_rollback_unless_nested`, comme pour toute règle `_unique`), sans différence pour la route
  générique ni l'import (savepoint par ligne).

### 38. Décision n° 19 — données périmées dès leur lecture (`staleTime` 0), métadonnées gardées pour la session — suites du bilan — fait

- **Ce qui change** (comme Odoo, qui relit les données à chaque ouverture d'une vue) :
  - **Défaut du client TanStack à 0** : réglages sortis de `main.ts` dans `services/queryClientConfig.ts`
    (`QUERY_CLIENT_CONFIG`, lu par `main.ts` et par les tests) ; `LIST_STALE_TIME`
    (`composables/useServerListData.ts`, pages, groupes, racines de l'arbre, parents, nombre de lignes)
    et `COUNT_STALE_TIME` (`services/tileData.ts`, comptages et lectures de repli) passent de 30 s à 0.
    Les autres requêtes de données suivent le défaut (60 s → 0) : `useGenericCache` (établissements,
    périodes, élèves de la fiche d'un cours, réglages, services de demi-pension), `useTimetableLists`,
    `durationStep`, `genericListQuery` (ressource virtuelle), lignes d'un groupe déplié (`loadNode`),
    tableau croisé, grille.
  - **Métadonnées : `staleTime: Infinity` explicite**, déjà porté par chaque requête : schéma
    (`services/uiSchema.ts`) et actions (`services/genericActions.ts`, `gcTime` infini aussi). Aucune autre
    métadonnée ne passe par TanStack (`git grep queryKey`) : menus, écrans, traductions, droits
    (`/api/ui/access`) et `whoami` ont leurs propres caches, inchangés.
  - **La version en mémoire s'affiche d'abord** : liste (la clé en cache est rendue aussitôt,
    `placeholderData` ne sert qu'au changement de vue) ; sous-groupes et lignes d'un groupe déplié
    (`loadNode` affiche l'entrée du cache pendant sa lecture) ; tableau de bord (`showCached` de chaque
    unité, tuiles différées comprises, avant toute lecture ; « Chargement en cours… » seulement si rien
    n'est en cache — l'actualisation à la main garde donc les chiffres, l'icône tourne ; état `pending`
    retiré) ; tableau croisé (`fromCache` puis `fromServer`, sans voile de chargement s'il y a un cache).
  - **Grisé** : `fetching` de la source serveur ne vaut plus que pendant l'affichage des lignes d'une
    AUTRE vue (`isFetching && isPlaceholderData`) ; la relecture d'une vue en cache, désormais à chaque
    ouverture, ne grise plus le tableau (ni la relecture qui suit une écriture).
  - **Assistant IA** : `readAll` (`modules/llm_base/context.ts`) garde explicitement 60 s
    (`ASSISTANT_READ_STALE_TIME`), sans quoi chaque outil et chaque `displayName` d'un même tour
    retéléchargerait la ressource entière (les cours : plusieurs Mo). Exception choisie ici, à valider.
- **Points vérifiés** :
  1. **Préchargement de la page suivante** : gardé. Avec 0 partout, la page préchargée serait relue au
     moment même où elle s'affiche (deux lectures par page). Choix : `staleTime` fonction de la requête,
     `PREFETCHED_PAGE_STALE_TIME` = 10 s pour une page marquée préchargée (`prefetchedAt`, liée à
     l'instant de SA lecture : relue, affichée ou invalidée, elle redevient à 0). Mesuré : « Page
     suivante » aussitôt après l'ouverture des enseignants → 2 requêtes avant comme après (page 3
     préchargée et noms des matières de la page 2, page 2 non relue) ; 11 s plus tard → la page
     s'affiche depuis le cache et se relit. Le partage structurel de TanStack garde la même donnée quand
     la relecture n'a rien changé : une liste revisitée ne relance pas le préchargement. Retirer le
     préchargement aurait fait attendre le serveur à chaque « Page suivante ».
  2. **Pas de double requête au montage** : TanStack partage les requêtes identiques en vol (un
     observateur par clé, plusieurs consommateurs : une lecture ; test `GenericList.freshness.test.ts`,
     une requête pour la page au remontage). **Reste, antérieur** : au chargement de la page, la première
     page de la liste affichée est parfois lue deux fois (avant : 1 fois sur 5 essais ; après : 4 sur 6).
     Pile d'appel relevée dans le navigateur (avant et après) : la seconde lecture vient de
     `App.vue::reloadAllData` au démarrage → `refreshActiveGenericPanel` → `invalidateQueries` (relance
     de la requête si la première est déjà revenue, partage si elle est en vol) — indépendant du
     `staleTime`. Non corrigé (démarrage de l'application, hors décision) ; documenté (§ 15.AT).
  3. **Retour sur l'onglet** : `refetchOnWindowFocus` reste `false`, voulu : Odoo ne relit pas au
     retour sur l'onglet, et avec 0 chaque changement de fenêtre relirait toutes les listes, tous les
     comptages du menu guidé et les caches affichés. `refetchOnReconnect` (défaut de TanStack) relit
     désormais toutes les requêtes affichées au retour du réseau.
  4. **Grille horaire** : rien ne casse. `loadData` invalidait déjà ses 8 ressources avant de les relire
     (commentaire mis à jour : l'invalidation reste, pour ne pas dépendre du réglage et marquer
     périmées les entrées observées ailleurs) ; le jeton d'écriture périmé recharge par invalidation
     (`reloadAllData`), indépendamment du `staleTime`. Les listes de la grille (`useTimetableLists`,
     `useGenericCache` des réglages et des services de demi-pension) se relisent à chaque ouverture.
     Vérifié dans le navigateur : visualiseur ouvert, quitté, rouvert, sans erreur en console.
  5. **Mesures** (copie de `timetable.db` par l'API de sauvegarde de SQLite dans le dossier temporaire
     de la session, administrateur de test ajouté à la copie, uvicorn seul sur la copie au port 8798,
     arrêté ensuite ; bundles construits à part — avant : l'arbre de travail sans ce changement, après :
     avec — ; Chromium du système sans tête, navigation dans l'application par `pushState`/`popstate`
     dans un seul onglet ; requêtes d'API par étape) :

     | Étape | Avant | Après |
     |---|---|---|
     | Élèves, ouverture (chargement de la page) | 36 | 36 |
     | Enseignants, première ouverture | 6 | 6 |
     | Enseignants, « Page suivante » aussitôt | 2 | 2 (page 2 non relue) |
     | Élèves, retour | 1 | 2 (+ la page) |
     | Élèves, « Page suivante » (page préchargée bien avant) | 1 | 2 (+ la page, affichée depuis le cache) |
     | Élèves, « Page suivante » 11 s plus tard | 1 | 2 |
     | Cours (vue arbre), première ouverture | 11 | 11 |
     | Enseignants, retour | 1 | 2 |
     | Cours, retour | 1 | 4 (+ racines, nombre de lignes, parents) |
     | Tableau de bord, première ouverture | 24 (+ 4 différées) | 24 (+ 4 différées) |
     | Tableau de bord, retour | 4 | 27 (tous les comptages, dont les tuiles différées) |
     | Visualiseur, ouverture, autre écran, retour (cumulés) | 31 | 28 |

     Lignes affichées 150 ms après chaque retour sur une liste, avant comme après. Tableau de bord
     revisité : à 100 ms, 300 ms et 1 s, aucune tuile « en chargement » et le texte de la première
     ouverture (« Calculé le » mis à part, affiché à la fin de la relecture). Aucune erreur en console.
     Pendant les mesures, l'autre session a laissé un instant un `ui.json` de `base_school` refusé par le
     schéma (`editable`) : une passe a échoué, refaite après sa correction.
- **Tests** (vitest) : `components/GenericList.freshness.test.ts` (nouveau, 5 : réglage de l'application ;
  liste revisitée affichée depuis le cache sans grisé, relue en une requête, puis mise à jour ; autre
  vue grisée jusqu'à sa réponse ; page préchargée non relue dans son délai, relue passé ; sous-groupes
  dépliés d'office revisités, affichés depuis le cache pendant leur relecture) ;
  `GenericDashboard.test.ts` (+1, revisité : chiffre du cache affiché, ressource relue, chiffre mis à
  jour) ; `GenericPivot.readGroup.test.ts` (+1, revisité : rendu sans voile depuis le cache, relu,
  mis à jour) ; `services/uiSchema.test.ts` et `services/genericActions.test.ts` (+1 chacun : métadonnée
  non relue avec les réglages de l'application). Chaque nouveau test vérifié en échec sur la mutation
  correspondante (30 s rétabli, délai de préchargement retiré, grisé d'avant, cache non affiché,
  `Infinity` remplacé par 0). **Vitest complet : 172 fichiers, 1 038 réussis** ; **typecheck** : sans
  erreur ; `test_architecture_docs.py` : 5 réussis. Cliquet : mypy 203 (= référence), knip 0 ; ESLint
  1 058 pour 1 047 et ruff 1 121 pour 1 106, hausses toutes dans des fichiers de l'autre session
  (`ListPreviewField.vue`, `ListPreviewField.crossRow.test.ts`, `GridContainer.vue` ; fichiers Python de
  `base_school`, `timetable_base`, `timetable_preparation`) ; références non resserrées (le total
  dépasse la référence à cause de ces hausses). Pas de test du back lancé : aucun code du back modifié.
- **Documentation** : architecture § 15.B (stratégie de cache) ; § 15.AT, paragraphe « 3. Cache »
  (fraîcheur, préchargement, grisé), point 8 (menu guidé) et nouveau paragraphe « Fraîcheur des
  données » (règles, exceptions, retour sur l'onglet, grille, mesures, double lecture au démarrage,
  tests) ; ligne 19 du tableau des décisions ; en-têtes de `queryClientConfig.ts`,
  `useServerListData.ts`, `tileData.ts`, commentaires de `timetable.ts` et `llm_base/context.ts`.
  `spec.md` inchangé (comportement technique, aucun texte visible nouveau).
- **Écarts et restes** : (1) l'assistant IA garde 60 s (exception à valider) ; (2) la double lecture de
  la première page au démarrage, antérieure, n'est pas corrigée (piste : ne pas invalider la liste
  affichée dans le `reloadAllData` du démarrage, qui la charge de toute façon) ; (3) coût serveur : un
  retour au tableau de bord relit tous les comptages, tuiles différées comprises (calculées par le
  moteur), et la fiche d'un cours relit la liste des élèves à chaque ouverture (`CoursePopin`,
  `useGenericCache('students')`, ressource entière).

### 39. Décision n° 20 — méthode de recherche des champs calculés non stockés (`@exposed(search=…)`, le `search=` d'Odoo), lien « Ouvrir » des projets d'accompagnement sans accompagnant — suites du bilan — fait

- **Le mécanisme** (`core/models/computed_search.py`, nouveau ; architecture § 5.I, **point 6**).
  `@exposed(search="_search_x", search_operators=(…))` sur une propriété : méthode de **classe**
  `(cls, db, operator, value)` qui rend les **identifiants** des enregistrements qui vérifient le terme
  (itérable d'entiers ; vide : aucun) ou un **domaine** (liste de termes non vide, compilée à son tour :
  champs non publiés admis, relations traversées limitées aux lignes lisibles). Le compilateur
  (`access_control._field_clause`) appelle la garde de la recherche (`ListDomainGuard.computed_clause`,
  qui porte la session) et remplace le terme par `id in (…)` (`false()` si aucun) : liste (`?domain=`),
  `read_group`, comptage d'une tuile. Corps courant fourni : `search_by_values(cls, db, champ, op,
  valeur)` — tous les enregistrements lisibles (une requête, filtre de lecture), la valeur par la
  méthode `batch=` du champ (à défaut la propriété, une à une ; une règle qui refuse pendant le lot fait
  retomber sur la propriété, valeur vide pour la ligne concernée, comme une page de liste), puis
  `values_matching`. Refusés à la déclaration : `search` avec `store=True`, sur une `hybrid_property`,
  `search_operators` sans `search` ; au démarrage (le schéma la lit) : méthode introuvable, opérateur
  déclaré inconnu. **Aucun calcul écrit en SQL.**
- **Sémantique** (`values_matching`, alignée sur `_scalar_clause` et `utils/domain.ts`) : `= false` =
  valeur vide (et `False` d'un booléen), `!= false` = renseignée (0 est renseigné) ; `!=` et `not in`
  **retiennent les valeurs vides** (n° 4 du tableau) ; les autres comparaisons les écartent (comme
  `NULL`) ; `!` d'un terme remplacé = `NOT (id IN …)`, valeurs vides comprises, comme Odoo.
  **Opérateurs** : déclarés, à défaut `=`, `!=`, `>`, `<`, `>=`, `<=`, `in`, `not in` (`like`/`ilike`
  possibles sur déclaration) ; tout autre → 400 « L'opérateur « ilike » ne s'applique pas au champ …
  (opérateurs acceptés : …) », **avant** le calcul ; `in`/`not in` sans liste → 400 ; valeur
  incomparable (`> "abc"`) → 400.
- **Capacités** : `_publish_capabilities(…, search_method=True)` → `filterable` vrai, `sortable` et
  `groupable` faux, pas d'`aggregator`. `order=` et `groupby=` le refusent (400) ; il reste filtrable
  dans le `domain` d'un `read_group`. Le front n'a rien à changer : `tileData.ts::serverCanCount` lit
  `filterable` (seul son commentaire est mis à jour), le filtre personnalisé le propose, le tri et le
  regroupement non.
- **Droits — choix : la méthode lit avec les droits de l'utilisateur**, dans sa session (règles de
  lecture de l'ORM, § 18.M). Raison : la valeur comparée est alors **celle que la colonne lui affiche**
  (la propriété est calculée dans la même session) ; en mode système, un compte restreint verrait un
  projet retenu par `> 0` afficher 0. Le terme est en plus combiné, comme tout le domaine, au filtre de
  lecture de la requête : aucun identifiant illisible ne sort, ni par la négation. Vérifié par un test
  (compte qui lit 2 projets sur 4 et 1 cours sur 2) et par contre-épreuve : la méthode passée en mode
  système (`sudo`) fait échouer ce test.
- **Où il ne s'applique pas** : domaines compilés sans session — droits (`ir.model.access`), `domain`
  d'un many2one dans `name_search` — qui le refusent comme avant (« calculé : il ne se filtre pas côté
  serveur »).
- **Premier usage : `student_accompaniment_projects.unaccompanied_course_count`** (module
  `timetable_base`, extension `StudentAccompanimentProjectTimetable`) :
  `_search_unaccompanied_course_count` = `search_by_values(…)`. Pour que la recherche calcule **en lot**,
  les quatre champs du suivi des heures (`course_minutes`, `accompanied_minutes`,
  `unaccompanied_course_count`, `below_notification`) passent par une méthode par lot,
  `_compute_accompaniment_hours` (`@exposed(batch=…)`, `batch_value` pour un projet seul), sur
  `accompaniment.py::accompaniment_hours_batch` (accompagnants et élèves de tous les projets en une
  requête chacun, personnels des cours en une) et `student_timetable.py::effective_timetables`
  (nouveau : aménagements de tous les élèves en une requête, cours de leur structure en une avec leurs
  classes, parties de classe, périodes et créneau chargés en lot, partage par `follows_structurally`).
  `effective_timetable` et `structural_courses` en sont le cas d'un élève : **une seule implémentation**
  (`_hours()` retiré). Comparé à l'ancienne fonction sur une copie de la démo : morceaux **identiques**
  pour 30 élèves (693 morceaux) ; 52 → 11 requêtes pour un élève, 1 483 → 247 pour 30 élèves un par un
  (l'impression et la grille en profitent).
- **Vérifié par l'API sur une copie de `timetable.db`** (API de sauvegarde de SQLite, dossier temporaire
  de la session, administrateur de test ajouté à la copie, `TestClient` sur la copie ; 3 projets, dont
  un avec un accompagnant actif et 23 cours sans accompagnant) :

  | Requête | Avant | Après |
  |---|---|---|
  | Lien « Ouvrir » (`> 0`, page de 80) | **400** « ne se filtre pas côté serveur » | **200**, le projet 2 (23), 54 requêtes, 28 ms |
  | Tuile (`?domain=…&fields=id&limit=1`) | **400** (comptée dans le navigateur) | **200**, `total` 1, 35 requêtes, 19 ms |
  | `= 0` / `!` de `> 0` / `!= false` | 400 | les projets 1 et 3 / les mêmes / les 3 |
  | `ilike`, `order=`, `groupby=` | 400 | 400 (opérateur non accepté ; tri ; regroupement) |
  | Liste des projets, toutes colonnes | 322 requêtes | 40 requêtes |
  | Capacités publiées | rien | `filterable` seul |

  Recherche seule (`_search_unaccompanied_course_count(db, ">", 0)`) : 58 requêtes avant le calcul en
  lot de l'emploi du temps (périodes et créneau de chaque cours lus un à un), 16 après. Valeurs de la
  propriété : 0, 23, 0 — les mêmes que la liste filtrée.
- **Tests.** Nouveau `backend/tests/test_computed_search.py` (39) : comparaison en Python (13 cas
  d'opérateurs dont valeurs vides et `!= false`, booléens et texte, valeur incomparable), déclarations
  refusées (stocké, `hybrid_property`, opérateurs sans méthode, méthode introuvable, opérateur
  inconnu) ; par l'API sur 4 projets (1, 2, 0 et 0 cours sans accompagnant, dont un lien d'accompagnant
  clos : la valeur dépend du jour) — capacités du schéma servi à l'interface, 11 domaines (comparaisons,
  `in`, `not in`, `!`, `|` avec un autre terme, `!= false`, `= false`) avec `total` et valeurs affichées,
  tuile et lien « Ouvrir », 5 refus (400), `read_group` (refusé en regroupement, filtrable dans son
  domaine), méthode qui rend un domaine (et sa négation), **droits**, **lot** (même nombre de requêtes
  avec 0 et 6 projets de plus). `test_generic_search.py` : capacités du champ (filtrable seulement, les
  heures accompagnées sans capacité) ; **l'invariant `test_every_published_capability_works_on_the_server`
  filtre désormais par la garde de la liste**, comme le serveur, et vérifie qu'il a couvert le champ à
  méthode de recherche (`!= false`). `test_query_budgets.py` : nouveau budget « liste
  student_accompaniment_projects (méthode de recherche) », un projet par unité : **29 + 0** (borne 32) ;
  aucun autre budget changé (mesures identiques). Résultats (pytest ciblé, un lot à la fois) :
  `test_computed_search` **39 réussis** ; recherche, parité des domaines, préchargement des listes,
  confirmations, champs stockés, projection, élève sans classe, règles de lecture de l'ORM, sessions du
  mode système, capacités, i18n, textes non traduits **264 réussis** ; `test_computed_search` et
  `test_generic_search` **sous PostgreSQL : 132 réussis** ; `timetable_base` (module entier) **351
  réussis** ; `test_reports_timetable`, aménagements, élève sans classe **107** ; budgets **25 réussis** ;
  `test_generic`, `test_api`, contrat de l'API, renvois de l'architecture, i18n **293 réussis**. Contrat
  typé inchangé (les capacités n'y figurent pas : `test_api_contract.py` réussi sans régénération).
  Front (commentaire de `tileData.ts` seulement) : **vitest 176 fichiers, 1 056 réussis ; typecheck sans
  erreur**. Catalogue anglais du socle : 3 messages traduits à la main (`core/i18n/en.po` : opérateur non
  accepté, liste attendue, valeur invalide ; le catalogue avait déjà été réextrait par ailleurs, avec
  ces entrées vides ou approximatives). Cliquet : mypy 203 (= référence), knip 0 ; ruff 1 091 pour 1 087
  et ESLint 1 048 pour 1 046 — hausses toutes dans des fichiers de l'autre session
  (`base_school/models/student.py`, `base_school/wizards/optional_link_removal.py` et son test,
  `timetable_preparation/wizards/specialty_group_generation.py`, `useListFilters.test.ts`) ; références
  non resserrées (total au-dessus de la référence).
- **Documentation** : architecture **§ 5.I** (point 1 : la garde ; point 4 : l'exception ; inventaire ;
  « Non stockable » ; « Ce que voit l'utilisateur » ; **point 6, nouveau** : mécanisme, sémantique,
  opérateurs, capacités, droits, portée, coût, champs concernés, mesures), § 5.H (champs par lot), § 9.L
  (budget), § 28.Q (la tuile se compte au serveur), § 33.G (calcul en lot, recherche) ; `spec.md`
  (« 2. Points à traiter » : plus d'exception ; « Point à traiter » des accompagnants : compté par le
  serveur) ; ligne 20 du tableau des décisions ; docstrings d'`exposed`, `_publish_capabilities`,
  `DomainGuard`, `search.py`.
- **Écarts et restes** : (1) un seul champ déclare une méthode de recherche ; les heures de cours et
  accompagnées et `below_notification` n'en ont pas (aucun écran ne les filtre) — une ligne chacune le
  jour où on en a besoin ; (2) coût : chaque filtre qui cite le champ recalcule tous les projets
  lisibles (pas de cache, la valeur dépend du jour) — quelques requêtes, sans pente ; (3) les domaines
  des droits et le `domain` d'un many2one (`name_search`) ne l'acceptent pas (pas de session dans leur
  compilateur) ; (4) vérifié par l'API et le schéma, pas dans un navigateur (le comptage de la tuile
  suit la capacité `filterable`, testée côté front par les tests existants de `tileData`) ; (5) suite
  complète du back non lancée (consigne).

### 40. Une seule lecture de la liste affichée au chargement de la page (reste de l'entrée 38, point 2) — suites du bilan — fait

- **Le défaut, deux causes.** Au chargement de la page, la première page de la liste affichée était
  parfois lue deux fois (entrée 38 : 4 fois sur 6), et celle des enseignants jusqu'à trois fois :
  1. `App.vue::reloadAllData`, appelé au démarrage **et** après un jeton périmé, invalidait le panneau
     générique affiché (`refreshActiveGenericPanel` → `invalidateQueries(['genericList', ressource])`).
     Au démarrage, c'est inutile : l'écran charge lui-même ses données — la liste par ses requêtes
     (`GenericList`, ou `useListFormScreen` en mode mémoire), activées dès que la feuille est classée ;
     la liste de détail par le `watch` sur le schéma, la feuille et les lignes du maître. L'invalidation
     relançait la page déjà revenue (partagée si encore en vol, `cancelRefetch` sans donnée) ;
  2. trouvée en mesurant : la grille (`timetable.ts::loadData`, branchement `reloadData`) invalide ses
     huit ressources avant de les lire, et la clé sans filtre d'une ressource
     (`['genericList', 'teachers']`) est un **préfixe** de toutes ses listes. Enseignants, salles,
     classes, personnels, sites et besoins de salle affichés étaient relus une fois de plus.
- **Pourquoi `reloadAllData` au démarrage, et ce qu'il doit charger** : les données des modules — la
  grille, dont dépendent le score et le suivi d'un calcul en cours (d'où son appel après l'activation
  des modules) ; c'est aussi ce qui évite de les relire au premier affichage du visualiseur. Le schéma
  n'en dépend pas (lu juste avant par `loadUiSchema`, gardé pour la session). Le panneau générique,
  rien.
- **Correctif** : démarrage et rechargement séparés, `composables/appDataLoading.ts` (nouveau,
  `createAppDataLoading`) :
  - `loadAtStartup()` : `reloadModuleData({ initial: true })` seulement. `ModuleReloadOptions`
    (`modules/registry.ts`, nouveau) : `initial` = premier chargement, rien n'a changé sous nos pieds ;
    le branchement `reloadData(options)` le reçoit ; la grille (`loadData(only, options)`) lit alors
    ses ressources **sans invalider** (sans donnée en cache, `fetchQuery` lit le serveur de toute façon ;
    avec, le `staleTime` 0 le relit aussi) ;
  - `reloadAll()` : inchangé — données des modules avec invalidation, puis `refreshActiveGenericPanel`.
    Appelé par `write-token:stale` (dont la fin d'un calcul lancé ailleurs). Les autres rechargements
    gardent l'invalidation de la grille : fin d'un calcul suivi dans l'onglet (`host.reloadData`),
    retour sur une page de module, suppression avec impact, ressource modifiée (`resourceMutated`).
  - Changement de base : la page est rechargée (nouveau démarrage) — rien de particulier.
- **Mesures** (copie de `timetable.db` par l'API de sauvegarde de SQLite dans le dossier temporaire de la
  session, administrateur de test ajouté à la copie, uvicorn seul sur la copie au port 8811, arrêté
  ensuite ; bundles construits à part, avant et après ; Chromium du système sans tête ; 8 chargements
  de page par écran dans un nouvel onglet ; lectures de la première page de la liste affichée) :

  | Écran | Avant | Après |
  |---|---|---|
  | Élèves | 1, 2, 2, 1, 2, 2, 1, 1 | 1 à chaque chargement |
  | Enseignants | 1, 3, 3, 1, 1, 1, 1, 1 | 1 à chaque chargement |
  | Requêtes d'API par chargement | 36 à 38 | 36 |

  31 lignes dans le corps du tableau à chaque chargement, avant comme après ; aucune erreur en console. Jeton périmé simulé
  (`write-token:stale` sur la page des enseignants, après) : la liste affichée est relue, ainsi que
  les 8 ressources de la grille et le sélecteur d'élèves.
- **Tests** (vitest) : `composables/appDataLoading.test.ts` (nouveau, 3 : contrôleur des écrans et
  `GenericList` réels, branchés comme dans `App.vue` — au démarrage une seule lecture de la première
  page, déjà revenue ou encore en vol, et données des modules lues en `initial` ; après un jeton
  périmé, la liste relue et les données des modules rechargées) ; `timetable.targeted.test.ts` (+1 :
  vrai `QueryClient`, liste des enseignants observée — premier chargement de la grille sans la
  relire, rechargement qui la relit). Vérifiés en échec sur la mutation (le démarrage qui rappelle
  `refreshActiveGenericPanel` : 2 échecs ; la grille qui invalide au premier chargement : 1 échec) — le
  cas « en vol » ne discrimine pas l'ancien code (TanStack partageait déjà la lecture sans donnée),
  gardé comme garde-fou. **Vitest complet : 182 fichiers, 1 082 réussis** ; **typecheck** sans
  erreur ; `test_architecture_docs.py` : 5 réussis. Cliquet : ruff 1 078, mypy 203, ESLint 1 005, knip
  0 — tous égaux à la référence. Pas de test du back : aucun code du back modifié.
- **Documentation** : architecture § 15.AT, paragraphe « Fraîcheur des données » (le « Reste constaté »
  devient « Une seule lecture de la liste affichée au chargement de la page » : causes, démarrage et
  rechargement, mesures ; tests) ; § 15 du jeton d'écriture (`reloadAllData()` → `reloadAll`, plus au
  démarrage) ; ligne 19 du tableau des décisions ; en-tête de `appDataLoading.ts`, commentaires
  d'`App.vue`, de `registry.ts` et de `timetable.ts::loadData`.
- **Écarts et restes** : (1) le rechargement après un jeton périmé lit la première page de la liste
  affichée **deux fois** (invalidation du panneau, puis celle de la grille par préfixe ; mesuré sur les
  enseignants) — comme avant, hors du périmètre (le rechargement garde son invalidation, voulue) ;
  piste : une invalidation par la grille limitée à sa propre clé (`exact`) et les listes marquées
  périmées sans relecture (`refetchType: 'none'`), le panneau affiché étant relu par `reloadAll` —
  **décidé le 2026-12-31 : limite connue, gardée** (la piste laisserait périmées les autres listes
  visibles de ces ressources ; § 15.AT « Fraîcheur des données ») ;
  (2) le même préfixe fait relire la liste affichée d'une ressource de la grille quand une fin de
  calcul suivie dans l'onglet recharge la grille (voulu : les données ont changé).

### 41. Erreurs du serveur dans la cellule d'une liste éditable en ligne (reste de l'entrée 34) — suites du bilan — fait

- **Le reste de l'entrée 34.** Les deux raisons qui l'avaient laissé de côté : la ligne refusée reprenait
  son ancienne valeur, et aucun chemin ne descendait l'erreur jusqu'à la cellule. Réponse aux deux : la
  saisie refusée reste dans le **brouillon** de la liste (`useInlineEdit.ts`, `pendingUpdates`, déjà ce
  qu'affiche une cellule par `rowSource`), et le chemin est l'évènement lui-même : `update-item` porte
  un second argument, `feedback` (`listTypes.ts::InlineSaveFeedback`), dont le parent appelle
  `rejected(erreur)` en cas d'échec — vrai : la liste a montré le refus, le parent n'affiche rien ; faux :
  `showError`, comme avant. Le parent rétablit sa ligne comme avant (ses données restent celles du
  serveur). Branché dans `useListFormScreen.ts::onUpdateGenericInline` (listes d'un écran, maître et
  détail) et `GenericListModal.vue::onUpdateItem` (fenêtre de liste, dont celle d'une relation possédée
  ouverte depuis une cellule en `liveSync` ; une nouvelle ligne refusée n'y est plus retirée quand la
  liste a pris le refus). `ListPreviewField` et `OwnedRelationField` en brouillon (listes intégrées à une
  fiche) n'enregistrent rien ligne par ligne : leurs lignes partent avec la fiche, dont le refus est placé
  par la fiche (entrée 34, message sous la liste) — pas ce chemin, inchangées.
- **Quand la liste prend le refus** : `VALIDATION_ERROR` non `handled` avec `details.fields`, dont au
  moins un champ est une colonne **affichée et modifiable pour la ligne** (option `isCellEditable` passée
  par `GenericList.vue` : pas `id`, ni colonne masquée, ni lecture seule), liste encore montée et sur la
  même ressource (compteur de génération). Une nouvelle saisie des mêmes champs pendant la requête
  l'emporte (seuls les champs qui portent encore la valeur refusée passent en erreur ; aucun : faux).
- **Rendu** (`GenericListRow.vue`, `list/ListCellErrorTip.vue` nouveau) : classe `cell-invalid`, bord
  rouge par `box-shadow` intérieur `--color-danger` (jeton des champs en erreur de la fiche ; mesuré
  `rgb(185, 28, 28)`), le widget reçoit `invalid` et `describedBy` (contrat de `fieldWidget.ts` déjà
  servi par la fiche) → `aria-invalid`, `aria-describedby` ; message dans une infobulle `role="tooltip"`
  ouverte au survol et au focus de la cellule, fermée par Échap, téléportée dans `<body>` et placée par
  Floating UI (`useFloatingDropdown`, réutilisé). `BaseTooltip` (le « ? » d'aide) n'a pas été réutilisé :
  c'est un bouton d'aide, pas un message attaché au champ. Focus : le premier champ en erreur, sauf si
  l'utilisateur saisit déjà dans un champ hors de la liste (`isEditableTarget` de `useListKeyboard.ts`).
- **Notification** : même phrase que la fiche, sortie de `useFormState.ts` dans
  `services/apiError.ts::fieldRefusalSummary` (partagée, même msgid) — « Enregistrement refusé : un champ
  est à corriger. » suivie des messages des champs cités qui ne sont pas des colonnes modifiables.
- **Correction, Échap.** L'erreur d'une cellule disparaît dès que sa valeur diffère de la valeur refusée
  (comme la fiche) ; la dernière disparue, la ligne est **renvoyée aussitôt** (choix : la valeur
  d'une cellule est validée à Entrée, à la sortie du champ ou au choix ; attendre la sortie de la ligne
  laisserait l'utilisateur, curseur dans la cellule, sans savoir si c'est enregistré). Échap dans une
  cellule en erreur : valeur d'avant la **première** modification de la ligne (`baselines`, mémorisée à la
  création du brouillon — la ligne du parent porte la valeur refusée pendant l'envoi, affichage optimiste),
  erreur effacée, rien renvoyé ; le brouillon disparaît s'il ne modifie plus rien. Échap consommé par une
  liste déroulante (`preventDefault`) est ignoré ; consommé par la cellule, il ne ferme pas une fenêtre.
- **Ligne non enregistrée, départ de la liste (décision prise ici).** Tant qu'une erreur reste, aucun
  filet de sécurité ne renvoie le brouillon (sortie de la ligne, clic hors de la liste, dépli de l'arbre) :
  la même saisie serait refusée, et chaque renvoi ramènerait le curseur. Quand la liste disparaît —
  démontage (autre écran, fenêtre fermée) ou même instance passée à une autre ressource (`watch` sur
  `title` : sans lui, le brouillon serait parti plus tard vers la **mauvaise** ressource, le contrôleur
  ayant changé de modèle) —, la saisie refusée encore en erreur est **abandonnée** et la notification le
  dit (« Modification abandonnée : le serveur l'avait refusée. » + messages, entrée ajoutée à la main à
  `frontend/src/i18n/en.po`). Cohérent avec `flushAllPendingUpdates` : le démontage reste le dernier
  moment où un brouillon existe, les autres brouillons partent comme avant ; seul un renvoi certain
  d'échouer est évité. Fermer ou recharger l'onglet perd les brouillons, refusés ou non, comme avant.
- **Fichiers** : `frontend/src/components/list/useInlineEdit.ts`, `list/listTypes.ts`
  (`InlineSaveFeedback`, signature de `update-item`), `list/ListCellErrorTip.vue` (nouveau),
  `GenericListRow.vue`, `GenericList.vue`, `genericListRowContext.ts` (`cellError`, `cancelCellEdit`),
  `GenericListModal.vue`, `composables/useListFormScreen.ts`, `services/apiError.ts`
  (`fieldRefusalSummary`), `components/form/useFormState.ts` (l'utilise ; `$ngettext` retiré de ses
  imports), `frontend/src/i18n/en.po` (une entrée, et la référence de la phrase déplacée) ; tests
  `GenericList.inlineServerErrors.test.ts` et `GenericListModal.inlineErrors.test.ts` (nouveaux),
  `useListFormScreen.test.ts` (+1), `GenericList.relation.test.ts` (assertion du premier argument de
  `update-item`, l'évènement en porte désormais deux).
- **Tests et résultats** : `GenericList.inlineServerErrors.test.ts` (7 : cellule en erreur — valeur
  gardée, `cell-invalid`, `aria-invalid`, infobulle `role="tooltip"` reliée et ouverte, focus,
  notification courte, ligne bloquée à la sortie et au clic hors de la liste ; correction renvoyée
  aussitôt puis cellule normale ; Échap ; champ cité hors des colonnes dans la notification ; aucun champ
  affiché et `UNIQUE_VIOLATION` → faux, rien gardé ; abandon au démontage ; abandon au changement de
  ressource), `GenericListModal.inlineErrors.test.ts` (2), `useListFormScreen.test.ts` (+1 : le
  contrôleur passe le refus à la liste, sinon le notifie). **Vitest complet : 184 fichiers, 1 093
  réussis** ; **typecheck** sans erreur ; `test_architecture_docs.py` : 5 réussis. Cliquet : ruff 1 078,
  mypy 203, ESLint 1 005, knip 0 — tous égaux à la référence (deux `any` de ma première version dans
  `genericListRowContext.ts` typés `ListItem`). Pas de test du back : aucun code du back modifié.
- **Vérifié dans le navigateur** (copie de `timetable.db` par l'API de sauvegarde de SQLite dans le
  dossier temporaire de la session, administrateur de test ajouté à la copie, bundle construit à part,
  uvicorn seul sur la copie au port 8841, arrêté ensuite ; ports 3000/8000 jamais touchés ; Chromium du
  système sans tête) : Paramètres › Demi-pension › Services, liste éditable en ligne ; capacité du
  « 1er service » passée à 450, Entrée, clic dans la ligne suivante ; le PATCH est réécrit en route
  (`capacity: "abc"`, pour contourner le champ nombre) → **422**. Cellule : valeur 450 gardée,
  `cell-invalid`, bord `rgb(185, 28, 28) 0 0 0 2px inset`, `aria-invalid="true"`, `aria-describedby` →
  infobulle `role="tooltip"` dans `<body>`, visible, « Le champ « Capacité (élèves) » attend un nombre
  entier. », focus dans le champ ; notification « Enregistrement refusé : un champ est à corriger. ».
  Clic dans une autre ligne puis hors de la liste : aucun envoi, erreur gardée (bulle refermée). Route
  retirée, 480 + Entrée : PATCH envoyé aussitôt, **200**, cellule normale, « Élément mis à jour
  directement ! ». Nouveau refus (470), Échap : 480 rétabli, erreur effacée, aucun envoi ensuite.
  Nouveau refus (460) puis départ vers Paramètres › Sites : aucun envoi, notification « Modification
  abandonnée : le serveur l'avait refusée. » + message. Console : seules les trois réponses 422 voulues.
- **Documentation** : architecture § 15.AX (le point « Édition en ligne d'une ligne de liste : non
  traitée » renvoie au nouveau paragraphe **« Refus du serveur dans une liste éditable en ligne »**, placé
  après les tests du paragraphe de la fiche), § 15.AY (ligne `list/useInlineEdit.ts` du tableau), § 15 des
  comportements par code (phrase sur l'édition en ligne) ; `spec.md` : **FR-023 ter**, seule la dernière
  phrase (« L'édition en ligne d'une ligne de liste garde la notification… ») remplacée ; ligne 14 du
  tableau des décisions.
- **Écarts et restes** :
  - une ligne en erreur qui sort de l'affichage (autre page, filtre, groupe replié) garde son erreur et son
    brouillon : ils réapparaissent avec elle, et la saisie est abandonnée au départ de la liste ;
  - une colonne rendue par un emplacement (`slot` `col-…`) d'un parent reçoit l'erreur sans que son
    contenu ait `aria-invalid` (aucun parent n'utilise ces emplacements aujourd'hui) ;
  - **constaté en passant, non corrigé** : le serveur accepte une capacité de demi-pension à 0 alors que
    le champ déclare `min: 1` (PATCH 200 sur la copie) — les bornes `min`/`max` des `info` ne sont
    vérifiées que par le champ nombre du navigateur ; c'est pourquoi le 422 a été provoqué par une valeur
    non numérique.

### 42. Bornes `min`/`max` des champs vérifiées par le serveur sur tous les chemins d'écriture (défaut constaté à l'entrée 41) — suites du bilan — fait

- **Le défaut.** Les bornes d'un champ numérique se déclarent dans l'`info` de la colonne (`"min": 1`,
  `"max": 200`), à côté du libellé — **aucune** dans les `ui.json` (vérifié : `git grep` sans résultat),
  ni aucune borne dépendant d'une autre valeur (`minExpr`… n'existe pas). Le schéma les publiait, le
  champ nombre du navigateur les appliquait (`checkValidity` de la fiche), le serveur jamais : capacité
  de demi-pension à 0 acceptée (entrée 41), et de même par l'import, l'API, une méthode ou une liste
  intégrée.
- **Un seul point de contrôle, le plus bas** (`core/models/bounds.py`, nouveau) :
  `CRUDMixin.create()` et `update()` appellent `check_field_bounds(modèle, valeurs, enregistrement)`
  juste après le contrôle des droits, **avant toute écriture** (pas de retour arrière nécessaire :
  rien n'est écrit). Tous les chemins y passent : POST et PATCH génériques, `place_displacing` et ses
  `values` (entrée 31 : un seul `update()`), import générique, méthodes et assistants qui appellent
  l'ORM, lignes d'une liste intégrée (le `create()`/`update()` de l'enfant). Aucune contrainte
  `ge`/`le` dans les schémas Pydantic, donc rien dans le schéma de **lecture** (une donnée ancienne
  hors bornes ne fait jamais échouer une lecture ; testé).
- **Quels champs, quelles valeurs.** Colonne : son `info`. Champ lié (`related_field`) : ses propres
  bornes (celles de la fiche qui le porte, ex. `Teacher.max_hours_per_day` au plus 12 par son
  `related_info`) **et** celles de la colonne cible qu'il écrit. Champ `@exposed` écrivable (setter) :
  son `info`. Borne nombre, texte numérique (`"0.0"` de `School.max_pedagogic_weight_*`) ou fonction.
  `None` : pas de contrôle. Valeur non numérique : laissée au contrôle du type. À la mise à jour,
  **seuls les champs écrits dont la valeur change** : une valeur ancienne hors bornes n'empêche ni de
  modifier un autre champ de la ligne, ni de renvoyer la ligne entière telle quelle (testé, et vérifié
  sur la copie avec une classe à 0 élève).
- **Le refus** : `FieldValidationError` (`core/errors.py`, `AppError` + `ValueError`, comme
  `UniqueViolationError`) → `VALIDATION_ERROR` 400, `message` = les phrases, `details.fields:
  [{field, label, message}]`, phrases existantes du refus de Pydantic (« Le champ « Capacité
  (élèves) » doit valoir au moins 1. » / « … au plus N. »), libellé traduit ; une durée
  (`type: "duration"`) affiche sa borne en heures (« au plus 10h », `format_duration`). Tous les champs
  hors bornes dans un même refus. La fiche et la cellule l'affichent sans changement du front (elles
  lisent `code` et `details.fields`, pas le statut). Ligne d'une liste intégrée : refus rapporté au
  champ de la liste du parent (`base.py::_owned_row_errors`, `FieldValidationError.within`, comme le
  premier segment du `loc` de Pydantic — sinon un champ du parent du même nom recevrait le message).
  Import : un message par champ sur la ligne du fichier (`ImportIssue(ligne, message, champ)`).
  Catalogues : **aucune entrée nouvelle** (phrases déjà au catalogue du socle, `{h}h` aussi).
- **Valeurs existantes hors bornes** (copie de `timetable.db` par l'API de sauvegarde de SQLite, toutes
  les colonnes bornées de tous les modèles chargés ; aucune donnée personnelle relevée) : **une seule
  colonne**, `divisions.student_count` (« Nombre d'élèves », `min: 1, max: 50`) — **33 lignes sur 33 à
  0**, qui est aussi la valeur par défaut de la colonne. Elles restent lisibles et modifiables (autres
  champs) ; seule une nouvelle valeur du champ est contrôlée. Les 14 + 10 champs liés bornés de
  l'enseignant et de la classe (ligne de contraintes, 1 ligne) : dans leurs bornes. Les 57 autres
  colonnes bornées : dans leurs bornes. Le jeu de démonstration se recrée sans erreur (`init_demo.py` sur une
  base du dossier temporaire, `DATABASE__DIRECTORY`, la vraie base jamais touchée).
- **Tests adaptés à la règle** (données de test hors bornes ou messages des contrôles écrits à la main,
  désormais précédés par la borne déclarée) : `timetable_base/tests/test_course_grouping.py` (créneau
  au jour 0 → jour 1, deux lignes) ; `timetable_preparation/tests/test_student_class_assignment.py`
  (scores 11 et 0 : message de la borne) et `test_wizard_specialty_group_generation.py` (seuil 0 :
  idem) ; `timetable_solver/tests/test_half_board_engines.py` (classes de 60 élèves alors qu'une classe
  en compte 50 au plus : scénario 12 en 2 × 40 élèves pour 60 places ; équilibrage en 2 × 50, attendus
  −120 → −100 ; capacité combinée 80 places pour 100 élèves, attendus −20 000 et −80 → −60 — mêmes
  résultats des deux moteurs).
- **Fichiers** : `backend/app/core/models/bounds.py` (nouveau), `backend/app/core/errors.py`
  (`FieldValidationError`), `backend/app/core/models/base.py` (import, deux appels, `_owned_row_errors`
  et ses deux usages), `backend/app/core/data_exchange/importer.py` (une branche `except`, un import) ;
  tests `backend/tests/test_field_bounds.py` (nouveau) et les quatre fichiers de tests ci-dessus.
- **Tests et résultats** (par lots, l'un après l'autre) : `test_field_bounds.py` 14 réussis (POST
  sous le minimum et au-dessus du maximum sans rien créer ; bornes et `None` acceptés ; PATCH refusé
  sans rien écrire ; plusieurs champs ; anglais ; durée en heures ; lecture d'une donnée hors bornes en
  liste et en fiche ; autre champ modifiable et ligne renvoyée telle quelle malgré une valeur ancienne
  hors bornes ; ORM `create`/`update` ; champ lié ; liste intégrée ; valeur non numérique ; import, un
  message par ligne) ; `test_validation_errors`, `test_error_codes`, `test_error_handlers`,
  `test_data_exchange_import`, `test_data_exchange_rights`, `test_copy` : 82 réussis, 1 ignoré ;
  `test_api` + `test_generic` : 108 ; `test_query_budgets` (budgets inchangés), `test_stored_fields`,
  `test_save_confirmations_api`, `test_settings_form`, `test_unique_constraints`,
  `test_related_field_types`, `test_access_control`, `test_demo_barrettes`,
  `test_student_without_division`, `test_architecture` : 203 ; `test_architecture_docs`,
  `test_untranslated_texts`, `test_i18n`, `test_api_contract`, `test_external_ids`, `test_audit_fields`,
  `test_orm_read_rules`, `test_restricted_lists`, `test_demo_instance`, `test_field_bounds` : 124 ;
  modules `base_school` + `base_school_french` : 245 ; `timetable_base` : 351 ; `timetable_preparation`
  + `timetable_french` : 260 ; `timetable_solver` : `test_solver.py` 216, `test_half_board_engines` 40,
  `test_sites_engines` + `test_construction_order` + `test_period_masks` 70,
  `test_rules_enforced_by_both_engines` + `test_executor*` 65, collectes, qualité, bail, portée,
  configuration + `llm_base` 175. Non lancés : `test_wasm_score_parity.py`, le reste de `backend/tests`
  (suite complète : coordinateur). Pas de front modifié : pas de vitest. Cliquet : ruff 1 078, mypy 203,
  ESLint 1 005, knip 0 — égaux à la référence (un `I001` de mon nouveau test corrigé).
- **Documentation** : architecture **§ 5.L** (nouveau, fin de `05-api-generique.md`) ; § 18.J (ligne
  `VALIDATION_ERROR` du tableau des codes, et une phrase à la fin du paragraphe « Erreurs de validation
  de Pydantic, en clair ») ; `spec.md` **FR-023 ter** : une phrase « **Bornes des nombres** » ajoutée
  avant « Mécanisme : », et « , et § 5.L » au renvoi (seul passage touché).
- **Écarts et restes** :
  - **déclaration incohérente — décidé le 2026-12-31 : `min: 0`** (corrigé dans `base_school/models/division.py`, la valeur par défaut 0 et les classes à 0 sont donc dans les bornes ; la fiche ne bloque plus une classe à 0). Constat d'origine : `Division.student_count` déclarait `min: 1` avec une valeur
    par défaut 0, et les 33 classes de la démonstration sont à 0. Le serveur refuse désormais 0 écrit
    explicitement (API, import) ; la fiche d'une classe le refusait déjà (`checkValidity` du champ
    nombre, d'après le code — non vérifié dans le navigateur), y compris pour modifier un autre champ
    d'une classe à 0 tant que le nombre n'est pas corrigé. Non modifié ici (règle produit) : `min: 0`
    ou une valeur par défaut, au choix de l'utilisateur ;
  - contrôles écrits à la main qui doublent une borne déclarée, gardés (le message est désormais celui
    de la borne, vérifiée avant) : scores d'un élève (`timetable_preparation/models/student.py`), seuil
    d'une spécialité, priorité et plafond d'une préférence de niveau, heure d'un créneau, dotation de
    `TrmdDotation` — à retirer si l'utilisateur le souhaite — **décidé le 2026-12-31 : retirés**
    (entrée 43), sauf la dotation négative de `TrmdDotation` (modèle transitoire, hors du mécanisme) ;
  - hors du mécanisme : paramètres système (déjà contrôlés par leur déclaration), modèles transitoires
    et paramètres des assistants (`course_placement`, `optimize_timetable` : contrôles propres), écriture
    directe par `setattr` hors de `create()`/`update()` (code métier, retour du calcul) ; `step` non
    contrôlé ;
  - pas de vérification dans le navigateur (aucun code du front modifié ; la forme du refus est celle
    que la fiche et la cellule affichent déjà, entrées 34 et 41).

### 43. Contrôles écrits à la main qui doublaient une borne déclarée, retirés (reste de l'entrée 42) — suites du bilan — fait

- **Décidé par l'utilisateur le 2026-12-31** : retirer les contrôles écrits à la main devenus
  redondants depuis l'entrée 42 (bornes `min`/`max` de l'`info` vérifiées par `CRUDMixin.create()`/
  `update()`, `core/models/bounds.py`). Chacun a été comparé à la borne **avant** d'être retiré :
  mêmes limites (toutes incluses des deux côtés), mêmes chemins d'écriture (un `@constrains` ne
  tourne que dans `create()`/`update()`, comme la borne : route générique, import, listes intégrées,
  méthodes et assistants qui appellent l'ORM ; ni l'un ni l'autre ne voit un `setattr` direct ni le
  `_write_related_values` d'un champ lié — qui, lui, passe au moins par les bornes de la colonne
  cible), même traitement de `None`.
- **Retirés** (5 contrôles, 4 fichiers) :
  - `timetable_preparation/models/student.py` (ancien l. 29-36) `_check_scores_within_range` : trois
    scores entre 1 et 10 ou vides = `min: 1, max: 10` des trois colonnes, `None` sauté des deux côtés ;
  - `timetable_preparation/models/specialty_group_config.py` (ancien l. 179-182)
    `_check_max_students_positive` : `<= 0` refusé = `min: 1` sur une colonne entière ; le cas `None`
    du contrôle (`not self.max_students_per_group`) n'était jamais atteint (colonne `NOT NULL` :
    l'écriture échoue au vidage, avant les `@constrains`) ; la borne ajoute `max: 50` ;
  - `timetable_preparation/models/teacher_grade_preference.py` (ancien l. 42-45) `_validate_priority`
    (1 à 5 = `min: 1, max: 5` ; même remarque sur `None`, colonne `NOT NULL`) et (ancien l. 47-50)
    `_validate_max_class_count` (`< 0` refusé, `None` permis = `min: 0`) ;
  - `timetable_base/models/timeslot.py` (ancien l. 62-63) : seulement la première règle de
    `_validate_hour_overflow`, l'heure négative (`< 0` = `min: 0`).
- **Seule différence, voulue** : un `@constrains` relisait l'enregistrement après écriture, donc
  refusait aussi une valeur **déjà stockée** hors bornes quand on la renvoyait inchangée (ou, pour les
  scores, quand on écrivait un autre des trois scores). La borne ne contrôle que les valeurs qui
  changent — règle de § 5.L : une donnée ancienne hors bornes n'empêche pas de modifier la ligne.
  Aucune ligne concernée dans la démonstration (entrée 42 : toutes ces colonnes dans leurs bornes).
- **Gardés**, avec la raison :
  - `timeslot.py` l. 68-72, le reste de `_validate_hour_overflow` : débordement après minuit avec la
    durée standard et multiple de la durée standard — plus stricts que `max: 1440` et dépendants d'un
    paramètre système ;
  - `timetable_preparation/models/trmd_dotation.py` l. 137-138, « Une dotation ne peut pas être
    négative. » : `TrmdDotation` est un modèle transitoire, hors du mécanisme ; sa borne `min: 0`
    n'est vérifiée que par le navigateur. Sans ce contrôle, un total négatif tomberait d'abord sur
    « Les HSA … ne peuvent pas la dépasser » (message trompeur) et, sinon, sur la borne de
    `School.dhg_*_minutes`, rapportée à un champ que la fiche n'a pas ;
  - `timetable_solver/wizards/course_placement.py` l. 158 et `optimize_timetable.py` l. 111 et 115 :
    paramètres d'assistants (modèles transitoires) ; le second compare deux valeurs ;
  - `timetable_base/models/system_settings.py` l. 98 (premier jour de la semaine, 1 à 7) : paramètre
    système, liste de choix, message placé avant le contrôle générique exprès.
- **Autres doublons cherchés** (`git grep` des `raise ValueError`/`FieldValidationError` précédés
  d'une comparaison à une constante, `@validates`, puis revue des `@constrains`, `create()` et
  `update()` de chaque modèle qui déclare une borne) : aucun autre. Comparaisons voisines qui ne
  doublent pas une borne : durée d'un service de demi-pension `<= 0` et jours 1 à 7
  (`half_board.py`, `service_problems` : la durée n'a qu'un `max`, les jours sont une liste) ;
  fermeture au plus 23h59 (`grid_day_settings.py`, aucune borne déclarée) ; CHECK en base
  `custom_half_days > 0` (`constraint.py`, intégrité de la base, gardé).
- **Catalogues** (à la main, sans régénération) : `timetable_preparation/i18n/en.po`, quatre entrées
  retirées (score, seuil, priorité, plafond) et les références de `student.py` (7) et de
  `teacher_grade_preference.py` (6) recalées ; `timetable_base/i18n/en.po`, l'entrée « L'heure d'un
  créneau ne peut pas être négative. » retirée et six références de `timeslot.py` recalées
  (70 → 69, 73 → 72, 120 → 119, 131 → 130, 139 → 138, 150 → 149). Rien d'autre touché dans ces deux
  fichiers (modifiés par ailleurs par l'autre session).
- **Tests** : `backend/tests/test_field_bounds.py`, un test ajouté
  (`test_les_bornes_declarees_remplacent_les_controles_ecrits_a_la_main`, marqué
  `requires_modules("timetable_preparation")`) : méthodes retirées absentes ; scores 0 et 11 refusés,
  1, 10 et vide acceptés ; seuil 0 refusé ; priorité 0 et 6, plafond −1 refusés par l'ORM, priorité 1
  et 5, plafond 0 et vide acceptés ; créneau à −30 refusé par la borne, à 1440 (débordement) et à 485
  (multiple) par le contrôle gardé, à 0 accepté ; dotation totale −1 refusée avec le message gardé.
  Les tests adaptés à l'entrée 42 (`test_student_class_assignment.py`,
  `test_wizard_specialty_group_generation.py`) attendaient déjà le message de la borne : inchangés.
  Résultats (l'un après l'autre) : `test_field_bounds.py` **15 réussis** ;
  `test_student_class_assignment`, `test_wizard_specialty_group_generation`, `test_specialty_groups`,
  `test_teacher_assignment`, `test_trmd_synthesis`, `test_teacher` : **119 réussis** ; tout
  `timetable_preparation/tests` : **199 réussis** ; tout `timetable_base/tests` : **351 réussis** ;
  `test_grid_settings`, `test_course_grouping`, `test_api`, `test_copy` : **154 réussis** ;
  `test_untranslated_texts`, `test_i18n`, `test_data_exchange_import`, `test_validation_errors`,
  `test_architecture_docs` : **74 réussis, 1 ignoré**. Suite complète non lancée (consigne). Pas de
  front modifié. Cliquet : ruff 1 078, mypy 203, ESLint 1 005, knip 0 — égaux à la référence.
- **Documentation** : architecture § 5.L (la phrase « restent en place » de la puce « Hors de ce
  mécanisme » remplacée par une puce « Pas de contrôle écrit à la main qui double une borne » ;
  ligne des tests complétée) ; point « contrôles écrits à la main » de l'entrée 42 ; commentaires
  dans `student.py`, `teacher_grade_preference.py` (docstring) et `timeslot.py`. `spec.md`
  inchangé (FR-023 ter décrit déjà les bornes ; les messages retirés n'y figuraient pas).
- **Écarts et restes** : aucun schéma, aucune route, aucune migration ; le serveur de développement
  n'a rien migré. Aucun message visible ne change : depuis l'entrée 42, la borne passait déjà avant
  ces contrôles et donnait le message ; seule la valeur ancienne renvoyée inchangée (ci-dessus) est
  désormais acceptée.
