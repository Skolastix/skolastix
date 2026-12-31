[Architecture technique](../architecture.md) › § 19

## 19. Console d'Administration d'Instance

Voir plan "Klepsydrix — Multi-SGBD, Multi-Base, Utilisateurs/IDP, Droits, Console Admin", lot 5.
Deux niveaux d'accès distincts, jamais confondus :

| | Super-admin (`super_admins` nommés, ou mot de passe maître) | Admin d'une base précise |
|---|---|---|
| Bases visibles | **Toutes** les bases de l'instance | Uniquement celles où il est membre du groupe `Admin` (identité locale : sa seule base, §19.E) |
| Créer / dupliquer une base | ✅ | ❌ (réservé, évite la prolifération incontrôlée) |
| Sauvegarder / restaurer / supprimer | ✅ (toutes) | ✅ (uniquement ses bases) |

### A. Super-admins nommés et mot de passe maître (`core/instance_admin.py`, `core/master_auth.py`)

`settings.super_admins: list[SuperAdminPair]` (`provider_key`+`subject`) — une identité déjà
authentifiée par un `identity_providers` normal de l'instance, individuellement attribuable.
`is_super_admin(session)` compare la session instance courante à cette liste.

⚠️ **`provider_key: "local"` est REFUSÉ dans `super_admins`** (`SuperAdminPair`, validation Pydantic
à la lecture de `instance.yaml` — erreur de config explicite, pas un simple avertissement). Trouvé en
relecture, pas en usage réel : un admin d'une base quelconque a le droit `create`/`write` complet sur
`user_identity_providers` (comme sur tout modèle, pour le groupe "Admin") et peut donc se créer
LUI-MÊME un compte local avec l'`external_subject` de son choix — y compris une valeur identique à
une paire `super_admins` configurée. `login_local` (`auth_endpoints.py`) fixe la session avec
`subject = payload.identifier` **sans jamais retenir dans quelle base ce couple a été vérifié** : un
admin d'une base quelconque pourrait donc usurper le statut super-admin sur **toute l'instance**, pas
seulement sur sa propre base. Un fournisseur OIDC fédéré n'a pas ce problème : le `sub` est émis et
contrôlé par le fournisseur externe, hors de portée d'un admin de base Skolastix — seul `local` est
concerné, pas les identity providers en général.

**Le trou qui justifie un second mécanisme** : si le seul provider actif de l'instance est `local`
(par nature lié à UNE base précise, voir §17.F) — et donc, depuis ce qui précède, **structurellement
incapable de fournir une paire `super_admins`** — aucun super-admin ne peut s'authentifier au niveau
*instance* (avant tout choix de base) pour accéder à la console. `master_db_local_auth` (`core/
master_auth.py`) comble ce trou — authentification par mot de passe partagé, **désactivée par
défaut** (`enabled: false`), traitée avec la prudence d'un compte root cloud. Sur une instance sans
fournisseur OIDC fédéré actif, ce n'est pas un simple filet de secours occasionnel : c'est la SEULE
voie, normale et permanente, vers le statut super-admin (voir plus haut) :
- Identité fantôme réservée (`provider_key="__master__"`), jamais produite par un vrai fournisseur
  ni rapprochée d'une ligne `user_identity_providers` réelle d'aucune base — `database.py::
  current_db_user` la rejette explicitement (403) : elle ne donne accès qu'à `instance_router`
  (console), jamais aux données applicatives d'une base.
- Hash Argon2id (jamais en clair dans `instance.yaml`), liste blanche d'IP optionnelle (CIDR,
  `ipaddress`), et **toute** tentative journalisée en `WARNING` (succès compris) — un niveau de log
  impossible à manquer, pour qu'une relecture des journaux révèle immédiatement un usage du mot de
  passe maître. `_ip_allowed`/`ipaddress` gèrent IPv4 et IPv6 de façon uniforme (une entrée IPv4 comparée
  à une adresse IPv6, ou l'inverse, renvoie simplement `False` — jamais d'exception) : `127.0.0.1`
  et `::1` peuvent coexister dans la même `ip_allowlist` sans risque.
