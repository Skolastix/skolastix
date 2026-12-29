# Plan : tenir des milliers de bases (montée en charge de l'hébergement multi-établissement)

> **Statut : proposé le 23 décembre 2026, rien n'est commencé.** Document de suivi d'un chantier
> au long cours (voir AGENTS.md, « Cycle d'une évolution ») ; une fois terminé, il rejoint
> `specs/archive/` et ses conclusions durables passent dans `spec.md` et `architecture.md`
> (lot 9). Révisé le même jour après la réflexion sur les années, les versions et l'emploi du
> temps quotidien ([reflexion_annees_versions_edt_quotidien.md](reflexion_annees_versions_edt_quotidien.md)) :
> bases par année, catalogue sans index d'identités, stockage à froid (lot 8), profil de charge ;
> puis pour une future application des familles (§3.6) : origine unique, routage par en-tête en
> cellules, notifications sans index central.

## 1. L'essentiel

**Objectif.** Pouvoir héberger jusqu'à ~10 000 établissements (l'ordre de grandeur du second
degré français : environ 11 900 établissements, dont 10 700 sous tutelle de l'Éducation
nationale) sans changer de modèle de données, en gardant **une base par établissement et par
année scolaire**. Comme N+1 se prépare pendant que N est en service, cela fait jusqu'à ~20 000
bases ouvertes pendant quelques mois, plus les années archivées (§3.5).

**Point de départ.** Une réflexion menée avec un assistant généraliste (Gemini, export PDF
« dimensionner VM 10k users », hors dépôt) recommandait l'inverse : une base PostgreSQL unique
partagée, une colonne `etablissement_id` sur chaque table, des clés primaires en UUIDv7 et des
« cellules » (une VM API + une VM PostgreSQL) choisies par sous-domaine. Ce document confronte
ces recommandations à l'architecture réelle de Skolastix (§2 à §4), en retient ce qui tient, et
en tire un plan par lots (§6).

**Antécédent.** Le document [idees_optimisation_multi_etablissement.md](archive/idees_optimisation_multi_etablissement.md)
(archivé) posait déjà la question, à l'époque où Timefold calculait tout sur le serveur. Ses §1 à
§5 portaient sur le solveur : le calcul dans le navigateur (son paradigme 6, réalisé avec
SolverForge en WebAssembly) les a réglés, et c'est pourquoi la charge du serveur tient désormais
surtout à l'API et à la base. Son §6 proposait trois options pour l'API et la base ; ce plan les
tranche (§3.4, §7). Son point d'attention final, l'état des calculs en mémoire du processus qui
les a lancés, est levé : la file des calculs vit en base (architecture §9.J), ce qui permet
plusieurs workers.

**Décisions proposées.**

1. **On garde une base par établissement et par année scolaire** (en réalité « par
   gestionnaire » : une base peut contenir plusieurs établissements, `school_id`, par exemple une
   cité scolaire). Pas de base partagée, pas de schéma par établissement, **pas d'UUID**. Les
   essais d'emploi du temps passent par une copie de la base (« Dupliquer »), en général
   temporaire ; l'emploi du temps quotidien vit dans la base.
2. **On regroupe les bases en cellules** : quelques milliers de bases par serveur PostgreSQL,
   la taille exacte étant fixée par une mesure (lot 0), pas par intuition.
3. **On corrige les quatre points du code qui ne passent pas l'échelle** : connexions jamais
   libérées, vérification de toutes les bases au démarrage, listes de bases calculées en
   ouvrant chaque base, absence de catalogue d'instance pour router vers une cellule.
4. **On sort les années archivées du serveur** : lecture seule, puis stockage à froid, restaurées à
   la demande.

## 2. Ce que recommandait la réflexion initiale, et pourquoi

| Recommandation | Argument avancé |
|---|---|
| Séparer API et PostgreSQL sur deux VM, même réseau privé | Pas de concurrence mémoire (cache disque de PostgreSQL), pannes isolées, montée en charge indépendante ; latence locale de 0,2 à 1 ms par aller-retour |
| PgBouncer en *transaction pooling*, 50 à 100 connexions réelles | PostgreSQL crée un processus par connexion et se dégrade au-delà de quelques centaines |
| FastAPI 100 % asynchrone (asyncpg) | Un appel bloquant fige la boucle d'événements d'un worker |
| Ne jamais calculer dans un worker uvicorn ; Celery ou ARQ avec Redis | Calcul CPU long, qui bloque un thread natif |
| Cache Redis des emplois du temps publiés | Absorber les pics de lecture — **retiré par l'assistant lui-même** une fois précisé que chaque chef d'établissement travaille sur ses propres données (taux de succès du cache trop faible) |
| Écriture du résultat du solveur par différence, en lot, dans une transaction courte | Éviter des milliers d'`UPDATE` unitaires et les verrous longs |
| **Base unique partagée** + `etablissement_id` en tête des index, éventuellement Row-Level Security | 10 000 bases ou schémas : un catalogue système par base, l'autovacuum qui doit passer sur chacune, des pools de connexions liés à une base, des migrations multipliées par 10 000 |
| Cellules (« pods ») de 1 000 à 2 500 établissements, DNS wildcard, routage par sous-domaine dans le proxy | Répartir la charge d'écriture, que des réplicas en lecture ne répartissent pas ; isoler les pannes |
| **UUIDv7** comme clés primaires (ou BIGINT de type Snowflake) | Déplacer un établissement d'une cellule à l'autre sans collision d'identifiants |
| Session partagée entre serveurs : JWT signé, ou session en Redis/PostgreSQL | Un round-robin ne doit pas forcer à se reconnecter |
| Pas de réplicas en lecture au départ | Le goulot est l'écriture, que seul le primaire absorbe ; décalage de réplication à gérer |

