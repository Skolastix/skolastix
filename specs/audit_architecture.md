# Audit d'architecture de Skolastix

*Audit du 2026-12-29, branche `005-improve-ui`, commit `3a4019f`. Document de travail : une fois
les décisions prises, les restes à faire rejoignent [`roadmap.md`](roadmap.md), les règles durables
[`architecture.md`](architecture.md), et ce document part dans [`archive/`](archive/).
Maquettes : [`audit_architecture/`](audit_architecture/).*

## 0. Périmètre et méthode

**Six axes, demandés par le porteur du projet :**

1. la séparation entre frontend et backend ;
2. la modularité ;
3. la généricité et la mutualisation, front et back, **hors** widget des grilles horaires ;
4. la performance et le passage à l'échelle du frontend ;
5. la performance et le passage à l'échelle du backend ;
6. la sécurité.

**Comment.** Chaque axe a été confié à un agent d'audit distinct, avec la même consigne : lire le
code, **mesurer** quand c'est possible, ne rien affirmer sans preuve (fichier et ligne), séparer le
vérifié du supposé. Les constats les plus graves ont ensuite été **revérifiés à la main** dans le
code avant d'entrer dans ce rapport (signalés « revérifié »).

Les mesures ont été prises :

- **côté serveur**, avec le vrai code de l'application monté en processus (`TestClient` de
  FastAPI), sur des **copies** de la base de démonstration (957 élèves, 827 cours, 89
  professeurs, 34 classes) ; le nombre de requêtes SQL est compté par un écouteur SQLAlchemy ;
- **côté navigateur**, sur le serveur de développement (Vue non minifié, donc 2 à 3 fois plus lent
  qu'en production) et par micro-bancs sous Node avec les données réelles extraites de l'API ;
- **par construction du frontend** (`vite build`, hors du dépôt) pour le poids des fichiers.

La machine (4 cœurs) était partagée entre les agents : les **temps** sont bruités (± 50 %), les
**nombres de requêtes** et les **tailles** sont exacts.

**Ce qui n'a pas été fait.** Aucune modification du code, aucune base réelle touchée, aucun appel
réseau sortant. Ni `pip-audit` ni `npm audit` (ils demandent le réseau) : c'est l'objet de la vague 0 bis du
plan d'action. Aucune instance déployée
n'a été observée : les comportements « en production » sont déduits de la configuration livrée
(`deploy/`, `backend/app/core/spa.py`) et reproduits localement.

**Ordres de grandeur du code audité** (hors code tiers `vendor/` du moteur Rust) :

| Partie | Volume |
|---|---|
| Backend Python (hors tests) | ≈ 52 000 lignes, 114 ressources exposées, 7 modules |
| Tests backend | ≈ 37 000 lignes, 1 900 fonctions de test |
| Frontend TypeScript et Vue (hors tests) | ≈ 47 000 lignes |
| Tests frontend | 112 fichiers (≈ 10 000 lignes), 11 fichiers de bout en bout (Playwright) |
| Moteur Rust (cœur, liaisons Python et WASM) | ≈ 9 700 lignes |
| `ui.json` (écrans déclaratifs) | ≈ 4 300 lignes |
| Documentation d'architecture | 9 800 lignes (`architecture.md`) |

## 1. Synthèse

### 1.1 Le verdict en une phrase

**L'architecture est bonne, l'exécution n'est pas encore au niveau de l'ambition.** Le socle façon
Odoo (ORM générique, droits appliqués en SQL, modules réellement séparés, écrans déclaratifs) est
solide et rare pour un projet de cette taille. Mais trois catégories de défauts empêchent
aujourd'hui de le mettre entre les mains de nombreux établissements :

1. **deux failles de sécurité critiques** entre établissements, dans la console d'instance ;
2. **une brèche dans la règle d'intégrité** la plus importante du produit (« jamais de
   chevauchement strict enregistré ») ;
3. **des chemins chauds qui ne tiennent pas la charge**, même avec un seul utilisateur :
   20 s pour ouvrir la grille sur la base de démo, 10 000 requêtes SQL à chaque glisser-déposer,
   et environ 38 Mo pour la liste des cours dans un établissement qui a des photos.