- **Protection anti-brute-force à deux niveaux** depuis le lot sécurité (§24) : fail2ban
  (`deploy/fail2ban/skolastix-master-auth.conf`, qui lit les lignes `WARNING` ci-dessus — **pas
  optionnel** en production, un test dédié garantit que le format reste compatible) ET un plancher
  applicatif (`core/rate_limit.py`). Ce point d'entrée le mérite plus que tout autre : un secret
  PARTAGÉ qui ouvre la console d'administration de l'instance entière. L'historique de cette
  décision — d'abord ajoutée, puis retirée, puis rétablie — est consigné en §17.H ; le seul
  changement est le caractère binaire de l'ancienne conclusion, pas son raisonnement.
- **`server.trusted_proxies`** (`config.py`, vide par défaut) : une fois le reverse proxy externe en
  place (§20.C), `request.client.host` devient l'IP DU PROXY, jamais celle du client réel —
  `ip_allowlist` filtrerait alors soit toujours à tort (IP publiques dedans, plus jamais vues),
  soit plus du tout (IP du proxy dedans, ce qui annule la restriction pour n'importe qui). `_client_ip`
  (`core/master_auth.py`) ne lit `X-Forwarded-For` QUE si la connexion TCP directe vient d'une entrée
  de `trusted_proxies` — jamais depuis un client direct, sans quoi n'importe qui pourrait fixer cet
  en-tête lui-même (un en-tête HTTP ordinaire, entièrement sous son contrôle) pour usurper une IP
  autorisée. Hypothèse assumée : un SEUL reverse proxy devant l'appli, configuré pour toujours
  écraser cet en-tête plutôt que de transmettre une valeur reçue du client (comportement par défaut
  de Caddy/nginx correctement configurés) — la première valeur de la liste est alors la vraie IP
  client, injectée par ce proxy de confiance.
- **Recommandation opérationnelle** (pas appliquée par le code) : sur une instance SANS OIDC fédéré,
  c'est la voie normale — rien à redésactiver. Sur une instance AVEC un OIDC fédéré actif (au moins
  une paire `super_admins` fonctionnelle), redésactiver `master_db_local_auth` reste recommandé — un
  second point d'entrée permanent affaiblirait l'authentification fédérée déjà en place.

Côté IHM (`frontend/src/pages/MasterLogin.vue`, route `/login/master`) : formulaire volontairement
séparé du flux de connexion normal, accessible seulement via un lien discret en bas de `Login.vue`
("Mot de passe maître (administrateur d'instance)") — jamais listé par `/api/auth/providers`.

### B. Pré-appariement par email (`database.py::current_db_user`)