## 3. Ce qui est contesté

### 3.1 L'hypothèse de charge

« 10 000 utilisateurs simultanés » suppose 10 000 chefs d'établissement en train d'éditer en même
temps, soit tout le second degré français connecté au même moment. En réalité, un emploi du temps
se construit à une à trois personnes par établissement, de façon intensive entre juin et août ; même
avec une part de marché totale, les éditeurs simultanés au pic se comptent en centaines ou en
quelques milliers, chacun produisant une écriture toutes les quelques secondes au plus. Le calcul,
lui, tourne par défaut dans le navigateur (§26.H). **Le débit n'est pas le problème ; le coût fixe
de N bases l'est.**

**Ce profil ne vaut que pour le modèle annuel.** L'emploi du temps quotidien (séances datées,
absences, remplacements ; voir la réflexion citée en tête) rend **chaque base active toute
l'année**, avec un pic chaque matin (vie scolaire, enseignants qui consultent leur journée). Dès
qu'il est diffusé aux élèves et aux familles, **les lectures dominent**. Ce n'est pas pour les
premiers lots, mais l'essai de charge (lot 6) et le refus des réplicas (§7) sont à revoir quand ce
module arrivera.

### 3.2 Base partagée contre base par établissement

L'argument du coût fixe est réel (§4), mais la conclusion « base partagée » ignore ce que la base
par établissement apporte **par construction** à Skolastix :

- **Étanchéité sans filtre à oublier.** Une base partagée oblige à filtrer chaque lecture et chaque
  écriture par `tenant_id`, par-dessus les droits déjà appliqués à toute lecture
  (`with_loader_criteria`, architecture §18.M). Un oubli fait fuiter des données d'élèves d'un
  établissement à un autre : le pire incident RGPD possible pour ce produit. Le Row-Level Security
  réduit ce risque sans l'annuler (rôle propriétaire, `BYPASSRLS`, paramètre de session à poser
  sur chaque connexion, incompatible avec un pool partagé mal réglé).
- **Modules et versions base par base** (architecture §28.M) : activation par base, mise à niveau
  par base, donc déploiement progressif possible (quelques bases d'abord).
- **Cycle de vie d'un client trivial** : effacement (droit RGPD, fin de contrat) = `DROP DATABASE` ;
  export ou restauration d'un seul client = `pg_dump`/`pg_restore` d'une seule base ; déplacement
  vers un autre serveur = la même chose.
- **Même code en SQLite** pour la distribution Windows autonome (architecture §27.E), où une
  colonne `tenant_id` serait inutile.
- **État par base déjà en place** : mode exclusif, jeton d'écriture, file des calculs
  (`exclusive_mode_state`, une ligne par base).
- **Précédent** : Odoo, dont Skolastix reprend le modèle, héberge son offre SaaS avec une base par
  client et de nombreuses bases par serveur PostgreSQL.

Le **schéma par établissement** n'apporte rien de plus : mêmes problèmes de catalogue, dans un seul
catalogue géant ; son seul avantage (PgBouncer mutualise les connexions d'une même base) ne compense
pas la perte des propriétés ci-dessus.

### 3.3 Les UUID

Ils ne servent qu'à fusionner des lignes dans une base partagée déjà peuplée. Avec une base par
établissement, déplacer un client, c'est déplacer sa base : les identifiants restent locaux, aucune
collision n'est possible. Les UUID avaient déjà été écartés pour l'import/export (architecture
§29.H) ; la colonne `external_id` fournit l'identité stable entre bases quand elle est utile.
**Raison supplémentaire de ne pas les adopter.**

### 3.4 Les cellules : retenues, mais avec une base par établissement à l'intérieur

L'idée de cellule reste bonne, pour la raison même du coût fixe : plutôt que 10 000 bases sur un
seul serveur, quelques milliers de bases par serveur PostgreSQL. Une cellule = une machine pour le
site et l'exécuteur des calculs + un serveur PostgreSQL (éventuellement partagé entre deux
cellules). Le routage vers la bonne cellule dans le proxy coûte quasiment rien (une table en
mémoire de Caddy ou nginx) ; il se fait sur l'en-tête qui désigne la base plutôt que sur le
sous-domaine, pour permettre une origine unique (§3.6, lot 4).

C'est l'**option 1** de l'ancien document (N instances complètes, un établissement toujours servi
par la même), **combinée à son option 2** à l'intérieur de chaque cellule : plusieurs workers web
partagent le PostgreSQL de la cellule. L'ancien document présentait ces options comme exclusives ;
elles ne le sont plus depuis que l'état des calculs vit en base.