Bonne nouvelle : le point 1 se corrige en un jour, le point 2 en environ une semaine (le résultat
d'un calcul navigateur sera protégé des écritures concurrentes et des moteurs périmés, mais son
contenu restera non revérifié, par choix : [SEP-1](#sep-1), point 5), et une grande partie du
point 3 en une à deux semaines (corrections de quelques lignes, mesurées).

### 1.2 Notes par axe

| Axe | Note | En bref |
|---|---|---|
| Séparation front / back | **3 / 5** | Contrat piloté par le back, droits jugés au serveur ; mais résultat du calcul navigateur enregistré sans verrou (revalidation du contenu écartée, SEP-1), contrat non typé, moteur de requêtes dupliqué au front |
| Modularité | **4 / 5** (back 4,5 ; front 3) | Zéro violation de dépendance au back, testée ; front sans garde-fou, métier « emploi du temps » dans le socle front |
| Généricité et mutualisation | **back 4 / 5, front 3 / 5** | 97 % des écrans déclaratifs, duplication faible (2 à 3 %) ; mais trois composants « fourre-tout » et l'API de liste ne comprend pas les domaines |
| Performance du front | **2,5 / 5** | Bon découpage du code et calcul hors thread ; mais tout est chargé en entier, réactivité profonde coûteuse |
| Performance du back | **2 / 5** | Exécuteur de calculs bien conçu ; mais N+1 massifs, clés étrangères non indexées, coût fixe par base |
| Sécurité | **2,5 / 5** (≈ 4 / 5 une fois les deux critiques fermés) | Socle sérieux (droits ORM, Argon2id, CSP, RPC en liste blanche) ; deux failles critiques de la console d'instance |

### 1.3 Les actions prioritaires

Les actions de la vague 0 et de la vague 0 bis, dans l'ordre du plan, puis les premières de la
vague 1. Le plan complet, avec **toutes** les recommandations, est le tableau de correspondance de
la [section 10](#plan-action).

| # | Action | Constat | Effort |
|---|---|---|---|
| 1 | **Calculer le score dans le Worker WASM en mode client** (priorité décidée le 2026-12-29) : plus aucune requête serveur pour le score à chaque glisser-déposer | [BACK-1](#back-1) | 1 à 2 jours |
| 2 | Lier l'identité locale à sa base dans la console d'instance (`is_db_admin`) | [SEC-1](#sec-1) | ½ jour |
| 3 | Valider le nom de base **avant** d'ouvrir une connexion, construire l'URL avec `URL.create` | [SEC-2](#sec-2) | ½ jour |
| 4 | Renvoyer le nom des enregistrements liés avec chaque ligne, puis supprimer la route `display_name`, qui laisse lire les noms de tous les élèves sans aucun droit | [SEC-4](#sec-4) | 3 à 4 jours |
| 5 | Restaurer une sauvegarde sous un rôle dédié à la base, dans une base temporaire | [SEC-3](#sec-3) | 3 jours |
| 6 | Fermer la SSRF, la redirection ouverte, la pulvérisation de mots de passe et les corps de requête sans plafond | [SEC-4](#sec-4) | 3 jours |
| 7 | Correctifs courts : `email_verified`, clé de démonstration, bombe ZIP, routes `async`, fuite par le temps, pile d'appels renvoyée au navigateur | [SEC-5](#sec-5), [BACK-8](#back-8), [MOD-4](#mod-4) | 2 à 3 jours |
| 8 | Étendre le mode exclusif (verrou avec bail) au calcul fait dans le navigateur, vérifier la version de son moteur (avec le bandeau de nouvelle version de SEP-3), permettre la reprise après fermeture, réserver le voile et l'arrêt à l'auteur du calcul | [SEP-1](#sep-1) | 6 jours |
| 9 | Remplacer les `new Function` par un évaluateur déclaratif (bloqués par la CSP de production) | [SEP-2](#sep-2) | 2 à 3 jours |
| 10 | Suppression avec impact en une seule transaction | [SEP-4](#sep-4) | 2 jours |
| 11 | Module inactif, erreur 500 des listes, plafond de `limit`, bogues de la section 1.4 | [MOD-1](#mod-1), [BACK-5](#back-5), [BACK-4](#back-4) | 2 jours |
| 12 | Auditer les dépendances vulnérables, verrouiller les dépendances Python (vague 0 bis) | [SEC-5](#sec-5) | 3 jours |
| 13 | Lancer les tests à chaque poussée (CI), ajouter des tests qui bornent le nombre de requêtes, les analyseurs statiques | [TRANS-1](#trans-1), [TRANS-2](#trans-2) | 3 jours |
| 14 | Indexer les clés étrangères (grille : 20,6 s → 3,8 s mesuré), régler SQLite | [BACK-3](#back-3), [BACK-7](#back-7) | 1 à 2 jours |
| 15 | Supprimer la copie complète des cours à chaque dépôt, retirer les `watch` profonds | [FRONT-2](#front-2), [FRONT-3](#front-3) | 1 jour |
| 16 | Sortir les photos des listes : colonne chargée à la demande, vignette servie par une adresse dédiée et mise en cache | [FRONT-7](#front-7) | 2 à 3 jours |
| 17 | Charger en lot les données du solveur, ramener le surcoût fixe de chaque requête à une dizaine de requêtes SQL | [BACK-1](#back-1), [BACK-8](#back-8) | 4 à 5 jours |

<a id="bogues"></a>
### 1.4 Bogues fonctionnels découverts en chemin

Ces défauts ont été trouvés par les mesures. Ce ne sont pas des choix d'architecture, mais des
bogues à corriger tels quels.

- **Expressions de l'interface inopérantes en production** : les règles `invisibleExpr`,
  `requiredExpr`, `readOnlyExpr` et `condition` des `ui.json` échouent sans bruit sous la CSP de
  production. Des champs devraient être masqués et ne le sont pas, et des actions devraient
  apparaître et n'apparaissent pas ([SEP-2](#sep-2)).
- **Erreur 500** sur les listes Professeurs et Classes pour un utilisateur du groupe
  « Consultation » ([BACK-5](#back-5)).
- **Module désactivé encore actif** : désactiver le module français dans une base interdit d'y
  créer un établissement, une matière ou un MEF, parce que ses contrôles s'appliquent toujours
  ([MOD-1](#mod-1)).
- **Suppression avec impact non atomique** : les cours sont retirés de la grille, puis la
  suppression peut échouer ([SEP-4](#sep-4)).
- **Dédoublonnage des séances jamais effectif** : le front lit `session.id`, le back renvoie
  `session_id` (`frontend/src/App.vue:1361`).
- **Tri d'une colonne many2one par identifiant**, pas par libellé (`GenericList.vue:2033-2040`).

Trois autres bogues, trouvés pendant la revue, sont rangés en vague 1 avec le constat qui les
porte :
- **Avertissement d'une opération irréversible sans couleur d'alerte** : la classe
  `wizard-danger-text` de `grid_settings.py` n'est définie par aucune feuille de style
  ([SEP-6](#sep-6), point 2).
- **Code de période unique pour toute la base**, alors que l'écran propose `P1`, `P2`… pour chaque
  type et chaque établissement (bogue probable, à confirmer par un essai), avec une sauvegarde du
  calendrier non atomique ([GEN-6](#gen-6), point 1).
- **Largeur des colonnes mesurée avec une police qui n'est plus chargée** (`App.vue:1494`,
  « Outfit » au lieu d'Inter) ([SEC-5](#sec-5), point 4).

## 2. L'architecture telle qu'elle est

Schéma de ce qui **existe réellement**. Les points rouges signalent les constats majeurs.

```mermaid
flowchart LR
  subgraph NAV["Navigateur"]
    SHELL["App.vue (contrôleur d'écran)<br/>GenericList / GenericForm / GenericPivot"]
    MODF["modules front<br/>timetable_base, timetable_solver, llm_base"]
    WK["Web Workers<br/>moteur Rust compilé en WASM"]
    SW["Service worker<br/>(cache des fichiers)"]
  end
  subgraph SRV["Serveur (1 worker uvicorn par défaut)"]
    MW["Middlewares<br/>Origin, en-têtes, taille"]
    UI["/api/ui<br/>menus, schéma OpenAPI traduit, modules actifs"]
    GEN["/api/generic/*<br/>CRUD, RPC en liste blanche, onchange, import/export"]
    SPEC["Routes métier<br/>/api/timetable, /api/solver, /api/llm, PDF"]
    CONS["/api/instance/admin<br/>console d'instance"]
    ORM["CRUDMixin + droits ORM<br/>@constrains (dont chevauchements)"]
    EXE["Exécuteur de calculs<br/>processus séparés, file en base"]
  end
  subgraph DATA["Données"]
    DB1[("base établissement A")]
    DB2[("base établissement B")]
  end
  SHELL -- "chargement intégral des collections<br/>par pages de 500" --> GEN
  SHELL --> UI
  MODF --> SPEC
  WK -- "GET problem / POST result" --> SPEC
  GEN --> ORM --> DB1
  SPEC --> ORM
  SPEC -- "write_back direct<br/>(sans @constrains)" --> DB1
  EXE --> DB1
  CONS -- "backup / restore / delete" --> DB2
  classDef warn fill:#fde2e1,stroke:#b42318,color:#000;
  class CONS,WK warn
```

**Ce qui fait la force du projet** (et qu'il faut préserver dans toutes les corrections) :

- **Le back publie données et métadonnées** : schéma OpenAPI filtré par modules actifs et traduit,
  `ui.json` assemblés par module, actions disponibles. Le front les rend de façon générique :
  88 panneaux génériques sur 101, 62 écrans sur 64 entièrement déclaratifs, 25 assistants sur 25
  rendus par `GenericWizard`.
- **Les droits sont appliqués à toute lecture de l'ORM**, en SQL (`with_loader_criteria` dans
  `core/system_mode.py`), et l'écriture est contrôlée enregistrement par enregistrement.
- **Le moteur de calcul a une seule source** : le même cœur Rust sert au serveur (PyO3) et au
  navigateur (WASM), et le problème est toujours construit par le serveur.
- **Les modules sont réellement séparés au back** : le graphe des imports correspond exactement aux
  dépendances déclarées, et c'est testé.

## 3. Séparation front / back — 3 / 5

### Points forts

- Une API générique produit 16 routes par ressource (`backend/app/core/api/generic.py:893-1079`) :
  1 740 couples route × méthode, contre **56 routes spécifiques** seulement.
- Méthodes appelables refusées par défaut : seules les 42 méthodes décorées `@requires_access`
  sont appelables, et jamais une méthode `_privée` (`generic.py:662-695`).
- **Les conflits de placement d'un déplacement manuel sont détectés par le serveur seul** (le
  résultat d'un calcul fait dans le navigateur, lui, n'est pas revérifié, voir [SEP-1](#sep-1)) :
  `Course.validate_placement_conflicts` est un `@constrains`
  (`timetable_base/models/course.py:1001-1059`). Le front se contente d'afficher la liste
  `conflicts` renvoyée.
- Les erreurs métier sont centralisées et traduites (`core/error_handlers.py`).
- Le couplage entre modules front et back est propre : `GET /api/ui/modules` annonce les modules
  actifs, et le front ne télécharge que ceux-là (`frontend/src/modules/registry.ts:204-273`).
- Un test vérifie que chaque champ et chaque colonne cités par un `ui.json` existe
  (`backend/tests/test_ui_json.py`).

### Constats

<a id="sep-1"></a>
#### SEP-1 — Critique : le résultat d'un calcul fait dans le navigateur est enregistré sans verrou ni revalidation (revérifié)

**Le chemin.** En mode client (le mode par défaut), le navigateur reçoit le problème, calcule,
puis renvoie la solution par `POST /api/solver/{kind}/result`
(`timetable_solver/solver_routes.py:186-225`). Le serveur reçoit un `body: dict` libre, dont
`schedule`, `id_by_index` et `course_ids`, tous fournis par le client. Il appelle ensuite
`write_back` puis `db.commit()`.

**Le trou.** `write_back` affecte directement les attributs, **sans passer par
`Course.update()`**, donc sans `@constrains`. La docstring le dit explicitement :
`course_placement_common.py:858-865`. Le seul garde-fou serveur est `PlacementScope`, qui
vérifie le périmètre (établissement, sélection) mais **pas les chevauchements**.

**Pourquoi le calcul serveur n'a pas ce problème.** Il écrit avec le même `write_back`, mais
deux garanties le protègent :

- **Le verrou du mode exclusif** (`core/exclusive_mode.py`). `claim_job` le pose avant toute
  lecture des données. Tant qu'il est posé, `_check_exclusive_mode` refuse toute écriture de
  données de planning (HTTP 423). Seule la session du calcul y échappe. Personne ne peut donc
  modifier les données entre leur lecture et l'écriture du résultat.
- **Le jeton d'écriture.** `exit_exclusive_mode_and_rotate_token` enregistre le résultat, lève
  le verrou et change le jeton dans **une seule transaction**. Un onglet resté sur l'ancienne
  grille voit sa prochaine écriture refusée (HTTP 409), et il recharge.

Le contenu écrit, lui, est sûr : il sort du moteur du serveur.

**Pourquoi le calcul navigateur l'a.** Aucune des deux garanties ne s'applique :

- **Pas de verrou.** `useClientSolve.ts::runSolve` passe seulement `loading` à vrai. Le voile
  de calcul ne bloque que l'onglet qui a lancé le calcul. Ni `GET /problem` ni `POST /result`
  ne touchent au verrou ou au jeton. C'est un choix documenté : `architecture.md`, § « mode
  client », dit « le calcul dans le navigateur ne prend aucun verrou », pour qu'un onglet fermé
  en plein calcul ne bloque personne.
- **Un contenu non fiable.** Le résultat vient du client.

**Ce que cela permet.**

- **Une modification concurrente.** Un autre utilisateur, ou le même dans un autre onglet,
  déplace un cours **pendant** le calcul. La solution, calculée sur l'ancien état, est écrite
  par-dessus et peut créer un chevauchement. C'est le cas le plus probable.
- **Une requête forgée** enregistre un chevauchement strict.
- **Un onglet resté sur une ancienne version du moteur WASM** envoie un résultat calculé avec
  d'anciennes règles.

C'est une violation directe de la contrainte transverse « Intégrité » d'`AGENTS.md`.

**Recommandation retenue** (décisions du 2026-12-29) : **un seul mécanisme d'intégrité pour les
deux chemins, le mode exclusif.** Le calcul navigateur prend le même verrou que le calcul
serveur. On réutilise ainsi tout le code existant : garde-fou `before_flush`, HTTP 423, jeton
d'écriture, transaction finale unique. Un bail en plus couvre le seul cas propre au navigateur,
l'onglet qui disparaît en plein calcul. Le bail est renouvelé toutes les **60 s**, échoit au bout
de **3 minutes** sans nouvelles, et son expiration est **paresseuse** (voir plus bas).

1. **Prendre le verrou avant de lire le problème.** Une nouvelle route, par exemple
   `POST /api/solver/{kind}/claim`, reprend la logique de `request_job` et de `claim_job`, dans
   le même `UPDATE` conditionnel : le travail passe « en cours » (`job_kind` vaut par exemple
   `client:COURSE_PLACEMENT`), le verrou est posé, et la route rend un **identifiant de bail**.
   Elle répond 423 si un calcul, serveur ou navigateur, est déjà en cours. `GET /problem` exige
   ensuite ce bail : le problème est lu verrou posé, comme côté serveur. `GET .../status`
   annonce aussi ce calcul (« en cours », sans progression, puisque celle-ci reste dans l'onglet
   qui calcule). Le repli existant `executor_channel.py::_status_from_base` sait déjà le lire en
   base. Un collègue qui ouvre l'application voit donc le bandeau « calcul en cours » (point 8).
2. **Vérifier la version du moteur dès la prise du verrou.** Le serveur (PyO3) et le navigateur
   (WASM) compilent le même cœur Rust, `klepsydrix_solver_core`. On y ajoute une version des
   règles, tenue à la main ou calculée à la construction, que les deux modules exposent. Le
   navigateur l'envoie avec sa demande de verrou. Si elle diffère de celle du serveur, celui-ci
   refuse **avant le calcul** (409, code `SOLVER_ENGINE_OUTDATED`) et le front propose de
   recharger la page (bandeau « nouvelle version » de [SEP-3](#sep-3), avancé en vague 0 avec ce
   point). Aucun calcul n'est
   perdu. Le navigateur la renvoie aussi avec le résultat, au cas où un déploiement aurait eu
   lieu pendant le calcul. C'est d'autant plus utile que le service worker de l'application
   installable peut garder un ancien moteur en cache longtemps.
3. **Un bail renouvelé, à expiration paresseuse.** Deux colonnes s'ajoutent à
   `exclusive_mode_state` : `lease_id` et `lease_expires_at`.
   - L'onglet renouvelle le bail toutes les 60 s, depuis le worker du calcul, entre deux paquets
     de 5 s. Il réessaie aussitôt quand le réseau revient (événement `online`).
   - Chaque renouvellement est **une seule petite écriture** : un `UPDATE` conditionnel de
     l'unique ligne de `exclusive_mode_state`, qui repousse l'échéance de 3 minutes à condition
     que le bail soit toujours celui de l'onglet. Le jeton d'écriture n'est pas touché. Il n'y a
     qu'un calcul à la fois par base, donc au plus un renouvellement par minute et par base. Pour
     comparer, le suivi d'un calcul serveur interroge `/status` toutes les 3 s.
   - L'expiration est paresseuse : un bail échu n'est repris que par quelqu'un qui en a besoin.
     Le garde-fou d'écriture et la prise d'un autre calcul le reprennent par un `UPDATE`
     conditionnel, avec `clear_exclusive_mode(outcome="interrupted")`. `/status`, lui, ne fait
     que le lire.
   - Un calcul serveur n'a pas de bail : l'exécuteur a déjà sa propre reprise (`recover_job`).
4. **Enregistrer le résultat comme le calcul serveur.** `POST /result` présente le bail.
   - S'il a été repris entre-temps, le serveur répond 409 sans rien écrire (code
     `SOLVE_LEASE_LOST`).
   - Sinon, il pose `db.info["bypass_exclusive_mode"]` et applique `write_back`. Il termine par
     `exit_exclusive_mode_and_rotate_token` dans **le même commit**. C'est exactement la fin de
     `_run_job_phases`.
   - Il garde l'identifiant du dernier bail terminé et son issue. Un renvoi du même résultat
     reçoit alors « déjà enregistré » au lieu d'un refus (cas 7 ci-dessous).
   - Le pipeline « Optimiser » enchaîne deux calculs (champ `next`). Il garde le même bail
     jusqu'au dernier, et ne rend le verrou qu'à la fin.
5. **Faire confiance au contenu reçu, pour le moment.** Revérifier les chevauchements au serveur
   serait peu coûteux. Mesuré sur une copie de la base de démo, le contrôle existant
   (`Course._resource_conflicts`, celui du glisser-déposer), appliqué cours par cours aux 507
   cours placés, fait 4 487 requêtes et prend **1,5 s**, une seule fois par calcul. Il a été
   écarté pour l'instant. Deux risques restent donc ouverts :
   - **une requête forgée** : un utilisateur connecté qui a le droit de modifier les cours peut
     enregistrer un chevauchement, mais seulement dans sa propre base ;
   - **un bogue du moteur WASM ou de la conversion du résultat**, qui serait enregistré sans
     bruit.

   L'onglet resté sur un ancien moteur, lui, est couvert par le point 2. Si l'on revient sur
   cette décision, le contrôle se branche dans `POST /result`, avant le commit (`rollback` et 409
   avec la liste `conflicts`, que le front sait déjà afficher).
6. **Rendre le verrou à l'arrêt, le suspendre à la fermeture.**
   - « Arrêter » enregistre déjà le meilleur résultat, ce qui rend le verrou (point 4).
   - Un échec ou un abandon le rend par `POST .../release`.
   - À la fermeture de la page, l'événement `pagehide` envoie par `navigator.sendBeacon` une
     demande qui **marque le bail comme échu tout de suite, sans le rendre**. Elle est minuscule
     et part sans problème, mais sa réception n'est pas garantie. Le premier qui a besoin de la
     grille la reprend aussitôt, sans attendre l'échéance de 3 minutes. Si personne ne l'a
     reprise, son auteur peut reprendre le calcul en rouvrant l'application (point 7).
   - Dans tous les autres cas, le bail échoit, et le premier qui a besoin de la base le reprend.

   **Confirmer avant de fermer l'onglet.** Aujourd'hui, fermer l'onglet par mégarde perd le
   calcul sans avertissement. La garde des modifications non enregistrées existe déjà
   (`composables/useUnsavedChanges.ts`, branchée sur `beforeunload`), mais elle ne connaît que
   les formulaires. Le calcul en cours s'y inscrit comme une source « non enregistrée » :
   `isDirty` vaut vrai tant que le calcul tourne. Le navigateur demande alors une confirmation à
   la fermeture, au rafraîchissement et au changement d'adresse. Trois limites :
   - **Le texte de la boîte est imposé par le navigateur** (« Quitter le site ? Les
     modifications pourraient ne pas être enregistrées »). Aucun navigateur ne permet d'écrire
     « calcul en cours ».
   - **La boîte n'est pas garantie partout.** Une fermeture du navigateur entier, un arrêt du
     système ou un navigateur sur téléphone peuvent passer outre.
   - **Si l'utilisateur confirme, le meilleur résultat n'est pas envoyé.** On ne peut pas
     l'envoyer pendant la fermeture : `sendBeacon` est limité à environ 64 Ko, et un résultat de
     calcul est bien plus gros. Mais il reste dans le navigateur, et le calcul peut reprendre à la
     réouverture (point 7).
7. **Reprendre le calcul après une fermeture.** Le calcul meurt avec son onglet : il tourne dans
   un Web Worker de la page. Pour s'approcher du calcul serveur, qui survit à la fermeture du
   navigateur, l'onglet sauvegarde son état dans le navigateur et peut le reprendre.
   - **Le moteur sait déjà repartir d'une solution fournie** (vérifié). La boucle de
     `workers/solver.worker.js` découpe le calcul en paquets de 5 s. Chaque paquet,
     `solve_course_placement_chunk(json, chunk_seconds)` (`klepsydrix_solver_wasm/src/lib.rs`),
     reçoit le `Schedule` complet laissé par le précédent, c'est-à-dire le problème et les
     placements trouvés, et repart de là. Reprendre revient à rentrer dans cette boucle avec le
     `Schedule` sauvegardé et le budget restant. Il faut seulement que le Worker accepte un
     `Schedule` déjà converti (sans `fromRaw`), et le temps écoulé, le meilleur score et le temps
     sans amélioration déjà atteints.
   - **Ce qui est sauvegardé**, dans **IndexedDB**, par base : le bail, la version du moteur,
     le domaine et ses paramètres (`course_ids`, gel souple, étape du pipeline « Optimiser »),
     `id_by_index`, le `Schedule` courant et les compteurs de la boucle. `localStorage` serait
     trop petit : le `Schedule` pèse **environ 1,1 Mo** sur la base de démo (problème mesuré du
     2026-12-29), au-delà de ce que `localStorage` accepte confortablement. Pour ne pas écrire
     1,1 Mo toutes les 5 s, la sauvegarde n'a lieu que quand le score s'améliore, et au plus
     toutes les 30 s. Une reprise perd donc au plus 30 s de calcul. La sauvegarde est effacée
     dès que le résultat est enregistré, refusé ou abandonné.
   - **Distinguer un onglet fermé d'un autre onglet ouvert.** L'onglet qui calcule tient un
     verrou du navigateur (Web Locks API, `navigator.locks`), au nom de la base. À l'ouverture,
     un nouvel onglet tente de le prendre sans attendre. S'il est tenu, le calcul vit dans un
     autre onglet du même navigateur : l'onglet affiche le bandeau (point 8). S'il est libre,
     l'onglet qui calculait est mort et la reprise peut être proposée tout de suite, sans
     attendre l'échéance du bail.
   - **À la réouverture,** ou au redémarrage du navigateur, puisqu'IndexedDB survit au
     redémarrage, l'application trouve la sauvegarde. Elle demande au serveur de reprendre le
     bail (`POST .../resume`, avec le bail et la version du moteur). Le serveur accepte si le
     bail est toujours celui-là (avec l'expiration paresseuse, c'est vrai tant que personne n'a
     écrit) et si la version du moteur n'a pas changé. Il rend alors un **nouvel identifiant de
     bail**, par un `UPDATE` conditionnel : si deux onglets tentent la reprise en même temps, un
     seul réussit. L'application propose ensuite :
     > **Votre calcul a été interrompu à 6 min 40 (onglet fermé).** Personne n'a modifié la
     > grille depuis. [Reprendre le calcul] [Abandonner]

     « Reprendre » réaffiche le voile et relance la boucle là où elle s'était arrêtée, comme en
     mode serveur. « Abandonner » rend le verrou et efface la sauvegarde.
   - **Quand la reprise est impossible,** l'application l'explique, rend le verrou s'il est
     encore à elle, et efface la sauvegarde :
     - quelqu'un a écrit ou lancé un calcul entre-temps : « Mme Martin a modifié la grille à
       14 h 07 ; le calcul ne peut pas reprendre », avec un bouton [Relancer] ;
     - la version du moteur a changé : « Une nouvelle version est disponible ; relancez le
       calcul » ;
     - aucune sauvegarde (autre ordinateur, autre navigateur, données du site effacées) : le
       calcul est perdu. Son auteur voit « Calcul interrompu », et le premier qui écrit reprend
       le bail.
8. **Le voile chez l'auteur seulement, un bandeau chez les autres, dans les deux modes**
   (décision du 2026-12-29, étendue au calcul serveur pour garder un seul comportement).
   - **Aujourd'hui, en mode serveur,** tout utilisateur qui ouvre l'application pendant un
     calcul voit le voile, avec la progression, et peut l'arrêter : `POST /api/timetable/stop`
     (`timetable_routes.py:43`) ne vérifie que le droit de modifier les cours. Un collègue peut
     donc arrêter le calcul d'un autre.
   - **Le voile, avec la progression et le bouton « Arrêter », n'apparaît que chez l'auteur du
     calcul.** En mode navigateur, c'est l'onglet qui calcule, et lui seul : le calcul vit dans ce
     Worker. En mode serveur, ce sont tous les onglets de l'auteur, puisque le calcul vit sur le
     serveur. `/status` indique pour cela si le calcul est celui de l'utilisateur courant : la
     ligne du verrou garde déjà l'identifiant de l'auteur (`job_requested_by`).
   - **Partout ailleurs, un bandeau, sans voile ni progression** : autres utilisateurs, et autres
     onglets de l'auteur en mode navigateur. Par exemple : « Calcul en cours, lancé par
     A. Dupont à 14 h 02 : la grille est en lecture seule jusqu'à la fin. » Rien ne bloque la
     lecture, que le serveur autorise pendant le calcul : on peut consulter un emploi du temps,
     imprimer ou exporter. Une écriture tentée reçoit le refus 423 qui existe déjà. Le bandeau
     interroge `/status` toutes les 30 à 60 s, sans progression, pour disparaître à la fin du
     calcul. Le changement de jeton d'écriture recharge alors les données, par le mécanisme
     existant (`write-token:stale`).
   - **Quand le bail est échu,** le bandeau devient : « Le calcul de A. Dupont ne donne plus de
     nouvelles depuis 4 min. » La première écriture demande une confirmation, puisqu'elle annulera
     ce calcul en reprenant le bail : le serveur répond d'abord 409 avec le code
     `SOLVE_LEASE_STALE`, et l'écriture repart avec la confirmation de l'utilisateur.
   - **Arrêter est réservé à l'auteur, avec un recours pour l'administrateur en mode serveur**
     (décision du 2026-12-29).
     - En mode navigateur, seul l'onglet qui calcule peut l'arrêter : aucune route ne permet à un
       autre de le faire. Le calcul s'arrête de toute façon quand son onglet disparaît.
     - En mode serveur, `/stop` accepte l'auteur du calcul et les membres du groupe « Admin » de
       la base (`access_control.py::user_has_group(db, "Admin")`, le même groupe que celui de la
       console d'instance). Il répond 403 à tout autre utilisateur. Le recours couvre le calcul
       de plusieurs heures lancé par quelqu'un qui est parti.
     - Pour l'administrateur, le bandeau porte alors un bouton « Arrêter le calcul de
       A. Dupont », avec une confirmation qui rappelle que le meilleur résultat trouvé sera
       enregistré, comme pour tout arrêt. L'auteur est prévenu par la notification de fin de
       calcul qui existe déjà (`executor.py::_notify_job_end`). Il faut y ajouter le nom de celui
       qui a arrêté le calcul, à garder dans la ligne du verrou.
   - **Plus tard, si on le souhaite :** rendre la grille et les formulaires réellement non
     modifiables pendant le calcul, par exemple en désactivant le glisser-déposer. Ce n'est pas
     indispensable, puisque le serveur refuse déjà les écritures.
9. **Documenter et migrer.** Réécrire le paragraphe du mode client dans `architecture.md`.
   `exclusive_mode_state` est une table du socle : ses deux colonnes demandent une migration des
   bases existantes. Ajouter les tests suivants :
   - une écriture concurrente pendant un calcul navigateur est refusée (423) ;
   - un bail échu mais non repris se renouvelle, et le résultat est enregistré ;
   - une écriture reprend un bail échu, et le résultat arrivé ensuite est refusé ;
   - un moteur d'une autre version est refusé à la prise du verrou ;
   - un résultat renvoyé deux fois reçoit « déjà enregistré » ;
   - un bail marqué échu à la fermeture est repris par la première écriture ;
   - une reprise est acceptée si personne n'a écrit, refusée sinon, et une seule de deux
     reprises simultanées réussit ;
   - côté front : la boucle du Worker reprise depuis un `Schedule` sauvegardé consomme le budget
     restant et pas le budget complet ;
   - `/stop` accepte l'auteur et un membre du groupe « Admin », et refuse (403) tout autre
     utilisateur, pour un calcul serveur ;
   - `/status` distingue le calcul de l'utilisateur courant de celui d'un autre, dans les deux
     modes ;
   - côté front : le voile n'apparaît que chez l'auteur, le bandeau partout ailleurs.

**Pourquoi une expiration paresseuse.** Avec une expiration stricte, le verrou serait perdu à
l'échéance, et un calcul serait jeté à la moindre coupure réseau un peu longue, même si personne
n'a rien fait pendant ce temps. Avec l'expiration paresseuse, **un bail échu reste à son titulaire
tant que personne n'a besoin de la base** :

- il n'est repris que si quelqu'un tente d'écrire ou de lancer un calcul ;
- l'onglet qui revient le renouvelle sans problème si personne ne l'a repris entre-temps ;
- c'est sûr : toute écriture concurrente commence forcément par reprendre le bail. Si l'onglet
  retrouve son bail, c'est que personne n'a écrit.

**Les cas possibles.** Exemple : un calcul de 10 minutes dans le navigateur. Le dernier
renouvellement réussi a lieu à 2 min 00, donc le bail échoit à **5 min 00**. Le réseau est coupé
de 2 min 30 à 6 min 06 : les renouvellements de 3, 4 et 5 minutes échouent, et l'onglet réessaie
dès le retour du réseau, à 6 min 06.

| # | Ce qui se passe | Résultat |
|---|---|---|
| 1 | Personne ne touche à la base entre 5 min 00 et 6 min 06 | À 6 min 06, l'onglet renouvelle son bail, qui est toujours à lui. À 10 min, le résultat est enregistré. **Rien de perdu.** |
| 2 | Une collègue tente d'écrire **avant** 5 min 00 | Refus 423, comme aujourd'hui. Le bail est encore valide. |
| 3 | Une collègue écrit **entre** 5 min 00 et 6 min 06 | Son écriture reprend le bail et passe. À 6 min 06, le renouvellement de l'onglet échoue (409, `SOLVE_LEASE_LOST`). L'onglet arrête aussitôt le calcul, sans attendre 10 min. Le résultat n'est pas enregistré, car il a été calculé sur un état qui a changé. **6 min de calcul perdues**, et l'onglet propose de relancer. |
| 4 | Une collègue lance un calcul entre 5 min 00 et 6 min 06 | Même chose que le cas 3 pour le premier onglet. Le calcul de la collègue démarre normalement. |
| 5 | Une collègue tente d'écrire **après** 6 min 06 | Refus 423 : le bail a été renouvelé. |
| 6 | Le réseau ne revient qu'**après** 10 min | L'onglet garde le résultat et réessaie de l'envoyer jusqu'au retour du réseau. On retombe ensuite sur le cas 1 ou le cas 3. Si l'onglet est fermé avant, le résultat reste sauvegardé dans le navigateur : son auteur pourra le reprendre et l'envoyer à la réouverture, si personne n'a écrit entre-temps (point 7). Personne n'est bloqué. |
| 7 | La coupure tombe **pendant** l'envoi du résultat : le serveur l'a enregistré, mais la réponse se perd | L'onglet réessaie et trouve un bail qui n'existe plus. Il ne doit pas croire à un refus : le serveur reconnaît l'identifiant du dernier bail terminé et répond « déjà enregistré » (point 4). Sans cela, l'utilisateur relancerait un calcul pour rien. |
| 8 | L'onglet est fermé pendant la coupure et ne revient jamais | Le verrou reste posé, mais il échoit 3 minutes après le dernier renouvellement. La première écriture ou le premier calcul de quelqu'un le reprend. Personne n'est bloqué plus de **3 minutes**, et moins si la demande envoyée à la fermeture est arrivée (point 6). Si son auteur rouvre l'application avant que quelqu'un écrive, il peut reprendre le calcul (point 7). |

**Ce que l'expiration paresseuse apporte en plus.**

- **La durée du bail ne joue plus que pour un onglet disparu.** Elle fixe combien de temps il
  bloque les autres : 3 minutes au plus. Elle ne fait jamais perdre un calcul tant que personne
  ne veut écrire.
- **Le ralentissement des onglets en arrière-plan devient sans danger.** Chrome peut ne
  réveiller les minuteries d'un onglet masqué qu'une fois par minute. Un renouvellement manqué
  ne coûte rien tant que personne n'écrit, et l'échéance de 3 minutes en laisse passer deux.
  Envoyer le renouvellement depuis le worker du calcul, entre deux paquets de 5 s, limite encore
  ce risque.

**Ce que l'on accepte.**

- **Les autres utilisateurs ne peuvent pas écrire** pendant tout le calcul navigateur, comme
  aujourd'hui pendant un calcul serveur. Ils peuvent toujours consulter. Le comportement devient
  le même dans les deux modes.
- **Un collègue ne peut plus arrêter le calcul d'un autre**, même en mode serveur, sauf
  l'administrateur de la base, en recours, pour un calcul serveur (point 8).
- **Un onglet disparu bloque les autres jusqu'à 3 minutes.**
- **Un calcul est perdu** si quelqu'un écrit pendant que son bail est échu (cas 3 et 4). Un poste
  mis en veille y est exposé comme une coupure réseau. Le verrou d'écran (`useScreenWakeLock`)
  rend ce cas rare.
- **Le contenu du résultat n'est pas revérifié** (point 5).
- **La reprise ne marche que dans le même navigateur, sur le même ordinateur.** Ailleurs, le Worker et sa sauvegarde n'existent pas.

**Alternative écartée : l'empreinte** (verrouillage optimiste). Le serveur relève une empreinte
des données au départ du calcul, laisse tout le monde écrire, et refuse le résultat si
l'empreinte a changé à l'arrivée. Elle ne bloque personne, mais elle a quatre défauts :

- Elle ajoute un **second mécanisme**, à moins de remplacer le mode exclusif aussi pour le calcul
  serveur.
- C'est **le calcul qui perd** : un calcul de 20 minutes est jeté pour une seule disponibilité
  corrigée entre-temps.
- Il faut **lister sans rien oublier tout ce que le calcul lit**, modules compris. Un oubli
  rouvre le trou sans bruit, alors que le verrou bloque tout par défaut.
- Elle a **un coût** : un hachage revient à relire le problème (environ 2,7 s), et un compteur de
  révisions est si grossier que la moindre écriture invalide le calcul.

![Maquette : écriture d'une collègue refusée pendant un calcul fait dans le navigateur](audit_architecture/fig-resultat.png)

L'affectation des salles calculée dans le navigateur est couverte de la même façon : même verrou,
et même choix de confiance pour son contenu (point 5). Reste une question indépendante du calcul :
`CourseClassroomRequirement` ne semble pas avoir de contrôle de double réservation propre lors
d'une saisie manuelle (non testé, **à vérifier** en vague 1). *Vérifié le 2026-12-30 :* le
contrôle manquait bien pour une salle ajoutée seule à un cours déjà placé ; il est ajouté (voir
`suivi_audit_architecture.md`, entrée 15).

<a id="sep-2"></a>
#### SEP-2 — Majeure : la CSP de production bloque toutes les expressions de l'interface (revérifié)

**Le conflit.** La politique de sécurité du contenu posée sur l'interface en production est
`script-src 'self' 'wasm-unsafe-eval'` (`backend/app/core/spa.py:39-41`), **sans**
`'unsafe-eval'`, ce qui est un bon choix de sécurité. Or le front évalue les expressions des
`ui.json` avec `new Function`, à 12 endroits :

- `frontend/src/utils/fieldExpressions.ts:24` ;
- `GenericForm.vue:369, 1148, 1161, 1184, 1828, 1920` ;
- `GenericList.vue:862, 877, 1634` ;
- `GenericPivot.vue:345` ;
- `Many2ManyOrderedList.vue:170`.

`new Function` est interdit par cette CSP. L'agent l'a reproduit dans Chromium avec la directive
exacte : `EvalError: Evaluating a string as JavaScript violates the following Content Security
Policy directive…`.

**Pourquoi personne ne l'a vu.** Les `catch` avalent l'erreur. Le serveur de développement Vite
ne pose pas de CSP, et les tests de bout en bout tournent sur lui
(`frontend/playwright.config.ts:18`, `baseURL: http://localhost:3000`).

**Conséquence.** Environ 38 expressions dans les `ui.json` :

- `invisible`, `required` et `readOnly` valent toujours faux ;
- les actions à `condition` sont toujours masquées.

Les données restent protégées là où le serveur duplique la règle, mais l'interface est fausse.

**À vérifier en premier** sur l'instance de démonstration, avec un champ à `invisibleExpr`.

**Recommandation.**

- Ne **pas** ajouter `'unsafe-eval'` à la CSP.
- Remplacer les expressions JavaScript par une forme déclarative, évaluée sans `eval`. Le front a
  déjà un évaluateur de domaines façon Odoo (`frontend/src/utils/domain.ts`), et le serveur a son
  équivalent (`compile_domain`) : `"invisible": [["kind", "=", "free"]]` suffit pour l'immense
  majorité des cas. Cela supprime au passage le JavaScript écrit dans les modèles Python
  (`course_classroom_requirement.py:27`, `constraint.py:341-351`).
- Ajouter un test de bout en bout sur le **bundle construit et servi par `spa.py`**.

<a id="sep-3"></a>
#### SEP-3 — Majeure : contrat d'API non typé, non versionné, déjà en dérive

- **Types front écrits à la main.** `frontend/src/types/index.ts` décrit une dizaine d'interfaces ;
  aucune n'est générée depuis l'OpenAPI. La dérive est mesurée : `Teacher.name` est déclaré
  obligatoire, mais n'existe pas dans le schéma de lecture ; il y a aussi le bogue
  `session.id` / `session_id` cité plus haut.
- **Le front compte 751 `any`**, dont 100 dans `App.vue`, 75 dans `GenericList.vue` et 51 dans
  `GenericForm.vue`.
- **Routes spécifiques sans modèle de réponse ni de corps** : `simulate-change`, `apply-change` et
  `/solver/{kind}/result` prennent un `dict` libre. Les appels de méthodes (RPC) prennent
  `args: Any`.
- **Aucune version.** Un onglet ouvert avant une mise à jour garde son ancien JavaScript **et son
  ancien moteur WASM**, et continue d'appeler la nouvelle API.

**Recommandation.**

1. Générer les types des routes spécifiques et des modèles « cœur » depuis `/api/openapi.json`
   (`openapi-typescript`).
2. Donner un `BaseModel` Pydantic aux corps de `/result`, `simulate` et `apply`.
3. Ajouter un en-tête `X-Skolastix-Build` aux réponses, comparé à l'identifiant de construction du
   front (`__SKOLASTIX_BUILD_ID__`, déjà injecté au build). En cas d'écart, un bandeau « Une
   nouvelle version est disponible — Recharger ». C'est indispensable dès que le calcul tourne
   dans le navigateur : ce point est donc avancé en vague 0, avec la vérification de la version du
   moteur de [SEP-1](#sep-1).

![Maquette : bandeau de nouvelle version](audit_architecture/fig-version.png)

<a id="sep-4"></a>
#### SEP-4 — Majeure : la suppression avec impact est orchestrée par le front, en deux transactions

`App.vue:1322-1375` appelle d'abord `POST /api/timetable/structures/apply-change` (retrait des
cours de la grille), puis le `DELETE` générique : **deux requêtes, deux transactions**. Si la
suppression échoue, la grille a déjà été modifiée. En outre :

- le front détient la correspondance entre clé de ressource et classe Python
  (`timetable.ts:931-940`) ;
- `apply_change` ne traite pas tous les types que `simulate_change` traite ;
- `"diagnostic_history_id": 42` est codé en dur (`timetable_routes.py:420, 446`) ;
- un `DELETE /api/generic/teachers/{id}` direct n'applique pas la règle.

**Recommandation.** Mettre la règle dans le `delete()` du modèle, dans la même transaction, et
exposer l'impact par le mécanisme générique déjà utilisé pour les modifications
(`confirmation_required`, réponse 409, `useSaveConfirmation.ts`).

<a id="sep-5"></a>
#### SEP-5 — Majeure : le moteur de requêtes est dupliqué au front

La route de liste n'accepte que des filtres d'égalité et `ids`
(`CRUDMixin._apply_domain`, `core/models/base.py:644-659`, revérifié). Tout le reste se fait au
navigateur :

- `fetchAllGenericItems` charge **toute** la collection par pages de 500 (`api.ts:420-436`) ;
- `GenericList` filtre, trie, regroupe, calcule les totaux et pagine en mémoire
  (`GenericList.vue:1992-2500`), avec un portage TypeScript partiel du langage de domaines
  (`utils/domain.ts`).

Le serveur possède pourtant déjà un compilateur de domaines complet
(`access_control.compile_domain`), utilisé seulement pour les droits. On a donc deux problèmes,
d'importance inégale :
- **une charge proportionnelle à la taille de la base**, puisque le navigateur doit tout charger
  pour filtrer, trier, regrouper et paginer. C'est le problème principal, et le pivot des axes
  performance ([FRONT-1](#front-1), [BACK-2](#back-2)) ;
- **deux sémantiques du même langage, qui peuvent diverger.** Ce risque-là ne disparaît pas tout à
  fait avec le mode serveur : un évaluateur reste nécessaire dans le navigateur pour les conditions
  d'un formulaire en cours de saisie (voir la recommandation). Mais il ne porte plus que sur un
  seul enregistrement déjà en mémoire, avec une dizaine d'opérateurs simples, sans tri, sans
  regroupement, sans agrégat et sans parcours de relations d'une table à l'autre. Un test commun
  suffit à le tenir. C'est le partage que fait Odoo : un évaluateur JavaScript pour les conditions
  d'affichage, et la recherche toujours au serveur.

**Recommandation retenue** (décision du 2026-12-29) : **un mode serveur unique pour toutes les
listes d'une ressource**, en deux temps. Le premier temps apporte l'essentiel des gains sans
toucher au fonctionnement de `GenericList`. Le second supprime le moteur de requêtes du
navigateur.

**Temps 1 — rendre chaque requête bon marché, sans pagination.** Ces corrections ne dépendent pas
du mode serveur, et le mode serveur ne servirait à rien sans elles : une page de 80 lignes resterait
lente tant que chaque ligne coûte ce qu'elle coûte aujourd'hui.

- photos sorties des listes ([FRONT-7](#front-7)) ;
- projection `fields=` et champs calculés évalués en lot ([BACK-2](#back-2)) ;
- index des clés étrangères ([BACK-3](#back-3)) ;
- `name_search` pour les listes de choix, et nom de l'enregistrement lié renvoyé dans chaque ligne,
  comme Odoo (`[id, display_name]`). Cette seconde partie est avancée en vague 0, parce qu'elle
  permet de supprimer la route `display_name`, qui laisse fuir des noms d'élèves ([SEC-4](#sec-4)) ;
- fin de l'invalidation forcée des listes de choix ([FRONT-1](#front-1)).

On mesure ensuite, sur la base de démo et sur une base avec photos.

**Temps 2 — le mode serveur unique.**

- **Côté serveur :** `?domain=<json>`, `order` et `fields` sur la route de liste, compilés par
  `compile_domain`, déjà utilisé pour les droits. S'y ajoute une route générique `read_group`
  (groupes, effectifs, totaux) ; `name_search` arrive dès le temps 1.
- **Côté front :** **toutes** les listes d'une ressource passent par le serveur, petites tables
  comprises. Plus de seuil entre deux modes, et les listes ne filtrent, ne trient et ne regroupent
  plus en TypeScript : le risque d'avoir deux sémantiques du même langage disparaît pour elles.
  Les filtres enregistrés deviennent des domaines envoyés tels quels au serveur. L'évaluateur
  `utils/domain.ts` reste, réduit à un seul usage : évaluer, dans le navigateur, les conditions
  d'un formulaire en cours de saisie (champ masqué, obligatoire ou en lecture seule), qui portent
  sur des valeurs pas encore enregistrées. C'est lui que [SEP-2](#sep-2) utilise à la place des
  `new Function`. Un test commun, rejoué contre `compile_domain` côté serveur, garde les deux
  évaluateurs d'accord.
- **Ce qui reste en mémoire n'est pas un second mode, c'est une autre source de données :**
  - les listes intégrées d'un formulaire en cours de saisie, dont les lignes ajoutées ou modifiées
    ne sont pas encore en base (le formulaire les écrit toutes à l'enregistrement, comme les
    commandes x2many d'Odoo) ;
  - les lignes d'un assistant, par exemple le tableau de correspondance des colonnes de l'import,
    qui vit dans un champ JSON ;
  - la grille horaire, qui a besoin de tous les cours et n'est pas une `GenericList`.

  Ces trois cas gardent un filtre et un tri simples, en mémoire, sur des volumes petits.
- **Les tableaux de bord et le tableau croisé** passent par `read_group` : ils agrègent au serveur
  au lieu de tout télécharger.

**Le cache du navigateur.** Le changement est plus simple qu'il n'y paraît, sauf sur deux points.

- **Ce qui reste simple :**
  - **Les clés de cache.** TanStack Query est déjà en place. La clé passe de
    `['genericList', ressource]` à `['genericList', ressource, {domaine, tri, page, champs}]`.
  - **L'invalidation.** Elle se fait déjà par préfixe (`invalidateQueries(['genericList',
    ressource])`) : toutes les variantes d'une ressource sont marquées périmées d'un coup, et seule
    celle qui est affichée se recharge.
- **Ce qui se simplifie :** `fkOptionsCache`, miroir réactif de collections **entières** tenu à
  jour par abonnement au cache (`App.vue:705-720`), disparaît. Il est remplacé par les noms
  renvoyés avec chaque ligne et par `name_search` à la demande.
- **Ce qui se complique vraiment :**
  - **Le regroupement.** Les groupes viennent de `read_group`, et les lignes d'un groupe se
    chargent quand on le déplie.
  - **« Tout sélectionner ».** Les lignes qui ne sont pas chargées ne peuvent pas être cochées. Il
    faut une sélection qui porte sur le domaine (« sélectionner les 827 lignes correspondantes »)
    et des actions qui l'acceptent, comme Odoo.
  - **La vue arbre** charge les enfants d'un nœud quand on le déplie.
  - **Une ligne modifiée peut sortir de la page** parce qu'elle ne correspond plus au filtre ou au
    tri. C'est le comportement d'Odoo, mais il est moins confortable.

**Les coûts à accepter.**

- **Une latence sur chaque tri ou filtre,** de l'ordre de 50 à 200 ms, même sur une table de
  12 salles. On l'atténue en gardant la page affichée pendant le chargement et en préchargeant la
  page suivante : TanStack Query fait les deux nativement. La recherche attend une courte pause de
  frappe.
- **Le tri, le filtre et le regroupement sur les champs calculés.** C'est la contrainte la plus
  sérieuse. Aujourd'hui, le navigateur trie sur n'importe quelle colonne, y compris un champ
  calculé en Python, puisqu'il a toutes les valeurs. Le serveur ne peut trier ou filtrer en SQL
  que sur une colonne ou une expression SQL. Pour chaque champ calculé, il faudra donc :
  - soit fournir une expression SQL ;
  - soit stocker la valeur ;
  - soit le déclarer non triable et non filtrable, comme les champs calculés non stockés d'Odoo.

  Les capacités publiées par le modèle (commit `1ecece8` : triable, filtrable, regroupable) sont
  le bon endroit pour le dire. **Un inventaire des champs calculés affichés en liste est le
  préalable du temps 2.**
- **Un ordre imposé :** le temps 1 d'abord. Sans lui, le temps 2 reporterait la lenteur de chaque
  ligne sur chaque page.

La maquette de [FRONT-1](#front-1) montre une liste servie ainsi, avec son choix de relation par
`name_search`.

<a id="sep-6"></a>
#### SEP-6 — Mineures, avec un mécanisme générique d'erreurs

**1. Textes non traduits** (décision du 2026-12-29 : à traduire). L'audit avait relevé « Sans Prof »
et « Créneau Inconnu » (`timetable_base/timetable_routes.py:389-391`). Un relevé automatique plus
large (arbre syntaxique Python : chaînes en français qui ne passent ni par `_()` ni par `N_()`)
en trouve **environ 600, dans 83 fichiers**. Beaucoup sont légitimes : données de démonstration,
messages de la ligne de commande destinés à l'administrateur, documentation de l'API, erreurs de
programmation. Les textes **affichés à l'utilisateur** se concentrent dans :

- **le HTML des assistants :** `eleves_import.py` (45 chaînes), `sts_audit.py` (47),
  `sts_import.py` (34), `eleves_export.py`, `sts_export.py`, `specialty_group_generation.py`,
  `student_class_assignment.py`, et le message de confirmation de `grid_settings.py:417-422` ;
- **la liste d'impact d'une suppression** (`timetable_base/timetable_routes.py:389-398`) :
  « Créneau Inconnu », « Sans Prof », « Sans Division », « Cours » et le motif « Modification ou
  suppression de la structure de… » ;
- **des libellés de bouton d'assistant :** « Lancer la simulation »
  (`teacher_assignment.py:76`), « Générer l'aperçu » (`course.py:159`) ;
- **des réponses de route :** « Résolution annulée. » (`timetable_solver/timetable_routes.py:57`).

**Recommandation.** Passer ces textes par `_()` ou `N_()`, puis empêcher le retour du problème
par un test. Ce test parcourt l'arbre syntaxique des modules et refuse une chaîne non traduite
dans les clés d'interface (`label`, `title`, `submitLabel`, `help`, `message`) et dans les
fonctions qui produisent un champ `*_html`. Les données de démonstration et la ligne de commande
figurent dans une liste d'exceptions.

**2. Couleurs en dur dans le HTML produit par le serveur.** On compte huit styles en ligne, dans
quatre fichiers : `eleves_export.py:28,72`, `eleves_import.py:87,331`, `sts_import.py:88` et
`sts_export.py:63,70,157`. Ils utilisent du bleu (`#3B82F6`, `#EFF6FF`), contraire à la charte, et
des rouges et orangés en dur. Ces couleurs ne suivent pas non plus le thème sombre.

**Oui, on peut envoyer un jeton de couleur à la place.** Les jetons existent déjà dans
`assets/tokens.css` (`--color-info`, `--color-warning`, `--color-danger`, `--color-success`, avec
leurs variantes `-bg` et `-border`), et ils ont une valeur pour le thème sombre. Le HTML de ces
champs est injecté tel quel (`GenericForm.vue`, `innerHTML`) : un
`style="border-left:4px solid var(--color-info)"` fonctionnerait tout de suite.

**Mieux encore : des classes sémantiques**, définies une seule fois côté front pour
`.form-html-content`. Par exemple `sk-callout is-info`, `is-warning`, `is-danger`, `is-success`,
et `sk-danger-text`. Le serveur dit **ce que c'est**, et le front décide de l'apparence, avec les
jetons. Plus aucune couleur ni mise en page n'est écrite dans le Python.

**Bogue trouvé en chemin :** `grid_settings.py:154,417,422` écrit déjà
`class="wizard-danger-text"`, mais aucune feuille de style ne définit cette classe. L'avertissement
« N cours vont être dépositionnés… irréversible » s'affiche donc sans couleur d'alerte. Les mêmes
classes sémantiques le corrigent.

**3. `_render_warnings_html` copiée trois fois.** Les trois copies
(`specialty_group_generation.py:230`, `student_class_assignment.py:322`,
`teacher_assignment.py:50`) sont identiques, à un détail près : la troisième lit `w["message"]`
au lieu de la chaîne. Leurs textes (« Aucun avertissement. », « N avertissement(s) : ») ne sont
pas traduits.

**Oui, on peut mutualiser.** Une fonction du socle, dans `core/html_text.py`, à côté d'`esc` :
`warnings_html(messages: list[str]) -> str`, avec un pluriel traduit (`ngettext`) et la classe
sémantique `sk-callout is-warning`. `teacher_assignment.py` lui passe
`[w["message"] for w in warnings]`. On y ajoute `callout_html(kind, body_html)` pour les encadrés
des assistants du point 2. Le test d'échappement existant (`tests/test_wizard_html_escaping.py`)
couvre aussi ces fonctions. **Cible à plus long terme**, inchangée : renvoyer des données
structurées (message, gravité), rendues par un widget générique, plutôt que du HTML.

**4. Format d'erreur hétérogène : un mécanisme générique pour toute l'application** (décision du
2026-12-29).

*Le constat.* Le serveur centralise déjà la traduction des exceptions métier en statuts HTTP
(`core/error_handlers.py`, liste `BUSINESS_EXCEPTIONS`), et il traduit les messages. Il manque un
**code** stable, des **détails** structurés et une **forme unique** :

- `detail` prend quatre formes : chaîne, `{code}`, `{code, message}`, `{confirmation_required}`.
  Les erreurs de validation de Pydantic en ajoutent une cinquième, une liste.
- Un même chevauchement donne **400 sans liste** par le PATCH générique (`PlacementConflictError`
  hérite de `ValueError`), et **409 avec `conflicts`** par la route de placement
  (`timetable_routes.py::_conflict_response`).
- Côté front, la lecture des erreurs est réécrite à chaque appel : une trentaine de lectures de
  `.detail` dans `services/api.ts`, dont cinq copies du formatage de la liste de Pydantic, et
  d'autres dans `AdminConsole.vue`, `App.vue` et les pages de connexion. `PlacementConflictError`
  est une classe à part (`api.ts:289`).

*Le mécanisme proposé, dans le socle, pour toutes les routes et tous les modules :*

- **Côté serveur, une classe de base** `AppError(code, message, status, details)` dans le socle.
  Chaque erreur métier en hérite et déclare son code et son statut une fois pour toutes :
  - `PlacementConflictError` → `PLACEMENT_CONFLICT`, 409, `details.conflicts` ;
  - `ExclusiveModeActiveError` → `SOLVE_IN_PROGRESS`, 423 ;
  - `AccessDeniedError` → `ACCESS_DENIED`, 403 ;
  - les codes de [SEP-1](#sep-1) (`SOLVE_LEASE_LOST`, `SOLVE_LEASE_STALE`,
    `SOLVER_ENGINE_OUTDATED`), livrés en vague 0 au format actuel (`detail={"code": …}`), sont
    simplement repris dans l'enveloppe.
- **Un seul gestionnaire** produit toujours la même enveloppe : `{"code", "message", "details"}`.
  Le message est traduit dans la langue de l'utilisateur, comme aujourd'hui. Les autres erreurs y
  sont ramenées :
  - `ValueError` devient `VALIDATION_ERROR`, 400 ;
  - `IntegrityError` devient `INTEGRITY_ERROR`, 400 ;
  - une `HTTPException` garde son code s'il en a un, et reçoit sinon un code dérivé du statut
    (`NOT_FOUND`…) ;
  - les erreurs de Pydantic (422) deviennent `VALIDATION_ERROR`, avec
    `details.fields: [{field, label, message}]`, et les libellés déjà calculés par
    `_describe_validation_error`.
- **Les codes sont déclarés**, comme les paramètres le sont par `declare_setting` : chaque module
  déclare les siens, et un test vérifie que tout code levé est déclaré. La liste des codes sert
  de documentation du contrat d'API ([SEP-3](#sep-3)).
- **Une transition sans rupture :** pendant la migration, l'enveloppe garde aussi `detail`, égal
  au message, pour les écrans pas encore migrés.
- **Côté front, une seule lecture des erreurs.** `apiFetch` transforme toute réponse en échec en
  `ApiError {status, code, message, details}`. Les écrans affichent `error.message`.
- **Côté front, des comportements par code, déclarés par les modules.** Les comportements
  propres à un code sont enregistrés dans un registre, par les crochets `AppHooks` comme le reste
  des modules :
  - le socle : `WRITE_TOKEN_STALE` recharge les données ;
  - `timetable_base` : `PLACEMENT_CONFLICT` ouvre la fenêtre de conflit, **que l'erreur vienne de
    la grille ou du formulaire générique** ;
  - `timetable_solver` : `SOLVE_LEASE_LOST` affiche le bilan « calcul interrompu ».

  La classe `PlacementConflictError` du front et la trentaine de lectures de `.detail`
  disparaissent.
- **Des tests de contrat :** chaque type d'erreur produit l'enveloppe attendue (tests du
  gestionnaire), et `ApiError` lit correctement chaque forme (vitest).

**5. Le socle front contient le métier « emploi du temps »** (voir [MOD-2](#mod-2)).

## 4. Modularité — 4 / 5

### Points forts

- **Graphe déclaré égal au graphe réel.** L'agent a analysé tous les imports Python, y compris ceux
  placés dans des fonctions et ceux passés sous forme de chaîne de caractères : **0 violation**,
  0 cycle, 0 import métier dans le socle. Il a fait de même pour `relationship`/`ForeignKey` et
  les références des `ui.json` et `security.json` : 0 violation.
- **Ces règles sont testées** (`backend/tests/test_architecture.py`), et 9 combinaisons de
  modules démarrent chacune dans leur propre processus (`test_modules_upgrade.py:644-686`, 106 s,
  relancé avec succès).
- **Le mécanisme d'extension est complet** :
  - extension de modèles avec ordre de résolution et `super()` (`core/modules/extension.py`) ;
  - fusion des `ui.json` par opérations JSONPath ;
  - migrations `pre_`/`post_` dans une seule transaction, avec sauvegarde préalable ;
  - fusion des droits ;
  - purge ;
  - 80 tests dédiés.
- **Les inversions de dépendance passent par des registres du socle**, jamais par des imports :
  résumés de base, notifications, outils de l'assistant IA, compétences (« skills »).
- **Côté front, aucun module n'importe un autre module** : ils communiquent par le contrat typé
  `AppHost`/`AppHooks` et sont chargés à la demande.

### Graphe réel des modules

```mermaid
graph BT
  core["core (socle)"]
  base_school --> core
  llm_base --> core
  base_school_french --> base_school
  timetable_base --> base_school
  timetable_preparation --> timetable_base
  timetable_solver --> timetable_base
  timetable_french --> timetable_preparation
  timetable_french --> base_school_french
  timetable_solver -. "champs uai, code_nomenclature<br/>(script de développement)" .-> base_school_french
  core -. "conventions : LEGACY_BLOCK, clé uai" .-> timetable_base
  subgraph Front["frontend/src"]
    shell["socle front<br/>components, stores, services, App.vue"]
    f_tb["modules/timetable_base"]
    f_ts["modules/timetable_solver"]
    f_llm["modules/llm_base"]
    f_tb --> shell
    f_ts --> shell
    f_llm --> shell
    shell -. "métier embarqué : stores/data, stores/grid,<br/>/api/timetable, PeriodTransitionManager" .-> f_tb
  end
  linkStyle 8,9,13 stroke:#b42318,stroke-width:2px
```

*Flèches pleines : imports réels, conformes aux manifestes. Pointillés rouges : couplages hors
manifeste ou par convention.*

### Constats

<a id="mod-1"></a>
#### MOD-1 — Majeure : un module désactivé dans une base y applique encore ses contrôles (vérifié par exécution)

`_run_constraints` (`core/models/base.py:1011-1031`, revérifié) parcourt `dir(target)` et exécute
**chaque** `@constrains`, sans regarder quels modules sont actifs dans la base.

L'agent a désactivé `base_school_french` dans une base de test. Résultat : `School.create` échoue
avec « Le code UAI (RNE) de l'établissement est obligatoire », alors que ce champ a disparu des
écrans. Même chose pour la matière (`code_nomenclature`) et le MEF. Les surcharges
`create`/`update`/`delete` de `sts_compliance.py` restent elles aussi actives.

Désactiver un module depuis la console est pourtant un geste permis et testé
(`test_modules_activation.py:68-81`). Aucun test ne crée d'enregistrement après cette
désactivation.

**Recommandation.**

- `_run_constraints` ignore les méthodes dont la couche appartient à un module inactif.
- Les surcharges `create`/`update` d'un module inactif passent directement la main à `super()`.
- Ajouter le test correspondant.

<a id="mod-2"></a>
#### MOD-2 — Majeure : le socle front contient du métier, sans garde-fou

Le back est strict ; le front ne l'est pas :

- `stores/data.ts`, `stores/grid.ts`, `composables/useTimeslotGrid.ts`, `types/index.ts` et 11
  appels `/api/timetable/*` de `services/api.ts` appartiennent à `timetable_base`.
- `utils/resourceFormatters.ts` importe `useDataStore`, et il est lui-même importé par les
  widgets génériques `SearchableMultiSelect` et `OwnedRelationField`.
- `App.vue` code en dur `PeriodTransitionManager` et le chargement de `schools` et
  `period_types`.
- `NotebooksTree.vue:380-385` code en dur l'assistant `wizard_grid_settings`.
- **Il n'existe ni ESLint, ni dependency-cruiser, ni équivalent de `test_architecture.py` au
  front.**

**Recommandation.**

- Déplacer ces fichiers dans `modules/timetable_base/`.
- Déclarer `PeriodTransitionManager` comme panneau de module.
- Ajouter un test Vitest qui analyse les imports : le socle n'importe jamais
  `modules/<x>/`, et un module n'importe que ses dépendances.

<a id="mod-3"></a>
#### MOD-3 — Mineure : le choix du moteur de calcul est configurable, pas extensible

**Ce qui existe.** Le moteur de calcul se choisit dans la configuration de l'instance
(`solver_config.engine`, `instance.yaml`), qui vaut `solverforge` par défaut. Trois fichiers
d'entrée, un par calcul, portent leurs propres petits registres : `course_placement_solver.py:16`
(placement des cours), `classroom_assignment_solver.py:15` (affectation des salles) et
`optimize_pipeline_solver.py:18` (optimisation, qui enchaîne les deux). Ce sont quatre
dictionnaires à deux entrées, `{"timefold": …, "solverforge": …}`, dont deux, dans
`optimize_pipeline_solver.py`, recopient les deux autres. Le **chargement paresseux
existe déjà** (`engine_protocol.py::lazy_engine`) : Timefold et sa machine Java ne sont chargés
que si on les choisit, ce qui permet à la distribution Windows de s'en passer.

**Les quatre limites.**

- **Trois registres fermés.** Ajouter un moteur, ou un domaine de calcul, oblige à modifier ces
  trois fichiers et leurs quatre dictionnaires : un module ne peut pas le faire de lui-même.
- **Une faute de frappe n'échoue qu'au premier calcul.** `engine` est une simple chaîne. Une
  valeur inconnue (`solverforg`) ne lève une erreur que dans `resolve_engine`, quand quelqu'un
  lance un calcul. De même, `engine: timefold` sur une installation sans Timefold démarre
  normalement et n'échoue qu'au premier calcul.
- **Les contraintes sont écrites deux fois** : 2 955 lignes de Python pour Timefold, 4 446 lignes
  de Rust pour SolverForge, avec des tests de parité entre les deux. Chaque nouvelle règle coûte
  deux implémentations et un test de parité, alors que le mode navigateur (WebAssembly) n'existe
  qu'avec SolverForge.
- **Aucun point d'extension pour les règles.** Les contraintes sont du code compilé (Rust) ou du
  code Python propre à Timefold. Un module ne peut pas ajouter une règle au calcul. Les **poids**
  des pénalités sont aussi des constantes dans le code (par exemple `of_hard(1000)` ou
  `of_soft(10)` dans `classroom_assignment/constraints.rs`). Seuls les **paramètres** des règles
  vivent en base : seuils, cases à cocher et passage d'une règle de dure à souple (`is_optional`),
  dans `ResourceConstraint` et `SubjectToSubjectConstraint`. Pour un logiciel qui vise « de
  nombreux établissements, chacun avec ses contraintes », c'est la principale limite de la
  modularité métier.

**Recommandation.**

1. **Un registre unique des moteurs, vérifié au démarrage** (court, quelques heures).
   - Une fonction du module de calcul, par exemple
     `register_engine(domain="COURSE_PLACEMENT", name="solverforge",
     ref="…solverforge_engine.course_placement_adapter:SOLVERFORGE_COURSE_PLACEMENT")`, appelée par
     chaque moteur pour chaque domaine qu'il sait traiter. `resolve_engine(domain)` lit ce registre
     et la configuration. Les quatre dictionnaires disparaissent.
   - `engine` devient un `Literal["solverforge", "timefold"]` dans la configuration : une valeur
     inconnue est refusée **au démarrage**, avec la liste des valeurs possibles.
   - Toujours au démarrage, le serveur vérifie que le moteur choisi est disponible pour **chaque**
     domaine, par exemple que Timefold est installé si on l'a choisi. L'erreur apparaît au
     lancement du service, pas devant un utilisateur.
   - Le chargement paresseux est conservé : la référence reste une chaîne, résolue au premier
     usage.

**Les règles réglées par les données ne sont pas retenues pour le moment** (décision du
2026-12-29) : l'interface est déjà assez riche, et des poids réglables par établissement
l'alourdiraient. La limite décrite plus haut demeure : ajouter une règle demande du code dans les
deux moteurs.

**Timefold reste un moteur à part entière, avec la parité complète** (décision du 2026-12-29).
Chaque règle continue d'être écrite pour les deux moteurs ; le coût de la double écriture est
accepté.

<a id="mod-4"></a>
#### MOD-4 — Mineures

Recommandations retenues le 2026-12-29, sauf ce qui touche au code Java (point 5).

**1. Une porte d'entrée échappe au test d'architecture.** `from backend.app.core.models import X`
résout n'importe quel modèle : le `__getattr__` de `core/models/__init__.py` le cherche dans le
registre. 126 imports métier passent par là. Aucun ne viole les dépendances aujourd'hui, mais le
test ne le vérifierait pas.

*Recommandation :*
- réserver cette porte aux modèles **du socle**. Un modèle métier s'importe depuis son module
  (`backend.app.modules.base_school.models.teacher`) ;
- réécrire les 126 imports par un script, ce qui est mécanique ;
- faire échouer le `__getattr__` sur un modèle métier, avec un message qui indique le bon chemin.
  Le test d'architecture voit alors de nouveau toutes les dépendances.

**2. Fonctions privées importées par d'autres modules, et deux routeurs sous `/api/timetable`.**
`_require_course_access` (importée par `timetable_solver/solver_routes.py:26` et
`timetable_solver/timetable_routes.py:10`), `_partition_code` (par `eleves_import.py` et
`sts_import.py`) et `_find_or_create_specialty_partition` (par
`specialty_group_generation.py`) sont importées hors de leur module. Par ailleurs,
`timetable_base` et `timetable_solver` déclarent tous deux `APIRouter(prefix="/api/timetable")`.
Si deux routes portaient un jour la même méthode et le même chemin, FastAPI garderait
silencieusement la première.

*Recommandation :*
- `_require_course_access` est un contrôle de droit générique : elle devient une fonction
  publique du socle, par exemple `require_model_access(db, Course, "write")` ;
- `_partition_code` et `_find_or_create_specialty_partition` deviennent l'API publique de
  `base_school`, sans tiret bas, documentée comme telle ;
- un test d'architecture refuse ensuite tout import d'un nom en `_x` venant d'un autre module ;
- un test au démarrage refuse deux routes de même méthode et même chemin ;
- à terme, un préfixe par module (`/api/timetable_solver/...`).

**3. Spécifique France hors des modules `*_french`.** TRMD, HSA et Pacte vivent dans
`timetable_preparation` ; le MEF et les nomenclatures au format SIECLE dans `base_school`. C'est
un choix assumé (`plan_modularite.md`), mais il n'est pas écrit dans `architecture.md` § 28.

*Recommandation :* rien à déplacer. Écrire dans `architecture.md` § 28 :
- ce qui est considéré comme « socle scolaire » même si c'est d'origine française (MEF,
  nomenclatures SIECLE, TRMD, HSA, Pacte), et pourquoi ;
- la règle pour la suite : ce qui sert à importer ou exporter avec un outil national, et les
  règles réglementaires nouvelles, vont dans `*_french`.

**4. Tests mal rangés.** 47 des 76 fichiers de `backend/tests/` testent des modèles métier. La
passe « sans module » décrite au § 28.D n'est lancée par aucune CI.

*Recommandation :*
- déplacer ces 47 fichiers dans le dossier `tests/` de leur module. `backend/tests/` ne garde que
  le socle et les tests transverses (architecture, combinaisons de modules) ;
- ajouter la passe « sans module » à la CI ([TRANS-1](#trans-1)) : c'est elle qui prouve que le
  socle tourne seul.

**5. Outils de développement dans un module livré.**

- **`timetable_solver/models/compare_solver_engines.py`** est un outil de développement : il part
  dans un dossier `tools/` hors de `backend/app`. Les scripts de paquetage
  (`deploy/deb/build_deb.sh`, `desktop/windows/build_windows_package.sh`) n'ont alors plus à
  l'exclure à la main.
- **`timefold_engine/java_heatmap_hook/` n'est pas qu'un outil.** Il contient une distribution
  Maven complète de 9,4 Mo versionnée dans Git et un `.class`, mais il sert aussi en production :
  quand Timefold est le moteur choisi, la heatmap passe par ce code Java
  (`timefold_engine/course_placement_adapter.py:318-331`). **Le code Java et son dossier restent
  en l'état** (décision du 2026-12-29).
- **Faille trouvée en chemin, côté Python :** en cas d'erreur, l'adaptateur renvoie au navigateur
  `{"error": ..., "traceback": ...}` (`course_placement_adapter.py:328-330`), c'est-à-dire la pile
  d'appels du serveur. C'est une fuite d'informations internes. *Recommandation :* journaliser
  l'erreur et renvoyer une erreur générique au format actuel, reprise ensuite par l'enveloppe
  d'erreur de [SEP-6](#sep-6) (vague 2). Le code Java n'est pas touché.

## 5. Généricité et mutualisation — back 4 / 5, front 3 / 5

*Hors widget des grilles horaires, conformément à la demande.*

### Points forts

- **Le générique est réel** :
  - 97 % des écrans sont déclaratifs ;
  - 0 assistant sur mesure (les 25 passent par `GenericWizard`) ;
  - 5 écrans de listes calculées (`TransientModel`) s'affichent sans une ligne de front ;
  - 4 modules back sur 7 n'ont **aucun** code front.
- **La duplication mesurée est faible** (fenêtres de 8 lignes normalisées) :

  | Périmètre | Taux de duplication |
  |---|---|
  | Back | 2,1 % |
  | Back sans le moteur Timefold | 0,7 % |
  | Front | 3,1 % |

- **Très peu de sérialisation faite à la main** : environ 7 dictionnaires construits à la main
  dans tout le back, tout le reste passe par `sqla_to_dict`.
- **Bonne composition** : GenericWizard et SingleRecordForm réutilisent GenericForm, les widgets
  de relation réutilisent GenericList, le registre de widgets est typé, les composables sont
  partagés.

### Constats

<a id="gen-1"></a>
#### GEN-1 — Majeure : trois composants « fourre-tout »

| Composant | Lignes | Script | Fonctions | `computed` | `watch` | Modifications en 6 mois |
|---|---|---|---|---|---|---|
| `GenericList.vue` | 3 993 | 2 576 | 97 | 48 | 15 | 53 |
| `GenericForm.vue` | 3 203 | 2 219 | 45 | 21 | 8 | 54 |
| `App.vue` | 2 479 | 2 046 | 62 | — | 11 | **77** (fichier le plus modifié du dépôt) |

- **GenericList** porte environ 15 responsabilités : sélection, édition en ligne, colonnes,
  regroupement, arbre, filtres, tri, pagination, défilement virtuel, totaux, actions,
  import/export, copier-coller, clavier, état d'URL.
- **GenericForm** contient un composant écrit en fonctions de rendu `h()` d'environ 650 lignes
  (`FormLayoutGrid`). Pour cette raison, son style n'est **pas** limité au composant
  (`GenericForm.vue:2423`), et il déclare une classe globale `.modal-overlay` qui entre en
  collision avec celle de `BaseModal`.
- **App.vue** est en réalité le contrôleur de tous les écrans : conversion du schéma en champs et
  colonnes, cache des options de relations, maître/détail, suppression avec impact, duplication,
  état d'URL. Les panneaux du socle y sont choisis par une cascade de `v-if`, alors que ceux des
  modules passent par un registre.

Ces trois fichiers concentrent aussi le plus de `any` et le plus de modifications : c'est là que
se paie la dette. Ils sont heureusement très testés (13 fichiers de tests pour GenericList,
10 pour GenericForm), ce qui rend un découpage sûr.

**Découpage proposé** (ordre conseillé : de haut en bas) :

```mermaid
flowchart TB
  subgraph S["1. Couche schéma (nouvelle)"]
    RS["useResourceSchema()<br/>fields, relation, actions, copyable<br/>remplace 18 lectures anyOf dans 9 fichiers"]
    UT["types/ui.ts + JSON Schema<br/>ListConfig, FormConfig, FieldDef : une seule définition"]
  end
  subgraph E["2. Contrôleur d'écran, sorti d'App.vue"]
    SV["ScreenView.vue + useListFormScreen()<br/>maître/détail, suppression, duplication, URL"]
    PR["Registre de panneaux unique (socle + modules)"]
  end
  subgraph GL["3. GenericList, orchestrateur d'environ 600 lignes"]
    Q["useListQuery()<br/>domaine, tri, pages : serveur ;<br/>mémoire pour les listes intégrées"]
    G["useListGrouping() + useListTree()"]
    SEL["useListSelection() + clavier"]
    C["useListColumns()"]
    IE["useInlineEdit()"]
    TB["ListToolbar.vue"]
  end
  subgraph GF["4. GenericForm, orchestrateur d'environ 500 lignes"]
    FLG["FormLayoutGrid.vue (vrai composant, style limité)"]
    FS["useFormState()<br/>brouillon, requis, onchange"]
    FH["FormHeader.vue"]
  end
  subgraph W["5. Registre de widgets étendu aux types simples"]
    FW["un seul couple éditeur/afficheur par type,<br/>pour la fiche ET la cellule de liste"]
  end
  RS --> SV --> PR --> GL & GF
  UT -. valide .-> SV
  GL --> FW
  FLG --> FW
  Q -. "?domain= / read_group" .-> API["/api/generic"]
```

<a id="gen-2"></a>
#### GEN-2 — Majeure : la lecture du schéma est recopiée dans 9 fichiers

Le même motif (`schemas[`${resource}_CreatePayload`]` puis `anyOf.find(o => o.resource)`) apparaît
environ 18 fois, dans App.vue, GenericListModal, OwnedRelationField, GenericPivot,
Many2ManyOrderedList, useRelationAutocomplete, CoursePopin et deux fichiers de `llm_base`. Le
schéma brut est injecté par une clé texte non typée (`inject<any>('openApiSpec')`). Chaque
composant réinterprète donc le contrat (`nullable`, `anyOf`, `resource`) : c'est la principale
source de dérive possible.

**Recommandation.** Un service unique `useResourceSchema()` avec une `InjectionKey` typée
(étape 1 du schéma ci-dessus). C'est sans risque, et cela débloque le reste.

<a id="gen-3"></a>
#### GEN-3 — Majeure : trois rendus parallèles des types simples

`FormLayoutGrid` (`GenericForm.vue:1271-1520`) et `GenericListRow.vue:64-223` ont chacun leur
`if/else` par type (texte, nombre, date, booléen, liste, couleur, durée, JSON, binaire, texte
riche). `Many2ManyOrderedList.vue` dessine sa propre table.

**Recommandation.** Enregistrer aussi les types simples dans le registre de widgets.

<a id="gen-4"></a>
#### GEN-4 — Majeure : `ui.json` sans schéma

`UiAssembler.validate()` (`core/modules/ui.py:535`) ne vérifie que l'unicité des identifiants. Il
n'existe aucun JSON Schema.

- Les types `ListConfig` et `FormConfig` sont déclarés **à l'intérieur** des `.vue`, et
  `FormField` est déclaré deux fois, avec des écarts.
- Des clés lues par le code manquent dans les types (`listConfig.filterByField`).
- Des synonymes coexistent : `label`, `overrideLabel` (118 occurrences) et `string` (131).
- On compte 258 clés distinctes.

Une faute de frappe dans un `ui.json` est aujourd'hui ignorée en silence.

**Recommandation.** Des types partagés (`types/ui.ts`), un JSON Schema généré à partir d'eux et
validé à l'assemblage côté back, et la suppression des synonymes.

<a id="gen-5"></a>
#### GEN-5 — Majeure : neuf routes de `timetable_base` contournent le générique

Sur les 56 routes spécifiques, 47 sont justifiées : authentification, console d'instance,
métadonnées, PDF, assistant IA, calcul. **Les 9 de `timetable_base` le sont moins** :

- les 6 routes de placement (`reset`, `PUT courses/{id}`, `place-displacing`, `swap`,
  `swap-weeks`, `restore-places`) existent surtout pour renvoyer un 409 enrichi de la liste
  `conflicts`, et répètent cinq fois le même bloc `try/except/rollback` ;
- l'emploi du temps d'un élève ;
- `simulate-change` et `apply-change` (voir [SEP-4](#sep-4)).

**Recommandation.** Des méthodes `@requires_access("write")` de `Course`, appelées par le
mécanisme générique, et une exception métier « avec charge utile » traduite en 409 par le
gestionnaire générique.

<a id="gen-6"></a>
#### GEN-6 — Mineures

**1. `PeriodTransitionManager`, seul écran fait main hors grille.** Il a sa propre table, des
`alert()` et une sauvegarde **non atomique** : N appels successifs de suppression, création et
modification (`PeriodTransitionManager.vue:295-326`). Une erreur au milieu laisse le calendrier à
moitié enregistré.

*Une fiche `period_types` avec une liste intégrée et un `@onchange` ne suffirait pas* (vérifié) :

| Ce que fait le composant | Avec une liste intégrée et un `@onchange` |
|---|---|
| Choisit l'établissement **dans** l'écran : les périodes sont par type **et** par établissement | Une liste intégrée à la fiche du type montrerait les périodes de tous les établissements mêlées |
| Les périodes couvrent l'année **sans trou ni chevauchement** : modifier la fin d'une période déplace le début de la suivante | Impossible aujourd'hui : `process_onchange` (`base.py:228`) ne renvoie que les colonnes de l'enregistrement, et ne sait pas modifier les autres lignes d'une liste |
| Le début de la première période et la fin de la dernière sont **verrouillés** sur la rentrée et la sortie de l'établissement, et suivent leurs changements | Aucun mécanisme générique pour une valeur imposée par une autre fiche |
| « Ajouter » **coupe la dernière période en deux** à mi-chemin, propose le code `P{n}` et refuse une période trop courte | « Ajouter » crée une ligne vide |
| « Supprimer » **fusionne** l'intervalle avec la période voisine | « Supprimer » retire la ligne et laisse un trou |
| Bornes de date propres à chaque ligne (`min`/`max`) | Bornes fixes par colonne |
| Avertit si les dates de l'établissement manquent | Rien |

*Deux constats de plus :*
- **Aucune de ces règles n'existe au serveur.** `Period` n'a aucun `@constrains` : la
  continuité n'est garantie que par cet écran. Un import, la route générique ou l'assistant IA
  peuvent enregistrer un calendrier troué ou chevauchant.
- **Bogue probable :** `Period.code` est unique pour **toute** la base (`period.py:15`,
  `unique=True`), alors que l'écran propose `P1`, `P2`… pour chaque type et chaque
  établissement. Enregistrer un deuxième type de période, ou le même type pour un deuxième
  établissement d'une cité scolaire, avec les codes proposés, échoue sur la contrainte d'unicité.
  La sauvegarde n'étant pas atomique, le calendrier reste alors à moitié enregistré. *À vérifier
  par un essai.*

*Recommandation* (retenue le 2026-12-29) :
- **Garder ce composant spécialisé,** mais déclaré comme panneau de module ([MOD-2](#mod-2)) plutôt
  que codé en dur dans `App.vue` ([MOD-2](#mod-2)).
- **Porter ses règles au serveur :** un `@constrains` sur `Period` (périodes d'un même type et
  d'un même établissement contiguës, de la rentrée à la sortie), et une méthode
  `PeriodType.set_calendar(school_id, periods)` qui enregistre tout le calendrier **en une seule
  transaction**. Le composant l'appelle une fois au lieu de N fois.
- **Rendre le code unique par type et par établissement** (`UniqueConstraint(period_type_id,
  school_id, code)`), et non plus pour toute la base.
- **Remplacer les `alert()`** par les notifications de l'application.

**2. Huit contrôles d'unicité codés à la main.** Ils suivent tous le même schéma : une requête
qui cherche un doublon, puis un `ValueError` avec un message. On les trouve dans
`mef.py:91` (MEF et matière), `service.py:115`, `teacher.py:106` (nom, prénom, date de naissance),
`site.py:84` (paire de sites), `service_planning.py:393`, `specialty_group_config.py:48`, et deux
fois pour les villes (`base_school/models/ref_city.py:27` et `base_school_french/models/ref_city.py:73`).
Ce contrôle coûte une requête à chaque écriture, et il ne protège pas contre deux écritures
simultanées : seule une contrainte en base le fait. 23 `UniqueConstraint` existent déjà, souvent
sans message lisible : une violation donne le message générique « Cette opération viole une
contrainte d'unicité… » (`error_handlers.py:70`).

*Recommandation* (retenue le 2026-12-29) : un équivalent déclaratif des `_sql_constraints` d'Odoo dans `CRUDMixin`, par
exemple :

```python
_unique = [
    ("mef_service_unique", ("mef_id", "subject_id"),
     N_("Un MefService existe déjà pour ce couple MEF/matière.")),
]
```

- Le socle en tire une **contrainte en base nommée** : `UniqueConstraint(..., name=...)`. Elle
  protège aussi contre deux écritures simultanées.
- Le gestionnaire d'`IntegrityError` reconnaît le **nom** de la contrainte violée et renvoie son
  message traduit, avec le code `UNIQUE_VIOLATION` de l'enveloppe d'erreur de [SEP-6](#sep-6).
  Il n'y a plus de requête de vérification avant chaque écriture.
- Le cas de l'enseignant (contrôlé seulement si la date de naissance est renseignée) s'y prête
  aussi : SQLite et PostgreSQL considèrent deux `NULL` comme distincts dans une contrainte
  d'unicité.
- **Exception :** la paire de sites, qui vaut dans les deux sens (A→B équivaut à B→A), garde son
  `@constrains`, sauf à ranger toujours la paire dans le même ordre.
- Les 23 `UniqueConstraint` existantes reçoivent un message par la même déclaration.
- La migration crée les contraintes manquantes. Elle doit d'abord vérifier qu'aucune base n'a
  déjà des doublons.

**3. `Teacher` et `Division` recopient 18 et 14 `related_field` vers les contraintes
horaires.** `timetable_base/models/teacher.py:57-74` et `division.py:46-59` déclarent les mêmes
champs (heures max par jour, matin, après-midi, arrivées tardives, trous tolérés, demi-pension,
changements de site…), puis la même propriété `constraint_record` et la même méthode
`_ensure_constraint_record`, à la chaîne `'Teacher'` ou `'Division'` près. Deux conséquences :

- **N+1 :** `constraint_record` est une propriété qui refait sa requête **à chaque lecture**.
  Chacun des 18 champs liés la relit : 1 602 requêtes pour 89 professeurs
  ([BACK-2](#back-2)).
- **Ajouter une contrainte horaire** oblige à toucher trois fichiers (le modèle
  `ResourceConstraint` et les deux recopies), dans le bon ordre d'affichage (`after`).

*Recommandation* (retenue le 2026-12-29) : un mixin `HasResourceConstraint` dans `timetable_base`, qui porte une seule
fois :
- la **relation** vers `ResourceConstraint` : une `relationship` filtrée sur `resource_type`, et
  non plus une propriété qui interroge la base. Elle se charge en lot (`selectinload`), ce qui
  corrige le N+1 ;
- la **création automatique** de la ligne de contraintes ;
- la **liste des champs liés**, générée à partir des colonnes de `ResourceConstraint` qui
  s'appliquent à ce type de ressource. Une colonne marquée `info={"resources": ["Teacher",
  "Division"]}` apparaît alors toute seule dans les fiches concernées.

`Teacher` et `Division` héritent du mixin avec `_resource_type = "Teacher"` ou `"Division"`. À
vérifier au passage : `ResourceConstraint` est reliée par `resource_type` et `resource_id`, sans
clé étrangère. Rien ne semble supprimer sa ligne quand on supprime le professeur ou la classe.
Sous SQLite, un identifiant libéré peut être réattribué : un nouveau professeur hériterait alors
des contraintes de l'ancien. Le mixin est le bon endroit pour supprimer la ligne avec sa
ressource. *Vérifié le 2026-12-30 :* le risque est réel (un enseignant supprimé puis un nouveau :
même identifiant, mêmes contraintes) ; corrigé avec le mixin, et une migration retire les
orphelines existantes (`architecture.md` § 5.H).

**4. Du code utilitaire recopié dans le front.**
- **`SearchableSelect` et `SearchableMultiSelect`** (881 et 934 lignes) ont 13 fonctions du même
  nom. Trois sont identiques et dix presque identiques, soit environ 95 lignes communes :
  navigation au clavier, ouverture et fermeture de la liste, clic à l'extérieur, défilement,
  options dynamiques, « Rechercher plus », actions. *Recommandation* (retenue le 2026-12-29) : un composable
  `useSearchableDropdown` qui porte ce comportement. Les deux composants ne gardent que ce qui
  les distingue : une valeur ou plusieurs, et l'affichage des étiquettes.
- **`renderMarkdown`** existe deux fois à l'identique, avec son propre cache, dans
  `GenericForm.vue:507` et `GenericList.vue:688`. *Recommandation* (retenue le 2026-12-29) : une seule fonction dans
  `utils/markdown.ts`, à côté de `utils/richText.ts`, avec un test qui vérifie l'échappement du
  HTML.
- **La lecture des erreurs HTTP** est recopiée dans `api.ts` (cinq copies du formatage des
  erreurs de validation). Elle est traitée par l'enveloppe d'erreur et `ApiError` de
  [SEP-6](#sep-6).
- **`fetchGenericActions`** (`api.ts:669`) est appelée sans cache par `GenericForm.vue:658`,
  `GenericList.vue:1420` et `GenericPivot.vue:421` : ouvrir une liste puis une fiche de la même
  ressource redemande deux fois la même liste d'actions. *Recommandation* (retenue le 2026-12-29) : passer par TanStack
  Query (clé `['genericActions', ressource]`, sans péremption pendant la session), invalidée au
  changement de base et à l'installation d'un module. Les actions ne changent qu'à ces moments-là.

**5. Des termes métier dans un composant générique.** `GenericPivot` appelle sa sélection
`selectedServiceIds` (`GenericPivot.vue:326`) et affiche « %{count} service(s) sélectionné(s) »
(`GenericPivot.vue:9`), alors qu'il peut afficher n'importe quelle ressource. Aujourd'hui, ses
quatre usages portent tous sur `services` (`timetable_preparation/ui.json:21-24`), ce qui a masqué
le problème. *Recommandation* (retenue le 2026-12-29) :
- renommer `selectedServiceIds` en `selectedRecordIds` ;
- afficher un texte neutre (« %{count} ligne(s) sélectionnée(s) »), ou un libellé fourni par le
  `ui.json` (`pivotConfig.selectionLabel`), traduit comme les autres clés de libellé.

## 6. Performance et passage à l'échelle du front — 2,5 / 5

### Points forts

- **Chargement à la demande bien fait** : écrans génériques, modules, panneaux, TipTap (130 ko
  gzip, chargé seulement par une fiche avec texte riche) et WASM.
- **Calcul vraiment hors du thread principal.** Le problème est transmis en chaîne JSON et le
  worker de heatmap est persistant, avec rejet des réponses périmées.
- **Service worker sain** : cache des fichiers hachés, purge à chaque version, rien de mis en
  cache pour l'API.
- Cache TanStack Query partagé, index O(1) dans `stores/data.ts`, rendu virtuel en mode « Tout »,
  autocomplétion bornée et temporisée.

### Poids mesurés (construction de production)

| Ressource | Brut | Gzip | Chargé quand |
|---|---|---|---|
| Moteur `.wasm` | 9 632 ko | 1 981 ko | premier calcul ou première heatmap |
| Texte riche (TipTap) | 405 ko | 130 ko | fiche avec texte riche |
| Entrée (App, routeur, Pinia, TanStack) | 278 ko | 91 ko | toujours |
| `GenericList` (+ Form + widgets) | 235 ko | 73 ko | premier écran générique |
| Vue | 81 ko | 32 ko | toujours |
| CSS (entrée + GenericList) | 162 ko | 26 ko | toujours |

Premier écran générique : **≈ 220 ko gzip**. C'est raisonnable, et ce n'est **pas** là que le
bât blesse.

### Constats

<a id="front-1"></a>
#### FRONT-1 — Critique : chaque relation d'un écran télécharge toute la ressource liée

`loadFkOptionsForModel` (`App.vue:811-850`) parcourt **toutes** les relations du modèle affiché
et, pour chacune, appelle `refreshFkOptionsForResource` (`App.vue:733`, revérifié). Cette
fonction **invalide toujours** le cache avant de recharger, ce qui annule le délai de fraîcheur de
60 s.

| Écran | Ressources liées chargées en entier | Mesure |
|---|---|---|
| Cours › Liste | 23, dont `students` et `courses` | 30 requêtes, **7,1 Mo**, 7,5 s de tâches longues, `courses` chargé deux fois en parallèle |
| Professeurs | 26, dont `courses` (3,4 Mo pour la seule relation `teachers.courses`) | 4,1 Mo, chemin critique de 19,6 s |
| Élèves | 14 | — |
| Classes | 9, dont `courses`, `students`, `services` | — |

*(Mesures sur le serveur de développement, sans compression ; en production le proxy compresse,
mais l'analyse du JSON et la réactivité restent. La base de démo n'a aucune photo : dans un vrai
établissement, les photos ajoutent environ 31 Mo à l'écran Cours › Liste ([FRONT-7](#front-7)).)*

**Recommandation.**

- Charger les options d'une relation par un `name_search` paginé, ou par une projection
  `?fields=id,display_name`.
- Ne résoudre que les identifiants présents dans les lignes affichées (`?ids=` existe déjà).
- Supprimer l'invalidation systématique : les invalidations faites après chaque modification
  suffisent.

![Maquette : liste et choix d'une relation chargés au serveur](audit_architecture/fig-liste.png)

<a id="front-7"></a>
#### FRONT-7 — Critique dans un vrai établissement : les photos voyagent dans les listes (mesuré)

*Constat ajouté après la première version de l'audit : la base de démo n'a aucune photo, donc les
mesures de [FRONT-1](#front-1) n'en contiennent pas.*

**Le mécanisme.** La photo d'un professeur, d'un élève ou d'un personnel est stockée dans sa
fiche, dans une colonne JSON `photo` qui contient l'image entière en base64 (`{name, mime_type,
data_base64}` : `teacher.py:46`, `student.py:42`, `non_teaching_staff.py:31`). La route de liste
la renvoie **avec chaque ligne**. Les widgets `many2one_avatar` et `many2many_tags_avatar` la
lisent ensuite dans la liste de choix de la relation (`avatarField: 'photo'`,
`widgets/registry.ts:105`), qui contient toute la table liée ([FRONT-1](#front-1)). Une photo est
donc téléchargée pour chaque ligne, visible ou non, à chaque chargement et à chaque invalidation.

**La mesure.** Sur une copie de la base de démo, chaque professeur et chaque élève a reçu une photo
de 22 Ko, une taille courante pour une photo d'identité en JPEG, soit 30 Ko une fois encodée en
base64. Les listes ont ensuite été relues par la route générique :

| Liste | Lignes | Sans photos | Avec photos | Dont photos |
|---|---|---|---|---|
| Professeurs | 89 | ~0,2 Mo | 2,9 Mo | 2,7 Mo |
| Élèves | 957 | ~1 Mo | 29,8 Mo | 28,8 Mo |
| Cours | 827 | 3,4 Mo | 3,4 Mo | 0 |

L'écran Cours › Liste charge les élèves et les professeurs en entier : il passerait d'environ
7 Mo à **environ 38 Mo**. Le serveur, lui, lit ces 31 Mo depuis la base et les encode en JSON à
chaque fois, même pour les écrans qui n'affichent aucun avatar. Il s'agit en outre de photos de
mineurs : elles ne devraient circuler que là où elles sont affichées.

**Recommandation.** Elle ne dépend ni de la pagination au serveur ([SEP-5](#sep-5)), ni d'un
changement du stockage.

1. **Ne jamais renvoyer la photo dans une liste ni dans une liste de choix,** seulement dans la
   fiche. Côté ORM, la colonne est chargée à la demande (`deferred`), pour que lire une liste
   d'élèves ne lise même pas les photos dans la base.
2. **Une vignette calculée à l'enregistrement.** Quand une photo est enregistrée, le serveur en
   tire une vignette de 128 px (3 à 6 Ko), rangée dans une seconde colonne, elle aussi chargée à
   la demande. C'est le principe d'`avatar_128` dans Odoo. Pillow est déjà installé, par
   WeasyPrint.
3. **Une adresse dédiée par avatar,** par exemple `/api/avatar/{base}/{ressource}/{id}?v=<empreinte>`.
   - **La base est dans l'adresse,** et non dans l'en-tête `X-Skolastix-Database` : une balise
     `<img>` ne peut pas envoyer d'en-tête. Le cookie de session, lui, part avec l'image.
   - **Les droits sont ceux d'une lecture ordinaire** de l'enregistrement : les règles d'accès de
     l'ORM s'appliquent.
   - **Un cache HTTP qui ne redemande rien.** L'empreinte de la vignette est dans l'adresse :
     quand la photo change, l'adresse change. La réponse peut donc porter
     `Cache-Control: private, max-age=31536000, immutable`, sans aller-retour de validation.
     `private`, parce que ce sont des données personnelles qu'aucun cache partagé ne doit garder.
   - La ligne de liste et la liste de choix ne renvoient que l'empreinte (une dizaine
     d'octets), ou rien si l'enregistrement n'a pas de photo.
4. **Afficher l'avatar avec `<img loading="lazy">`.** Seules les photos visibles sont
   téléchargées, et une seule fois grâce au cache.
5. **Un test qui borne la taille des réponses de liste,** sur le modèle des tests de nombre de
   requêtes ([TRANS-1](#trans-1)), avec des photos dans les données du test.

**Une requête par avatar : pourquoi on y gagne quand même.** Le widget `many2one_avatar` fera une
requête pour la liste, puis une par avatar visible, en parallèle sur une seule connexion
(HTTP/2, que fournit Caddy). Le gain ne se compte pas en nombre de requêtes, mais en **quelles**
photos et à **quelle taille** :

| | Aujourd'hui | Après |
|---|---|---|
| Photos transférées | toutes celles de **toute** la table liée (957 élèves) | celles **visibles à l'écran**, une vingtaine, grâce à `loading="lazy"` |
| Taille par photo | la photo entière, 30 Ko | la vignette, 3 à 6 Ko |
| Total pour l'écran | ~29 Mo | ~100 Ko |
| Visite suivante, ou après une modification | tout est retéléchargé | **aucune requête** : l'adresse change avec la photo, le navigateur garde la vignette |
| Affichage | la liste attend les 29 Mo | les noms s'affichent tout de suite, les visages arrivent ensuite |

**Une réserve : le coût fixe d'une requête.** Une requête minimale coûte aujourd'hui environ
26 requêtes SQL et 16 ms au serveur, à cause de la chaîne d'authentification (voir la ligne
« surcoût fixe » des mesures de la section 7). Au premier affichage, 20 avatars coûteraient donc
environ 520 requêtes SQL et 0,3 s de calcul serveur, répartis en parallèle. C'est bien moins que
lire et encoder 29 Mo, mais ce n'est pas rien. Trois parades possibles :

1. **Alléger la route d'avatar (recommandée).** Elle vérifie la session et le droit de lecture
   de l'enregistrement, sans résoudre tout le contexte de l'utilisateur. Avec le cache HTTP, ce
   coût ne se paie qu'une fois par photo et par navigateur. Réduire le surcoût fixe profiterait
   d'ailleurs à toutes les routes.
2. **Grouper les avatars d'une page.** Une route `?ids=1,2,3…` renvoie toutes les vignettes de la
   page en une réponse. On a une requête au lieu d'une vingtaine, mais le cache du navigateur
   devient moins efficace : la même photo, dans deux pages différentes, est téléchargée deux fois.
3. **Mettre la vignette directement dans la ligne,** seulement pour les colonnes affichées en
   avatar : environ 5 Ko par ligne, soit environ 400 Ko pour une page de 80 lignes. Il n'y a
   aucune requête en plus, mais aussi aucun cache d'une page ou d'une visite à l'autre.

**Faut-il stocker les photos hors de la base, sur le système de fichiers ?** Non, pas pour des
photos.

- **Le problème n'est pas le stockage, c'est la lecture et l'envoi.** Une fois la colonne
  chargée à la demande et la vignette servie à part, les listes ne touchent plus aux photos.
- **Le volume reste modeste.** 957 photos de 22 Ko, plus leurs vignettes, font environ 25 Mo par
  base. SQLite et PostgreSQL le portent sans difficulté. PostgreSQL range même déjà les grandes
  valeurs à part, hors de la ligne (TOAST), sans rien demander.
- **Le système de fichiers aurait un coût durable :**
  - la sauvegarde et la restauration doivent copier la base **et** un dossier, et rester
    cohérentes entre les deux ;
  - la duplication, la suppression et le renommage d'une base se compliquent d'autant ;
  - le stockage à froid des années archivées et le déplacement d'une base entre cellules, prévus
    par le [plan multi-base](plan_montee_en_charge_multi_base.md), deviennent plus délicats ;
  - avec plusieurs serveurs, il faut un stockage partagé (NFS, stockage objet) ;
  - il faut un nettoyage des fichiers orphelins.
- **À reconsidérer** si l'application stocke un jour de gros documents (PDF numérisés, pièces
  jointes de plusieurs Mo), ou si les binaires dépassent de l'ordre du gigaoctet par base. Il
  faudrait alors un stockage objet, avec des clés dérivées du contenu, plutôt qu'un dossier par
  base.

<a id="front-2"></a>
#### FRONT-2 — Critique à grande échelle : réactivité profonde sur de gros volumes (revérifié)

- **Dans chaque cellule many2one.** `SearchableSelect.vue:346-353` a un
  `watch(..., { deep: true })` sur des options qui embarquent **l'enregistrement complet**
  (`toFkOptions`, `App.vue:698`, dans un `ref` profond). Chaque instance parcourt tous les champs
  de tous les enregistrements liés : **281 ms par cellule** mesurés dans le navigateur avec les
  827 cours, 5,6 s pour 30 cellules.
- **Sur toute la liste.** `GenericList.vue:2685-2697` fait un `watch` profond sur `props.items`
  alors qu'il ne compare que des identifiants : 363 à 436 ms à chaque remplacement de la liste
  des cours.
- **Le schéma OpenAPI** (2,2 Mo) et les caches de relations sont dans des `ref` profonds.

**Recommandation.**

- Retirer les `deep` (la référence du tableau change déjà à chaque rechargement).
- Passer en `shallowRef` `fkOptionsCache`, `genericItems`, `openApiSpec` et les collections de
  `stores/data.ts`.
- Appliquer `markRaw` sur `rawData`.

<a id="front-3"></a>
#### FRONT-3 — Majeure : copie de tous les cours à chaque glisser-déposer (revérifié)

`timetable.ts:511` : `JSON.parse(JSON.stringify(courses.value))`, **avant** la mise à jour
optimiste. La variable produite est inutile, car `snapshotPlaces([courseId])`, à la ligne
suivante, suffit pour annuler.

Coût mesuré : 81 à 136 ms par dépôt sur la démo, et 670 à 785 ms avec 4 000 cours. Cela
contredit le principe « glisser-déposer instantané, comme une application de bureau ».

**Recommandation.** Supprimer la ligne.

<a id="front-4"></a>
#### FRONT-4 — Majeure : pages chargées l'une après l'autre, sans annulation, sans projection

- **En série.** `fetchAllGenericItems` enchaîne les pages de 500 et recopie le tableau à chaque
  page (`concat`).
- **Sans annulation.** Aucun `AbortController` dans tout `src`, et le `signal` de TanStack n'est
  pas transmis à `fetch`.
- **Sans projection.** Un cours pèse 4,15 ko, dont 2,5 ko pour le seul `student_previews`, même
  quand la liste ne l'affiche pas.

**Recommandation.**

- **Court terme** : pages en parallèle après la première, `signal` transmis à `fetch`, champs
  calculés lourds retirés des listes.
- **Cible** : pagination, tri et filtre au serveur, pour toutes les listes d'une ressource
  ([SEP-5](#sep-5), temps 2).

<a id="front-5"></a>
#### FRONT-5 — Majeure : visualiseur

- **Recherche des cours par cellule.** `getCoursesAt` (`TimetableGrid.vue:893-898`) filtre tous
  les cours **pour chaque cellule** à chaque rendu, en O(cellules × cours) : le coût explose en
  mode « une grille par ressource ».
- **Volet non virtualisé.** Le volet des cours à placer rend tous les cours, soit des milliers
  avant le premier calcul.
- **Rechargement complet après chaque modification.** `loadData` recharge 8 ressources, dont
  `courses` en entier.

Le widget de grille est exclu de l'axe « généricité », mais pas de l'axe « performance ».

**Recommandation.** Un `computed` `Map<timeslot_id, Course[]>`, un volet virtualisé, et une mise
à jour ciblée par les cours renvoyés par le serveur (`applyServerCourses` existe déjà).

<a id="front-6"></a>
#### FRONT-6 — Mineures

**1. Libellés demandés un par un (N+1).** `services/displayNames.ts:15` (`fetchDisplayName`)
demande le nom d'**un** enregistrement par requête (`GET /{ressource}/{id}/display_name`). Il sert
quand une valeur n'est pas dans les options d'un widget de relation : source filtrée, droit de
lecture restreint, options pas encore chargées. `GenericList.vue:2146-2150` l'appelle **en boucle**
pour chaque identifiant manquant des groupes, et `useRelationAutocomplete.ts:206` en parallèle
pour chaque valeur manquante d'un champ. Regrouper une liste par une relation dont 200 valeurs
manquent part en 200 requêtes, chacune avec son surcoût fixe d'environ 26 requêtes SQL. De plus,
chaque réponse réécrit tout l'objet `resolvedGroupLabels`, d'où 200 recalculs des groupes.

*Recommandation* (retenue le 2026-12-29) :
- **Le nom renvoyé avec chaque ligne :** `[id, display_name]` pour tout champ de relation, comme
  Odoo ([SEP-5](#sep-5), temps 1). Le serveur, qui charge déjà l'enregistrement, fournit le nom
  selon la règle de [SEC-4](#sec-4) : noms lus en lot, seulement pour les identifiants présents
  dans des lignes que l'utilisateur peut lire. Il n'y a ni route ni requête
  de plus, et cela vaut pour toutes les ressources à la fois.
- **Plus de route de libellé du tout :** une valeur de relation vient toujours soit d'une ligne,
  avec son nom, soit d'une liste de choix (`name_search`), avec son nom. La route
  `/{ressource}/{id}/display_name` et `services/displayNames.ts` sont supprimés, ce qui ferme en
  même temps une fuite de données ([SEC-4](#sec-4)). Ce point est avancé en vague 0.

**2. Schéma rechargé à chaque ouverture.** `/api/ui/schema` pèse 2,2 Mo bruts (101 ko compressé).
Le serveur garde déjà en mémoire une copie par langue et par ensemble de modules actifs
(`ui_endpoints.py:292-309`), mais il **réencode 2,2 Mo de JSON à chaque appel**, et la réponse n'a
ni `ETag` ni `Cache-Control` : le navigateur la retélécharge à chaque ouverture de l'application.
Par ailleurs, `App.vue:607` et `llm_base/context.ts:62` la chargent chacun de leur côté : deux
fois avec l'assistant IA.

*Recommandation :*
- **Une version du schéma**, empreinte de la version de l'application, des modules actifs de la
  base et de la langue. Le serveur la calcule en même temps qu'il met le schéma en mémoire, avec
  le JSON **déjà encodé et compressé**, pour ne plus le réencoder à chaque appel.
- **Une adresse versionnée** : `whoami`, déjà appelé au démarrage, donne la version, et le front
  demande `/api/ui/schema?v=<version>`. La réponse porte `Cache-Control: private, max-age=31536000,
  immutable` : le navigateur ne la retélécharge que si l'application, les modules ou la langue
  changent. Installer ou activer un module change la version (`core/modules/activation.py`).
- **Un seul chargement côté front** : une requête TanStack partagée (clé `['uiSchema']`), lue par
  `App.vue` et par l'assistant IA par le crochet `AppHost`, au lieu de deux chargements séparés.

**3. Pages hors application dans le chunk d'entrée.** `main.ts:5-13` importe **statiquement**
`App.vue` et les sept pages hors application : choix de la base, connexion, connexion maître,
console d'instance, réinitialisation et changement de mot de passe, réglage des notifications. La
page de connexion télécharge donc toute l'application, et chaque écran de l'application télécharge
la console d'instance, qui ne sert qu'aux administrateurs.

*Recommandation :* chargement à la demande dans le routeur
(`component: () => import('./pages/Login.vue')`), y compris pour `App.vue`. Le chunk d'entrée ne
garde que Vue, le routeur, l'internationalisation et le thème. Mesurer avant et après avec le
rapport de taille du build.

**4. Dépendance inutile.** `vue3-swatches` est déclaré dans `package.json:27`, mais n'est importé
nulle part. Le sélecteur de couleur des listes est le composant maison `color-swatch-picker`, et
le commentaire de `GenericListRow.vue:111` qui parle de `vue3-swatches` est périmé.

*Recommandation :* retirer la dépendance et le commentaire, puis ajouter à la CI un contrôle
des dépendances inutilisées, par exemple `knip` ou `depcheck` ([TRANS-2](#trans-2), point 1).

**5. WASM recompilé à chaque calcul.** Le moteur WebAssembly pèse 9,6 Mo
(`klepsydrix_solver_wasm_bg.wasm`). `useClientSolve.ts:89` crée un **nouveau** Worker pour chaque
passe de calcul et le termine ensuite. Chaque Worker appelle `init()`, qui recompile le module.
Un calcul en deux passes (gel souple, ou pipeline « Optimiser ») compile donc deux fois. Le Worker
de la heatmap (`useLocalHeatmap.ts:47`), lui, est gardé, mais il compile sa propre copie. Le
téléchargement, en revanche, n'a lieu qu'une fois, grâce au cache HTTP. Chrome garde aussi en
cache le code compilé d'un WASM chargé en flux, ce qui atténue le coût, mais tous les navigateurs
ne le font pas. *Le coût réel de la compilation n'a pas été mesuré.*

*Recommandation* (retenue le 2026-12-29) : **compiler le moteur une seule fois par page, et
transmettre le module compilé à chaque Worker.** Chaque Worker reste créé pour une passe et terminé
ensuite, comme aujourd'hui.

*Une passe, un calcul.* Un **calcul**, c'est ce que lance l'utilisateur (« Générer », « Placer la
sélection », « Optimiser »). Il comporte une ou deux **passes** : le placement d'une sélection fait
une passe stricte, puis une passe en gel souple s'il reste des cours non placés ; « Optimiser »
enchaîne le placement des cours puis l'affectation des salles. Aujourd'hui, chaque passe crée son
Worker, et chaque Worker recompile le moteur.

*Compiler et instancier sont deux choses distinctes,* et c'est ce qui permet de supprimer la
recompilation sans garder de mémoire inutilement :
- **Le module compilé** (`WebAssembly.Module`), c'est le code machine du moteur. Sa taille est
  fixe : elle ne dépend pas de l'établissement et ne grandit pas.
- **L'instance**, c'est ce module en marche, avec sa mémoire de travail. Cette mémoire est un seul
  bloc, qui grandit quand le moteur en a besoin et **ne rétrécit jamais**, même quand le moteur
  n'utilise plus cette place. Pendant un calcul, le moteur y garde le problème, la meilleure
  solution et ses structures de recherche : le bloc atteint la taille du plus gros calcul. Seul
  l'arrêt du Worker rend cette mémoire au système.
- **Instancier un module déjà compilé est presque immédiat** : il ne reste qu'à préparer la
  mémoire et à relier le code.

*Ce qui est recommandé :*
- **Au premier besoin,** le fil principal compile le moteur avec
  `WebAssembly.compileStreaming(fetch(url))`. La compilation se fait en arrière-plan pendant le
  téléchargement, sans figer l'interface. Le serveur sert déjà le `.wasm` en `application/wasm`
  (`spa.py:64`), ce que la compilation en flux exige. Le module est gardé pour toute la durée de
  la page.
- **Chaque Worker reçoit ce module** par `postMessage`, sans recompilation : un module compilé se
  transmet à un Worker. Il appelle `init({ module_or_path: module })`, que le code généré par
  wasm-bindgen accepte (`klepsydrix_solver_wasm.js:544`).
- **Le Worker de la heatmap** (`useLocalHeatmap.ts:47`) reçoit le même module : une seule
  compilation pour toute la page, au lieu d'une par Worker.
- **Le cycle de vie des Workers de calcul ne change pas.** Chacun est créé pour une passe et
  terminé ensuite : sa mémoire de travail est rendue au système à chaque fois.

*Pourquoi pas plutôt garder le Worker de calcul d'un calcul à l'autre.* Cela éviterait aussi la
recompilation, mais le Worker garderait sa mémoire de travail, au niveau du plus gros calcul, pendant
que l'utilisateur fait autre chose, peut-être des heures. Sur un ordinateur modeste ou une
tablette, cette mémoire manquerait au reste de l'application. Avec le module partagé, on garde
seulement le code, de taille fixe, et jamais la mémoire de travail. Garder le Worker d'une passe à
l'autre d'un même calcul devient alors inutile : instancier coûte presque rien.

*Mesurer avant et après,* pour connaître le gain : le temps d'`init()` dans le Worker, sur Firefox
et sur Chrome, la durée totale d'un calcul en deux passes sur la base de démo, et la mémoire de la
page et du Worker à la fin d'une passe (outil Mémoire du navigateur).

### Jusqu'où ça tient (extrapolé à partir des coûts mesurés)

1. **Les relations chargées en entier cèdent en premier** : c'est déjà le facteur limitant sur la
   démo. Pour un lycée de 2 500 élèves et 3 000 cours, on dépasse 15 Mo par navigation vers
   Cours, Classes ou Professeurs.
2. **Le glisser-déposer** devient perceptible au-delà d'environ 1 500 cours, et gênant vers
   4 000 (correctif d'une ligne).
3. **Une colonne many2one vers une grosse ressource** est inutilisable dès environ 1 000
   enregistrements liés avec 30 lignes affichées.
4. **Les listes plates** tiennent jusqu'à environ 20 000 lignes en rendu virtuel, mais le `watch`
   profond coûte environ 1,5 s par modification à cette taille. Le regroupement n'est pas
   virtualisé.
5. **Le WASM n'est pas un goulot** : 2 Mo une fois, puis cache.

## 7. Performance et passage à l'échelle du back — 2 / 5

### Points forts

- **Collections chargées en groupe** dans les listes (`selectinload`, `generic.py:452-456`).
- **Droits filtrés en SQL**, calculés une fois par requête.
- **Calcul dans le navigateur par défaut** : le serveur n'est pas chargé par les résolutions.
- **Exécuteur de calculs bien conçu** :
  - file en base avec transitions atomiques ;
  - nombre de calculs simultanés borné ;
  - processus isolés, recyclés tous les 20 calculs ;
  - limites de temps ;
  - verrou global de Python (GIL) libéré pendant le calcul Rust.
- **PDF dans un pool de processus** ; les routes LLM ferment la session SQL avant l'appel réseau.
- **Caches des menus et du schéma traduit** ; session par cookie signé, compatible avec plusieurs
  workers.
- **Déplacer un cours est rapide** : 25 ms, environ 85 requêtes.

### Mesures (copie de la base de démo, administrateur)

| Opération | Requêtes SQL | Temps | Réponse |
|---|---|---|---|
| Lecture simple (`GET timeslots/1`, surcoût fixe) | 26 | 16 ms | — |
| Liste `parents` (1 000 lignes) | **27** | 88 ms | 768 ko |
| Liste `teachers` (89 lignes) | **3 292** | 0,65 à 2,3 s | 214 ko |
| Liste `courses`, page 2 (327 lignes) | 2 368 | **15 s** (1,15 s avec un index) | 1,4 Mo |
| **Ouverture de la grille** (8 appels) | **10 169** | **20,6 s** (3,8 s avec un index) | 3,8 Mo |
| **Score, appelé après chaque dépôt** | **10 118** | **2,3 à 2,9 s** | 2 ko |
| Heatmap serveur, 1 cours | 10 118 | 11,8 s | 38 ko |
| Problème du solveur | 11 117 | 2,7 s | 1,1 Mo |
| Liste `teachers` ou `divisions`, utilisateur « Consultation » | — | **erreur 500** | — |
| Préparation d'une base au démarrage | 124 par base | 15 ms par base | +1,2 Mio de mémoire par base |

La ligne « parents » montre que **le moteur générique est bon** : ce sont les champs calculés et
la collecte du solveur qui coûtent.

### Constats

<a id="back-1"></a>
#### BACK-1 — Critique : N+1 dans la collecte des données du solveur, appelée à chaque glisser-déposer

**Le coût.** `GET /api/timetable/score` fait 10 118 requêtes :

- 827 chargements à la demande pour **chacune** de dix relations du cours (professeurs, classes,
  groupes, parties de classe, périodes, matières, parent…) ;
- 1 910 lectures des liens élève–partie de classe, une par élève.

On ne trouve aucun `selectinload` ni `joinedload` dans `timetable_solver` ni dans
`timetable_base`.

**Le déclencheur.** Le front appelle ce score **après chaque dépôt, même en mode client**
(revérifié). Le module de calcul enregistre le crochet `fetchScore: api.fetchTimetableScore`
(`frontend/src/modules/timetable_solver/solver.ts:428`), qui appelle toujours
`GET /api/timetable/score`, quel que soit le mode. `timetable.ts` l'appelle à 8 endroits :
dépôt, échange, redimensionnement, inversion A/B, verrouillage, vidage de la grille… En mode
client, la heatmap passe déjà par le worker WASM (`useLocalHeatmap.ts`), mais le score n'y
passe pas.

**Impact.** Environ 2,5 s de CPU Python par dépôt. Sur PostgreSQL, il faut y ajouter environ
10 000 allers-retours réseau. 100 utilisateurs qui déposent un cours toutes les 10 s demandent
environ 25 cœurs, alors que l'instance n'en exploite qu'un ([BACK-8](#back-8), point 1).

**Recommandation.**

1. **Priorité absolue (décision du 2026-12-29) : calculer le score dans le Worker WASM en mode
   client.** Le serveur n'est alors plus sollicité par un dépôt, en dehors de l'écriture du
   déplacement elle-même : plus de 10 118 requêtes SQL ni de 2,5 s de calcul serveur à chaque
   glisser-déposer. L'essentiel existe déjà :
   - **le calcul du score détaillé est déjà écrit en Rust.** Côté serveur, `score_course_placement`
     (`klepsydrix_solver_py/src/course_placement.rs:541-584`) appelle `analyze()` du cœur commun et
     renvoie le total et le détail par règle (`hard`, `medium`, `soft`, nombre de cas), sous les
     mêmes noms que Timefold. Il suffit d'exposer la même fonction au WASM, par exemple
     `course_placement_score(json, overrides_json)` dans `klepsydrix_solver_wasm`, une trentaine
     de lignes. Le score affiché est alors **identique par construction** à celui du serveur, puisque
     c'est le même code ;
   - **le problème est déjà en cache dans le Worker de la heatmap** (`useLocalHeatmap.ts`), tenu à
     jour par les déplacements confirmés (`recordOverride`) et vidé à toute autre modification
     (`invalidate`). Le score réutilise ce cache et ces deltas : le Worker reçoit un nouveau type de
     message, `score`, à côté de `heatmap` ;
   - **le crochet `fetchScore`** (`timetable_solver/solver.ts:428`) choisit la source selon le mode,
     comme le fait déjà `fetchHeatmap` juste en dessous : le Worker en mode client, la route
     serveur sinon ;
   - **le résumé affiché dans l'infobulle du badge** (`summary`), aujourd'hui rédigé en français
     par le serveur (`_explain_timetable_score_solverforge`), est construit côté front à partir du
     détail, avec `$gettext`. Il devient ainsi traduisible.

   *Deux points à vérifier pendant le chantier :*
   - **Chaque modification de la grille doit soit déclarer son delta, soit vider le cache.**
     Aujourd'hui, seuls trois endroits de `timetable.ts` déclarent un déplacement
     (`notifyCourseMoved`, lignes 535, 594 et 787). Il faut vérifier que l'échange de deux cours, le
     changement de durée, l'inversion des semaines A et B, le verrouillage et le vidage de la grille
     vident bien le cache. Sinon, la heatmap est déjà fausse après ces actions, et le score le serait
     aussi. Le changement de durée en particulier n'entre pas dans le delta actuel
     (`CourseOverride` : cours, créneau, semaine).
   - **Un cache vidé se reconstruit par `GET .../problem`,** qui coûte aujourd'hui 11 117 requêtes
     et 2,7 s au serveur. Ce coût n'est plus payé à chaque dépôt, mais seulement après une
     modification sans delta : le point 2 le réduit à son tour.

   *Effort :* un à deux jours. Le gain est immédiat sur chaque dépôt, en mode client, qui est le
   mode par défaut.
2. Charger en lot dans la collecte : `selectinload` sur les dix relations, et une requête unique
   pour les élèves des parties de classe. C'est utile au mode serveur, à la construction du problème
   et au score serveur, qui reste la source en mode serveur.
3. Ajouter un test qui borne le nombre de requêtes de ces routes, sur le modèle de
   `tests/test_list_prefetch.py`, et un test qui vérifie que le score du WASM égale celui du serveur
   sur la base de démo.

<a id="back-2"></a>
#### BACK-2 — Critique : champs calculés évalués ligne par ligne, sans projection

`sqla_to_dict` (`generic.py:53-139`) évalue **tous** les champs calculés et liés de **chaque**
ligne. Il n'existe pas de paramètre `fields=`. Les cas les plus coûteux :

- **Cours** : `student_ids` et `student_previews` recalculent chacun la composition des élèves,
  deux fois par cours, en refaisant le calcul (`timetable_base/models/course.py:431-530`). Cela fait
  5 893 requêtes pour 827 cours.
- **Professeurs** : la propriété `constraint_record` (`teacher.py:76`) refait sa requête **pour
  chacun des 18 champs liés**, soit 1 602 requêtes pour 89 professeurs. Même schéma pour les
  classes.
- **Élèves** : un many2one vers `parents` est lu ligne par ligne.

**Recommandation.**

- Un paramètre `fields=`, comme le `read(fields)` d'Odoo.
- Une projection légère pour la grille.
- **Des champs calculés « par lot »** (retenus le 2026-12-29). Aujourd'hui, un champ calculé est
  une propriété Python (`@exposed` + `@property`) évaluée **ligne par ligne** par `sqla_to_dict` : si elle interroge la
  base, une page de N lignes coûte N requêtes de plus, voire N fois plusieurs. Un champ calculé
  « par lot » se déclare au contraire comme une méthode de **classe**, qui reçoit **toutes** les
  lignes de la page et renvoie un dictionnaire `{id: valeur}`. C'est le principe des méthodes
  `compute` d'Odoo, qui travaillent sur un ensemble d'enregistrements. Pour `student_ids` des
  cours : au lieu de résoudre les élèves cours par cours, la méthode charge en deux ou trois
  requêtes les parties de classe, les classes et les liens élèves de **tous** les cours de la page
  (`WHERE course_id IN (…)`), puis répartit le résultat en mémoire. Le nombre de requêtes ne
  dépend plus du nombre de lignes. `sqla_to_dict` appelle cette méthode une fois par page avant de
  sérialiser les lignes, et la propriété actuelle reste pour un enregistrement isolé.
- **Pas de cache maison : laisser SQLAlchemy faire son travail** (décision du 2026-12-29). Une
  mémoïsation par requête avait été envisagée ; elle est écartée, parce qu'elle ajouterait une
  gestion de cache propre au projet, à invalider à la main, alors que SQLAlchemy en a déjà une.
  - **Ce que SQLAlchemy garde déjà en mémoire, pendant une requête :** chaque enregistrement chargé
    une seule fois par clé (la « carte d'identité » de la session), et chaque **relation** une fois
    chargée, qui reste sur l'objet tant qu'il n'est pas expiré. Une relation se charge aussi en lot
    pour toute une page (`selectinload`), ce que la liste générique fait déjà pour les collections
    (`generic.py:456`, commit `bebd402`).
  - **Ce qu'il ne garde pas :** une requête écrite à la main dans une propriété
    (`session.query(...)`, `db.execute(select(...))`) part en base à chaque appel. C'est la vraie
    cause des deux cas mesurés.
  - **`constraint_record`** (`Teacher` et `Division`) est une propriété qui fait sa requête à chaque
    lecture : 18 requêtes identiques par professeur, soit 1 602 pour 89. Devenue une **relation**,
    par le mixin `HasResourceConstraint` de [GEN-6](#gen-6), elle est chargée une fois par
    SQLAlchemy, et en lot pour toute la page.
  - **La composition des élèves d'un cours** (`Course._resolve_roster`, deux fois par cours, pour
    `student_ids` et `student_previews`) est calculée une seule fois par page par la méthode « par
    lot » ci-dessus, qui fournit les deux champs à partir du même résultat. En dehors des listes,
    pour un cours isolé, le double calcul reste, mais il ne porte que sur un enregistrement.
  - **La règle à retenir :** une propriété exposée ne fait pas de requête. Elle lit des relations,
    que SQLAlchemy met en cache et charge en lot, ou elle passe par une méthode « par lot ».
- Avec la projection `fields=` du premier point, un champ calculé qui n'est pas demandé n'est même
  plus évalué : la liste des cours, qui n'affiche pas `student_previews`, ne le calcule plus du
  tout.

<a id="back-3"></a>
#### BACK-3 — Majeure : 136 clés étrangères métier sur 180 sans index

L'agent l'a vérifié par `PRAGMA index_list` sur la base de démo. Parmi les colonnes non indexées :
`student_class_part_links.student_id`, `courses.timeslot_id`, `courses.subject_id`,
`courses.parent_id` et `students.division_id`.

La requête de composition des élèves fait alors un parcours complet de la table **par élève** :
74 ms par appel, 248 appels, soit **10,2 s** pour une seule page de cours. Avec un index sur
`student_id`, créé sur la copie : **1,0 ms**. La grille passe de **20,6 s à 3,8 s**.

À l'inverse, 95 index `ix_*_id` doublent inutilement la clé primaire
(`primary_key=True, index=True`) et ralentissent chaque écriture.

**Recommandation.** Indexer par défaut toute colonne `ForeignKey` (le mécanisme de schéma des
modules ajoute déjà les index manquants aux bases existantes) et retirer `index=True` sur `id`.

<a id="back-4"></a>
#### BACK-4 — Majeure : taille de page sans plafond

`limit: int = Query(100, ge=1)` n'a pas de borne haute (`generic.py:400`, revérifié). Un seul
`GET /api/generic/courses?limit=100000` occupe 20 s de CPU sur l'unique worker, **pour toutes les
bases de l'instance**, et il suffit du droit de lecture.

**Recommandation.** `le=1000`.

<a id="back-5"></a>
#### BACK-5 — Majeure (bogue) : erreur 500 des listes pour un utilisateur restreint

Pour un utilisateur à droits restreints, `prefetch_for_serialization`
(`core/system_mode.py:331-335`, revérifié) précharge les relations des champs liés par
`selectinload(getattr(cls, relation))`. Sur `Teacher` et `Division`, la relation visée est
`constraint_record`, qui est une **propriété Python** et non une relation de l'ORM. Résultat :
`ArgumentError: expected ORM mapped attribute`, donc une erreur 500 sur `teachers` et `divisions`
pour le groupe « Consultation ».

**Correctif.** Ne retenir que les noms présents dans `sa_inspect(cls).relationships`. Ajouter le
test avec un utilisateur restreint.

<a id="back-6"></a>
#### BACK-6 — Majeure : coût fixe par base non borné

- **Un pool de connexions par base, jamais libéré.** `engine_for` crée un pool
  (`pool_size=5`, plus 10 en débordement) par base et par worker (`db_registry.py:74-79`).
- **Démarrage séquentiel.** Le démarrage prépare **toutes** les bases l'une après l'autre avant
  de servir (`main.py:72-79`), sous un verrou global.

Mesure sur 30 bases : 15 ms, 124 requêtes et 1,2 Mio de mémoire par base, et une connexion
inactive gardée ouverte par base.

**Projection** : à 1 000 bases, 15 s de démarrage par worker en SQLite (bien plus en
PostgreSQL), 1,2 Gio par worker et 1 000 connexions inactives par worker. Après une montée de
version, 1 000 sauvegardes et mises à niveau **avant la première requête servie**.

Ce point est déjà identifié par
[`plan_montee_en_charge_multi_base.md`](plan_montee_en_charge_multi_base.md) (lots 1 et 2).

<a id="back-7"></a>
#### BACK-7 — Majeure : SQLite sans WAL, sans `busy_timeout`, clés étrangères non appliquées

La base de démo est en `journal_mode=delete` et `foreign_keys=0`. Aucun `PRAGMA` n'est posé à la
connexion (le seul écouteur pose la collation, `base.py:35-38`). Conséquences :

- en mode journal, un commit bloque les lecteurs ;
- un gros import ou l'écriture d'un résultat de calcul fait échouer les autres écritures après
  5 s (« database is locked ») ;
- les `ON DELETE CASCADE` du schéma ne sont pas appliqués par SQLite, et seule la cascade Python
  tient l'intégrité.

**Recommandation.** `journal_mode=WAL`, `busy_timeout=10000`, `synchronous=NORMAL` et
`foreign_keys=ON`, après passage des tests.

<a id="back-8"></a>
#### BACK-8 — Mineures

**1. Une instance plafonne à un cœur.** Par défaut, un seul worker uvicorn
(`SKOLASTIX_WORKERS=1`, `deploy/deb/skolastix.service:19`). Avec deux calculs de score en continu,
la latence d'une lecture simple **sur une autre base** passe de 5 à 19 ms. Un deuxième worker
refuse de démarrer avec le réglage par défaut (`timetable_solver.server_executor: in_web`), car
l'exécuteur des calculs vit alors dans le site. La voie existe et elle est documentée
(`server_executor: separate`, puis plusieurs workers), mais ce n'est pas le réglage par défaut.

*Recommandation :*
- **D'abord, retirer la charge plutôt qu'ajouter des cœurs.** Le score calculé dans le Worker
  WASM ([BACK-1](#back-1), priorité numéro 1) supprime l'essentiel du calcul serveur pendant le
  travail sur la grille. Les N+1 corrigés ([BACK-2](#back-2), [BACK-3](#back-3)) font le reste.
  Ce sont eux qui occupent aujourd'hui le cœur unique.
- **Ensuite, faire de l'exécuteur séparé le réglage par défaut des paquets** (`.deb`, unités
  systemd) : `server_executor: separate`, et `SKOLASTIX_WORKERS` égal au nombre de cœurs, plafonné
  par exemple à 4. Le développement garde `in_web`, plus simple.
- **Préalable : rien d'important ne doit vivre dans la mémoire d'un seul worker.** Le limiteur de
  débit (`core/rate_limit.py`) compte **en mémoire du processus**, de son propre aveu : avec
  4 workers, un attaquant aurait quatre fois plus d'essais pour deviner un mot de passe ou
  déclencher des courriels. Il doit passer en base, ou dans un stockage partagé, avant ce
  changement. Les caches en mémoire (schéma, traductions, menus) peuvent rester par worker : ce ne
  sont que des copies.

*Fait le 2026-12-30* (vague 3, `suivi_audit_architecture.md`, entrée 29), **sans le préalable** :
décision de l'utilisateur du 2026-12-30, le limiteur de débit reste en mémoire de chaque worker,
ses plafonds multipliés par le nombre de workers (4 au plus) sont documentés, sa fenêtre passe de
15 minutes à 1 heure, et fail2ban reste la protection principale. Paquet : exécuteur à part par
défaut (ajouté à une configuration qui n'en dit rien, jamais imposé), un worker par cœur, 4 au plus.

**2. Routes `async def` bloquantes.** Une route `async def` s'exécute **sur la boucle
d'événements** du worker : tant qu'elle fait un travail synchrone, aucune autre requête de ce
worker n'avance. Une route `def`, elle, est exécutée par FastAPI dans un fil à part. Deux routes
sont concernées :
- **`create_database`** (`instance_endpoints.py:118`) crée la base, installe les modules et charge
  les données de départ en synchrone : environ 3 s pendant lesquelles **tout le worker est figé**,
  pour tous les établissements.
- **`password_reset_request`** (`auth_endpoints.py:126`) fait ses requêtes SQL sur la boucle
  d'événements, puis attend l'envoi du courriel.

Les autres `async def` sont correctes : `generate_report` et les routes de l'assistant IA passent
leur travail synchrone par `run_in_threadpool`, et `oidc_callback` n'attend que le fournisseur
d'identité.

*Recommandation :*
- passer `create_database` en `def` ;
- passer la partie SQL de `password_reset_request` dans `run_in_threadpool`, ou la route entière
  en `def` ;
- **faille trouvée en chemin, dans `password_reset_request` :** la route répond toujours la même
  chose, pour ne pas révéler quels identifiants existent. Mais elle **attend l'envoi du courriel**
  (`await send_password_reset_email`) **seulement quand le compte existe**. Le temps de réponse
  révèle donc l'existence du compte : quelques centaines de millisecondes de plus quand le serveur
  de messagerie répond. Il faut envoyer le courriel **après** la réponse (`BackgroundTasks` de
  FastAPI), pour que le temps de réponse soit le même dans les deux cas ;
- ajouter un test d'architecture qui refuse une route `async def` appelant directement la session
  SQL.

**3. Surcoût fixe de 26 requêtes par lecture.** Une lecture minimale (`GET
/api/generic/timeslots/1`) fait 26 requêtes SQL. Relevé du 2026-12-29 :

| Requêtes | Table | Cause |
|---|---|---|
| 10 | `res_groups` | parcours des groupes de l'utilisateur et de leurs groupes impliqués, **une requête par groupe** (`access_control.py:76-89`, chargement paresseux de `implied_groups`) : 5 requêtes, **refaites à l'identique après le commit** de `get_write_token` |
| 4 | `users` | le même utilisateur relu 4 fois par sa clé : une fois après le commit, deux fois autour de la mise à jour de `last_login_at` propre à la mesure |
| 2 | `user_identity_providers` | identité de connexion |
| 2 | `exclusive_mode_state` | `_ensure_row`, puis lecture du jeton d'écriture (`get_write_token`) |
| 2 | `ir_model_access` | droits de lecture des groupes |
| 2 | `system_settings` | deux paramètres lus un par un |
| 1 | `user_identity_providers` | `UPDATE last_login_at` : **artefact de la mesure** (session simulée avec une heure de connexion nouvelle à chaque requête), absent en production |
| 3 | autres | modules actifs, la ligne demandée, réglages de la grille |

**Sur ces 26 requêtes, 18 sont distinctes et 8 sont des doublons exacts** (même requête, mêmes
paramètres, dans la même session). Six de ces doublons suivent le commit fait au milieu de la
requête : l'utilisateur et ses cinq requêtes de groupes sont relus à l'identique.

**La cause principale n'est donc pas l'absence de cache, mais les commits en cours de requête.**
`get_write_token` (`exclusive_mode.py:229-233`) fait un `db.commit()` à chaque requête, pour ne pas
garder de transaction ouverte sur SQLite. Or un commit **expire** tous les objets de la session
(`expire_on_commit`, réglage par défaut de SQLAlchemy) : l'utilisateur et ses groupes, déjà chargés,
sont relus à leur prochain usage. SQLAlchemy sait déjà les garder en mémoire (carte d'identité,
relations chargées) : c'est ce commit qui l'en empêche.

*Recommandation, sans cache maison* (comme pour [BACK-2](#back-2)) :
- **Lire l'état du mode exclusif par une connexion à part,** prise sur le moteur
  (`engine.connect()`) et rendue aussitôt, et non par la session ORM. Plus de commit dans la
  session pendant une lecture, donc plus d'expiration. La ligne `exclusive_mode_state` est créée
  une fois pour toutes à la création de la base, et plus vérifiée à chaque requête : une lecture
  au lieu de deux.
- **Charger les groupes en une requête par niveau,** et non une par groupe : `lazy="selectin"` sur
  `User.groups` et `ResGroup.implied_groups`. Les groupes impliqués ne vont en pratique que sur
  deux ou trois niveaux. Une requête récursive (`WITH RECURSIVE`) les chargerait même en une seule
  fois.
- **Lire les paramètres d'une requête en une fois** (`key IN (...)`) quand une même route en lit
  plusieurs.
- **Ajouter un test qui borne ce surcoût fixe**, par exemple à 10 requêtes, sur le modèle de
  `tests/test_list_prefetch.py` ([TRANS-1](#trans-1)).

*Estimation :* d'environ 25 requêtes réelles à une dizaine, sur **chaque** requête de
l'application, **toutes distinctes et utiles** : l'identité, l'utilisateur, ses groupes (une
requête par niveau), les droits, l'état du mode exclusif, les modules actifs, l'enregistrement
demandé, les paramètres et les réglages de la grille. Il n'y a plus de doublon. À mesurer après
coup.

**4. `/api/ui/schema` réencodé à chaque appel** (120 ms à chaud, 2,2 Mo), sans `ETag`. Traité avec
le côté front dans [FRONT-6](#front-6), point 2 : JSON déjà encodé et compressé gardé en mémoire,
adresse versionnée et cache HTTP `immutable`.

### Projection de montée en charge

| | 10 établissements | 100 établissements | 1 000 établissements |
|---|---|---|---|
| Configuration actuelle viable ? | Oui (SQLite, 1 worker), avec une latence pénible | Non sans exécuteur séparé, plusieurs workers et PostgreSQL | Non sans les lots 1 à 4 du plan multi-base |
| Premier goulot | Latence : grille de 5 à 20 s, 2,5 s par dépôt | **CPU** des N+1 (un seul cœur) | **Connexions et mémoire** par base |
| Second goulot | Verrous SQLite pendant les imports | Connexions PostgreSQL : au-delà de `max_connections=100` dès environ 50 bases × 2 workers | Démarrage et mise à niveau séquentiels |

**Le plan de montée en charge multi-base traite bien les goulots de la colonne « 1 000
établissements », mais il ne traite les premiers goulots (latence et CPU des N+1) qu'en lot 6,
« chemins chauds », alors qu'ils arriveront les premiers.** Ce lot doit passer **avant** son lot 1 :
c'est ce que font les vagues 1 et 2 du plan d'action.

```mermaid
graph LR
  B["Navigateur<br/>WASM : calcul, heatmap ET score"] -->|"projection fields=,<br/>pages bornées, name_search"| P["Caddy<br/>routage par base vers la cellule"]
  P --> W1["worker uvicorn 1"]
  P --> W2["worker uvicorn N"]
  W1 & W2 --> L["Pool d'engines LRU borné<br/>+ catalogue d'instance"]
  L --> PB["PgBouncer (mode transaction)"]
  PB --> PG[("PostgreSQL de la cellule<br/>une base par établissement, FK indexées")]
  W1 & W2 -. canal local .-> X["Exécuteur de calculs séparé<br/>processus recyclés"]
  X --> PB
  U["Mise à niveau à la demande,<br/>hors démarrage"] --> PB
```

## 8. Sécurité — 2,5 / 5

### Points forts

- **Toutes les routes ont une portée déclarée.** `route_guard.assert_all_routes_scoped` est
  vérifié au démarrage : chaque route hors API générique porte `current_db_user`,
  `require_instance_session` ou `@system_scoped` avec sa justification.
- **Droits sur toute lecture de l'ORM**, mode système isolé dans une seconde session, et refus de
  renvoyer un objet lu en mode système.
- **Contrôle d'écriture enregistrement par enregistrement** ; un lot partiel est refusé, pas
  tronqué.
- **Méthodes RPC en liste blanche**, et domaines de droits évalués sans `eval`.
- **Mots de passe et cookies.** Argon2id avec ré-empreinte. Jeton de réinitialisation de 256 bits,
  haché, à usage unique. Cookie signé `HttpOnly`, `SameSite=Lax`, `Secure`, révocable par
  `session_epoch`.
- **CSRF et CORS.** Contrôle de l'origine (`OriginCheckMiddleware`, testé), et joker CORS refusé.
- **XSS.** Texte riche nettoyé par `nh3` avec une liste blanche courte. Interpolations HTML des
  assistants échappées. Markdown de l'assistant rendu en nœuds Vue. Jinja en échappement
  automatique.
- **CSP stricte sur l'interface**, `defusedxml` pour STS et SIECLE, garde anti-bombe ZIP pour
  XLSX et ODS.
- **Secrets.** Clé de démo refusée hors poste local. `instance.yaml` et `timetable.db` ne sont pas
  versionnés.
- **Assistant IA bien borné** : outils en lecture seule, exécutés avec la session de
  l'utilisateur ; message système imposé par le serveur.

### Frontières de confiance

```mermaid
flowchart LR
  subgraph Internet
    A["Navigateur / attaquant"]
    IdP["Fournisseur OIDC"]
  end
  PX["Caddy : TLS<br/>⚠ sans HSTS ni plafond de corps"]
  subgraph App["Processus FastAPI"]
    MW["Origin, en-têtes, Content-Length"]
    AUTH["/api/auth (public)"]
    CONS["/api/instance/admin<br/>⚠ identité locale non liée à sa base<br/>⚠ nom de base non validé"]
    API["/api/generic + modules<br/>current_db_user, droits ORM"]
    DN["display_name<br/>⚠ lu en mode système"]
    LLM["/api/llm"]
  end
  subgraph Data["Bases par établissement"]
    DBA[("base A")]
    DBB[("base B")]
    PG[("PostgreSQL : un seul rôle pour toutes les bases")]
  end
  EXT["Fournisseur LLM<br/>⚠ adresse choisie par l'admin de base"]
  A --> PX --> MW --> AUTH & CONS & API & LLM
  API --> DN
  AUTH <--> IdP
  CONS -- "backup, restore, delete" --> DBB
  CONS -- "create_engine(nom fourni)" --> PG
  API --> DBA
  LLM --> EXT
  classDef warn fill:#fde2e1,stroke:#b42318,color:#000;
  class CONS,DN,EXT,PX warn
```

### Constats

<a id="sec-1"></a>
#### SEC-1 — Critique : la console d'instance accepte l'identité locale d'une autre base (revérifié, démontré)

Le correctif du § 24.B (une identité locale ne vaut que dans sa propre base, `db_slug`) est
appliqué dans `current_db_user`, mais **pas** dans la console d'instance : `is_db_admin`
(`backend/app/core/instance_admin.py:29-55`) cherche le couple `(fournisseur, identifiant)` dans
la base visée sans comparer `session.db_slug`. Or `require_admin_of` (ligne 132) protège la
sauvegarde, la restauration, la suppression et les modules d'une base.

**Démonstration de l'agent**, en processus sur deux copies de base A et B :

1. L'administrateur de A renomme son identité locale en `admin-b@b.fr`, l'identifiant de
   l'administrateur de B, par un `PATCH` générique autorisé.
2. Il se reconnecte à A avec ce nouvel identifiant et **son propre** mot de passe.
3. L'API de données de B lui reste fermée (403, le correctif § 24.B tient).
4. Mais `GET /api/instance/admin/databases/baseb/backup` renvoie **200 et 5,2 Mo** : toute la
   base B, élèves et empreintes de mots de passe compris.
5. La restauration et la suppression passent par la même dépendance (non exécutées).

**Scénario.** Sur une instance qui héberge plusieurs établissements, l'administrateur d'un collège
exfiltre, écrase ou supprime la base d'un autre établissement. Il lui suffit d'en connaître
l'identifiant administrateur, souvent une adresse fonctionnelle publique.

**Correctif.**

- Dans `is_db_admin` et `identity_exists_in`, refuser une identité `local` dont
  `session.db_slug != slug`.
- Factoriser une **seule** fonction « identité valable dans la base X », utilisée par
  `current_db_user` et par la console.
- Ajouter le test symétrique de `test_instance_admin.py:420`.

<a id="sec-2"></a>
#### SEC-2 — Critique : le nom de base de la console n'est pas validé avant d'ouvrir une connexion (revérifié, démontré)

`require_admin_of` → `is_db_admin` → `db_registry.sessionmaker_for(slug)` →
`engine_for(slug)` (`db_registry.py:74-77`) crée un moteur **avant** tout contrôle
`is_known_slug` ou `SLUG_PATTERN`. L'URL est construite par concaténation
(`config.py:445`, `postgresql+psycopg://{auth}@{host}:{port}/{db_name}`).

**Démontré, avec n'importe quelle session authentifiée :**

- `GET /api/instance/admin/databases/zz_fantome/modules` crée un fichier `zz_fantome.db` ;
- un nom hors motif (`a b c.db`) apparaît ensuite dans la liste des bases ;
- la liste des bases renvoie alors **500** à tout administrateur, et la connexion des comptes
  fédérés, qui parcourt la même liste, est probablement cassée elle aussi ;
- le cache des moteurs grossit sans limite.

**Sur PostgreSQL (analysé hors ligne, sans appel réseau).** Un nom encodé
`x%3Fhost%3D203.0.113.9` redirige la connexion vers un hôte arbitraire, **avec les identifiants
du rôle applicatif**, propriétaire de toutes les bases.

**Correctif.**

- Valider `SLUG_PATTERN` **et** l'appartenance à `known_slugs()` dans `engine_for` lui-même, comme
  dernier rempart, et dans `require_admin_of`, avant toute connexion.
- Construire l'URL avec `sqlalchemy.engine.URL.create(...)`.

<a id="sec-3"></a>
#### SEC-3 — Haute : la restauration exécute un contenu non fiable

`db_admin_ops.py:120-138` lance `pg_restore` sur une archive téléversée, sous le rôle applicatif,
qui a `CREATEDB` et possède toutes les bases. En SQLite, le fichier est adopté tel quel, schéma
et déclencheurs compris.

Une archive forgée peut donc exécuter du SQL arbitraire sous ce rôle (hypothèse, non exercée). La
vérification de l'en-tête `PGDMP` ne protège pas d'un contenu hostile, et le code le dit
lui-même. SEC-1 rend aujourd'hui cette surface atteignable d'un établissement à l'autre.

**Recommandation** (retenue le 2026-12-29) : **restaurer avec un rôle dédié, propriétaire de la
seule base cible**, plutôt que de réserver la restauration au super-administrateur. L'administrateur
d'un établissement garde ainsi la main sur sa propre base, et une archive hostile ne peut agir que
sur elle.

- **Un rôle PostgreSQL par base,** par exemple `skolastix_db_<base>`, créé avec la base : sans
  `LOGIN`, sans `CREATEDB`, sans `CREATEROLE`, sans super-utilisateur, propriétaire de cette seule
  base et de ses objets. Le rôle applicatif en est membre, ce qui lui permet de prendre ce rôle le
  temps d'une opération.
- **`pg_restore` prend ce rôle** (`--role=skolastix_db_<base>`) : tout le SQL de l'archive s'exécute
  avec ses droits, et non plus avec ceux du rôle applicatif (`db_admin_ops.py:186`). Il garde
  `--no-owner`, et ajoute `--no-privileges` (aucun `GRANT` de l'archive n'est rejoué) et
  `--exit-on-error`. Une archive qui tente de créer une extension, un autre rôle ou une autre base
  échoue, faute de droits.
- **Restaurer dans une base temporaire,** puis l'échanger avec la base cible seulement si la
  restauration et la vérification du schéma ont réussi. Une restauration ratée ne laisse pas une
  base à moitié écrasée.
- **Ce qui reste possible :** une archive hostile peut toujours écrire n'importe quoi **dans sa
  propre base**, par exemple des données incohérentes ou un déclencheur. C'est le prix de la
  restauration par l'établissement lui-même, et c'est sans danger pour les autres bases. La
  vérification du schéma avant l'échange en limite l'effet.
- **En SQLite,** il n'y a pas de rôles : restaurer, c'est adopter tel quel un fichier fourni par
  l'utilisateur, avec ses éventuels déclencheurs, vues et index. Une archive hostile ne peut pas
  sortir de son fichier, mais elle peut y cacher un déclencheur qui altère ou recopie des données
  à chaque écriture. Deux mesures, d'intérêt inégal :
  - **le contrôle du schéma avant adoption, la vraie protection.** On compare les tables, colonnes,
    index, vues et déclencheurs du fichier (`sqlite_master`) à ceux que déclarent les modules actifs
    (métadonnées SQLAlchemy), et l'on refuse tout objet en trop ou inconnu. On ajoute
    `PRAGMA integrity_check`, qui refuse un fichier corrompu ;
  - **`PRAGMA trusted_schema=OFF`, une précaution pour l'avenir.** Elle interdit aux objets du
    schéma (déclencheurs, vues, index sur expression) d'appeler des fonctions SQL jugées non sûres,
    en particulier celles que l'application enregistrerait elle-même. Aujourd'hui, l'application
    n'enregistre aucune fonction SQL (`create_function`) et ne charge aucune extension : le gain
    est donc faible, mais le réglage ne coûte rien et protège les évolutions futures.
- **Prérequis :** SEC-1 corrigée. Tant que l'administrateur d'un établissement peut viser la base
  d'un autre, le rôle dédié de **cette** base ne protège rien.

<a id="sec-4"></a>
#### SEC-4 — Moyennes

- **`display_name` énumère toute ressource, élèves compris, sans aucun droit.**
  `access_control.py:309` lit en mode système, et la route est exposée pour toutes les
  ressources. L'agent l'a démontré : un compte sans aucun groupe voit `total: 0` sur
  `/students`, mais obtient « Arthur MOREAU », « Alice PETIT »… par `/students/{id}/display_name`.

  **Correction : la route est utilisée par le front.** `architecture.md` § 18.D dit le contraire,
  mais il est périmé sur ce point. Depuis le 2026-12-23 (commit `d1cca43`),
  `services/displayNames.ts` l'appelle quand une valeur de relation manque dans les options d'un
  widget : regroupement de `GenericList` (`GenericList.vue:2146`) et champs de relation
  (`useRelationAutocomplete.ts:206`). On ne peut donc pas la supprimer avant d'avoir renvoyé les
  noms avec chaque ligne.

  *Recommandation* (décision du 2026-12-29) : **renvoyer le nom avec chaque ligne, puis supprimer
  la route, directement en vague 0**, sans étape intermédiaire.
  1. **Le serveur renvoie le nom des enregistrements liés avec chaque ligne** : `[id,
     display_name]` pour un champ many2one, et la liste de ces paires pour un many2many, comme
     Odoo. Le nom d'un enregistrement lié n'est donc donné **que** parce qu'il figure dans une ligne
     que l'utilisateur a le droit de lire : c'est exactement la règle voulue.
     *Point d'attention :* les règles de lecture s'appliquent aussi au chargement des relations.
     Un professeur que l'utilisateur ne peut pas lire disparaîtrait donc de la relation. Les noms
     des cibles se lisent ainsi en **mode système, en lot et pour le seul nom**, uniquement pour les
     identifiants présents dans les lignes lisibles : la règle de l'actuelle
     `get_display_name_unchecked`, appliquée au bon endroit.
  2. **Le front lit le nom dans la ligne** : les widgets de relation, le regroupement de
     `GenericList` et l'autocomplétion n'appellent plus `fetchDisplayName`.
  3. **Supprimer la route** `/{ressource}/{id}/display_name`, `services/displayNames.ts` et
     `get_display_name_unchecked`, et corriger `architecture.md` § 18.D. Un test vérifie qu'un compte
     sans groupe n'obtient plus aucun nom d'élève.

  C'est la partie « noms dans les lignes » de [SEP-5](#sep-5), temps 1, avancée en vague 0 parce
  qu'elle ferme une fuite de données personnelles. *Effort :* 3 à 4 jours.

- **Redirection ouverte après la connexion.** Après une connexion OIDC, `auth_endpoints.py:295`
  fait `RedirectResponse(url=next)` sans validation : un lien
  `…/oidc/login/…?next=https://site-piege.example` renvoie l'utilisateur, fraîchement connecté,
  vers un site qui imite Skolastix et lui redemande son mot de passe. Deux variantes trouvées en
  vérifiant :
  - **côté front,** après une connexion **locale**, `Login.vue:101-126` suit
    `window.location.href = next`, lu dans l'adresse, sans plus de contrôle ;
  - **`oidc_login`** (`auth_endpoints.py:253`) colle `next` tel quel, sans l'encoder, dans
    l'adresse de retour envoyée au fournisseur d'identité : un `next` contenant `&` y ajoute des
    paramètres.

  *Recommandation :*
  - **une seule règle, côté serveur et côté front :** `next` doit être un chemin de l'application,
    qui commence par `/` mais ni par `//` ni par `/\`, sans schéma (`https:`, `javascript:`).
    Sinon, on le remplace par `/`. Une fonction `safe_next()` côté serveur et son équivalent
    `safeNext()` dans `Login.vue`, avec un test de chaque cas ;
  - **ne plus faire transiter `next` par le fournisseur d'identité :** le garder dans la session
    au moment de `oidc_login`, et le relire au retour. L'adresse de retour enregistrée chez le
    fournisseur reste alors fixe.
- **SSRF : le serveur peut être envoyé vers des adresses internes.**
  - **Le fournisseur de l'assistant IA.** L'administrateur d'**un** établissement règle l'adresse
    du fournisseur (`LLM_ENDPOINT`). `llm_base/models/settings.py:45` n'exige qu'une adresse
    `http(s)` complète : `http://localhost:5432`, `http://169.254.169.254/…` (les métadonnées d'un
    hébergeur en nuage) ou un service du réseau interne sont acceptés. Le serveur y envoie alors
    ses requêtes, et l'erreur affichée reprend jusqu'à 300 caractères de la réponse
    (`provider.py:115`). Un administrateur d'établissement peut ainsi explorer le réseau de
    **l'instance**, qui héberge aussi les autres établissements.
  - **Les notifications Web Push.** Tout utilisateur connecté enregistre l'adresse de son
    abonnement (`push_endpoints.py:61`), contrôlée seulement par le préfixe `https://`. Le serveur
    y envoie ensuite ses notifications, et la route de test (`push_endpoints.py:77`) permet de le
    déclencher à la demande. C'est une variante « aveugle » : la réponse n'est pas renvoyée.

  *Recommandation :*
  - **pour l'assistant IA, une liste blanche d'hôtes au niveau de l'instance**, dans
    `instance.yaml` (par exemple `llm_base.allowed_hosts`, avec Albert par défaut). Seul le
    super-administrateur la modifie : l'administrateur d'un établissement choisit parmi ces
    fournisseurs, sans pouvoir en inventer un. L'erreur affichée ne reprend plus le texte de la
    réponse, qui part dans le journal ;
  - **pour Web Push, la liste des services de notification des navigateurs**, qui est courte et
    connue : `fcm.googleapis.com` (Chrome), `updates.push.services.mozilla.com` (Firefox),
    `web.push.apple.com` (Safari), `*.notify.windows.com` (Edge). Tout autre hôte est refusé à
    l'enregistrement ;
  - **en défense supplémentaire, le refus des adresses privées** (boucle locale, réseaux privés,
    lien local, métadonnées) **après résolution DNS, au moment de la connexion** et non seulement à
    l'enregistrement. Un nom qui changerait d'adresse entre les deux (« DNS rebinding ») ne passe
    pas.
- **Limitation de débit contournable.** Trois faiblesses dans la connexion locale
  (`auth_endpoints.py:74-80`, `core/rate_limit.py`) :
  - **la pulvérisation passe :** le compteur est tenu par triplet `ip|base|identifiant`. Essayer
    **un** mot de passe courant sur mille comptes, depuis la même adresse, ne touche jamais deux
    fois le même compteur ;
  - **le temps de réponse révèle les comptes :** pour un identifiant inconnu,
    `verify_local_password` (`user.py:225-227`) répond aussitôt, sans calculer d'Argon2. Pour un
    identifiant connu, il calcule le hachage, soit des dizaines de millisecondes de plus. La réponse
    est la même, mais le temps trahit l'existence du compte ;
  - **le compteur grossit sans limite :** un dictionnaire en mémoire, avec une entrée par triplet
    jamais retirée, même vide. Une pulvérisation sur des identifiants inventés le fait grossir
    indéfiniment.

  *Recommandation :*
  - **plusieurs compteurs à la fois :** par `ip|base|identifiant` comme aujourd'hui, mais aussi
    **par adresse IP**, tous comptes confondus, ce qui arrête la pulvérisation, et **par
    `base|identifiant`**, toutes adresses confondues, ce qui protège un compte visé depuis
    plusieurs adresses ;
  - **un Argon2 factice** pour un identifiant inconnu : vérifier le mot de passe contre un hachage
    fixe, calculé une fois au démarrage, pour que les deux cas prennent le même temps. Même
    objectif de temps constant pour la réinitialisation du mot de passe, atteint là par l'envoi
    différé du courriel ([BACK-8](#back-8)) ;
  - **un compteur borné :** retirer une entrée dès qu'elle est vide, et plafonner le nombre
    d'entrées. Avec plusieurs workers ([BACK-8](#back-8)), il passe de toute façon en base ou dans
    un stockage partagé. fail2ban reste la première barrière, par adresse IP.
- **Corps de requête sans plafond réel.** `ContentLengthLimitMiddleware`
  (`upload_limits.py:65`) refuse une requête dont l'en-tête `Content-Length` dépasse la limite.
  Mais une requête envoyée **par morceaux** (`Transfer-Encoding: chunked`) n'a pas cet en-tête : le
  middleware la laisse passer, et ni uvicorn ni le Caddyfile d'exemple (pas de
  `request_body { max_size }`) ne plafonnent la taille. FastAPI lit tout le corps en mémoire pour
  l'analyser, **y compris avant toute authentification**, par exemple sur la route de connexion.
  Quelques requêtes de plusieurs gigaoctets suffisent à épuiser la mémoire du serveur.

  *Recommandation :*
  - **compter les octets reçus dans le middleware,** en enveloppant le canal `receive` : dès que
    le total dépasse la limite de la route, répondre 413 et ignorer la suite. Cela vaut pour les
    deux façons d'envoyer un corps ;
  - **en défense supplémentaire,** ajouter `request_body { max_size … }` au Caddyfile d'exemple
    (`deploy/reverse-proxy/Caddyfile.example`), réglé sur la plus grande limite de l'application ;
  - **un test** qui envoie un corps par morceaux plus gros que la limite et attend un 413.

<a id="sec-5"></a>
#### SEC-5 — Basses

**1. Bombe ZIP sur l'import SIECLE/STS.** `zip_xml.py:55` décompresse **tout** le membre XML en
mémoire (`archive.read(cible)`), puis seulement vérifie sa taille (`assert_within_limit`). Un `.zip`
de quelques Mo peut contenir un XML de plusieurs Go, très compressible : le serveur épuise sa
mémoire avant le contrôle. Le nombre de membres, lui, est déjà plafonné.

*Recommandation :* lire le membre **par morceaux** (`archive.open(cible)`), en comptant les octets
décompressés, et s'arrêter dès que la limite est dépassée. La taille annoncée par l'archive
(`cible.file_size`) permet un refus immédiat, mais elle peut mentir : le comptage reste la vraie
garde. Ajouter un test avec une petite bombe ZIP fabriquée pour l'occasion.

**2. `email_verified` non vérifié avant la promotion OIDC d'un compte en attente.** À la création
d'une base, l'administrateur désigné est enregistré « en attente » par son adresse e-mail. À la
première connexion OIDC dont l'e-mail correspond, ce compte en attente est **promu**, groupe
« Admin » compris (`database.py:170-195`). Le code exclut déjà le fournisseur local, mais il ne
regarde jamais si le fournisseur a **vérifié** l'adresse (`email_verified` n'apparaît nulle part).
Chez un fournisseur où l'on peut déclarer une adresse sans la prouver, quelqu'un qui déclare
l'adresse de l'administrateur désigné prend sa place.

*Recommandation :*
- n'accepter la promotion que si la revendication `email_verified` vaut `true` ;
- pour les fournisseurs qui ne l'envoient pas mais dont les adresses font autorité (un annuaire
  académique, par exemple), une option explicite par fournisseur dans `instance.yaml`
  (`trust_email: true`), désactivée par défaut ;
- comparer les adresses après normalisation (casse, espaces) ;
- ajouter un test avec `email_verified: false`.

**3. Clé secrète de démonstration acceptée sur une instance joignable.** `startup_checks.py:47`
refuse la clé de démonstration, qui est publique puisqu'elle est dans le dépôt, sauf si
`server.public_base_url` désigne un hôte local. Or ce réglage décrit l'adresse **affichée**, pas
celle **écoutée**. `start_services.sh:202` lance uvicorn sur `0.0.0.0` : un poste de développement
ou une machine de test joignable sur le réseau accepte alors une clé connue de tous. Avec elle,
n'importe qui peut forger une session, y compris celle du mot de passe maître. Le paquet `.deb`,
lui, génère une clé aléatoire à l'installation (`deploy/deb/postinst:33`), mais `install.sh` se
contente de conseiller de la changer.

*Recommandation :*
- **ne plus avoir de clé de démonstration du tout :** si `secret_key` est absente,
  l'application en génère une aléatoire au premier démarrage, et la range dans son répertoire
  d'exécution, lisible par elle seule. `install.sh` fait comme le paquet `.deb` ;
- **en développement, écouter sur `127.0.0.1` par défaut**, et sur le réseau seulement si on le
  demande explicitement.

**4. Pas de HSTS ; des domaines Google dans la CSP.**
- **HSTS** (`Strict-Transport-Security`) : sans cet en-tête, un navigateur qui tape l'adresse
  sans `https://` fait sa première requête en clair, interceptable sur un réseau public.
  *Recommandation* (retenue le 2026-12-29) : l'ajouter, côté Caddy
  (`deploy/reverse-proxy/Caddyfile.example`) et côté application quand `public_base_url` est en
  `https`, avec une durée d'un an. Les sous-domaines et la liste de préchargement des navigateurs
  restent une décision de l'hébergeur.
- **Google Fonts** : la CSP (`spa.py:46-48`) autorise encore `fonts.googleapis.com` et
  `fonts.gstatic.com`. *Correction :* l'interface ne charge plus aucune police chez Google
  (aucune référence dans `frontend/`), donc aucune adresse IP n'y part aujourd'hui. Mais
  l'autorisation reste, et un futur ajout l'utiliserait sans que personne ne le remarque.
  *Recommandation* (retenue le 2026-12-29) : retirer ces deux domaines de la CSP, et héberger
  toute police avec l'application, comme Inter l'est déjà (`frontend/src/assets/fonts/`,
  `tokens.css:202`). Retirer aussi le dernier vestige de l'ancienne police : `App.vue:1494` mesure
  la largeur des colonnes de liste avec « Outfit », qui n'est plus chargée. Le navigateur mesure
  donc avec une police de remplacement, alors que le texte s'affiche en Inter, et les colonnes
  ajustées automatiquement peuvent tomber un peu trop larges ou trop étroites. Il faut mesurer
  avec la police de l'interface (`--font-sans`).

**5. Déconnexion sans révocation côté serveur.** `logout` (`auth_endpoints.py:322`) ne fait
qu'effacer le cookie dans **ce** navigateur. La session est un cookie signé, sans trace côté
serveur. Sa durée de vie est une fenêtre d'inactivité **glissante**
(`session_idle_timeout_minutes`), réémise à chaque requête. Un cookie volé, par exemple sur un
poste partagé ou par un logiciel espion, reste donc valable aussi longtemps qu'il sert, même après
une déconnexion. Seul un changement de mot de passe révoque toutes les sessions
(`User.session_epoch`).

*Recommandation :*
- **un identifiant de session** dans le cookie, et une **liste des sessions révoquées** côté
  instance, dont une entrée disparaît d'elle-même à l'expiration de la session. La déconnexion y
  inscrit la session courante ;
- **une durée de vie absolue**, par exemple 12 heures ou 7 jours selon le réglage, au-delà de
  laquelle il faut se reconnecter, même en restant actif ;
- **un bouton « Me déconnecter de tous mes appareils »** dans le menu du compte, qui avance
  `session_epoch` : le mécanisme existe déjà, il manque seulement le bouton.

*Fait le 2026-12-30* (vague 3, `suivi_audit_architecture.md`, entrée 28) : liste des sessions
révoquées dans chaque base, date de la console dans `run/` pour le mot de passe maître et les
super-administrateurs, durée de vie absolue de 12 heures par défaut, bouton dans le menu du compte.

**6. Unités systemd inégalement durcies.** *Correction :* les unités du paquet `.deb`
(`deploy/deb/skolastix.service:36-39`, idem pour le service de calcul) ont déjà
`NoNewPrivileges`, `PrivateTmp`, `ProtectSystem=full` et `ProtectHome`. Les **exemples** de
`deploy/systemd/`, eux, n'ont que `NoNewPrivileges` et `PrivateTmp`. Aucune unité n'a de plafond
de mémoire ni de filtre d'appels système.

*Recommandation :*
- aligner les exemples sur les unités du paquet ;
- ajouter partout `ProtectSystem=strict` avec `ReadWritePaths=` limité aux données, aux journaux
  et au répertoire d'exécution, `ProtectKernelTunables`, `ProtectKernelModules`,
  `ProtectControlGroups`, `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`,
  `CapabilityBoundingSet=` vide, `SystemCallFilter=@system-service`, et `MemoryMax=` (surtout
  pour le service de calcul) ;
- vérifier le résultat avec `systemd-analyze security skolastix`, qui note chaque unité.

*Fait le 2026-12-30* (entrée 28 du suivi) : même bloc dans les quatre unités, note d'exposition de
8,4 (paquet) et 8,7 (exemples) ramenée à 1,5 et 1,6 ; site, impression et JVM de Timefold vérifiés
sous ce bloc.

**7. Dépendances Python non figées.** `backend/requirements.txt` ne contient que des `>=` : deux
installations à un mois d'écart n'ont pas les mêmes versions, et une version défectueuse ou
compromise d'une dépendance entre sans contrôle. *Correction :* `httpx` n'est pas un outil de test.
L'application s'en sert à l'exécution (relais de l'assistant IA, notifications Web Push, connexion
OIDC par Authlib). Seuls `pytest` (tests) et `maturin` (compilation du moteur Rust) n'ont rien à
faire dans les dépendances d'exécution.

*Recommandation :*
- séparer `requirements.in` (dépendances directes, avec des bornes larges) et un fichier
  verrouillé `requirements.txt` généré par `pip-compile` ou `uv pip compile`, avec les empreintes
  (`--generate-hashes`), installé avec `--require-hashes` ;
- sortir `pytest` dans `requirements-dev.txt`, et `maturin` dans les dépendances de construction ;
- mettre à jour régulièrement par un outil (Dependabot ou Renovate), et lancer `pip-audit` en CI
  ([TRANS-1](#trans-1)). Côté front, `package-lock.json` existe déjà : `npm ci` et `npm audit`
  suffisent.

**8. Données personnelles transmises hors de l'application.**
- **Dans les journaux :** les échecs de connexion et les demandes de réinitialisation écrivent
  l'identifiant **en clair**, c'est-à-dire l'adresse e-mail (`auth_endpoints.py:79, 147, 161`).
  fail2ban n'a besoin que de l'adresse IP.
  *Recommandation :* remplacer l'identifiant par une empreinte courte (HMAC avec la clé secrète,
  8 caractères). On peut toujours relier les tentatives sur un même compte, sans écrire l'adresse.
  Vérifier ensuite que les filtres fail2ban (`deploy/fail2ban/`, et leur test de contrat) suivent
  le nouveau format. Fixer aussi une durée de conservation des journaux.
- **Vers le fournisseur de l'assistant IA :** les résultats des outils (listes d'élèves,
  emplois du temps…) partent chez le fournisseur pour qu'il rédige sa réponse. C'est inhérent au
  fonctionnement, et c'est prévu par la réflexion d'origine
  (`archive/reflexion_integration_llm.md` § 3 : Albert, opéré par la DINUM, comme sous-traitant
  au sens de l'article 28 du RGPD). Le relais ne journalise déjà que des métadonnées.
  *Recommandation :*
  - inscrire ce traitement au **registre RGPD** de l'établissement : finalité, catégories de
    données, sous-traitant, durée de conservation chez lui ;
  - limiter les fournisseurs possibles par la liste blanche d'instance de [SEC-4](#sec-4) ;
  - ne renvoyer dans les résultats d'outils que les champs utiles à la question (minimisation),
    plutôt que de compter sur la seule consigne du prompt (`llm_base/prompt.py:31`) ;
  - informer les utilisateurs, dans le guide et dans l'interface de l'assistant, que leurs
    questions et les données consultées sont transmises au fournisseur.
- **Les journaux d'échec** relèvent eux aussi du registre (traitement « sécurité des accès »),
  avec leur durée de conservation.

### Suivi du lot sécurité précédent (§ 24 d'`architecture.md`)

| Point | État |
|---|---|
| Contrôle de l'origine (CSRF), restauration en JSON | Corrigé |
| **Identité locale liée à sa base** | **Partiel : absent de la console (SEC-1)** |
| Promotion des comptes en attente réservée aux fournisseurs fédérés | Partiel (`email_verified`) |
| XSS des rapports d'assistant | Corrigé |
| Clé secrète de démo refusée | Partiel (contournée avec `localhost`) |
| Joker CORS refusé, liste publique des bases supprimée | Corrigé |
| Sessions révocables | Corrigé (sauf à la déconnexion) |
| Anti-force brute applicatif | Partiel (pulvérisation, énumération par le temps) |
| Plafonds de taille | Partiel (`chunked`, Caddyfile, `zip_xml`) |
| `defusedxml`, en-têtes, CSP, RPC `_privé` refusé | Corrigé (sans HSTS) |
| OIDC testé contre un vrai fournisseur | Ouvert |

## 9. Constats transverses (outillage, qualité, dépôt)

Mesures faites directement pour ce rapport.

<a id="trans-1"></a>
#### TRANS-1 — Majeure : les tests ne tournent qu'au moment de publier une version

`.github/workflows/release.yml` est le seul workflow qui lance les tests, et il se déclenche à la
main (`workflow_dispatch`). Il n'existe aucune CI sur les poussées ni sur les demandes de fusion.
Avec 1 900 tests backend, 112 fichiers de tests frontend et 11 scénarios de bout en bout, le filet
existe, mais il ne se déclenche que si l'on y pense.

**Recommandation.** Un workflow `ci.yml` sur `push` et `pull_request` qui lance :

- `pytest` ;
- `npm run typecheck` (qui passe aujourd'hui sans erreur, en 14 s) ;
- `npm run test:unit` ;
- une passe « sans module » (§ 28.D).

Y ajouter des **tests qui bornent le nombre de requêtes SQL** des routes chaudes (score, problème,
grille, listes des grosses ressources) : c'est le seul moyen d'empêcher le retour des N+1.


<a id="trans-2"></a>
#### TRANS-2 — Mineures

**1. Aucun analyseur statique.** Ni `ruff` ni `mypy` côté Python (un dossier `.ruff_cache` montre
un essai local, sans configuration versionnée), ni ESLint côté front. Seul `vue-tsc` vérifie les
types du front (`npm run typecheck`), en mode `strict`, mais un `any` explicite y reste permis :
on en compte plus de 750. Côté Python, il y a 41 `except Exception:` hors des tests, et 63 %
seulement des fonctions ont un type de retour.

*Recommandation, en commençant doux pour ne pas noyer l'équipe :*
- **`ruff`** (contrôle et mise en forme, très rapide), configuré dans un `pyproject.toml` à la
  racine, avec d'abord un jeu de règles réduit qui ne demande presque aucune correction : erreurs
  réelles (`F`), imports, et `BLE001` (le `except Exception:` trop large) en avertissement ;
- **`mypy`** en mode progressif : d'abord sur `backend/app/core/` seulement, sans exiger les types
  partout, puis module par module. Le socle est le plus utilisé, et c'est là que les types
  rapportent le plus ;
- **ESLint** avec les règles recommandées de Vue et de TypeScript, et
  `@typescript-eslint/no-explicit-any` en avertissement : le nombre de `any` ne doit plus
  augmenter, sans obliger à tout corriger d'un coup ;
- **les trois en CI** ([TRANS-1](#trans-1)), avec un seuil qui ne fait que baisser : on bloque
  seulement les **nouvelles** erreurs (`ruff --diff`, le mode « baseline » de `mypy`, ou un
  compteur de `any` comparé à la branche principale) ;
- **les dépendances inutilisées**, avec `knip` ou `depcheck` côté front (par exemple
  `vue3-swatches`, [FRONT-6](#front-6), point 4) ;
- **un crochet avant commit** (`pre-commit`), facultatif, pour lancer `ruff` et ESLint sur les
  seuls fichiers modifiés.

**2. Gros fichiers binaires versionnés.** Le dépôt pèse 81 Mio compressé, et les médias suivis
font près de 50 Mo :
- une **vidéo de travail**, `user_doc/demo_video/temp_video/page@….webm` (8,6 Mo), produite par
  le script de démonstration ;
- la **vidéo finale**, `user_doc/demo_video/DEMO_KLEPSYDRIX_EDGETTS_….mp4` (5,2 Mo), elle aussi
  produite par `generate_demo_edgetts.py` ;
- la **distribution Maven** de `java_heatmap_hook/` (9,4 Mo), qui **reste en place** avec le code
  Java ([MOD-4](#mod-4), décision du 2026-12-29) ;
- **121 images PNG**, surtout les captures des maquettes dans `specs/archive/`, dont plusieurs
  dépassent 1 Mo.

Chaque version d'un fichier binaire reste dans l'historique pour toujours : tout clone la
télécharge, même après sa suppression.

*Recommandation :*
- **retirer les deux vidéos** du dépôt et ajouter `user_doc/demo_video/temp_video/` et les vidéos
  produites au `.gitignore`. La vidéo finale se publie ailleurs : en pièce jointe d'une version
  GitHub, ou sur le site public ;
- **compresser les captures** sans perte visible (`oxipng`, ou `pngquant` pour les captures
  d'écran), et les régénérer ainsi à l'avenir dans les scripts de capture ;
- **pour les nouveaux médias lourds, Git LFS**, ou mieux un stockage hors du dépôt ;
- **réécrire l'historique** (`git filter-repo`) pour en sortir les anciennes vidéos reste une
  décision à part : elle oblige chaque personne à recloner, et casse les liens vers les anciens
  commits. Elle ne vaut la peine que si la taille des clones gêne vraiment.

**3. `architecture.md` dérive du code, et devient difficile à tenir.** Le fichier fait 9 798 lignes
et 34 sections ; les plus longues sont le § 15 (front, environ 2 200 lignes) et le § 28 (modularité,
environ 1 500 lignes). Trois dérives relevées :
- le § 5.B parle de routes `PUT`, alors que le code fait des `PATCH` ;
- il affirme qu'il n'existe qu'un seul `TransientModel`, alors qu'on en compte 21 ;
- le § 18.D dit que le front n'utilise pas la route `display_name`, alors qu'il l'utilise depuis
  le 2026-12-23 ([SEC-4](#sec-4)). L'audit lui-même s'y est trompé.

Le code renvoie **642 fois** à une section d'`architecture.md` (« voir architecture.md § 16.F »),
dans 396 fichiers. Toute réorganisation doit donc **garder la numérotation**.

*Recommandation :*
- **Découper sans renuméroter.** Un dossier `specs/architecture/` avec un fichier par grande
  section, qui garde son numéro (`16-multi-base.md`, `28-modularite.md`…). `architecture.md`
  devient un **sommaire** court : la vue d'ensemble, puis, pour chaque numéro, un lien vers son
  fichier. Les 642 références du code restent justes sans être réécrites : on part du sommaire,
  on suit le numéro. Les fichiers peuvent ensuite se regrouper par thème dans le sommaire :
  - socle : §§ 5, 11, 16 à 19, 24, 25, 28, 29 ;
  - calcul : §§ 4, 8, 10, 12 à 14, 20, 21, 26 ;
  - front : §§ 6, 15, 30 à 32 ;
  - exploitation : §§ 3, 9, 22, 27 ;
  - métier : §§ 33, 34 ;
  - vue d'ensemble, en tête du sommaire : §§ 1, 2, 7, 23.
- **Écrire moins de faits qui périment.** Décrire les mécanismes et leurs raisons, pas des listes
  ni des nombres (« il n'existe qu'un `TransientModel` »). Les listes utiles (routes,
  `TransientModel`, modules, paramètres) se **génèrent** à partir du code dans un fichier de
  référence, par un script lancé en CI.
- **Un test des renvois.** Il vérifie que chaque chemin de fichier et chaque nom de fonction cité
  entre accents graves dans la documentation existe encore, et que chaque « architecture.md § N »
  du code renvoie à une section qui existe. Les dérives deviennent visibles au lieu de s'accumuler.
- **Corriger tout de suite les trois dérives relevées** (§ 5.B, § 18.D).

<a id="plan-action"></a>
## 10. Plan d'action

### Matrice impact / effort

```mermaid
quadrantChart
  title Recommandations : impact et effort
  x-axis Effort faible --> Effort eleve
  y-axis Impact faible --> Impact eleve
  quadrant-1 Chantiers a planifier
  quadrant-2 A faire tout de suite
  quadrant-3 Au fil de l'eau
  quadrant-4 A questionner
  SEC-1 console: [0.08, 0.97]
  SEC-2 nom de base: [0.10, 0.92]
  BACK-5 erreur 500: [0.04, 0.70]
  SEP-1 verrou navigateur: [0.40, 0.90]
  BACK-3 index FK: [0.15, 0.85]
  FRONT-3 copie: [0.03, 0.60]
  FRONT-7 photos: [0.18, 0.80]
  FRONT-2 deep: [0.12, 0.72]
  SEP-2 expressions: [0.30, 0.75]
  BACK-1 score WASM: [0.12, 0.93]
  BACK-1 collecte en lot: [0.30, 0.70]
  TRANS-1 CI: [0.14, 0.66]
  Vague 0 bis dependances: [0.12, 0.62]
  BACK-4 limit: [0.03, 0.55]
  SEC-4 display_name: [0.22, 0.82]
  SEC-4 SSRF debit corps: [0.20, 0.75]
  SEC-3 restauration: [0.22, 0.86]
  BACK-2 fields: [0.55, 0.86]
  FRONT-1 name_search: [0.60, 0.84]
  SEP-5 liste serveur unique: [0.68, 0.78]
  SEP-6 enveloppe erreurs: [0.35, 0.52]
  GEN-1 decoupage: [0.82, 0.62]
  MOD-2 socle front: [0.45, 0.40]
  SEP-3 types generes: [0.50, 0.48]
  GEN-4 schema ui.json: [0.42, 0.42]
  BACK-6 multi-base: [0.92, 0.70]
  MOD-3 registre moteurs: [0.05, 0.30]
  TRANS-2 outillage: [0.30, 0.25]
```

### Vagues proposées

Les durées sont indicatives, pour une personne : les tâches s'enchaînent, sauf la vague 0 bis,
menée en parallèle de la vague 0 (par une seconde personne, ou intercalée). Le tableau de
correspondance qui suit le diagramme range **chaque** recommandation du document dans une vague ;
ce qui a été écarté est listé à part.

```mermaid
gantt
  title Ordre de traitement proposé (durées indicatives, une personne)
  dateFormat YYYY-MM-DD
  axisFormat %d/%m
  section Vague 0 — priorité, sécurité, intégrité
  BACK-1 score dans le Worker WASM          :v00, 2027-01-04, 2d
  SEC-1, SEC-2 console d'instance           :v01, after v00, 1d
  SEC-4 noms dans les lignes, sans display_name :v02, after v01, 4d
  SEC-3 restauration sous rôle dédié        :v03, after v02, 3d
  SEC-4 SSRF, redirection, débit, corps     :v04, after v03, 3d
  SEC-5, BACK-8, MOD-4 correctifs courts    :v05, after v04, 3d
  SEP-1 verrou et reprise du calcul navigateur :v06, after v05, 6d
  SEP-2 expressions sans eval               :v07, after v06, 3d
  SEP-4 suppression atomique                :v08, after v07, 2d
  MOD-1, BACK-4, BACK-5, bogues 1.4         :v09, after v08, 2d
  section Vague 0 bis — dépendances vulnérables
  Audit initial (osv-scanner, pip-audit, npm, cargo) :d1, 2027-01-04, 1d
  Tri, montées de version, verrouillage Python :d2, after d1, 2d
  section Vague 1 — gains rapides mesurés
  TRANS-1 CI, tests bornés, analyseurs, audit des dépendances :v10, after v09, 4d
  BACK-3, BACK-7 index et SQLite            :v11, after v10, 2d
  FRONT-2, FRONT-3, FRONT-4 réactivité et pages :v12, after v11, 2d
  FRONT-7 photos hors des listes            :v13, after v12, 3d
  BACK-1 collecte en lot, BACK-8 surcoût fixe :v14, after v13, 5d
  FRONT-5 visualiseur                       :v15, after v14, 3d
  FRONT-6 schéma, pages, WASM, dépendance   :v16, after v15, 3d
  SEP-6, GEN-6, SEC-5, TRANS-2, MOD-3 courts :v17, after v16, 7d
  section Vague 2 — structure
  SEP-5 temps 1, BACK-2, GEN-6 mixin, FRONT-1 :v20, after v17, 7d
  SEP-5 temps 2 liste serveur unique        :v21, after v20, 13d
  GEN-2 useResourceSchema                   :v22, after v21, 3d
  SEP-6 enveloppe d'erreur, GEN-5           :v23, after v22, 7d
  GEN-1, GEN-3, GEN-6 découpage et widgets  :v24, after v23, 20d
  SEP-3, GEN-4, MOD-2, MOD-4, GEN-6 unicité :v25, after v24, 13d
  TRANS-2 découpage d'architecture.md       :v26, after v25, 2d
  section Vague 3 — montée en charge et durcissement
  SEC-5 systemd, sessions révocables        :v30, after v26, 4d
  BACK-8 plusieurs workers par défaut       :v31, after v30, 3d
  BACK-6 plan multi-base lots 1 à 4         :v32, after v31, 30d
```

**Tableau de correspondance : chaque recommandation, sa vague.**

| Vague | Constat | Recommandation | Effort |
|---|---|---|---|
| 0 | [BACK-1](#back-1) | Score calculé dans le Worker WASM (priorité numéro 1) | 1 à 2 j |
| 0 | [SEC-1](#sec-1) | Lier l'identité locale à sa base dans la console | ½ j |
| 0 | [SEC-2](#sec-2) | Valider le nom de base avant toute connexion, `URL.create` | ½ j |
| 0 | [SEC-4](#sec-4) | Noms des liens renvoyés avec chaque ligne, suppression de la route `display_name` | 3 à 4 j |
| 0 | [SEC-3](#sec-3) | Restauration sous un rôle dédié à la base, dans une base temporaire ; contrôle du schéma en SQLite | 3 j |
| 0 | [SEC-4](#sec-4) | SSRF : liste blanche des fournisseurs IA et des services Web Push, refus des adresses privées | 1 j |
| 0 | [SEC-4](#sec-4) | Redirection : une seule règle pour `next`, côté serveur et côté front ; `next` gardé en session | ½ j |
| 0 | [SEC-4](#sec-4) | Débit : compteurs par IP et par compte, Argon2 factice, compteur borné | 1 j |
| 0 | [SEC-4](#sec-4) | Corps de requête comptés dans le middleware ; `request_body` dans le Caddyfile | ½ j |
| 0 | [SEC-5](#sec-5) | `email_verified` exigé pour la promotion OIDC, option `trust_email` | ½ j |
| 0 | [SEC-5](#sec-5) | Plus de clé de démonstration : clé générée au premier démarrage ; écoute locale en développement | ½ j |
| 0 | [SEC-5](#sec-5) | Bombe ZIP : lecture par morceaux, octets comptés | ½ j |
| 0 | [BACK-8](#back-8) | Routes `async` bloquantes en `def`, test d'architecture contre les `async def` qui touchent la session ; courriel de réinitialisation envoyé après la réponse (fuite par le temps) | ½ j |
| 0 | [MOD-4](#mod-4) | Plus de pile d'appels renvoyée au navigateur par l'adaptateur Timefold | ¼ j |
| 0 | [SEP-1](#sep-1) | Mode exclusif pour le calcul navigateur : bail paresseux, version du moteur et bandeau de nouvelle version (avancé de [SEP-3](#sep-3)), reprise, confirmation à la fermeture, voile et arrêt réservés à l'auteur (recours de l'administrateur en mode serveur) | 6 j |
| 0 | [SEP-2](#sep-2) | Évaluateur déclaratif à la place des `new Function`, test de bout en bout sur le bundle servi par `spa.py` | 2 à 3 j |
| 0 | [SEP-4](#sep-4) | Suppression avec impact dans `delete()`, en une transaction, confirmation par 409 | 2 j |
| 0 | [MOD-1](#mod-1) | Contrôles d'un module inactif ignorés | 1 j |
| 0 | [BACK-5](#back-5) | Erreur 500 des listes pour un utilisateur restreint | 1 h |
| 0 | [BACK-4](#back-4) | Plafond de `limit` | 1 h |
| 0 | [1.4](#bogues) | `session_id` lu à la place de `session.id` ; tri d'une colonne many2one par libellé | ½ j |
| 0 bis | Vague 0 bis | Audit initial des dépendances, tri, montées de version, exceptions écrites | 2 j |
| 0 bis | [SEC-5](#sec-5) | Dépendances Python verrouillées avec empreintes ; `pytest` et `maturin` sortis de l'exécution | 1 j |
| 1 | [TRANS-1](#trans-1) | Tests à chaque poussée, passe « sans module », tests qui bornent les requêtes | 2 j |
| 1 | [TRANS-2](#trans-2) | `ruff`, `mypy` progressif, ESLint, `knip` ou `depcheck`, en ne bloquant que les nouvelles erreurs | 1 j |
| 1 | Vague 0 bis | Audit des dépendances en CI, Dependabot ou Renovate | 1 j |
| 1 | [BACK-3](#back-3) | Index des clés étrangères | 1 j |
| 1 | [BACK-7](#back-7) | SQLite : WAL, `busy_timeout`, `foreign_keys` | ½ j |
| 1 | [FRONT-2](#front-2) | `watch` profonds retirés | ½ j |
| 1 | [FRONT-3](#front-3) | Plus de copie de tous les cours au dépôt | ½ j |
| 1 | [FRONT-4](#front-4) | Court terme : pages en parallèle, `signal` transmis à `fetch`, champs calculés lourds retirés des listes en attendant `fields=` | 1 j |
| 1 | [FRONT-7](#front-7) | Photos hors des listes, vignette par adresse dédiée, route d'avatar allégée | 2 à 3 j |
| 1 | [BACK-1](#back-1) | Collecte du solveur en lot, test de nombre de requêtes, test de parité du score | 2 à 3 j |
| 1 | [BACK-8](#back-8) | Surcoût fixe : plus de commit en cours de lecture, groupes chargés par niveau, paramètres groupés | 2 j |
| 1 | [FRONT-5](#front-5) | Visualiseur : `Map` par créneau, volet virtualisé, mise à jour ciblée | 3 j |
| 1 | [FRONT-6](#front-6) | Schéma versionné et mis en cache ; pages chargées à la demande ; `vue3-swatches` retiré ; module WASM compilé une fois | 3 j |
| 1 | [SEP-6](#sep-6) | Textes traduits et test ; classes sémantiques (et classe `wizard-danger-text` définie) ; `warnings_html` du socle | 2 j |
| 1 | [GEN-6](#gen-6) | `PeriodTransitionManager` : règles au serveur, enregistrement en une transaction, code unique par type et établissement, `alert()` remplacés | 2 j |
| 1 | [SEP-1](#sep-1) | Vérifier le contrôle de double réservation des salles en saisie manuelle (`CourseClassroomRequirement`) | ¼ j |
| 1 | [GEN-6](#gen-6) | `GenericPivot` : sélection et libellé neutres | ¼ j |
| 1 | [SEC-5](#sec-5) | HSTS ; domaines Google retirés de la CSP ; mesure des colonnes en Inter | ½ j |
| 1 | [SEC-5](#sec-5) | Identifiants remplacés par une empreinte dans les journaux, durée de conservation ; registre RGPD ; minimisation des données envoyées à l'assistant, information des utilisateurs | 1 j |
| 1 | [TRANS-2](#trans-2) | Vidéos retirées et ignorées (`.gitignore`), captures compressées, Git LFS pour les nouveaux médias ; dérives d'`architecture.md` corrigées (§ 5.B, § 18.D) | 1 j |
| 1 | [MOD-3](#mod-3) | Registre unique des moteurs, vérifié au démarrage | ½ j |
| 2 | [SEP-5](#sep-5) | Temps 1 : `fields=`, projection légère pour la grille, champs calculés par lot, `name_search` | 5 j |
| 2 | [BACK-2](#back-2) | Champs calculés par lot, aucune requête dans une propriété exposée | (avec SEP-5) |
| 2 | [GEN-6](#gen-6) | Mixin `HasResourceConstraint` (corrige aussi le N+1 de `constraint_record`), ligne de contraintes supprimée avec sa ressource | 2 j |
| 2 | [FRONT-1](#front-1) | Options de relation par `name_search`, fin de l'invalidation forcée | (avec SEP-5) |
| 2 | [SEP-5](#sep-5) | Temps 2 : mode serveur unique pour toutes les listes, `read_group`, inventaire des champs calculés | 13 j |
| 2 | [GEN-2](#gen-2) | `useResourceSchema()` et clé d'injection typée | 3 j |
| 2 | [SEP-6](#sep-6) | Enveloppe d'erreur unique, codes déclarés, `ApiError` et comportements par code | 4 j |
| 2 | [GEN-5](#gen-5) | Routes de placement remplacées par des méthodes de `Course` et l'erreur avec charge utile | 3 j |
| 2 | [GEN-1](#gen-1) | Découpage d'`App.vue`, `GenericList.vue`, `GenericForm.vue` | 15 j |
| 2 | [GEN-3](#gen-3) | Types simples dans le registre de widgets | 3 j |
| 2 | [GEN-6](#gen-6) | `useSearchableDropdown`, `utils/markdown.ts`, cache des actions | 2 j |
| 2 | [SEP-3](#sep-3) | Types générés, corps Pydantic (le bandeau de nouvelle version est avancé en vague 0, avec SEP-1) | 2 j |
| 2 | [GEN-4](#gen-4) | Types partagés et JSON Schema des `ui.json`, synonymes supprimés | 3 j |
| 2 | [MOD-2](#mod-2) | Métier sorti du socle front, test des imports | 2 j |
| 2 | [MOD-4](#mod-4) | Porte `core.models` réservée au socle ; API publiques ; test des routes en double, puis un préfixe par module ; règle France écrite ; tests rangés ; `tools/` | 3 j |
| 2 | [GEN-6](#gen-6) | Unicité déclarative (`_unique`) et messages des contraintes existantes | 2 j |
| 2 | [TRANS-2](#trans-2) | `architecture.md` découpé sans renuméroter, listes générées, test des renvois | 2 j |
| 3 | [SEC-5](#sec-5) | Unités systemd durcies ; sessions révocables, durée de vie absolue, « me déconnecter partout » | 4 j |
| 3 | [BACK-8](#back-8) | Exécuteur séparé et plusieurs workers par défaut, après le limiteur de débit partagé | 3 j |
| 3 | [BACK-6](#back-6) | Plan multi-base, lots 1 à 4 | 30 j |

**Écarté, pour mémoire** (décisions du 2026-12-29) : l'empreinte à la place du mode exclusif et
le contrôle serveur des chevauchements à l'enregistrement d'un calcul navigateur
([SEP-1](#sep-1)) ; figer Timefold et les règles réglées par les données ([MOD-3](#mod-3)) ; toute
modification du code Java ([MOD-4](#mod-4)) ; la route de libellé au pluriel, et le Worker de
calcul gardé d'un calcul à l'autre ([FRONT-6](#front-6)) ; la mémoïsation par requête
([BACK-2](#back-2)) ; le stockage des photos hors de la base ([FRONT-7](#front-7)) ; la restauration
réservée au super-administrateur ([SEC-3](#sec-3)).

**Décision à part, non planifiée :** réécrire l'historique Git (`git filter-repo`) pour en sortir
les anciennes vidéos ([TRANS-2](#trans-2)). Elle oblige chacun à recloner.

**Vague 0 — priorité, sécurité et intégrité (environ six semaines).** Elle commence par le score
calculé dans le Worker WASM ([BACK-1](#back-1), priorité décidée le 2026-12-29) : un à deux jours,
et plus aucune requête serveur pour le score à chaque glisser-déposer, soit 2,5 s de calcul serveur
en moins par dépôt. Elle ferme ensuite **toutes les failles qui exposent un établissement à un
autre, ou des données personnelles à qui n'a pas le droit de les voir** : la console d'instance
(SEC-1, SEC-2), la route `display_name`, la restauration, la SSRF, la redirection, la limitation de
débit, les corps de requête sans plafond, la promotion OIDC, la clé de démonstration, la bombe ZIP,
la fuite par le temps de la réinitialisation, les routes `async` qui figent le worker, la pile
d'appels renvoyée au navigateur (MOD-4) et la page sans plafond (BACK-4). Elle protège le résultat
d'un calcul navigateur des écritures concurrentes et des moteurs périmés (SEP-1 ; son contenu reste
non revérifié, par choix) et corrige les bogues de la section 1.4 classés en vague 0 (SEP-2, SEP-4,
MOD-1, BACK-5, dédoublonnage des séances, tri des many2one). **À faire avant toute ouverture
de l'instance à plusieurs établissements**, y compris la démonstration publique si elle héberge
plusieurs bases.

**Vague 0 bis — dépendances vulnérables (trois jours, menée en parallèle de la vague 0).** Cet audit
n'a pas pu chercher les failles connues des bibliothèques utilisées : les outils qui le font
interrogent des bases en ligne, et il a été mené sans réseau (section 11). Cette vague comble ce
manque, une première fois à la main, puis automatiquement.

*1. Le périmètre.* Le dépôt mêle cinq familles de dépendances :

| Famille | Fichiers | Livré aux établissements ? |
|---|---|---|
| Python | `backend/requirements.txt`, `backend/requirements-with-timefold.txt`, `desktop/requirements-windows.txt`, `desktop/windows/smoke/requirements.txt` | oui (serveur, paquet Windows) |
| JavaScript de l'application | `frontend/package-lock.json` | oui pour les dépendances d'exécution, non pour les outils de construction |
| JavaScript du site public | `site/package-lock.json` | non, mais le site est construit en CI et publié |
| Rust | `solverforge_engine/rust/Cargo.lock` (cœur, liaison Python, WebAssembly) | oui, dans le serveur et dans le navigateur |
| Java | `timefold_engine/java_heatmap_hook/pom.xml` | seulement avec Timefold |

Les bibliothèques du système (Pango, Cairo… pour WeasyPrint) relèvent des mises à jour de la
distribution, hors de ce périmètre.

*2. L'audit initial*, sur un poste ou en CI avec accès au réseau :
- **`osv-scanner`** lit d'un seul passage tous les fichiers de verrouillage ci-dessus (PyPI, npm,
  crates.io, Maven) contre la base OSV ;
- **en complément, l'outil propre à chaque famille :** `pip-audit` dans l'environnement Python
  réellement installé, `npm audit --omit=dev` pour ce qui est livré, puis sans ce filtre,
  `cargo audit` (base RustSec) sur le `Cargo.lock`. Les fichiers Python ne fixent que des
  minimums : on audite donc l'environnement installé, et non `requirements.txt`, tant que le
  fichier verrouillé de [SEC-5](#sec-5) (point 7) n'existe pas ;
- **deux cas à regarder à la main :** la copie modifiée de `solverforge-solver` dans
  `rust/vendor/`, que `cargo audit` voit sous le numéro de version d'origine, et le code Java, qui
  est **seulement audité, sans modification** ([MOD-4](#mod-4), décision du 2026-12-29). Toute
  faille trouvée côté Java est présentée pour décision.

*3. Le tri.* Pour chaque faille : sa gravité, et surtout si elle **concerne vraiment**
Skolastix, c'est-à-dire une dépendance livrée et une fonction vulnérable effectivement appelée.
- **Correctif disponible :** monter de version, puis lancer les tests.
- **Pas de correctif, ou faille sans effet ici :** une exception écrite, avec sa justification et
  une date de réexamen, dans un fichier versionné (par exemple `security/exceptions.yaml`), que la
  CI relit.

*4. Le résultat* rejoint le corpus : une section « Dépendances » ajoutée à ce document, avec les
failles trouvées, les montées de version faites et les exceptions accordées.

*5. Rendre l'audit permanent :*
- un travail de CI hebdomadaire, et à chaque changement d'un fichier de dépendances
  ([TRANS-1](#trans-1)), qui échoue sur une faille grave non justifiée ;
- Dependabot ou Renovate pour proposer les montées de version ([SEC-5](#sec-5), point 7) ;
- le fichier Python verrouillé avec empreintes (même point), sans lequel deux audits du même commit
  peuvent porter sur des versions différentes.

**Vague 1 — gains rapides (environ six semaines).** Ces corrections sont courtes, et leurs gains
sont mesurés ou directement mesurables :

- index des clés étrangères : grille de 20,6 s à 3,8 s ;
- copie supprimée au glisser-déposer : 80 à 800 ms gagnés par dépôt ;
- `watch` profonds retirés : de 0,4 à 5,6 s de blocage évités ;
- photos sorties des listes : environ 31 Mo de moins sur l'écran Cours › Liste d'un
  établissement qui a des photos ;
- collecte du solveur en lot, et surcoût fixe de chaque requête ramené d'environ 25 requêtes SQL
  à une dizaine ;
- schéma mis en cache, pages chargées à la demande, moteur WASM compilé une seule fois ;
- visualiseur : recherche des cours par créneau, volet virtualisé, mise à jour ciblée.

La CI, les tests qui bornent le nombre de requêtes et les analyseurs statiques passent en premier,
pour verrouiller ces gains. S'y ajoutent les corrections courtes : traductions, classes
sémantiques et avertissements mutualisés ([SEP-6](#sep-6)), `PeriodTransitionManager` et
`GenericPivot` ([GEN-6](#gen-6)), HSTS, CSP, journaux et RGPD ([SEC-5](#sec-5)), médias et dérives
de la documentation ([TRANS-2](#trans-2)), registre des moteurs ([MOD-3](#mod-3)).

**Vague 2 — structure (environ trois mois).** C'est le cœur du sujet. Il s'agit de faire passer la
requête (domaine, tri, projection, regroupement) **du navigateur au serveur**, en deux temps
([SEP-5](#sep-5)) : d'abord rendre chaque requête bon marché et mesurer, puis passer toutes les
listes d'une ressource en mode serveur unique. Il s'agit ensuite de découper les trois composants
« fourre-tout » sur une couche schéma unique ([GEN-1](#gen-1), [GEN-2](#gen-2), [GEN-3](#gen-3)),
de donner à toute l'application une enveloppe d'erreur unique avec des codes déclarés
([SEP-6](#sep-6), [GEN-5](#gen-5)), de typer le contrat et les `ui.json` ([SEP-3](#sep-3),
[GEN-4](#gen-4)), et de ranger ce qui déborde de son module ([MOD-2](#mod-2), [MOD-4](#mod-4)).
C'est ce qui conditionne la tenue au-delà d'un gros lycée, et la vitesse d'évolution du front.

**Vague 3 — montée en charge et durcissement.** Le plan multi-base existant ([BACK-6](#back-6)),
**après** les vagues 1 et 2, parce que les lenteurs mesurées sur une seule base apparaîtront avant
ses limites. S'y ajoutent l'exécuteur séparé et plusieurs workers par défaut, une fois le limiteur
de débit partagé entre workers ([BACK-8](#back-8)), les unités systemd durcies et les sessions
révocables ([SEC-5](#sec-5)).

## 11. Ce que cet audit n'a pas couvert

- **Le moteur de résolution lui-même** : qualité des solutions, temps de convergence, mémoire
  d'un calcul serveur. Seul son branchement a été audité.
- **La distribution Windows et le paquet Debian** au-delà des unités systemd.
- **L'accessibilité et le design**, traités par l'audit RGAA de décembre
  ([`archive/audit_design_rgaa.md`](archive/audit_design_rgaa.md)).
- **Un vrai test de charge** (plusieurs utilisateurs simultanés sur PostgreSQL) : les projections
  à 100 et 1 000 établissements sont **extrapolées** à partir de mesures unitaires. Ce serait le
  complément naturel de la vague 1, pour mesurer l'effet des corrections.
- **Les dépendances connues vulnérables** (`pip-audit`, `npm audit`, `cargo audit`) : elles demandent le réseau.
  La vague 0 bis du plan d'action ([section 10](#plan-action)) s'en charge. *Fait le 2026-12-29 :
  voir la [section 12](#dependances).*

<a id="dependances"></a>

## 12. Dépendances (vague 0 bis, audit initial du 2026-12-29)

Audit fait avec accès au réseau, sur l'arbre de travail du chantier (après la vague 0). Outils :
`osv-scanner` 2.8.1 (base OSV, tous les fichiers de verrouillage d'un seul passage), `pip-audit`
2.10.1 (installé dans un environnement à part, jamais dans `backend/.venv`), `npm audit` (npm
11.19), `cargo audit` 0.23.0 (base RustSec, 1 709 avis). Le crochet Java a été **seulement audité**
(décision du 2026-12-29).

### Ce qui a été trouvé

| Famille | Avant | Après |
|---|---|---|
| Python, environnement installé (`backend/.venv`) | 113 avis sur 15 paquets, dont 5 paquets étrangers à Skolastix (voir plus bas) | — |
| Python, paquets du fichier verrouillé `backend/requirements.txt` (64 paquets), aux versions installées | 81 avis sur 10 paquets livrés | 1, sans correctif publié : exception |
| JavaScript de l'application, livré (`npm audit --omit=dev`) | 6 (3 hautes, 3 modérées) | 3 modérées, outil d'extraction des textes : exception |
| JavaScript de l'application, avec les outils | 17 (2 critiques, 6 hautes, 9 modérées) | 5 modérées, outils seulement : exception |
| JavaScript du site public | 5 (1 critique, 2 modérées, 2 faibles) ; rien de livré | 2 faibles : exception |
| Rust (`Cargo.lock`, 83 crates) | 2 avis PyO3 (3 pour osv-scanner), 3 crates retirées par leur auteur (*yanked*) | avis PyO3 : exceptions ; plus de crate retirée |
| Java (wheel `timefold`, `pom.xml` du crochet) | 6 avis sur 3 bibliothèques embarquées par Timefold | inchangé : présenté pour décision |

**Les fichiers Python ne fixaient que des minimums**, comme l'audit l'avait relevé ([SEC-5](#sec-5),
point 7) : `osv-scanner` les lit en prenant ces minimums (Pillow 9.5, Authlib 1.3…), ce qui n'a pas
de sens. L'audit de référence est donc celui du fichier verrouillé créé à cette occasion.

**Paquets étrangers dans `backend/.venv`.** `aiohttp`, `multidict` (par `edge-tts`), `urllib3`
(par `requests`), `soupsieve` (par `beautifulsoup4`, `markitdown`) et `setuptools` ne sont pas des
dépendances de Skolastix : ce sont des outils installés à la main dans le venv de développement
(scripts de `user_doc/demo_video/`, conversion de documents). Ils n'entrent dans aucun paquet livré,
et le fichier verrouillé ne les contient pas. À sortir du venv (un venv à part pour ces scripts) :
`moviepy` y exige d'ailleurs Pillow < 12, incompatible avec le Pillow corrigé.

### Montées de version faites

Chaque montée est la plus petite qui corrige **toutes** les failles connues du paquet, sans changer
de version majeure quand c'était possible ; les autres versions restent celles que la suite de
tests validait.

| Paquet | Avant → après | Failles corrigées (gravité la plus haute) | Concerne Skolastix ? |
|---|---|---|---|
| Authlib | 1.7.2 → 1.9.12 | 9 (dont contournement de vérification de signature JWS) | oui : connexion OIDC |
| joserfc (par Authlib) | 1.7.4 → 1.7.7 | 2 (déni de service) | oui : jetons OIDC |
| WeasyPrint | 69.0 → 70.0 | 2 (haute : chargement de ressources hors `url_fetcher`, images passées à Pillow sans contrôle) | oui : impressions PDF |
| Pillow (par WeasyPrint) | 11.3.0 → 13.0.0 | 59 (décodeurs d'images) | oui : images des PDF, icône du paquet Windows |
| cryptography | 49.0.0 → 50.0.2 | 1 (PKCS#7, non appelé) | dépendance directe (Web Push) |
| fastapi-mail | 1.6.5 → 1.6.8 | — (exigeait cryptography < 50) | — |
| pydantic-settings | 2.14.1 → 2.14.2 | 1 (secrets par lien symbolique, non utilisé) | non |
| anyio | 4.13.0 → 4.14.2 | 2 | indirectement (Starlette) |
| dnspython (par email-validator) | 2.8.0 → 2.9.2 | 2 (déni de service) | peu : validation d'adresses |
| brotli (par fonttools) | 1.2.0 → 1.2.1 | 1 (écriture hors limites au décodage) | peu : polices des PDF |
| certifi | 2026.4.22 → 2026.11.20 | 1 (autorité de certification compromise retirée) | oui : appels HTTPS sortants |
| Vite (front) | 5.4.21 → 6.4.6 | 9 (et 7 sur le Vite 8 propre à Vitest, retiré), dont la **critique** « serveur de développement exposé au réseau : exécution de code » | oui en développement (`start_services.sh --network`) ; rien en production |
| Vue | 3.5.34 → 3.5.48 | 1 haute (`@vue/server-renderer`, non utilisé) | non |
| Vitest (et `@vitest/mocker`), happy-dom | 4.1.10 → 4.1.12, 20.11.2 → 21.0.4 | 3 et 3 (outils de test) | non |
| `cross-spawn`, `ws`, `semver`, `brace-expansion`, `source-map-js` (front, indirectes) | `npm audit fix` | 1 critique et 4 hautes (outils de construction et de test) | non |
| Vite du site public | 5.4.21 → 6.4.6 (`overrides` de `site/package.json`) | 9, dont la critique | non (le site est statique) |
| serde (Rust) | 1.0.229 → 1.0.230 | version retirée par son auteur | — |

Avec Vitest 4.1.12, les tests du front tournent sur le Vite 6 du projet, au lieu d'un Vite 8
installé à part pour Vitest : `rolldown` et `lightningcss` sortent de `package-lock.json`.

### Exceptions accordées

Inscrites dans [`security/exceptions.yaml`](../security/exceptions.yaml), avec leur justification
et une date de réexamen (2027-03-31) ; `security/audit_exceptions.py` en tire les options
d'exclusion de chaque outil.

| Faille | Paquet | Pourquoi une exception |
|---|---|---|
| GHSA-rr9w-vmjp-9cg9 | Pillow 13.0.0 | aucun correctif publié ; `ImageMath`, seul touché, n'est appelé ni par Skolastix ni par WeasyPrint |
| RUSTSEC-2025-0020, RUSTSEC-2026-0177 | PyO3 0.22.6 | fonctions vulnérables jamais appelées ; le correctif (PyO3 0.29) demande de migrer la liaison Python vers la nouvelle API de PyO3 : **chantier à planifier** |
| GHSA-36hh-v3qg-5jq4 (RUSTSEC-2026-0176) | PyO3 0.22.6 | seules les versions 0.24 à 0.28 sont touchées (RustSec) |
| GHSA-qxr8-q827-836c, GHSA-3g3m-2fjr-6pw4, GHSA-g3hv-75wg-m249, GHSA-c859-jr93-m5j4 | glob, minimatch (front) | outil d'extraction des textes de vue3-gettext et outil de test : motifs écrits par les développeurs ; absents du code livré (vérifié dans `vite build`) ; seul correctif proposé : revenir à vue3-gettext 2.4 |
| GHSA-238p-pmpm-9mq7 | KaTeX (site, par Mermaid 11) | faible ; schémas écrits par l'équipe ; correctif avec Mermaid 13 (majeure) |
| GHSA-g3pr-3p32-fp23 ; quatre avis Logback ; GHSA-rqfh-9r24-8c9r | Micrometer 1.14.7, Logback 1.5.18, AssertJ 3.27.3 (Java, dans la wheel `timefold` 1.24.0b0) | **présentées pour décision** (`status: pending`) : moteur optionnel, jamais embarqué par les paquets ; pas de serveur HTTP, pas de configuration Logback venue de l'extérieur, assertion de test jamais appelée ; correctif seulement avec une future version de Timefold |

**Cas manuels.** La copie modifiée de `solverforge-solver` (`rust/vendor/`, version d'origine
0.32.0) : aucun avis publié, ni dans RustSec ni dans OSV, pour cette crate ni pour les autres crates
SolverForge 0.32.0. Le `pom.xml` du crochet ne déclare que `timefold-solver-core` 1.24.0 (sans avis) ;
les bibliothèques Java réellement chargées sont celles de la wheel `timefold`, lues une par une
(`META-INF/maven/…/pom.properties`) et interrogées dans OSV.

**Fichiers sans verrouillage restant.** `desktop/windows/smoke/requirements.txt` (pywinauto, psutil,
Pillow) n'est installé que sur la machine Windows de la CI, pour le test de fumée, jamais livré :
laissé sans versions figées.

### Verrouillage Python (SEC-5, point 7)

Fait en même temps : `backend/requirements.in` (dépendances directes, bornes larges) produit
`backend/requirements.txt` (versions exactes et empreintes, `uv pip compile --universal
--generate-hashes`), installé avec `--require-hashes` par `install.sh` et les deux scripts de
paquetage ; `pytest` est sorti dans `requirements-dev.txt`, `maturin` dans
`requirements-build.txt` ; `httpx` reste une dépendance d'exécution. Détail : `architecture.md`
§ 27.A. En passant, le paquet Windows manquait de `nh3` (texte mis en forme, importé au démarrage) :
ajouté.

### Ce qui reste (vague 1, avec TRANS-1)

- l'audit en CI, chaque semaine et à chaque changement d'un fichier de dépendances, qui échoue sur
  une faille non justifiée ou une exception échue (`security/audit_exceptions.py check`) ;
- `.github/dependabot.yml` est prêt (pip, npm du front et du site, cargo, actions GitHub) : son
  comportement sur des fichiers produits par `uv pip compile` est à vérifier à sa première
  exécution ;
- la montée de PyO3 vers 0.29 (chantier à part, voir les exceptions) ;
- la décision sur les avis Java de la wheel `timefold`.