À la création d'une base, l'admin désigné (saisi par email dans le formulaire de création) n'a pas
encore de `sub` OIDC connu (identifiant opaque, jamais deviné à l'avance). `instance_endpoints.py::
create_database` crée à sa place un `User` + `UserIdentityProvider(provider_key="pending",
external_subject=<email>)`, et l'ajoute directement au groupe `Admin` de la nouvelle base. À la
première VRAIE connexion (n'importe quel provider) dont `session.email` correspond à cette ligne
"en attente", `current_db_user` la **promeut** (provider/sub réels) plutôt que de créer un second
`User` en doublon — testé explicitement (`backend/tests/test_instance_admin.py::
TestPendingPairingPromotion`).

### C. Opérations physiques sur une base (`core/db_admin_ops.py`)

- **Créer** : SQLite — fichier vide créé explicitement (`touch`, jamais par-dessus un fichier
  existant), pour que la base soit connue avant que le registre accepte de l'ouvrir (§16.B : plus
  aucun fichier n'est créé par une simple connexion) ; PostgreSQL — `CREATE DATABASE` via une
  connexion de maintenance dédiée (`AUTOCOMMIT`, base "postgres", jamais mise en cache dans
  `db_registry`). Suivi de `init_db.py::init_prod_data(slug=
  ...)` (schéma + réglages + groupe Admin) et du pré-appariement ci-dessus.
- **Dupliquer** (super-admin uniquement) : SQLite — `VACUUM INTO` vers un nouveau fichier ;
  PostgreSQL — `CREATE DATABASE new WITH TEMPLATE old` (exige qu'aucune AUTRE connexion ne soit
  ouverte sur le modèle — `db_registry.dispose(source_slug)` libère celles de ce process avant).
- **Sauvegarder** : SQLite — `VACUUM INTO` (copie cohérente, contrairement à un `cp` qui peut
  capturer un fichier en cours d'écriture) ; PostgreSQL — `pg_dump -Fc` (sous-processus). Téléchargé
  via `FileResponse`/`Content-Disposition: attachment` — flux HTTP standard du navigateur, aucune
  logique JS bespoke (`AdminConsole.vue::downloadBackup` ouvre directement l'URL, le cookie de
  session httpOnly est envoyé automatiquement par le navigateur pour cette navigation same-origin).
- **Restaurer** : "annule et remplace" — aussi destructif qu'une suppression, donc **même exigence
  de confirmation par ressaisie exacte du nom de la base**, vérifiée côté serveur (`confirm`,
  comparé au `slug` — jamais une simple case à cocher côté client). Le fichier arrive dans un
  **corps JSON en base64** (convention des champs binaires du produit), plus en multipart : voir
  §24 pour la raison (c'était la seule route de l'application ayant la forme d'une cible CSRF). Les
  octets sont en outre confrontés à la signature du format attendu (`SQLite format 3` / `PGDMP`)
  **avant** toute écriture — se tromper de fichier renvoie désormais une erreur claire au lieu de
  détruire la base. Depuis l'audit d'architecture (SEC-3), la sauvegarde est restaurée **à côté**
  de la base, sous un rôle dédié (PostgreSQL), son schéma contrôlé, et elle ne remplace la base
  qu'une fois tout réussi : voir §19.F.
- **Supprimer** : `db_registry.dispose(slug)` d'abord (ferme les connexions en cache), puis
  suppression physique (fichier SQLite, `DROP DATABASE` PostgreSQL, puis le rôle dédié de la base,
  §19.F). Même exigence de confirmation que restaurer.
- **Rôle dédié (PostgreSQL)** : créer et dupliquer une base créent aussi son rôle
  `skolastix_db_<base>`, propriétaire de la base (§19.F). Si le rôle applicatif n'a pas le droit
  `CREATEROLE`, la base est créée comme avant, au rôle applicatif, avec un avertissement au journal ;
  seule la restauration est alors refusée.

### D. Routes (`api/instance_endpoints.py`) et IHM (`frontend/src/pages/AdminConsole.vue`, route `/admin`)

**Aucune route d'instance n'est publique** (depuis le lot sécurité, §24) : `GET
/api/instance/my-databases` exige une session et filtre sur l'identité connectée ; l'ancienne
`GET /api/instance/databases`, qui servait la liste brute à un anonyme, n'existe plus (§16.B).
Toutes les routes `/api/instance/admin/*` exigent une
session instance valide ; `POST`/`duplicate` exigent en plus `require_super_admin`, `backup`/
`restore`/`DELETE` exigent `require_admin_of(slug)` (super-admin OU admin de CETTE base précise).
IHM en une seule page (`AdminConsole.vue`, montée par le même routeur `vue-router` que `/login`/
`/select-database` — §16.D — pas de second point d'entrée Vite `admin.html` séparé comme envisagé
initialement dans le plan : inutile, `vue-router` gère déjà proprement une page hors-app sans lui).

⚠️ Limite assumée (documentée dans le plan) : `administrable_databases()` pour un admin non-super
ouvre une session par base découverte pour vérifier son appartenance au groupe `Admin` — acceptable
pour des dizaines de bases, à mettre en cache au-delà si besoin. Une base illisible (fichier vide ou
abîmé) est journalisée et écartée de la liste, sans la faire échouer (`_checked_in_each`) : c'est la
même liste qui sert le sélecteur de base des comptes fédérés (`databases_for_identity`).

**Vérification effectuée** : suite dédiée (`backend/tests/test_instance_admin.py` — `master_auth` :
mot de passe correct/incorrect, désactivé par défaut, aucun verrouillage même après de nombreux
échecs (voir §17.H), liste blanche d'IP ; `instance_admin` : résolution super-admin/admin de base ;
pré-appariement par email) ; `backend/tests/test_fail2ban_filter_contracts.py` (format des lignes de
log conforme aux filtres fail2ban réellement déployés) ; flux complet (créer → dupliquer →
sauvegarder → restaurer → supprimer une base jetable) vérifié via curl ET via le navigateur
(dérogation exceptionnelle de ce chantier, voir plan) — formulaire de création, confirmation de
suppression désactivée tant que la ressaisie ne correspond pas exactement au nom de la base,
déconnexion, redirection `/admin` → `/login` sans session.

**Déconnexion de la console** (2026-12-30, audit d'architecture SEC-5 point 5) : la session du mot
de passe maître, et le droit de super-administrateur d'une paire `super_admins`, ne vivent dans
aucune base ; se déconnecter avance une date d'instance (`run/console_session_epoch`), et toutes les
sessions de console ouvertes avant perdent leurs droits de console. Une session révoquée dans une
base n'y a plus de droit de console non plus (`is_db_admin`, `identity_exists_in`). Voir § 17.D,
« Révocation ».

### E. Deux garanties de la console : identité liée à sa base, nom validé avant toute connexion

Les deux failles critiques de l'audit d'architecture du 2026-12-29 (`specs/archive/audit_architecture.md`, SEC-1
et SEC-2), toutes deux démontrées sur deux copies de base, sont fermées par deux garanties.

**1. Une identité locale n'administre que la base où son mot de passe a été vérifié (SEC-1).** La
liaison `db_slug` (§17.F, §24) était appliquée aux données (`current_db_user`) mais pas à la
console : `is_db_admin` cherchait le couple (fournisseur, identifiant) dans la base visée sans
regarder `db_slug`. L'administrateur d'une base A renommait son compte local avec l'identifiant de
l'administrateur d'une base B (un `PATCH` générique autorisé), se reconnectait à A avec son propre
mot de passe, et obtenait la **sauvegarde complète de B** (200, 5,2 Mo), sa restauration ou sa
suppression. La règle est désormais **une seule fonction**, `instance_session.py::identity_valid_in
(session, slug)`, utilisée partout où une identité d'instance rencontre une base :

| Identité | Valable dans la base `slug` |
|---|---|
| locale | seulement si `session.db_slug == slug` |
| fédérée (OIDC) | partout : son `subject` est émis par un tiers, hors de portée d'un admin de base |
| mot de passe maître | nulle part (il ouvre la console en super-admin, jamais un compte de base) |

`current_db_user` (refus `WRONG_DATABASE_FOR_LOCAL_IDENTITY`), `is_db_admin` et `identity_exists_in`
l'appellent **avant d'ouvrir la base** ; `administrable_databases`, `databases_for_identity` et
`require_admin_of` en héritent. Une identité locale ne voit donc dans la console que sa propre base,
et n'ouvre aucune session sur les autres.

**2. Le nom de base est validé avant toute connexion (SEC-2).** `require_admin_of` vérifie
`is_known_slug(slug)` (motif et existence) **avant** `is_db_admin`, donc avant d'ouvrir quoi que ce
soit. Réponse : 404 pour un super-admin, qui voit de toute façon toutes les bases ; **403 pour tout
autre**, exactement comme pour une base existante qu'il n'administre pas — sans quoi n'importe
quelle session pourrait sonder les noms des établissements hébergés. Derrière, `engine_for` refuse
lui-même tout nom invalide ou inconnu (§16.B), et l'URL PostgreSQL est construite par composants
(`URL.create`, §3.C) : un nom encodé ne peut plus rediriger la connexion vers un autre hôte. Les
opérations physiques (`db_admin_ops`) revalident la forme du nom, qui finit dans un chemin de
fichier ou une commande SQL.

**Vérification** : `backend/tests/test_instance_console_isolation.py` rejoue les deux attaques sur de
vraies bases SQLite, dans un dossier temporaire, à travers les routes HTTP — l'administrateur local
de A renommé vise la sauvegarde, la restauration, la suppression et la liste de B (refusées) ; des
noms inconnus ou hors motif (`zz_fantome`, `a b c`, `x?host=…`, `timetable` absente) ne créent aucun
fichier ni moteur, pour une session quelconque (403) comme pour le super-admin (404) ; la liste des
bases survit à une base fantôme et à un fichier hors motif ; l'URL PostgreSQL est analysée hors
ligne. Elle rejoue aussi les chemins légitimes : création, duplication, sauvegarde, restauration et
suppression par la console, et l'administrateur fédéré, dont le comportement est inchangé.

### F. Restauration : rôle dédié, base temporaire, schéma contrôlé (`core/db_admin_ops.py`, `core/restore_check.py`)

Audit d'architecture du 2026-12-29, SEC-3. Restaurer, c'est adopter une base fournie par
l'utilisateur. Avant : `pg_restore` s'exécutait sous le **rôle applicatif**, qui a `CREATEDB` et
possède toutes les bases — une archive forgée pouvait exécuter du SQL arbitraire avec ses droits ;
en SQLite, le fichier était écrit tel quel par-dessus la base, déclencheurs compris. La décision
retenue (2026-12-29) n'est pas de réserver la restauration au super-administrateur : l'administrateur
d'un établissement garde la main sur sa base, mais une archive hostile ne peut agir **que sur elle**.

**Déroulé commun** (`restore_database(slug, contenu, trusted=False)`) :

1. signature du format (`assert_restorable`) ;
2. restauration **à côté** de la cible : fichier `.<base>.restore.<hasard>.tmp` dans le dossier des
   bases (SQLite), base `<base>.restore.<hasard>` (PostgreSQL) — le point met ces noms hors de
   `SLUG_PATTERN`, ils n'apparaissent jamais dans la liste des bases, même après un arrêt brutal ;
3. contrôle de l'intégrité (SQLite : `PRAGMA integrity_check`) et du schéma (ci-dessous) ;
4. alors seulement, échange avec la cible : `os.replace` atomique (SQLite, après effacement d'un
   éventuel journal `-journal`/`-wal`/`-shm` de l'ancienne base, qui serait rejoué sur la nouvelle) ;
   double `ALTER DATABASE … RENAME` puis `DROP DATABASE` de l'ancienne (PostgreSQL ; si le second
   renommage échoue, le premier est annulé).

Tout échec avant l'étape 4 supprime la copie temporaire et laisse la cible **intacte** : une
restauration ratée ne laisse plus une base à moitié écrasée. Une base encore ouverte par un autre
processus fait échouer le renommage avec le message de PostgreSQL, comme le `DROP DATABASE`
d'avant.

**PostgreSQL — un rôle par base.** `skolastix_db_<base>` (raccourci par une empreinte au-delà de 63
octets, `database_role_name`) : `NOLOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`,
`NOREPLICATION`, `NOBYPASSRLS`, propriétaire de sa seule base. Le rôle applicatif en est membre
(`GRANT … TO CURRENT_USER`) : il peut le prendre le temps d'une opération et hérite de ses droits
pour travailler ensuite dans la base. Créé avec la base (création, duplication) ; pour une base
existante, à sa première restauration. `pg_restore --role=<rôle> --no-owner --no-privileges
--exit-on-error` : tout le SQL de l'archive s'exécute avec les droits de ce rôle, aucun propriétaire
ni droit de l'archive n'est rejoué, et la première erreur arrête tout. La base temporaire est créée
depuis `template0` (rien de ce qu'on aurait ajouté à `template1`) et appartient au rôle : les objets
restaurés aussi. Une archive qui tente de créer une extension non sûre (`dblink`), un déclencheur
d'événement, un rôle ou une base échoue faute de droits ; elle ne peut agir que dans sa base
temporaire. **Prérequis** : le rôle applicatif doit avoir `CREATEROLE` (en PostgreSQL 16 et plus, ce
droit ne vaut que pour les rôles qu'il crée lui-même). Sans lui, la restauration est refusée avec un
message qui le dit ; création et duplication continuent, sans rôle dédié. La suppression d'une base
supprime son rôle (conservé, sans effet, s'il possède encore des objets ailleurs).

**Contrôle du schéma avant l'échange** (`restore_check.verify_restored_schema`). Deux familles :

- **le code, toujours refusé** : déclencheurs, vues, règles, fonctions, extensions autres que
  `plpgsql`, schémas autres que `public`, politiques et sécurité de lignes, domaines et types non
  énumérés, contraintes d'exclusion, publications, index sur expression ou partiels, colonnes
  générées et tables virtuelles (SQLite) ; en PostgreSQL, une valeur par défaut de colonne qui n'est
  ni une constante, ni une séquence, ni l'horodatage courant, ni celle de la base remplacée, et une
  contrainte `CHECK` absente de la base remplacée. L'application n'en crée aucun : un tel objet
  s'exécuterait ensuite avec les droits de l'application (une valeur par défaut
  `pg_read_file(...)` lirait un fichier du serveur si le rôle applicatif est super-utilisateur) ;
- **les objets inertes** (tables, colonnes, index simples) doivent être **connus** : déclarés par
  les modèles chargés (`Base.metadata`) ou présents dans la base remplacée (qui garde les tables d'un
  module retiré de l'instance). Un objet en trop est **refusé** quand la sauvegarde est de la même
  génération que l'instance ; il est **toléré et journalisé** quand `ir_modules` la dit d'une autre
  génération (base d'avant les modules, module en version plus ancienne, module non chargé) : ses
  scripts de migration renomment ou suppriment justement des tables et colonnes que les modèles ne
  déclarent plus (`ref_levels`, `schools.academie_id`…), et la mise à niveau qui suit la
  restauration s'en charge. Tricher sur `ir_modules` ne rapporte que des données inertes, le code
  restant refusé. Une sauvegarde **plus récente** que les modules est refusée avant toute écriture
  (elle était auparavant restaurée puis déclarée inutilisable).

Refus : `RestoreRefused` (une `ValueError`, donc 400), avec la liste des objets en cause (tronquée,
entière au journal).

**SQLite — `PRAGMA trusted_schema = OFF`** sur toute connexion du processus (écouteur `connect` de
`models/base.py`) : les objets du schéma ne peuvent appeler que des fonctions SQL « inoffensives ».
Le gain est faible aujourd'hui (l'application n'enregistre aucune fonction SQL et ne charge aucune
extension), mais le réglage ne coûte rien et protège les évolutions futures ; le fichier candidat est
de plus inspecté en lecture seule (`query_only`).

**Sauvegarde du serveur lui-même (`trusted=True`).** L'annulation d'une mise à niveau
(`modules/upgrade.py`) ou d'une purge (`modules/purge.py`) restaure la sauvegarde faite une seconde
plus tôt : même déroulé, sans contrôle du schéma (elle est d'une génération antérieure par
construction), et, sous PostgreSQL, sans rôle dédié si le rôle applicatif ne peut pas le créer — une
annulation doit toujours aboutir.

**Ce qui reste possible**, et assumé : une archive peut écrire n'importe quelles **données** dans sa
propre base (le prix d'une restauration par l'établissement lui-même, sans danger pour les autres).

**Vérification** : `backend/tests/test_restore_safety.py` — SQLite (dossier temporaire) : la
sauvegarde de la console se restaure ; déclencheur, vue, index sur expression ou partiel, colonne
générée refusés (même dans une sauvegarde ancienne) ; table, colonne, index inconnus refusés pour la
même génération, tolérés pour une sauvegarde ancienne ; tables d'un module retiré connues ;
sauvegarde plus récente et fichier endommagé refusés ; la cible reste intacte et aucun fichier
temporaire ne traîne. PostgreSQL (serveur local, ignoré sans lui) : rôle sans aucun droit,
propriétaire de la base ; sauvegarde restaurée sous ce rôle (objets à lui, application qui y écrit) ;
fonction et déclencheur, valeur par défaut `pg_read_file`, table inconnue refusés par le contrôle ;
`dblink` et déclencheur d'événement refusés par `pg_restore` lui-même (« permission denied ») ; la
cible intacte, aucune base temporaire restante ; rôle supprimé avec la base.