### 3.5 Les années scolaires

Une base vaut pour une année et une seule (`SystemSettingKey.SCHOOL_YEAR`) ; la réflexion sur les
années la confirme (préparation de N+1 pendant que N est en service, mode exclusif portant sur
toute la base, conservation réglée par année). Pour l'hébergement, cela veut dire :

- **jusqu'à deux bases actives par gestionnaire** pendant la préparation de la rentrée, environ
  quatre mois par an : le lot 0 mesure jusqu'à 20 000 à 25 000 bases ;
- **des années archivées** qui ne doivent pas encombrer le serveur : lecture seule, puis stockage à
  froid (lot 8) ;
- **un catalogue qui connaît l'année** de chaque base et son état (lot 3).

### 3.6 Une application pour les familles : origine unique et notifications

Un jour, une application web installable (PWA) pourrait envoyer aux familles les notifications de
l'emploi du temps quotidien (séance annulée, salle changée). Un parent dont les enfants sont dans
deux établissements doit les recevoir **dans une seule application**. Ce besoin pèse sur le
routage dès maintenant (lot 4).

**Une origine unique.** Dans un navigateur, une PWA, son *service worker* et ses abonnements aux
notifications sont liés à une **origine** (`https://college-a.skolastix.app`). Avec une adresse
par gestionnaire, ce parent devrait installer deux PWA, accepter les notifications deux fois et
consulter deux fils séparés ; sur iPhone, où chaque PWA installée a son propre stockage, il se
connecterait aussi deux fois. La PWA vit donc sur une origine indépendante des bases (par exemple
`app.skolastix.app`), et chaque requête indique la base visée.

**Ce qui existe déjà le permet** :

- la session est une **session d'instance** : pour une identité fédérée (EduConnect, ENT), le
  cookie ne porte que le fournisseur et l'identifiant de la personne, sans base
  (`instance_session.py`) ;
- la base est **choisie à chaque requête** (en-tête `X-Skolastix-Database`), et `current_db_user`
  y retrouve l'utilisateur et relit ses droits. Avec le même cookie, la PWA interroge la base du
  collège puis celle du lycée ;
- seul un **compte local** est scellé sur sa base (`db_slug`) ; les familles passeront par
  EduConnect.

**Les notifications, sans index central** :

1. à la connexion, la PWA obtient la liste des établissements de la personne (attributs de
   l'identité nationale croisés avec la table **établissements** du catalogue, lot 3) ;
2. le navigateur fournit **un seul abonnement** (une adresse chez le service de notification et
   des clés de chiffrement) ;
3. la PWA envoie ce même abonnement **à chacune de ses bases**, qui le range auprès de son
   utilisateur ;
4. chaque base **envoie elle-même** ses notifications, avec le nom de l'établissement et la base
   pour qu'un clic ouvre le bon contexte.

Conséquences techniques :

- **une seule paire de clés d'envoi (VAPID) pour toute l'instance**, partagée par toutes les
  cellules : un abonnement est lié à la clé publique donnée au moment de s'abonner ;
- **cycle de vie** : une réponse 404 ou 410 du service de notification fait supprimer l'abonnement
  par la base ; un renouvellement par le navigateur (`pushsubscriptionchange`) est renvoyé par le
  *service worker* à toutes les bases qu'il garde en mémoire locale ;
- **envoi hors des requêtes** : une file d'envoi dans chaque base, vidée par un processus de la
  cellule, sur le modèle de l'exécuteur des calculs ; le pic du matin ne doit pas ralentir le site ;
- **confidentialité** : contenu chiffré de bout en bout (le service de notification ne voit que
  l'adresse et la taille), message minimal, jamais le motif d'une absence ;
- **point d'attention** : une identité inconnue d'une base y est aujourd'hui **créée à la volée,
  sans droits** (`current_db_user`). La PWA ne doit interroger que les bases tirées de l'identité,
  sinon chaque essai laisse un utilisateur vide dans une base.

**L'adresse est celle du gestionnaire, jamais celle d'une base.** Avec une base par année, une
adresse liée à la base obligerait à reconfigurer l'application à chaque rentrée. C'est ce que
PRONOTE impose aux familles : son application mobile gère bien plusieurs comptes, y compris dans
plusieurs établissements (menu « Gestion des comptes », ajout par QR code), mais les guides
académiques conseillent, à chaque nouvelle année, de supprimer l'accès de l'année précédente
avant d'ajouter le nouveau. Chez nous, le catalogue fait correspondre l'adresse (ou l'UAI) à la
base de l'année en service : rien à refaire à la rentrée.

Ces notifications viennent après l'emploi du temps quotidien et sa diffusion (étapes 3 et 4 de la
réflexion citée en tête) ; seul le routage du lot 4 doit en tenir compte dès maintenant.

## 4. Le coût fixe d'une base, chiffré

- **Objets** : 109 tables déclarées (hors tables d'association), soit de l'ordre de 400 à 600
  relations par base avec les index et séquences. Pour 10 000 bases : ~5 millions de relations,
  plus de 10 millions de fichiers (chaque relation a son fichier principal, et souvent sa carte
  d'espace libre et de visibilité).
- **Disque** : une base PostgreSQL vide pèse de l'ordre de 7 à 8 Mo de catalogue (à mesurer avec
  notre schéma) ; s'y ajoutent les données, 5 à 50 Mo par établissement. Ordre de grandeur : 100 à
  500 Go pour 10 000 bases, tenable sur un seul serveur NVMe.
- **Autovacuum** : le lanceur visite chaque base une fois par `autovacuum_naptime` ; avec
  10 000 bases et la valeur par défaut (60 s), il démarre un worker toutes les ~6 ms, même au repos.
- **Connexions** : une connexion PostgreSQL est liée à **une** base ; PgBouncer tient un pool par
  couple (base, utilisateur). Avec 10 000 bases, il ne mutualise presque rien sans réglage.
- **Sauvegarde** : `pg_basebackup` et la restauration complète sont proportionnels au nombre de
  fichiers autant qu'au volume.

Ces chiffres sont des estimations, à doubler pendant la préparation de la rentrée (§3.5) : **le
lot 0 les mesure** sur notre schéma avant toute décision de taille de cellule.

## 5. Écart avec l'existant

| Recommandation | État de Skolastix (23 décembre 2026) | Verdict |
|---|---|---|
| Calculs hors des workers web | Exécuteur unique par instance, état en base par `UPDATE … WHERE` conditionnel, service à part, un processus par place de calcul (architecture §9.J) ; calcul dans le navigateur par défaut, et refus d'un calcul serveur forgé en mode client (§26.H) | ✅ Fait, sans Redis ni Celery |
| Plusieurs workers web | Possible avec `server_executor: separate` ; mise à niveau des bases sous verrou (§9.J) | ✅ Fait, sur une machine |
| Session partagée entre workers et serveurs | Cookie signé sans état (`itsdangerous`, équivalent d'un JWT HS256) ; l'utilisateur est relu dans la base à chaque requête (`current_db_user`) : une désactivation vaut aussitôt (§17.D) | ✅ Fait |
| Cache Redis | Retiré par la réflexion elle-même ; TanStack Query côté navigateur (§15.B) | ✅ Inutile |
| Écriture du résultat par différence et en lot | Une transaction ; affectation des attributs ORM ligne à ligne (`course_placement_common.py::write_back_course_placement_assignments`), l'ORM n'émettant d'`UPDATE` que pour les valeurs réellement changées | 🟡 Probablement suffisant (quelques milliers de cours) : à mesurer (lot 6) |
| Code asynchrone | SQLAlchemy synchrone, routes en `def` exécutées dans le pool de threads | 🟡 Pas de réécriture ; vérifier qu'aucune route `async def` n'appelle la base (lot 6) |
| PgBouncer | Absent ; `psycopg` 3, qui prépare les requêtes répétées (incompatible avec le *transaction pooling* sans réglage) | 🔴 Lot 1 |
| Connexions bornées | `db_registry.engine_for` : un moteur par base touchée, `pool_size=5` (+10 de débordement par défaut), **jamais libéré** | 🔴 Lot 1 |
| Démarrage | `main.py` appelle `ensure_database_ready` sur **toutes** les bases, sous un verrou d'instance unique (`_instance_upgrade_lock`) ; `resolve_database` le fait déjà à la demande | 🔴 Lot 2 |
| Listes de bases d'une identité | `databases_for_identity` (identité fédérée) et `administrable_databases` (admin non super-admin) ouvrent une session **par base** (`instance_admin.py`) ; `known_slugs()` crée et détruit un moteur de maintenance à chaque appel | 🔴 Lot 3 |
| Table de routage établissement → serveur | « Aucun registre à maintenir » : bases découvertes par préfixe (§16) | 🔴 Lot 3 et 4 |
| Années archivées | Une base par année, sans état ni stockage à part : une année passée reste une base comme une autre | 🔴 Lot 8 |
| Exécuteur avec plusieurs machines | Unicité par verrou de fichier local, canal par socket Unix : correct sur une machine ; deux machines devant les mêmes bases ne lanceraient jamais deux fois un calcul (prise en charge conditionnelle en base), mais « Arrêter » et la progression pourraient arriver sur la mauvaise | 🟡 Lot 5 (une cellule = une machine) |
| Base partagée, schéma par établissement, UUID | — | ❌ Écartés (§3, §7) |
| Réplicas en lecture | — | ⏸ Pas au départ ; à réévaluer avec l'emploi du temps quotidien (§3.1, §7) |

## 6. Les lots

Chaque lot se termine par ses tests, et met à jour au passage la section concernée
d'`architecture.md` si un mécanisme change ; le lot 9 fait la passe d'ensemble et clôt le chantier.

### Lot 0 : mesurer avant de décider

- Script de banc d'essai (`backend/scripts/bench_many_databases.py`, PostgreSQL uniquement) : crée
  une base modèle à notre schéma (une base vide de production, `init_db.py`), puis N bases par
  `CREATE DATABASE … TEMPLATE` (100, 1 000, 2 000, 5 000, 10 000, 20 000, 25 000 : la pointe de la
  préparation de rentrée, §3.5), avec un préfixe dédié qui ne se mélange pas aux vraies bases, et
  un nettoyage.
- Relever, pour chaque N : taille disque totale et par base, nombre de fichiers, temps de création
  d'une base, CPU et activité de l'autovacuum au repos (`pg_stat_activity`, `pg_stat_database`),
  mémoire d'une connexion, durée de `pg_basebackup` et de `pg_dump` d'une base, durée du démarrage
  actuel de Skolastix (boucle de `main.py`) et de `known_slugs()`.
- **Fini quand** : un tableau de résultats est ajouté à ce document (§9), et une taille de cellule
  est proposée.

### Lot 1 : connexions bornées

- `db_registry` : cache **LRU** des moteurs (nombre maximal et délai d'inactivité réglables), qui
  libère (`dispose`) les moindrement utilisés ; `pool_size` et `max_overflow` réglables, petits par
  défaut ; `pool_pre_ping`. Le moteur de maintenance de `known_slugs()` est gardé au lieu d'être
  recréé à chaque appel.
- Mode PgBouncer (`database.pooler: pgbouncer` dans `instance.yaml`) : `NullPool` côté application,
  `prepare_threshold=None` pour `psycopg` 3 (ou PgBouncer ≥ 1.21 avec `max_prepared_statements`).
  Audit des usages liés à une session PostgreSQL, incompatibles avec le *transaction pooling*
  (`SET` hors transaction, verrous consultatifs de session, `LISTEN`) — aucun repéré à ce jour.
- Exemple de configuration PgBouncer dans `deploy/` (`pool_mode = transaction`,
  `default_pool_size` petit, `max_db_connections`, `server_idle_timeout`).
- **Tests** : éviction LRU et libération des connexions ; aucune fuite après N requêtes sur M bases
  (compte des connexions dans `pg_stat_activity`) ; suite rejouée avec
  `SKOLASTIX_TEST_DB_BACKEND=postgres`.

### Lot 2 : mise à niveau des bases à la demande

- Retirer la boucle de démarrage de `main.py` (ou la limiter à une option, utile en mono-base) : la
  vérification à la demande existe déjà dans `resolve_database`.
- Remplacer le verrou d'instance unique par un **verrou par base** : la première requête sur une base
  en retard ne bloque plus les premières requêtes sur toutes les autres.
- Pendant la mise à niveau d'une base, ses requêtes répondent `503` avec `Retry-After` et un message
  clair, au lieu d'attendre indéfiniment.
- `python -m backend.app.core.modules sync --all` gagne `--parallel N` et un rapport de fin, pour les
  déploiements (mettre toutes les bases à niveau en dehors du chemin des requêtes).
- **Tests** : deux bases en retard, une seule en cours de mise à niveau, l'autre servie ; démarrage
  du site sans ouvrir aucune base ; `sync --all --parallel`.

### Lot 3 : le catalogue d'instance

C'est le vrai manque, et le seul changement de principe : on abandonne « aucun registre à
maintenir » (§16) au profit d'un **index** des bases, reconstructible, où chaque base reste la
source de vérité.

- Une base dédiée (`<préfixe>__catalog` sous PostgreSQL, exclue de la découverte ; un fichier sous
  SQLite), trois tables :
  - **bases** : slug, gestionnaire, année scolaire, état (`active`, `preparing` pour N+1,
    `maintenance`, `migrating`, `archived`, `cold` pour le stockage à froid), cellule, versions
    des modules, dates ;
  - **établissements** : UAI → base en service, une ligne par établissement (plusieurs UAI peuvent
    pointer vers la même base, par exemple une cité scolaire) ;
  - **administrateurs** : identité (fournisseur, sujet) → bases administrées, pour la console.
    Données minimales, pas de nom ni d'adresse : c'est une donnée personnelle (qui administre
    où), à déclarer comme telle.
- **Pas d'index « identité → bases » pour tous les utilisateurs.** Avec les élèves et les familles,
  il compterait 20 à 30 millions de lignes de données personnelles, à tenir à jour depuis chaque
  base. On n'en a pas besoin :
  - si l'on garde les sous-domaines (lot 4), la base est connue par l'adresse ; la reconnexion
    d'un gestionnaire à l'autre est silencieuse par EduConnect ou l'ENT ;
  - un menu « Mes établissements », et la future application des familles (§3.6), se construisent
    **à la connexion**, pour la personne qui a un compte dans plusieurs bases (un enseignant
    partagé entre deux collèges, un parent dont les enfants sont dans deux établissements), à
    partir des établissements que transmet l'identité nationale (établissement de l'élève ou des
    enfants pour EduConnect, établissements d'exercice pour la fédération des agents, attribut
    `FrEduRne` ; à vérifier sur les documents d'interface lors du raccordement), croisés avec la
    table **établissements**. La base reste la référence pour les droits : un établissement présent
    dans l'identité n'implique pas un compte dans la base ;
  - les **comptes locaux**, sans identité nationale, n'ont pas de liste : ils gardent l'adresse de
    leur base, sur laquelle ils sont scellés (§3.6) ;
  - sur une petite instance sans catalogue (version Windows), `databases_for_identity` garde son
    parcours des bases, acceptable pour quelques bases.
- Tenu à jour par la console (créer, dupliquer, préparer l'année suivante, archiver, supprimer une
  base), à la modification de l'UAI d'un établissement et à chaque changement d'appartenance au
  groupe « Admin ». Pas de transaction distribuée : en cas d'écart, la base fait foi, et une commande
  `catalog resync [--db | --all]` reconstruit l'index.
- `known_slugs`, `is_known_slug` et `administrable_databases` lisent le catalogue : **une requête au
  lieu d'une session par base**.
- **Tests** : catalogue cohérent après chaque opération de la console et chaque changement
  d'administrateur ou d'UAI ; `resync` reconstruit un catalogue effacé ; console avec 1 000 bases
  sans ouvrir aucune base ; résolution UAI → base.

### Lot 4 : cellules et routage

- **Le routage par en-tête reste le mécanisme de base, y compris en cellules** : en-tête
  `X-Skolastix-Database` (et cookie `skolastix_db`), l'existant. Il sert l'instance simple, la
  version Windows, et surtout l'**origine unique** dont a besoin une application pour les familles
  (§3.6). Le proxy d'entrée route donc **sur l'en-tête** vers la bonne cellule, et pas seulement
  sur le nom d'hôte.
- **Le sous-domaine est un complément facultatif** (`routing: header | header+subdomain`) : une
  adresse par **gestionnaire**, jamais par base (`<gestionnaire>.skolastix.app`, DNS wildcard,
  certificat wildcard par défi DNS), pour les personnels qui préfèrent une adresse à eux. Le
  catalogue la fait correspondre à la base de l'année en service. Son intérêt est à confirmer : il
  n'est plus nécessaire au routage.
- Le catalogue (lot 3) devient **central**, seul composant commun à toutes les cellules ; il génère
  les tables de routage du proxy (`map` nginx ou équivalent Caddy : base → cellule, et gestionnaire
  → base en service), rechargées à chaud.
- **Session** : le cookie d'instance actuel, posé sur l'origine unique, vaut pour toutes les bases
  et toutes les cellules ; les cellules partagent donc la clé de signature des sessions (§8,
  décision 3). En mode sous-domaine, la base est connue par l'adresse et le champ « base » du
  formulaire de connexion locale disparaît (§17.F).
- **Déplacement d'une base entre cellules** (`move_database`) : état `migrating` (écritures refusées,
  lecture possible), `pg_dump -Fc | pg_restore` vers le serveur cible, vérification, bascule dans le
  catalogue et le proxy, suppression différée de l'ancienne copie. Coupure en écriture de quelques
  secondes à quelques dizaines de secondes, sans aucune réécriture d'identifiant.
- **Tests** : routage par en-tête vers deux cellules depuis une même origine, avec le même cookie ;
  routage par sous-domaine (Playwright avec un hôte de test) ; changement d'année sans changement
  d'adresse ; déplacement d'une base de démonstration entre deux serveurs PostgreSQL locaux, refus
  d'écriture pendant `migrating`.

### Lot 5 : exécuteur des calculs et machines multiples

- Règle documentée et vérifiée au démarrage : **une cellule = une machine** pour le site et son
  exécuteur ; les bases d'une cellule ne sont servies que par elle.
- Si un jour plusieurs machines devaient servir les mêmes bases : canal de l'exécuteur en TCP
  authentifié, ou ordres « Arrêter » passés par la ligne `exclusive_mode_state` (hors périmètre tant
  que les cellules suffisent).
- Limiteur de débit de la connexion (aujourd'hui par processus, §24) : le passer en base ou le
  laisser à fail2ban, à trancher.
- **Tests** : démarrage refusé si une base du catalogue est attribuée à une autre cellule.

### Lot 6 : chemins chauds et essai de charge

- Audit des routes `async def` (`auth_endpoints.py`, `instance_endpoints.py`, middlewares) : aucune
  ne doit appeler la base ou un autre code bloquant sans `to_thread`.
- Mesure de l'écriture du résultat du solveur sur un gros établissement : nombre d'`UPDATE` émis,
  durée du verrou ; passage à un `UPDATE` groupé seulement si la mesure le justifie.
- Index : vérifier ceux des colonnes de filtre fréquentes (`school_id`, clés de relation des cours).
- Essai de charge d'une cellule (k6 ou Locust) : N éditeurs simulés (glisser-déposer, saisie,
  envoi d'un résultat de calcul client) ; chiffres reportés dans ce document et dans le guide
  super-admin. Quand l'emploi du temps quotidien existera, l'essai ajoutera le pic du matin :
  consultations massives des séances de la journée et de la semaine (§3.1).
- **Fini quand** : le dimensionnement d'une cellule (vCPU, RAM, disque) est appuyé sur une mesure.

### Lot 7 : exploitation PostgreSQL

- Réglages adaptés à beaucoup de bases : `autovacuum_naptime` relevé, `autovacuum_max_workers`,
  `max_connections` bas (PgBouncer devant), `shared_buffers` ~25 % de la RAM, `max_wal_size`,
  `checkpoint_completion_target = 0.9` ; exemple commenté dans `deploy/`.
- Sauvegardes : sauvegarde physique continue par serveur (pgBackRest ou Barman, restauration à un
  instant donné) **et** `pg_dump` par base pour restaurer un seul client.
- Serveur de secours en réplication continue, avec procédure de bascule écrite et testée (pas de
  réplicas en lecture au départ, §7).
- Supervision : taux de lecture en cache, attente dans PgBouncer, durée de l'autovacuum, nombre de
  connexions par base.

### Lot 8 : années archivées et stockage à froid

- **Préparer l'année suivante**, côté instance : copie de la base N en N+1 par
  `pg_dump -Fc | pg_restore` (un `CREATE DATABASE … TEMPLATE` exige qu'aucune connexion n'ouvre la
  base source, impossible sur une base en service), entrée `preparing` dans le catalogue. La purge
  de ce qui ne passe pas l'année relève du fonctionnel (voir la réflexion sur les années, §3).
- **Archiver une année** : état `archived` dans le catalogue, base en lecture seule
  (`ALTER DATABASE … SET default_transaction_read_only = on`, et refus des écritures côté
  application), toujours consultable.
- **Stockage à froid** : après une durée réglable, `pg_dump -Fc` vers un stockage objet (compatible
  S3), vérification de la sauvegarde, `DROP DATABASE`, état `cold`. Restauration à la demande depuis
  la console, en lecture seule.
- **Effacement** au terme de la durée de conservation : suppression de la sauvegarde, trace dans le
  catalogue.
- **Tests** : copie N → N+1 pendant que N reçoit des écritures ; écriture refusée sur une base
  archivée ; aller-retour vers le stockage à froid sur une base de démonstration (stockage objet
  simulé par un dossier local).

### Lot 9 : mise à jour du corpus et clôture

- **`spec.md`** : section « Hébergement » (aujourd'hui « une instance sert un ou plusieurs
  établissements (une base par établissement) ») — cellules, adresse par gestionnaire stable d'une
  année sur l'autre, application unique pour qui relève de plusieurs établissements, règle fonctionnelle du déplacement d'une base (écritures suspendues quelques
  secondes), décision « une base par gestionnaire et par année » et ce qu'elle garantit
  (étanchéité, effacement), cycle de vie d'une année (en service, préparation, archivée, à froid,
  effacée).
- **`architecture.md`** :
  - §16 (et §16.A, §16.B) : catalogue d'instance à la place de la découverte seule, cache LRU des
    moteurs, routage par en-tête vers les cellules, sous-domaines facultatifs ;
  - §3.C : nouvelles clés de la section `database` (pool, `pooler`) ;
  - §9.J : verrou de mise à niveau par base, une cellule = une machine pour l'exécuteur ;
  - §17.D et §17.F : cookie d'instance sur l'origine unique, clé de signature partagée entre
    cellules, connexion en mode sous-domaine si on le garde ;
  - §27.C : corriger « un seul worker (l'état des résolutions vit en mémoire du process) », devenu
    faux depuis §9.J ; PgBouncer, réglages PostgreSQL ; nouvelle sous-section sur les cellules et le
    déplacement d'une base ;
  - §29.H : rappeler la raison supplémentaire du refus des UUID (§3.3 ci-dessus).
- **`user_doc/superadmin_doc.md`** (jamais `site/guide/`, généré) : PgBouncer, `sync --all
  --parallel`, catalogue et `catalog resync`, cellules, `move_database`, archivage et stockage à
  froid, dimensionnement mesuré.
- **`instance.example.yaml`** : nouvelles clés commentées.
- **`roadmap.md`** : le chantier et son état.
- **`AGENTS.md`** : déplacer le lien de ce document vers la liste des archives.
- Ce document passe dans `specs/archive/` avec un statut « terminé » et la liste des sections mises
  à jour.

## 7. Ce qu'on ne fait pas, et pourquoi

- **Base partagée avec `tenant_id`, Row-Level Security** : perte de l'étanchéité par construction,
  des modules par base et du cycle de vie simple d'un client (§3.2).
- **Schéma par établissement** : les inconvénients des deux approches (§3.2).
- **UUID ou identifiants Snowflake** : sans objet avec une base par client (§3.3).
- **Redis** (cache ou sessions) : sessions déjà sans état, file des calculs déjà en base.
- **Celery, ARQ** : l'exécuteur des calculs remplit ce rôle (architecture §9.J).
- **Réécriture asynchrone (asyncpg)** : le pool de threads suffit à cette charge ; seul l'audit du
  lot 6 est utile.
- **Réplicas en lecture, pour l'instant** (option 3 de l'ancien document) : tant que la charge est
  celle du modèle annuel, le goulot serait l'écriture, et le décalage de réplication compliquerait
  l'édition ; un serveur de secours suffit (lot 7). **Décision à revoir** avec l'emploi du temps
  quotidien et sa diffusion, où les lectures domineront : le routage décrit par l'ancien document
  (lectures vers les réplicas, écritures vers le primaire, comme Odoo 19) serait alors à comparer à
  un cache des emplois du temps par classe et par semaine.
- **Une PWA par établissement** : plus simple à router (sous-domaine seul), mais elle reporte la
  complexité sur les familles. Un parent avec un enfant au collège et un au lycée installerait deux
  applications, se connecterait deux fois (sur iPhone, chaque PWA a son propre stockage), sans vue
  d'ensemble ni fil unique ; chaque changement d'établissement imposerait une nouvelle
  installation. Les familles connaissent au contraire une application unique à plusieurs comptes
  (PRONOTE). L'origine unique coûte peu : la session d'instance et le choix de la base par requête
  existent déjà (§3.6).
- **Un index de toutes les identités** dans le catalogue : volume et données personnelles hors de
  proportion ; l'adresse et les attributs de l'identité nationale suffisent (lot 3).
- **Une paire de VM par établissement** : coût et maintenance démesurés ; d'où les cellules.

## 8. Décisions à prendre

1. **Taille d'une cellule** : après le lot 0.
2. **Catalogue central ou par cellule** : central proposé (simple, petit), à doubler par une copie
   de secours ; par cellule si l'on veut qu'aucune panne ne touche toutes les cellules à la fois.
3. **Cookie de session** : tranché de fait par l'origine unique (§3.6) — le cookie d'instance,
   valable pour toutes les bases et toutes les cellules, qui partagent sa clé de signature. Reste à
   décider, si le sous-domaine est gardé pour les personnels, s'il y a un cookie par sous-domaine
   (reconnexion silencieuse par OIDC) ou un cookie sur le domaine parent.
4. **Garder ou non les sous-domaines** (lot 4) : ils ne sont plus nécessaires au routage.
5. **Catalogue en SQLite** : nécessaire pour garder un seul code, ou mode `header` sans catalogue
   pour les petites instances et la version Windows.
6. **Limiteur de débit de la connexion** : en base, ou fail2ban seul (lot 5).
7. **Durées de conservation** : combien d'années restent en ligne en lecture seule, après combien de
   temps une année passe au stockage à froid, et quand elle est effacée (RGPD) (lot 8).

### Sources (application PRONOTE, §3.6 et §7)

- [Guide PRONOTE pour les parents, collège Marie-Curie, académie de Bordeaux](https://webetab.ac-bordeaux.fr/college-marie-curie/fileadmin/0400033U/fichiers_publics/-IMAGES/DIVERS/Marie_des_Landes/Guide_Pronote_pour_les_parents_compressed__1_.pdf) : gestion des comptes, ajout par QR code.
- [Aide-mémoire Espace Parents PRONOTE, académie de Versailles](https://clg-petitsponts-clamart.ac-versailles.fr/IMG/pdf/aide-memoire-espace-parents-pronote-fr-2023.pdf) : QR code généré depuis l'espace web.
- [Installer PRONOTE sur mobile 2026, académie de La Réunion](https://etab.ac-reunion.fr/clg-les-aigrettes/wp-content/uploads/sites/96/2026/06/Installer-Pronote-sur-Mobile-2026.pdf) : supprimer l'accès de l'année précédente avant d'ajouter le nouveau.

Non vérifié : si l'application PRONOTE réunit plusieurs comptes dans une même vue, ou ne propose
qu'un sélecteur.

## 9. Avancement

| Lot | État |
|---|---|
| 0 — Mesurer | à faire |
| 1 — Connexions bornées | à faire |
| 2 — Mise à niveau à la demande | à faire |
| 3 — Catalogue d'instance | à faire |
| 4 — Cellules et routage | à faire |
| 5 — Exécuteur et machines multiples | à faire |
| 6 — Chemins chauds, essai de charge | à faire |
| 7 — Exploitation PostgreSQL | à faire |
| 8 — Années archivées, stockage à froid | à faire |
| 9 — Corpus et clôture | à faire |
