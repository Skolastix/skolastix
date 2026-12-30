# Dossier d'Architecture Logicielle (DAL) : Skolastix

**Version** : 2.0.0  
**Statut** : Approuvé  
**Dernière mise à jour** : 2026-12-23 (application installable, tablette et téléphone : §32)  

Ce document décrit l'architecture globale cible du projet Skolastix, notre outil open-source d'aide à la conception et d'optimisation d'emplois du temps scolaires. Il est le pendant technique de `specs/spec.md` (le fonctionnel) : chaque évolution met à jour l'un et/ou l'autre (voir `AGENTS.md`).

---

## 1. Vision et Objectifs Architecturaux

Le logiciel Skolastix doit résoudre un problème d'optimisation hautement complexe (NP-complet) tout en offrant une réactivité digne d'une application de bureau. 

### Objectifs Clés
- **Performance RAM (In-Memory)** : Le moteur de calcul doit travailler intégralement en mémoire vive pour évaluer des millions de combinaisons par seconde.
- **Fluidité de l'IHM (60 FPS)** : L'interface utilisateur de la grille horaire doit être ultra-réactive et gérer le glisser-déposer sans temps de latence visible.
- **Extensibilité** : Le modèle de données doit être capable d'absorber des structures de cours très complexes (barrettes, alignements, groupes, co-enseignement).

---

## 2. Architecture Globale (3-Tiers Découplée)

Le système est structuré selon un modèle classique découplé en trois couches distinctes :

```mermaid
graph TD
    UI[Frontend: Vue 3 SPA / Vite] <-->|API REST / JSON| API[Backend: FastAPI / Python]
    UI <-->|Web Worker| WASM[Moteur SolverForge en WebAssembly : mode client, par défaut]
    API <-->|In-Memory RAM Data| Solver[Moteurs de résolution : SolverForge en Rust, Timefold optionnel]
    API <-->|SQLAlchemy ORM| DB[(Persistance: SQLite / PostgreSQL)]
```

### A. Couche Présentation (Frontend - SPA)
- **Technologie** : Vue 3 (via Vite) et TypeScript.
- **Styling** : CSS natif (variables CSS, styles `scoped` des composants), sans framework, reposant sur des jetons de design (couleurs, typographie, rayons) et trois thèmes (clair, sombre, strict) ; transitions natives de Vue. Voir § 30.
- **Rôle** : Rendre la grille horaire interactive, gérer le Drag & Drop côté client pour une manipulation manuelle, et consommer l'API du backend.

### B. Couche Service & Moteur (Backend - API & Solveur)
- **Technologie Backend** : Python (FastAPI).
- **Couche d'Abstraction & Validation** : SQLAlchemy ORM (pour l'accès aux données) et Pydantic (pour la validation des schémas d'API).
- **Rôle API** : Exposer les endpoints REST sécurisés, orchestrer les données et valider les modifications.
- **Moteurs d'Optimisation** : **SolverForge** (Rust, moteur par défaut) et **Timefold** (Java via JPype, optionnel), derrière un contrat commun ; voir §26 pour l'architecture complète.
  - *Fonctionnement* : le backend lit les données persistées en DTOs neutres, chaque moteur les traduit en son propre modèle en mémoire (variables : créneau et semaine pour le placement, salle pour l'attribution des salles ; contraintes hard/medium/soft), puis lance sa recherche locale. Par défaut, le calcul tourne **dans le navigateur** (moteur SolverForge compilé en WebAssembly, §26.H) ; le mode serveur reste disponible.
  - *Architecture de Validation Duale* : Pour des raisons de performance, lors de la sauvegarde de la solution, l'écriture commune aux deux moteurs accède directement aux attributs ORM (Direct Attribute Assignment) et fait un `commit()` brut, sans appeler les méthodes de validation de l'API (ex: `Course.validate_placement_conflicts()`). Cela évite de vérifier à nouveau en Python une règle métier déjà vérifiée par le moteur (ex: chevauchements, débordement de grille).

### C. Couche Données (Persistance)
- **Technologie de Persistance (Développement & V1)** : SQLite (Base locale et légère).
- **Technologie de Persistance (Cible Production)** : PostgreSQL.
- **Rôle** : Assurer la cohérence stricte des données et la persistance à long terme des ressources et des emplois du temps validés. L'utilisation de SQLAlchemy ORM garantit une transition transparente de SQLite vers PostgreSQL en modifiant simplement la chaîne de connexion.

### D. Pourquoi ces choix techniques

Décisions prises au démarrage du projet (V1, mai 2026), toujours en vigueur. Le moteur
d'optimisation a évolué depuis : Timefold seul au départ, puis SolverForge (Rust) comme moteur par
défaut, Timefold restant optionnel (voir `plan_migration_multi_solver.md`).

- **SQLAlchemy 2 + Pydantic v2** : un seul code de requêtage pour SQLite et PostgreSQL, et des
  schémas d'API validés automatiquement en entrée comme en sortie. *Écartés* : le SQL direct
  (sqlite3/psycopg), qui aurait dupliqué les requêtes pour chaque dialecte, et Tortoise ORM,
  asynchrone mais moins mûr et sans outillage de migration comparable à Alembic.
- **Vue 3 (Composition API) + TypeScript + Vite** : une réactivité fine, adaptée à une grille
  horaire rafraîchie en continu pendant le glisser-déposer sans tout réévaluer ; des composants
  `.vue` qui regroupent gabarit, logique et style ; un serveur de développement instantané.
  *Écartés* : React, dont la gestion d'état est plus verbeuse et qui n'a pas d'équivalent natif
  aussi simple que `<Transition>`, et Vue 2, en fin de vie.
- **Pas de Docker** : environnement virtuel Python et `node_modules` locaux (§3). Démarrage local
  rapide sans compétence en conteneurs, aucune couche de virtualisation, et une machine qu'on
  nettoie en supprimant deux dossiers.

---

## 3. Isolation des Environnements et Containerisation

Pour éviter de polluer le système hôte avec des dépendances globales et garantir la portabilité du projet, Skolastix implémente une isolation stricte des environnements de développement.

### A. Backend Python : Environnement Virtuel (`.venv`)
Le backend utilise un environnement virtuel local pour isoler les packages Python :
- **Mécanisme** : Création d'un dossier `.venv` à la racine du sous-projet backend (`python -m venv .venv`).
- **Activation** : `source .venv/bin/activate` (Linux/macOS) pour s'assurer que toutes les dépendances (FastAPI, SQLAlchemy, module du moteur SolverForge, et Timefold s'il est installé avec `--with-timefold`) restent confinées localement au projet. `install.sh` crée et met à jour ce venv (§27.A).

### B. Frontend Vue 3 : Isolation Native via `node_modules`
- **Mécanisme** : Contrairement à Python, l'écosystème Node.js isole **nativement** les dépendances. Lorsque nous exécutons `npm install` (ou `pnpm install`), toutes les dépendances de Vue 3, Vite et TypeScript sont téléchargées exclusivement dans le dossier local `node_modules` à la racine du frontend.
- **Sécurité** : Aucun package n'est installé globalement sur ton OS. Supprimer le dossier `node_modules` suffit à nettoyer entièrement ta machine.

### C. Configuration Générale d'Instance (`instance.yaml`) et Compatibilité Multi-SGBD

La configuration de la base de données vit dans un fichier **`instance.yaml`**, à la racine du
dépôt (non versionné — voir `instance.example.yaml`, le gabarit documenté et versionné). Le chemin
peut être surchargé via la variable d'environnement `SKOLASTIX_CONFIG`. Ce fichier accueillera au
fil des chantiers d'autres sections indépendantes (`server`, `smtp`, `auth`, `identity_providers`,
`super_admins`...) — une seule imbrication par domaine, un seul fichier, pas de multiplication de
fichiers de config.

**Chargement** (`backend/app/core/config.py`) : `pydantic-settings` (`BaseSettings`) avec une
source YAML personnalisée (`YamlConfigSettingsSource`), qui reste prioritaire sur `.env` (plus
utilisé). Les réglages d'un module vivent dans sa propre section (`timetable_solver:`, § 28.H) ;
les anciens noms `SOLVER_*` du premier niveau restent lus. Convention `${env:NOM_VAR}` dans une valeur YAML : substituée par la variable
d'environnement correspondante — permet de référencer un secret (mot de passe SMTP, client OIDC...)
sans l'écrire en clair dans le fichier, valable pour n'importe quelle section future sans code
supplémentaire (substitution récursive sur tout le dict chargé).

**Section `database` :**
```yaml
database:
  backend: sqlite            # sqlite | postgresql
  directory: .                # obligatoire si backend=sqlite (répertoire des fichiers *.db)
  host: /var/run/postgresql   # obligatoire si backend=postgresql (socket local si commence par "/")
  port: 5432
  user: skolastix
  password: ${env:PGPASSWORD}
  database_prefix: skolastix_
```
Validation croisée (`DatabaseConfig`, `model_validator`) : `directory` exigé ssi `backend=sqlite`,
`host` exigé ssi `backend=postgresql` — pas deux champs indépendamment requis.

`build_database_url(db_name: str)` (`config.py`) construit l'URL SQLAlchemy selon le backend
sélectionné, pour une base nommée `db_name` — le registre des bases (`db_registry.engine_for`, §16.B)
l'appelle avec le slug de base, déjà validé, et la connexion de maintenance PostgreSQL avec
`postgres`. L'URL est construite **par composants** (`sqlalchemy.engine.URL.create`), jamais par
concaténation de chaînes (audit d'architecture du 2026-12-29, SEC-2) : concaténé, un nom de base
`x?host=203.0.113.9` déplaçait la connexion vers un hôte arbitraire avec les identifiants du rôle
applicatif, et un mot de passe contenant `@` ou `/` cassait l'URL. Avec `URL.create`, le nom de base
n'est jamais qu'un nom de base.

**Portabilité du code** (au-delà du simple choix d'URL) :
- `CRUDMixin.read()` (`base.py`) applique toujours un tri explicite (l'ordre du modèle,
  `__default_order__`, à défaut l'id — voir § 15.AQ) : sans lui, l'ordre de retour "semblait" suivre
  l'ordre d'insertion sur SQLite, un hasard d'implémentation non garanti par le SGBD — et
  effectivement non respecté par PostgreSQL. Le texte s'y trie avec une collation explicite
  (`und-x-icu`), déclarée aussi sous SQLite, pour un même ordre sur les deux moteurs.
- Les colonnes `String(n)` sont ignorées en longueur par SQLite mais réellement appliquées par
  PostgreSQL (`StringDataRightTruncation`) — piège rencontré et corrigé dans plusieurs jeux de
  données de test (`backend/tests/`) qui dépassaient silencieusement la longueur déclarée.

**Suite de tests rejouable sur les deux backends** (`backend/tests/db_test_utils.py`) : chaque
fichier de test construit son moteur via `make_test_engine()` (SQLite en mémoire par défaut,
PostgreSQL local si `SKOLASTIX_TEST_DB_BACKEND=postgres`) au lieu de coder en dur
`sqlite:///:memory:` — factorise ce qui était dupliqué à l'identique dans 8 fichiers. Prérequis
PostgreSQL local (une fois, pas de CI pour ce chantier — voir §20.B) :
```bash
createdb -h /var/run/postgresql skolastix_test
```
Le rôle du système d'exploitation courant (authentification "peer" par socket unix, sans mot de
passe) est utilisé tel quel en local. `backend/tests/conftest.py` purge les tables au début de la
session en mode PostgreSQL (filet de sécurité si une exécution précédente a été interrompue avant
son `drop_all` — chaque fichier isole déjà correctement ses propres tests via `create_all`/
`drop_all` en `scope="function"`).

### D. Script d'automatisation unifié (`start_services.sh`)
Pour simplifier les redémarrages de l'environnement de **développement**, un script d'automatisation est disponible à la racine du projet (en production : service systemd, §27.C) :
- **Chemin** : `./start_services.sh`
- **Fonctionnalités** :
  - `start` : Lance le backend FastAPI et le frontend Vite en tâche de fond, redirigeant les sorties dans `logs/backend.log` et `logs/frontend.log`.
  - `stop` : Arrête proprement les processus Skolastix de ces ports (jamais un autre programme), en laissant aux résolutions en cours le temps d'enregistrer leur meilleure solution (§27.D).
  - `status` : Affiche l'état des ports, les PIDs, et le port vers lequel Vite relaie `/api`.
  - Ports : `SKOLASTIX_BACKEND_PORT` / `SKOLASTIX_FRONTEND_PORT` (8000 et 3000 par défaut), voir §27.B.
  - `logs` : Affiche les 10 dernières lignes de logs pour chaque service.
  - `restart` : Enchaîne un arrêt et un démarrage propre des services.

---

## 4. Flux d'Optimisation de l'Emploi du Temps

Deux chemins, selon `timetable_solver.execution_mode` (§26.H). Les deux finissent par la même écriture en
base (§26.D).

**Mode client (par défaut) : le calcul tourne dans le navigateur.**

```mermaid
sequenceDiagram
    participant UI as Interface Vue 3
    participant W as Web Worker (SolverForge WASM)
    participant API as Backend FastAPI
    participant DB as SQLite / PostgreSQL

    UI->>API: GET /api/solver/mode → "client"
    UI->>API: GET /api/solver/{kind}/problem
    API->>DB: Lecture des données (DTOs neutres)
    API-->>UI: Problème en JSON
    UI->>W: Démarrage de la résolution
    loop Paquets de quelques secondes
        W->>W: Recherche locale (scores hard / medium / soft)
        W-->>UI: Progression, annulation possible entre deux paquets
    end
    W-->>UI: Meilleure solution
    UI->>API: POST /api/solver/{kind}/result
    API->>DB: Écriture commune de la solution
    API-->>UI: OK (et phase suivante pour « Optimiser »)
```

**Mode serveur : le calcul tourne dans le backend.**

```mermaid
sequenceDiagram
    participant UI as Interface Vue 3
    participant API as Backend FastAPI
    participant SV as Moteur (SolverForge ou Timefold)
    participant DB as SQLite / PostgreSQL

    UI->>API: Lancement (assistant « Placement automatique », « Optimiser »…)
    API->>API: File d'attente, mode exclusif (solver_orchestration.py)
    API->>DB: Lecture des données (DTOs neutres)
    API->>SV: run_solve(problème, politique de terminaison)
    loop Recherche en mémoire
        SV-->>API: Progression (lue par l'interface via /api/timetable/status)
    end
    SV-->>API: Meilleure solution
    API->>DB: Écriture commune de la solution
    UI->>API: Rafraîchissement de la grille
```

---

## 5. Moteur d'API Générique Dynamique et RPC

Pour accélérer le développement et supprimer le code chaudière (boilerplate), Skolastix utilise un moteur d'API 100% dynamique et réfléchi dans [generic.py](../backend/app/core/api/generic.py).

### A. Découverte et Cartographie Automatique (MODEL_MAP)
Au démarrage du serveur, tous les modèles Python du dossier `backend/app/core/models` sont importés dynamiquement via `pkgutil` et `importlib`. Le moteur introspecte ensuite :
1. **Les modèles physiques SQL** : En lisant le registre des mappers de `Base.registry.mappers` et leurs propriétés `__tablename__`.
2. **Les modèles virtuels transitoires (`TransientModel`)** : En découvrant récursivement toutes les sous-classes de `TransientModel` pour les ajouter à la cartographie `MODEL_MAP`.

### B. Schémas Pydantic et Endpoints CRUD Déclarés à la Volée
Pour chaque ressource détectée dans `MODEL_MAP` :
- Le moteur génère dynamiquement deux schémas Pydantic V2 distincts (`CreatePayload` et `UpdatePayload`) via `pydantic.create_model` en introspectant le type de chaque colonne SQL.
- Le moteur enregistre automatiquement auprès de FastAPI les 5 routes CRUD standards (`GET /api/generic/{resource_name}`, `GET /{id}`, `POST`, `PUT`, `DELETE`).
- Les `TransientModel` sont intégrés de manière transparente pour les opérations de lecture (`GET`), mais lèvent automatiquement une exception `405 Method Not Allowed` pour les requêtes d'écriture.

**Polymorphisme plutôt que branchement par type (`if issubclass(model, TransientModel)`)** : les endpoints génériques (`generic.py`) ne testent jamais le type concret du modèle pour décider quoi faire — ils appellent uniformément `model.read()`, `model.count()`, `model.clean_payload()`, `model.create()`/`instance.update()`/`instance.delete()`, et laissent chaque classe fournir sa propre implémentation :
- `CRUDMixin` (modèles réels) implémente ces méthodes avec de vraies requêtes SQL.
- `TransientModel` fournit ses propres versions : `count()` retombe sur `len(read(...))`, `clean_payload()` renvoie le payload tel quel (pas de colonne SQL à typer), et `create()`/`update()`/`delete()` lèvent `UnsupportedOperationError` — que `generic.py` traduit en `405` (à distinguer du `400` générique réservé aux erreurs de validation métier `ValueError`).
- **Limite connue, acceptée** : `update`/`delete` sur un `TransientModel` dont `read()` exige un domaine précis (ex: `TrmdSynthesis`, qui exige `school_id`) renvoient `404` ("introuvable") plutôt que `405` ("non supporté") si l'enregistrement n'est pas trouvable sans ce domaine — l'endpoint cherche l'enregistrement par `id` seul avant d'appeler `update()`/`delete()`, qui ne sont donc jamais atteints pour lever `UnsupportedOperationError`. Non corrigé délibérément : `trmd_syntheses` est le seul `TransientModel` du projet et n'est appelé nulle part dans le frontend (aucun menu, aucun composant) — corriger un code HTTP sur un chemin inatteignable en pratique ne justifiait pas le code supplémentaire (une méthode `supports_write()` sur les deux classes + deux gardes dans `generic.py`, testée puis retirée après discussion).
- Le filtre `?ids=1,2,3` (section 15.L) est lui aussi devenu générique à ce niveau : une valeur liste sur la clé `"id"` d'un `domain` est reconnue comme un `IN(...)` par `CRUDMixin._apply_domain`, au lieu d'une branche dédiée dans l'endpoint liste.

Seul le point d'entrée `make_pydantic_model` (génération du schéma OpenAPI, section B) garde un test de type explicite : il n'a pas de colonnes SQL à introspecter pour un `TransientModel`, ce qui est une différence structurelle (schéma vs CRUD à l'exécution), pas la même préoccupation.

**Nullabilité réelle vs. "Optional" du schéma (piège du bouton "effacer")** : `make_pydantic_model` enveloppe en `Optional[type]` tout champ possédant un default Python (pour permettre son omission d'un payload de mise à jour partiel), y compris des colonnes SQL déclarées `nullable=False` avec `default=0` (ex: `Service.weekly_duration_split_minutes`). Le JSON Schema résultant (`anyOf: [type, null]`) ne dit donc **pas** si `null` est une valeur de domaine valide — seulement si le champ peut être omis. Pour cette information réelle, chaque propriété de colonne porte désormais un champ `nullable` distinct, copié directement depuis `column.nullable` (pas déduit du wrapping `Optional`). Le frontend (`App.vue::getFormFieldsConfig`) le propage sur chaque définition de champ et les widgets `SearchableSelect.vue`/le `<select>` natif de `GenericForm.vue` n'affichent leur option/bouton "effacer" (→ `null`) que si `field.nullable !== false` — un champ non-nullable n'expose que ses vraies options (ex: l'entrée "Aucune" à `0` injectée par `get_duration_options(include_zero=True)`), qui est sa véritable représentation d'"absence" au niveau métier.

Côté écriture, `CRUDMixin.clean_payload(payload_dict, allow_null=False)` ignore par défaut toute valeur `None` du payload (utile en création : laisser les defaults SQL s'appliquer). `make_update_endpoint` appelle `clean_payload(..., allow_null=True)` : les éditeurs génériques (édition en ligne de `GenericList.vue`, formulaire de `GenericForm.vue`) renvoient l'enregistrement complet, donc un champ que l'utilisateur vient d'effacer arrive à `None` dans ce payload précis — le filtrer silencieusement rendait le bouton "×" inopérant sans aucun retour visible. Avec `allow_null=True`, ce `None` atteint réellement `instance.update()` ; s'il cible une colonne `NOT NULL`, l'`IntegrityError` SQL remonte normalement en `400` — un vrai message d'erreur plutôt qu'un silence trompeur, filet de sécurité pour tout champ dont le frontend aurait, par erreur, quand même proposé l'effacement.

### C. Moteur RPC Générique (Appels de Méthodes)
N'importe quelle méthode métier (de classe ou d'instance) déclarée sur un modèle peut être invoquée directement par le frontend via :
- **Méthodes de classe** : `POST /api/generic/{resource_name}/call/{method_name}`
- **Méthodes d'instance** : `POST /api/generic/{resource_name}/{item_id}/call/{method_name}`

```mermaid
sequenceDiagram
    participant Client as Frontend (Vue 3)
    participant API as generic.py (FastAPI)
    participant Model as Modèle Python (ex: School)
    participant DB as Session SQLAlchemy

    Client->>API: POST /api/generic/schools/1/call/test_instance_method <br> Payload: {"args": [], "kwargs": {"prefix": "Bienvenue"}}
    API->>DB: Récupération de l'instance par ID (1)
    API->>API: Introspection de la signature (inspect.signature)
    Note over API: Détection & Injection de la session 'db' active
    API->>Model: exécution: school.test_instance_method(db=db, prefix="Bienvenue")
    Model-->>API: Retourne le résultat ("Bienvenue à Ecole Test")
    API->>API: Sérialisation récursive (sqla_to_dict)
    API-->>Client: Réponse JSON ("Bienvenue à Ecole Test")
```

- **Injection Automatique de Session** : Le moteur utilise `inspect.signature` pour détecter si la méthode attend l'argument nommé `db` (Session). Si c'est le cas, la session active du pool de connexions est injectée automatiquement.
- **Sérialisation Récursive** : Le résultat de l'exécution est sérialisé dynamiquement (objets SQLAlchemy ou `TransientModel` individuels ou en listes, types primitifs), éliminant le besoin de schémas de sortie codés en dur.

### D. Abstraction ORM et Validation Métier (`CRUDMixin` & `@constrains`)
Le routeur d'API générique délègue l'intégralité de sa logique de persistance à une classe utilitaire fondamentale : le `CRUDMixin`. Hérité par l'ensemble des modèles SQLAlchemy du projet, ce mixin joue le rôle d'un composant intelligent agissant comme pont entre le JSON brut et l'ORM.

**1. Traitement Intelligent des Payloads (Relations N-à-N)**
- Plutôt que d'assigner manuellement chaque champ, l'API invoque simplement `Model.create(db, payload)` ou `instance.update(db, payload)`.
- Le `CRUDMixin` inspecte dynamiquement la requête. S'il détecte un attribut se terminant par `_ids` (ex: `teacher_ids`), il comprend automatiquement qu'il s'agit d'une relation *Many-to-Many*. Il exécute de lui-même les requêtes pour récupérer les objets cibles et met à jour les liaisons (rattachement ou détachement) sans aucune ligne de code supplémentaire dans les contrôleurs.
  - **Ordre des Collections (Nouveau)** : Si la relation `Many-to-Many` porte la métadonnée `"ordered_by": "sequence_order"` dans son dictionnaire `info`, le `CRUDMixin` respecte scrupuleusement l'ordre des `ids` envoyés par le frontend. Il mettra à jour automatiquement la colonne `sequence_order` de la table d'association `secondary` pour persister cet ordre.

**2. Validation Métier Déclarative (`@constrains`)**
Pour garantir l'intégrité métier des données avant leur enregistrement en base, le `CRUDMixin` intègre nativement un moteur de validation déclaratif (inspiré d'Odoo) qui s'exécute juste avant la fin de l'opération :
- **Déclaration sur le modèle** : Les règles d'intégrité strictes (ex: "impossible de lier deux parties de classe d'une même partition") sont codées sous forme de méthodes directement dans la classe du modèle SQLAlchemy (ex: `ClassPartLink`), annotées avec le décorateur `@constrains("champ_a", "champ_b")`.
- **Exécution automatique** : Lors d'un `.create()` ou d'un `.update()`, le `CRUDMixin` filtre les méthodes annotées par `@constrains`. Si les champs modifiés par le payload font partie de ceux surveillés par le décorateur, la méthode est automatiquement invoquée.
- **Sécurité et Feedback UI** : Si la règle métier est violée, la méthode lève explicitement une `ValueError`. Cette exception remonte jusqu'au gestionnaire de transaction (`get_db`) qui exécute un `db.rollback()` pour annuler l'intégralité des modifications. L'erreur est finalement transmise au frontend sous forme de code `HTTP 400 Bad Request`, affichant le texte de l'erreur directement dans le composant `GenericForm.vue` de l'utilisateur.
- **Génération automatique de relations/données dérivées** : Les méthodes de contraintes ou événements de cycle de vie sont également utilisés pour propager automatiquement des modifications de structure. Par exemple, la création d'une `ClassPart` au sein d'une partition engendre automatiquement la création de liens `ClassPartLink` d'exclusion avec toutes les autres parties de classe des autres partitions de la même division.
- **Piège découvert : un `create()` surchargé qui ne passe jamais par `CRUDMixin.create()` ne déclenche JAMAIS `@constrains`** (`ResourcePreference.create()`, `backend/app/modules/timetable_base/models/preference.py`, voir `attribution_week_type_auto.md` Échange 9). Certains modèles ont une logique de création trop spécifique pour la boucle générique (ici : upsert, scission et fusion de plages A/B/W en une grille de préférences) — leur `create()` construit alors les instances `cls(...)` directement et fait `db.add()`/`db.flush()` sans jamais appeler `super().create()`. Comme le dispatch `@constrains` vit *dans* `CRUDMixin.create()`/`update()`, un tel `create()` personnalisé ne le traverse jamais : une règle purement déclarée en `@constrains` y reste silencieusement lettre morte, sans erreur ni avertissement à l'écriture de la méthode. Le correctif générique n'est pas d'éviter ce pattern (l'upsert/scission reste le plus clair pour ce cas), mais de **valider explicitement en tête d'un tel `create()` personnalisé**, en plus (pas à la place) du `@constrains` classique qui continue de couvrir `update()` — une méthode statique partagée entre les deux évite la duplication de la règle elle-même. Avant de faire confiance à un `@constrains` sur un modèle donné, vérifier que son `create()` (s'il est surchargé) appelle bien `super().create()` quelque part.

**3. Alternative native : `@validates` (SQLAlchemy), quand `@constrains` arrive trop tard**

`@constrains` est un mécanisme entièrement maison ; `sqlalchemy.orm.validates` est natif, et répond à un besoin différent : comparer fiablement l'ANCIENNE et la NOUVELLE valeur d'un attribut précis au moment exact où il change, plutôt que de valider l'état final une fois tous les champs déjà posés.

```python
from sqlalchemy.orm import validates

@validates('classroom_id')
def _validate_classroom_id_immutable(self, key, value):
    if sa_inspect(self).transient:
        return value  # première affectation, à la création : toujours autorisée
    if self.classroom_id == value:
        return value  # valeur resoumise identique : rien à rejeter
    raise ValueError("...")
```

- **Timing radicalement différent** : `@constrains` s'exécute TARD — `CRUDMixin.create()`/`update()` applique d'abord TOUS les `setattr()` des `vals` soumis, puis boucle sur `dir(instance)` (ordre alphabétique) pour invoquer chaque méthode `@constrains` concernée. `@validates`, lui, s'exécute de façon SYNCHRONE, à l'instant précis du `setattr` — avant même que le reste de la boucle de `create()`/`update()` ne continue.
- **Piège concret qui a motivé ce choix** (`CourseClassroomRequirement._validate_classroom_id_immutable`, plan salles) : `_cascade_decrement_parent_group_line` (`@constrains`, nom commençant par 'c') s'exécutait AVANT le contrôle d'immuabilité (nom commençant par 'v') dans l'ordre alphabétique de la boucle — et cette première méthode fait sa propre requête, ce qui déclenche un autoflush SQLAlchemy qui écrit la nouvelle valeur en base avant même que le contrôle d'immuabilité ne tourne. Conséquence vérifiée empiriquement : `get_history(passive=PASSIVE_OFF)` retombait à `has_changes()=False` juste après cet autoflush intermédiaire, rendant impossible de distinguer "valeur inchangée" de "valeur changée puis déjà flushée" — un changement réel aurait été laissé passer. En passant à `@validates`, `self.classroom_id` vaut encore l'ANCIENNE valeur au moment de la comparaison avec `value` (la nouvelle), quel que soit l'ordre des autres méthodes ou un flush intermédiaire ailleurs.
- **Signature et portée différentes** : `@validates` reçoit `(self, key, value)` — pas de `db` en paramètre direct (accessible via `object_session(self)` si vraiment nécessaire, mais rarement utile pour ce genre de contrôle). Il se déclenche sur **n'importe quel** `setattr` Python de l'attribut concerné, y compris une écriture directe qui bypass `Course.update()`/`CRUDMixin` entièrement (ex: un write-back solveur qui fait `db_course.timeslot_id = ...` en direct, voir section 15.G) — contrairement à `@constrains`, qui ne se déclenche QUE via la boucle interne de `CRUDMixin.create()`/`update()`.
- **Pas un remplaçant général de `@constrains`** : `@constrains` reste le choix par défaut de ce projet pour toute logique métier multi-étapes (requêtes, cascades, création/modification d'autres enregistrements) — un `@validates` n'a que `(key, value)`, mal adapté à ce genre de logique. `@validates` n'est le bon outil que pour ce cas précis et étroit : détecter fiablement un changement réel de valeur, immunisé contre l'ordre d'exécution d'autres méthodes ou un autoflush intermédiaire.

### E. Formulaires Réactifs et Pattern `@onchange` (Draft in-memory)
Pour offrir une expérience utilisateur ultra-réactive sans pour autant dupliquer la logique métier entre le frontend et le backend, Skolastix implémente un pattern inspiré de l'ORM Odoo : l'évaluation en mémoire des brouillons (Drafts) via le décorateur `@onchange`.

**1. Logique Backend Centralisée**
Les règles de synchronisation des champs (ex: décocher automatiquement "même journée" si l'utilisateur coche "demi-journées d'écart") sont écrites directement sur le modèle SQLAlchemy sous forme de méthodes de classe annotées avec `@onchange('champ_declencheur')`.
- Lorsqu'une modification intervient côté frontend, l'API générique (endpoint `POST /api/generic/{resource}/onchange`) est appelée avec les valeurs brutes du formulaire (le Draft) et le nom du champ modifié.
- Le `CRUDMixin` instancie alors un objet en mémoire (sans aucune transaction en base de données), peuple ses attributs, exécute dynamiquement les méthodes `@onchange` rattachées au champ déclencheur, puis calcule un "diff" des champs qui ont été altérés par la logique métier.
- Ce delta est renvoyé instantanément au frontend.

### F. Mécanisme des Actions Personnalisées (`__actions__`)
Skolastix permet d'enrichir les interfaces génériques (`GenericForm.vue`, `GenericList.vue`) en injectant des boutons d'actions contextuels directement pilotés par le modèle backend.

**Déclaration sur le modèle**
L'attribut de classe `__actions__` définit la liste des actions disponibles pour la ressource. L'API générique lit cet attribut et l'envoie au frontend en même temps que le schéma.
```python
    __actions__ = [
        {
            "id": "compose_course",
            "label": "Décomposer le cours",
            "type": "wizard",
            "component": "CourseCompositionWizard",
            "icon": "fa-sitemap",
            "condition": "record.is_composed === true && record.status !== 'COMPLETELY_PLACED'"
        }
    ]
```

**Types d'actions supportées**
- **Type `api`** : Déclenche un appel RPC asynchrone vers une méthode backend d'instance via l'endpoint générique `POST /api/generic/.../call/{id}`. C'est idéal pour un bouton d'action simple ("Valider", "Générer", etc.).
- **Type `wizard`** : Ouvre une modale contenant soit un composant Vue.js bespoke (déclaré via `component`, échappatoire pour un besoin qui ne rentrerait pas dans le moule générique), soit — cas par défaut quand `component` est absent — `GenericWizard.vue`, piloté par une liste `steps` déclarée sur l'action elle-même. Voir section 15.M pour le détail du mécanisme `steps`.
- **Type `bulk_api`** : appelle une méthode de classe sur la sélection d'une liste ou d'un pivot, avec le paramètre `ids` (section 15.L, § 15.AK).
- **Type `bulk_wizard`** : ouvre, depuis le menu « Actions » d'une liste, l'assistant d'une **autre** ressource en lui transmettant la sélection — l'équivalent des `active_ids` d'Odoo. Voir § 15.AK.
- **Type `report`** : imprime la sélection ou l'enregistrement affiché (section 22.D).

**Affichage dynamique (Condition)**
La clé `condition` déclare quand l'action est proposée, sous forme **déclarative** (audit
d'architecture du 2026-12-29, SEP-2 ; voir le point 3 ci-dessous), évaluée sur la **sélection** —
l'enregistrement affiché pour une fiche, les lignes cochées pour une liste ou un tableau croisé
(`utils/fieldExpressions.ts::selectionConditionMet`) :
- un **domaine** : l'action est proposée si au moins un enregistrement sélectionné le vérifie
  (`[["status", "!=", "PLACED"]]` sur un cours, `[["is_pinned", "=", false]]` pour « Placer
  automatiquement la sélection ») ;
- un **objet** `{"domain": …, "min_records": 2, "max_records": …}` quand le nombre
  d'enregistrements compte (`{"min_records": 2}` pour « Aligner ») ;
- absente : toujours proposée.
C'est un filtre d'affichage : la méthode appelée refait ses contrôles.

**2. Synchronisation Frontend Debouncée**
Côté Vue 3 (`GenericForm.vue`), un `watcher` intelligent observe les modifications locales du formulaire (`localModel`). Pour éviter de surcharger le réseau lors d'une saisie rapide, l'appel à l'API `/onchange` est "debouncé" (ex: 250ms). Dès réception de la réponse, le frontend fusionne le diff, ce qui déclenche la mise à jour réactive de l'interface (cases qui se cochent/décochent, valeurs forcées) sans aucun enregistrement manuel de la part de l'utilisateur.

**3. Conditions d'interface déclaratives (`readOnlyExpr`, `requiredExpr`, `invisibleExpr`)**
Griser un champ, le rendre obligatoire ou le masquer selon les valeurs de la fiche ne demande pas
d'aller-retour avec le serveur : la condition est déclarée dans l'`info` du champ (modèle Python) ou
dans `ui.json`, et évaluée par le navigateur à chaque rendu.

**Une condition est un booléen ou un DOMAINE** (même langage que les filtres et les droits, § 15.AO),
évalué sur l'enregistrement par `utils/fieldExpressions.ts::evaluateCondition` — comme les attributs
`invisible`, `required` et `readonly` des vues d'Odoo :
- `"invisibleExpr": [["scope", "!=", "CUSTOM_HALF_DAYS"]]` ;
- `"readOnlyExpr": ["|", ["class_part_ids", "!=", false], ["division_targets", "!=", false]]` ;
- comparaison entre deux champs de la même fiche : la valeur `{"field": "model.<champ>"}`
  (`[["target_subject_a_id", "=", {"field": "model.target_subject_b_id"}]]`).

Ce que voit un domaine de condition (`conditionRecord`) — trois ajouts propres à l'interface, jamais
envoyés au serveur : `parent.<champ>` (un champ de la fiche qui contient une liste intégrée, le
`parent` d'Odoo) ; `<champ>.count` (nombre d'éléments d'une liste : `[["subject_ids.count", "=", 1]]`) ;
une ligne pas encore enregistrée (identifiant provisoire « new_… ») a `id` faux, et un texte vide vaut
une valeur vide — `[["id", "!=", false]]` se lit « déjà enregistré ».

**Pourquoi plus de JavaScript.** Ces conditions étaient des expressions JavaScript évaluées par
`new Function`, interdit par la politique de sécurité du contenu de production
(`script-src 'self' 'wasm-unsafe-eval'`, § 23.C, sans `'unsafe-eval'`, qu'on n'ajoute pas) : en
production, elles échouaient en silence (champ jamais masqué, action jamais proposée), alors que le
serveur de développement, qui ne pose aucune politique, les évaluait. Une expression JavaScript
(chaîne) n'est plus jamais évaluée : signalée une fois dans la console, elle vaut « faux » — ce
qu'elle valait déjà en production. Un module tiers la remplace par un domaine.
`backend/tests/test_ui_conditions.py` vérifie qu'aucun `ui.json`, aucune `info` de champ, aucune
action ni aucun assistant des modules chargés n'en déclare encore, et que chaque domaine est bien
formé. `backend/tests/test_spa_bundle_e2e.py` vérifie, sur le bundle construit et servi par
`core/spa.py` avec sa politique, dans Chromium, qu'une condition s'applique et suit la saisie (§ 23.C).

**Noms des clés.**
- **Dans les modèles Python (`info`)** : les clés suffixées `readOnlyExpr`, `requiredExpr`,
  `invisibleExpr` sont **obligatoires** : `readOnly` et `required` sont des mots-clés du schéma
  OpenAPI, typés booléens ; un domaine y casserait la génération du schéma.
- **Dans `ui.json`** : `readOnly`, `required` et `invisible` acceptent directement un booléen ou un
  domaine (`"readOnly": [["id", "!=", false]]`) ; les clés `*Expr` restent lues.

**Un seul langage, deux évaluateurs.** Le domaine d'une condition porte sur un enregistrement en
mémoire, pas encore enregistré : il ne peut pas être envoyé au serveur. L'évaluateur du navigateur
(`utils/domain.ts`) reste donc, pour cet usage (voir SEP-5 dans l'audit : les listes passeront, elles,
par le serveur). Un jeu de cas commun, `backend/tests/domain_parity_cases.json`, est rejoué contre
le compilateur SQL du serveur (`test_domain_parity.py`) et contre le navigateur
(`utils/domain.parity.test.ts`) : une divergence fait échouer l'un des deux. Il a conduit à aligner
le serveur sur la sémantique d'Odoo des valeurs vides (`access_control._scalar_clause`, § 15.AO).

**4. Composants Widgets Spécifiques (ex: `many2many`)**
L'interface `GenericForm.vue` prend en charge l'attribut optionnel `widget` (et `widgetParams`) dans `ui.json` ou dans les informations du modèle.
- **Widget `many2many`** (`Many2ManyOrderedList.vue` ; nommé `many2many_ordered_list` jusqu'au 2026-12-28) : Conçu spécifiquement pour les champs "Many-to-Many". Ce widget remplace le champ multi-sélection classique par une mini-vue liste. 
  - Il permet de visualiser plusieurs colonnes d'informations en interrogeant la propriété `rawData` injectée côté frontend.
  - Les colonnes FK (ex. `subject_id`, `teacher_ids`) affichent un libellé seulement si leur ressource est connue : déclarer `"resource": "subjects"` sur la colonne fait charger ses options par le widget lui-même. Sans cela, il ne trouve le libellé que si cette ressource est déjà dans le cache du formulaire actif, sinon il affiche l'identifiant brut.
  - **Liste en consultation dont l'édition se fait ailleurs** (`widgetParams.openScreen`, id d'une feuille de menu) : chaque ligne ouvre cet écran sur son enregistrement (son id en paramètre), et un lien « Ouvrir dans son écran » ouvre l'écran tel quel, sans liste d'ids (`services/screens.ts` : `screenById`, `screenUrl`, puis `getAppHost().navigate`, comme les tuiles du tableau de bord ; sans effet si l'écran n'est pas accessible). Ex. l'onglet « Contraintes » de la fiche Matière, qui liste `Subject.subject_constraint_ids` — champ **calculé** (`@exposed` avec `"resource"` et `"type": "multiselect"`, voir `Alternation.week_calendar_ids`) des contraintes 2 à 2 où la matière figure en A ou en B — et renvoie à l'écran « Contraintes 2 à 2 ».
  - Une colonne peut déclarer `emptyText`, affiché quand sa valeur est vide parce que le vide a un sens (ex. « Toutes » pour une contrainte sans classe désignée) ; un booléen s'affiche « Oui »/« Non » ; un champ à liste de choix (`options` dans le schéma publié du modèle cible, ex. le `type` d'une contrainte entre cours) affiche le libellé du choix, pas sa valeur technique.
  - En lecture seule (`"readOnly": true`), le widget n'affiche aucun contrôle (ni ajout, ni retrait ✕, ni flèches) : c'est une simple table de consultation. Pour lui donner toute la largeur sans étiquette à gauche, déclarer `"overrideLabel": null` (un libellé nul masque l'étiquette et le widget récupère sa colonne).
  - Il peut inclure une **poignée** pour ordonner les éléments de l'association : elle ne s'affiche que si une colonne déclare `"widget": "handle"` en nommant (`key`) la colonne de la table d'association qui porte l'ordre (et jamais en lecture seule) ; son `invisibleExpr` (domaine sur la fiche, `[["type", "!=", "ORDER"]]`) la masque quand l'ordre ne compte pas (cours d'une contrainte : seulement pour « Imposer un ordre »). Sans elle, réordonner ne changerait que l'affichage local et serait perdu à l'enregistrement — d'où leur absence par défaut. Les modifications d'ordre modifient l'ordre du tableau envoyé au backend.
  - Côté backend, grâce à la généricité du `CRUDMixin`, il suffit d'ajouter `"ordered_by": "sequence_order"` dans le dictionnaire `info` du modèle Python pour que ce nouvel ordre soit sauvegardé silencieusement dans la table d'association `secondary`. Les deux réglages vont ensemble : `ordered_by` (modèle) enregistre l'ordre, la colonne `handle` (vue) l'expose (ex. `CourseToCourseConstraint.courses`).

- **Mode association (`widgetParams.pickResource`) — retiré le 2026-12-28.** Il servait aux
  relations one2many vers un objet de liaison possédé (ex. `MefDivision`, qui porte
  `forecast_student_count`) et écrivait chaque ligne au serveur aussitôt (POST, DELETE, PATCH par
  cellule). Ces neuf tables de liaison (responsables, vœux de spécialité, MEF d'une classe…)
  s'affichent désormais par le widget `one2many`, défaut d'une relation possédée dans une fiche
  (§ 31.E) : l'objet de liaison est une ligne de la liste intégrée, l'élément choisi un many2one en
  cellule, et tout s'enregistre avec la fiche. Les doublons qu'écartait la liste de choix sont
  refusés par le serveur (`@constrains` d'unicité de chaque modèle de liaison, dont
  `MefDivision._check_unique_mef_division`). Voir archive/proposition_widgets_relationnels.md.

### G. Garde-fou de Réentrance sur Cascades ORM (drapeau ambiant sur `db`, pendant du contexte Odoo)

> Ces drapeaux ambiants sont recopiés sur la seconde session de `sudo(db)` à chaque entrée dans
> un bloc système (§ 18.M) : une garde de réentrance posée par l'appelant reste vue du code
> système (contrôles et cascades, qui tournent en mode système depuis le lot 0 du chantier
> import/export).
Certains `@constrains` (section D) déclenchent, en cascade, des écritures sur d'AUTRES enregistrements du même modèle (ex: propager une modification vers des enregistrements liés). Or ces écritures repassent elles-mêmes par `create()`/`update()`/`delete()`, donc redéclenchent potentiellement le même `@constrains` — boucle infinie, ou pire, un calcul dérivé exécuté sur un état intermédiaire (incomplet) d'une cascade encore en cours plutôt que sur son état final.

**1. Le mécanisme : un attribut dynamique posé sur l'objet `Session`**
Python autorise à poser n'importe quel attribut sur n'importe quel objet — `db._nom_du_drapeau = True` fonctionne sans déclaration préalable, purement en mémoire. Puisque `db` (la `Session` SQLAlchemy) est déjà systématiquement passée en paramètre à chaque `create()`/`update()`/`delete()`/méthode `@constrains` de ce code, l'accrocher directement dessus évite d'introduire un second paramètre de contexte partout :
```python
def _fonction_sensible_a_la_reentrance(db: Session, ...):
    if getattr(db, "_drapeau", False):
        return  # une cascade équivalente est déjà en cours plus haut dans la pile
    db._drapeau = True
    try:
        ...  # écritures qui peuvent redéclencher cette même fonction, en toute sécurité
    finally:
        db._drapeau = False
```
Le `try`/`finally` garantit que le drapeau retombe même si une exception interrompt la cascade.

**2. Portée : la durée de vie de `db`, jamais partagée entre utilisateurs**
`get_db()` (`backend/app/core/database.py`) crée une instance de `Session` **par requête HTTP** et la détruit à la fin (`finally: db.close()`). Le drapeau ne vit donc que le temps d'une requête, sur l'objet `db` de cette requête précise — deux utilisateurs (ou deux onglets) travaillant en parallèle ont chacun leur propre `db`, donc leur propre drapeau, sans aucune interférence possible. C'est l'équivalent fonctionnel du dictionnaire de contexte d'Odoo (`self.env.context`), lui-même scopé à l'`Environment`/transaction courante — la différence est le support : Odoo transporte un `context` explicite en paramètre de chaque appel ORM, alors qu'ici on réutilise `db`, déjà omniprésent, plutôt que d'ajouter un paramètre dédié partout.

**3. Variante : identifiant plutôt que booléen, pour de la réentrance imbriquée mais distincte**
Un simple booléen bloque *toute* réentrance, y compris légitime (ex: une cascade sur le service A qui doit normalement continuer à déclencher un traitement sur un service B différent). Quand il faut distinguer "je suis en train de traiter CET enregistrement précis" de "un traitement quelconque est en cours ailleurs", on stocke un identifiant plutôt qu'un booléen, avec sauvegarde/restauration de la valeur précédente (pile implicite via une variable locale) :
```python
if getattr(db, "_traitement_en_cours_pour_id", None) == self.id:
    return
precedent = getattr(db, "_traitement_en_cours_pour_id", None)
db._traitement_en_cours_pour_id = self.id
try:
    ...
finally:
    db._traitement_en_cours_pour_id = precedent
```
Ceci autorise un traitement imbriqué sur un AUTRE enregistrement (id différent) à s'exécuter normalement, tout en bloquant la boucle immédiate sur le même enregistrement.

**4. Piège associé : ne pas laisser un recalcul dérivé s'exécuter sur un état intermédiaire**
Quand une cascade fait plusieurs écritures successives (ex: supprimer puis recréer plusieurs lignes liées) et qu'une fonction dérivée dépend de l'ENSEMBLE de ces lignes, la garder « auto-déclenchée » à chaque écriture individuelle expose des états transitoires incomplets (ex: 0 ligne juste après la suppression, 1 ligne sur 2 après la première recréation). La garde de réentrance suffit à éviter la boucle infinie, mais pas ce problème-là : il faut en plus **suspendre totalement** le recalcul dérivé pendant toute la durée de la cascade, puis l'appeler explicitement **une seule fois**, une fois la cascade stabilisée — plutôt que de compter sur ses déclenchements automatiques.

**Implémentation de référence** : `_sync_aligned_repartitions` / `_recompute_service_weekly_durations` (`backend/app/modules/base_school/models/service.py`) combinent les trois techniques ci-dessus — garde par identifiant (`db._weekly_duration_sync_service_id`) pour la réentrance directe, garde booléenne (`db._syncing_alignment_repartitions`) pour suspendre un recalcul dérivé pendant toute une cascade multi-écritures, puis appel explicite unique de ce recalcul une fois la cascade terminée.

---

## 6. Bibliothèques Frontend Tierces Adoptées

Pour ne pas réinventer la roue, certains composants UI standard sont délégués à des bibliothèques spécialisées et légères, intégrées via `npm`.

### A. Sélecteur de couleurs par palette : composant maison (`ColorSwatchPicker.vue`)

| Attribut | Valeur |
|---|---|
| **Composant** | `frontend/src/components/ColorSwatchPicker.vue` (maison, sans bibliothèque) |
| **Usage** | Sélection d'une couleur dans une palette finie prédéfinie, ou saisie hexadécimale |
| **Utilisé dans** | `GenericListRow.vue` (cellule éditable en ligne), `GenericForm.vue` (champ de formulaire) |

Le sélecteur a d'abord adapté le paquet `vue3-swatches`, puis a été réécrit en composant maison
(palette, navigation au clavier, `aria-pressed`, fenêtre placée par Floating UI). Le paquet,
devenu inutile mais toujours déclaré dans `package.json` et dans le découpage `vendor` de
`vite.config.ts`, a été retiré le 2026-12-30 (audit d'architecture
[FRONT-6](audit_architecture.md#front-6), point 4) ; `knip` (§ 9.M) signale désormais toute
dépendance inutilisée.

```
frontend/src/components/
└── ColorSwatchPicker.vue   ← sélecteur maison (palette finie, saisie hexadécimale, v-model)
```

---

## 7. Principes de Développement Rattachés
- **Agnosticisme de la spécification** : Les besoins sont écrits sans mentionner cette stack.
- **Liaison avec les principes de développement** : Cette architecture respecte les principes de `AGENTS.md` (performance en mémoire, typage strict, tests).
- **Pas de réinvention de la roue** : Tout widget UI standard doit d'abord être recherché sous forme de package npm maintenu, avant d'envisager une implémentation maison.

---

## 8. Intégration des Contraintes Réglementaires (Enseignants & Divisions) dans les Moteurs

Nous avons modélisé et intégré l'ensemble des contraintes administratives et réglementaires des enseignants et des divisions (classes) dans les moteurs de résolution. Écrites d'abord pour **Timefold**, elles sont portées à l'identique, sous les mêmes noms, dans **SolverForge** (`klepsydrix_solver_core/src/course_placement/constraints.rs`) : voir §26.

### A. Aperçu de l'Architecture

Pour maintenir la compatibilité générique et maximiser les performances de calcul, ces règles sont modélisées comme des **Faits de Problème** (Problem Facts) statiques au sein du solveur, chargés dynamiquement à partir de la base de données.

```mermaid
graph TD
    DB[(Base de données : ResourceConstraint)] -->|gather_course_placement_data| DTO[DTOs neutres]
    DTO -->|Adaptateur SolverForge| SF[constraints.rs]
    DTO -->|Adaptateur Timefold| TF[constraints.py]
    SF -->|Pénalités de score| HS[HardMediumSoftScore]
    TF -->|Pénalités de score| HS
```

### B. Contraintes Intégrées

Chaque contrainte est analysée de manière dynamique et évaluée à l'aide d'opérations d'ensembles Python hautement optimisées (via `to_set()`) pour rester 100% conforme aux types Python natifs et contourner toutes les limitations de conversion de types JVM lors de l'exécution.

#### 1. Réglementations des Enseignants
* **Limites d'Heures Journalières (`max_hours_per_day`)** : Le nombre total de sessions planifiées par jour ne doit pas dépasser la limite personnalisée de l'enseignant.
* **Limites d'Heures Matin / Après-midi (`max_hours_per_am` / `max_hours_per_pm`)** : Restreindre le volume horaire du matin (heure < 12) ou de l'après-midi (heure >= 12) sur chaque journée.
* **Limitation à une Demi-Journée (`only_one_half_day_per_day`)** : Interdiction stricte de travailler à la fois le matin et l'après-midi le même jour.
* **Heures de Début Tardif / Fin Anticipée (`late_start_limit` / `early_end_limit`)** : Imposer des restrictions d'heures limites de début ou de fin de journée sur la semaine.
* **Jours de Présence & Libérés (`max_presence_days` / `min_free_days`)** : Garantir le respect des quotas contractuels de jours travaillés et de jours libres.
* **Amplitude quotidienne (`Teacher max presence hours per day`)** : `max_presence_hours_per_day`, indépendant de `max_presence_days_per_week` ; chaque minute au-delà de l'amplitude permise (fin du dernier cours − début du premier), cumulée sur les jours, coûte 1000 en hard.
* **Demi-journées libres (`Teacher min free half days per week`)** : `min_free_half_days_per_week`, comptées sur `2 × grid_day_count` demi-journées ; `grid_day_count` (jours distincts des créneaux actifs) est recopié sur chaque contrainte à la collecte (`course_placement_common.py`), au lieu des 5 jours supposés par `min_free_days`. Chaque demi-journée manquante coûte 10 × 1000 en hard.

Ces deux règles, et les trois règles « matières » du 2 ter, sont restées saisissables dans l'IHM
sans être lues par aucun moteur jusqu'en décembre 2026 ; `backend/tests/test_rules_enforced_by_both_engines.py`
le démontrait, puis vérifie depuis que les deux moteurs les appliquent avec des scores identiques.
Les règles en heures évaluent séparément la semaine A et la semaine B et retiennent la pire.
* **Demi-Journées Travaillées (`max_worked_am` / `max_worked_pm`)** : Limiter le nombre total de matinées ou d'après-midi travaillés par semaine.

#### 2. Réglementations des Divisions
* **Limites d'Heures Journalières (`max_hours_per_day`)** : Encadrement de la charge de cours quotidienne totale subie par une classe.
* **Volume Horaire Matin / Après-midi (`max_hours_per_am` / `max_hours_per_pm`)** : Équilibrage standardisé des heures sur les demi-journées.

#### 2 bis. Trous hebdomadaires (`max_gap_hours_per_week`, enseignants et divisions)

Champ de `ResourceConstraint`, longtemps présent en base sans être lu par aucun moteur ; pris en
compte depuis décembre 2026 (plan de migration, point 38). Un « trou » est le temps non couvert,
dans une journée, entre le premier et le dernier cours de la ressource (jamais les bords de
journée), sommé sur la semaine. Calculé séparément pour la semaine A et la semaine B, en retenant
la pire des deux, pour ne pas inventer un trou entre deux cours qui n'ont jamais lieu la même
semaine. Deux contraintes par ressource, toutes deux de niveau **medium** (objectif, pas règle
dure) :
* **Minimisation** (`Teacher/Division gap minimization`) : chaque minute de trou coûte 1 point,
  même sous le seuil toléré ;
* **Tolérance** (`Teacher/Division gap tolerance`) : la part qui dépasse `max_gap_hours_per_week`
  coûte 10 points par minute.

#### 2 ter. Règles entre matières à seuil (`SubjectToSubjectConstraint`)

Comme les autres règles « matières », chacune existe en paire **Mandatory** (hard, 1000) /
**Optional** (medium, 1), selon `is_optional` :
* **`Subject Min Free Half Days Between`** (`min_free_half_days_between`) : une paire de cours de
  A et B d'une même classe dont l'écart d'index de demi-journée (`_half_day_index`) est inférieur
  ou égal au minimum est pénalisée une fois ;
* **`Subject Max Hours Per Day`** / **`Subject Max Hours Per Half Day`** (`max_hours_per_day`,
  `max_hours_per_half_day` de la contrainte de matière) : par classe, les minutes des cours de A
  et B sont cumulées par jour ou demi-journée ; chaque minute au-delà du seuil est pénalisée. À la
  différence de `max_hours_per_day` des enseignants et des classes, qui compte des cours, ces
  règles comptent de vraies durées (côté Rust, champs `max_minutes_per_day/half_day`).

#### 3. Objectifs de confort hérités de la V1

Quatre objectifs posés dès la V1 (mai 2026), toujours actifs. Leurs noms sont identiques dans les
deux moteurs (`constraints.rs` de SolverForge, `constraints.py` de Timefold). « Consécutifs »
signifie : le même jour, le second commence exactement à la fin du premier. Le test est commun aux trois
règles (`back_to_back` / `_back_to_back`) et vaut pour deux cours de durées différentes, dans
n'importe quel ordre. Jusqu'au 2026-12-27, il comparait l'écart des débuts à la durée du premier
cours *de la paire* (ordre des identifiants), pas du premier de la journée : un cours de 1 h 30 suivi
d'un cours de 1 h n'était pas vu comme consécutif (fausse alerte « trou » sur la grille), et deux
cours séparés d'une demi-heure pouvaient l'être.

| Contrainte | Score | Intention |
|---|---|---|
| `Teacher time efficiency` | récompense, 1 medium par paire | regrouper sans pause les cours d'un même enseignant dans la journée, plutôt que de les éparpiller |
| `Division time efficiency` | récompense, 1 medium par paire | même chose pour une classe |
| `Student group subject variety` | pénalité, 1 medium par paire | éviter qu'une classe enchaîne deux cours consécutifs de la même matière |
| `Teacher room continuity` (+ variante `with fixed booking`) | pénalité, 1 soft par changement de salle, ×10 si l'assistant optimise pour les enseignants | limiter les changements de salle d'un enseignant entre deux cours qui se suivent |

La dernière appartient à l'**attribution des salles** (CLASSROOM_ASSIGNMENT), pas au placement des
cours : elle a remplacé `Teacher room stability` quand les salles ont été sorties du placement
(août 2026). L'ancienne version pénalisait toute paire de cours d'un enseignant en salles
différentes, même éloignées dans la semaine ; la nouvelle ne compte que les changements entre voisins
consécutifs. `Division room continuity` en est l'équivalent pour les classes. Comme ces contraintes
ne font pas partie du score du placement, elles n'apparaissent jamais dans les alertes de la grille
après un déplacement manuel.

---

### C. Modèle d'Implémentation Technique

*Implémentation Timefold, décrite telle qu'écrite à l'origine (`timefold_engine/constraints.py`).
Côté SolverForge, le même fait existe en Rust (`ResourceConstraintInput` traduit en
`ResourceConstraint`, `klepsydrix_solver_core/src/course_placement/domain.rs`) avec la même
logique d'évaluation.*

#### 1. Fait de Planification `PlanningResourceConstraint`
Nous avons introduit un fait de planification générique mappé directement sur le modèle ORM `ResourceConstraint`, évitant ainsi toute duplication de code :

```python
@dataclass
class PlanningResourceConstraint:
    id: int
    resource_type: str
    resource_id: typing.Optional[int]
    # Attributs réglementaires...
```

#### 2. Exposition des Faits via `PlanningTimetable`
La classe `@planning_solution` porte désormais la collection complète :
```python
resource_constraints: Annotated[List[PlanningResourceConstraint], ProblemFactCollectionProperty] = field(default_factory=list)
```

#### 3. Formulation de Contraintes Python Ultra-Optimisées
En utilisant `to_set()` sur le flux `UniConstraintStream` (avant de joindre les contraintes), nous obtenons des évaluations élégantes, extrêmement rapides et totalement sécurisées contre les conflits de types JPype :

```python
def teacher_late_start_limit(constraint_factory: ConstraintFactory) -> Constraint:
    return (
        constraint_factory.for_each(PlanningCourse)
        .filter(lambda course: course.timeslot is not None and course.teacher is not None)
        .group_by(
            lambda course: course.teacher,
            ConstraintCollectors.to_set(lambda course: course.timeslot)
        )
        .join(
            PlanningResourceConstraint,
            Joiners.equal(lambda teacher, timeslots_set: "Teacher", lambda rc: rc.resource_type),
            Joiners.equal(lambda teacher, timeslots_set: teacher.id, lambda rc: rc.resource_id)
        )
        .filter(lambda teacher, timeslots_set, rc: rc.late_start_time is not None and rc.late_start_days_per_week is not None)
        .filter(lambda teacher, timeslots_set, rc: len({ts.day_of_week for ts in timeslots_set if ts.hour < int(rc.late_start_time.split(':')[0])}) > (5 - rc.late_start_days_per_week))
        .penalize(
            HardSoftScore.of_hard(1000),
            lambda teacher, timeslots_set, rc: (len({ts.day_of_week for ts in timeslots_set if ts.hour < int(rc.late_start_time.split(':')[0])}) - (5 - rc.late_start_days_per_week)) * 10
        )
        .as_constraint("Teacher late start limit")
    )
```

---

## 9. Stratégie de Test et Prévention des Régressions (Moteurs & Core)

Les tests des moteurs vivent dans `backend/tests/test_solver.py` (environ 200 tests), complétés par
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
Timefold n'est installé qu'avec `./install.sh --with-timefold`. Sans lui, les tests qui en ont besoin sont marqués « skipped » par `backend/tests/conftest.py` au lieu d'échouer, et seulement si Timefold est réellement absent : là où il est installé, aucun échec n'est masqué. Les imports de Timefold dans les tests sont donc paresseux (dans les tests qui l'utilisent, jamais en tête de fichier).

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
`python -m backend.app.modules.timetable_solver.models.compare_solver_engines` résout plusieurs fois le même jeu de données (synthétique, ou la base de démonstration avec `--real-demo-data`) avec les deux moteurs, à budget égal, et affiche temps et scores (hard, medium, soft) côte à côte. Il exige Timefold. Résultats de référence : §26.F.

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

**Annulation d'une résolution encore en file** (`SolverState.stop_solving`) : `POST /api/timetable/
stop` essaie d'abord `request_cancel_queued(slug)` — si la base est encore dans `_queue_order`, son
attente est interrompue (la boucle `acquire(timeout=0.5)` sort dès que `is_cancel_requested` devient
vrai) SANS jamais avoir lu la base ni bloqué son écriture ; sinon (déjà en cours), retombe sur
`active_solver.terminate_early()` (comportement inchangé). Vérifié en conditions réelles : annuler une
base encore `QUEUED` la ramène directement à `NOT_SOLVING`, sans qu'aucune ligne `Solving started`
n'apparaisse jamais pour elle dans les logs Timefold.

**IHM** (`App.vue::checkStatus`, `TimetableGrid.vue`) : `/api/timetable/status` expose désormais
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

**La heatmap (`GET /courses/{id}/heatmap`, `calculate_course_heatmap`) NE PASSE JAMAIS par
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
pour une identité déjà connue de la base, y compris un simple `GET /api/timetable/status` pollé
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

Chantier du 2026-12-18 (suivi : [archive/plan_resolutions_hors_processus.md](archive/plan_resolutions_hors_processus.md)).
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
processus, à compter en mémoire). Reste par processus, limite documentée : le limiteur de débit de la
connexion (§24), N fois plus permissif avec N workers — fail2ban reste la protection recommandée.

**Tests** : `timetable_solver/tests/test_executor.py` (écritures conditionnelles, file, capacité,
arrêt, reprise, nombre d'écritures, unicité, processus de calcul : plantage isolé, `kill -9`,
arrêt par le tube, remplacement), `test_executor_channel.py` (exécuteur dans un autre processus,
deux « workers » qui partagent sa file, client sans clé, messages non JSON, exécuteur absent puis
démarré, exécuteur tué puis remplacé, case D). Calcul factice `TEST_SCRIPTED`
(`tests/executor_test_kinds.py`), reconnu seulement quand la suite l'active
(`SKOLASTIX_TEST_JOB_KINDS`).

### K. Calcul dans le navigateur : le même verrou, avec un bail (2026-12-29)

Audit d'architecture du 2026-12-29, [SEP-1](audit_architecture.md#sep-1) (première partie : verrou,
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
**Arrêt** : `POST /api/timetable/stop` accepte l'auteur et, en recours, les membres du groupe « Admin »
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

Audit d'architecture du 2026-12-29, [TRANS-1](audit_architecture.md#trans-1). Les lenteurs relevées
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
page du front (500) ; `GET /api/timetable/score` ; `GET /api/solver/COURSE_PLACEMENT/problem`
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

### M. Analyseurs statiques : un cliquet, seules les nouvelles erreurs bloquent (2026-12-29)

Audit d'architecture du 2026-12-29, [TRANS-2](audit_architecture.md#trans-2) point 1. Quatre
analyseurs, introduits « en commençant doux » sur un code qui avait déjà des erreurs :

| Analyseur | Portée | Configuration | Au départ |
|---|---|---|---|
| `ruff` | tout le Python du dépôt | `pyproject.toml` (racine) : `F` (vraies erreurs : noms indéfinis, imports et variables inutilisés, redéfinitions), `I` (ordre des imports), `BLE001` (`except Exception:` trop large) | 1 150 (dont 651 `I001`, 241 `F401`, 138 `F821`, 70 `BLE001`) |
| `mypy` | `backend/app/core` seulement, progressif (`follow_imports = silent`, `ignore_missing_imports`, fonctions sans annotation non vérifiées) | `pyproject.toml` | 204, dans 33 fichiers |
| ESLint | frontend | `frontend/eslint.config.js` : recommandées de JavaScript, de typescript-eslint, et le jeu `essential` d'eslint-plugin-vue ; `no-explicit-any` en avertissement | 1 451, dont 1 385 `any` explicites |
| `knip` | dépendances du frontend (inutilisées, absentes de `package.json`, binaires, imports introuvables) | détection automatique (Vite, Vitest, Playwright, ESLint) | 0 (`vue3-swatches`, seule erreur de départ, retiré le 2026-12-30 : [FRONT-6](audit_architecture.md#front-6), point 4) |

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

**Corrigé en passant**, sans risque : cinq boucles `for _ in …` qui masquaient la fonction de
traduction `_` (ruff `F402` : un `_("…")` ajouté plus tard dans ces fonctions aurait levé
`UnboundLocalError`) ; deux f-strings sans paramètre ; un caractère NUL littéral dans
`GenericList.vue` (`NULL_GROUP_BUCKET_KEY`, écrit désormais `'\u0000__null__'`, même valeur : c'est
lui qui faisait passer le fichier pour binaire à `grep`) ; une propriété `isDetailedView` de
`TimetableGrid.vue` morte, en conflit avec celle du store (`vue/no-dupe-keys`).

### N. SQLite, index des clés étrangères, collecte du solveur en lot, surcoût fixe des requêtes (2026-12-30)

Audit d'architecture du 2026-12-29, vague 1 : [BACK-3](audit_architecture.md#back-3),
[BACK-7](audit_architecture.md#back-7), [BACK-1](audit_architecture.md#back-1) point 2 et
[BACK-8](audit_architecture.md#back-8) point 3. Mesures sur une copie de la base de démonstration,
administrateur connecté par la vraie chaîne d'authentification (cookie signé), à chaud :

| Opération | Avant | Après |
|---|---|---|
| Lecture simple (`GET timeslots/1`) | 23 requêtes, dont 7 doublons exacts | **12**, aucune en double |
| Ouverture de la grille (8 listes) | 10 223 requêtes, 19,95 s | 10 124 requêtes, **3,0 s** |
| Liste `courses` (2 pages) | 6 244 requêtes, 14,9 s | 6 216 requêtes, **2,2 s** |
| Score (`GET /api/timetable/score`) | 10 115 requêtes, 2,70 s | **99 requêtes, 0,80 s** |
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

---

## 10. Gestion du Temps et Granularité de la Grille

Le système opère une distinction fondamentale entre le stockage des créneaux temporels (Timeslots) et leur utilisation par le solveur afin de conjuguer flexibilité et performance.

### A. Stockage BDD : Génération à la Demande, Pilotée par `GridDaySettings` (revu, voir §D)
Une base neuve démarre **sans aucun `Timeslot`** — contrairement à la version antérieure de cette section (grille pré-générée d'office au pas le plus fin, 15 minutes), les `Timeslot` sont désormais générés par le wizard « Grille horaire » (`WizardGridSettings`, voir spec.md §0bis), à partir des heures d'ouverture par jour (`GridDaySettings`) et du pas horaire courant (`STANDARD_TIMESLOT_DURATION`) — jamais une combinatoire fixe indépendante de la configuration réelle de l'établissement.
**Conséquence assumée de ce changement** : la grille est désormais **unique pour toute la base** (une seule amplitude par jour, partagée par tous les `School` qui y coexistent) — la capacité historique à donner des sonneries décalées par établissement au sein d'une même Cité Scolaire (ex: 8h00 pour le lycée, 8h15 pour le collège) n'existe plus dans cette itération. Décision produit explicite (une grille par établissement serait un chantier séparé, non demandé à ce stade), pas un oubli.
Voir §D ci-dessous pour le mécanisme de réconciliation qui remplace l'ancienne stratégie « pré-générer au pas le plus fin, filtrer à l'exécution ».

### B. Solveur : Filtrage par le Pas de la Grille (STANDARD_TIMESLOT_DURATION)
Avant de lancer le calcul d'optimisation, le solveur filtre les créneaux récupérés depuis la base pour ne conserver que ceux qui respectent la configuration de l'établissement (`STANDARD_TIMESLOT_DURATION`, ex: 30 minutes).
**Objectif : Contrôle de l'explosion combinatoire.**
Le solveur réduit drastiquement le champ des possibles en n'autorisant les cours à démarrer qu'à des heures rondes (8h00, 8h30, 9h00...). S'il devait évaluer chaque point de départ possible toutes les 15 minutes, le temps de calcul augmenterait de manière exponentielle.

### C. Couplage Strict entre le Pas de la Grille et la Durée
Contrairement à une approche libre, Skolastix impose un couplage fort entre le pas de la grille de l'établissement et la durée réelle des cours pour garantir la stabilité algorithmique, notamment lors des décompositions complexes (barrettes, chevauchements).
- **Pas de la grille (`STANDARD_TIMESLOT_DURATION`)** : Détermine la taille des blocs de construction de l'emploi du temps (ex: 5, 10, 15, 30 ou 60 minutes).
- **Durée réelle du cours (`c.duration_minutes`)** : Doit obligatoirement être un **multiple exact** du pas de la grille. Par exemple, avec un pas de 60 minutes, un cours peut durer 60, 120, ou 180 minutes, mais pas 90. Cette règle assure que chaque cours occupe un nombre entier de "créneaux de base", permettant au solveur d'utiliser des matrices d'occupation binaires et garantissant l'intégrité des découpages (offsets entiers) lors des compositions mathématiques (ex: Modes 3 et 4).

### D. Réconciliation Différentielle des `Timeslot` (`GridDaySettings` → grille, wizard « Grille horaire »)
Quand l'amplitude d'un jour (`GridDaySettings.hour_day_start/end_minutes_after_midnight`) ou le pas horaire (`STANDARD_TIMESLOT_DURATION`) changent, la tentation naïve est de tout supprimer et tout régénérer pour ce jour — ce qui dépositionnerait 100% des cours du jour même pour un changement qui n'en affecte réellement aucun (ex: élargir l'amplitude, ou réduire le pas vers un sous-multiple du précédent, ex: 60→30). `Timeslot.update_timeslot_on_weekgrid_change(db, day_of_week)` procède par **différence** entre l'ancien et le nouvel ensemble de minutes valides pour ce jour :
- minute présente dans les deux ensembles → la ligne `Timeslot` garde son `id` (aucune écriture) → tout `Course.timeslot_id` qui la référence reste posé tel quel.
- minute nouvelle → simple insertion (`Timeslot.create`, revalidée par `_validate_hour_overflow` comme n'importe quelle création).
- minute disparue → les `Course` dont `timeslot_id` pointe dessus sont dépositionnés (`c.update(db, {"timeslot_id": None})`) puis la ligne est supprimée.

**Pourquoi dépositionner le PARENT suffit pour un cours composé** : seul un cours "parent" (ou simple) porte un `timeslot_id` réel — un enfant se positionne toujours par décalage (`parent_timeslot_offset`) depuis le timeslot de son parent (voir `Course._sync_vals_from_parent`), jamais par son propre `timeslot_id` (toujours `None`). Dépositionner le parent invalide donc toute la composition sans avoir à parcourir les enfants.

**Contexte ambiant pour les champs calculés dérivés de la grille** (`Timeslot._grid_context`, §15.V) : `intraday_sequence_number`/`public_display_start/end_minutes_after_midnight` ont besoin du pas horaire, de la plus petite heure d'ouverture tous jours confondus, et de `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` — mémorisés une fois sur `db._grid_context_cache` (même piège que `Timeslot.active`, §10.B) plutôt que requêtés à chaque ligne d'un listing. Toute écriture qui modifie une de ces trois sources (`GridDaySettings.update()`, `SystemSetting.update()`/`create()` sur `STANDARD_TIMESLOT_DURATION`/`PUBLIC_DISPLAY_HOURS_BY_SEQUENCE`) appelle `Timeslot.invalidate_grid_context(db)` pour ne jamais laisser une lecture ultérieure dans la MÊME requête (ex: la réponse du wizard, qui modifie puis sérialise) voir un état obsolète.

**`bypass_grid_checks` (`SystemSetting.update()`/`create()`)** : le wizard applique pas horaire → jours → récréations dans une seule transaction ; les validations croisées de `SystemSetting` (ex: la récréation doit rester dans la grille) traverseraient sinon des états intermédiaires transitoirement incohérents. Le wizard désactive ces vérifications pendant la transition (`bypass_grid_checks=True`) puis les rejoue explicitement une fois l'état stabilisé — la transaction entière (`get_db`) rollback automatiquement si cette revalidation finale échoue, donc rien n'est jamais persisté à moitié.

**Rotation de l'ordre des jours (`FIRST_DAY_OF_THE_WEEK`)** : `backend/app/modules/timetable_base/models/time_utils.py` (`day_of_week_sort_key`) et son mirroir `frontend/src/utils/date.ts` (`dayOfWeekSortKey`) sont l'UNIQUE point de tri par jour — `useTimeslotGrid.ts::days` (donc `BaseGrid.vue`/`PreferenceGrid.vue`) et `course_list.py` (rapport imprimé) l'utilisent tous les deux, sans dupliquer la logique de rotation. Convention `day_of_week` partagée par `Timeslot`, `GridDaySettings` : 1=lundi ... 7=dimanche.

**`Timeslot.get_noon_boundary_minutes(db)` dérivée de la grille, pas figée à midi** : consommée par la collecte des données de résolution (`course_placement_common.py`, un seul appel par résolution — valeur globale à toute la grille, pas par jour — plutôt qu'un appel par créneau dans la compréhension qui construit `PlanningTimeslot`) pour classer un créneau matin/après-midi (`max_pedagogic_weight_per_morning/afternoon`, contraintes `HALF_DAY`). Calculée comme le point milieu **absolu** de l'amplitude globale (`min(hour_day_start) + (max(hour_day_end) - min(hour_day_start)) / 2`, tous jours confondus) — PAS la simple demi-durée `(max_end - min_start) / 2` seule, qui comparée telle quelle à un `minutes_from_midnight` absolu classerait tout l'après-midi comme antérieur à la césure (ex: grille 8h-18h → demi-durée seule = 5h du matin, alors que le point milieu réel est 13h). Repli sur 12h00 tant qu'aucune `GridDaySettings` n'est configurée — préserve le comportement historique dans les tests qui ne seedent pas la grille.

**Récréations en surimpression (`BaseGrid.vue`)** : une ligne grise fine, `position: absolute` à l'intérieur de `.timetable-grid` (qui reçoit `position: relative` pour cela), calculée en pixels depuis `--grid-cell-height` (hauteur d'une ligne d'heure, déjà mesurée par `ResizeObserver` pour `Sidebar.vue`) plutôt qu'insérée dans le flux de la grille CSS — évite de perturber la correspondance minutes → pixels dont dépend la hauteur des cours. Les HORAIRES des récréations (`HOUR_MORNING/AFTERNOON_BREAK_START_MINUTES_AFTER_MIDNIGHT`) sont une donnée métier (`SystemSetting`), mais leur AFFICHAGE est une simple préférence du composant : prop `displayBreaks` (défaut `true`), pas un réglage système — distinction volontaire entre « la donnée existe » et « ce composant précis choisit de la dessiner ».

**Édition inline dans un `list_preview` (`ListPreviewField.vue`)** : jusqu'ici toujours en lecture seule ou à sélection multiple (voir §22, `wizard_teacher_assignment.py`). Relayer `@update-item` (`GenericList.vue`) vers `modelValue` — en remplaçant la ligne par son `id` — permet à un wizard de proposer une `GenericList` réellement éditable sur des lignes **transitoires** (jamais persistées avant l'étape de confirmation finale du wizard, voir `wizard_grid_settings.py`), sans aucun changement dans `GenericList.vue`/`GenericForm.vue`/`GenericWizard.vue`. Piège corrigé au passage : `GenericList.vue` lit `widget`/`readOnlyExpr`/`options` sur la prop `fields` (pas `columns`, qui ne porte que label/largeur) — un `list_preview` n'ayant pas de schéma OpenAPI dont dériver `fields` séparément, `ListPreviewField.vue` réutilise désormais le même tableau `widgetParams.columns` pour les deux props.

**Deux nouveaux widgets de champ génériques** (registre `widgets/registry.ts`, contexts `['list', 'form']`) : `timeslot_picker` (liste déroulante calée sur `STANDARD_TIMESLOT_DURATION` courant, `widgetParams.includeEmpty` pour une option "Aucune") et `clock_time` (`<input type="time">` natif). `clock_time` est délibérément **générique, sans aucune connaissance de créneau/grille/pas horaire** : `widgetParams.{minField, maxField}` désignent le nom de deux champs frères de la même ligne (`parentRecord`) qui portent déjà les bornes min/max **calculées par l'appelant** — le widget se contente de les lire et d'écrêter la saisie, réutilisable pour n'importe quel champ heure borné par deux valeurs d'une ligne, sans rapport avec une grille horaire.

Pour `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` (`wizard_grid_settings.py::_render_display_rows`), c'est `_display_bounds(ancre, pas)` — côté SERVEUR — qui calcule ces bornes : l'intervalle entier le plus large strictement contenu dans `]ancre - pas/2, ancre + pas/2[` (formule valable même si le pas horaire est impair, demi-pas fractionnaire). Chaque ligne porte 4 champs jamais montrés en colonne (`start_display_min/max_minutes_after_midnight`, `end_display_min/max_minutes_after_midnight`) — la colonne "Début public" lit les deux premiers, "Fin publique" les deux derniers. Ancrées sur des heures réelles distantes exactement du pas horaire (début réel, puis fin réelle = début réel + pas), ces deux fenêtres sont disjointes et ne se touchent qu'au point milieu : la fin publique reste donc structurellement toujours postérieure au début public, sans validation croisée à écrire ni à dupliquer côté serveur (vérifié numériquement pour les 8 valeurs de pas horaire valides, `TestDisplayBounds`).

**`null` explicite = « ne pas afficher », pas un trou à combler** (`Timeslot.public_display_start/end_minutes_after_midnight`, `wizard_grid_settings.py::_render_display_rows`) : le repli sur l'heure réelle se déclenche UNIQUEMENT si la séquence n'a AUCUNE entrée dans `PUBLIC_DISPLAY_HOURS_BY_SEQUENCE` (`if entry:`, pas `if entry and entry[i] is not None:`) — grille élargie depuis la dernière saisie de ce réglage. Si l'entrée existe mais qu'une de ses deux valeurs est `null` (ex: `[début, null]` ou `[null, fin]`), c'est une valeur **voulue** : la propriété renvoie `None` telle quelle (type `Optional[int]`), jamais un repli sur l'heure réelle — le consommateur (écran, impression) doit alors ne rien afficher pour cette moitié du couple. `init_db.py` seed délibérément ce motif (séquences impaires : `[début réel, null]` ; séquences paires : `[null, fin réelle]`) pour exercer ce cas dès l'installation. `_render_display_rows` (aperçu de l'étape 4 du wizard) applique exactement la même règle, pour que l'aperçu montre fidèlement ce que la grille affichera une fois appliquée.

---

## 11. Gestion des Transactions et Cycle de Vie (Unit of Work)

Skolastix utilise un modèle de transaction lié au cycle de vie de la requête HTTP (**Session per Request** ou **Unit of Work**). Ce mécanisme garantit l'atomicité des opérations : soit l'intégralité des modifications de la base de données effectuées durant une requête HTTP est sauvegardée, soit rien n'est conservé en cas d'erreur.

### A. Le mécanisme d'injection de dépendance (`yield db`)

Dans FastAPI, ce comportement est orchestré par le générateur `get_db()` utilisé comme dépendance (`Depends(get_db)`) dans les routes.

```python
def get_db():
    db = SessionLocal()
    try:
        yield db         # <--- PAUSE ICI pendant l'exécution de la route
        db.commit()      # <--- Exécuté si la route réussit
    except Exception:
        db.rollback()    # <--- Exécuté si la route lève une exception
        raise
    finally:
        db.close()       # <--- Toujours exécuté pour libérer la connexion
```

### B. Cycle de vie détaillé

1. **Avant la route (l'aller)** :
   Lorsqu'une requête arrive, FastAPI exécute `get_db()`. La fonction ouvre une session base de données, entre dans le bloc `try`, et atteint `yield db`.
   À cet instant, la fonction se met en **pause**. L'objet `db` généré est passé en tant que paramètre à la route HTTP (le *endpoint*).

2. **Pendant l'exécution de la route** :
   Le backend exécute sa logique métier. Il utilise `db.add()`, `db.delete()`, ou la méthode ORM `db.flush()` pour envoyer les requêtes SQL préparatoires à la base (ce qui permet d'obtenir les IDs auto-générés ou lever des erreurs d'intégrité précoces). **Aucun `db.commit()` n'est appelé manuellement dans la route.**

3. **Après la route (le retour)** :
   Une fois la route terminée (retour réussi ou levée d'une exception), FastAPI reprend l'exécution de `get_db()` exactement là où il s'était arrêté (juste après le `yield`).
   - **En cas de succès** : Le code continue, exécute le `db.commit()` final pour valider atomiquement toutes les opérations, puis ferme la session dans le bloc `finally`.
   - **En cas d'erreur (Exception)** : FastAPI "injecte" l'erreur déclenchée par la route à l'endroit du `yield`. Cela déclenche immédiatement le bloc `except Exception:`, qui exécute un `db.rollback()` pour annuler l'ensemble des modifications non confirmées, assurant ainsi qu'aucun état partiel n'est enregistré.

### C. Schéma d'exécution

```text
Requête HTTP reçue
       │
       ▼
[1] Exécution de get_db()
    db = SessionLocal()
    yield db ──────────────┐ (pause)
                           │
                           ▼
               [2] Exécution de la route (ex: update_course)
                   course.update(db, vals)
                   return {"status": "success"}
                           │
    ┌──────────────────────┘
    │
    ▼ (reprise)
[3] Si succès : db.commit()
    Si erreur : db.rollback()
    Toujours  : db.close()
       │
       ▼
Réponse HTTP envoyée au client
```

Cette architecture centralisée rend le code des endpoints purement métier, très lisible, et garantit une résilience totale aux pannes inattendues.

---

## 12. Stratégie d'Affectation des Salles et Cours Composés

*Écrit pour Timefold (`@PlanningVariable`, `@PlanningPin`, `PlanningCourse`…). Les règles valent
pour les deux moteurs : SolverForge les reproduit avec ses propres mécanismes (verrouillage par
`#[planning_pin]`, `week_type` comme variable de décision avec sa plage `week_type_range`,
cours des autres établissements épinglés d'office). Voir §26.*

L'intégration du solveur Timefold au sein de Skolastix soulève des défis spécifiques concernant l'affectation des salles (qui est une variable de planification au même titre que les créneaux horaires) et la gestion des cours complexes (Pôle Sciences, Co-enseignement).

### A. Phase de Construction (CH) vs Optimisation (LS)
Timefold procède systématiquement en deux phases :
1. **Construction Heuristic (CH)** : Le solveur construit le premier brouillon de l'emploi du temps en évaluant de manière exhaustive (produit cartésien) chaque créneau horaire et chaque salle pour chaque cours, sans jamais revenir en arrière. En raison de la complexité des contraintes Python (surcoût JPype), cette phase demande un temps incombressable (ex: 20 à 30 secondes).
2. **Local Search (LS)** : Le solveur permute des cours existants pour améliorer le score global.
*Corollaire* : Une limite de temps trop stricte (`timetable_solver.time_limit_seconds=5`) forcera le solveur à s'arrêter en plein milieu de la phase CH, générant un emploi du temps partiellement vide. La limite doit être dimensionnée pour permettre aux deux phases de s'exécuter (ex: 60 secondes).

### B. Mémorisation et Immobilisation des Salles Pré-assignées
Dans Timefold, la variable `classroom` est une `@PlanningVariable`. Par défaut, le solveur a la liberté totale d'écraser une salle saisie manuellement s'il trouve une meilleure optimisation globale.
Pour gérer et protéger le placement manuel des salles tout en laissant de la flexibilité au solveur, deux mécanismes distincts coexistent :

1. **Le Cours est Épinglé (`is_pinned = True` via l'icône de Punaise dans l'IHM)** :
   - L'entité `PlanningCourse` complète est annotée avec `@PlanningPin`.
   - **Comportement** : Le solveur a l'interdiction absolue de modifier cette entité. **Le créneau horaire (`timeslot`) et la salle (`classroom`) sont 100 % gelés** et ne bougeront jamais lors du solving.

2. **Le Cours n'est pas Épinglé, mais possède une Salle Initiale** :
   - Le créneau et la salle servent de point de départ pour la recherche du solveur.
   - **Comportement** : Le solveur a techniquement le droit de modifier la salle pour optimiser le planning. Cependant, nous utilisons une règle d'immobilité :
     - **Mémorisation** : Lors de l'instanciation de `PlanningCourse`, on enregistre la salle initiale dans `original_classroom_id`.
     - **Règle Forte (`classroom_immobility`)** : Une contrainte stricte (Hard Score -100) pénalise toute altération de cette salle. Ainsi, le solveur n'écrasera une salle manuelle que dans une situation extrêmement critique (par exemple pour résoudre une contrainte plus grave), garantissant une très haute stabilité du placement manuel des salles.

### C. Le Modèle des Cours Composés (Optimisation Architecturale)
L'outil a été conçu autour d'une optimisation critique : **seul le cours parent est envoyé au solveur**.
- *Pourquoi ?* Si l'on envoyait les cours enfants au solveur, il faudrait créer de lourdes contraintes forçant leur synchronisation temporelle stricte, ce qui ferait exploser l'espace de recherche (la combinatoire).
- *La limite du modèle* : Un cours parent n'est représenté que par une seule entité `PlanningCourse`, et n'a donc physiquement la place que pour contenir **une seule salle** (`classroom`).
- *La protection BDD* : Les cours composés (ex: Pôle Sciences) ont besoin de plusieurs salles (héritées des enfants). Si le solveur tente de sauvegarder son unique salle, il corrompra la base de données en écrasant la liste des salles du parent. Pour contrer cela, le mécanisme de sauvegarde dans `solver.py` **ignore délibérément l'affectation de salle renvoyée par le solveur si le cours est composé (`if not db_course.is_composed`)**. 
Cette architecture est un choix assumé : elle retire la complexité d'affectation spatiale au solveur pour les cours très complexes (qui sont de toute façon paramétrés manuellement via l'IHM) afin de garantir des performances optimales sur le placement temporel.

### D. Résolution de l'Alternance A/B pour les Cours "Q" (Phase C)

Le `week_type` (`A`/`B`/`W`/`Q`, règle de référence : `specs/spec.md`, champ `Course.week_type` ; historique des décisions : `specs/archive/attribution_week_type_auto.md`) peut être résolu automatiquement par le solveur, en plus du placement manuel par glisser-déposer (§ ci-dessous, IHM), aussi bien pour un cours simple qu'un cours composé. Ceci s'appuie sur une capacité Timefold jusqu'ici inutilisée dans le projet : le **`ValueRangeProvider` à portée ENTITÉ**.

- **Différence avec `timeslotRange`/`classroomRange`** : ces derniers sont déclarés une seule fois, au niveau de `PlanningTimetable` (`@planning_solution`), et partagés par tous les `PlanningCourse` — l'espace de valeurs possibles est identique pour chaque cours. Pour `week_type`, l'espace de valeurs légales dépend de CE cours précis (un cours en semaine `W` n'a par définition aucune raison de pouvoir devenir `A`/`B`, voir `spec.md`). Timefold permet de déclarer un `ValueRangeProvider(id=...)` directement sur un champ *stocké* de l'entité elle-même (`week_type_range: Annotated[List[str], ValueRangeProvider(id='weekTypeRange')]`, dans `PlanningCourse`, `backend/app/modules/timetable_solver/models/constraints.py`), peuplé à la construction — chaque instance a alors son propre range. **Vérifié par un spike dédié** (deux scripts autonomes exécutés directement contre le `timefold` réel du projet, 1.24.0b0) avant toute implémentation : (1) le mécanisme fonctionne bien via un champ stocké — PAS une méthode/`@property` calculée (`@ValueRangeProvider(...)` sur une méthode lève `TypeError: 'ValueRangeProvider' object is not callable`, ce n'est pas un décorateur) ; (2) le type doit être un générique paramétré (`List[str]`, pas `list` nu — sinon `IllegalArgumentException: ... has no generic parameters` côté JVM) ; (3) `@PlanningPin` gèle une variable à portée entité exactement comme les variables à portée globale, sans code additionnel.
- **Calcul du range** (`gather_course_placement_data`, `backend/app/modules/timetable_solver/models/course_placement_common.py`, commun aux deux moteurs) : tout cours — simple OU composé — dont le `week_type` BDD (`c.week_type`, agrégat `_sync_parent_week_type` pour un composé) vaut `A`, `B` ou `Q` reçoit `week_type_range = ["A", "B"]`. Seul `W` reste singleton (`["W"]`) — jamais de choix, comportement identique à avant cette phase. Ceci ne distingue plus `is_composed` : la règle `_sync_parent_week_type` (§ ci-dessous, `course.py`) garantit qu'un parent composé n'affiche `A`/`B`/`Q` QUE si TOUS ses enfants partagent uniformément cette même valeur — un cours composé porte donc, exactement comme un cours simple, une ambiguïté A/B réellement résoluble par le solveur dès que son agrégat n'est pas `W`.
- **Valeur de départ** : `None` pour un cours `Q` (comme `timeslot`/`classroom`), sa valeur actuelle pour un cours déjà résolu `A`/`B` (point de départ naturel pour la recherche, comme pour `classroom` § B ci-dessus — rien n'empêche pour autant le solveur de la faire basculer si c'est meilleur). Important : la valeur de départ doit toujours être `None` ou un membre du range déclaré — une valeur hors range (ex: laisser `"Q"` alors que le range est `["A","B"]`) n'est pas reprise en compte par le solveur et peut y rester bloquée indéfiniment.
- **`_sync_parent_week_type` (`course.py`)** : le parent remonte en `W` en cas de vrai conflit (un enfant `W`, ou à la fois un enfant `A` et un enfant `B`) ; s'il n'y a pas de conflit et que tous les enfants partagent exactement `A` (ou exactement `B`), le parent prend cette valeur ; dans tous les autres cas (tous `Q`, ou un mélange `A`+`Q`, ou `B`+`Q`), le parent est `Q` (voir `spec.md`, tableau de vérité complet). Un parent `Q` peut donc regrouper des enfants déjà individuellement résolus (`A` ou `B`) aux côtés d'enfants encore `Q` : la cascade ci-dessous peut alors faire basculer un enfant déjà résolu si c'est la lettre retenue pour l'ensemble du groupe.
- **Écriture en retour et cascade** (`_solve_timetable_job`) : `db_course.week_type = pc.week_type` pour le cours de premier niveau (vérifié empiriquement que SQLAlchemy coerce correctement une chaîne Python brute vers la colonne `Enum(CourseWeekType, ...)`). Pour un cours **composé**, la lettre résolue est ensuite reportée à tous les enfants — même boucle que la cascade de `timeslot_id` déjà existante (`for child in db_course.children: ...`) — mais uniquement si le `week_type` du parent a changé pendant le solving (comparaison avec sa valeur avant écriture, capturée juste avant). Un cours composé resté stable (déjà sur sa lettre) ne touche donc jamais ses enfants.

### E. Entités Non Initialisées : le Piège Général, et son Application à l'Épinglage (US2)

**Le principe général** (Timefold, indépendant de tout contexte précis — épinglage, heatmap, ou autre) : une entité dont AU MOINS UNE variable de planification requise vaut encore `None`, alors que cette variable n'autorise pas l'absence de valeur (`allows_unassigned` non déclaré), est considérée **non initialisée**. Deux conséquences distinctes, toutes deux réelles et rencontrées dans ce projet :
1. Si l'entité est en plus **épinglée** (`@PlanningPin`), c'est un état structurellement **illégal** — `IllegalStateException: ... pinned to null, even though unassigned values are not allowed`, levée dès `setWorkingSolution`. Application concrète : juste ci-dessous (multi-établissement, US2).
2. Que l'entité soit épinglée ou non, elle devient **invisible aux flux `for_each()`/`for_each_unique_pair()` ordinaires** — pas seulement pour les contraintes qui s'intéressent à cette variable précise, mais pour TOUTES (`teacher_conflict`, `division_conflict`, les contraintes de matière...), qui n'utilisent pas `for_each_including_unassigned`. Application concrète : § 13.C ci-dessous (Heatmap interactive), où AUCUN épinglage n'est en cause — c'est l'absence totale de phase de Construction Heuristic qui laisse l'entité dans cet état pendant tout le calcul.

**Pourquoi ne pas simplement ajouter `allows_unassigned=True`** à `classroom`/`week_type`, comme c'est déjà le cas pour `timeslot` ? **Vérifié par spike dédié, et c'est dangereux** : rendre une variable `allows_unassigned=True` ne fait qu'AJOUTER un cas où l'entité peut légitimement se retrouver non initialisée (conséquence 2 ci-dessus) — donc invisible à toutes les autres contraintes, dès que cette variable n'est pas encore décidée. `classroom`/`week_type` non-assignables avaient ainsi rendu des cours invisibles à `teacher_conflict` dans un test de la suite, sans lien apparent avec les salles — régression sérieuse et non intuitive, détectée uniquement parce que la suite de tests existante l'a révélée. `timeslot`, seul à porter ce flag, l'assume délibérément (un cours non placé est un état métier légitime, voir § 14) — ce n'est pas gratuit, c'est un choix pesé une seule fois, pas un pattern à généraliser à la légère.

**Application à la protection multi-établissement (US2)** — Quand `school_id` est précisé (`_build_planning_problem`, `_solve_timetable_job`, `calculate_course_heatmap`), tout cours n'appartenant PAS à cette école est forcé à `is_pinned = True`, **inconditionnellement** — placé ou non. `@PlanningPin` gèle toutes ses variables de planification d'un coup (§ 12.D) et, surtout, **exclut structurellement l'entité de la recherche** (CH et LS ne la considèrent jamais comme candidate à un mouvement) — pas seulement une garantie de non-modification, un vrai gain de performance : sans ce forçage, chaque cours d'une autre école serait librement exploré par CH/LS (`classroom`, `timeslot`, `week_type`) alors qu'il n'est de toute façon **jamais réécrit en base** (`_solve_timetable_job` ignore tout cours dont `school_id` diffère du `school_id` demandé). Le forçage n'est donc pas qu'une protection : c'est aussi ce qui évite de gaspiller du temps de recherche sur des cours dont le résultat sera systématiquement jeté.

Deux cas concrets d'entité forcée épinglée mais non initialisée (conséquence 1 ci-dessus) :
- Un cours étranger déjà placé mais **sans salle** (`classroom = None`).
- Un cours étranger **non placé**, encore `Q` (`week_type = None`) — rien n'empêche une autre école d'avoir un cours dans cet état ; `Course.validate_pinned_requires_timeslot` (voir § modèle `course.py`) protège bien la cohérence de CETTE école, mais ne concerne pas le forçage `is_pinned` fait par LE SOLVEUR d'une AUTRE école.

**La solution retenue : une valeur sentinelle, jamais `None`, fabriquée uniquement pour un cours épinglé qui n'en a pas** :
- **`classroom`** (`_build_planning_problem`) : un `PlanningClassroom` **virtuel**, `id` négatif (jamais un vrai id `Classroom`, toujours positif en base) — jamais ajouté à `classroomRange`, donc jamais sélectionnable par un autre cours : aucun risque de conflit fantôme via `classroom_conflict` (qui compare des `id`). Au retour, `db.get(Classroom, id_négatif)` ne trouve aucune ligne réelle — le write-back existant (`if db_classroom: ...`, sans `else`) laisse alors `classrooms` intact, déjà vide au départ.
- **`week_type`** (`_build_planning_problem`) : **pas besoin d'une valeur hors-range** — simplement `week_type_range[0]` (`"A"` ou `"B"`). Asymétrie assumée avec `classroom` : `week_type` n'est qu'un label comparé par paire de cours (`weeks_overlap`), sans notion d'identité/unicité globale comme un `id` de salle — et `_courses_overlap_in_time` exclut de toute façon tout cours non placé (`timeslot is None`) de toute comparaison réelle. Aucun risque de conflit fantôme à écarter, donc pas besoin de sortir du range déclaré.

Dans les deux cas, la valeur ne bouge jamais (le cours est épinglé) et n'est jamais réécrite en base (garde `school_id` du write-back) — la sentinelle ne sert qu'à satisfaire la validation d'intégrité de Timefold au démarrage du solving.

---

## 13. Aide au Placement (Interactive Heatmap) & Explicabilité

Pour faciliter l'interaction homme-machine (IHM) et le placement manuel des cours, Skolastix intègre une architecture d'évaluation incrémentale en mémoire (Heatmap).

*Le principe ci-dessous (évaluation sans écriture, cours déplacé virtuellement sur chaque créneau,
justifications par contrainte) est commun aux deux moteurs ; le schéma décrit la version Timefold
d'origine. Aujourd'hui : en mode client, la heatmap est calculée **dans le navigateur** par la
fonction Rust `heatmap_for_course` compilée en WASM, dans un Worker dédié, en scoring incrémental ;
en mode serveur avec SolverForge, la même fonction tourne dans le backend ; le hook Java ne sert
plus qu'à Timefold. Voir §26.I. Les scores renvoyés ont trois niveaux (hard, medium, soft).*

### A. Architecture d'Évaluation en RAM (Stateless)
Lorsqu'un utilisateur sélectionne un cours et active l'Aide au placement, le système doit calculer le score de placement de ce cours sur l'intégralité des créneaux temporels de l'établissement (ex: 120 créneaux). Pour garantir une réponse sous les 100ms :
1. **Aucun `commit` en BDD** : Le backend effectue un "snapshot" de la base de données (une lecture seule via SQLAlchemy) et reconstruit l'objet `PlanningProblem` en RAM.
2. **ScoreDirector Incrémental** : Au lieu de relancer un `Solver` complet, l'API instancie un `ScoreDirector` jetable. Le moteur déplace virtuellement l'entité `Course` d'un créneau à l'autre en RAM, évalue les contraintes incrémentalement (`calculateScore()`), et annule l'opération.

```mermaid
sequenceDiagram
    participant UI as Frontend (TimetableGrid)
    participant API as FastAPI (Heatmap Endpoint)
    participant SD as Timefold ScoreDirector (RAM)

    UI->>API: GET /api/courses/{id}/heatmap
    API->>API: Lecture DB & Construction Problem (RAM)
    API->>SD: Initialisation du ScoreDirector
    loop Pour chaque Timeslot (ex: 120)
        API->>SD: Déplacement virtuel du cours
        SD->>SD: Évaluation incrémentale du Score
        SD-->>API: Hard/Soft Score & ConstraintMatches
    end
    API-->>UI: Dictionnaire des scores par Timeslot
    UI->>UI: Rendu des couleurs (Background Layer)
```

### B. Explicabilité des Contraintes (Tooltips)

*Mise à jour (décembre 2026)* : le score détaillé de la grille (`GET /api/timetable/score`) suit le
moteur configuré (`resolve_engine`) ; avec SolverForge, il vient de `score_course_placement`, trié
de la contrainte la plus grave à la moins grave. En mode client, il est calculé dans le navigateur
par le même code Rust (§ 26.I). Après un déplacement manuel, l'interface compare
l'ancien et le nouveau score **dans l'ordre hard, puis medium, puis soft**
(`frontend/src/utils/scoreComparison.ts`) et nomme la contrainte dont l'impact s'est le plus
dégradé, traduite en français quand une traduction existe (`constraintTranslations`, `App.vue`).

Au-delà de la simple couleur (Vert/Orange/Rouge) induite par les scores `Hard` et `Soft`, le système exploite la fonction d'explicabilité (Explainability) native de Timefold.
Le `ScoreDirector` extrait la liste des `ConstraintMatch` (les contraintes enfreintes ou récompensées). L'API filtre cette liste pour ne renvoyer à l'interface que les justifications impliquant explicitement le cours ciblé. L'IHM affiche ces justifications dans des infobulles au survol, transformant un outil purement répressif en un assistant de planification pédagogique.

*Mise à jour (2026-12-23)* : l'infobulle est en français, nomme les cours et les ressources en
conflit et s'affiche aussi pendant un glisser-déposer (§ 15.AL).

### C. Cours Non Initialisés : Régression Corrigée (Sentinelles, pas d'Épinglage ici)

Application concrète, côté Heatmap, du piège général décrit § 12.E (conséquence 2 : entité non initialisée invisible aux contraintes) — **sans aucun rapport avec l'épinglage** cette fois. L'implémentation réelle de ce module (§ 2 de `backend/app/modules/timetable_solver/models/timefold_engine/java_heatmap_hook/README.md`) appelle directement `setWorkingSolution()` puis `calculateScore()` sur les données telles que chargées depuis la base, **sans jamais exécuter la phase de Construction Heuristic** — celle qui, normalement, assigne une valeur à chaque variable de planification encore indécise. Un cours dont `classroom` (ou `week_type`, pour un cours encore `Q`) vaut `None` reste donc non initialisé, et invisible à `teacher_conflict`/`division_conflict`/`resource_preference_*`, pendant toute la durée du calcul — que ce cours soit le cours CIBLE ou un simple AUTRE cours déjà placé avec lequel il pourrait entrer en conflit.

**Symptôme observé** (cas très fréquent : la majorité des cours n'ont pas encore de salle avant leur premier passage par le solveur) : grille de suggestion entièrement neutre, aucun impact des préférences de ressources ni des cours déjà placés, quel que soit le créneau testé.

**Correctif** (`heatmap_proxy.py`, avant l'envoi à la JVM) : la même sentinelle qu'en § 12.E (salle virtuelle à `id` négatif, `week_type_range[0]`), fabriquée cette fois pour TOUS les cours du problème dont la variable est encore `None` — pas seulement les cours épinglés. Détail voir § D du README du module.

---

## 14. Gestion des Problèmes Surcontraints (Overconstrained Planning)

*Valable pour les deux moteurs (SolverForge reproduit `allows_unassigned` et les mêmes poids). Les
exemples ci-dessous parlent de score `Hard`/`Soft` ; depuis le passage du placement des cours à
trois niveaux (§26.G), les objectifs sont en `Medium` et seule la stabilité reste en `Soft`, mais
le raisonnement sur le niveau `Hard` est inchangé : non-placement à -1, toute autre contrainte dure
à -1000.*

Dans la réalité des établissements scolaires, il arrive fréquemment que les contraintes soient contradictoires (ex: volume d'heures d'un enseignant supérieur à ses disponibilités). Plutôt que de bloquer la résolution en renvoyant un échec ou un emploi du temps rempli de conflits durs physiques, Skolastix implémente le patron d'**Overconstrained Planning** (Planification surcontrainte).

### A. Variables Nullables (`allows_unassigned`)
La variable de planification `timeslot` de la classe `PlanningCourse` est configurée avec `allows_unassigned=True`. Cela autorise le solveur à laisser la variable à `None` (cours non placé), ce qui se traduit dans l'IHM par un cours dans l'état `UNPLACED` sans créneau horaire associé.

### B. Le Piège du Score Trap (Pénalité Soft vs Hard)
Une implémentation classique de l'Overconstrained Planning consiste à pénaliser la non-assignation dans le score `Soft` (ex: `-1 000 000 Soft`) pour donner une priorité absolue à l'assignation par rapport aux vœux. Cependant, en présence de contraintes `Hard` strictes, cette configuration crée un **piège de score (score trap)** :
* Un cours non placé a un score de `0 Hard / -1 000 000 Soft`.
* Le placer sur un créneau occupé (conflit de professeur) dégrade le score à `-1 Hard / 0 Soft`.
* Les scores `Hard` étant strictement prioritaires sur les `Soft` dans Timefold, le solveur considère `-1 Hard` comme infiniment pire que `0 Hard`. Il refuse donc de faire passer temporairement un cours à l'état conflictuel pour réorganiser l'emploi du temps, ce qui bloque la recherche locale dans un minimum local.

### C. Alignement des Pénalités sur le Score Hard (`ONE_HARD` pour la non-assignation, `of_hard(1000)` pour tout le reste)
Pour surmonter cette impasse, Skolastix applique une pénalité de non-assignation directement dans le score **`Hard`** via la contrainte `penalize_unassigned_course` (`COURSE_PLACEMENT`) / `unassigned_room_assignment_penalty` (`CLASSROOM_ASSIGNMENT`), avec un poids de `1` (`HardSoftScore.ONE_HARD`) — ce sont les DEUX SEULES contraintes dures de tout le solveur à rester à ce poids, délibérément : ce sont les valves d'échappement de l'Overconstrained Planning, la référence par rapport à laquelle tout le reste doit être strictement plus cher.

```mermaid
graph TD
    classDef state fill:#f9f,stroke:#333,stroke-width:2px;
    classDef good fill:#bbf,stroke:#333,stroke-width:2px;
    classDef bad fill:#fbb,stroke:#333,stroke-width:2px;

    A["Non assigné (-1 Hard)"] -->|Coûte 1000x moins cher qu'une violation| C("Placé sans Conflit (0 Hard)")
    A -.->|Mouvement rejeté : -1000 Hard, bien pire que rester non assigné| B("Placé avec Conflit (-1000 Hard)")

    class C good;
    class B bad;
```

* **Historique (première version, révisée après audit)** : la version initiale de ce patron laissait *toutes* les contraintes dures à `ONE_HARD`, y compris les conflits génériques (professeur/salle/division déjà occupés) — non-assignation et conflit coûtaient alors tous deux `-1 Hard`, permettant au hill-climbing de transiter temporairement par un état en conflit (« plateau », mouvement à coût nul) avant de le résoudre en décalant le cours gênant. Un audit complet du fichier de contraintes (suite à l'introduction de l'option `Course.forbid_break_overlap`, voir `spec.md` BR-004) a montré que ce plateau était en réalité un piège : à égalité stricte de score, rien ne garantit qu'un hill-climbing sans mouvement latéral choisisse de résoudre le conflit plutôt que de s'y arrêter durablement — constaté empiriquement sur plusieurs contraintes (`leaf_classroom_unsuited`, `resource_preference_hard`, `room_preference_hard`, puis généralisé) et confirmé par deux régressions découvertes dans `test_solver.py` (`test_solver_subject_constraint_optionality`/`_division_scope` validaient sans le vouloir un débordement de journée silencieusement toléré, exactement à cause de cette égalité).
* **Politique actuelle** : toutes les contraintes dures, dans les deux domaines (`COURSE_PLACEMENT` et `CLASSROOM_ASSIGNMENT`), sont à `HardSoftScore.of_hard(1000)`, à l'exception des deux valves d'échappement ci-dessus. Un cours/une affectation non assigné(e) est donc **toujours** strictement moins coûteux que n'importe quelle violation de contrainte dure — le hill-climbing dispose d'un gradient net vers « laisser non placé » chaque fois qu'aucun créneau valide n'existe, sans jamais de mouvement latéral ambigu. Pour les contraintes à poids variable (ex: `teacher_max_hours_per_day`, pondérée par l'ampleur du dépassement × 10), seul le poids de base passe à `of_hard(1000)` — le multiplicateur par match (2ᵉ argument de `.penalize`) reste inchangé, donc les proportions internes à chaque contrainte (1h de dépassement vs 3h) sont préservées, seulement mises à l'échelle globalement.
* **Résilience** : si le problème est réellement insoluble, le solveur choisit systématiquement de laisser le cours non placé (`-1 Hard`) plutôt que de forcer son affectation sur un créneau qui générerait une violation (`-1000 Hard` ou pire en cas de cumul).

---

## 15. Architecture Frontend (Performance et Design System)

Le frontend a été réarchitecturé pour garantir des performances d'affichage (60 FPS) même avec de gros volumes de données, tout en réduisant la dette technique.

### A. Gestion d'État Centralisée (Pinia)
Les ressources métiers de base (Cyles, Classes, Enseignants, Salles, etc.) sont chargées une seule fois via l'API et stockées dans des stores Pinia (`stores/data.ts`).
- **Indexation O(1)** : Plutôt que de rechercher dans des listes via `Array.find()` (complexité O(N)), le store maintient des index sous forme de dictionnaires ou de `Map` indexés par ID. Cela accélère de manière exponentielle le rendu des grosses grilles.
- **Réactivité Ciblée** : Les composants ne s'abonnent qu'aux fragments d'état nécessaires.

### B. Stratégie de Cache SWR (TanStack Vue Query)
Pour soulager le backend et améliorer l'expérience utilisateur, les appels d'API (listes génériques, options de filtres) sont interceptés par **TanStack Vue Query**.
- **Stale-While-Revalidate (SWR)** : Les données sont considérées "fraîches" (`staleTime: 60000` par défaut). Si l'utilisateur navigue entre plusieurs vues, la réponse est servie instantanément depuis le cache en RAM.
- **Invalidation Fine** : Lors de la modification d'une ressource (via un formulaire), seules les requêtes associées à cette ressource sont invalidées, déclenchant un refetch silencieux en arrière-plan.

### C. Rendu Virtuel (Virtual Scrolling)
Pour l'affichage de tables très volumineuses (ex: des milliers de créneaux temporels générés), l'utilisation d'une simple pagination a été remplacée ou complétée par du **Virtual Scrolling** (`GenericList.vue`).
- Seules les lignes du DOM physiquement visibles à l'écran (plus une petite marge de pré-rendu `overscan`) sont générées. 
- Au fil du défilement, les éléments du DOM sont recyclés avec de nouvelles données, maintenant un compte d'éléments DOM bas et constant.
- Le volet des cours à placer du visualiseur, à hauteurs variables, passe par le composable
  générique `useVirtualList` (§ 15.AQ).

### D. Design System Atomique et Tokens CSS
Afin d'éviter la prolifération de CSS dupliqué ou de couleurs en dur, l'application repose sur un ensemble strict de tokens CSS et de composants de base (Atomes).
- **Fichier de jetons centralisé (`tokens.css`)** : couleurs (`--color-accent`, `--color-bg-muted`, etc.), typographie (`--text-sm`), rayons (`--radius-control`), espacements (`--spacing-md`) et ombres (`--shadow-lg`) sont des variables natives définies dans `frontend/src/assets/tokens.css`, importé par `main.css`. Aucune couleur en dur ailleurs : le test `designTokens.test.ts` le vérifie (détail au § 30).
- **Composants `Base*`** : Toute interaction utilisateur passe par des composants mutualisés (ex: `BaseButton.vue`, `BaseInput.vue`, `BaseModal.vue`, `BaseToggle.vue`).
- **Thème 100 % variables CSS** : chaque thème (`[data-theme="dark"]`, `[data-theme="strict"]`) réaffecte les mêmes jetons sémantiques ; un composant n'a donc jamais de règle propre à un thème. Une teinte intermédiaire se construit avec `color-mix()` sur un jeton (ex. `color-mix(in srgb, var(--color-text) 15%, transparent)`), jamais avec une couleur littérale.

### E. Panneaux Maître/Détail (`GenericList` avec `role: "detail"`)
Pour afficher deux listes liées côte à côte dans un même onglet (ex: les classes à gauche, filtrées vers les services de la classe sélectionnée à droite), `App.vue` supporte un second type de panneau `GenericList`, entièrement piloté par `ui.json` — aucun composant Vue dédié n'est nécessaire pour un nouveau menu de cette forme.

**Déclaration** : un panneau avec `"component": "GenericList"` et `"role": "detail"` devient automatiquement le panneau détail de l'onglet. Sa configuration porte deux clés supplémentaires dans `listConfig` :
- `filterFromMasterField` : le champ de l'élément sélectionné dans la liste maître à utiliser comme filtre (accepte un scalaire ou un tableau de valeurs, ex: `service_ids`)
- `filterByField` : le champ de la ressource détail à comparer à ces valeurs (ex: `id`)

**Liste annexe : un détail sans filtre** (2026-12-28). Un panneau `role: "detail"` qui ne déclare
ni `filterFromMasterField` ni `filterByField` montre **toute** sa ressource, quelle que soit la
sélection de la liste principale (`App.vue::isUnfilteredDetail`) : ni message « Sélectionnez un
élément », ni rechargement à chaque clic (seulement quand la liste principale change, ex. après une
suppression en cascade), ajout possible sans sélection. Premier usage : **Paramètres › Sites**, la
liste des sites au-dessus de celle des temps de trajet (`timetable_base/ui.json`). Un couple de sites
y est rangé dans l'ordre des identifiants (`SiteTravelTime._order_sites`) : filtrer par le site
sélectionné sur `from_site_id` en aurait caché la moitié, et la table est courte.

**Fonctionnement** (`App.vue`) : dès qu'une seule ligne est sélectionnée côté maître, `loadDetailListItems()` récupère la ressource détail dans son intégralité (`limit: 1000`, comme le reste de l'application) puis filtre **côté client** par appartenance (`Set.has`) — pas de filtre `IN` côté API générique. Ce choix évite de dépendre d'un seul filtre scalaire quand le champ maître est un tableau à plusieurs valeurs (ex: une classe liée à plusieurs MEF).

**Édition en ligne** : contrairement au panneau maître (`GenericList` standard), le panneau détail n'a par défaut aucun gestionnaire d'événement câblé. Pour le rendre éditable, il faut à la fois `"editableInline": true` dans son `listConfig` et un handler `@update-item` explicite côté `App.vue` (`onUpdateDetailGenericInline`, calqué sur `onUpdateGenericInline` mais opérant sur `detailListItems` plutôt que `genericItems`).

**Protection des champs structurants** : `isColumnReadOnly` (`GenericList.vue`) respecte désormais aussi le `readOnly` déclaré côté backend (via `info={"readOnly": True}` sur un `related_field`, propagé au schéma OpenAPI), en plus des surcharges `listConfig.columns[key].readOnly` de `ui.json`. Pour les champs sans déclaration backend (propriétés calculées, relations à cascade destructrice type `delete-orphan`), il reste nécessaire de forcer `"readOnly": true` explicitement dans `ui.json`.

**`readOnlyExpr` en repli, évalué PAR LIGNE** : même mécanisme que `readOnly`, mais pour une condition (domaine, § 5.F) plutôt qu'un booléen figé — `info={"readOnlyExpr": [...]}` sur une colonne backend (ex: `CourseClassroomRequirement.classroom_id`, immuable seulement une fois la ligne créée : `[["id", "!=", false]]`, l'identifiant provisoire « new_… » d'une ligne pas encore créée valant « faux ») est repris par `isColumnReadOnly` en repli, exactement comme `readOnly`, et évalué sur la ligne courante par `evaluateCondition` — identique à la convention déjà en place côté formulaire (`GenericForm.vue`, ex. `Teacher.preferred_subject_id`, voir section 15.G). Déclarée une seule fois sur le modèle Python, l'expression s'applique alors identiquement à toute vue qui liste ou édite cette ressource (popin de collection possédée, panneau générique, formulaire), sans rien à redéclarer côté appelant. `listConfig.columns[key].readOnly` (`ui.json`) reste prioritaire quand il est fourni.

**`info={"label": None}` — champ sans libellé, dont le widget récupère la place (fiche uniquement)** : un libellé connaît **trois** états, et `None` n'est ni « clé absente » ni `""`. Clé absente : aucun libellé déclaré, repli sur le nom du champ. Chaîne, **même vide** : libellé affiché tel quel — `""` réserve sa colonne sans rien y écrire, ce qui reste utile pour aligner un champ sous les autres. `None` : aucun libellé, et le widget de saisie occupe **en plus** la colonne du label (`span 2` au lieu de `auto`, `span 4` au lieu de `span 3` pour un champ `fullWidth`). C'est un cumul de largeur, pas un masquage : rien ne doit rester en blanc à gauche du champ.

La règle ne vaut **que pour la fiche** (`GenericForm.vue`) : une colonne de liste sans en-tête n'aurait pas de sens, donc `App.vue::buildColumnsConfig` continue de retomber sur le nom du champ. D'où un drapeau `labelHidden` porté séparément sur le champ de formulaire, plutôt qu'un `label` mis à `null` dans le tableau `fields` partagé par les deux vues.

Le libellé se surcharge aussi côté `ui.json` : `overrideLabel` sur un élément de layout (`label` y est accepté en second recours), et `label` sur un champ d'étape de wizard. `null` y a le même sens que sur le modèle. Attention au piège que cela crée dans le code : `elem.overrideLabel || original.label` retombe sur le libellé du modèle, `null` étant *falsy*, ce qui annulait silencieusement la surcharge. La résolution passe donc par une comparaison à `undefined` (`resolveLabel`, `GenericForm.vue`), seule capable de distinguer « pas de surcharge » de « surcharge à null ».

Côté backend, ce troisième état ne peut pas transiter par le `title` de Pydantic : un `title=None` est purement et simplement omis du schéma, donc indiscernable d'un libellé non déclaré. `generic.py::_apply_label` le porte donc dans le schéma étendu, où il se sérialise en `"label": null`, et le frontend lit cette clé.

Contrepartie assumée : l'astérisque de champ requis, l'infobulle d'aide (`info={"help": ...}`) et le badge « Modifié » du multi-édition vivent **dans** le label et disparaissent avec lui. Ce choix ne convient donc qu'aux champs qui se passent des trois — typiquement un encart HTML, un widget auto-porteur, ou un champ dont le sens est évident dans son contexte.

**Exception : le titre de groupe tient lieu de libellé.** Un groupe titré dont le **seul** élément est un champ sans libellé (`overrideLabel: null`, cas typique d'une liste pleine largeur sous un titre qui la nomme) affiche l'aide du champ à côté de son titre (`groupTitle`, `GenericForm.vue`, rangée `.group-title-row`) : sans quoi le titre ou l'aide devait être sacrifié. L'aide reste hors du `<h3>`, pour ne pas entrer dans le nom accessible du groupe, et garde l'id de l'aide d'un champ libellé (`<champ>-help`) : l'`aria-describedby` du champ la retrouve. Un groupe à plusieurs éléments garde un titre simple. Usage : fiche Élève, onglets Scolarité et Accompagnement. Testé dans `GenericForm.groupTitle.test.ts`.

**Groupe repliable, unité d'un nombre, case en ligne, encart** (`GenericForm.vue`, 28 décembre
2026 ; [archive/proposition_assistants_calcul.md](archive/proposition_assistants_calcul.md)). Quatre options
génériques, nées pour les paramètres avancés des assistants de calcul, utilisables par tout
formulaire et toute étape d'assistant. Testées dans `GenericForm.foldableGroup.test.ts`.

- **Groupe repliable** : `{"type": "group", "string": "Paramètres avancés", "foldable": true,
  "summary": "jusqu'à {max_compute_seconds}…", "children": [...]}`. La ligne est un `<button>`
  (`aria-expanded`, `aria-controls`) qui porte le titre du groupe, un chevron et, replié, le
  résumé : chaque `{clé}` y devient la valeur courante du champ telle qu'il l'affiche (unité,
  libellé d'option, Oui/Non). Replié à chaque ouverture, sauf `"folded": false`. Rien n'est
  mémorisé. Le groupe n'est pas rendu du tout si aucun de ses champs n'est visible
  (`invisibleExpr`). Son corps est **toujours rendu, seulement masqué** : un champ non rendu
  échapperait à `fieldErrors`, et un champ masqué invalide bloquerait l'envoi **sans message**
  (le navigateur ne peut pas lui donner le focus). Deux mécanismes rouvrent donc le pli :
  `validateRequiredFields`, qui suit le chemin des conteneurs (`foldId`, comme les onglets
  `notebookId`) jusqu'au champ obligatoire vide, et l'événement `invalid`, capté sur le `<form>`
  (`onFormInvalid`, il ne remonte pas), qui rouvre le pli puis réaffiche le message du navigateur.
  L'état vit dans `foldOpen` (par `foldId`), hors du rendu, pour cette raison.
- **Unité d'un champ nombre** : `"unitLabel": "min"` affiche l'unité dans le cadre du champ, à
  droite (reliée par `aria-describedby`), au lieu de l'écrire dans le libellé. `"unitFactor": 60`
  : la valeur est stockée dans une unité plus fine (des secondes) et saisie dans l'unité affichée
  (des minutes). Saisie, `min` et `max` sont convertis ; les bornes sont arrondies vers l'intérieur,
  sans quoi le pas, qui part de `min`, rendrait les valeurs entières invalides. Le modèle et le
  serveur ne voient que l'unité stockée. Pourquoi pas `unit` : les tuiles du tableau de bord
  l'emploient déjà comme **code** (`"unit": "minutes"`), et `unitLabel` est une clé traduite
  (`DISPLAY_KEYS`, comme `summary`).
- **Texte long** : une colonne `Text` (comme le champ `Text` d'Odoo, face au `Char` qu'est notre
  `String(n)`) est publiée `"multiline": true` (`generic.py::make_pydantic_model`) ;
  `info={"multiline": False}` l'en dispense, `info={"multiline": True}` l'impose à un texte court.
  Les trois constructeurs de champs (`App.vue::getFormFieldsConfig`, `GenericListModal.vue`,
  `OwnedRelationField.vue`) le reprennent. **Fiche** : une zone de saisie sur plusieurs lignes
  (`.form-textarea`, `main.css`), qui suit son contenu (`field-sizing: content`) entre trois lignes
  et 320 px, au-delà desquels elle défile. **Cellule de liste** (`InlineTextArea.vue`) : au repos, la
  première ligne et le texte entier au survol ; en saisie, la zone s'agrandit sur place jusqu'à huit
  lignes, et la ligne du tableau avec elle ; Entrée valide la cellule comme les autres, Maj+Entrée va
  à la ligne ; en lecture seule, un texte d'une ligne terminé par « … ». Un `<input type="text">` ne
  convenait pas : il retire les retours à la ligne de sa valeur, et les aurait perdus au premier
  enregistrement depuis la liste. Une colonne courte qui devient longue sur une base existante :
  `core/modules/schema.py::widen_to_text` (`ALTER COLUMN … TYPE TEXT` sur PostgreSQL ; rien à faire
  sur SQLite, qui ne fait pas respecter la longueur d'un `VARCHAR`). Pour une saisie mise en forme,
  voir le point suivant. Tests : `test_multiline_text_fields.py`,
  `test_modules_upgrade.py::TestWidenToText`, `GenericForm.multiline.test.ts`,
  `InlineTextArea.test.ts`.
- **Texte mis en forme** (2026-12-29 ; décisions : `archive/proposition_texte_mis_en_forme.md`) : un **type
  de colonne** `RichText` (`core/richtext.py`, `TypeDecorator` sur `Text`), comme le champ `Html`
  d'Odoo. Il stocke du **HTML nettoyé**, limité au jeu de formats (`ALLOWED_TAGS` : `p`, `br`,
  `strong`, `em`, `u`, `ul`, `ol`, `li`, `a`) ; liens `https`, `http`, `mailto` seulement, avec
  `target="_blank"` et `rel="noopener noreferrer nofollow"` imposés.
  - **Nettoyage à chaque écriture** : `RichText.process_bind_param` appelle `sanitize_richtext`
    (bibliothèque nh3, liaison Python de la bibliothèque Rust ammonia), donc pour toute écriture par
    l'ORM ou par SQLAlchemy Core, quelle qu'en soit l'origine (fiche, import, API, code). Un texte
    sans balise est échappé et mis en paragraphes (`plain_to_html`, retours à la ligne gardés) ;
    `<b>` et `<i>` deviennent `<strong>` et `<em>` ; les paragraphes vides en tête et en fin sont
    retirés ; une valeur vide devient NULL. Un SQL écrit à la main ne passe pas par le type : les
    données de démonstration appellent `sanitize_richtext` elles-mêmes (`init_demo.py`).
  - **Comparaisons** : `coerce_compared_value` rend un `Text` ordinaire, sans quoi le terme d'un
    `ilike` serait lui-même nettoyé et mis en paragraphe. La recherche « contient » d'un domaine
    échappe le terme comme le texte stocké (`access_control.py`, `escape_search_term` : « A & B »
    trouve `A &amp; B`) ; limite connue : un mot coupé par une mise en forme n'est pas trouvé entier.
  - **Schéma** : publié `ui_type: "richtext"` (`generic.py`). `type: "html"` garde son sens : un
    contenu produit par le serveur, en lecture seule (`core/html_text.py`).
  - **Texte brut** (`html_to_text`, et `richTextToPlain` côté navigateur, même règle) : un paragraphe
    par ligne, « - » ou « 1. » devant un élément de liste, l'adresse d'un lien entre parenthèses.
    Utilisé par l'export (`data_exchange/export.py` ; l'export compatible import garde la valeur
    stockée), la cellule de liste (`GenericListRow`, en lecture seule : un texte mis en forme ne se
    modifie pas dans une liste), le texte d'affichage de la liste (`getDisplayValue`) et l'assistant
    IA (`llm_base/tools/generic.ts`, champ marqué `richText`).
  - **Fiche** : `widgets/RichTextField.vue`, chargé à la demande (`defineAsyncComponent` dans
    `GenericForm`). Éditeur TipTap (sur ProseMirror, licence MIT) : `StarterKit` sans titre,
    citation, code, barré, trait ni paragraphe final automatique ; le schéma de l'éditeur retire déjà
    au collage ce qui sort du jeu. Barre fixe (`role="toolbar"`, `aria-controls` vers la zone,
    boutons nommés avec `aria-pressed`, une seule tabulation et les flèches pour passer d'un bouton à
    l'autre) ; zone `role="textbox"` `aria-multiline`, reliée au libellé par `aria-labelledby` (contrat
    `inputId` / `labelId` / `describedBy` des widgets) ; fenêtre de lien sous la zone (Ctrl+K,
    adresse sans protocole complétée en `https://`, autre protocole refusé avec un message). En lecture
    seule : le HTML nettoyé une seconde fois dans le navigateur (`utils/richText.ts::sanitizeRichText`,
    reconstruction par liste blanche dans un document inerte, sans bibliothèque).
  - **Déclarer un champ** : `mapped_column(RichText, nullable=True, info={"label": …})`. Pour une
    colonne existante, une migration appelle `migrate_column_to_richtext(connection, table, colonne)`
    (élargit la colonne, convertit chaque valeur ; un second passage ne change rien). Première vague :
    `StudentCourseAdjustment.comment` et `Course.memo` (timetable_base 1.11.0),
    `StudentAccompanimentProject.notes` (base_school 1.10.0).
  - **Plus tard** : titres, surlignage, couleurs de la charte (une ligne de `ALLOWED_TAGS` et une
    extension de l'éditeur, sans reprise des données) ; champs de fusion des modèles de publipostage
    (nœud atomique de l'éditeur, proposition § 6).
  - Tests : `test_richtext.py`, `utils/richText.test.ts`, `widgets/RichTextField.test.ts`.
- **Case en ligne** : `"labelInline": true` sur un booléen met la case **avant** son libellé, sur
  toute la largeur, et son aide **en clair** dessous plutôt que derrière « ? ». Pour une case qui est
  une décision à lire, pas un réglage parmi d'autres. Même contrat d'accessibilité (label for/id,
  aide `-help` reliée). Sans effet en édition groupée (la case garde son rendu ordinaire, qui porte
  l'état « divergent »).
- **Encart** : dans un champ `type: "html"` produit par le serveur, les classes partagées
  `form-callout` (cadre), `form-callout-title` (titre en petites capitales) et `is-warning` (ligne
  d'avertissement, en orange) donnent un encart sans qu'aucun style ne soit écrit dans le HTML.
  Premier usage : `solver_context.py`.
- **Icône d'une ligne** : `<p data-icon="utensils">` dans un champ `type: "html"` ; l'interface pose
  en tête de l'élément l'icône du jeu commun (`icons.ts`, alias compris), décorative
  (`aria-hidden`), à la couleur de la ligne (`utils/htmlIcons.ts::decorateHtmlIcons`, appelée sur
  tout champ html, résultat mis en cache). Le serveur n'écrit que le nom, jamais un dessin : une
  icône a un seul tracé dans toute l'application. Un nom inconnu laisse la ligne sans icône. Testé
  dans `utils/htmlIcons.test.ts`.

- **Boutons radio** : `"widget": "radio"` sur un champ à options (`select`, ou booléen avec des
  options `false` / `true`) affiche toutes les options en boutons radio natifs
  (`widgets/RadioGroupField.vue`, groupe `role="radiogroup"` nommé par le libellé du champ), avec
  une aide facultative par option (`help`). Pour 2 à 4 options ; au-delà, la liste déroulante.
  Formulaire seulement (une cellule de liste garde la liste). Le libellé du champ s'aligne sur la
  première option (`labelAlignTop` de l'entrée du registre, lu par `widgetAlignsLabelTop`), pour se
  lire avec elle : « Les autres cours ○ restent à leur place ». Usages : « Attribuer les salles »,
  et le gel souple du placement d'une sélection, un booléen (`soft_freeze`, options `false` / `true`). Testé dans `widgets/RadioGroupField.test.ts`. Les boutons radio écrits à la main de
  `GridSettingsPanel.vue` et `SaveConfirmationDialog.vue` restent tels quels (décidé le 28 décembre).

Côté assistant (`__actions__`), deux réglages de présentation vont avec : `"dialogWidth": "640px"`
sur l'action donne une fenêtre étroite aux assistants à une colonne de réglages (par défaut
`1600px`, pour les assistants à tableaux), et une étape **sans `title`** n'affiche plus d'en-tête
vide : la fenêtre porte déjà le nom de l'action.

**`info={"hidden": True}` — champ calculé exclu des colonnes/champs auto-générés** : pour une propriété `@exposed` qui n'existe que pour nourrir le `readOnlyExpr` d'un AUTRE champ de la même ligne (ex: `CourseClassroomRequirement.classroom_is_group`, qui expose "la salle référencée par `classroom_id` est-elle un groupe ?" pour que `quantity.readOnlyExpr` — `[["id", "!=", false], ["classroom_is_group", "=", false]]` — puisse le lire sans aller-retour serveur supplémentaire), sans jamais devoir apparaître comme sa propre colonne ou son propre champ de formulaire. Respecté par les trois boucles qui énumèrent `schema.properties` pour construire une liste de colonnes/champs auto-générée (`App.vue` ×2 — colonnes de liste et champs de formulaire —, `GenericListModal.vue` pour les popins de collection possédée), au même titre que l'exclusion historique de `id`/`display_name`. `GenericForm.vue`/`GenericPivot.vue` n'ont pas leur propre énumération de `schema.properties` (ils consomment des `fields`/`pivotConfig` déjà construits ou explicitement déclarés par l'appelant) : rien à y ajouter, la donnée sous-jacente reste simplement disponible dans `model` pour toute expression qui la référence, jamais promue en colonne/champ à part entière.

**Ajout de ligne depuis le panneau détail** : comme pour l'édition, le panneau détail n'a par défaut aucun handler `@add` câblé (le bouton "Ajouter" du `GenericList` reste un no-op tant que rien n'écoute l'événement) — il faut à la fois `"disableAdd": false` dans son `listConfig` et un handler `@add` explicite (`onAddDetailGeneric`, calqué sur `onAddGeneric` mais opérant sur `detailListItems`). La ligne créée est un brouillon local (`id` préfixé `new_`) non persisté tant qu'aucune cellule n'a été éditée — la création réelle (`createGenericItem`) n'a lieu qu'à la première édition inline, exactement comme pour le panneau maître. Pour pré-remplir automatiquement une FK structurante à partir de l'élément maître sélectionné, voir la section I (`default_get`) — pas de config `ui.json` dédiée à ce panneau, le mécanisme est générique et s'applique à tout point d'entrée de création. `onAddDetailGeneric` reste câblé même si aucun panneau détail actuel ne l'active (voir ci-dessous) : c'est une capacité générique prête pour un futur panneau, pas du code mort.

**Masquer l'ajout et la suppression pour une ressource "gérée par propagation"** : certaines ressources ne doivent jamais être créées/supprimées à la main dans l'IHM parce qu'un autre mécanisme s'en charge entièrement (ex: `Service`, toujours généré/supprimé via la propagation `MEFService`/`MefDivision` — voir modèle `Service` et `project_service_layer.md`). Deux flags symétriques dans `listConfig`, tous deux à `false` par défaut :
- `disableAdd` : masque la ligne "Ajouter" (déjà existant)
- `disableDelete` : masque le bouton de suppression par ligne (`GenericList.vue`, ajouté à cette occasion)

Ce sont des restrictions **UI uniquement** — l'API générique (`POST`/`DELETE /api/generic/{resource}`) reste fonctionnelle (utile pour l'administration directe, les scripts, les migrations). La garantie de fond (ex: "un `Service` a toujours un `mef_service_id`") doit être imposée séparément au niveau du modèle (`nullable=False`, `@constrains()`) — `ui.json` ne fait que guider l'utilisateur vers le bon flux, il ne remplace jamais la validation métier.

### F. Champs Calculés et Stockés (pattern `@constrains()` sans validation)
Certains champs doivent être **recalculés à chaque création/modification et persistés** (contrairement aux propriétés `@exposed` classiques, calculées à la demande et jamais stockées) — ex: `ServiceRepartition.name` (`"2x1h(H)"`, dérivé de `occurrence_count`/`duration_minutes`/`periodicity`).

Le `CRUDMixin` exécute un second `db.flush()` juste après la boucle des méthodes `@constrains`, ce qui permet de détourner ce mécanisme de validation pour du calcul-et-stockage : une méthode `@constrains()` (sans argument, donc toujours exécutée) qui se contente d'assigner `self.name = ...` au lieu de lever une exception voit sa valeur automatiquement persistée par ce flush, aussi bien en création qu'en modification. Toute donnée insérée en SQL brut (seed `init_db.py`/`init_demo.py`) contourne ce mécanisme et doit donc porter la valeur calculée à la main.

### G. Génération en Cascade à la Création, Propagation Forcée sur Modification (gabarit → objets générés)
Quand la création d'un objet A doit automatiquement engendrer des objets B liés (ex: un `MefService` génère un `Service` par `MefDivision` déjà rattachée à son MEF, et symétriquement un `MefDivision` génère un `Service` par `MefService` déjà existant), le pattern est de surcharger `create()` sur le modèle A plutôt que d'ajouter une méthode séparée à appeler manuellement :

```python
@classmethod
def create(cls, db, vals: dict):
    instance = super().create(db, vals)
    # ... requêtes pour trouver les objets liés déjà existants, puis génération de B ...
    return instance
```

**Points clés (création)** :
- La **génération de nouvelles lignes B** n'a lieu **qu'à la création de A** — un `MefService`/`MefDivision` supplémentaire ne va jamais faire apparaître de nouveaux `Service` en dehors de ce moment-là.
- Factoriser les champs copiés dans un tuple partagé (ex: `Service._MEF_SERVICE_MIRROR_FIELDS`), réutilisé à la fois par le générateur et par l'indicateur de dérive, pour éviter que les deux listes divergent silencieusement.
- Extraire la génération elle-même dans un `classmethod` dédié sur le modèle B (ex: `Service.generate_from_mef_service(db, mef_service, mef_division)`), appelé par les deux sens de la cascade — évite de dupliquer la logique de construction du dict `vals`.
- **Ajouter une contrainte d'unicité** (`@constrains()` interrogeant `db.query(...)` pour un doublon) sur la clé qui identifie l'objet B généré (ici le couple `(mef_service_id, mef_division_id)`), dès qu'une cascade automatique existe : sans elle, une création manuelle redondante du même B passe silencieusement et produit un doublon. Ce garde-fou a d'ailleurs immédiatement révélé un test existant qui recréait manuellement un `Service` déjà auto-généré.
- Les seeds (`init_db.py`, `init_demo.py`) insèrent en SQL brut et ne passent jamais par `create()` : la cascade ne s'y déclenche donc pas, cohérent avec le reste du seed qui contourne systématiquement la logique métier ORM.

**Propagation forcée sur `update()`** : contrairement à la génération de lignes (create-only), la **valeur des champs miroirs** peut rester autoritaire côté gabarit A même après la création de B — c'est un choix produit à trancher explicitement, pas une évidence technique. Pour `MefService` → `Service`, le choix retenu est que le gabarit reste autoritaire à vie : toute modification d'un `MefService` réécrase les champs miroirs sur **tous** ses `Service` déjà générés, y compris ceux ayant déjà divergé manuellement — la dérive détectée par `is_synced_with_mef_service` n'est donc jamais durable, seulement le reflet de l'écart jusqu'à la prochaine modification du gabarit :

```python
def update(self, db, vals: dict):
    instance = super().update(db, vals)
    mirror_vals = {field: getattr(self, field) for field in Service._MEF_SERVICE_MIRROR_FIELDS}
    for service in db.query(Service).filter(Service.mef_service_id == self.id).all():
        service.update(db, dict(mirror_vals))
    return instance
```
- Surcharge de l'**instance method** `update()` (pas un `classmethod` comme `create()`), puisqu'on modifie un objet A déjà existant.
- Requêter les `Service` liés via `db.query(...)` plutôt que via la collection de relation `self.services` : cette dernière peut rester obsolète en mémoire dans la même session après une mise à jour de FK faite depuis l'« autre côté » de la relation (piège déjà rencontré sur `Course.children`, `Alignment.services`).
- La propagation reste asymétrique : modifier un `Service` n'impacte jamais son `MefService` d'origine, dans aucun des deux sens de la relation.

### H. Suppression en Cascade Pilotée par le Schéma (`CRUDMixin._cascade_delete_dependents`)

**Le problème de fond** : `Base` porte un listener global `before_delete`/`before_update` qui rejette (`RuntimeError`) toute écriture ne passant pas par `CRUDMixin.update()`/`delete()` (repérée via les flags d'instance `_via_crud_mixin_update`/`_via_crud_mixin_delete`) — un garde-fou contre les écritures directes (`db.delete(obj)`/`setattr` sans passer par l'API). Mais SQLAlchemy propose DEUX mécanismes de suppression totalement indépendants et souvent mal alignés :
- **Côté base de données**, le `ondelete=` du `ForeignKey(...)` (`CASCADE`, `SET NULL`, `RESTRICT`, `NO ACTION`) — systématiquement déclaré sur chaque FK de ce projet.
- **Côté ORM**, le `cascade=` du `relationship(...)` (`delete`, `delete-orphan`, absent par défaut) — déclaré seulement sur quelques relations (`Course.children`, `Service.repartitions` avant ce correctif), et surtout combiné dans ce projet à `passive_deletes="all"` sur la quasi-totalité des relations 1-N, qui dit explicitement à l'ORM *« ne charge pas les enfants, laisse la BDD gérer via `ondelete=` »*.

Conséquence concrète : dès que `passive_deletes` est utilisé (la norme ici), une suppression en cascade `CASCADE`/`SET NULL` se produit **entièrement en SQL**, sans jamais instancier les objets Python concernés — donc sans jamais déclencher `@constrains()` ni les listeners `before_update`/`before_delete`. C'est exactement ce qui laissait `MefDivision → Service` non protégé : supprimer un `MefDivision` mettait silencieusement `Service.mef_division_id` à `NULL` en BDD, pouvant laisser un `Service` sans aucune structure (ni Division, ni Groupe) sans que `_check_structure_exclusivity` ne s'en aperçoive jamais.

**Pourquoi pas un correctif par relation (`cascade="all, delete-orphan"` + surcharge de `delete()` au cas par cas)** : ça a été la première approche (voir historique), mais elle a deux défauts rédhibitoires : (1) toute relation *déclarée* comme `delete-orphan` fait toujours l'objet d'un doublon de traitement avec le `before_delete` (la cascade ORM native ne pose jamais le flag `_via_crud_mixin_delete`) — donc il aurait fallu un correctif par modèle, un par un, en espérant n'en oublier aucun ; (2) et surtout, une relation qui n'a **jamais été déclarée côté ORM** (le cas `MefDivision → Service`, qui n'a même pas de collection `services` sur `MefDivision`) reste invisible à toute solution basée sur `mapper.relationships` — aucun audit, aussi rigoureux soit-il, ne garantit qu'on ne l'oubliera pas pour un futur modèle.

**La solution retenue, générique et indépendante de toute déclaration ORM** : `CRUDMixin._cascade_delete_dependents()` (`backend/app/core/models/base.py`) parcourt, avant chaque suppression, le **schéma** lui-même (`Base.metadata`) — pas les `relationship()` — à la recherche de toute table portant une FK vers la table de l'objet supprimé, et traite chaque ligne trouvée selon le `ondelete=` de cette FK :

```python
def _cascade_delete_dependents(self, db):
    table = self.__class__.__table__
    table_to_class = {m.local_table: m.class_ for m in Base.registry.mappers}
    for other_table in Base.metadata.tables.values():
        for fk in other_table.foreign_keys:
            if fk.column.table is not table or fk.ondelete not in ("CASCADE", "SET NULL"):
                continue
            child_cls = table_to_class.get(other_table)
            if child_cls is None:
                continue  # table d'association pure (secondary=) : pas de logique métier à protéger
            fk_attr = class_mapper(child_cls).get_property_by_column(fk.parent).key
            for child in db.query(child_cls).filter(getattr(child_cls, fk_attr) == self.id).all():
                if fk.ondelete == "CASCADE":
                    child.delete(db)                    # cascade réelle, récursive
                else:
                    child.update(db, {fk_attr: None})   # vrai update() : @constrains() s'exécute

def delete(self, db):
    self._via_crud_mixin_delete = True
    self._cascade_delete_dependents(db)
    db.delete(self)
    db.flush()
```

**Ce que ça garantit, structurellement** :
- Fonctionne pour **toute** FK du projet, déclarée ou non côté `relationship()` — plus de zone d'ombre possible pour un futur modèle : le mécanisme se base sur une information (`ondelete=`) déjà systématiquement obligatoire dans ce projet, jamais sur une convention à retenir en plus.
- `ondelete="CASCADE"` → suppression réelle et récursive (chaque enfant traite à son tour ses propres dépendants via son propre `.delete()`).
- `ondelete="SET NULL"` → passe par un vrai `.update()`, donc `@constrains()` s'exécute réellement : si la mise à `NULL` violerait un invariant métier (`_check_structure_exclusivity` sur `Service`), l'`update()` lève une erreur qui annule toute la suppression (transaction entière annulée) — la corruption silencieuse devient un échec bloquant et explicite, sans qu'aucune règle n'ait eu besoin d'être écrite spécifiquement pour `MefDivision`.
- `RESTRICT`/`NO ACTION` : depuis l'enrichissement des données Enseignant (tables `ref_*`), le mécanisme ne se contente plus de laisser la BDD bloquer — il vérifie lui-même, *avant* toute tentative SQL, si au moins une ligne référence encore `self` et lève une `ValueError` métier explicite le cas échéant (`Impossible de supprimer : au moins un enregistrement dans « {table} » y fait encore référence.`). Sans ce correctif, une suppression bloquée remontait une `IntegrityError` brute (message technique Postgres/SQLite) via le catch générique de `make_delete_endpoint` — techniquement une erreur est bien retournée, mais illisible pour l'utilisateur. Même philosophie que le reste de la méthode : piloté par le schéma, zéro code par modèle, s'applique automatiquement à toute FK `RESTRICT` existante ou future (ex: `Subject.discipline_id`, `TeacherAra.ref_ara_id`).
- Les tables d'association pures (`secondary=`, ex: `service_teachers`) sont ignorées : aucune classe mappée, donc aucune logique métier possible sur ces lignes — leur propre `ondelete=CASCADE` suffit.

**Conséquence sur les déclarations existantes** : les `cascade="all, delete-orphan"` de `Course.children` et `Service.repartitions` ont été retirés (devenus redondants et risquant un double traitement/avertissement SQLAlchemy) — la suppression en cascade de ces deux relations est désormais entièrement portée par ce mécanisme générique, pilotée par le `ondelete="CASCADE"` déjà présent sur `Course.parent_id`/`ServiceRepartition.service_id`. `passive_deletes="all"` reste présent ailleurs dans le projet sans risque : ce mécanisme traite tout **avant** que SQLAlchemy n'ait la moindre chance de gérer quoi que ce soit lui-même, donc `passive_deletes` (qui ne fait que désactiver la gestion *native* de l'ORM) n'entre jamais en conflit avec lui.

**Cas concret résolu par ce mécanisme sans code dédié** : `Service.mef_service_id` porte désormais `ondelete="CASCADE"` (changé depuis `SET NULL`, décision métier explicite : un `Service` généré ne doit jamais survivre à la suppression de son gabarit) — supprimer un `MefService` supprime donc ses `Service` (et transitivement leurs `ServiceRepartition`) sans aucune surcharge `delete()` sur `MefService`. `Service.mef_division_id` reste en `SET NULL` ; supprimer un `MefDivision` est désormais **bloqué** tant qu'un `Service` généré en dépend encore (aucun `group_id` de repli), avec le message d'erreur métier existant (`_check_structure_exclusivity`), sans qu'aucune ligne de code n'ait été écrite spécifiquement pour ce cas.

### I. Valeurs par Défaut Dépendantes d'un Contexte (`default_get`, pendant d'Odoo)

**Le besoin** : lors de la création d'un nouvel enregistrement depuis un écran filtré/contextuel (ex: ajouter un `Service` depuis le panneau détail "Services par classe", filtré par la classe sélectionnée à gauche), certains champs devraient se pré-remplir automatiquement à partir de ce contexte (ex: `mef_division_id`) — pas seulement à partir d'une valeur statique (`column.default` côté SQLAlchemy) qui, elle, ne peut jamais dépendre de la sélection courante de l'utilisateur.

**Solution rejetée** : une première version passait par deux clés `ui.json` dédiées au panneau détail (`masterFillField`/`masterFillSourceField`) calculant le pré-remplissage **côté frontend**. Rejetée explicitement ("c'est lourdingue") au profit d'un mécanisme générique, symétrique à `default_get()` côté Odoo, où le calcul reste entièrement en Python sur le modèle concerné — pas de config déclarative par écran.

**Mécanisme retenu** :
- `CRUDMixin.default_get(cls, db, context) -> dict` (`backend/app/core/models/base.py`) : point d'extension à surcharger par modèle, retourne `{}` par défaut. Reçoit une vraie session `db` et peut donc interroger la base — comme `@onchange`, désormais, pour les méthodes qui le demandent explicitement (voir §15.R).
- `POST /api/generic/{resource}/defaults` (`backend/app/core/api/generic.py`, `make_defaults_endpoint`) : fusionne les défauts statiques déjà connus du schéma (même extraction que `make_pydantic_model`, `column.default.arg`) avec le résultat de `model.default_get(db, payload.context)`.
- `api.fetchDefaults(resource, context)` (`frontend/src/services/api.ts`) : appelle cet endpoint ; retourne `{}` silencieusement en cas d'échec (un défaut manquant ne doit jamais bloquer un ajout, contrairement à un vrai échec de `create`/`update`).
- Exemple (`Service.default_get`, `backend/app/modules/base_school/models/service.py`) :
  ```python
  @classmethod
  def default_get(cls, db, context: dict) -> dict:
      if context.get("resource") == "divisions" and context.get("id"):
          mef_division = db.query(MefDivision).filter(MefDivision.division_id == context["id"]).first()
          if mef_division:
              return {"mef_division_id": mef_division.id}
      return {}
  ```

**Placé haut dans la pile frontend, appelé par TOUT point d'entrée de création** (exigence explicite : ne pas limiter l'appel au seul panneau détail) — `onAddGeneric` (panneau maître/liste standard) et `onAddDetailGeneric` (panneau détail) appellent tous les deux `api.fetchDefaults(...)` avant de construire le brouillon local, avec un `context` différent selon le point d'entrée (`{}` pour une liste standalone, `{resource, id}` de l'élément maître sélectionné pour un panneau détail). N'importe quel modèle bénéficie donc automatiquement de son propre `default_get()`, depuis n'importe quel écran qui l'affiche, sans que le frontend ait besoin de connaître la logique métier concernée.

**`context` est un contrat libre**, pas un schéma déclaré : chaque `default_get()` lit les clés qui l'intéressent (ici `resource`/`id`) et ignore le reste — pas de validation Pydantic stricte sur sa forme, à l'image du `context` dict d'Odoo.

### J. Popin CRUD pour une Relation Possédée (`parentField` + `GenericListModal`)

**Le besoin** : une colonne `_ids` de type liste (ex: `Service.repartition_ids`) peut représenter deux choses très différentes, qui appellent des IHM opposées :
- un **many-to-many vers des enregistrements indépendants** (ex: `teacher_ids` — les profs existent en dehors du service, on *choisit* parmi eux) → le picker `SearchableMultiSelect` déjà en place est le bon outil ;
- une **relation 1-à-N "possédée"** (ex: `repartition_ids` — une `ServiceRepartition` n'a aucun sens hors de son `Service`) → il ne faut jamais un picker de sélection, mais un vrai CRUD (créer/modifier/supprimer les enregistrements enfants eux-mêmes).

**Solution rejetée** : un nouveau type de `widget` à déclarer par colonne dans `ui.json` (ex: `"widget": "related_list_popin"`). Rejetée explicitement (déjà assez de widgets qui font la même chose) au profit d'une distinction **automatique**, dérivée du schéma déjà généré par le moteur générique — zéro configuration `ui.json` à écrire au-delà de retirer un éventuel `readOnly: true`.

**Mécanisme retenu** :
- `make_pydantic_model` (`backend/app/core/api/generic.py`), dans la boucle qui génère les champs `_ids` pour chaque relation `uselist`, ajoute désormais `"parentField": <nom de la FK de retour>` **uniquement quand `rel.secondary is None`** (donc jamais pour un vrai m2m comme `teacher_ids`) — la FK est déduite de `rel.local_remote_pairs`, exactement comme pour `CRUDMixin._cascade_delete_dependents` (section H) :
  ```python
  if rel.secondary is None:
      for local_col, remote_col in rel.local_remote_pairs:
          if remote_col.table is rel.mapper.class_.__table__:
              rel_schema_extra["parentField"] = rel.mapper.get_property_by_column(remote_col).key
              break
  ```
- `GenericList.vue` : toute colonne dont le `FormField` porte à la fois `resource` **et** `parentField` (et qui n'est pas en lecture seule) affiche un résumé (`getDisplayValue`, déjà existant) + un bouton crayon (œil si lecture seule) au lieu du picker multiselect par défaut. Le clic ouvre `relatedListModal` (état local du composant).
- `GenericListModal.vue` (nouveau composant, léger) : `BaseModal` + `GenericList` réutilisés tels quels. Charge ses propres données via `fetchGenericList(resource, 0, 1000, undefined, {[parentField]: item.id})` — le filtrage par FK arbitraire est déjà supporté nativement par l'endpoint liste générique (`generic.py`, boucle sur `request.query_params`), aucun changement backend necessaire pour ça. Dérive `fields`/`columns` depuis le schéma OpenAPI de la ressource enfant (même logique que `App.vue::getFormFieldsConfig`, réimplémentée en version minimale plutôt que partagée — voir "Pourquoi pas un composable partagé" ci-dessous). Add/update/delete passent par les mêmes fonctions génériques que partout ailleurs (`createGenericItem`/`updateGenericItem`/`deleteGenericItem`), et émettent `resource:mutated` (section E) pour invalider le cache FK au bon endroit.

**Pourquoi pas un composable partagé avec `App.vue::getFormFieldsConfig`** : cette fonction gère aussi des cas propres à `App.vue` (options d'heures dérivées de la grille de créneaux, listes globales `schoolsList`/`periodTypesList`) qui n'ont pas de sens dans une popin générique. Plutôt que de la refactoriser (risque élevé, fonction utilisée par tous les écrans de l'appli) pour un seul nouveau composant, `GenericListModal.vue` réimplémente une version volontairement réduite de la même logique schéma-driven (pas de gestion des colonnes `time`, pas de largeur dynamique de colonne) — accepté comme compromis pragmatique, à réévaluer si un troisième besoin similaire apparaît.

**Ce que ça garantit** : toute future relation 1-à-N "possédée" exposée en `_ids` (peu importe le modèle) obtient automatiquement le bouton crayon + popin CRUD dès qu'elle n'est pas `readOnly` — aucun code à écrire, à la différence du m2m vers des enregistrements indépendants qui garde le picker `SearchableMultiSelect` comme aujourd'hui.

**Configurer les colonnes de la popin (`ColumnConfig.listConfig`)** : par défaut, la popin affiche tous les champs de la ressource enfant. Pour restreindre/réordonner/relabelliser (ex: masquer `name` et `course_ids` de la popin `ServiceRepartition`, y compris de son propre sélecteur de colonnes), une solution ad-hoc a été tentée puis rejetée (`popinHiddenColumns: string[]`, une clé dédiée avec sa propre sémantique) — remplacée par le **même mécanisme, empaqueté** : `ColumnConfig` (l'objet déjà utilisé pour configurer chaque colonne d'un `listConfig`) accepte maintenant une clé `listConfig`, dont la valeur est un `ListConfig` **complet**, structurellement identique à celui de n'importe quel panneau `GenericList` :
```json
"repartition_ids": {
  "overrideLabel": "Répartitions",
  "listConfig": {
    "editableInline": true,
    "columns": {
      "occurrence_count": { "visibleByDefault": true, "overrideLabel": "Occurrences" },
      "duration_minutes": { "visibleByDefault": true, "overrideLabel": "Durée" },
      "periodicity": { "visibleByDefault": true, "overrideLabel": "Périodicité" }
    }
  }
}
```
`GenericList.vue` transmet ce `listConfig` tel quel à `GenericListModal`, qui le fusionne uniquement avec l'état `readOnly` (calculé côté parent, toujours prioritaire) avant de le repasser à sa propre instance interne de `GenericList`. Le masquage complet des colonnes non listées (y compris du sélecteur) ne demande **aucun code nouveau** : c'est le comportement déjà existant de `internalColumns` (watcher sur `props.columns`/`props.listConfig`) — quand `listConfig.columns` est fourni, il sert d'allowlist stricte (seules les clés qu'il contient deviennent des colonnes), exactement comme pour n'importe quel panneau `GenericList` classique aujourd'hui. Aucune interface TypeScript ni aucun composant n'a eu besoin d'un traitement spécial pour la popin — `ColumnConfig.listConfig: ListConfig` est une simple référence récursive vers un type qui existait déjà.

**Colonnes retirées (`listConfig.columns[clé].hidden: true`, 2026-12-28).** Une entrée `hidden`
retire la colonne du panneau, sélecteur de colonnes compris, et **ne compte pas** pour la liste
blanche : `{course_ids: {hidden: true}}` garde toutes les autres colonnes, alors qu'avant cette
config — la seule clé de la liste blanche, `hidden` n'étant pas lue — affichait justement la
colonne à cacher (écrans Modalités de cours et Académies). Mêlée à des colonnes décrites, la config
reste une liste blanche, sans la colonne retirée. Côté modules (`core/modules/ui.py`), un `insert`
dans `collection: "columns"` qui ne fait que retirer des colonnes est accepté sur une liste qui ne
décrit pas les siennes (il crée `listConfig.columns`) : ex. `timetable_preparation` retire
« Budgets TRMD » de la liste des disciplines, qui ne lui appartient pas. Ajouter une colonne visible
y reste refusé, puisque cela masquerait toutes les autres. Rappel : une relation `foos` s'expose
sous la clé `foo_ids` (`generic.py`), c'est cette clé qu'on nomme dans `columns` ou `fields`.

**Extraction en widget partagé (`OwnedRelationField.vue`) — IMPLÉMENTÉ, corrige un trou réel** : ce mécanisme n'existait qu'à l'intérieur du template de `GenericList.vue` — un champ `_ids` possédé apparaissant dans un **formulaire** (`GenericForm.vue`/`FormLayoutGrid`) n'était couvert par rien : n'ayant pas de `widget` déclaré explicitement, il tombait dans la branche `type === 'multiselect'` générique (un champ `_ids` possédé porte le même `ui_type` qu'un vrai m2m dans le schéma — seuls `resource`+`parentField` les distinguent) et affichait un picker de sélection global. Vérifié en pratique (pas seulement en théorie) : **9 panneaux `GenericForm` actifs aujourd'hui** exposent au moins un champ touché (`divisions_form`/`partition_ids`, `subjects_form`, `courses_form`/`children_ids`, `mefs_form`, `schools_form` — 5 champs à lui seul, `disciplines_form`, `missions_form`, `election_methods_form`). Pour au moins un cas (`Partition.division_id`), le modèle interdit explicitement de réassigner la FK parent après création (`Partition.update()`) — donc le picker ne se contentait pas d'être trompeur, toute tentative d'ajout/retrait y échouait avec une erreur 400 garantie.

Correctif : le contenu du `<div class="inline-related-list-wrapper">` de `GenericList.vue` (résumé + crayon + `GenericListModal`) est extrait dans `frontend/src/components/widgets/OwnedRelationField.vue`, utilisé par les deux vues :
- Dans `GenericList.vue` : même position dans le dispatch de cellule (juste après le registre de widgets explicite, avant `multiselect`), `listConfig` résolu comme avant (`props.listConfig?.columns?.[key]?.listConfig`) et transmis via `widgetParams.listConfig`.
- Dans `FormLayoutGrid` (`GenericForm.vue`) : nouvelle branche `field.resource && field.parentField`, positionnée entre le registre de widgets et `type === 'multiselect'` — la détection reste structurelle (schéma), pas une déclaration `widget` à ajouter manuellement à chaque champ concerné.
- **Inscrit au registre** (depuis le 2026-12-28) sous deux noms, `one2many` (liste intégrée) et `one2many_tags` (étiquettes et fenêtre) : défauts d'une relation possédée (`resource`+`parentField`) dans une fiche et en cellule, résolus par `registry.ts::resolveWidget` comme tout autre widget (voir § 31.E).

**Changement d'affichage assumé (tags plutôt que résumé texte)** : l'ancien rendu (`getDisplayValue`, une seule chaîne des libellés joints par `, `) est remplacé par une liste de badges façon tag — un par enregistrement lié — réutilisant l'habillage visuel déjà en place pour `SearchableMultiSelect` (classes `.tag-badge`/`.tag-label`), pour rester cohérent avec l'affichage des autres champs multi-valeurs de l'application plutôt que d'introduire un troisième style de rendu. Contrairement aux tags de `SearchableMultiSelect`, ceux-ci ne portent pas de bouton de suppression individuel — la modification reste exclusivement via la popin (crayon), pour ne pas dupliquer deux façons différentes de retirer un élément.

**Bug corrigé, puis refonte complète du mécanisme d'écriture (architecture "commandes" façon Odoo one2many)** :

Le bug initial : `IntegrityError` (FK `NOT NULL`) en sauvegardant le formulaire parent après édition via la popin. Un champ `_ids` possédé (ex: `Teacher.discipline_line_ids`) restait présent dans `localModel` (chargé une fois à l'ouverture du formulaire) même si la popin avait entre-temps créé/modifié/supprimé des lignes **en direct** (`createGenericItem`/`updateGenericItem`/`deleteGenericItem`, hors de tout cycle du formulaire parent — c'était alors le comportement de `GenericListModal`). `GenericForm.vue::handleSubmit()` réémettait le `localModel` complet à la sauvegarde — donc un tableau d'ids **périmé**. Côté serveur, `CRUDMixin.update()` traitait alors toute ligne réellement en base mais absente de ce tableau périmé comme "retirée de la collection" et tentait de mettre sa FK parent à `NULL` — échec garanti quand cette colonne est `NOT NULL` (`teacher_disciplines.teacher_id`, `service_repartitions.service_id`, etc. — n'importe quelle relation possédée à FK obligatoire). Reproduit et confirmé par appels `curl` directs.

Un premier correctif (exclure ces champs du payload de soumission) a été écarté après discussion : il masquait le symptôme sans traiter la cause — la popin restait un **second écrivain** sur la collection, ce qui posait un problème distinct et plus grave : "Annuler" sur le formulaire ne défaisait jamais les mutations déjà persistées par la popin, et une ligne ne pouvait pas être ajoutée avant que le parent existe en base (la popin, filtrée sur un `parentRecord?.id` encore `undefined`, interrogeait la ressource enfant **sans filtre** — toutes les lignes de tous les parents confondus).

**Architecture retenue : un seul écrivain, le formulaire, à sa soumission — comme le widget `one2many` d'Odoo.** La popin (`GenericListModal`) ne fait plus aucun appel API en mode "relation possédée" : ses créations/modifications/suppressions restent purement en mémoire, portées par `OwnedRelationField.vue`, qui les remonte au formulaire sous forme de **commandes** — un tableau où chaque élément est soit un id nu (garder/rattacher tel quel), soit un dict `{id?, **champs}` (`id` reconnu = mise à jour de cet enfant ; sans `id` = création). Rien n'est envoyé au serveur avant la soumission du formulaire ; "Annuler" redevient une vraie annulation ; une ligne peut être ajoutée avant même que le parent existe.

- **`generic.py::make_pydantic_model`** : le type Pydantic d'un champ `_ids` devient `Optional[List[Union[int, Dict[str, Any]]]]` quand `rel.secondary is None` (relation possédée — même condition que `parentField`), au lieu de `Optional[List[int]]` strict. Un vrai many-to-many (`rel.secondary is not None`, ex: `Service.teachers`) reste une liste d'ids stricte : ses enregistrements existent indépendamment du parent, la sémantique "commande" n'a pas de sens pour lui.
- **`CRUDMixin._apply_owned_collection_commands`** (`base.py`, nouvelle méthode statique, appelée depuis `create()` ET `update()`) : écarte de chaque commande les champs calculés en lecture seule (`@exposed` sans setter, `_is_read_only_computed` — la liste intégrée du widget `one2many` renvoie la ligne entière, ex. `MefDivision.computed_student_count`, que le constructeur ne saurait poser ; ajouté le 2026-12-28, sans `clean_payload`, qui écarterait aussi les `<relation>_ids` imbriqués de `copy_data()`), puis traite ces commandes — un `id` reconnu (résolu par une requête **globale**, pas restreinte au parent courant : un enfant déjà existant mais pas encore rattaché doit pouvoir l'être, voir `Course.rpc_save_composition` qui crée d'abord chaque enfant isolément puis les rattache tous par id) déclenche `child.update()` si des champs l'accompagnent ; l'absence d'`id` (ou un `id` non résolu) déclenche `target_cls.create()` avec la FK parent renseignée automatiquement ; tout enfant actuellement rattaché mais absent de la liste déclenche `item.delete()` — jamais de mise à `NULL` d'une FK, qui n'a de toute façon aucun sens pour un enfant qui n'existe pas indépendamment de son parent. **Routage systématique** : `create()`/`update()` envoient désormais TOUTE relation à `rel.secondary is None` vers ce mécanisme, quel que soit le contenu de la liste (dicts, ids nus, ou liste vide) — un premier essai qui routait seulement "si la liste contient au moins un dict" échouait silencieusement sur une liste vide (aucun dict à détecter → retombait sur l'ancien chemin, qui retentait de mettre la FK à `NULL`).
- **`OwnedRelationField.vue`** : porte l'état brouillon (`draftRows`), hydraté une fois depuis le serveur au premier besoin (le formulaire ne reçoit initialement qu'un tableau d'ids "à plat", sans les champs — nécessaires pour l'édition en popin), puis remonté via `update:modelValue`. Filtre `display_name` (propriété calculée en lecture seule côté serveur — la renvoyer ferait planter le `setattr` sans setter) et la FK parent (calculée côté serveur, jamais fournie par le client) avant émission. Un garde anti-boucle (`lastEmittedJson`) distingue un écho de sa propre émission d'une resynchronisation externe légitime (ex: "Annuler", qui restaure `localModel` depuis son instantané initial — recapturé automatiquement à la bonne forme grâce au cycle de synchronisation `props.modelValue` ↔ `localModel` déjà existant dans `GenericForm.vue`).
- **Colonne de liste (`GenericList.vue`) — mode différent, `liveSync`** : une ligne de liste existe déjà indépendamment de ce widget (pas de "soumission" à différer) — comportement historique conservé via un prop `liveSync` sur `OwnedRelationField.vue` : la popin reste en mode direct/serveur (persistance immédiate de chaque action), et le widget se contente d'écouter `resource:mutated` pour rafraîchir l'affichage des tags après chaque mutation externe.

**Affichage en liste (`widgetParams.columns`)** : dans un formulaire, `OwnedRelationField` peut
afficher ses lignes sous forme de tableau (une ligne par enregistrement lié, colonnes choisies) au
lieu des tags — ex. les partitions et les élèves dans l'onglet « Élèves » de la fiche Classe :

```json
{"key": "student_ids", "overrideLabel": null, "fullWidth": true, "readOnly": false,
 "widgetParams": {"columns": [{"key": "last_name", "label": "Nom"},
                              {"key": "mef_id", "label": "MEF", "resource": "mefs"}]}}
```

Le brouillon (`draftRows`) porte déjà toutes les colonnes ; une colonne clé étrangère (`resource`)
charge les libellés de sa ressource. Seul l'affichage change : cliquer une ligne ouvre la même popin
que le crayon, qui reste le seul chemin pour ajouter, modifier ou supprimer, et tout repart en
commandes à l'enregistrement du formulaire. Le tableau n'a volontairement pas de bouton « retirer »
par ligne, et `many2many_ordered_list` (aujourd'hui `many2many`) ne convient pas à une relation possédée : retirer une ligne
d'une collection possédée **supprime** l'enregistrement (`_apply_owned_collection_commands`), et son
« Ajouter » rattacherait un enregistrement d'un autre parent. Testé dans `OwnedRelationField.test.ts`.

### J.1 Widget `relation_browser` — Parcourir/Gérer une Relation Indépendante (one2many ou many2many, jamais many2one), en Popin

**Différence de fond avec la section J** : `OwnedRelationField` (ci-dessus) traite des enfants **possédés** — un `ServiceRepartition` n'a aucun sens hors de son `Service`, la FK retour est obligatoire. `relation_browser` traite l'AUTRE cas déjà identifié en tête de section J : un many-to-many vers des enregistrements **indépendants** (ex: `Teacher`, `ServiceRepartition` référencés par `TrmdLine.def_teacher_ids`/`need_ids`) — ils existent et gardent un sens complet en dehors du parent qui les référence. `SearchableMultiSelect` reste le widget par défaut pour ce cas ; `relation_browser` est une présentation alternative — un bouton icône loupe ouvrant une popin en lieu et place des tags+dropdown inline — utile quand la ressource liée a assez de champs propres pour justifier une vraie vue liste plutôt que de simples tags (cas d'usage déclencheur : les colonnes "détail" de la synthèse TRMD, `trmd_synthesis.py::_field_info`).

**Déclaration explicite, jamais structurelle** : contrairement à `OwnedRelationField` (déclenché automatiquement dès que `resource`+`parentField` sont présents), `relation_browser` est un widget classique du registre (`widgets/registry.ts`, `contexts: ['list', 'form']`) — ne s'applique qu'où `"widget": "relation_browser"` est explicitement déclaré (dans `ui.json` ou, comme pour TRMD, directement dans le `info={}`/`_field_info` du modèle backend, propagé tel quel par `generic.py`).

**Un seul mode, contrairement à `OwnedRelationField`, et pourquoi** : `OwnedRelationField` a besoin de deux modes (`liveSync`) parce que ses enfants dépendent du parent — en formulaire de création, le parent peut ne pas encore exister, donc aucune écriture directe n'est possible tant qu'il n'est pas sauvegardé. `relation_browser` n'a pas ce problème pour la donnée qu'il manipule : le "lien" n'est qu'une valeur de champ sur le parent (un tableau d'ids), exactement comme n'importe quel autre champ — sa persistance suit donc déjà, dans tous les contextes, le même mécanisme que n'importe quel autre champ édité (sauvegarde de la ligne en liste, ou soumission du formulaire). `RelationBrowserField.vue` fonctionne donc en un seul mode, toujours : hydrater une copie locale (`draftRows`) depuis `modelValue` (une requête `GET`, même principe que l'hydratation initiale d'`OwnedRelationField` — lire pour afficher n'a pas le problème du parent pas encore créé, seules les MUTATIONS de membership l'ont), puis ne remonter les changements que via `update:modelValue`.

**La popin ne fait jamais de requête pour lier/délier** — nouvelle prop `manageMembership` sur `GenericListModal.vue`, qui réutilise presque intégralement le mode `draftItems` déjà en place (section J ci-dessus) :
- **Délier** (`onDelete`) : **aucun changement de code** — en mode `draftItems`, `onDelete` fait déjà un filtrage 100% local + `emit('update:draftItems', ...)`, jamais d'appel `DELETE` : c'est exactement le comportement "détacher" voulu ici, gratuit.
- **Lier un enregistrement existant** : un bandeau dédié (`SearchableSelect`, affiché seulement si `manageMembership` et que l'ajout n'est pas désactivé), alimenté par `fkOptions(resourceKey)` — le cache FK déjà chargé globalement par `App.vue::loadFkOptionsForModel` dès l'ouverture de l'onglet, donc zéro requête. Sélectionner une option pousse une ligne minimale (`{id, display_name}`) et émet `update:draftItems` (`onAttachExisting`, nouvelle fonction — distincte de `onAdd`, qui crée une ligne vierge et reste réservé au cas "enfant possédé").
- **Éditer un champ propre d'une ligne déjà liée** : SEULE exception qui persiste immédiatement (`onUpdateItem`, condition affinée en `isDraftMode && !manageMembership` pour la branche 100% locale) — cet enregistrement existe indépendamment du parent, éditer son propre champ (ex: le nom d'un `Teacher` depuis `def_teacher_ids`) n'a aucun rapport avec l'état de sauvegarde du parent. Un `emit('update:draftItems', ...)` après succès garde la copie locale du widget appelant synchronisée (sans quoi l'édition serait perdue à la fermeture/réouverture de la popin, `RelationBrowserField.vue` ne la voyant jamais autrement).

**Affichage compact, volontairement** : un bouton résumé (« 12 éléments » suivi de la loupe, depuis l'audit § 3.5 — voir § 31.E), sans les tags qu'affiche `OwnedRelationField`, pour rester utilisable aussi bien en cellule de tableau qu'en champ de formulaire.

### K. Dropdowns Tronqués dans une Popin Peu Remplie — puis Correctif Général (Floating UI) une fois le Symptôme Réapparu Ailleurs

**Le symptôme** : dans une popin peu remplie (ex: `GenericListModal` avec 2-3 lignes), un dropdown ouvert depuis une cellule (`SearchableSelect`/`SearchableMultiSelect`) ou le sélecteur de colonnes de `GenericList` peut apparaître tronqué, avec un ascenseur pour voir la fin de la liste.

**Cause identifiée** : ces dropdowns sont en `position: absolute` (jamais en `Teleport`), donc soumis au découpage (`overflow: hidden`/`auto`) de tout ancêtre — ici `BaseModal.modal-body` et `GenericList.table-wrapper`. Quand le conteneur est petit, la partie du dropdown qui dépasse visuellement est coupée. Un ancien correctif (`z-index: 9999 !important` sur la variante inline) ne réglait pas ce problème : le `z-index` ne joue que sur l'ordre d'empilement, jamais sur le découpage `overflow` d'un ancêtre — piège CSS classique.

**Deux solutions envisagées** :
1. **Correctif général** (`Teleport` + positionnement viewport via `getBoundingClientRect()`, sur `SearchableSelect`/`SearchableMultiSelect`/le sélecteur de colonnes de `GenericList`) — implémenté puis **retiré** après relecture : trop de surface touchée (3 composants partagés, utilisés dans tout l'écran) pour un besoin observé à un seul endroit, sans possibilité de vérification réelle en navigateur (règle du projet à l'époque, levée le 2026-12-16 — voir `AGENTS.md`, principe 2). Le risque de régression sur des composants aussi transverses a été jugé disproportionné par rapport au problème constaté.
2. **Correctif local, ciblé sur la popin** (retenu) — donner à `GenericListModal` une taille suffisante pour que les dropdowns qu'elle contient (peu d'options dans ce cas d'usage : périodicité, durée) ne soient jamais tronqués en pratique.

**Pourquoi ce choix, à l'époque** : le correctif général restait la solution techniquement correcte si ce même symptôme réapparaissait ailleurs dans l'app (plusieurs endroits touchés indépendamment serait un signal fort qu'investir dans le correctif générique en vaut la peine) — mais tant que le besoin observé restait isolé à cette popin, la solution locale était nettement moins risquée pour un résultat équivalent dans ce cas précis. Ne pas confondre "solution la plus élégante en théorie" et "solution la mieux dimensionnée pour le besoin réel" : sur ce coup-ci, ces critères n'allaient pas dans le même sens.

**Piège rencontré en implémentant la solution 2** : un premier essai a donné `min-height: 420px` à `.generic-list-modal-content` (le wrapper autour de `GenericList` dans `GenericListModal.vue`). Insuffisant : `GenericList.vue` repose sur `.generic-list-container { height: 100%; }` pour que son `.table-wrapper` (`flex: 1`, la zone scrollable où les dropdowns de cellule s'ancrent) s'étire — et la résolution CSS d'un `height: 100%` exige que le parent direct ait une hauteur *définie*. Un `min-height` seul sur un bloc `display: block` ne fournit pas cette garantie de façon fiable : le `min-height` ajoutait de l'espace vide *autour* de la liste (toujours petite) plutôt que d'agrandir la liste elle-même. Correctif : remplacer `min-height` par une `height` fixe (`height: 420px`) sur `.generic-list-modal-content`, qui *est* une hauteur définie — `height: 100%` de `.generic-list-container` s'y résout alors correctement, et `.table-wrapper` s'étire réellement. Le scroll interne déjà présent sur `.table-wrapper` (`overflow: auto`) continue de gérer le cas où il y a plus de lignes que ne peut en afficher 420px, donc aucune régression pour les listes plus longues.

**Le symptôme a réapparu ailleurs (`wizard_specialty_group_generation`, un `GenericWizard` dans une `BaseModal`) — le correctif général a été fait à ce moment-là**, exactement le signal annoncé ci-dessus. `SearchableSelect.vue`/`SearchableMultiSelect.vue` téléportent désormais leur dropdown dans `<body>` (`<Teleport to="body">`) et le positionnent via **Floating UI** (`@floating-ui/dom`, nouvelle dépendance — successeur de Popper.js, ~5 Ko, pure utilitaire de calcul de position, pas une lib de composants), dans un composable partagé `useFloatingDropdown.ts` (`frontend/src/composables/`) :
- `strategy: 'fixed'` + `placement: 'bottom-start'` : coordonnées écran plutôt que coordonnées de conteneur, échappe à l'overflow de N'IMPORTE QUEL ancêtre scrollable.
- Middleware `flip` : retourne le dropdown au-dessus de l'ancre s'il n'y a pas assez de place en dessous — cas que la première tentative "maison" (`getBoundingClientRect` posé à la main, sans Floating UI) ne gérait pas.
- Middleware `shift` : recale horizontalement pour ne jamais déborder du viewport.
- `autoUpdate(anchor, floating, updateFn)` : remplace des listeners `scroll`/`resize` posés à la main (capture=true sur `window`, seule façon d'intercepter le scroll d'un ancêtre quelconque puisque l'évènement `scroll` ne bubble jamais) — recalcule aussi sur toute mutation de layout (ResizeObserver interne à Floating UI), pas seulement scroll/resize.
- `handleClickOutside` (les deux composants) étendu pour reconnaître aussi un clic dans `dropdownRef` (plus seulement `containerRef`), puisque le dropdown téléporté n'est plus un descendant DOM du conteneur.
- Le `z-index: 9999 !important` de la variante inline (workaround qui ne réglait pas le vrai problème, voir plus haut) reste inoffensif mais n'est plus la ligne de défense : le point flottant se pose désormais toujours au-dessus de `BaseModal` (`z-index: 1000`) via un `z-index: 2000` sur `.options-dropdown` de base.

**Le sélecteur de colonnes de `GenericList.vue` a suivi (2026-12-23)**, resté jusque-là hors périmètre : en `position: absolute` dans une cellule d'en-tête, il était coupé par `.table-wrapper` et plafonné à 200 px. Il est désormais téléporté et positionné par le même composable, qui a gagné trois options (défauts = comportement historique) :
- `placement` (`bottom-start` par défaut ; `bottom-end` pour ce menu, ancré à une icône au bord droit — le repli de `flip` suit : `top-end`) ;
- `matchAnchorWidth` (vrai par défaut — une liste déroulante prend la largeur de son champ ; faux ici, l'ancre est une icône de 16 px) ;
- `fitViewportHeight` : middleware `size` de Floating UI, qui pose `max-height` = hauteur disponible dans la fenêtre (120 px au moins). Le menu prend la hauteur de son contenu, et l'ascenseur (sur sa liste, `min-height: 0; overflow-y: auto` dans une colonne flex) n'apparaît que si ce contenu ne tient pas.

Piège : posé dans le `v-for` des lignes d'en-tête, un `ref="…"` par nom devient un **tableau** d'éléments — Floating UI ne recevait rien et le menu restait collé en haut à gauche. Ref par fonction (`:ref="(el) => { columnDropdownRef = el }"`), comme son ancre `dropdownRef`.

### L. Vue Pivot Générique (Tableau Croisé Configurable) — IMPLÉMENTÉ

> Conception discutée et validée avec l'utilisateur avant tout code (voir l'historique de la discussion), puis implémentée. Les points 1 à 5 ci-dessous reflètent la conception d'origine (toujours valable) ; le point 6 a été mis à jour avec la forme **réellement construite** de `pivotConfig`, qui diffère sur plusieurs points de l'esquisse initiale (raisons expliquées en fin de section).

**Le besoin** : un nouveau type de vue générique — un tableau où une colonne peut être "explosée" en une colonne par valeur distincte d'un champ (un peu comme un TCD/pivot), avec un champ à la croisée ligne × colonne. Point de départ de la réflexion : le module Odoo `web_grid_view` (grille temps/employé façon feuille d'heures).

**Rejet du modèle Odoo (`read_grid` + méthode d'ajustement)** : la vue grid d'Odoo est un **pivot d'agrégation serveur** — `read_grid` fait un group-by lignes × colonnes avec une mesure agrégée (somme), et l'édition d'une cellule agrégée appelle une méthode Python métier dédiée par modèle (`adjust_name`) qui "réconcilie" la valeur cible en créant/scindant les enregistrements réels. Ce mécanisme suppose du code Python spécifique à chaque modèle voulant une grille — à l'opposé du moteur générique de Skolastix (zéro code par modèle, piloté par le schéma OpenAPI + `ui.json`). Décision : **ne jamais éditer une cellule agrégée directement** — l'édition continue de se faire sur les enregistrements réels (`Service`/`ServiceRepartition`), ailleurs dans l'app. Ça élimine le besoin d'un équivalent à `adjust_name`.

**Principe fondateur** : le pivot se construit toujours à partir d'**une seule ressource de base** (dans tous les cas d'usage validés : `services`), jamais en filtrant directement une ressource enfant. Toutes les briques ci-dessous s'appliquent sur les enregistrements de cette ressource, chargés une fois puis regroupés côté client.

**1. Axe lignes** : par défaut, "un enregistrement de la ressource de base = une ligne" (comme `GenericList` aujourd'hui). Nouveauté : une ligne peut aussi être **explosée** sur un champ many-to-many de la ressource de base (ex: `Service.teachers` → une ligne par professeur lié, le service étant crédité en entier à chacun — règle métier confirmée : pas de répartition du volume horaire entre co-enseignants).

**2. Axe colonnes** : toujours explosé sur les valeurs distinctes d'un champ `select` ou many-to-one de la ressource de base (ex: une colonne par MEF, ou par Division). Ces valeurs distinctes sont déjà disponibles génériquement côté frontend sans nouvel endpoint : options statiques du schéma pour un `select`, `fkOptionsCache` déjà chargé pour un many-to-one — aucune agrégation serveur nécessaire pour *lister* les colonnes.

**3. Contenu de cellule — deux modes, configurables par mesure** :
   - **Mode agrégat (lecture seule)** : la cellule affiche une valeur calculée (ex: `SUM` d'un champ numérique, y compris un champ `@exposed` comme `total_weekly_duration_minutes`) sur tous les enregistrements du croisement ligne × colonne. Jamais éditable directement (voir ci-dessus).
   - **Mode liste + popin** : la cellule affiche un résumé (nombre d'éléments, ou libellés concaténés) d'un champ `_ids` ou m2m de la ressource de base sur les enregistrements du croisement (ex: la liste des profs, ou des `ServiceRepartition`), avec un bouton crayon si non-readonly. Le crayon ouvre **`GenericListModal`, réutilisé tel quel**, filtré sur la ressource de base avec **le couple (valeur de ligne, valeur de colonne)** au lieu du `parentField` unique actuel — extension mineure de son prop de filtre (un dict à N clés au lieu d'une seule), et un `listConfig.columns` qui restreint l'affichage à la seule colonne pertinente pour cette mesure (ex: `teacher_ids`, ou `repartition_ids` — dans ce dernier cas, la popin-dans-popin déjà existante sur `repartition_ids` fonctionne sans rien ajouter). Chaque enregistrement du croisement reste sa propre ligne éditable normalement dans cette popin, même s'il y en a plusieurs (pas de notion de "multi-parent" à inventer : c'est juste une `GenericList` filtrée dont le filtre peut retourner 0, 1 ou N lignes, comme n'importe où ailleurs).

**4. Couleur de fond de cellule** : dérivée d'un champ couleur porté par un enregistrement lié (ex: `Alignment.color`, via `Service.alignment_id` — **prérequis à ajouter**, `Alignment` n'a aujourd'hui que `code`/`name`). Si les enregistrements du croisement pointent vers des `Alignment` de couleurs différentes (ne devrait pas arriver, contrainte métier à poser plutôt qu'à gérer dans l'UI), repli visuel : fond hachuré gris/blanc (`repeating-linear-gradient`).

**5. Sélection groupée et actions groupées** : extension du mécanisme `__actions__` existant (section 15.F) plutôt qu'un nouveau système. À l'époque, `condition` était une expression JS évaluée sur un `record` unique, rendue uniquement dans `GenericForm.vue` (depuis l'audit SEP-2, c'est un domaine ou `{domain, min_records, max_records}` évalué sur la sélection, § 5.F). Pour le pivot :
   - La sélection de cellules du pivot se résout vers un ensemble plat d'IDs de la ressource de base (`Set<id>`) — le même type de donnée que `GenericList.selectedIds` aujourd'hui (row multi-select déjà existant), juste peuplé différemment (une cellule peut représenter plusieurs enregistrements).
   - `condition` doit pouvoir s'évaluer sur un **tableau** de records (`records.every(...)`) en plus du `record` singulier actuel, et être rendue dans un nouvel emplacement : une barre d'actions au-dessus du pivot, visible dès que la sélection est non vide.
   - L'action elle-même (ex: bouton "Aligner") reste une `classmethod` Python bespoke sur `Service` (créer un nouvel `Alignment`, y rattacher tous les `Service` sélectionnés, contrainte de signature de répartition déjà appliquée par `_check_alignment_repartition_match`), invoquée via l'endpoint générique d'appel de méthode de classe déjà existant (`POST /api/generic/{resource}/call/{method_name}`, section 15.C) — aucune nouvelle route backend nécessaire. Décision confirmée : "Aligner" crée **toujours** un nouvel `Alignment` (jamais de fusion avec un `Alignment` existant).

**Cas d'usage validés avec l'utilisateur** (traçabilité, tous vérifiés couverts par les briques ci-dessus) :
1. Lignes = discipline, colonnes = MEF, cellule = somme des heures pour la discipline et le MEF (mode agrégat, lecture seule) — incohérence initiale de l'énoncé (qui mentionnait "la division") tranchée : c'est bien le MEF sur les deux axes.
2. Lignes = professeur (explosion sur `Service.teachers`), colonnes = matière/heures totales (agrégat) + une colonne par division (agrégat), couleur = `Alignment.color`.
3. Lignes = discipline, colonne heures totales (agrégat) + une colonne par division = liste des profs (mode liste + popin sur `teacher_ids`), couleur = `Alignment.color`.
4. Identique au cas 3 mais la cellule porte la liste des `ServiceRepartition` (mode liste + popin sur `repartition_ids`, popin-dans-popin), couleur = `Alignment.color`. Sélection groupée de cellules à répartition identique → bouton "Aligner".

**6. Nom du composant et forme de `ui.json` (tels que construits)** : `frontend/src/components/GenericPivot.vue` (`"component": "GenericPivot"`, chargé en lazy via `defineAsyncComponent` dans `App.vue`, même pattern que `GenericList`/`GenericForm`). Contrairement aux autres panneaux `GenericList`/`GenericForm`, il est **totalement autonome** — il ne dépend d'aucun état global d'`App.vue` (pas d'`activeAdminModel`, pas de `genericItems`), sur le même principe d'indépendance que `GenericListModal.vue` : il reçoit `resourceKey` + `pivotConfig` et charge lui-même tout ce dont il a besoin (schéma OpenAPI via `inject('openApiSpec')`, liste complète de la ressource de base, listes des ressources liées pour résoudre les libellés).

```json
{
  "id": "services_by_discipline_mef",
  "component": "GenericPivot",
  "resourceKey": "services",
  "pivotConfig": {
    "row": { "field": "discipline_id" },
    "columns": [
      { "key": "total_hours", "field": "total_weekly_duration_minutes", "agg": "sum", "overrideLabel": "Total heures (min)" }
    ],
    "matrix": {
      "field": "mef_id",
      "cell": { "type": "aggregate", "field": "total_weekly_duration_minutes", "agg": "sum" }
    }
  }
}
```

- `row` : un objet `{field, explode?, overrideLabel?}`, ou un **tableau** de tels objets pour un groupement composé (cas 2 : `[{"field": "teacher_ids", "explode": true, "overrideLabel": "Professeur"}, {"field": "subject_id", "overrideLabel": "Matière"}]` — une ligne par couple (professeur explosé, matière), pas juste par professeur ; l'énoncé du cas 2 listait "professeur" ET "matière" comme deux colonnes fixes distinctes, ce qui n'a de sens que si elles forment ensemble la clé de groupement). Une colonne d'en-tête est générée automatiquement par dimension, dans l'ordre du tableau — pas besoin d'entrées `type: "label"` dans `columns`.
- `columns` : uniquement les mesures agrégées fixes (non explosées en colonnes), ex. "Total heures". Un seul type existe en pratique (`agg: "sum"` sur un champ numérique, y compris un champ `@exposed`) — les 4 cas validés n'ont jamais eu besoin d'un type `"field"`/`"label"` distinct, donc il n'a pas été construit (pas de code pour un besoin qui ne s'est pas présenté).
- `matrix.field` / `matrix.cell` : identique à la conception d'origine.
- `colorField` : **pas un chemin imbriqué** (`"alignment.color"` envisagé initialement) mais le nom d'un champ **à plat** sur la ressource de base, résolu via un `related_field` côté modèle — ex. `Service.alignment_color = related_field("alignment", "color", ...)`, exactement le même pattern que `division_id`/`mef_id`. Plus simple à résoudre côté frontend (un `recordsById.value[id][colorField]` direct, pas de traversée de chemin), et cohérent avec le reste du moteur générique qui aplatit déjà systématiquement les champs liés de cette façon.
- **Aucune notion de "resource" à déclarer dans `pivotConfig`** : contrairement à l'esquisse initiale (`{"field": "discipline_id", "resource": "disciplines"}`), la ressource liée d'un champ (pour résoudre ses libellés) est lue directement depuis le schéma OpenAPI (`prop.resource`, déjà présent pour tout champ FK réel, `related_field`, ou relation m2m — voir sections 15.G/J) — la dupliquer dans `ui.json` aurait été une redondance pure.

**Écart le plus significatif par rapport à la conception d'origine — la popin d'édition (mode liste)** : l'esquisse prévoyait de filtrer `GenericListModal` sur `{ligne, colonne}` via un dict de filtres à N clés passé à l'endpoint liste générique. En pratique, `division_id`/`mef_id` (les axes de colonne des 4 cas) sont des `related_field` — de simples `property` Python, pas des colonnes SQL — donc **pas filtrables côté serveur** (`getattr(Model, key)` à froid sur la classe ne renvoie pas une expression SQL). Plutôt que de rendre `related_field` filtrable en SQL (changement risqué, `hybrid_property` sur un mécanisme utilisé par de nombreux modèles), la solution retenue est plus simple et évite complètement le problème : `GenericPivot` connaît déjà, pour chaque cellule, l'ensemble exact des IDs `Service` qui la composent (calculé côté client pour l'affichage) — il les transmet donc directement à `GenericListModal` via un nouveau prop `ids: number[]` (alternative à `filterField`/`filterValue`, les deux modes coexistent), lequel s'appuie sur un nouveau filtre générique `?ids=1,2,3` ajouté à l'endpoint liste (`model.id.in_(...)`, une vraie colonne, toujours filtrable). Bénéfice secondaire : ce filtre `ids` est un ajout générique réutilisable par n'importe quel futur besoin de "popin sur un ensemble d'IDs déjà connu", pas seulement le pivot.

**Actions groupées — écart de contrat** : `__actions__` gagne un nouveau `type: "bulk_api"` (les types existants `api`/`wizard` supposent un enregistrement unique), avec `condition` évaluée sur un tableau `records` plutôt qu'un `record`, rendu dans une barre d'outils du pivot (pas dans `GenericForm.vue`, qui reste inchangé). Piège rencontré à l'implémentation : `make_class_call_endpoint` (section 15.C) injecte toujours `db` en `kwargs` quand la signature de la méthode le porte — un appel positionnel (`payload.args`) entre alors en collision avec cette injection dès que `db` précède le vrai paramètre métier dans la signature (`TypeError: got multiple values for argument 'db'`). Toute action `bulk_api` doit donc être appelée via `kwargs`, avec un nom de paramètre **générique et fixe** : `ids` (ex. `Service.align_bulk(cls, db, ids: list[int])`), pas `service_ids` ni un nom spécifique à la ressource — ce contrat est réutilisable tel quel par n'importe quelle future action groupée, sur n'importe quel modèle.

**Action "Aligner" (`Service.align_bulk`)** : crée toujours un nouvel `Alignment` (code/nom auto-générés via `uuid4`, jamais de fusion avec un `Alignment` existant — décision confirmée), après avoir vérifié que tous les `Service` sélectionnés partagent la même signature de répartition (même logique que `_check_alignment_repartition_match`, vérifiée deux fois : en amont pour un message d'erreur clair sans `Alignment` orphelin créé, et de toute façon par le `@constrains()` à chaque `Service.update()`).

**Prérequis confirmé pendant la conception, absent en réalité** : le lien N-N `Service ↔ Teacher` (`service_teachers`) existait déjà avant cette fonctionnalité — ce n'était pas un prérequis à construire, contrairement à ce qui avait été annoncé au départ de la discussion.

**Couleur pastel automatique (`Alignment.create()`)** : si `color` n'est pas fourni à la création (ex. par `Service.align_bulk`, qui ne le renseigne jamais), `Alignment.create()` (surchargé) affecte automatiquement la première couleur de `Alignment._PASTEL_PALETTE` (16 teintes) pas encore utilisée par un autre `Alignment`, avec repli sur un tirage aléatoire dans la palette si elle est épuisée — sans ça, plusieurs `Alignment` distincts seraient visuellement indissociables dans le `colorField` de `GenericPivot`. **Piège rencontré** : `color` portait initialement un défaut SQL (`default="#CCCCCC"`) — or `make_pydantic_model` reprend tel quel le défaut d'une colonne pour construire le schéma Pydantic, donc une requête de création qui omettait `color` recevait quand même `"#CCCCCC"` une fois validée par Pydantic, **avant** même d'atteindre `create()` : "couleur omise" et "couleur = #CCCCCC" devenaient indistinguables côté `vals`. Correctif : retirer le défaut SQL et rendre la colonne nullable (`Optional[str]`) — `clean_payload()` (generic.py) ignore déjà les clés à `None`, donc une couleur omise n'apparaît plus du tout dans `vals`, et `create()` peut la détecter correctement via `vals.get("color")`. La colonne reste nullable au niveau SQL mais n'est, en pratique, jamais NULL en base : `create()` assigne toujours une couleur, fournie ou pastel.

### M. Assistants Multi-Étapes Génériques (`GenericWizard.vue`) — IMPLÉMENTÉ

**Le besoin** : le seul wizard du projet (« Décomposer le cours ») était un composant Vue de ~540 lignes entièrement écrit à la main — sa propre UI multi-écrans, son propre chargement de données, ses 3 appels RPC nommés en dur côté frontend ET backend (`rpc_get_available_modes`, `rpc_preview_composition`, `rpc_save_composition`), et son enregistrement dans une table `componentsMap` codée en dur dans `GenericForm.vue` (import + entrée de dict à ajouter à chaque nouveau wizard). Aucune de ces briques n'était réutilisable pour un futur wizard. `rpc_get_available_modes` a depuis été supprimée (voir point 4bis plus bas) — remplacée par une ressource virtuelle générique, pas par une nouvelle RPC dédiée.

**Rejet de la persistance façon Odoo** : le mécanisme de wizard d'Odoo repose sur un `TransientModel` — une vraie ligne en base, temporaire, créée/modifiée/relue à chaque étape. Décision explicite de ne pas suivre ce modèle ici : (1) le pattern déjà en place (chaque appel RPC reçoit l'état complet en paramètres et renvoie un résultat calculé, sans rien persister) fonctionne déjà et est plus simple (pas de table à créer, pas de purge des brouillons abandonnés à gérer) ; (2) `TransientModel` chez Skolastix (section B) n'a de toute façon aucune table et, depuis le refactor vers le polymorphisme documenté dans cette même section B, ses `create()`/`update()`/`delete()` lèvent systématiquement — le réutiliser pour des brouillons de wizard aurait demandé une classe sœur, pas une réutilisation gratuite malgré le nom identique à celui d'Odoo.

**Principe retenu** : l'état du brouillon vit uniquement dans `GenericWizard.vue` (un objet réactif), jamais en base, entre les appels RPC déclarés par étape — même philosophie que le mécanisme déjà en place, mais généralisée.

**1. Déclaration d'un wizard générique** : sur `__actions__` du modèle (section 5.F), `type: "wizard"` sans `component` déclare une clé `steps` — une liste d'étapes, chacune :
```python
{
    "id": "mapping",
    "title": "1. Mapping et mode de répartition",
    "submitLabel": "Générer l'aperçu",
    "rpc": "rpc_preview_composition",
    "rpcParams": {"mode": "composition_mode", "mapping": "composition_mapping"},
    "fields": [
        {"key": "composition_mapping", "label": "Répartition (mapping)", "type": "text", "widget": "list_preview", "fullWidth": True, "widgetParams": {"columns": [...]}},
        {"key": "composition_mode", "label": "Mode de répartition temporelle", "type": "select", "resource": "composition_mode_options", "fullWidth": True,
         "dynamicOptionsFilter": {"filterQueryParam": "mapping", "sourceField": "composition_mapping", "recordIdQueryParam": "course_id"}}
    ]
}
```
- `fields` : mêmes objets `FormField` qu'un formulaire classique (voir section 5.F) — un champ scalaire simple se rend automatiquement via le moteur de champs existant ; un champ complexe passe par `widget`/`widgetParams`, exactement comme `many2many_ordered_list` déjà en place, ou reste un simple champ FK (`resource`) piloté par `dynamicOptionsFilter` (voir §15.R) sans le moindre widget dédié.
- `rpc` (facultatif) : nom de la méthode d'instance appelée à la soumission de cette étape. Une étape sans `rpc` avance simplement au brouillon accumulé, sans aller-retour serveur — couvre le cas des wizards purement collecte de champs.
- `rpcParams` : associe chaque paramètre attendu par la méthode RPC à un **chemin à points** dans le brouillon accumulé — reste utile dès qu'un widget porte plusieurs valeurs sous une seule clé de champ composite, ou simplement pour nommer différemment le paramètre RPC et la clé de champ (cas de l'exemple ci-dessus : deux champs PLATS, `composition_mapping`/`composition_mode`, plutôt que la première version de ce wizard qui les empilait sous une seule clé composite `"composition": {mapping, mode}` — abandonné avec la suppression des deux widgets dédiés, voir point 4bis).
- Le JSON renvoyé par l'appel RPC est fusionné tel quel dans le brouillon (`Object.assign`). Si une clé de la réponse correspond à la clé d'un champ d'une étape suivante, ce champ est déjà peuplé sans code de plomberie supplémentaire : `rpc_preview_composition` renvoie `children_vals`, lu directement par l'étape "preview" qui porte un champ de cette même clé — coïncidence de nommage exploitée délibérément, pas un mécanisme de mapping séparé à écrire.
- `isLast` (ou la dernière étape déclarée) : après l'appel RPC réussi, ferme le wizard (`success`, invalide le cache de `resourceKey`) au lieu d'avancer à l'étape suivante.

**2. `GenericWizard.vue`** (`frontend/src/components/widgets/GenericWizard.vue`) : ne réinvente aucun rendu de champ — chaque étape délègue entièrement à `GenericForm.vue`, **réutilisé tel quel**, avec le brouillon accumulé comme `modelValue`. Deux petites extensions, additives et rétrocompatibles, ont été nécessaires sur `GenericForm.vue` :
- Un prop `submitLabel?: string` (défaut `"Enregistrer"`) — chaque étape a son propre libellé de bouton ("Générer l'aperçu", "Enregistrer définitivement"...).
- Aucune connaissance de `resourceKey` n'est transmise au `GenericForm` de l'étape (volontairement `undefined`) : sans ça, `GenericForm` irait chercher les actions métier du modèle **parent** (dont l'action `wizard` elle-même) et les afficherait dans chaque étape — un piège de récursion évité en ne câblant simplement pas cette prop.
- `GenericWizard` injecte dans `widgetParams` de chaque champ d'étape le contexte que seule l'instance du wizard connaît (`recordId`, `resourceKey`, `sourceRecord` = l'enregistrement parent complet) — les étapes sont déclarées génériquement sur le modèle, sans savoir à l'avance sur quel enregistrement concret elles s'exécuteront.

**3. Registre de widgets unifié (`frontend/src/components/widgets/registry.ts`)** — *devenu le 2026-12-28 un registre typé, seule source du widget d'un champ relationnel (§ 31.E)* : le dispatch de `many2many_ordered_list` dans `FormLayoutGrid` (interne à `GenericForm.vue`) était un `if (elem.widget === '...')` codé en dur — chaque nouveau widget demandait de modifier le code source de `GenericForm.vue`. Remplacé par un lookup dans un registre partagé (`Record<string, Component>`), avec le même contrat de props que `Many2ManyOrderedList.vue` déjà en place (`modelValue`, `field`, `widgetParams?`, `disabled?`, `parentRecord?`, émission `update:modelValue`) — utilisé aussi bien par un champ de formulaire classique que par un champ d'étape de wizard, sans distinction de code entre les deux.

**3bis. Le contrat `widgetParams` en détail** — mécanisme récurrent mais jamais expliqué de bout en bout jusqu'ici (voir `TimeslotPickerField.vue`/`ClockTimeField.vue`, `wizard_grid_settings.py`, pour un exemple concret) :

- **Déclaration** : un littéral JSON figé au même endroit que `"widget": "nom_du_widget"` — dans le dict `info={}` d'une colonne backend (ex: `GridDaySettings.hour_day_start_minutes_after_midnight`), dans le dict d'un champ d'étape de wizard (`__actions__`), ou dans `listConfig.columns[clé].widgetParams` d'un `ui.json`. Le moteur générique (`generic.py`) le propage tel quel jusqu'au frontend (schéma OpenAPI pour un champ backend, JSON de l'action pour un wizard) — **aucune transformation en chemin**, c'est le MÊME objet qui atterrit, inchangé, dans la prop `widgetParams` du composant résolu par le registre (`getWidgetForContext`).
- **Ce que `widgetParams` EST** : de la configuration **statique**, identique pour chaque ligne/instance de ce champ. `{"includeEmpty": true}` (`TimeslotPickerField.vue`) ou `{"minField": "start_display_min_minutes_after_midnight", "maxField": "start_display_max_minutes_after_midnight"}` (`ClockTimeField.vue`) sont rigoureusement les MÊMES objets sur les 20 lignes d'un `list_preview` — rien dans `widgetParams` ne varie ligne par ligne.
- **Ce que `widgetParams` N'EST PAS** : une valeur dynamique. `{"minField": "..."}` ne transporte PAS la borne elle-même — seulement le **nom** du champ qui la porte. Un widget qui a besoin de la valeur COURANTE d'un champ frère (celui de la MÊME ligne, pour un champ qui change à chaque ligne) va la chercher lui-même, à l'exécution, dans `parentRecord` — la cinquième prop du contrat commun (`modelValue`, `field`, `widgetParams`, `disabled`, `parentRecord`) — en utilisant le nom que `widgetParams` lui a fourni : `props.parentRecord?.[props.widgetParams.minField]`. C'est cette indirection (le nom est statique dans `widgetParams`, la valeur — ici calculée côté serveur — est dynamique dans `parentRecord`) qui permet à un seul `widgetParams` déclaré une fois de rester correct sur toutes les lignes, et au widget de rester générique (aucune connaissance métier de ce qu'il borne).
- **D'où vient `parentRecord`, selon le contexte de rendu** : même nom de prop, deux sources différentes selon où le widget est monté — pour un champ de formulaire classique (`GenericForm.vue`), c'est le modèle réactif LOCAL du formulaire entier (`gridProps.localModel`, donc potentiellement les valeurs d'AUTRES champs du même formulaire, y compris non encore enregistrées) ; pour une cellule de tableau (`GenericList.vue`/`GenericListRow.vue`), c'est la LIGNE courante (`item`) — jamais le formulaire ou la ligne d'à côté. Un widget déclaré `contexts: ['list', 'form']` (comme `timeslot_picker`/`clock_time`) doit donc rester correct dans les deux cas, sachant que `parentRecord` n'y désigne pas la même étendue.
- **Imbrication à deux niveaux (`list_preview`)** : `widgetParams.columns` d'un champ `list_preview` (ex: `_DAY_ROWS_WIDGET_PARAMS` de `wizard_grid_settings.py`) est lui-même un tableau où CHAQUE entrée peut porter son propre `widget`/`widgetParams` — un `widgetParams` de premier niveau (celui du champ `day_rows`) qui configure `GenericList`, contenant des `widgetParams` de second niveau (ceux de chaque colonne) qui configurent le widget de CHAQUE cellule éditable de cette colonne.
- **Ne pas confondre avec `readOnlyExpr`/`requiredExpr`** : mécanisme voisin mais séparé — une condition déclarative (domaine, § 5.F) évaluée sur le même `parentRecord`, mais ce n'est PAS transporté par `widgetParams` (ce sont des clés dédiées, `readOnlyExpr`/`requiredExpr`, lues directement par `GenericForm.vue`/`GenericList.vue` avant même de déléguer au widget).

**Régression rencontrée en étendant ce registre à `GenericList.vue`** : `widget` est déclaré au niveau du **modèle** (dict `info`, ex: `Division.mef_links` → `"widget": "many2many_ordered_list"`), donc valable pour *toute* vue affichant ce champ — mais un widget conçu pour l'espace généreux d'un formulaire (une mini-table éditable complète, ex. `Many2ManyOrderedList.vue`) n'est pas adapté à une cellule de tableau compacte. Faire honorer `widget` en liste sans distinction a fait apparaître ce mini-tableau en pleine cellule dans la colonne "Effectifs par MEF" de la liste "Classes" — d'autant plus visible que `mef_link_ids` porte *aussi* `resource`+`parentField` (relation possédée), donc avant ce changement il retombait correctement sur `OwnedRelationField` (tags + crayon), un rendu compact déjà adapté à la liste ; le registre codé en dur avec priorité absolue a court-circuité ce repli. Correctif : chaque entrée du registre porte désormais un `contexts?: ('list' | 'form')[]` (défaut `['form']` uniquement — un widget doit *demander* explicitement le support liste plutôt que s'y retrouver par accident), via `getWidgetForContext(name, context)` plutôt qu'un accès direct au registre.

**4. Migration du wizard de décomposition de cours, comme validation du mécanisme** : l'ancien `CourseCompositionWizard.vue` (bespoke, supprimé) est devenu 2 étapes déclarées sur `Course.__actions__`, initialement portées par 2 widgets dédiés (`CourseCompositionMapping.vue`, `CourseCompositionPreview.vue`) — **eux-mêmes supprimés depuis**, voir point 4bis.

**4bis. Suppression des 2 derniers widgets dédiés — le wizard de composition devient 100% générique** : les deux widgets du point 4 ont été remplacés par des champs génériques, fermant la seule exception qui restait à la philosophie "config plutôt que composant" de ce projet. Trois capacités génériques ont dû être ajoutées pour y arriver, chacune réutilisable au-delà de ce wizard :
- **Colonnes `list_preview` résolvant leurs options FK par `resource`** (`ListPreviewField.vue`) : jusqu'ici, une colonne FK d'un `list_preview` (comme de tout `GenericList`, voir `GenericListRow.vue::getFieldDef`) ne résolvait ses options que depuis un tableau `options` **statique**, jamais depuis un fetch dynamique par `resource` — obligeant tout wizard à précharger lui-même ces options dans un widget bespoke (c'était tout le rôle de `CourseCompositionMapping.vue`). `ListPreviewField.vue` le fait maintenant lui-même : toute colonne déclarant `resource` sans `options` statique est résolue via `useGenericCache(resource)`, un seul appel par ressource distincte référencée. Les lignes de mapping (`teacher_ids`, `subject_id`, `group_ids`/`class_part_ids`/`division_ids` en exclusion mutuelle via `readOnlyExpr` croisé, `classroom_ids`) et le tableau d'aperçu des cours enfants (`children_vals`) sont ainsi de purs champs `list_preview` configurés par `widgetParams.columns`, sans plus aucun code Vue spécifique à ce wizard.
- **`dynamicOptionsFilter.recordIdQueryParam`** (voir §15.R) : le choix du mode de répartition temporelle (1-9, grille de cartes cliquables dans l'ancien widget) devient un `<select>` FK classique sur une nouvelle ressource virtuelle, `CompositionModeOption` (`TransientModel`, `composition_mode.py`, `__tablename__ = "composition_mode_options"` — auto-enregistrée par `generic.py::MODEL_MAP` comme tout modèle, aucune registration manuelle). Son `read()` a besoin de DEUX filtres simultanés (le mapping en cours de saisie ET le cours en décomposition), alors que `dynamicOptionsFilter` ne portait jusqu'ici qu'un seul filtre issu d'un champ frère — `recordIdQueryParam` ajoute un second filtre statique, l'id de l'enregistrement en cours d'édition lui-même (`widgetParams.recordId`, déjà injecté par `GenericWizard.vue` pour tout champ d'étape). Corrigé au passage : le fallback de layout sans `formConfig.fields` explicite (celui qu'utilisent tous les wizards, `GenericForm.vue::layoutTree`) ne recopiait jamais `dynamicOptionsFilter` du `FormField` vers son `LayoutElement` — `dynamicOptionsFilter` n'avait donc, dans les faits, jamais pu fonctionner sur un champ de wizard avant ce correctif.
- **Sérialisation JSON des filtres non scalaires** (`fetchGenericList`, `api.ts`) : un filtre dynamique portait jusqu'ici toujours une valeur scalaire (`String(value)` suffisait) — le mapping est un tableau d'objets, sérialisé désormais en JSON avant l'URL-encodage (lu côté serveur via `json.loads` dans `CompositionModeOption.read()`).

**Écriture différée jusqu'à la confirmation finale, en miroir du wizard Grille horaire (§5.D)** : à l'occasion de cette suppression, le wizard a aussi été aligné sur le patron "aucune écriture avant confirmation" déjà établi par `wizard_grid_settings.py` — jusqu'ici, "Générer l'aperçu" créait déjà pour de vrai (via `find_or_create_group`/`find_or_create_partition`) toute `Partition`/`ClassPart`/`Group` nécessaire, avec un `rpc_cancel_composition` chargé de nettoyer ces écritures intermédiaires si l'utilisateur abandonnait le wizard — mécanisme qui fuyait silencieusement pour un cours pas encore composé (`is_composed=False`, cas pourtant explicitement supporté). `find_or_create_group`/`find_or_create_partition` (`group.py`) sont désormais scindées en une moitié `find_*` (lecture seule, réutilisable pour un aperçu) et la façade `find_or_create_*` (réservée à la matérialisation). En aperçu, toute ressource introuvable reçoit un **jeton virtuel déterministe** (`CompositionModes._partition_token`/`_group_token`, dérivé de la division/matière ou de l'ensemble des parties de classe — stable d'une régénération à l'autre, donc jamais dupliqué) plutôt qu'un id réel, porté par `pending_class_parts`/`pending_group` sur chaque ligne de `children_vals` ; `rpc_save_composition` les résout pour de vrai (`CompositionModes.materialize_pending_resources`) juste avant de créer chaque enfant — le seul moment où ces ressources existent réellement. `rpc_cancel_composition` est désormais un pur no-op : il n'y a structurellement plus rien à nettoyer, la classe de bug entière disparaît plutôt que d'être corrigée au cas par cas.

- **Simplification assumée, pas une régression accidentelle** : l'ancien bouton "Générer l'aperçu" était désactivé côté client tant que le mapping n'était pas valide (`isMappingValid`, calculé dans l'ancien widget). `GenericForm.vue` n'a pas de mécanisme pour qu'un widget/champ bloque dynamiquement le bouton de soumission d'un formulaire générique — cette validation (unicité des profs, exactement une cible par ligne) existe déjà côté serveur (`CompositionModes.apply`) et s'exécutait de toute façon à la soumission ; seul le rappel visuel *avant* soumission a disparu avec le widget qui le portait.
- ~~Pas de bouton "Précédent"~~ **Ajouté depuis** : `GenericWizard.vue` rend lui-même ce bouton (à côté de l'indicateur d'étapes), pas `GenericForm.vue` — la navigation entre étapes est un concept propre au wizard, `GenericForm` reste un composant à usage général sans rien connaître des étapes. Revenir en arrière est une **navigation purement locale** (décrémente l'index, ré-affiche l'étape précédente avec le brouillon déjà accumulé) — aucun ré-appel RPC, contrairement à "suivant".

**Vérifié** : suite de tests backend complète (564/564) après la suppression des 2 widgets et le passage à l'écriture différée, dont des tests dédiés (aucune écriture DB pendant l'aperçu, non-régression de la fuite de ressources orphelines, idempotence du jeton virtuel entre deux régénérations, matérialisation correcte à la sauvegarde). **Non vérifié** : le rendu visuel réel dans le navigateur (interdit par la constitution du projet à l'époque, règle levée le 2026-12-16) — en particulier la mise en page des colonnes `list_preview` et le nouveau `<select>` de mode.

### N. Troncature Silencieuse au-delà de 1000 Enregistrements — Corrigée (`fetchAllGenericItems`)

**Le problème découvert** : aucune vue de l'application ne fait de pagination serveur réelle. Chaque appelant de `api.fetchGenericList()` (18 sites, dans `App.vue`, `GenericListModal.vue`, `GenericPivot.vue`, `Many2ManyOrderedList.vue`, `PeriodTransitionManager.vue`, les widgets du wizard de décomposition) passait une limite fixe codée en dur — `1000` dans la grande majorité des cas, `2000`/`5000` pour `GenericPivot.vue` — jamais reliée à la pagination affichée dans `GenericList.vue` (`currentPage`/`perPage`), qui découpe en réalité un tableau **déjà entièrement chargé côté client**. Conséquence : toute ressource dépassant sa limite codée en dur voit ses enregistrements au-delà de ce seuil **silencieusement absents** de toutes les vues (listes, popins, pickers, pivot) — aucune erreur, aucun avertissement. Vérifié sur les volumes actuels (aucune ressource ne dépasse 216 lignes aujourd'hui, donc le bug n'était encore jamais déclenché en pratique) — mais un établissement réel (élèves, historique de vœux, créneaux sur une année) dépasserait facilement 1000 lignes sur plusieurs ressources.

**Distinction importante avec la pagination serveur réelle** (évoquée en discutant d'une éventuelle migration vers un composant de type `DataTable`, mode `lazy`) : ce correctif ne change pas l'architecture "tout charger en mémoire, paginer côté client" — il corrige seulement le fait que "tout" ne l'était pas vraiment. Une vraie pagination serveur (ne charger que la page affichée) reste un chantier séparé, plus lourd, hors périmètre ici.

**Correctif** : nouvelle fonction `api.fetchAllGenericItems(resourceName, schoolId?, filters?)`, qui boucle sur `fetchGenericList()` par pages de 500 (en utilisant le champ `total` déjà renvoyé par l'endpoint liste générique pour savoir quand s'arrêter) et concatène les résultats — retourne la même forme `{total, items}` que `fetchGenericList()`, donc les 18 sites d'appel n'ont eu à changer que le nom de la fonction (et l'ordre des arguments restants, `schoolId`/`filters` sans `skip`/`limit`), sans toucher au code appelant en aval. Élimine du même coup l'hétérogénéité des limites codées en dur (1000/2000/5000 selon l'endroit) — un seul mécanisme, un seul comportement, partout.

**Depuis le 2026-12-30** (audit FRONT-4, court terme, § 15.AQ) : la première page donne le total, les
suivantes partent **en parallèle**, et le tableau est assemblé une fois (plus de `concat` à chaque
page) ; un quatrième argument `{ signal }` transmet à chaque `fetch` le signal d'annulation que
TanStack Query passe à sa `queryFn`.

### O. Couche de Résolution de Semaine A/B au Glisser-Déposer (`BaseGrid.vue`) — codée en dur plutôt que via les slots génériques

**Contexte** : la résolution de l'alternance de semaine (`Course.week_type` A/B/Q, règle de référence : `specs/spec.md`) peut désormais se faire par glisser-déposer manuel, en plus du solveur — chaque sous-cellule de `BaseGrid.vue` se scinde en deux zones de dépose (Semaine A / Semaine B) pendant le glisser d'un cours non-`W`.

**Pourquoi ce n'est PAS passé par le système de couches à slots existant** (`#cell-background`/`#cell-content`, section 15.A du présent document au sens fonctionnel, formalisé côté specs dans « Structure du Composant Grille ») : ces slots existent parce que leur contenu **diffère selon le consommateur** de `BaseGrid.vue` — `TimetableGrid.vue` y met la heatmap et les `CourseCard`, `PreferenceGrid.vue` y met la peinture de vœux. Le split A/B et l'ombre de survol, à l'inverse, sont un comportement **générique du glisser-déposer de cours**, identique pour tout consommateur qui déplace des cours — l'exposer comme un troisième slot personnalisable aurait obligé chaque futur consommateur à le réimplémenter pour rien. Ce comportement est donc codé en dur dans le template de `BaseGrid.vue` lui-même (une troisième couche, non slotée), piloté par deux nouvelles props (`weekType`, `draggedCourseWeekType`) — `PreferenceGrid.vue`, qui ne renseigne jamais `draggedCourseWeekType`, l'ignore simplement par construction (le `computed` de décision reste toujours faux).

**Mécanisme du split** :
- `TimetableGrid.vue` maintient un état local `draggedCourseWeekType` (recherche du cours par id dans `props.courses` au `dragstart`, remis à `null` au `dragend`) — **pas** lu depuis `DataTransfer.getData()` pendant le survol, illisible à ce stade pour des raisons de sécurité navigateur (seul `drop` y a accès), d'où cet état local dédié plutôt qu'une lecture différée.
- `shouldSplitCells` (computed, `BaseGrid.vue`) : vrai seulement si le filtre de semaine actif est `W` (Toutes) **et** le cours glissé n'est pas `W`.
- Le split est **strictement visuel/structurel** (contour seul, jamais de fond coloré ni de lettrage) pour ne pas masquer la coloration de poids/score de la couche d'arrière-plan sous-jacente (`layer-bg`) — décision explicite du produit, pas une contrainte technique.
- `dragend` (natif HTML5) se déclenche systématiquement en fin de glisser quelle que soit l'issue (drop réussi, annulé, relâché hors zone valide) — la disparition de la couche de split au relâchement est donc une conséquence directe et automatique du `v-if="shouldSplitCells"`, sans code de nettoyage dédié à écrire.

**Ombre portée au survol (préview de destination)** : réutilise le mécanisme *existant* de surbrillance (`dragOverCells`, prop déjà câblée de bout en bout `TimetableGrid.vue` → `GridContainer.vue` → `BaseGrid.vue`), simplement étendu par un suffixe de clé (`-A`/`-B`) pour distinguer la moitié survolée quand le split est actif — pas un système parallèle. Découverte en implémentant cette extension : la classe `.drag-over` existait déjà mais n'avait **jamais fonctionné**, un bug de sélecteur CSS préexistant (`.grid-cell.drag-over` dans `main.css`, alors que la classe est en réalité posée sur `.sub-cell` — jamais sur `.grid-cell`, règle totalement inatteignable) — corrigé au passage et réutilisé comme fondation (styles scoped `.sub-cell.drag-over`/`.split-half.drag-over` dans `BaseGrid.vue`, grisé neutre et transparent plutôt que la teinte violette d'origine, même logique de non-superposition avec la coloration de poids/score).

**Non vérifiable par l'IA** : le rendu visuel réel (positionnement du contour, lisibilité de l'ombre, comportement au relâchement) — test navigateur exclu par la constitution du projet (Principe II). Confirmation visuelle utilisateur nécessaire après toute modification de cette couche.

### O bis. Conflit au dépôt : tous les cours gênants, retrait atomique, échange

- **Contrôle** : `Course.validate_placement_conflicts` ne s'arrête plus au premier conflit de
  ressource. `_resource_conflicts` rassemble TOUS les cours gênants (enseignant, personnel, salle
  précise, classe, élève détaché — même requête de chevauchement `_conflict_query_builder`), avec les
  ressources partagées, et lève `PlacementConflictError` : une `ValueError` (message du premier
  conflit, comme avant, donc tous les appelants existants sont inchangés) qui porte `conflicts`.
- **Réponse** : `PUT /api/timetable/courses/{id}` la traduit en 409 `{detail, conflicts}` ; le
  frontend (`api.ts::readPlacementResponse`) en fait une `PlacementConflictError`, et
  `timetable.ts::onMoveCourse` ouvre la fenêtre (`PlacementConflictDialog.vue`) au lieu de notifier.
  La règle n'est jamais recopiée dans le navigateur.
- **Retirer et placer** : `POST /api/timetable/courses/{id}/place-displacing {timeslot_id,
  week_type?, displace_ids}` retire les cours puis place celui-ci dans la transaction de la requête
  (`update()` ne fait que des flush ; `get_db` valide à la fin, annule sur erreur). Un cours épinglé
  n'est jamais retiré (400). S'il reste un conflit : `db.rollback()` et 409 avec ce qui gêne encore.
  Le replacement des cours retirés passe par le branchement `placeCourses` en `silent`, gel strict.
- **Échanger** : `POST /api/timetable/courses/{id}/swap {other_id, timeslot_id, week_type?}` :
  l'autre cours est d'abord retiré, celui-ci posé à la place visée, puis l'autre posé à l'ancienne
  place de celui-ci (avec sa semaine, si les deux sont en quinzaine) — ou laissé dans les cours à
  placer si celui-ci n'était pas placé. Tout ou rien.

- **Inverser A et B** : `POST /api/timetable/courses/swap-weeks {course_ids}` retire tous les cours
  puis les replace avec l'autre semaine, dans la même transaction — les changer un par un ferait
  passer la paire par un état où les deux cours sont dans la même semaine, que le contrôle refuse.
- **Durée à la souris** : `PUT /api/timetable/courses/{id}` accepte `duration_minutes` (avec
  `timeslot_id` pour le bord haut) et passe par le même contrôle, donc la même 409 ;
  `place-displacing` accepte aussi `duration_minutes`. Côté grille, `CourseCard.vue` mesure un pas
  (hauteur de la carte / nombre de pas), arrondit le déplacement du pointeur au pas, redessine la
  carte pendant le geste et n'émet qu'au relâchement (`resize`, en minutes). Les poignées sont des
  `mousedown` avec `preventDefault`, ce qui empêche le glisser-déposer HTML5 de la carte de partir.

Tests : `backend/tests/test_api.py` (liste complète, retrait-placement, refus d'un cours épinglé,
conflit restant annulé, échange, inversion des semaines, durée) ; `PlacementConflictDialog.test.ts`,
`CourseCard.resize.test.ts`, `CoursePopin.footer.test.ts`.

### O ter. Grilles par ressource : ordre choisi, en-têtes, ressource glissée

- **Une seule vérité** : les quatre listes de filtres (`timetable.ts::selected*Ids`). `resourceOrder`
  (clés « type:id ») ne fait que retenir l'ordre de choix : un `watch` sur les quatre listes ajoute
  les nouvelles clés à la fin et retire les absentes ; `TimetableGrid.vue::activeResources` trie
  par cet ordre. Le ciblage automatique (`applyAutoTarget`) pose l'ordre fixe classes, enseignants,
  salles, personnels.
- **Choix manuel** : la vue passe par `setResourceFilter` (plus de `v-model` direct sur les listes),
  et les en-têtes par `replaceResource` / `addResource` / `removeResource` / `bringResourceTo` ; tous
  coupent le ciblage automatique (`stopAutoTargetForManualChoice`, notification avec action
  « Réactiver » — `AppHost.notify` accepte désormais `{ action: { label, handler } }`, déjà géré par
  `stores/notifications.ts`).
- **Ressource glissée** : `SearchableMultiSelect` accepte `dragType` ; ses étiquettes posent alors
  `application/x-skolastix-resource` = « type:valeur » (`RESOURCE_DRAG_MIME`, par
  `startResourceDrag`), jamais `text/plain`,
  que les cases lisent comme l'identifiant d'un cours glissé. `GridContainer.vue` n'accepte le dépôt
  sur une grille ou sur la tuile que pour ce type ; `TimetableGrid.vue::onDragOver` ignore tout
  glisser qui n'est pas un cours (pas d'ombre portée). La Fiche T ne se cache plus quand le glisser
  part d'elle. Une relation possédée a la même option : `OwnedRelationField` accepte `dragType` et
  `dragField`, et glisse `ligne[dragField]`, pas l'id de la ligne — les besoins de salle de la fiche T
  glissent ainsi leur salle (`classroom_id`, salle ou groupe de salles, que les grilles affichent
  comme une salle) ; une ligne nouvelle ou sans valeur ne se glisse pas.

Tests : `GridContainer.resources.test.ts`, `OwnedRelationField.test.ts`.

**Créer en dessinant** : `TimetableGrid.vue` écoute `cell-mousedown` / `cell-mouseenter` de `BaseGrid`
(déjà émis pour le pinceau des vœux ; `GridContainer` ajoute la ressource de la grille en mise en
page « une grille par ressource »). Le `mousedown` est ignoré sur une carte, un bouton ou un champ,
sans le réglage, sans le droit de création (`fetchResourceAccess('courses').create`) ou sans
pointeur précis ; l'aperçu réutilise l'ombre portée du glisser-déposer (`dragOverCells`). Le
relâchement émet `createCourseAt` ; `timetable.ts::startCourseCreation` prépare les valeurs proposées
et `QuickCourseDialog.vue` les fait compléter ; `createAndPlaceCourse` crée le cours non placé
(`POST /api/generic/courses`) puis appelle `onMoveCourse`, donc la fenêtre de conflit le cas échéant.
Tests : `QuickCourseDialog.test.ts`.

**Filtre « Élèves »** : `GET /api/timetable/students/{id}/timetable` (droit de lecture des cours,
élève lu par l'ORM, donc ses droits) renvoie l'élève (nom, classe, groupes), la date retenue et les
morceaux de `student_timetable.fragment_rows` — créneau de début, durée, semaines, partiel — à la
date de `timetable_date` (aujourd'hui, ou le début de la plus ancienne période). L'impression
(`reports/timetable.py::_student_pages_for`) prend la même date et les mêmes morceaux posés sur la
grille (`placed_fragments`) : les deux ne divergent pas. Côté
écran, l'élève est un cinquième type de ressource (`timetable.ts::RESOURCE_LISTS.student`), donc
ordre, en-têtes de grille et ◀ ▶ viennent seuls ; `studentTimetables` est rechargé à chaque
changement de la signature des cours (id, créneau, durée, semaine) et `studentCourses` en fait des
copies de cours marquées `student_piece` (`types/index.ts`). `TimetableGrid.vue::displayedItems`
les ajoute aux cours affichés, `belongsTo` range un morceau dans la seule grille de son élève, et
les chevauchements sont calculés par clé de morceau (deux morceaux d'un même cours). Le sélecteur
réutilise `ResourceFilterPicker` avec l'option `group` (en-têtes par classe, recherche sur le
groupe). Le bandeau passe par l'emplacement `banner` de `GridContainer`. Tests :
`test_student_course_adjustment.py::TestGrilleDeLEleve`, `test_api.py::test_student_timetable_for_the_viewer`,
`ResourceFilterPicker.test.ts`, `CourseCard.resize.test.ts`.

**Annuler un geste** : chaque geste de `timetable.ts` note avant l'appel la place des cours touchés
(`snapshotPlaces` : créneau, semaine, durée) et passe à `refreshScoreAndNotify` (ou à `notify`) une
`UndoEntry` ; `offerUndo` en fait le bouton « Annuler » de la notification et la mémorise dans
`lastUndo`, que Ctrl+Z (`TimetableView.vue`) rejoue par `undoLast` ; celle-ci ferme la notification du
geste (`notify` renvoie son identifiant, `AppHost.dismissNotification` la retire). Rendre une place passe par
`POST /api/timetable/courses/restore-places` : tous les cours sont retirés, reçoivent semaine et
durée, puis sont reposés, en une transaction (un échange s'annule sans chevauchement
intermédiaire ; conflit : 409, rien n'est enregistré). Duplication et création s'annulent par
`deleteGenericItems`. Tests : `timetable.undo.test.ts`, `test_api.py::test_restore_places_*`.

### P. Layout à Onglets Générique (`notebook`/`page`, façon Odoo)

**Le besoin** : le formulaire Enseignant, largement enrichi (état civil, coordonnées, dossier administratif...), ne tient plus dans un unique formulaire à défilement — il faut un découpage en onglets, entièrement piloté par `ui.json` comme tout le reste du moteur de formulaire générique, sans composant Vue dédié à écrire pour chaque nouveau formulaire à onglets.

**Déclaration** : deux nouveaux types de `LayoutElement` (`GenericForm.vue`), au même niveau que `field`/`group`/`separator`/`newline` — un `notebook` contient une liste de `page`, chaque `page` porte un `string` (libellé de l'onglet) et une liste `children` d'éléments de layout **quelconques** :
```json
{
  "type": "notebook",
  "children": [
    { "type": "page", "string": "État civil", "children": [ { "type": "group", "children": [...] } ] },
    { "type": "page", "string": "Dossier administratif", "children": [ ... ] }
  ]
}
```
`parseLayoutElement()` traite `notebook`/`page` avec exactement la même récursion générique que `group` (parse chaque enfant quel que soit son type) — l'imbrication est donc native et non un cas spécial à coder : un `group` dans une `page`, ou un `notebook` dans un `group`, fonctionnent sans code supplémentaire.

**Rendu (`NotebookLayout`, `GenericForm.vue`)** : contrairement à `group`, qui délègue directement à une instance imbriquée de `FormLayoutGrid` (un composant fonctionnel `h()` sans état propre, partagé par tous les éléments d'un même rendu), un notebook a besoin d'un état local réactif — l'onglet actif — impossible à porter dans `FormLayoutGrid` elle-même. D'où un composant dédié avec son propre `setup()`/`ref()` (`activeIndex`), qui rend une barre d'onglets (boutons) puis délègue le rendu de la **seule page active** à une instance imbriquée de `FormLayoutGrid` (même mécanisme de délégation que `group`).

**Limite assumée** : seule la page active est présente dans le DOM — les validations `requiredExpr` de champs situés dans un onglet jamais ouvert ne s'exécutent donc pas visuellement avant sa première ouverture. Accepté pour cette itération (aucun formulaire du projet ne cache un champ obligatoire dans un onglet secondaire) plutôt que de construire une validation cross-onglets non demandée.

**Panneau de module dans un onglet (`type: "panel"`).** Un onglet peut afficher, à la place de
champs, un **panneau fourni par un module frontend** (voir § 28.J), typiquement seul dans sa page —
ex. la grille de vœux dans l'onglet « Contraintes fixes » de la fiche Enseignant
(`timetable_base/ui.json`) :

```json
{"id": "teachers_preference_grid", "type": "panel", "component": "PreferenceGrid",
 "placeholderText": "Enregistrez d'abord l'enseignant pour saisir ses vœux horaires.",
 "gridConfig": {"hideSelectors": true}}
```

Même onglet dans les fiches Classe, Salle, Personnel non enseignant et Cours. Pour le cours
(`courses_preference_grid`), la grille masque aussi les sélecteurs de semaine et de période
(`hideWeekSelector`, `hidePeriodSelector`) : un vœu de cours vaut pour l'année et pour toutes les
semaines (garde-fou modèle : `ResourcePreference._validate_course_preference_scope`). Il remplace
l'ancien écran « Cours › Vœux », retiré (2026-12-23) ; la liste des cours est passée en
consultation (40 %, `editableInline: false`), l'édition se fait dans la fiche (60 %).

Même définition qu'un panneau d'écran (`component`, et les réglages du composant comme
`gridConfig`), rendue par `ModulePanel` comme tout panneau de module. Le nœud n'est adossé à aucun
champ : `FormLayoutGrid` ajoute à la définition un `context: {resourceKey, recordIds}` — la
ressource du formulaire et l'enregistrement **ouvert** (tous ceux d'une édition groupée, même source
que l'impression, `resolvePrintIds`). Contexte explicite plutôt que la sélection de l'écran, que le
panneau lit quand il est posé à côté d'une liste : un formulaire peut être ouvert ailleurs (popin,
assistant) que dans un écran liste + formulaire, où la ligne sélectionnée n'est pas l'enregistrement
affiché. Un panneau qui veut servir aux deux usages lit `panel.context` en priorité
(`PreferenceView.vue`). Sans enregistrement à suivre (création), le nœud affiche `placeholderText`
(ou un message générique) au lieu du panneau. Un nœud sans `component` est ignoré. Testé dans
`GenericForm.panel.test.ts`. Un onglet qui ne contient que des panneaux est rendu sans marge
(`.form-notebook--panel-page`) : le panneau occupe tout l'espace entre la barre d'onglets et les
boutons du formulaire, d'un bord à l'autre, et c'est lui qui défile, pas le formulaire. Un ou deux
blocs pleine largeur au-dessus des onglets (bandeau de la fiche Élève) gardent leur hauteur : la
place libre va à la rangée des onglets (`grid-template-rows: auto … minmax(0, 1fr)`, choisi par
`:has(> .form-notebook--panel-page:nth-child(n))`).

**Grille du visualiseur dans une fiche (`TimetableGrid`, onglet « Emploi du temps »).** Même
mécanisme, avec le panneau du visualiseur (spec.md, Grille temporelle § 12) :

```json
{"id": "teachers_timetable_grid", "type": "panel", "component": "TimetableGrid",
 "placeholderText": "Enregistrez d'abord l'enseignant pour voir son emploi du temps."}
```

Fiches Enseignant, Personnel, Classe, Groupe, Salle et Élève. La difficulté est l'état du
visualiseur : ses filtres (`selectedTeacherIds`…, `resourceOrder`, semaine, période) sont des refs
au niveau du module (`timetable.ts`), partagées. `TimetableView.vue` lit donc `panel.context` et,
s'il est là, passe à `TimetableGrid` **une sélection locale** (la seule ressource de la fiche,
`useFormResourceSelection`), une semaine `W`, une seule grille (`layoutMode: 'merged'`), le
ciblage automatique coupé, et **ignore** les événements de filtre : rien n'écrit dans l'état
partagé. Les données (cours, créneaux) et les gestes (`onMoveCourse`, `undoLast`, fenêtres de
conflit et de création…) restent ceux du module, seule source de vérité ; la sélection de cours
(`gridStore.selectedCourseIds`) aussi, d'où la fiche T, couche globale, au-dessus de la fiche.
`TimetableGrid` reçoit `hideFilterBar` (relayé à `GridContainer`, qui ne rend pas
`GridFilterBar`) et `limitPanelToSelection` (le volet ne garde que les cours non placés qui
correspondent à la sélection, même test que l'affichage, `matchesSelection`). Le groupe
(`selectedGroupIds`, cours dont `group_ids` contient le groupe) n'existe que dans la fiche : le
visualiseur n'a pas de filtre « Groupes ». L'emploi du temps effectif d'un élève est calculé par
`useStudentTimetables(ids)` (`studentTimetables.ts`), que le visualiseur appelle sur son filtre
« Élèves » partagé et la fiche sur son élève ; ses `watch` vivent avec la fiche.

**Mise en évidence des réglages actifs (`highlightActive`).** Un groupe ou un onglet qui déclare
`"highlightActive": true` distingue ses champs « actifs » — dont la valeur n'est pas neutre — des
autres : libellé en couleur d'accent avec un liseré pour les premiers (`.form-field--active`), les
seconds estompés mais modifiables (`.form-field--inactive`). Neutre : vide, `null`, `false`, liste
vide, plus les `formConfig.neutralValues` du formulaire (ex. `["NONE", 0]` pour une liste « Aucun »
ou un nombre à zéro) — rien n'est écrit en dur pour un écran. L'option est héritée par les groupes
imbriqués et suit la saisie en direct (évaluée sur le modèle en cours d'édition, `isActiveValue`).
Un onglet affiche le nombre de ses réglages actifs (`countActiveFields`, badge
`.form-notebook-tab-count`) et, pour un notebook dont des onglets utilisent l'option, l'ouverture
d'un autre enregistrement affiche le premier onglet qui porte un réglage actif. Usage : la fiche des
contraintes 2 à 2, un onglet par type de règle (Incompatibilités, Succession, Horaires max., Ordre),
sous la Nature et « Cible et périmètre ». Testé dans `GenericForm.highlight.test.ts`.

### Q. Champ Binaire Générique (`type: "binary"`) et Widget `image`

**Le besoin** : porter n'importe quel fichier (photo d'un enseignant, à terme tout autre document) sans dupliquer un mécanisme de stockage par champ, tout en offrant un aperçu visuel dédié pour les images sans que ce soit le comportement par défaut de tout champ binaire.

**Forme de la valeur** : un objet JSON `{filename, mime_type, data_base64}`, stocké dans une colonne `JSON` (même type déjà utilisé pour `Course.underventilated_resource_ids`, fonctionne nativement sur SQLite comme Postgres) — nécessaire pour porter un vrai nom de fichier et type MIME, pas seulement des octets bruts. `info={"type": "binary"}` sur la colonne suffit : le pipeline générique (`make_pydantic_model`, `generic.py`) propage `type` en `ui_type` exactement comme n'importe quel autre type de champ, sans code spécifique.

**Deux niveaux de widget** :
- **Par défaut** (`type === 'binary'` sans `widget` déclaré, `BinaryFileField.vue`) : bouton **Parcourir…**, nom de fichier / état, puis boutons Télécharger / Effacer (upload via `<input type="file">` + `FileReader`, remplace la valeur existante). L'ordre n'est pas arbitraire : « Parcourir… » est la seule action toujours disponible, et la seule qui ait un sens sur un champ vide — elle est donc placée en tête et nommée en toutes lettres, là où une icône seule se faisait rejeter à l'extrême droite par le `flex: 1` du nom de fichier. Télécharger reste offert en lecture seule (consulter n'est pas modifier), Parcourir et Effacer non. Câblé comme branche native de `FormLayoutGrid` (au même niveau que `text`/`date`/`color`...), pas via le registre de widgets — c'est le comportement de **tout** champ binaire qui ne demande rien de plus.
- **Spécialisé** (`info={"widget": "image"}`, `ImageField.vue`) : ajoute un aperçu `<img>` au-dessus des mêmes actions Télécharger/Effacer/Parcourir, en réutilisant `BinaryFileField.vue` tel quel plutôt que de dupliquer sa logique. Enregistré dans `widgets/registry.ts` (`contexts: ['form']` uniquement), donc pris en priorité par le `getWidgetForContext(elem.widget, 'form')` déjà vérifié en premier dans `FormLayoutGrid` — aucune réorganisation du `if/else if` existant.

**`GenericList.vue`** : un champ `type === 'binary'` (avec ou sans `widget: "image"`) n'affiche **jamais** le contenu du fichier dans une cellule de liste — seulement un badge de présence (« 📎 Fichier » / « — »), sur le modèle du résumé compact déjà en place pour `type === 'json'`. Le registre de widgets exclut délibérément `'list'` des `contexts` de l'entrée `image`, pour qu'`ImageField` ne puisse jamais s'y substituer par accident (même précaution que celle déjà documentée pour `many2many_ordered_list`, voir en tête de `registry.ts`).

**Ce que ça garantit** : un futur champ "pièce jointe" quelconque (PDF, tableur...) réutilise `type: "binary"` sans rien écrire de nouveau ; seul un besoin d'aperçu visuel spécifique justifierait un nouveau widget dans le registre, sur le modèle d'`ImageField.vue`.

**Capture par la webcam (`WebcamCaptureModal.vue`)** — le widget `image` propose, à côté de
« Parcourir… », un bouton **📷 Photo** qui ouvre la webcam et produit directement une **photo
d'identité**, pas une capture brute à recadrer ensuite :

- **Format** : 35 × 45 mm (norme ISO/IEC 19794-5, reprise pour les titres d'identité français et
  européens), soit un ratio largeur/hauteur de 35/45 et une image de 350 × 450 px — 250 dpi à la
  taille réelle, largement au-delà d'une impression de trombinoscope, pour quelques dizaines de Ko
  de JPEG. Paramétrable sans code par `widgetParams` : `photoRatio` et `photoWidth`.
- **Gabarit** : une ellipse de placement du visage, l'extérieur assombri par un masque SVG, et deux
  repères marquant le sommet du crâne et le menton. Ces repères ne sont pas décoratifs : c'est la
  hauteur du visage (32 à 36 mm sur 45) qui fait accepter ou refuser une photo au guichet, autant
  que son centrage.
- **Le cadre affiché EST la découpe** : la scène porte le ratio cible en CSS et la vidéo la remplit
  en `cover`, ce qui est la traduction visuelle exacte de `computeCropRect` (plus grand rectangle au
  bon ratio, centré). Les deux doivent le rester — sinon l'utilisateur cadre son visage sur un
  repère qui ment. Cette géométrie est isolée dans `photoCrop.ts`, une fonction pure testée
  (`photoCrop.test.ts`), précisément parce que c'est la seule partie qui puisse être fausse en
  silence : un `<video>` ne se teste pas en jsdom.
- **Aucun effet miroir**, ni au cadrage ni à la capture. L'inversion horizontale de l'aperçu est
  pourtant l'usage courant (on se cadre plus naturellement en se voyant comme dans une glace), et
  c'était le premier choix — retiré après essai réel : `drawImage` lit les pixels du flux et ignore
  toute transformation CSS, la photo n'est donc jamais inversée. L'image « sautait » au moment du
  déclenchement, ce que l'utilisateur lit comme un défaut plutôt que comme un choix. Cadrage et
  résultat sont désormais identiques. ⚠️ Ne pas réintroduire le miroir sur la vidéo seule : une
  photo d'identité inversée est non conforme, et tout texte à l'image y serait illisible.
- **Contrôle avant validation** : la photo prise s'affiche, avec *Reprendre* / *Utiliser cette
  photo*. Le flux est coupé dès la capture et à la fermeture — un flux laissé ouvert garde la webcam
  allumée, témoin lumineux compris.
- ⚠️ **`getUserMedia` exige un contexte sécurisé** (https, ou `localhost` en développement) : sur une
  instance servie en http clair, le navigateur ne l'expose pas du tout. Le message d'erreur le dit
  explicitement et renvoie vers « Parcourir… », plutôt que de laisser un bouton sans effet. Une
  raison de plus de terminer le HTTPS en production (§20.C).

**Aperçu au ratio réel de l'image stockée** — l'aperçu prend ses proportions de l'image chargée
(`naturalWidth`/`naturalHeight`), pas d'un format supposé : une photo d'identité s'affiche en 35/45,
une image panoramique en panoramique. Deux pièges, tous deux invisibles à la relecture et trouvés en
mesurant la boîte rendue dans le navigateur :

1. le conteneur est un flex en colonne, dont l'`align-items: stretch` par défaut impose sa pleine
   largeur à l'image et écrase le `width: auto` (boîte au ratio 2,03 pour une image à 0,78) — d'où
   `align-self: flex-start` ;
2. une `height` fixe convient à une photo plus haute que large, mais donne une boîte au ratio 2,03
   pour une image au ratio 4 dès que `max-width` s'applique — d'où **deux plafonds**
   (`max-height`/`max-width`) et aucune dimension imposée.

`object-fit: contain` reste en filet de sécurité : mieux vaut une bande vide qu'un visage rogné —
mais il masquait justement le défaut, l'image n'étant jamais déformée, seulement flottante au milieu
de sa boîte.

### R bis. Feuille « liste + formulaire » : sélection d'une ligne et sort du formulaire après création

Deux défauts distincts, découverts par l'usage sur la fiche Enseignant et qui se combinaient en un
symptôme unique et très déroutant : *« j'ouvre une fiche, je modifie un champ, j'enregistre, on me
dit que c'est réussi, mes champs se vident, et rien n'a été enregistré »*. En réalité un
enregistrement **était** créé — un nouveau, à chaque fois.

**1. `disableEditModal` empêchait aussi le remplissage du formulaire.** Le drapeau (`ui.json`,
`listConfig`) veut dire « ne pas OUVRIR LA POPIN d'édition au clic sur une ligne ». Il était lu dans
`App.vue::onSelectionChangeGeneric` comme « ne rien faire du tout » : sur une feuille liste +
formulaire (enseignants, classes, salles…), sélectionner une ligne laissait le formulaire **vierge**.
Le formulaire vierge signifie « nouvel enregistrement » : « Enregistrer » CRÉAIT donc, au lieu de
mettre à jour la fiche qu'on croyait modifier. La condition tient compte du mode inline
(`isInlineMode.value || !isEditModalDisabled.value`) — sans risque de popin intempestive,
`onEditGeneric` ne l'ouvrant lui-même que hors mode inline.

⚠️ **Le défaut était intermittent**, ce qui l'a rendu difficile à cerner : le `computed`
`isEditModalDisabled` retombe sur `false` tant qu'`activeLeaf` n'est pas résolu. Quand la liste
gagnait la course contre le chargement des menus, la sélection restaurée depuis l'URL remplissait
correctement le formulaire — le comportement CORRECT n'arrivait que par accident, et un rechargement
suffisait à changer le résultat.

**2. Après une création, le formulaire était vidé.** `onSubmitGeneric` traitait la création comme
si elle avait toujours lieu dans une popin (fermer, vider, sortir du mode édition). En mode inline,
l'utilisateur voyait une notification de succès ET tous ses champs disparaître — ce qui se lit comme
un échec — et le clic suivant sur « Enregistrer » aurait créé un SECOND enregistrement. La fiche
reste désormais sur l'enregistrement créé et passe en modification, symétriquement à la branche
« mise à jour », en repartant de la réponse du serveur (jamais du payload soumis : la création
calcule des valeurs par défaut et des champs dérivés que seule cette réponse porte).

**Ce que ça dit du reste du code** : ces deux branches sont écrites pour le cas « popin », et le mode
inline y est traité en exception. Toute évolution de `onSubmitGeneric`/`onSelectionChangeGeneric`
doit se demander explicitement ce que devient le formulaire inline — c'est là que se logent les
régressions silencieuses, aucune erreur n'étant levée quand il reste simplement vide.

### R. Cascade entre Champs FK d'un Même Formulaire : Pré-remplissage (`@onchange` + session BDD) et Filtrage d'Options (`dynamicOptionsFilter`, à la Odoo)

**Le besoin** : sur le formulaire Enseignant, saisir un code postal doit filtrer la liste déroulante des villes à celles qui le portent, et sélectionner une ville doit pré-remplir automatiquement le pays — deux besoins de cascade entre champs FK d'un même formulaire, jamais rencontrés jusqu'ici dans le moteur générique, et à traiter différemment : le premier filtre une **liste d'options**, le second pré-remplit une **valeur**.

**Pré-remplissage : `@onchange` étendu avec une session BDD, symétrique à `default_get` (§15.I)**

**Le blocage initial** : `process_onchange` (`base.py`) instancie le modèle **en mémoire**, sans jamais l'ajouter à une session (`instance = cls()`, pas de `db.add()`). Une méthode `@onchange("address_city_id")` qui tente de lire `self.address_city.country_id` échoue donc silencieusement : SQLAlchemy ne peut résoudre une relation ORM sur un objet jamais rattaché à une session, elle reste vide. Une première version a contourné ce blocage entièrement côté frontend (copie du `rawData` déjà chargé dans `fkOptionsCache`) — **rejetée** : limitée à une simple copie de champ, sans possibilité d'y mettre une vraie logique métier (condition, calcul, recherche sur plusieurs sauts), et redondante avec un mécanisme qui existe déjà côté modèle.

**Solution retenue** : donner à `@onchange` un accès BDD en lecture, exactement comme `default_get(cls, db, context)` (§15.I) et `@constrains(self, db)` — c'est d'ailleurs ainsi qu'Odoo procède nativement (un `onchange` y dispose toujours d'un environnement complet, donc `self.city_id.country_id` s'y résout sans effort ; la restriction n'existait que dans cette réimplémentation simplifiée).
- `process_onchange(cls, db, vals, field_name)` (`base.py`) : reçoit désormais `db`, injecté aux méthodes `@onchange` selon le **nom** de leurs paramètres (pas leur position) — un paramètre nommé `db` reçoit la session, tout autre nom reçoit `field_name` (compatibilité avec l'unique méthode existante prenant un paramètre, `changed_field`). L'instance de brouillon reste transitoire (aucune écriture possible dessus) ; `db` sert uniquement à lire d'AUTRES enregistrements déjà persistés.
- `make_onchange_endpoint` (`generic.py`) : ajoute `db: Session = Depends(get_db)`, comme tous les autres endpoints génériques — l'ancien commentaire ("pas besoin de session pour l'évaluation d'un brouillon") ne vaut donc plus que pour les `@onchange` qui n'en demandent pas.
- Exemple (`Teacher._onchange_address_city`) :
  ```python
  @onchange("address_city_id")
  def _onchange_address_city(self, db: Session):
      if not self.address_city_id:
          self.address_country_id = None
          return
      city = db.query(RefCity).filter(RefCity.id == self.address_city_id).first()
      self.address_country_id = city.country_id if city else None
  ```
  Aucune configuration `ui.json` requise côté frontend : le mécanisme `@onchange` générique déjà en place (`GenericForm.vue`, `watch(localModel, ...)` → `POST .../onchange`) prend le relais automatiquement, comme pour tout autre onchange existant.

**Filtrage d'options : `dynamicOptionsFilter`, requête serveur à chaque frappe (attribut `domain` d'Odoo)**

Filtrer une **liste d'options** est un problème différent, qu'`@onchange`/`process_onchange` ne peut fondamentalement pas couvrir : il ne renvoie que des diffs de valeurs de colonnes, jamais une liste d'options alternative pour un autre champ. Dans Odoo, ce besoin passe par l'attribut `domain` d'un champ many2one, évalué dynamiquement contre les autres valeurs du formulaire — et **surtout**, Odoo ne précharge jamais toute la table cible en mémoire pour la filtrer côté client : chaque changement du champ source déclenche une vraie recherche serveur filtrée (`name_search`).

**Solution retenue, alignée sur ce fonctionnement et portée par les widgets standards (pas un nouveau composant)** — deux versions intermédiaires ont été **rejetées** en cours de route : la première filtrait côté client sur `fkOptionsCache` déjà chargé en entier (contraire à la pratique Odoo, non scalable) ; la seconde déplaçait la requête serveur dans un widget wrapper dédié (`DynamicFilteredSelect.vue`), réservé au seul cas many2one — rejetée à son tour ("le filtrage dynamique est une fonction qui doit exister dans le widget many2one et many2many standards") au profit d'une capacité portée nativement par `SearchableSelect.vue` **et** `SearchableMultiSelect.vue` eux-mêmes, réutilisables partout où un champ FK (simple ou multiple) en a besoin :
- `dynamicOptionsFilter: { sourceField, filterQueryParam }` (déclaré sur le `LayoutElement` d'un champ FK dans `ui.json`, ex: `address_city_id` avec `{"sourceField": "address_zipcode", "filterQueryParam": "zip_code"}`) — traduit dans `FormLayoutGrid` (`GenericForm.vue`) en une prop `dynamicSource: { resource, filterQueryParam, filterValue }` transmise à `SearchableSelect`/`SearchableMultiSelect`.
- **`SearchableSelect.vue`/`SearchableMultiSelect.vue`** : nouvelle prop optionnelle `dynamicSource`, `undefined` pour tout champ FK qui n'en déclare pas (comportement strictement inchangé, c'est la quasi-totalité des champs FK du projet). Quand elle est fournie, un `watch` (débounce 300ms) sur `dynamicSource.filterValue` déclenche `fetchGenericList(resource, 0, 50, undefined, {[filterQueryParam]: filterValue})` — l'endpoint liste générique accepte déjà nativement un filtre par n'importe quelle colonne via ses query params (`generic.py`, `CRUDMixin._apply_domain`), donc **aucun changement backend** n'a été nécessaire pour ce mécanisme. Les options actives (`activeOptions`, computed) basculent alors du prop `options` statique vers ce résultat dynamique — toute la logique interne existante (recherche texte, scroll virtuel, sélection) continue d'opérer sur `activeOptions` sans distinction entre les deux modes.
- **Valeur(s) déjà sélectionnée(s) toujours visible(s)** : si l'enregistrement en cours d'édition référence une valeur qui ne correspond plus au filtre courant (ex: le CP vient de changer), elle est réinjectée dans la liste dynamique depuis `props.options` (la liste préchargée classique, déjà transmise par l'appelant comme pour tout champ FK — réutilisée ici uniquement comme repli) — sans quoi le champ afficherait vide pour une valeur pourtant bien enregistrée.
- **Second filtre optionnel, `recordIdQueryParam`** (ajouté pour le wizard de composition de cours, voir §15.M point 4bis) : `dynamicOptionsFilter` ne portait jusqu'ici qu'un seul filtre, dérivé d'un champ frère (`sourceField`). Certaines ressources virtuelles ont besoin d'un second filtre statique — l'enregistrement en cours d'édition lui-même, pas un champ du formulaire (ex: `composition_mode_options` a besoin à la fois du mapping ET du `course_id` en décomposition). `dynamicOptionsFilter.recordIdQueryParam`, quand présent, ajoute `widgetParams.recordId` (déjà injecté par `GenericWizard.vue` pour tout champ d'étape) comme second paramètre de la requête filtrée — rétrocompatible, absent pour tout champ existant qui ne le déclare pas.

### S. URLs Profondes (Deep-Linking) — Navigation et Sélection Reflétées dans l'URL

**Le besoin** : copier l'URL courante, la coller dans un nouvel onglet, et retomber exactement au même endroit — même menu déplié, même feuille active, mêmes lignes cochées dans le panneau maître. Avant ce mécanisme, l'URL restait toujours `/` : toute la navigation (arbre du menu, feuille active, sélection) était un état 100% en mémoire, perdu au moindre rechargement.

**Solution retenue : synchronisation `history.pushState`/`popstate` à la main, sans `vue-router`** — l'application est une coquille unique (un seul vrai "écran", toute la navigation étant déjà un état réactif interne côté `NotebooksTree.vue`/`App.vue`), donc synchroniser cet état existant avec l'URL est plus simple qu'introduire une route catch-all avec une nouvelle dépendance. Le serveur de dev Vite (`appType` par défaut `spa`) sert déjà `index.html` pour n'importe quel chemin non-`/api` — aucun changement d'infrastructure nécessaire pour qu'une URL du type `/ressources_root/subjects_setting/subjects_constraints_tab?id=1,3,8` fonctionne au premier chargement.

**Forme de l'URL** : le chemin est la suite des `id` `ui.json` de la racine jusqu'à la feuille active (autant de segments que de niveaux jusqu'à cette feuille, sans limite de profondeur) ; `?id=1,3,8` porte la sélection courante du panneau **maître** (`GenericList` principal de la feuille) — pas la sélection du panneau détail maître/détail (§15.E), ni la sélection de cours du Visualiseur (`gridStore`), ni le popin de cellule `GenericPivot` : ces trois-là restent hors périmètre.

**Mécanisme, par fichier** :
- `frontend/src/services/urlState.ts` (nouveau) : fonctions pures (`parseLocationPath`, `parseLocationIds`, `buildUrl`, `syncUrl`) — aucune dépendance Vue, juste de la lecture/écriture de `window.location`/`window.history`.
- `NotebooksTree.vue` : nouvelle prop `initialPath?: string[]`, **surveillée en continu** (pas juste lue au montage, pour permettre un retour navigateur ultérieur) ; `menuTree.ts::findLocation()` résout un chemin en parcourant l'arbre déjà chargé, à toute profondeur (voir « Menu latéral récursif » ci-dessous) ; `onMounted` l'utilise à la place du comportement historique "toujours sélectionner la première feuille" si le chemin est fourni et valide (repli intact sinon) ; `selectLeaf(leaf, ancestors)` émet `change-leaf(leaf, pathIds)` — le chemin vient des ancêtres déjà connus de l'entrée cliquée, aucune résolution d'ancêtres à écrire ailleurs.
- `GenericList.vue` : nouvelle prop `initialSelectedIds?: (string|number)[]`, appliquée **une seule fois par chargement de ressource** (flag `hasAppliedInitialSelection`, réarmé au changement de `title`) dès que `items` se peuple — en respectant `listConfig.allowMultiSelect` (une vue à sélection unique ne garde que le premier id valide, comme un clic simple). Le `watch(selectedIds)` déjà existant émet alors `selection-change` normalement : **toute la chaîne avale (panneau détail maître/détail, `PreferenceGrid`, formulaire) réagit sans modification**, exactement comme pour un clic utilisateur — aucun état parallèle à maintenir.
- `App.vue` : lit l'URL une fois au montage (`urlPathIds`/`urlSelectedIds`), les passe en props ; `onLeafChange(leaf, pathIds)` alimente `currentPathIds` ; **un seul point de synchronisation**, `watch([currentPathIds, selectedParentIds], ...)`, décide `pushState` (le chemin a changé, vraie navigation) vs `replaceState` (seule la sélection a changé) — le bouton Précédent du navigateur navigue ainsi entre feuilles visitées, jamais entre chaque clic de ligne individuel. Un écouteur `popstate` ré-assigne `urlPathIds`/`urlSelectedIds`, rejoué automatiquement par les `watch` déjà en place côté `NotebooksTree`/`GenericList`.

**Piège d'ordonnancement résolu (`awaitingSelectionRestore`)** : la restauration de sélection est asynchrone (`GenericList` l'applique après chargement de `items`), alors que `onLeafChange` remet toujours `selectedParentIds` à `[]` de façon synchrone en premier — sans garde, le tout premier déclenchement du watcher de synchronisation écrirait une URL sans `id` et effacerait ceux collés par l'utilisateur avant même qu'ils aient eu la chance d'être appliqués. Un flag armé à chaque restauration déclenchée (montage, ou après un `popstate`) absorbe exactement un déclenchement transitoire ; si la restauration échoue (ids invalides), l'URL se nettoie au déclenchement suivant plutôt que de rester bloquée dans un état incohérent.

**Piège d'ordonnancement résolu (état de liste restauré puis perdu, 28 décembre 2026)** : au
premier chargement d'une ressource, `GenericList` est montée une première fois **avant** que sa
requête ne démarre, puis démontée sous le spinner (`genericLoading`, qui suit `isLoading`) et
remontée à l'arrivée des données. `App.vue` vidait `urlListState` (domaine, regroupement, tri,
pagination) dès `@initial-list-state-applied`, donc dès la première instance : la seconde repartait
sans, et un lien profond `?domain=…` n'était appliqué que si le hasard du minutage évitait ce
remontage (constaté avec le lien « Voir les cours » de l'encart des assistants de calcul). Deux
corrections :
- **plus de double montage** : le spinner suit `isPending` (aucune donnée en cache pour la clé) dès
  que l'onglet admin est actif, et non plus `isLoading`, qui ne devient vrai qu'une fois la requête
  partie, au tick suivant son activation. La liste n'est montée qu'une fois, avec ses données ;
- **garde-fou pour toute autre remontée** : l'état est gardé tant qu'on reste sur l'écran (feuille +
  ressource) où il a été appliqué (`onInitialListStateApplied`, `urlListStateScreen`), suit ensuite
  la saisie (`onListStateChange`), pour qu'une liste remontée reprenne l'état courant, et n'est
  vidé qu'au changement d'écran.

**Validation d'unicité des IDs (`backend/app/core/api/ui_endpoints.py::validate_menu_ids`)** : la résolution d'un chemin d'URL suppose qu'à un niveau donné de l'arbre, deux nœuds frères ne partagent jamais le même `id`. Vérifié à chaque appel de `GET /api/ui/menus` (parcours récursif niveau par niveau) — une violation lève une erreur HTTP claire plutôt que de laisser un `ui.json` cassé produire une résolution d'URL ambiguë en silence. Testé (`backend/tests/test_ui_json.py`) à la fois sur des arbres synthétiques et sur le `ui.json` réel du projet.

#### Menu latéral récursif

*Depuis le 2026-12-24.* Le menu n'a pas de profondeur maximale : une rubrique (`children`) contient des
écrans ou d'autres rubriques, à n'importe quel niveau. Le serveur parcourait déjà l'arbre
récursivement (assemblage des `ui.json` § 28.B, `validate_menu_ids`, `filter_menu_for_user` § 18.H,
`services/screens.ts`) ; seul l'affichage était écrit pour trois niveaux fixes (gabarit `l1`/`l2`/`l3`
copié-collé, paramètres `parent`/`grandParent`, plafonds de hauteur de 800 et 1 500 px), si bien qu'un
quatrième niveau déclaré dans un `ui.json` passait la validation puis n'apparaissait nulle part.

- `components/menuTree.ts` : type `NotebookNode`, fonctions pures de parcours — `findLocation(roots,
  path)` (chemin d'ids → écran et ses ancêtres), `firstLeaf(node)`, `pathIds(location)` — et le
  contexte injecté dans les branches (`MENU_TREE_KEY`). **Un chemin qui s'arrête sur une rubrique mène
  à son premier écran** : une rubrique n'a pas de contenu propre (avant, `/settings_root/referentiels_root`
  affichait une page vide).
- `components/MenuBranch.vue` : les entrées d'une rubrique ; une sous-rubrique se rend par ce même
  composant, à la profondeur suivante. Deux présentations, `tree` (menu déplié : sous-rubriques
  dépliables, `aria-expanded`, Entrée et Espace) et `popup` (fenêtre du menu replié : sous-rubriques en
  intertitres toujours ouverts). Le retrait croît de 16 px par niveau (10 px dans la fenêtre), la puce
  le suit (point sous une racine, tiret plus bas).
- `components/MenuCollapse.vue` : le contenu dépliable d'une rubrique, à tous les niveaux. Il prend sa
  hauteur réelle (`grid-template-rows: 0fr → 1fr`, plus de `max-height` fixe qui couperait une longue
  rubrique) et devient `inert` replié : ni focus clavier ni lecteur d'écran sur des entrées invisibles.
- `NotebooksTree.vue` ne garde que les racines (pastille de teinte, infobulle, fenêtre en mode rail),
  l'état (`openGroupIds`, un seul ensemble d'ids pour tous les niveaux) et la sélection : `selectLeaf`
  replie les autres racines, déplie les ancêtres de l'écran et construit le fil d'Ariane de tous ses
  ancêtres.
- Les scripts de captures (`frontend/scripts/doc-screenshots/lib.mjs::openTreePath`,
  `user_doc/demo_video/generate_demo_edgetts.py::open_tree_path`) suivent un chemin de libellés de
  toute longueur, par les classes `.menu-row`, `.menu-group` et `.menu-leaf`.

Testé par `components/MenuBranch.test.ts` sur un arbre à quatre niveaux (résolution, rubrique →
premier écran, liens, dépliage, retrait, fenêtre du menu replié).

### T. Mode Exclusif et Jeton d'Écriture — Concurrence entre une Résolution Automatique et les Écritures Utilisateur

> **Mis à jour le 2026-12-18 (§9.J).** La même ligne `exclusive_mode_state` porte aussi l'état du travail de fond qui tient le verrou (colonnes `job_*` : demandé, en cours, au repos, et son issue). `enter_exclusive_mode` est devenu `claim_job`, qui passe la demande « en cours » et pose le verrou dans le même `UPDATE` ; la levée du verrou résiduel au démarrage a quitté `main.py` pour la reprise de l'exécuteur des calculs. Le reste de cette section est inchangé.
>
> **Mis à jour le 2026-12-29 (§9.K).** Le calcul fait dans le navigateur prend le même verrou, avec un bail (colonnes `lease_*`, `last_lease_*`) à expiration paresseuse. Le garde-fou `before_flush` lit aussi le bail : une écriture sur un bail échu reçoit 409 `SOLVE_LEASE_STALE` (`StaleSolveLeaseError`), et le reprend si l'utilisateur confirme (`take_over_stale_solve`).

**Le besoin** : pendant qu'une résolution automatique tourne (`solver_orchestration.py::_run_job_phases`, potentiellement plusieurs minutes), un utilisateur peut modifier des données que le solveur est en train d'exploiter (ex: les contraintes d'un enseignant), ou voir sa propre écriture silencieusement écrasée par le résultat du solveur à la fin. Deux mécanismes complémentaires, à deux niveaux différents :

- **Mode exclusif** : bloque toute écriture pendant qu'une résolution est active, sauf la résolution elle-même.
- **Jeton d'écriture** : détecte, indépendamment du mode exclusif, qu'un navigateur travaille sur des données devenues périmées (typiquement juste après la fin d'une résolution) — y compris sur une simple lecture, pour permettre un rechargement silencieux avant même qu'une écriture ne soit tentée et rejetée.

**Stockage : `core/exclusive_mode.py`, une Table SQLAlchemy Core `exclusive_mode_state`, PAS une classe ORM dérivée de `Base`.** Deux raisons : (1) l'état vit en base plutôt qu'en mémoire (contrairement à `SolverState`, purement process-local) — ce serveur applicatif pourra un jour cohabiter avec plusieurs bases différentes sur une même instance Python/Java, le verrou doit vivre avec la base qu'il protège ; (2) `generic.py` découvre ses ressources via `Base.registry.mappers` (uniquement les classes ORM mappées) — une `Table` Core brute n'y apparaît jamais, donc cet état interne reste invisible à `/api/generic/*` sans liste d'exclusion à maintenir. Un `SystemSetting` aurait été exposé tel quel via l'écran de paramètres système (n'importe qui aurait pu le modifier/supprimer).

**Mode exclusif — blocage au niveau ORM (`before_flush` sur `Session`, pas `Base`)** : contrairement aux garde-fous `before_insert/update/delete` déjà existants (section 15.H, par instance, "il faut passer par CRUDMixin"), celui-ci doit bloquer TOUTE écriture ORM quelle que soit son origine — un listener au niveau **session** (`@event.listens_for(Session, "before_flush")`) est donc nécessaire. Il lève `ExclusiveModeActiveError` si `is_exclusive_mode_active()` est vrai, sauf si `session.info.get("bypass_exclusive_mode")` — même principe que les flags `_via_crud_mixin_*` existants : jamais une vérification de rôle/utilisateur, juste "est-ce la session qui a légitimement le droit d'écrire pendant sa propre fenêtre de mode exclusif" (posé par `_solve_timetable_job` sur sa propre session, avant même de construire le problème). Capturée dans `generic.py` (create/update/delete génériques + appels de méthode d'instance/classe) pour répondre **HTTP 423 Locked**.

**Atomicité entrée/sortie avec les écritures du solveur** — point le plus délicat du mécanisme :
- `enter_exclusive_mode()` **commit immédiatement**, dans une transaction dédiée : le mode exclusif doit être visible par les AUTRES sessions dès cet instant, pas seulement quand la session du solveur commitera (à la toute fin de la résolution) — sinon il ne bloquerait littéralement rien pendant toute la durée du solve.
- `exit_exclusive_mode_and_rotate_token()` **ne commit PAS elle-même** : appelée juste avant le commit unique qui persiste aussi les résultats du solveur, pour que levée du mode exclusif + rotation du jeton + écriture des résultats forment une seule transaction atomique. Un crash entre deux commits séparés laisserait sinon un jeton périmé pointer vers des données pourtant déjà changées (ou l'inverse : un jeton fraîchement roté alors que les données n'ont en réalité pas bougé).
- Chemin d'erreur (`except Exception` de `_solve_timetable_job`) : le `db.rollback()` défait la tentative de sortie si elle avait été atteinte, mais PAS l'entrée en mode exclusif (déjà commitée séparément). `clear_exclusive_mode()` est donc appelée explicitement dans ce chemin, **sans rotation du jeton** (aucune donnée n'a réellement changé) — sans ce rattrapage, une résolution en erreur laisserait le mode exclusif bloqué jusqu'au prochain redémarrage.
- Démarrage de l'**exécuteur des calculs** (§9.J, `SolveExecutor.recover`, autrefois `main.py`) : lève tout mode exclusif résiduel, résidu d'un arrêt brutal de l'exécuteur précédent — l'exécuteur étant unique par instance (verrou de fichier), aucun calcul n'est en cours ailleurs. Ne touche jamais le jeton (les données n'ont pas changé du fait du redémarrage). Un worker web, lui, ne lève plus jamais ce verrou : il ne sait pas si un calcul tourne dans un autre processus.

**Jeton d'écriture — `WriteTokenMiddleware` (`core/write_token_middleware.py`), pas une dépendance route par route** : doit envelopper aussi bien les endpoints génériques que les routes métier (`/api/timetable/*`, RPC), d'où un middleware plutôt qu'un `Depends()` posé au cas par cas. Attache l'en-tête `X-Write-Token` (valeur courante) à **chaque** réponse, lecture ou écriture. Pour les méthodes d'écriture (POST/PUT/PATCH/DELETE), rejette (409, avant même d'atteindre le handler) si le jeton envoyé par le navigateur diffère du jeton courant — un jeton **absent** n'est jamais rejeté (client qui ne participe pas encore à ce mécanisme, script interne, tests `TestClient`) : c'est un filet de sécurité additif, pas une authentification obligatoire. `CORSMiddleware` doit déclarer `expose_headers=["X-Write-Token"]` — sans ça, `allow_headers` autorise bien la requête à porter l'en-tête, mais le navigateur bloque silencieusement sa LECTURE côté JS sur la réponse.

Complémentaire, pas redondant, avec le mode exclusif : le jeton détecte "vos données sont périmées" (utile même en dehors de toute résolution, ex: modification faite par un collègue), le mode exclusif bloque "une résolution tourne là, maintenant, peu importe la fraîcheur de votre jeton" (utile pour une requête déjà en vol au moment où une résolution démarre).

**Frontend (`services/api.ts::apiFetch`, exporté)** : wrapper unique autour de `fetch()`. Utilisé par les ~20 fonctions du fichier (migration mécanique : seul le `fetch()` interne au wrapper lui-même reste un appel brut) **et** par tout appel `fetch()` fait ailleurs dans l'app (`App.vue`, `PreferenceGrid.vue`, `useTimeslotGrid.ts`, `TimetableGrid.vue`, `GenericForm.vue`) — aucun `fetch()` direct ne subsiste nulle part dans le frontend, y compris pour de simples lectures (`system_settings`, `period_types`, heatmap, schéma OpenAPI, `onchange`) : la détection *proactive* de péremption fonctionne donc désormais sur toute requête, pas seulement les écritures. Attache le dernier jeton connu sur chaque requête sortante ; sur chaque réponse, compare le `X-Write-Token` reçu à celui connu — un jeton différent (et un jeton déjà connu, pas le tout premier appel) déclenche un `CustomEvent('write-token:stale', {detail: {wasWriteAttempt}})` sur `window`, même pattern que `resource:mutated` (section 15.E). `App.vue` l'écoute une seule fois (`onMounted`) : `wasWriteAttempt` distingue une simple lecture devenue périmée (rechargement silencieux via `reloadAllData()`) d'une écriture activement rejetée en 409 (notification explicite en plus du rechargement — l'utilisateur doit comprendre pourquoi son action n'a pas été appliquée, pas juste voir ses données changer sous ses yeux sans explication).

**Correctif : le panneau maître/détail actuellement affiché se rafraîchit désormais génériquement, quelle que soit la ressource.** `genericItems` (panneau maître, alimenté par `App.vue::loadGenericItems()`) et `detailListItems` (panneau détail, `loadDetailListItems()`) ne se rechargeaient auparavant que sur navigation (changement de `activeAdminModel`/`activeLeaf`) — jamais en réaction à une mutation externe (une popin ailleurs, la fin d'une résolution), quelle que soit la ressource affichée. C'était le même trou structurel que le handler `resource:mutated` juste au-dessus : les deux mécanismes ne rafraîchissaient que le jeu fixe de caches qu'`App.vue` possède directement (`schools`, `period_types`, etc.), jamais le panneau générique à l'écran.

Corrigé sans réécrire `GenericList.vue`/`GenericForm.vue` en consommateurs réactifs `useQuery()` (le refactor le plus "propre" dans l'absolu, mais qui aurait touché leur mécanisme interne de bout en bout, pour un gain marginal ici) : deux nouvelles fonctions dans `App.vue`, qui réutilisent telles quelles `loadGenericItems()`/`loadDetailListItems()`/`getDetailPanel()` déjà existantes (aucune modification de `GenericList.vue`/`GenericForm.vue`) —
- `refreshActiveGenericPanel()` : inconditionnel (si `activeTab === 'admin'`), rafraîchit maître puis détail (`await` séquentiel — `detailListItems` dérive de `genericItems`, le rafraîchir avant serait une lecture obsolète). Appelé depuis `reloadAllData()`, donc déclenché par `write-token:stale` : un jeton périmé ne dit pas précisément quelle ressource a changé, on rafraîchit large.
- `refreshActiveGenericPanelIfMatches(resource)` : ciblé, appelé depuis le handler `resource:mutated` — ne rafraîchit que si la ressource mutée correspond effectivement au panneau maître (`resource === activeAdminModel.value`) ou détail (`resource === detailPanel?.resourceKey`) actuellement affiché.

**Fait, dans un second temps : `genericItems` (panneau maître) est passé d'un fetch impératif à une vraie source de vérité réactive (`useQuery`).** Avant : `queryClient.fetchQuery()` ponctuel + recopie manuelle dans une ref, redéclenché à la main à chaque site de mutation (le symptôme concret discuté plus haut : `schoolsList`/`genericItems`/`fkOptionsCache` comme copies indépendantes de la même donnée). Après : `genericListQuery = useQuery({queryKey: genericListQueryKey, ...})`, avec `genericListQueryKey` un `computed()` dépendant de `activeAdminModel`/des filtres du panel actif — la query se redéclenche nativement dès que sa clé change, plus besoin du `watch([activeTab, activeAdminModel])` qui existait pour ça. `genericItems`/`genericLoading` restent des refs "à plat" ordinaires (aucun site de lecture/mutation existant à toucher — patchs optimistes, ligne brouillon ajoutée localement, etc.), simplement synchronisées depuis `genericListQuery.data`/`.isLoading` via deux `watch()`. `loadGenericItems()` (tous ses appelants existants inchangés) ne fait plus qu'un `genericListQuery.refetch()`.

Bénéfice concret : `invalidateFkCache('teachers')` (qui invalide déjà `queryClient` sur le préfixe `['genericList', 'teachers']` pour ses propres besoins) rafraîchit désormais **aussi**, automatiquement, `genericItems` si un panneau Enseignants est ouvert ailleurs dans l'app — sans qu'aucun code n'ait eu besoin de le demander explicitement. Vérifié en conditions réelles (dérogation ponctuelle à la règle "pas de navigateur pour tester l'IHM", accordée pour ce refactor précis) : navigation, édition réelle avec sauvegarde serveur, et déclenchement manuel de `resource:mutated`/`write-token:stale` déclenchent chacun un refetch automatique du panneau actif, sans erreur console.

**Redondance réseau constatée puis réduite (pas éliminée à 100 %, par choix).** Juste après ce premier passage, une sauvegarde déclenchait 5 `GET /teachers` en cascade — deux causes distinctes, corrigées séparément :
- `invalidateFkCache(targetResource)` était appelée deux fois par sauvegarde : une fois explicitement dans `onSubmitGeneric`/`onUpdateGenericInline`/`onDeleteGeneric`, une seconde fois via le handler `resource:mutated` (qui l'appelle déjà inconditionnellement pour la ressource mutée). Les 5 appels directs redondants ont été supprimés (remplacés par un commentaire renvoyant vers l'appel fait par le handler) ; le seul qui n'était PAS redondant (`pendingDeleteCallback` dans `onDeleteGeneric`, chemin "suppression avec impact" — ne dispatche pas `resource:mutated`) a été conservé.
- `refreshActiveGenericPanel()`/`refreshActiveGenericPanelIfMatches()` appelaient `loadGenericItems()` (refetch forcé) plutôt que `queryClient.invalidateQueries()` (coalescent) — remplacé pour la fonction inconditionnelle (`refreshActiveGenericPanel`, seule utilisée par `write-token:stale`, où rien d'autre n'invaliderait la clé). **Non remplacé pour `refreshActiveGenericPanelIfMatches`** (utilisée par `resource:mutated`, où `invalidateFkCache` cascade déjà sur la même clé) : son propre `await queryClient.invalidateQueries(...)` reste le seul point de synchronisation fiable garantissant que `genericItems` est à jour avant que `loadDetailListItems()` (qui en dérive) ne s'exécute juste après — le supprimer aurait réintroduit la course déjà corrigée plus haut (`flush: 'sync'`), pour un gain marginal. Résultat mesuré après ces deux corrections : 3 `GET /teachers` par sauvegarde (au lieu de 5), toutes légitimes (le cache `fkOptionsCache` à 2 segments de clé et le cache `genericListQuery` à 3 segments — avec filtres — restent deux entrées de cache distinctes, jamais fusionnées).

**Piège rencontré en généralisant aux 7 autres caches "globaux" (`schoolsList`, `periodTypesList`, `periodsList`, `groupsList`, `classPartsList`, `materialsList`, `subjectsList`) — fait, via le même `bindGenericListQuery()`.** Appeler explicitement un refresh de ces 7 au montage (`reloadAllData()`, comme avant ce second passage) entrait en course avec DEUX autres déclencheurs simultanés visant la même clé de cache : le fetch automatique de `useQuery` lui-même (sans `enabled: false`, il fetch dès sa création) et `loadFkOptionsForModel()` (`watch` `immediate` sur `activeAdminModel`). TanStack Query annule tout fetch déjà en vol dès qu'un second est déclenché pour la même clé, peu importe le mécanisme (`refetch()` ou même `invalidateQueries()`) — observé en conditions réelles sous forme de `CancelledError` répétées au montage (bénignes, rattrapées par le `try/catch` de `refreshFkOptionsForResource`, mais bruyantes et révélatrices d'un vrai problème de conception). Correctif retenu, pas une rustine : supprimer purement et simplement l'appel explicite de `reloadAllData()` pour ces 7 — le fetch automatique de `useQuery` suffit au chargement initial, et une mutation externe reste rafraîchie via `resource:mutated` → `invalidateFkCache` (même clé exacte). Bénéfice additionnel identifié en creusant : un solve (déclencheur de `write-token:stale`, l'autre appelant de `reloadAllData()`) ne touche de toute façon jamais ces 7 ressources — les rafraîchir à cette occasion était un travail inutile depuis le début, pas seulement une source de bug.

`detailListItems` (panneau détail) reste, lui, sur son fetch impératif `api.fetchAllGenericItems()` classique — non converti en `useQuery()` réactif (son filtrage dépend de `genericItems`/`selectedParentIds`, une dérivation plus complexe qu'une simple clé de ressource ; resterait un candidat pour une prochaine itération si besoin).

**Chargement paresseux des 7 caches globaux, réellement au moment où la grille EDT en a besoin plutôt qu'à l'ouverture de l'app.** Les 7 (`schoolsList`, `periodTypesList`, `periodsList`, `groupsList`, `classPartsList`, `materialsList`, `subjectsList`) se chargeaient jusque-là inconditionnellement au montage, alors que 6 d'entre eux ne servent qu'à la grille EDT et aux panneaux admin qui la préparent — pas à l'écran d'accueil ni aux autres panneaux admin (Enseignants, Établissements, etc.), et rien ne garantit que la grille EDT restera la page d'accueil. `bindGenericListQuery()` accepte désormais un paramètre `enabled` optionnel : 6 des 7 appels passent `enabled: timetableTabActive` (`computed(() => activeTab.value === 'timetable')`) ; `schoolsList` reste inconditionnel — consommé aussi par `PreferenceGrid`/`PeriodTransitionManager`, deux panneaux de l'onglet admin, pas seulement de la grille EDT.

Deux bugs de course distincts trouvés et corrigés en vérifiant ce changement sur un onglet fraîchement ouvert, en arrivant directement sur une URL profonde admin (`/settings_root/referentiels_root/disciplines_setting`) :
- **`activeTab` valait `'timetable'` par défaut** (valeur figée du `ref`), corrigée seulement plus tard par `onLeafChange` une fois `NotebooksTree` monté et la feuille de l'URL résolue — trop tard : le `computed` `enabled` des 6 `useQuery` gérées avait déjà pu s'évaluer `true` à leur création. Corrigé en dérivant la valeur initiale directement depuis l'URL, de façon synchrone, sans attendre `NotebooksTree` : `const activeTab = ref<string>(parseLocationPath()[0] === 'timetable_root' ? 'timetable' : 'admin');`.
- **`GET /api/generic/periods` persistait malgré tout**, alors que `period_types`/`groups`/`class_parts`/`materials` avaient bien disparu — accompagné, en creusant, de `teachers`/`divisions`/`classrooms`/`courses` (absents de la liste des 7, donc sans rapport apparent). Racine trouvée en confrontant ce quintette à `schools_CreatePayload` : c'étaient exactement ses 5 relations possédées (`teacher_ids`, `division_ids`, `classroom_ids`, `course_ids`, `period_ids`) — **ces collections inverses ont depuis été retirées de `School`**, ce qui supprime la source de ce quintette mais ne rend pas le correctif ci-dessous caduc : il vaut pour n'importe quelle ressource par défaut. Cause réelle : `activeAdminModel` vaut `'schools'` par défaut (`ref('schools')`, jamais corrigé pour une feuille sans panneau `GenericList`/`GenericForm` comme `timetable_root`) et le `watch([activeAdminModel, openApiSpec], ..., {immediate:true})` déclenchant `loadFkOptionsForModel()` s'exécutait dès que `openApiSpec` finissait de charger — potentiellement avant que `onLeafChange` n'ait eu la chance de corriger `activeAdminModel` vers la vraie feuille ciblée par l'URL. Corrigé en ajoutant `activeLeaf` aux sources du watch et un garde `if (!activeLeaf.value) return;` : ce fetch n'a plus aucune raison de s'exécuter avant qu'une feuille réelle (URL profonde ou repli historique sur la première feuille de l'arbre) n'ait été résolue par `NotebooksTree` et traitée par `onLeafChange`.

**Comportement résiduel, non corrigé, sans rapport avec ce qui précède** : `loadFkOptionsForModel('schools')` continue de s'exécuter aussi en arrivant sur la grille EDT elle-même (`timetable_root` n'a pas de panneau `GenericList`/`GenericForm`, donc `onLeafChange` ne fait jamais évoluer `activeAdminModel` hors de son défaut `'schools'`) — préchargeant sans nécessité les options FK du premier panneau admin même quand aucun panneau admin n'a encore été ouvert. Le coût de ce résidu a fondu depuis que `School` ne porte plus ses cinq collections inverses : il ne reste que les clés étrangères propres de la fiche. Ce comportement précède ce chantier (le `watch` sur `activeAdminModel`/`openApiSpec` existait déjà, inconditionnel) — non traité ici, hors périmètre de la demande initiale (les 7 caches globaux).

**Unification complète : un seul endroit de persistance par collection `generic/*` dans toute l'app, pas seulement les 8 déjà migrées vers `useQuery`.** Avant ce passage, coexistaient trois mécanismes de cache distincts pour la même donnée : `queryClient` (TanStack Query, utilisé uniquement par `App.vue`), `fkOptionsCache` (un second cache géré à la main, sa propre clé `['genericList', resource]` à 2 segments — déjà la même que les 7 caches globaux, mais alimentée par une écriture manuelle distincte plutôt que par le cache lui-même), et une bonne dizaine de fetchs impératifs locaux, un par composant, chacun sa propre copie de la même donnée en mémoire navigateur (ex: `PreferenceGrid.vue` refaisait son propre `period_types`/`periods`/`system_settings`, `CourseCompositionPreview.vue` ses propres `periods`/`subjects`/`class_parts`/`groups`/`materials` — dupliquant exactement 5 des 7 caches globaux).

- **Clé canonique unifiée** (`genericCacheKey(resource, filters?)`, `composables/useGenericCache.ts`) : `['genericList', resource]` sans filtre, `['genericList', resource, filters]` avec — utilisée désormais PARTOUT (App.vue, tous les composants convertis). `genericListQueryKey` (panneau admin actif) omet maintenant le segment `filters` quand il est vide (cas de loin le plus courant) : ouvrir le panneau Enseignants et référencer `teacher_ids` comme FK ailleurs partagent désormais la MÊME entrée de cache et une seule requête réseau, au lieu de deux clés distinctes pour la même donnée non filtrée.
- **`useGenericCache(resource, filters?, enabled?)`** (nouveau composable) : wrapper `useQuery()` fin sur cette clé canonique, retourne `{items, query}`. N'importe quel composant qui a besoin d'une collection `generic/*` entière (filtrée ou non) l'utilise directement — pas de prop-drilling depuis `App.vue` nécessaire, TanStack Query dédoublonne automatiquement toute requête concurrente sur la même clé, d'où qu'elle vienne.
- **`fkOptionsCache` devient un miroir réactif PASSIF du cache `queryClient`** (`queryClient.getQueryCache().subscribe(...)`, filtré sur les clés `['genericList', resource]` à 2 segments) plutôt qu'une écriture manuelle propre à `refreshFkOptionsForResource()`. Conséquence : n'importe quel déclencheur du même fetch (un des 7 caches globaux, un panneau admin sans filtre, ou n'importe quel `useGenericCache(resource)` dans un composant tiers) tient désormais `fkOptionsCache` à jour, pas seulement un appel explicite à cette fonction précise — la duplication n'était pas seulement réseau, mais aussi d'*ownership* (deux propriétaires distincts pour une même collection).
- **Composants convertis** : `useTimeslotGrid.ts` (`system_settings`, dupliqué avec `PreferenceGrid.vue`) ; `PreferenceGrid.vue` (`period_types` non filtré, `periods` filtré par `school_id` — désormais une clé `['genericList','periods',{school_id}]` partagée avec `PeriodTransitionManager.vue` pour la même école ; `system_settings`, doublon pur avec `useTimeslotGrid` déjà utilisé par ce même composant, purement supprimé) ; `PeriodTransitionManager.vue` (`periods` par école — `localPeriods` reste un brouillon éditable local, seule sa source initiale est mutualisée ; `savePeriods()` dispatche désormais `resource:mutated` en fin de sauvegarde, condition nécessaire pour que le cache partagé se rafraîchisse après une écriture, ce qu'aucun code ne faisait auparavant) ; `CourseCompositionPreview.vue` et `CourseCompositionMapping.vue` (respectivement 5 et 6 ressources, toutes en double pur avec des caches déjà existants ailleurs) ; `GenericPivot.vue` (`records` et `optionMaps` — `neededResources` étant un ensemble dynamique dérivé de la config du pivot, pas de clé statique possible pour une `useQuery()` dédiée : `queryClient.fetchQuery()` par ressource à la place, qui partage néanmoins la même entrée de cache que le reste de l'app sans imposer de réactivité complète ici, comportement de chargement inchangé — un seul chargement, au montage).
- **Non converti, délibérément** : `GenericListModal.vue` et `OwnedRelationField.vue` — leurs fetchs sont intrinsèquement scopés (liste d'ids précise ou ressources d'un parent donné), pas des collections entières réutilisables ailleurs ; les convertir n'aurait apporté aucun partage de cache réel, seulement de la complexité.
- **Vérifié en conditions réelles** (dérogation ponctuelle, prolongée pour cette extension directe du même refactor) : grille EDT par défaut, panneau admin Disciplines (deep-link, aucune régression sur le correctif précédent), `PreferenceGrid` (Vœux et contraintes Enseignants, sélection d'un enseignant → `GET .../periods?...&school_id=1` déclenché correctement, réactivement), `PeriodTransitionManager` (Périodes, sélection d'un type de période → même requête filtrée, partagée), `GenericPivot` (Services par discipline/MEF → `services`/`disciplines`/`mefs` chacun chargé une seule fois). `CourseCompositionMapping`/`CourseCompositionPreview` (assistant de décomposition de cours) vérifiés par relecture de code uniquement, pas par clic — l'action "Décomposer le cours" n'a pas été atteinte facilement sur les données de démo disponibles ; le mécanisme sous-jacent (`useGenericCache`) étant déjà validé sur trois autres composants avec un code strictement identique, le risque résiduel est jugé faible.

### U. Suppression de `GET /api/timetable` — Scénario A de l'unification generic (suite directe de la section T)

**Décision retenue** (parmi 3 scénarios proposés) : remplacer entièrement l'endpoint bespoke `/api/timetable` (collation teachers/classrooms/divisions/timeslots/courses/non_teaching_staffs en un round-trip) par des appels génériques séparés côté frontend, plutôt que de le conserver sous une forme réduite (liste d'IDs). En creusant, cet endpoint ne portait qu'un seul vrai morceau de logique métier — le filtre "timeslots actifs" — le reste n'étant qu'une sérialisation à la main, plus pauvre que `sqla_to_dict()` (`to_dict()` référencé par le vieux code n'existe même pas, la branche de repli était donc TOUJOURS prise).

**`Timeslot.active` — hybrid_property calculée, filtrable génériquement, PAS stockée** (`models/timeslot.py`) : un créneau est "actif" quand son heure de début est un multiple exact de `STANDARD_TIMESLOT_DURATION` (réglage dynamique, modifiable en cours de route — un timeslot valide à sa création peut devenir inactif plus tard si la durée standard change, voir `_validate_hour_overflow` qui ne bloque QUE la création). Deux points déterminants :
- **Pas de `@exposed`** : ce champ n'apparaît pas dans le JSON de chaque ligne. `@exposed` aurait fait passer ce calcul par `sqla_to_dict()` pour CHAQUE ligne d'un listing (via `_extra_fields`, découvert automatiquement par `CRUDMixin.__init_subclass__`) — un aller-retour DB par ligne rien que pour lister les timeslots. Seule la *filtrabilité* est recherchée (`?active=true`), qui ne calcule la durée qu'une fois pour construire la clause SQL.
- **`.expression` est une sous-requête SQL scalaire sur `system_settings`, pas un fetch Python.** Un hybrid_property `.expression` est un `@classmethod` sans session en paramètre, appelé au moment de CONSTRUIRE la requête, avant toute exécution — piège découvert en écrivant le test : une session ouverte "à la main" à cet instant (`SessionLocal()`, comme le fait déjà `get_dynamic_step()` pour le hint UI `info={"step":...}`) pointe sur la base "par défaut" de `core.database`, **pas forcément celle de l'appelant** (ex: la base de test isolée substituée via `app.dependency_overrides[get_db]`, voir `test_api.py`). Résultat observé avant correctif : `test_solve_timetable` (qui exerce `Timeslot.get_active_timeslots()`, simplifié pour utiliser `active` en dessous) restait correct par accident (même base), mais un test dédié au filtre `?active=true` avec sa propre valeur de `STANDARD_TIMESLOT_DURATION` lisait la MAUVAISE base et échouait. Corrigé en construisant l'expression comme une sous-requête SQL (`select(cast(SystemSetting.value, Integer)).where(...).scalar_subquery()`) : elle s'exécute DANS la même transaction/connexion que la requête englobante, quelle que soit la session de l'appelant — correcte en test comme en production, sans session ouverte à la main. L'accès Python côté instance (`self.active`), lui, utilise `object_session(self)` (même motif que `Course.has_conflict`) pour retrouver la session de l'objet, avec repli sur une session dédiée seulement si l'instance n'est attachée à aucune session.
- `get_active_timeslots(cls, db)` (utilisée par `course_placement_common.py`) simplifiée à `cls.read(db, domain={"active": True})` — même filtre, une seule définition de ce qu'est "actif" au lieu de deux (l'ancienne bouclait en Python sur `db.query(cls).all()`).

**Généralisation du cast de type dans `generic.py::make_list_endpoint`** : le cast `"true"/"1"/"yes" -> bool` (et plus généralement `str -> python_type`) ne testait auparavant que les colonnes SQL réelles (`key in model.__table__.columns`). Une `hybrid_property` avec `.expression` expose pourtant `.type.python_type` exactement de la même façon qu'une colonne au niveau CLASSE (vérifié empiriquement : `getattr(Model, 'hybrid_field').type.python_type` fonctionne) — la condition est donc généralisée à `getattr(model, key).type.python_type` (avec repli sur la valeur brute si l'attribut n'a pas de `.type`, ex: `related_field`, champs `_fields` de TransientModel). Aucune autre hybrid_property filtrable n'existe encore dans le code, mais le mécanisme est désormais générique pour la prochaine.

**Frontend (`App.vue::loadData()`)** : remplace le fetch unique par 6 appels `queryClient.fetchQuery()` en parallèle (teachers/classrooms/divisions/non_teaching_staffs/courses/timeslots), sur la clé canonique `genericCacheKey()` (voir §15.T) — partage donc le cache avec tout autre consommateur de ces mêmes ressources ailleurs dans l'app. `courses`/`teachers`/etc. restent des refs "à plat" mutables (patchs optimistes, drag & drop), remplies une fois ici plutôt que dérivées d'une `useQuery()` réactive — même contrat qu'avant, juste une source différente.

**Consolidation `subject`/`color` des cours, côté frontend (repli sur les conventions déjà en place, pas de nouvelles inventées)** : le backend n'enrichit plus chaque cours avec `subject`/`color` (ces champs disparaissent de `Course`, `TimetableData` supprimé). `CourseCard.vue` reçoit désormais un prop `subjects` et calcule lui-même `resolvedColor` (repli `#cbd5e1`, déjà utilisé identiquement par `Sidebar.vue`/`TimetableGrid.vue` avant cette conversion) et `resolvedSubjectLabel` (`short_name`, repli `'Aucune Matière'`, déjà utilisé par `CoursePopin.vue`) via un lookup sur `subject_id` — `TimetableGrid.vue`/`Sidebar.vue` transmettent `subjects` en cascade au lieu de calculer `backgroundColor` eux-mêmes. `CoursePopin.vue::consolidatedSubjects` fait le même lookup au lieu de lire `c.subject`.

**Bug préexistant découvert et corrigé en vérifiant ce chantier, sans rapport direct avec lui** : `onLeafChange` (App.vue) testait `leaf.id === 'timetable_root'` pour positionner `activeTab`, mais `timetable_root` est un noeud GROUPE dans l'arbre (`ui.json`), jamais lui-même sélectionnable comme feuille — la vraie feuille de la grille EDT s'appelle `timetable_viewer` (son enfant). Cette comparaison ne matchait donc JAMAIS, quelle que soit la feuille affichée : `activeTab` retombait silencieusement sur `'admin'` même quand la grille EDT était authentiquement montrée (`panel.component === 'TimetableGrid'`) — empêchant `timetableTabActive` (et donc les 6 caches globaux gérés par `enabled: timetableTabActive`, voir §15.T) de jamais passer à `true`, sur la grille EDT elle-même. Symptôme observé en vérifiant ce chantier : tous les cours de la grille affichaient "Aucune Matière"/couleur de repli, faute de `subjectsList` jamais chargée. Corrigé en testant directement le panneau affiché (`leaf.panels?.some(p => p.component === 'TimetableGrid')`), robuste à la profondeur/au nommage de l'arbre — même principe que la détermination d'`activeAdminModel` juste en dessous dans le même fichier.

**Vérifié en conditions réelles** (onglets fraîchement ouverts, plusieurs fois pour écarter tout artefact d'historique réseau accumulé sur un onglet réutilisé) : `?active=true`/`?active=false` sur `/api/generic/timeslots` (curl et navigateur), suite `pytest` complète (213 tests, y compris un nouveau test dédié au filtre et `test_solve_timetable` qui exerce `get_active_timeslots`), grille EDT par défaut (couleurs/libellés de matière corrects après le correctif `onLeafChange`, plus aucune requête vers `/api/timetable`), Fiche T mono-sélection et multi-sélection (`consolidatedSubjects` affiche bien 3 matières distinctes pour 3 cours sélectionnés), Sidebar (rendu correct, aucun cours non planifié dans le jeu de données actuel). Aucune erreur console sur l'ensemble des scénarios testés.

**Corollaire du même bug, trouvé en réexaminant `loadFkOptionsForModel('schools')`** (§15.T, "comportement résiduel non corrigé") — cette caractérisation s'est révélée incomplète : le comportement n'est "sans conséquence" QUE dans le cas précis "premier chargement, `activeAdminModel` encore à sa valeur par défaut `'schools'`" (dont les dépendances FK recoupent par coïncidence celles de `loadData()`, voir plus haut). Testé le cas non couvert jusqu'ici — naviguer d'un panneau admin **vers** la grille EDT (pas juste y atterrir directement) : `onLeafChange` ne remet jamais `activeAdminModel` à zéro pour une feuille sans panneau `GenericForm` (la grille EDT elle-même) — il garde la valeur du DERNIER panneau admin visité. Résultat observé (Disciplines → Visualiseur, navigation SPA sans rechargement) : `loadFkOptionsForModel('disciplines')` se redéclenchait sur la grille, tirant `disciplines`/`trmd_budgets` — deux requêtes sans aucun rapport avec les besoins de la grille, contrairement au cas `schools` initial. Corrigé en ajoutant `activeTab.value !== 'admin'` au garde du watch (même principe que `refreshActiveGenericPanel`, juste en dessous dans le même fichier) : `loadFkOptionsForModel` ne se déclenche plus que si un panneau admin est effectivement affiché, quel que soit `activeAdminModel`. Revérifié : atterrissage direct sur la grille (inchangé, `schools`/period_types/periods/groups/class_parts/materials/subjects toujours chargés normalement) et navigation Disciplines → Visualiseur (`disciplines`/`trmd_budgets` ne réapparaissent plus après la navigation).

**Effet de bord de ce garde, corrigé le 2026-12-19.** Au chargement direct d'une URL (ou d'un
rechargement), la feuille est restaurée avant l'activation des modules : `activeTab` vaut alors
`'unknown'` (`tabOf`), et ne passe à `'admin'` qu'ensuite (`activateServerModules`). Le watch ne
surveillant pas `activeTab`, il ne se redéclenchait pas à ce moment-là : les options des relations
de l'écran n'étaient jamais chargées. Invisible pour les ressources que `loadData()` charge de toute
façon (enseignants, classes, salles…), le défaut se voyait sur les autres : la colonne Discipline du
TRMD affichait « Aucun » sur toutes les lignes après un rechargement de la page. Corrigé en ajoutant
`activeTab` aux sources du watch (le garde reste le même).

### V. Contexte Ambiant Générique sur `db` pour des Propriétés Calculées (extension de la section G)

> Ces drapeaux ambiants sont recopiés sur la seconde session de `sudo(db)` à chaque entrée dans
> un bloc système (§ 18.M) : une garde de réentrance posée par l'appelant reste vue du code
> système (contrôles et cascades, qui tournent en mode système depuis le lot 0 du chantier
> import/export).

Le drapeau ambiant posé sur `db` (section G — réentrance de cascades ORM) se généralise à un
second usage : transmettre une valeur de filtre à une propriété `@exposed`, sans passer par un
paramètre de méthode (les `@property` Python n'acceptent aucun argument). Même support (`db`,
scopé à la durée de vie de la Session/requête HTTP), usage différent — pas un garde-fou de
réentrance mais un vrai paramètre de calcul, l'équivalent direct du `self.env.context` d'Odoo.

**Convention** : l'appelant pose l'attribut directement sur `db` avant de lire la propriété, avec
`try`/`finally` pour garantir le nettoyage même en cas d'exception — aucune fonction utilitaire
dédiée, pas de wrapper `contextmanager` : l'idiome est volontairement le même que celui déjà en
place pour les drapeaux de réentrance (`db._weekly_duration_sync_service_id`, etc.), pour rester
reconnaissable et ne pas ajouter une seconde façon de faire la même chose.
```python
db.filter_discipline_id = discipline.id
try:
    total = teacher.are_duration_minutes  # lit le contexte en interne via object_session(self)
finally:
    db.filter_discipline_id = None
```
Côté propriété : `getattr(object_session(self), "filter_discipline_id", None)` — sans contexte
actif (ex: un `GET /api/generic/teachers` normal), la valeur est absente et la propriété retombe
sur un comportement par défaut sensé ("aucun filtre" = agrégat total), jamais une erreur.

**Implémentation de référence** : `Teacher.discipline_duration_minutes`/`are_duration_minutes`/
`ara_duration_minutes`/`particular_mission_duration_minutes`/`pacte_mission_duration_minutes`/
`other_school_duration_minutes` (`backend/app/modules/base_school/models/teacher.py`), lues sous
`db.filter_discipline_id` par `TrmdLine.read()` (`trmd_synthesis.py`, voir spec.md « TrmdLine ») pour ne compter
que l'apport d'un enseignant sur UNE discipline précise. Deux façons de filtrer selon le champ :
`discipline_duration_minutes` filtre ligne à ligne (chaque `TeacherDiscipline` porte sa propre
`discipline_id`) ; les 5 autres (ARE/ARA/mission particulière/mission Pacte/autre établissement)
n'ont pas de discipline propre — elles sont attribuées en bloc à la **discipline majeure** du
professeur (`Teacher._discipline_majeure_id`, la ligne `discipline_lines` au `duration_minutes` le
plus élevé, jamais elle-même filtrée par le contexte) : la propriété renvoie 0 si le contexte ne
correspond pas à cette discipline majeure, la somme complète sinon.

**Portée délibérément limitée à un usage interne** pour cette première itération : pas de nouveau
paramètre de requête sur le moteur générique (`generic.py`) pour piloter ce contexte depuis une
URL — seul du code Python interne (`trmd_synthesis.py`) le pose aujourd'hui. Rien n'empêche un
futur besoin de réutiliser exactement le même idiome pour une autre clé de contexte.

### W. Ligne de Total et Sur-en-têtes de Colonnes Génériques (`GenericList.vue`)

Deux options `listConfig` génériques, ajoutées pour le premier écran TRMD (menu Pré-rentrée >
TRMD, `resourceKey: "trmd_syntheses"`, voir spec.md « TrmdLine ») mais réutilisables par n'importe
quel autre panneau `GenericList` — pas de composant bespoke.

**Ligne de total en pied de tableau** (`listConfig.showColumnTotals: true`) : ajoute un `<tfoot>`
sommant chaque colonne numérique visible sur les lignes **actuellement affichées**
(`displayedItems`, la fenêtre paginée/virtualisée courante) — pas sur l'ensemble filtré, pour rester
cohérent avec ce que l'utilisateur voit à l'écran sans requête supplémentaire. Toujours en lecture
seule, aucun libellé "Total". Exclusion par colonne via `listConfig.columns[key].hideTotal: true`.
Recalcul entièrement réactif (`computed` dérivé de `displayedItems`/`visibleColumns`) : se met à
jour au tri, filtrage, scroll virtuel, édition en ligne.

**Détection "colonne numérique"** : type de champ déclaré `number`, ou repli sur le type JS réel de
la valeur affichée — SAUF pour un type déclaré `select`/`multiselect` (clé étrangère), jamais sommé
même si ses valeurs sont des ids numériques (piège rencontré sur `discipline_id` de la synthèse
TRMD : un id `1, 2, 3...` est un `number` JS valide, le repli le sommait par erreur avant cette
exclusion). Seuls `number`/`select`/`multiselect` sont traités comme des déclarations faisant
autorité contre le repli JS — tout autre type déclaré (notamment le `'text'` par défaut que
`App.vue` assigne à un champ sans `type`/`ui_type` dans son schéma OpenAPI, cas d'un champ dont
le backend ne publie pas le type — un `related_field` publie désormais celui de sa colonne cible,
voir « Type d'un champ lié » § 18.M) reste soumis au repli `typeof`, pour continuer à sommer un
champ numérique réel dont le type n'est simplement pas déclaré côté backend.

**Sur-en-têtes de colonnes imbriquées** (`listConfig.columnGroups: Record<columnKey, string[]>`) :
regroupe visuellement des colonnes sous un ou plusieurs libellés transverses (ex: « Besoins issus
des services prévisionnels » au-dessus de 4 colonnes). Format dictionnaire clé=colonne plutôt qu'un
arbre `{label, children}` séparé : l'ordre d'affichage réel reste piloté par `listConfig.columns`
(seule source de vérité pour l'ordre — déjà `internalColumns`), un arbre séparé aurait obligé à
maintenir deux ordres synchronisés. Chaque valeur va du libellé le plus englobant au plus précis
(imbrication à N niveaux) ; colonne absente du dictionnaire ou tableau vide = pas de sur-en-tête.

*Algorithme de rendu* (`headerRows`, un computed produisant une matrice `HeaderCell[][]`, une ligne
par profondeur 0..`maxGroupDepth`) : une cellule HTML avec `rowspan` doit démarrer sur la
**première** ligne qu'elle occupe (un rowspan ne s'étend que vers le bas, jamais vers le haut) —
une colonne dont le chemin de groupe est plus court que `maxGroupDepth` (ou absent) place donc sa
cellule interactive réelle (tri/redimension/glisser-déposer) à la ligne correspondant à la
profondeur de son propre chemin, étirée jusqu'en bas via `rowspan = maxGroupDepth - depth + 1` — pas
systématiquement sur la dernière ligne. Une fonction récursive (`processSegment`) parcourt
`visibleColumns` en regroupant les colonnes consécutives partageant le même préfixe de chemin à
chaque niveau (`colspan` = nombre de colonnes du groupe), et redescend d'un niveau sur ce
sous-segment. La case à cocher de sélection groupée et la colonne Actions/sélecteur de colonnes
sont toujours placées en ligne 0 avec `rowspan = maxGroupDepth + 1` (traitées comme "toujours
ungrouped"). Masquer une colonne via le sélecteur recalcule automatiquement les `colspan`
(réactif via `visibleColumns`) ; un groupe qui perd sa dernière colonne visible n'émet plus aucune
cellule.

**Incompatibilité avec le réordonnancement par glisser-déposer** : `columnGroupsActive = computed`
(vrai dès que `columnGroups` a au moins une entrée). Quand actif, l'attribut `draggable` des `<th>`
de colonne passe à `false` et les trois handlers (`onDragStart`/`onDragOver`/`onDrop`) sortent
immédiatement en garde-fou — le sélecteur d'affichage/masquage des colonnes, lui, reste actif dans
tous les cas (aucune dépendance à l'ordre, contrairement au drag & drop).

**Refs de template dans une boucle imbriquée** : `selectAllCheckbox`/`dropdownRef` (case à cocher,
sélecteur de colonnes) sont désormais rendus à l'intérieur d'un double `v-for` (lignes ×
cellules) — Vue transforme silencieusement un `ref="nom"` classique en tableau dès qu'il est situé
dans un `v-for`, même si une seule instance correspond réellement à la condition `v-if` qui
l'entoure. Contournement : ref-fonction (`:ref="(el) => { selectAllCheckbox = el }"`) plutôt que
`ref="selectAllCheckbox"`, qui affecte directement la variable sans jamais passer par un tableau.

### X. Capacités d'un champ : triable, filtrable, regroupable (`generic.py::_publish_capabilities`)

Comme `fields_get` d'Odoo (`sortable`, `searchable`, `groupable`), **chaque champ** du schéma publié
porte trois capacités : `sortable`, `filterable`, `groupable`. C'est le modèle qui les décide ;
l'interface les lit telles quelles, sans aucune règle à elle sur le type du champ.

**Déduites de la nature du champ** (`_publish_capabilities`, appelée pour les trois branches de
`make_pydantic_model` : colonne SQL, champ virtuel ou de `TransientModel`, relation `_ids`) :

| Champ | triable | filtrable | regroupable |
|---|---|---|---|
| colonne ordinaire, many2one, champ calculé, champ d'audit | oui | oui | oui |
| many2many | non (pas d'ordre) | oui | oui (une ligne dans le groupe de chacune de ses valeurs) |
| one2many (relation possédée, `parentField`) | non | non (ses lignes ne sont pas chargées avec la liste) | non |
| JSON, fichier (`type: json/binary`) | non | non | non |
| texte long (`Text`), texte mis en forme (`RichText`) | oui | oui | non (comme le `text` et le `html` d'Odoo) |

**Surchargeables** : une clé `info={"sortable": False}` (ou `filterable`, `groupable`) du modèle
l'emporte toujours — elle est recopiée telle quelle dans le schéma avant que les défauts ne
s'appliquent (`setdefault`). Un panneau peut encore surcharger le tri et le filtre d'une colonne
(`listConfig.columns[key].sortable` / `.filterable`, prioritaires : `isColumnSortable`,
`isColumnFilterable`).

**Écart voulu avec Odoo** : Odoo refuse de trier ou de regrouper un champ calculé non stocké, parce
qu'il le fait en SQL. Nos listes trient et regroupent en mémoire, sur toutes les lignes chargées :
un total calculé (heures de la TRMD) reste triable et regroupable. Les capacités suivent la nature
de la VALEUR, pas son stockage.

**Lecture côté interface** : `App.vue::getFormFieldsConfig` (comme `GenericListModal` et la liste
intégrée d'`OwnedRelationField`) recopie les trois capacités sur chaque `FormField` ;
`GenericList.vue` s'en sert pour le tri (`isColumnSortable`), le regroupement (`isFieldGroupable`)
et le filtre (`utils/domain.ts::isFieldFilterableInDomain`, l'entonnoir d'en-tête comme le filtre
personnalisé). Un tri restauré depuis l'URL sur une colonne non triable (`?sort=-subject_ids`) est
ignoré : la comparaison de deux listes d'identifiants ne triait rien, en silence. Tests :
`tests/test_field_capabilities.py`, `GenericList.capabilities.test.ts`.

**Tri sur ce que la colonne affiche** (audit d'architecture du 2026-12-29, section 1.4) : une liste
de choix (libellé de l'option) ou une relation (nom de l'enregistrement lié, lu dans
`relation_names`, § 18.D) se trie sur son texte affiché (`GenericList.vue::sortsByLabel`, puis
`getDisplayValue`), au clic sur l'en-tête comme pour l'ordre par défaut (`defaultOrder`). Avant, une
colonne many2one dont les options n'étaient pas chargées se triait sur l'identifiant converti en
texte (« 12 » avant « 3 »). Test : `GenericList.relationSort.test.ts`.

**Effet côté triable** : `toggleSort(key)` sort immédiatement si `!isColumnSortable(key)` — un clic
sur l'en-tête reste sans effet. L'en-tête ne se présente plus non plus comme cliquable
(`.th-content-not-sortable`, `cursor: default`, pas de changement de couleur au survol) : l'absence
de réaction au clic ne doit pas surprendre l'utilisateur.

**Effet côté filtrable** : la cellule de la ligne de filtrage (`filter-tr`) reste simplement vide —
ni `<input>` texte, ni `color-swatch-picker` — plutôt que masquée ou supprimée, pour que la colonne
garde son alignement avec l'en-tête et le corps du tableau au-dessus/en-dessous.

**Indicateur de tri non réservé (`sort-indicator-placeholder` retiré)** : l'ancien `↕` affiché en
permanence sur une colonne triable non triée (pour réserver visuellement sa place) a été retiré —
aucune colonne, triable ou non, n'affiche plus rien tant qu'elle n'est pas activement triée (seul
`▲`/`▼` apparaît, une fois `sortBy === cell.column.key`). Le libellé de l'en-tête profite de
l'espace ainsi libéré. Changement purement visuel : le calcul de largeur de colonne
(`App.vue::buildColumnsConfig`, qui prévoyait déjà une marge pour cet indicateur) reste inchangé,
qu'il soit affiché ou non.

### Y. Colonnes Figées à Gauche (`listConfig.frozenColumns`, `GenericList.vue`)

Option `ListConfig.frozenColumns?: number` (défaut `0` — aucun changement pour les panneaux
existants) : fige les N premières colonnes **visibles** à gauche, façon "volets figés" d'Excel — au
scroll horizontal, elles restent affichées, les colonnes suivantes défilent "derrière" elles. Cas
d'usage déclencheur : la synthèse TRMD (`trmd_setting`, `ui.json`), `frozenColumns: 1`, pour garder
la colonne Discipline visible quel que soit le défilement horizontal parmi les nombreuses colonnes
chiffrées du tableau.

**Fige par position, pas par identité de champ** : les colonnes figées sont "les N premières de
`visibleColumns` en ce moment", pas une liste de clés déclarée explicitement — si l'utilisateur
réordonne les colonnes par glisser-déposer, ce sont les nouvelles N premières qui deviennent
figées. Choix délibéré, cohérent avec le comportement d'Excel/Google Sheets (les volets figés sont
définis par position de colonne, pas par identité).

**Mécanisme : réutilisation à l'identique du `position: sticky` déjà en place pour la colonne
Actions** (déjà figée à droite, `right: 0`, voir `.actions-th`/`.actions-td`) — même technique,
appliquée à gauche et sur un nombre de colonnes variable :
- `frozenColumnLeftOffsets` (computed) calcule l'offset gauche cumulé (px) de chaque colonne
  figée, à partir des largeurs déjà connues (`col.width`, la même source que le `<colgroup>` de la
  section W) — en partant de la largeur de la case à cocher (40px) si elle est présente et qu'au
  moins une colonne est figée (sans quoi les colonnes figées se retrouveraient détachées à droite
  d'une case à cocher qui a défilé).
- `frozenLeftStyle(index)` renvoie `{ position: 'sticky', left: '<offset>px' }` pour une colonne
  figée, `undefined` sinon — posé en style inline sur la cellule concernée (header/filtre/corps/pied
  de tableau), le `<colgroup>` de la section W garantissant déjà que chaque colonne a une largeur
  fixe et fiable pour ce calcul.
- Classes `.column-frozen` (z-index + fond opaque, mêmes valeurs que `.actions-th`/`.actions-td` :
  11 en en-tête, 9 dans le corps/filtre/pied) et `.column-frozen-last` (ombre portée sur la
  dernière colonne figée, marquant la limite de la zone figée — le "mur" familier d'Excel/Sheets).
  Combos hover/sélection (`.body-tr:hover`, `.body-tr.selected-row`) répliqués sur `.column-frozen`
  pour que le fond de la cellule figée suive l'état de sa ligne comme les autres cellules.

**Piège évité — combiner, pas écraser, les `box-shadow`** : `.header-th` porte déjà sa bordure via
`box-shadow: inset ...` (section W, contournement d'un bug de rendu propre à `border-collapse` sur
un en-tête à sur-en-têtes). Une règle `.column-frozen-last { box-shadow: ... }` générique
écraserait cette bordure au lieu de s'y ajouter — `box-shadow` est une propriété unique, deux
déclarations en conflit ne fusionnent pas. D'où une règle dédiée et plus spécifique
(`.header-th.column-frozen-last`) combinant les deux ombres dans une seule déclaration
(liste séparée par virgules) ; le corps/filtre/pied de tableau n'ont pas ce problème (bordure via
la propriété `border-right` classique, indépendante de `box-shadow`).

**Limite connue** : une cellule de sur-en-tête (`header-group-th`, colspan, voir section W) n'est
jamais rendue figée individuellement, même si `frozenColumns` s'étend jusque dans les colonnes
qu'elle regroupe — non bloquant pour l'usage actuel (TRMD fige `discipline_id`, hors de tout
groupe), à traiter si un futur besoin fige une colonne à l'intérieur d'un groupe.

### Z. Regroupement de Lignes Façon Odoo (`listConfig.groupBy`, `GenericList.vue`)

Capacité générique de regroupement arborescent multi-niveaux des lignes d'une liste, façon vue
Liste d'Odoo — jamais un composant bespoke par ressource, comme toutes les capacités `GenericList`
précédentes (sections W/X/Y). Cas d'usage déclencheur : la liste des MEF (`mefs_setting`, `ui.json`),
regroupée par Établissement puis par Niveau (`groupBy: ["school_id", "ref_grade_id"]`), dépliée
jusqu'au 2ᵉ niveau au chargement (`autoExpandLevel: 2`).

**Configuration** (`ListConfig`) :
- `groupBy?: string[]` — clés de champ **ordonnées** (premier élément = premier niveau de nesting).
  Un champ que le modèle ne dit pas regroupable (capacité `groupable`, § X : one2many, JSON,
  fichier, texte long) est silencieusement ignoré s'il apparaît ici (voir `isFieldGroupable`) — ce
  n'est qu'une valeur INITIALE, l'utilisateur peut la changer en direct via le widget de sélection
  (voir plus bas), sans jamais muter cette prop. Comme chez Odoo (`Field.groupable`,
  `GROUPABLE_TYPES` du client web), un **many2many** est regroupable : une ligne va dans le groupe
  de **chacune** de ses valeurs, et dans « Aucune valeur » s'il est vide (`bucketRows`) — les sous-totaux de groupes frères peuvent donc compter une
  même ligne plusieurs fois, comme chez Odoo. À l'ouverture, le regroupement de l'URL (`?groupBy=`)
  prime ; sans lui, celui-ci s'applique (`applyConfiguredGroupBy`). Un changement des OPTIONS des
  champs (libellés d'une relation chargés ou rechargés) ne remet jamais le regroupement en cours à
  zéro : seul un changement de l'ensemble des champs réapplique ce défaut, et seulement si aucun
  regroupement n'est actif.
- Un champ `date`, ou une date-heure signalée `dateTime` (champs techniques, voir plus bas), peut
  être suffixé `:granularité` (`"field:day|week|month|quarter|year"`, défaut
  `month` si omis, comme Odoo ; une semaine s'intitule comme chez Odoo, « W53 2026 », numéro de
  semaine ISO et année de cette semaine, `utils/date.ts::isoWeekOf` ; une date-heure, en UTC, est
  ramenée à son jour en heure locale, `localDateOfTimestamp`) pour préciser la maille de troncature du regroupement — sans quoi une colonne de
  dates produirait quasiment un groupe par ligne.
- `autoExpandLevel?: number` (défaut `0`, tout replié) — profondeur dépliée par défaut au
  chargement.
- `showGroupByWidget?: boolean` (défaut `true`) — affiche le widget de sélection des champs de
  regroupement (voir plus bas).

**Regroupe sur l'intégralité du jeu de données, pas seulement la page affichée** — contrairement à
la ligne de total de pied de page (section W, scopée à `displayedItems`). Ceci ne nécessite AUCUN
changement backend : `props.items` reçu par `GenericList.vue` contient déjà l'intégralité de la
ressource en mémoire (`App.vue` charge via `api.fetchAllGenericItems`, qui boucle des pages de 500
côté serveur jusqu'à épuisement et concatène tout) — le regroupement est un calcul 100% client, sur
`filteredItems` (donc après les filtres texte et le tri mono-colonne existants, jamais un
contournement d'un filtre actif).

**Construction de l'arbre** (`groupTree`, computed) : bucketise récursivement `filteredItems` selon
`internalGroupBy` (copie locale mutable de `listConfig.groupBy`, même patron que `internalColumns`
pour la réorganisation des colonnes). Chaque bucket regroupe les lignes dont la valeur brute (ou sa
troncature pour un champ date+granularité) est identique — `null`/`undefined` forme toujours un
bucket dédié, libellé **"Aucune valeur"**, dépliable comme n'importe quel autre. Les buckets frères
sont triés par libellé résolu (pas par valeur brute — un id de clé étrangère n'a aucun sens de tri
humain), le bucket "Aucune valeur" toujours en dernier. Le libellé d'une relation vient des
options du champ ; tant qu'elles ne sont pas chargées (une grande ressource, comme les élèves d'une
cité scolaire, met plusieurs secondes à arriver en entier) ou si elles n'ont pas la valeur (droit
de lecture restreint), c'est le nom lu dans les lignes elles-mêmes (`relation_names`, § 18.D,
`rowRelationLabels`), sans aucune requête, « Élément n° 12 » à défaut — jamais l'identifiant brut
(`GenericList.groupLabels.test.ts`). Chaque nœud porte :
- `directChildCount` : **exactement** le nombre d'éléments du niveau immédiatement inférieur (sous-
  groupes si ce n'est pas le dernier niveau de regroupement, lignes du bucket sinon) — pas un total
  récursif de lignes descendantes, affiché entre parenthèses à côté du libellé.
- `subtotals` : calculé **de bas en haut, en un seul passage**, pendant la construction de l'arbre
  (un nœud interne = somme des `subtotals` déjà calculés de ses enfants) — sur l'intégralité du
  sous-arbre, indépendamment de l'état plié/déplié (le pliage est un affichage, jamais un filtre sur
  les données). Le prédicat "colonne à totaliser" (`isSummableColumn`) est le même que celui de la
  ligne de total de pied de page (section W) — **extrait en fonction partagée**, réutilisée par les
  deux, appliquée à des ensembles de lignes différents. Le pied de page existant (`<tfoot>`) est
  masqué dès que le regroupement est actif : les sous-totaux par groupe le rendent redondant.

**État de dépli/repli — piège évité** : volontairement PAS une propriété portée par les nœuds de
`groupTree` (un `computed()`, reconstruit — nouvelles instances d'objets — à chaque changement de
`filteredItems`, y compris une simple édition en ligne sans rapport avec le regroupement). Si l'état
déplié vivait sur les nœuds, toute édition en ligne replierait tous les groupes. À la place, un
`ref<Set<string>>` des chemins (`node.path`, `JSON.stringify` des valeurs BRUTES de tous les
ancêtres + celle du nœud, jamais des libellés résolus — asynchrones après montage — ni une simple
concaténation, sujette aux collisions) manuellement basculés par l'utilisateur, toujours réassigné
(même patron que `selectedCells` dans `GenericPivot.vue`) : `isExpanded(node) = manuallyToggled XOR
(node.level < autoExpandLevel)`. Purgé (`watch`) à chaque changement de `internalGroupBy` — changer
les champs de regroupement change ce qu'un `path` représente conceptuellement.

**Pagination** : en mode groupé, `currentPage`/`perPage` portent sur le **nombre de groupes de
premier niveau**, pas sur le nombre de lignes brutes (`pagedGroupTree`, même calcul de tranche que
le mode plat, appliqué à `groupTree`). Le fenêtrage virtuel existant (`isVirtualMode`, pour
`perPage === 10000` sur une liste plate de nombreuses lignes) ne s'applique jamais en mode groupé —
**limitation v1 assumée** : aucune virtualisation à l'intérieur d'un groupe déplié, même très grand.

**Rendu — extraction en composants, contexte partagé par `provide`/`inject`** : pour éviter de
dupliquer la longue chaîne de rendu par type de colonne (widget/booléen/couleur/select/one2many
possédé/multiselect/duration/nombre/date/json/binaire/texte) entre le corps plat existant et les
lignes feuilles en mode groupé :
- **`GenericListRow.vue`** — la ligne de donnée extraite telle quelle (un seul `<tr>`), utilisée à
  l'identique par les deux modes. Tout l'état partagé (colonnes visibles, `getFieldDef`,
  `isColumnReadOnly`, `rowSource`/`updateInline`/`onRowFocusOut` — les brouillons d'édition en ligne
  restent centralisés dans `GenericList.vue`, jamais dupliqués — colonnes figées, sélection) vient
  d'un contexte injecté (`genericListRowContext.ts`, `GENERIC_LIST_ROW_CONTEXT`) plutôt que transmis
  en props à travers chaque niveau de récursion (voir plus bas) — un futur ajout à cette surface
  commune ne nécessite qu'un seul point de mise à jour (`GenericList.vue`, le `provide()`), jamais
  chaque composant intermédiaire de la récursion.
- **`GenericListGroupHeaderRow.vue`** — ligne de groupe, auto-récursive (`defineOptions({ name })`) :
  affiche sa propre ligne d'en-tête puis, si dépliée, soit ses sous-groupes (récursion sur
  elle-même) soit ses lignes feuilles (`GenericListRow` en boucle). Second contexte injecté,
  `genericListGroupContext.ts` (`GENERIC_LIST_GROUP_CONTEXT`) : `isNodeExpanded`/
  `toggleNodeExpanded`/`isSummableColumn`/`formatSubtotal`.
- **Comme Odoo, jamais une gouttière dédiée** : la flèche (▶/▼)/le libellé/le compteur démarrent
  dans la colonne case-à-cocher (si `isMultiSelectAllowed`) et **fusionnent** (`colspan`) toutes les
  colonnes visibles qui précèdent la première colonne à totaliser (même prédicat
  `isSummableColumn`) — fonctionne aussi bien avec la multisélection désactivée (la fusion démarre
  alors à la première colonne visible). À partir de cette première colonne à totaliser (incluse),
  chaque colonne visible redevient sa propre cellule : sous-total si numérique et non `hideTotal`,
  vide sinon. Si aucune colonne n'est à totaliser, la fusion couvre toute la ligne (hors colonne
  actions, jamais fusionnée). Cas limite : si la toute première colonne visible est elle-même à
  totaliser, la fusion est plancher à 1 colonne minimum (case à cocher, ou à défaut cette première
  colonne — son sous-total n'est alors pas affiché sur cette ligne précise, sacrifié pour loger le
  libellé).
  - **Colonnes figées combinées à la fusion** — un seul `<td>` ne peut pas être à moitié
    `position: sticky` : si la zone à fusionner déborde de la zone figée, elle est scindée en DEUX
    cellules (`mergeCells`, `GenericListGroupHeaderRow.vue`) — un premier segment figé (`left: 0`,
    portant l'INTÉGRALITÉ du contenu flèche/libellé/compteur, jamais coupé en deux) et un second
    segment non figé, vide, comblant juste visuellement le reste de la zone fusionnée. Les colonnes
    individuelles rendues après la fusion réutilisent `frozenLeftStyle(index)` sans modification
    (ne dépend que des largeurs de `<col>` précédentes via `<colgroup>`, pas du nombre de `<td>`
    effectivement rendus avant).
  - Clic sur une ligne de groupe (hors case à cocher) : bascule le dépli/repli, jamais une sélection
    de ligne — `onRowClick` n'est jamais appelé pour une ligne de groupe (géré séparément par
    `toggleNodeExpanded`), seulement pour les lignes feuilles (`GenericListRow`).
- **Sélection par shift-clic — corrigé, pas un "ça marche déjà"** : `onRowClick` calculait la plage
  via `filteredItems.value.findIndex(...)`, un index **plat**. En mode groupé, deux lignes
  visuellement adjacentes ne sont plus adjacentes dans `filteredItems` (le regroupement les
  réordonne/éclate en buckets) — la plage sélectionnée serait arbitraire et fausse. Corrigé par
  `rangeSelectableItems()` : en mode groupé, calcule la plage sur un ordre "lignes feuilles
  visibles" aplati depuis l'arbre (`flattenVisibleLeafRows`, uniquement les lignes actuellement
  affichées — page de groupes courante, groupes dépliés — dans leur ordre d'affichage réel), pas sur
  `filteredItems`.
- Le tri mono-colonne existant (`sortBy`/`sortDesc`) reste actif tel quel en mode groupé, mais
  s'applique au sein de chaque groupe le plus profond (tri secondaire des lignes feuilles, puisque
  `groupTree` bucketise `filteredItems`, déjà trié) — comportement le moins surprenant, cohérent
  avec Odoo, ne nécessite aucune UI nouvelle.

**Widget de sélection des champs de regroupement** (`GenericListGroupByPicker.vue`) — n'est PAS
dans `widgets/registry.ts` (registre de widgets PAR COLONNE/CELLULE, keyé par `field.widget`) :
c'est un contrôle de niveau LISTE, instancié directement par `GenericList.vue`. Modélisé sur le
comportement de `widgets/Many2ManyOrderedList.vue` (liste ordonnée, ajout/retrait/réordonnancement,
émission du tableau complet) mais pas son gabarit visuel (table pleine largeur, inadapté à une
insertion dans la barre de pagination) — un bouton compact ("Regrouper par", avec le nombre de
niveaux actifs) ouvrant un popover : liste ordonnée des champs déjà choisis (retrait, réordonnancement
via flèches monter/descendre, sélecteur de granularité pour un champ date), et un sélecteur
"+ Ajouter un champ" peuplé des champs compatibles (`isFieldGroupable`) non encore choisis — y
compris ceux dont la colonne n'est pas affichée (candidats = `props.fields` en entier, jamais
`visibleColumns`). Un champ date fait exception, comme chez Odoo : il revient à autant de niveaux
que l'utilisateur le souhaite, chacun avec sa maille (année > mois > jour, année > semaine…), dans
l'ordre choisi — `?groupBy=create_date:year,create_date:week`. Ses mailles s'affichent dans l'ordre
d'Odoo (année, trimestre, mois, semaine, jour) ; celles déjà prises par un autre niveau du même
champ sont désactivées, un nouveau niveau reçoit le mois s'il est libre, sinon la première maille
libre, et le champ n'est plus proposé une fois ses cinq mailles prises
(`GenericListGroupByPicker.test.ts`). Émet vers `internalGroupBy`, jamais vers `props.listConfig`. Positionné dans la
barre de pagination, à droite du badge "X sélectionné(s)" (`showGroupByWidget`).

### AA. Contrainte Métier Partagée par Deux Modèles (`backend/app/modules/base_school_french/models/sts_naming.py`)

**Le besoin** : STS-web exige que classes, groupes et regroupements portent des identifiants tous distincts. Côté Skolastix cet identifiant vit dans deux tables — `Division.code` et `Group.name` — donc dans deux modèles qui ne se connaissent pas. Poser la contrainte des deux côtés à coups de copier-coller la ferait diverger à la première évolution.

**Le pattern retenu** : un module `core/` **pur** porte la règle, et les deux `@constrains()` l'appellent, chacun en s'excluant lui-même de la recherche de doublon.

```python
# backend/app/modules/base_school_french/models/sts_naming.py — un seul endroit où la règle est écrite
def check_structure_name_is_unique(db, value, *, exclude_group_id=None, exclude_division_id=None):
    ...

# group.py
@constrains("name")
def _check_sts_name(self, db):
    validate_sts_group_name(self.name)
    check_structure_name_is_unique(db, self.name, exclude_group_id=self.id)

# division.py
@constrains("code")
def _check_sts_code_uniqueness(self, db):
    check_structure_name_is_unique(db, self.code, exclude_division_id=self.id)
```

**Points clés** :
- **Le module `core/` n'importe pas les modèles au niveau du fichier**, seulement à l'intérieur de la fonction : `division.py` et `group.py` l'importent tous les deux, un import de niveau module créerait un cycle.
- **Les deux `@constrains()` restent nécessaires** : une contrainte posée d'un seul côté ne verrait pas l'écriture faite de l'autre. C'est le pendant de la leçon de la section H — une garantie ne doit pas dépendre de la porte par laquelle on entre.
- **La règle refuse, elle ne corrige pas.** La normalisation (`sanitize_sts_code`) est un utilitaire distinct, appelé par les seuls **générateurs** de noms (`compute_group_name`) pour qu'un nom auto-généré soit conforme par construction. Un nom saisi à la main, lui, est rejeté et non réécrit silencieusement — c'est justement le reproche que l'on peut faire à une troncature opérée à l'export, sans prévenir.

**Quand l'employer** : dès qu'une règle métier porte sur un **espace de valeurs partagé par plusieurs tables** (identifiants de structures ici, mais aussi bien des codes de ressources qui devraient rester distincts entre eux). Pour une règle qui ne concerne qu'un seul modèle, un `@constrains()` local suffit — ce module n'a pas vocation à devenir un dépotoir à validations.

### AB. Lecture de Fichier Externe : Parseur Pur + Wizard (`sts_flux.py` / `wizard_sts_import.py`)

**Le pattern** : quand l'application ingère un fichier d'un format qu'elle ne maîtrise pas, la lecture et l'écriture sont **deux modules séparés**.

- **`core/<format>.py` — le parseur, pur** : fichier → dataclass/dicts. Aucun import de modèle, aucune session, aucun `db`. Il ne connaît ni les correspondances ni les règles métier. Il lève une exception dédiée (`StsFluxError`) dont le message est directement affichable à l'utilisateur final.
- **`models/wizard_<action>.py` — l'écriture** : résolution des correspondances, contrôles bloquants, création/mise à jour.

**Ce que la séparation achète** :
- Le parseur se teste **sans base** — `test_sts_flux.py` ne monte aucune session, 17 tests en 0,03 s.
- Le format est reconstitué par rétro-ingénierie, donc **faux par endroits** : le jour où un vrai fichier le corrigera, un seul module change, et ses tests disent immédiatement ce qui casse.
- Les fichiers d'exemple servent de fixtures partagées (`backend/tests/fixtures/`), reprises du dossier d'analyse où elles sont validées contre les schémas XSD.

**Contrôles bloquants avant toute écriture**, dans le wizard et non dans le parseur : un import qui se trompe d'année ou d'établissement mélange deux structures pédagogiques sans qu'aucune contrainte du modèle ne s'en aperçoive. Ces contrôles appartiennent au métier, pas à la lecture du fichier.

**Aperçu et exécution partagent le même calcul** (`_build_plan`, appelé par `rpc_analyze` et par `rpc_import`) : deux fonctions distinctes finiraient par diverger, et l'utilisateur validerait un aperçu qui ne correspond plus à ce qui sera écrit. Même principe que `_compute_specialty_plan` (section M).

**Une étape accepte les nœuds de layout, pas seulement des champs.** `{type: "group", string, children}`, `separator`, `newline`, `notebook`/`page` se mêlent aux champs d'une étape exactement comme dans un `formConfig.fields` classique. Deux pièges se referment là-dessus, et tous deux échouaient *en silence* :

- **`type` porte deux vocabulaires.** Sur un nœud de layout c'est sa nature (`group`…), sur un champ c'est son widget (`boolean`, `html`…). `parseLayoutElement` (`GenericForm.vue`) reconnaissait une référence de champ par `elem.key && !elem.type` : un `{key, label, type: "boolean"}` posé dans un groupe était donc rejeté, et disparaissait sans message. Le test porte désormais sur l'appartenance à `LAYOUT_NODE_TYPES`.
- **GenericForm attend DEUX listes, une étape n'en déclare qu'une.** `fields` est la liste plate où il résout chaque `key` ; `formConfig.fields` est l'arbre de disposition. `GenericWizard.vue` dédouble donc la liste de l'étape (`flattenStepFields` + `stepLayout`) — sans quoi un groupe s'affiche, mais vide. `stepLayout` vaut `undefined` quand l'étape ne déclare aucun nœud de structure : les étapes existantes retombent alors sur le repli habituel, tous les champs à plat, comportement strictement inchangé.

**La clé d'un champ de saisie doit exister dans `_fields`.** Un champ d'affichage (`html`, tableau d'aperçu) peut légitimement n'être alimenté que par le résultat d'un RPC fusionné dans le brouillon ; un champ de saisie, lui, tire sa valeur INITIALE du modèle — absent de `_fields`, il n'est ni sérialisé par `read()` ni déclaré au schéma, donc la case part décochée quel que soit le défaut Python, sans le moindre avertissement. `test_generic.py::TestChampsDesWizards` verrouille la règle pour tous les wizards, groupes traversés.

**Le fichier transite par le formulaire, pas par la base.** Un `TransientModel` ne persiste rien : le champ `type: "binary"` (section Q) est déclaré dans `_fields`, et `rpcParams` le repasse d'une étape à l'autre depuis l'état du formulaire côté navigateur. Aucune table temporaire, aucun nettoyage à prévoir.

### AC. Écriture de Fichier Externe : Audit, Arbre, Schéma (`sts_audit.py` / `sts_export.py`)

**Le pattern**, symétrique de la section AB : produire un fichier destiné à un système tiers se fait en **trois modules purs**, dans cet ordre — l'audit, la sérialisation, la validation.

- **`core/<format>_audit.py` — l'audit, pur** : il lit la base et renvoie des dictionnaires d'anomalies à deux sévérités (bloquant / avertissement). Il n'écrit rien et ne construit aucun XML. Le wizard l'appelle seul pour son écran d'audit, puis **le rejoue** au moment de générer — entre les deux, l'utilisateur a pu corriger dans un autre onglet, ou aggraver.
- **`core/<format>_export.py` — la sérialisation, pure** : elle lit la base et renvoie une chaîne. Elle n'écrit sur aucun disque et **n'appelle pas l'audit** ; c'est le wizard qui enchaîne les deux.
- **`core/schemas/<format>.xsd` — le schéma**, copié depuis le dossier d'analyse, appliqué au document fini.

**Jamais de concaténation de chaînes pour produire du XML.** Le document se construit avec `xml.etree.ElementTree` : c'est l'arbre qui garantit l'échappement des `&` et des `<`, la fermeture des balises et l'encodage. Un `f"<TAG>{valeur}</TAG>"` marche jusqu'au jour où un libellé contient une esperluette.

```python
racine = ET.Element("EDT_STS")
...
ET.indent(racine, space="  ")
contenu = f'<?xml version="1.0" encoding="UTF-8"?>\n{ET.tostring(racine, encoding="unicode")}\n'
validate_against_schema(contenu)   # filet de sécurité, pas contrôle de saisie
```

**La validation par schéma est un filet, pas un contrôle de saisie.** Elle vient en dernier et lève une exception dédiée (`StsExportError`). Un document non conforme signale un défaut **du module**, pas une donnée mal saisie : les erreurs de données, elles, ont été attrapées bien avant par l'audit, qui sait dire *quel* enseignant ou *quelle* matière est en cause. D'où une règle de partage : **tout contrôle de format exigé par le schéma appartient à l'audit** (identifiant numérique, code sur six caractères), sinon l'utilisateur reçoit un échec de validation qui ne parle que du document.

**Une section vide est une section à retirer.** Un schéma qui exige au moins un enfant transforme une coquille vide en document invalide : les fonctions d'écriture renvoient un booléen et l'appelant retire le nœud qu'il vient d'ajouter (`parent.remove(noeud)`) plutôt que de laisser passer une structure creuse.

**Un nom inconnu ne s'écrit pas ; une présence incertaine se déclare facultative.** Le format est reconstitué par rétro-ingénierie, et les deux incertitudes ne se traitent pas pareil. Quand le **nom** de la balise est inconnu, elle reste en commentaire « MANQUE À PRIORI » dans le schéma et n'est ni déclarée ni écrite : lui inventer un nom serait pire que de se taire. Quand le nom est établi ailleurs et que seule sa **présence** est supposée, elle est déclarée `minOccurs="0"` et écrite — un élément facultatif jamais rencontré ne coûte rien, alors qu'un schéma fermé qui l'ignore ferait rejeter un fichier authentique qui le porterait.

### AD. Nomenclature Fermée : un Champ Jamais Modifiable par l'API (`StsComplianceMixin`)

**Le besoin** : trois tables de référence (`Modality`, `RefElectionMethod`, `RefWeightingCoefficient`) mélangent des lignes qui appartiennent à une nomenclature nationale (`is_sts_compliant=True`, seedées une fois pour toutes) et des lignes ajoutées librement par un établissement, non garanties acceptées à la remontée STS-web. Le booléen qui les distingue doit être **visible** (l'utilisateur doit comprendre pourquoi une ligne ne se supprime pas) mais **jamais modifiable** par l'API, dans aucun sens — sans quoi n'importe qui pourrait se déclarer conforme.

**Pourquoi ce n'est pas un `@constrains` classique.** La tentation naturelle est un `@constrains('is_sts_compliant')` qui compare l'ancienne valeur à la nouvelle et refuse un changement réel. Le problème est un piège d'ordonnancement de `CRUDMixin` : `create()`/`update()` font déjà `db.flush()` **avant** d'exécuter la boucle des `@constrains()` (base.py) — au moment où la contrainte s'exécute, `self.is_sts_compliant` porte déjà la NOUVELLE valeur, flushée, et l'ancienne est perdue. Une vérification empirique confirme que `sqlalchemy.orm.attributes.get_history()` ne rattrape pas ce cas : après un `flush()`, l'historique d'un attribut réassigné à la MÊME valeur affiche `has_changes() == True` (SQLAlchemy suit l'appel à `setattr()`, pas une différence de valeur), rendant impossible de distinguer un renvoi inoffensif d'un vrai changement.

**Le pattern retenu** : surcharger `create()`/`update()`/`delete()` **avant** l'appel à `super()`, exactement comme `HasUserAccount` (§17.A) — la valeur ancienne (`self.is_sts_compliant`) est encore intacte à ce moment-là.

```python
class StsComplianceMixin:
    @classmethod
    def create(cls, db, vals):
        if vals.get("is_sts_compliant"):
            raise ValueError("...")
        return super().create(db, vals)

    def update(self, db, vals):
        # Lu AVANT super().update(), qui écraserait déjà self.is_sts_compliant.
        if "is_sts_compliant" in vals and bool(vals["is_sts_compliant"]) != self.is_sts_compliant:
            raise ValueError("...")
        return super().update(db, vals)

    def delete(self, db):
        if self.is_sts_compliant:
            raise ValueError("...")
        return super().delete(db)
```

**Points clés** :
- **Une valeur identique n'est pas un changement, et doit passer silencieusement.** Un `GenericForm`/`GenericList` réémet l'enregistrement complet à chaque sauvegarde, champs en lecture seule compris (voir `handleSubmit`, GenericForm.vue : `props.fields.forEach(field => submitPayload[key] = localModel.value[key])`) — bloquer toute PRÉSENCE de la clé rendrait ces lignes impossibles à modifier, ne serait-ce que pour renommer un libellé. D'où la comparaison de valeur (`update`) plutôt qu'un simple test de présence.
- **Seul un `INSERT` SQL brut peut écrire `True`.** Les seeds de `init_db.py` (`db.execute(text("INSERT INTO ..."))`) ne passent jamais par `create()`, donc jamais par ce garde-fou — c'est le seul chemin qui échappe à `receive_before_insert`/`receive_before_update` (base.py), déjà établi ailleurs dans ce projet pour les booléens "système" (voir feedback mémorisé : les seeds bruts contournent les défauts Python).
- **`ondelete=RESTRICT` protège l'usage, le mixin protège le statut.** Les deux sont indépendants et complémentaires : une ligne référencée par un `Course` ne se supprime pas (FK), une ligne conforme ne se supprime pas non plus **même non référencée** (mixin) — deux raisons distinctes de refuser.
- **Testé une seule fois** (`TestStsComplianceMixin`, `test_sts_export.py`), sur un seul des trois modèles : les trois partagent le même mixin sans logique propre, un doublon des tests n'aurait rien vérifié de plus.

**Quand l'employer** : dès qu'un booléen "certifié/officiel" doit rester visible en lecture mais totalement hors d'atteinte de l'API en écriture, sur une ou plusieurs tables. Pour un champ qu'il suffit de rendre `readOnly` côté UI sans garantie backend, `info={"readOnly": True}` seul suffit — ce mixin est réservé aux cas où la garantie doit tenir même contre un appel API direct.

### AE. Désactiver la Pagination (`listConfig.enableFrontEndPagination`, `GenericList.vue`)

**Le besoin** : certains panneaux (ex: une liste de préférences bornée par nature, jamais assez longue pour justifier de naviguer par pages) n'ont aucun intérêt à afficher une barre de pagination — elle n'occuperait que de la place pour un contrôle sans objet.

**Déclaration** : `listConfig.enableFrontEndPagination?: boolean` (défaut `true`, non-breaking pour tout panneau existant). À `false` :
- `perPage` est forcé au sentinel `PAGINATION_ALL` dès l'initialisation du composant, et à chaque restauration depuis l'URL (un `perPage` restauré ne peut pas contourner ce forçage) — c'est la MÊME position que "Tout" dans le sélecteur "Afficher N par page".
- La barre du bas (`.list-pagination` — badge d'éléments, sélecteur de taille de page, navigation de page) est entièrement masquée (`v-if`), devenue sans objet : plus de page à naviguer, plus de taille de page à choisir.

**`PAGINATION_ALL` est un sentinel de POSITION dans le sélecteur, jamais une taille de page réelle.** C'est le piège corrigé à l'introduction de ce paramètre : plusieurs endroits de `GenericList.vue` qui paginent (`totalPages`, `paginatedItems`, `pagedTreeRootRows` en mode arbre, `pagedGroupTree` en mode groupé) comparaient déjà `perPage.value === 10000` en dur pour détecter "Tout" et court-circuiter vers l'ensemble COMPLET (non tronqué) — correct par construction, mais fragile : un magic number répété à plusieurs endroits, sans garantie qu'un futur point de pagination s'en souvienne. Centralisé désormais dans une constante nommée (`PAGINATION_ALL = 10000`) et un computed dédié (`isUnlimitedPerPage`), pour qu'il n'existe plus qu'UN SEUL endroit à faire confiance — et pour que la règle soit explicite : quelle que soit la taille réelle de la ressource (bien au-delà de 10000 lignes y compris), "Tout"/`enableFrontEndPagination: false` affiche l'intégralité du jeu filtré, jamais tronqué à cette valeur. La performance sur un très grand jeu plat (non groupé, non arbre) reste assurée par le rendu virtuel (voir section C ci-dessus, `isVirtualMode`), pas par une troncature.

### AF. Redimensionnement unifié des panneaux (`useDragResize.ts`, `ResizeHandle.vue`)

Un seul geste de redimensionnement dans toute l'application (lot 0 de
[archive/reflexion_integration_llm.md](archive/reflexion_integration_llm.md), §7). Avant, il était écrit trois fois,
avec trois rendus et des couleurs en dur qui ne suivaient pas le thème sombre.

- **`composables/useDragResize.ts`** : le geste seul. Suivi de la souris image par image
  (`requestAnimationFrame`), curseur `col-resize` et sélection de texte suspendue pendant le
  glissement, nettoyage garanti (fin du glissement ou démontage). L'appelant reçoit le
  déplacement le long de son axe (`onMove(delta)` ; `axis: 'y'` pour un geste vertical, curseur
  `row-resize`) et décide de ce qu'il change. `useResizableWidth`
  couvre le cas d'une seule largeur bornée, avec le sens selon le côté de la poignée (`edge`) et
  des bornes évaluées au début de chaque glissement.
- **`components/ResizeHandle.vue`** : la poignée. Zone de saisie de 8 px posée à cheval sur une
  bordure (`edge` : `left`, `right`, ou `center` quand le parent est lui-même un séparateur de
  1 px), sans place dans la mise en page ; au repos, seule la bordure du panneau se voit ; ligne
  d'accent de 3 px (`--color-accent`) au survol après 150 ms et pendant le glissement.
  `orientation: 'horizontal'` la couche sur une bordure horizontale (panneaux empilés).
- **Utilisateurs** : `SplitPanel.vue` (séparateur de 1 px entre panneaux, qui remplace la
  gouttière de 10 px ; chaque panneau garde 150 px), `GridContainer.vue` (liste des cours à placer,
  de 200 px à la largeur qui laisse 300 px à la grille, 800 px au plus), `BaseGrid.vue` (colonnes
  des jours, 100 px au moins, en partant de la largeur réelle de l'en-tête), et le panneau de
  l'assistant (module `llm_base`).
- **Panneaux empilés (`layout: "HORIZONTAL"`, 2026-12-28).** `layout` d'un écran (`ui.json`) valait
  toujours `VERTICAL` (panneaux côte à côte, bordures verticales) ; `HORIZONTAL` les empile
  (`SplitPanel.vue`, classe `is-horizontal`). Chaque panneau prend sa `height` (pourcentage) — sinon
  une part égale —, le dernier prend toujours le reste, et la poignée glisse verticalement (120 px
  au moins par panneau). Un panneau peut porter un `title`, affiché en tête de sa carte et traduit
  comme tout `title` : il nomme chaque liste quand l'écran en superpose plusieurs. Sur téléphone, les
  panneaux restent affichés un à la fois, comme côte à côte.

### AG. Barre d'outils compacte (`useCompactToolbar.ts`)

**Le besoin** : dans un panneau étroit, la barre d'actions d'une liste débordait et les derniers
boutons (« Importer / Exporter », « Imprimer ») disparaissaient, coupés par le panneau. Choix
retenu (spec FR-018) : plutôt qu'un menu de débordement, **tous** les boutons passent en icône
seule dès que la barre déborde — chaque bouton reste à sa place, la mémoire du geste est préservée.

**Mécanisme** (`frontend/src/composables/useCompactToolbar.ts`, `useCompactToolbar(barRef)` →
`{ compact }`) : on réaffiche les libellés (`compact = false`), on attend le rendu (`nextTick`),
puis `compact = scrollWidth > clientWidth + 1`. Les deux mises à jour tiennent dans la même tâche
(microtâches de Vue) : rien n'est peint entre les deux, aucun clignotement. Mesuré plutôt qu'un
seuil CSS (container query), car la largeur utile dépend de ce que la barre contient à cet instant
(badge de sélection, menus présents selon les droits). Déclencheurs : `ResizeObserver` (largeur de
la barre) et `MutationObserver` (`childList`, `characterData` : un badge apparaît, un compteur
change). Basculer en compact ne change qu'une classe sur la barre — un attribut, non observé : pas
de boucle.

**Contrat CSS de l'appelant** : la barre a `white-space: nowrap` (un libellé doit faire déborder,
pas passer à la ligne) et `overflow: hidden` ; sous `.is-compact`, elle masque les `.toolbar-label`
et les `.btn-text` de `BaseButton`, et affiche les `.toolbar-compact-only` (ex. « ✓ 3 » à la place
de « 3 sélectionné(s) »). Chaque bouton garde un `title` (infobulle) portant son libellé.
Tous les éléments de la barre d'actions de la liste ont la même hauteur que `.btn` (`min-height:
32px`) : les pastilles « Regrouper par », « Filtrer », « Vue arbre / Vue liste » et le badge de
sélection gardent leur forme arrondie mais reçoivent ce `min-height`, pour une barre alignée.

**Utilisateurs** : la barre d'actions de `GenericList.vue` (les libellés de
`GenericListGroupByPicker`/`GenericListFilterPicker` portent `.toolbar-label`), et l'en-tête de
`GenericForm.vue` (§ AH), où le titre ne rétrécit (`flex-shrink: 0`) qu'une fois la barre compacte
— c'est son débordement qui la fait passer en compact ; ensuite seulement il se tronque.

### AH. En-tête d'actions de la fiche (`GenericForm.vue`, `actionsPlacement`)

**Le besoin** : la fiche avait un en-tête qui ne portait qu'un titre (« Modifier l'élément ») et un
pied de page de boutons — deux barres pour peu de chose. Façon Odoo (spec FR-019), les actions
montent dans l'en-tête et le pied disparaît.

**Disposition** (prop `actionsPlacement`, `'header'` par défaut) : titre à gauche — le
`display_name` de l'enregistrement (lu sur `props.modelValue`, jamais saisi), sinon `title` ; à
droite, `DropdownMenuButton` « Actions » (actions métier, puis les rapports sous une section
« Imprimer » — `DropdownMenuItem.section`, intitulé affiché avant la première entrée de chaque
section —, et **Supprimer en dernière entrée**, à part et en rouge — `DropdownMenuItem.separated`
et `.danger` ; mêmes conditions que l'ancien bouton, `canDelete`, et même confirmation), puis
Annuler (`secondary`) et Enregistrer (`primary`) en `iconOnly`. Supprimer n'est plus une icône de
l'en-tête : posée à côté d'Enregistrer, une action destructrice se déclenchait trop facilement par
mégarde. Le pied de page de l'assistant (`actionsPlacement="footer"`) garde son bouton. Le bouton Enregistrer est hors du `<form>` : `type="submit" form="<id>"` (id stable par
`useId()`) l'y rattache et garde la validation native. Hauteur alignée sur la barre d'actions des
listes (padding 4px 12px, boutons compacts).

**Visibilité** : dans le panneau, Enregistrer/Annuler n'apparaissent que si `isDirty` (§ AI) ou en
création ; dans une popin (`inline` faux), toujours — Annuler y remplace l'ancienne croix de
fermeture. **Ctrl+S** (`requestSubmit()`, donc validation native comprise) : seulement pour une
fiche à `saveHandler`, et seulement si le focus est dans la fiche ou nulle part — pas dans un
assistant ouvert par-dessus. Pas de raccourci Échap pour Annuler : Échap ferme aussi les listes
déroulantes, un abandon de saisie sans confirmation y serait trop facile.

**L'assistant** (`GenericWizard.vue`) passe `actionsPlacement="footer"` : il garde son pied de page
(« Précédent » par le slot `actions-start`, bouton de soumission libellé par l'étape).

**Impression partagée** : `services/reportPrint.ts::runReportAction` (téléchargement + message
d'erreur, file d'impression pleine en simple information) sert à `ReportPrintMenu.vue` (pied de
page de la fiche), au menu « Actions » de la fiche et à celui de la liste (§ AK).

### AI. Garde des modifications non enregistrées (`useUnsavedChanges.ts`)

**Le besoin** (spec FR-020) : une saisie en cours ne doit jamais être perdue sans le savoir. Choix
retenu : une **confirmation** plutôt qu'un enregistrement automatique à la Odoo — un enregistrement
a ici des effets de bord (confirmation d'impact, contrôles de chevauchement, champs recalculés), et
une frappe accidentelle ne doit pas partir en base ; quand l'enregistrement automatique échoue,
Odoo finit d'ailleurs lui aussi par demander.

**Détecter la saisie** (`GenericForm.vue`) : `pristineSnapshot`, instantané normalisé des champs de
la fiche (`props.fields`) dans leur état enregistré, comparé à `localModel` (`isDirty`). Il ne
s'appuie pas sur `initialModelValue`, qui suit la saisie : chaque frappe remonte au parent
(`update:modelValue`) et redescend aussitôt en props — l'**écho** de notre propre saisie, reconnu
(`JSON.stringify(props.modelValue) === oldLocalModelStr`) pour ne pas déplacer la référence. Elle
est posée au chargement d'un autre enregistrement, et après un enregistrement réussi (après
`nextTick`, le temps que la réponse du serveur redescende). Tous les onglets partagent `localModel` :
une modification sur l'onglet A est vue depuis l'onglet B. Normalisation : `null`, `undefined`, `''`
et `[]` sont équivalents (un widget peut réécrire une valeur vide au montage). **Relations
possédées** (`OwnedRelationField`) : le serveur fournit une liste d'ids, que le widget remplace au
montage par les lignes complètes (mêmes ids) ; un `watch` adopte ces lignes comme état enregistré
du champ, pour que les modifications faites ensuite dans les lignes comptent (faux positif
constaté sur la fiche MEF).

**Savoir si l'enregistrement a abouti** : un `emit('submit')` ne rend aucun résultat. Prop
`saveHandler: (payload) => Promise<boolean>` — `App.vue::onSubmitGeneric` renvoie désormais
`true`/`false`. `submitForm()` : champs obligatoires (`validateRequiredFields`, qui bascule sur
l'onglet en défaut), contraintes natives (`checkValidity`/`reportValidity`), puis `saveHandler`. Sans
`saveHandler` (étape d'assistant), comportement inchangé : `emit('submit')`.

**Le registre** (`composables/useUnsavedChanges.ts`, état au niveau du module) : une fiche à
`saveHandler`, non `headless`, s'inscrit au montage comme source `{ isDirty, save, discard }`.
`confirmLeave()` : aucune source modifiée → `true` immédiat ; sinon `UnsavedChangesDialog.vue`
(montée une fois dans `App.vue`) — Enregistrer (`save()` de chaque source ; un refus → `false`, on
reste), Abandonner (`discard()`, retour à l'état enregistré), Rester. Une demande arrivée pendant
qu'une question est posée reçoit la même réponse (un clic de ligne émet à la fois `row-click` et
`selection-change`). `discardUnsavedChanges()` abandonne sans demander (l'enregistrement vient
d'être supprimé : sans quoi la sélection qui change ensuite redemanderait). **Source « page seule »**
(`pageOnly: true`, 2026-12-29) : elle ne compte que pour `beforeunload` (`hasUnsavedChangesOnPage`),
jamais pour `confirmLeave()` ni `discardUnsavedChanges()`. C'est le cas du calcul fait dans le
navigateur (`useClientSolve.ts`, §9.K point 7) : il survit à un changement d'écran, mais meurt avec
l'onglet ; rien à enregistrer ni à abandonner, seule la boîte du navigateur s'affiche.

**Points de navigation gardés** :
- menu (`NotebooksTree.vue::onLeafClick`, hors feuille « action » dont l'assistant s'ouvre
  par-dessus l'écran) ;
- sélection de la liste principale (`GenericList` prop `beforeSelectionChange`, appelée dans le
  `watch(selectedIds)` ; refus → la sélection revient à la dernière annoncée ; une sélection
  identique n'est plus réannoncée, elle rechargerait la fiche par-dessus la saisie) ;
  `App.vue::onRowClickGeneric` (ignore un clic sur la fiche déjà ouverte) et `onAddGeneric` ;
- retour/avancée du navigateur (`onPopState`) : l'adresse a déjà changé quand `popstate` arrive ;
  si l'on reste, l'adresse de l'écran affiché est réécrite (`buildUrl` depuis l'état courant) ;
- lien d'un module (`AppHost.navigate`) ;
- sortie du navigateur (rafraîchissement, fermeture, autre adresse, déconnexion) :
  `installBeforeUnloadGuard()` — `beforeunload` n'autorise que la boîte du navigateur, texte
  imposé, sans enregistrement possible.

### AJ. Supprimer une sélection (`POST /api/generic/{ressource}/bulk_delete`)

**Le besoin** (spec FR-021) : jusqu'ici, on ne supprimait qu'un enregistrement à la fois (corbeille
de chaque ligne, menu « Actions » d'une fiche) ; en édition groupée, la suppression était
simplement masquée.

**Serveur** (`core/api/generic.py::make_bulk_delete_endpoint`) : `{ids}` → `model.browse(db, ids)`
puis `record.delete(db)` pour chacun, dans la transaction de la requête (`get_db` valide à la fin,
annule tout à la première exception) : **tout ou rien**. Une boucle côté interface sur
`DELETE /{id}` laisserait, au premier refus, les lignes précédentes déjà supprimées. `browse()` et
non `read()` : les ids sont désignés, un seul inaccessible ou disparu et la requête est refusée
(403) plutôt que réduite en silence. Mêmes droits (`unlink`) et mêmes cascades que la suppression
unitaire (`CRUDMixin.delete`). Une ligne de la sélection peut disparaître en cascade d'une autre
(une salle et son groupe) : son existence est revérifiée en base juste avant sa propre
suppression, et elle est alors sautée.

**Interface** :
- `api.deleteGenericItems(ressource, ids)` ;
- `GenericList` : prop `bulkDelete` (le parent sait supprimer une sélection) → entrée « Supprimer
  les N lignes sélectionnées » (`danger`, `separated`) en dernière position du menu « Actions » de
  la barre (§ AK) dès qu'une ligne est sélectionnée, sauf `listConfig.disableDelete` ; émet
  `delete-many` avec les lignes sélectionnées. Seule la liste principale d'`App.vue` le reçoit ;
- `GenericForm` : en édition groupée, entrée « Supprimer les N éléments » (`danger`, `separated`)
  en fin de menu « Actions », sauf `formConfig.deletable: false` ; émet `delete-many` avec
  `selectedRecords` ;
- `App.vue::deleteRecords(items)` : chemin unique, un ou plusieurs enregistrements — confirmation
  (`ConfirmModal`), puis `DELETE /{id}` pour un seul ou `bulk_delete` pour plusieurs ;
  `discardUnsavedChanges()` (§ AI) avant le rechargement de la liste, pour que la sélection qui se
  vide ne redemande rien. Si la suppression a des effets ailleurs, le serveur les annonce (409) et
  les applique dans la même transaction : voir « Suppression avec impact » ci-dessous.

**Suppression avec impact, en une seule transaction** (audit d'architecture du 2026-12-29, SEP-4).
Supprimer un professeur, un personnel non enseignant, une salle, une classe ou un groupe retire de la
grille les cours **placés** qui l'utilisent (`timeslot_id` vidé, exigences de salle vidées : la place
avait été trouvée avec cette ressource). Avant, l'interface orchestrait la règle en deux
transactions — `simulate-change`, confirmation, `apply-change`, puis le `DELETE` générique — : une
suppression refusée laissait la grille déjà modifiée, l'interface détenait la correspondance entre
ressource et classe Python, `apply-change` oubliait les personnels non enseignants, et un `DELETE`
direct n'appliquait pas la règle. Désormais :
- **la règle est dans le `delete()` du modèle** : extensions `timetable_base` de `Teacher`,
  `NonTeachingStaff`, `Division`, `Group`, et `Classroom` (`timetable_base/models/
  placement_impact.py::unplace_courses`), avant `super().delete()`, dans la même transaction.
  Toute suppression l'applique — interface, API, code, sélection (`bulk_delete`) — et une
  suppression refusée (une partie de classe utilisée par un cours, par exemple) ne laisse aucun cours
  retiré. Les cours sont retirés en mode système, comme une cascade (`CRUDMixin.delete`) :
  l'utilisateur a le droit de supprimer la ressource ; la conséquence s'applique aussi aux cours
  qu'il ne voit pas ;
- **l'impact est annoncé par le mécanisme générique de confirmation** (§ 33.F) :
  `CRUDMixin.delete_confirmations(db)` (None par défaut, complété par chaque extension avec
  `merge_confirmations`), appelé par `generic.py::require_delete_confirmation` sur `DELETE /{id}`
  et `bulk_delete` (effets des enregistrements fusionnés, sans doublon) : sans
  `?confirmations=…`, **409** `confirmation_required`, rien n'est écrit. Les cours que l'utilisateur
  peut lire sont nommés (nom et créneau), les autres seulement comptés ;
- **l'interface** (`services/api.ts::deleteGenericItem(s)`) ouvre `SaveConfirmationDialog` (titre
  « Cours retirés de la grille », liste des cours, bouton « Supprimer et retirer de la grille » en
  couleur d'alerte), puis rejoue la même suppression, confirmée ; le résultat porte alors
  `confirmed: true`, et `App.vue` recharge les données des modules (la grille). Refuser lève
  `ConfirmationCancelledError`, qui n'est pas notifiée comme une erreur. Toute suppression
  générique en profite (`GenericListModal`, `PeriodTransitionManager`…). La confirmation générique
  (`ConfirmModal`) reste demandée d'abord : une suppression à impact demande donc deux validations,
  la seconde montrant les cours touchés ;
- supprimés : les routes `POST /api/timetable/structures/simulate-change` et `apply-change`, le
  crochet de module `deleteImpact`, `ImpactConfirmDialog.vue`, `api.simulateChange`/`applyChange`
  (et avec eux le dédoublonnage par `session.id` d'`App.vue`, jamais effectif puisque la route
  renvoyait `session_id` — bogue de la section 1.4 de l'audit).

Tests : `backend/tests/test_delete_impact.py` (pour chacune des cinq ressources : 409 sans rien
modifier, puis suppression confirmée qui retire le cours ; sans impact, pas de confirmation ;
sélection aux effets fusionnés ; suppression refusée qui laisse la grille intacte ; règle appliquée
par un appel Python direct ; cours illisible compté sans être nommé ; anciennes routes en 404).

**Ligne pas encore enregistrée** (2026-12-26). Une ligne ajoutée en saisie directe porte un id
provisoire « new_… » tant que le serveur ne l'a pas créée (`utils/draftRecords.ts`,
`isDraftRecord`). Elle n'existe que dans la page : `GenericListRow.vue` lui donne, à la place de la
corbeille, un bouton « Annuler l'ajout » (icône `rotate-ccw`), proposé même quand la suppression
est désactivée ; il émet le même `delete`, et `deleteRecords` (`App.vue`) retire la ligne de la page
sans confirmation ni appel au serveur. Auparavant, `deleteRecords` ne gardait que les ids numériques
et s'arrêtait sans rien faire : la corbeille d'une telle ligne était muette. La liste du panneau
détail passe par le même chemin (`onDeleteDetailGeneric`) : `deleteRecords` reçoit la ressource et la
liste visées (`DeleteTarget`) ; pour le panneau détail (`isMain` faux), ni la fiche ni la liste
principale ne sont touchées, les lignes supprimées sont retirées de la liste détail. Auparavant, la
liste détail n'écoutait pas `delete` (sans effet visible : le seul panneau détail, « Services par
classe », désactive la suppression). Test : `GenericList.draftRow.test.ts`.

### AK. Menu « Actions » de la barre de liste (`GenericList.vue`)

**Le besoin** : la barre d'actions de la liste alignait jusqu'à trois boutons d'action à part
(« Supprimer », « Importer / Exporter », « Imprimer »), chacun avec son style et sa place, à côté des
outils d'affichage (sélection, « Regrouper par », « Filtrer », vue arbre). Comme l'en-tête de la
fiche (§ AH), les actions sont regroupées dans **un seul menu « Actions »** (icône engrenage), posé
à droite de la barre ; à gauche ne restent que les outils d'affichage.

**Entrées, dans l'ordre** (`actionsMenuItems`, un seul `DropdownMenuButton`, classe
`.list-actions-menu`) :
1. **Actions groupées métier** : les actions `type: "bulk_api"` du modèle (les mêmes que
   `GenericPivot.vue`, § 15.L), seulement s'il y a une sélection et si leur `condition` — évaluée
   sur le tableau `records` des lignes sélectionnées — est vraie. Appel identique à celui du
   pivot : `api.callClassMethod(ressource, action.id, { kwargs: { ids } })`, puis
   `resource:mutated` pour recharger la liste ; un échec s'affiche en notification. Les actions
   unitaires (`api`, `wizard`) restent dans la fiche : elles portent sur un seul enregistrement.
   Les actions `type: "bulk_wizard"` (ci-dessous) se rangent au même endroit, sous les mêmes
   conditions.
2. **Section « Imprimer »** : les rapports (`type: "report"`), lancés par
   `services/reportPrint.ts::runReportAction` sur la sélection, sinon toute la liste accessible
   (§ 22.D). L'intitulé de section porte le nombre de lignes sélectionnées (« Imprimer (2) »), et
   chaque entrée l'infobulle de la portée.
3. **Section « Importer / Exporter »** (ou « Exporter », « Importer » selon les capacités, § 29.E) :
   exports puis import, même portée et même compteur que l'impression pour les exports.
4. **Dupliquer la sélection** (§ AM) : « Dupliquer la ligne sélectionnée » / « Dupliquer les N
   lignes sélectionnées », à part (`separated`).
5. **Supprimer la sélection** (§ AJ) : dernière entrée, à part et en rouge (`separated`, `danger`),
   « Supprimer les N lignes sélectionnées ».

**Assistant lancé sur la sélection (`type: "bulk_wizard"`)**. Une action groupée qui demande une
confirmation, des réglages ou un suivi de calcul ne peut pas être un simple `bulk_api` : il lui
faut un assistant. Plutôt que de dupliquer un assistant existant pour chaque liste, l'action
désigne l'assistant d'une autre ressource, avec la même forme qu'une feuille `action` du menu
(`ui.json`). Premier usage, le placement automatique d'une sélection de cours
(`CourseSolverActions`, `timetable_solver/wizards/course_placement.py`) :

```python
__actions__ = [{
    "id": "place_selected_courses",
    "label": N_("Placer automatiquement la sélection"),
    "type": "bulk_wizard",
    "resourceKey": "wizard_course_placements",   # ressource (singleton) qui porte l'assistant
    "actionId": "start_course_placement",        # action `wizard` de cette ressource
    "condition": "records.some(r => !r.is_pinned)",
}]
```

**Déclarer l'action depuis un autre module.** Une `ModelExtension` qui déclare `__actions__` passe
devant la liste du modèle (core/modules/extension.py) : elle la reprend donc
(`__actions__ = [*Course.__actions__, {...}]`). Module désactivé, `active_attribute` revient à la
liste d'origine.

**La fiche n'affiche pas les actions groupées.** `GenericForm.vue::formActions` écarte `bulk_api`
et `bulk_wizard`, comme `report`. Avant, elles n'y étaient masquées que parce que leur `condition`
lit `records`, absent d'une fiche (erreur d'évaluation = action cachée) : une action groupée sans
condition y serait apparue, sans effet au clic.

- **Lancement** : la liste appelle `getAppHost().triggerAction({ resourceKey, actionId, context })`,
  le même chemin qu'une feuille `action` du menu (`App.vue::onTriggerAction`, instance invisible de
  `GenericForm` qui ouvre l'assistant). Passer par l'hôte plutôt que par un événement de composant
  fait marcher l'action dans toute liste générique (écran, fenêtre `GenericListModal`…), sans
  câblage propre à chaque endroit où une liste est montée.
- **Contexte** : `context = { active_model, active_ids }` — la ressource de la liste et les ids
  sélectionnés (les mêmes que `bulk_api`). `onTriggerAction` les verse dans l'enregistrement de
  l'assistant, donc dans le brouillon de `GenericWizard`. L'assistant les lit comme n'importe quel
  champ : une étape déclare par exemple `"rpcParams": {"course_ids": "active_ids"}`. Ouvert depuis
  le menu de gauche, sans sélection, `active_ids` est absent, le paramètre n'est pas envoyé et la
  méthode garde sa valeur par défaut : **un même assistant sert les deux points d'entrée**.
- **Bandeau** : quand le brouillon porte `active_ids`, `GenericWizard` affiche en tête « Porte sur
  les N lignes sélectionnées », pour que le texte d'un assistant écrit pour « tout » ne laisse pas
  croire que la sélection est ignorée. L'appelant peut dire la portée autrement par `scope_label`
  dans le contexte, quand « lignes sélectionnées » serait faux : le volet des cours à placer de la
  grille ouvre l'assistant de placement sur tous ses cours, sans sélection (« Porte sur les 12 cours
  à placer »). Le même contexte peut porter tout autre champ du brouillon (`origin`, `soft_freeze`
  coché d'office…), que l'assistant lit comme les siens (`invisibleExpr: ["|", ["active_ids", "=", false], ["origin", "!=", "unplaced_panel"]]`).
- **Module inactif** : `resourceKey` est au premier niveau de l'action, exprès — `filter_actions`
  (`core/modules/activation.py`) retire déjà toute action dont la ressource appartient à un module
  inactif, sans rien de plus à écrire. Déclarer l'action dans le module de l'assistant (extension
  du modèle visé, comme `ServicePlanning`) la fait de toute façon disparaître avec lui.
- **Droits** : la condition n'est qu'un filtre d'affichage ; la méthode de l'assistant reste seule
  juge (`@requires_access`, règles métier sur les ids reçus).

Le menu est absent quand il n'a aucune entrée (ex. liste transitoire `list_preview` sans rapport
ni capacité). Il suit le mode compact de la barre (§ AG) : icône seule, « Actions » en infobulle.
`ReportPrintMenu.vue` ne sert plus qu'au pied de page de la fiche (`actionsPlacement="footer"`).

### AL. Visualiseur d'emploi du temps : réglages mémorisés, filtres, infobulle, fiche T accrochée

Revue d'ergonomie du 2026-12-23, maquettes dans [`archive/visualiseur_ergonomie/maquettes.html`](archive/visualiseur_ergonomie/maquettes.html)
(règles fonctionnelles : `spec.md`, « Spécifications de l'Architecture de la Grille Temporelle »,
§ 5 et § 6, et US 3). Mécanismes :

- **Panneau « nu » déclaré dans `ui.json`** : `SplitPanel.vue` ne pose ni carte ni marge autour
  d'un panneau qui porte `"bare": true` (en plus de `GenericDashboard`, nu par nature). Le
  visualiseur (`timetable_base.main_grid`) l'utilise : c'est un poste de travail, chaque pixel de
  grille compte. Un autre écran de grille peut l'adopter en une ligne, sans toucher au CSS.
- **Réglages de la grille mémorisés** (`stores/grid.ts`) : mise en page, cours composés
  (compact/détaillé), ciblage auto, placement assisté, volet des cours à placer, semaines affichées
  et période sont lus au démarrage et réécrits à chaque changement dans `localStorage`, sous une
  clé par base (`skolastix.timetableGrid.<base>`) : une période n'a de sens que dans sa base. Une
  valeur illisible ou inconnue retombe sur le défaut ; une période qui n'existe plus dans la base
  est oubliée dès que la liste des périodes est chargée (`timetable.ts`). Les filtres de
  ressources ne sont pas mémorisés.
- **Panneau de réglages** (`GridSettingsPanel.vue`) : bouton engrenage en bout de barre de filtres,
  popover téléporté et positionné par `useFloatingDropdown` (même patron que
  `GenericListFilterPicker.vue`), fermé par Échap ou un clic à l'extérieur. Une pastille sur
  l'engrenage signale un réglage différent du défaut ; semaine et période, qui filtrent les cours,
  ont en plus une puce dans la barre (« Semaine B seule × »). Les choix « Mise en page » et « Cours
  composés » sont des vignettes dessinées (`role="radiogroup"`, flèches du clavier), nom dessous,
  explication en infobulle. Score et « Réinitialiser » y passent, dans une rubrique « Provisoire »,
  par le créneau `settings-extra` de la barre. En mode vœux (`PreferenceGrid`), la barre garde ses
  sélecteurs de semaine et de période en ligne : ils servent à la saisie.
- **Sélecteur de ressources** (`ResourceFilterPicker.vue`) : bouton qui résume la sélection, popover
  avec recherche au fil de la saisie (casse et accents ignorés, `utils/searchText.ts`), sélection
  épinglée en tête, « Seulement » pour isoler une ressource, compteur de cours à placer par
  ressource, clavier (↑ ↓, Espace, Entrée, Échap), flèches ◀ ▶ pour passer à la ressource
  précédente ou suivante quand une seule est choisie. `SearchableMultiSelect` (champ à étiquettes)
  ne convenait pas à un filtre de barre : les étiquettes feraient grandir la barre. Les vues
  enregistrées et le regroupement de la liste sont reportés (feuille de route).
- **Infobulle du placement assisté** (`HeatmapTooltip.vue`) : remplace l'attribut `title` natif
  (texte brut, anglais, invisible pendant un glisser). Le module qui fournit la heatmap
  (`timetable_solver`) complète chaque raison d'un **libellé** et, pour un conflit de ressource, du
  **type de ressource** en cause (`constraintInfo()`, `solver.ts`) ; la grille cherche alors parmi
  les cours placés celui qui partage cette ressource au même moment et l'écrit en clair
  (« Prof X a déjà Maths avec 6B »). La table est côté navigateur parce qu'en mode client la heatmap
  est calculée dans le navigateur, sans passer par le serveur ; elle reprend les libellés de
  `HARD_CONSTRAINT_LABELS` (`timetable_quality.py`), qui reste la source des règles enfreintes
  côté serveur.
- **Carte de chaleur pendant un glisser** : la grille calcule la heatmap du cours sélectionné, ou
  du cours tenu en main pendant un glisser-déposer, même non sélectionné (`heatmapCourseId`).
- **Désélection au clic extérieur** : un clic qui atteint le fond de la grille, du volet ou de la
  barre de filtres sans passer par une commande (bouton, champ, lien, option) vide la sélection ;
  les cartes de cours arrêtent leur clic (`@click.stop`), et la fiche T comme ses menus sont
  téléportés hors de la grille, donc jamais pris pour « extérieur ». Échap fait de même, sauf si
  le focus est dans un champ, un menu ou la fiche T, ou si une fenêtre modale est ouverte.
- **Fiche T accrochée** (`CoursePopin.vue`) : positionnée par Floating UI (`computePosition`,
  `flip`, `shift`, `arrow`, `autoUpdate`) contre la carte du dernier cours sélectionné
  (`[data-course-id]`, posé par `CourseCard.vue`), à droite, à gauche ou dessous selon la place ;
  sans carte visible (cours filtré), elle se place en haut à droite. Glisser son en-tête la
  détache ; un nouveau cours sélectionné la raccroche. Elle se masque pendant un glisser-déposer.

**Performance** (2026-12-30) : cours rangés par créneau, volet des cours à placer virtualisé, mise à
jour ciblée après une modification, plus de copie de la grille au dépôt — voir § 15.AQ.

### AM. Dupliquer des enregistrements (`copy_data`/`copy`, `POST /api/generic/{ressource}/copy`)

**Le besoin** (spec FR-023) : recopier un ou plusieurs enregistrements, comme le « Dupliquer »
d'Odoo, sans écrire un « dupliquer » par modèle. Trois déclarations suffisent, toutes dans le
modèle, et toutes reprises d'Odoo :

| Déclaration | Où | Défaut | Pendant Odoo |
|---|---|---|---|
| `__copyable__ = False` | classe du modèle | `True` (`False` pour un `TransientModel`) | surcharge de `copy()` qui lève une erreur + `duplicate="0"` de la vue |
| `info={"copy": False / True / fonction}` | colonne | `True` | attribut `copy=` du champ |
| `info={"copy": True / False}` | relation (`relationship`) | many2many : `True` ; one2many possédé : `False` | idem |

**Ce qui n'est jamais recopié**, quoi qu'on déclare : `id`, `external_id` (la copie reçoit le sien,
`__auto__.…`, comme toute création), les champs d'audit (§ 25, réécrits au flush), les colonnes
`private` (§ 17.B — elles ne sont pas exposées, la copie ne doit pas les faire fuiter vers un nouvel
enregistrement), les champs calculés (`_extra_fields`, recalculés par le modèle) et les champs liés
(`related_field` : ils écrivent dans l'enregistrement **cible** — recopiés, ils réécriraient
l'original). Une relation `viewonly` non plus.

**Une colonne `copy` à fonction** reçoit `(record, db, field_name)` et rend la valeur de la copie
(pendant de `copy=mark_as_copy(...)` d'Odoo). `base.py::mark_as_copy` est la fonction fournie pour
les codes et noms uniques : « X (copie) », puis « X (copie 2) », « X (copie 3) »… — la première
valeur libre, cherchée **en mode système** (`sudo`, § 18) : un doublon avec une ligne que
l'utilisateur ne voit pas serait refusé quand même par la contrainte (FR-017). La valeur est
raccourcie pour tenir dans la longueur de la colonne (`String(n)` : PostgreSQL refuserait le
dépassement, SQLite non) ; sous 16 caractères, le suffixe compact « -2 », « -3 »… prend le relais.
Libellé traduit (`_()`), dans la langue de l'utilisateur.

**ORM** (`core/models/base.py`, `CRUDMixin`) :
- `copy_data(db, default=None) -> dict` construit les valeurs de création (`default` impose des
  valeurs ; un champ fourni ainsi n'appelle pas sa fonction `copy`). Many2many : liste des ids
  liés (`<relation>_ids`). One2many possédé déclaré `copy: True` : liste de **commandes de
  création** façon Odoo (§ 15.J — un dict par ligne, sans `id`), chaque dict venant du
  `copy_data()` de l'enfant, sans la clé étrangère vers le parent (posée par
  `_apply_owned_collection_commands`) — donc récursif : les lignes possédées d'une ligne
  possédée suivent leurs propres déclarations. `__copyable__` de l'enfant n'est pas consulté :
  il dit si l'on peut dupliquer l'enfant **seul**, pas s'il suit son parent (ex. la pondération
  enseignant/cours, non duplicable seule à cause de l'unicité du couple, suit très bien un cours
  copié : le couple change).
- `copy(db, default=None)` : refuse un modèle `__copyable__ = False`
  (`UnsupportedOperationError` → 405, § 18.J), puis `type(self).create(db, copy_data(...))`.
  Passer par `create()` est le point essentiel : droit de **création**, `@constrains`, cascades
  et `create()` surchargés (ex. `Course._create_course` : synchronisation avec le parent,
  cascade groupes ↔ parties de classe, statut recalculé ; `MefDivision` qui génère les services
  de la division) s'appliquent à la copie exactement comme à une saisie.
- Les valeurs sont lues avec la session de l'utilisateur : un lien many2many vers une ligne qu'il
  ne lit pas n'est pas recopié (même règle qu'Odoo, dont `copy_data` lit aussi avec les droits de
  l'utilisateur).

**API** (`core/api/generic.py::make_copy_endpoint`) : `POST /{ressource}/copy` `{ids, default?}` →
`browse()` (ids désignés : un seul illisible et tout est refusé, § AJ), puis `record.copy()` pour
chacun dans la transaction de la requête : **tout ou rien**. Réponse `{status, items}` (les copies,
sérialisées comme une lecture). Le schéma `<ressource>_CreatePayload` publie `"copyable": false`
pour un modèle non duplicable — c'est ce que lit l'interface. `copy` est une clé **privée** de
`info` (`_SCHEMA_PRIVATE_INFO_KEYS`) : une fonction ne se sérialise pas, et le choix ne regarde
que le serveur.

**Interface** :
- `api.copyGenericItems(ressource, ids)` ;
- `App.vue::isDuplicable(ressource, panel)` : drapeau `copyable` du schéma ET droit de création
  (`panel.access.create`, posé par `/api/ui/tree` à côté de `readOnly`) → prop `duplicable` des
  composants. `isFormPanelDuplicable(panel)` l'écarte pour une fiche liée (`relationName`, ou
  `resourceKey` autre que la ressource affichée), que `duplicateRecords` ne vise pas ;
- `GenericForm` : prop `duplicable` (le parent sait dupliquer — seules la fiche en panneau et la
  popin de repli d'`App.vue` la reçoivent, pas les fiches ouvertes depuis un widget de relation)
  → entrée « Dupliquer » (« Dupliquer les N éléments » en édition groupée) juste avant
  « Supprimer », sauf `formConfig.duplicable: false` ; émet `duplicate` avec les enregistrements ;
- `GenericList` : prop `duplicable` → entrée « Dupliquer la ligne sélectionnée » / « … les N lignes
  sélectionnées » avant « Supprimer » (§ AK), sauf `listConfig.disableDuplicate` ; émet
  `duplicate` avec les lignes sélectionnées ;
- `App.vue::duplicateRecords(items)` : `confirmLeave()` d'abord (§ AI — on duplique ce qui est
  enregistré, jamais une saisie en cours), un seul appel `copy`, notification, rechargement de la
  liste, puis **sélection des copies** : `urlSelectedIds` reçoit leurs ids, et `GenericList`
  réarme sa restauration de sélection dès que `initialSelectedIds` change (pas seulement au
  changement de ressource) — une copie s'ouvre dans la fiche, plusieurs passent en édition groupée,
  par le chemin ordinaire de `selection-change`. Sans fiche en panneau (popin), une copie unique
  s'ouvre dans la popin (`onEditGeneric`).

**Cas particulier : le cours composé** (`Course.copy`). Créer la salle précise d'un sous-cours la
recopie sur le parent et décrémente la ligne de groupe du parent qui la couvre
(`CourseClassroomRequirement._cascade_decrement_parent_group_line`). Par le chemin générique, les
salles du parent seraient donc soit en double (refusées par l'unicité cours/salle), soit retirées
(les commandes d'une relation possédée suppriment ce qui manque à la liste soumise, § 15.J).
`Course.copy` crée donc le cours et ses sous-cours d'abord (la cascade pose les salles précises
héritées), puis seulement les salles du parent encore absentes ; ses lignes de groupe, créées
après, gardent la quantité de l'original. Vérifié sur les 48 cours racines de la base de
démonstration (salles, intervenants, groupes, sous-cours identiques, aucune copie placée) et figé
par `test_copy.py::test_copy_composed_course_is_never_placed_and_keeps_its_rooms`.

**Ce que le test structurel ne voit pas** : les unicités **métier** (règles `@constrains` ou
`create()` qui refusent un doublon) et les champs obligatoires par règle. Chaque modèle livré a donc
été dupliqué sur une copie de la base de démonstration ; ceux qu'une telle règle rend impossibles à
dupliquer seuls sont passés à `__copyable__ = False` (liste ci-dessous).

**Déclarations faites dans les modèles livrés** (le test `test_copy.py::test_unique_columns_declare_copy`
impose une décision pour toute contrainte d'unicité d'un modèle duplicable : une des colonnes
doit déclarer `copy`, sinon la copie violerait la contrainte) :
- `mark_as_copy` sur les codes et noms uniques (référentiels, disciplines, matières, divisions,
  partitions, salles, sites, périodes, groupes, code enseignant…) ;
- `mark_as_copy` aussi sur les codes nationaux **obligatoires** (`code_national` du MEF,
  `code_nomenclature` d'une matière : une règle `@constrains` refuse qu'ils soient vides) — la copie
  porte un code visiblement provisoire, à corriger ;
- `copy: False` sur les identifiants personnels et comptes (INE/ELENOET/SIECLE, identifiant EPP,
  `rne_code` d'un autre établissement, `user_id`…), sur la date de naissance et la photo d'un
  enseignant (règle « même nom, prénom et date de naissance »), sur `is_sts_compliant` (refusé à la
  création : une copie n'est jamais une valeur officielle) et sur le **placement** d'un cours
  (`timeslot_id`, `is_pinned`, `status` recalculé) — règle d'intégrité : une copie n'est jamais
  placée, elle ne peut donc créer aucun chevauchement ;
- one2many recopiés : lignes de l'enseignant (disciplines, ARA, ARE, missions, autres
  établissements, vœux de niveaux), sous-cours, besoins en salle et pondérations d'un cours, MEF
  et partitions d'une division (et parties de classe d'une partition — les services de la division
  copiée sont générés par la création de ses liens MEF, comme pour une saisie), services d'un MEF,
  périodes d'un type de période, intervenants d'un projet d'accompagnement, rattachements aux
  parties de classe et responsables d'un élève ;
- many2many **non** recopiés : les liens « inverses » vers les cours (`courses` d'un enseignant,
  d'une division, d'un groupe, d'un matériel, d'un personnel) — dupliquer un enseignant ne doit
  pas l'ajouter en co-intervention à tous ses cours — et les groupes d'une partie de classe ;
- `__copyable__ = False` : comptes, fournisseurs d'identité, jetons, groupes et droits d'accès,
  paramètres système, établissement (un par base, UAI obligatoire), réglages par jour, créneaux,
  calendrier des semaines, préférences et contraintes de ressource, correspondances d'import,
  coefficients de pondération, services générés (services MEF, services, répartitions), seuils de
  spécialité, et les lignes dont l'unicité — SQL ou métier — porte sur le couple (pondération
  cours/intervenant, besoin cours/salle, vœu par niveau, temps de trajet, contrainte entre
  matières, budget TRMD, lien entre parties de classe, vœu de spécialité, rattachement
  élève/partie de classe, lien élève/responsable, aménagement d'emploi du temps).

### AN. Noms d'usage (`display_name`) : jamais un simple numéro

**Le besoin.** Le nom d'usage d'un enregistrement sert partout : listes, sélecteurs, colonnes de
relation, messages, confirmations (« Voulez-vous vraiment supprimer « … » ? »). Son repli historique
(`CRUDMixin.display_name`, `core/models/base.py`) était le champ `name`, à défaut le **numéro** : 21
modèles sans champ `name` s'affichaient « 1 », « 12 »… (constaté le 2026-12-26 sur la confirmation
de suppression d'un service).

**Repli générique.** À défaut de `name`, le nom d'usage assemble les noms d'usage des enregistrements
auxquels la ligne est **obligatoirement** rattachée (relations many2one dont la clé étrangère est non
nulle, hors `create_user_id` / `write_user_id`), dans l'ordre des colonnes, séparés par « — » ; un nom
déjà présent n'est pas répété. « Prof Dupont — Mathématiques » (discipline d'enseignant), « Principal
— Annexe » (temps de trajet), « Mathématiques — 1ERE » (seuil de spécialité). Les relations retenues
sont calculées une fois par modèle (`_required_relation_keys`) ; la profondeur des noms imbriqués est
bornée à 2 (`_display_name_depth`), pour ne jamais tourner en rond. À défaut de relation obligatoire,
le numéro, comme avant.

**Noms calculés.** Là où ce repli ne suffit pas, le modèle redéfinit `display_name` : un nom
**calculé**, jamais saisi (aucune colonne, aucune zone de saisie) :

| Modèle | Nom calculé |
|---|---|
| `Service` | matière — groupe, sinon classe, sinon MEF (« Mathématiques — 6A ») |
| `MefService` | matière — MEF (« Mathématiques — 6EME GENERALE ») |
| `ResourceConstraint` | « Contraintes de » + ressource visée (`resource_names.resource_display_name`) |
| `ResourcePreference` | ressource visée — créneau (« Prof Dupont — Mercredi 08h00 ») |
| `SystemSetting` | libellé déclaré du paramètre, traduit (à défaut, sa clé) |
| `DataImportMapping` | « Import : » + titre de l'écran de la ressource (arbre des écrans) |
| `CourseTeacherWeighting` | enseignant — cours (pondération) |

**Coût.** Un nom assemblé lit les enregistrements rattachés (chargement paresseux de l'ORM, carte
d'identité de la session) : mesuré à 9-22 ms pour des listes de 2 à 48 lignes du jeu de démonstration.
Tests : `backend/tests/test_display_names.py`.

**Relations lues par le nom (`_display_name_depends`, 2026-12-29).** Quand on nomme d'un coup
toutes les cibles d'une page (`relation_names`, § 18.D), un nom qui suit des relations coûterait
une requête par cible nommée. Le modèle déclare donc les relations que lit son nom, en chemins à
points, comme le `@api.depends` du `_compute_display_name` d'Odoo : `ClassPart` →
`("partition.division",)`, `Service` → `("subject", "group", "mef_division.division",
"mef_service.mef")`… Elles sont chargées en lot avec les cibles (`selectinload`, en cascade avec
les déclarations des cibles, profondeur 2). Sans déclaration, `CRUDMixin.display_name_depends()`
déduit : rien pour un nom redéfini (supposé ne lire que des colonnes) ou pour un modèle qui a un
champ `name` ; les relations obligatoires sinon, que lit le repli générique. Un modèle qui
redéfinit `display_name` en suivant une relation doit la déclarer ; un chemin invalide est refusé
par `test_relation_names.py::TestDisplayNameDepends`. Restent non déclarés, faute de relation
chargeable : les noms qui désignent une ressource par le couple (type, identifiant)
(`ResourceConstraint`, partie « ressource » de `ResourcePreference`).


### AO. Filtrer depuis l'en-tête d'une colonne (`GenericList.vue`, `GenericListCustomFilterModal.vue`)

**Le besoin.** Filtrer une liste sur une colonne demandait quatre gestes : « Filtrer », « Filtre
personnalisé… », choisir le champ, puis l'opérateur. Le raccourci de l'en-tête les réduit à un
clic, la valeur et Entrée.

**Le geste.** Au survol de l'en-tête d'une colonne filtrable (ou quand le focus du clavier y est),
un petit entonnoir apparaît à droite du libellé, sans réserver sa place le reste du temps, comme la
flèche de tri. Un clic dessus ne trie pas ; il ouvre la popin « Filtre personnalisé » :
- les conditions du filtre personnalisé déjà actif sont reprises, et une condition sur cette
  colonne s'ajoute **à la fin, en ET** avec elles. Si la racine de l'arbre est un OU d'au moins
  deux termes, elle devient le premier terme d'un nouveau ET (`appendConditionWithAnd`,
  `utils/domain.ts`) ; sinon la condition rejoint simplement la racine ;
- l'opérateur proposé est « contient (insensible à la casse) » pour un texte, le premier opérateur
  du type sinon (« est égal à ») ;
- le focus va directement dans le champ de la valeur (`initialFocus` de `BaseModal`, sur la
  dernière condition de la racine) ;
- **Entrée** dans un champ de valeur valide la popin, exactement comme « Appliquer » : la popin se
  ferme et la liste est filtrée. Cela vaut pour toute condition, pas seulement pour le raccourci.

**Colonne filtrable.** Une colonne dont le champ passe `isFieldFilterableInDomain` (ni one2many
possédé, ni JSON, ni binaire) — la même règle que la liste des champs de la popin. Les autres
colonnes n'ont pas d'entonnoir.

**Listes multiples (many2many).** Une liste multiple (`teacher_ids` d'un cours, par exemple) est
filtrable avec six opérateurs, au sens d'Odoo :

| Opérateur | Libellé | Valeur | Vrai quand… |
|---|---|---|---|
| `in` | contient l'un de | enregistrements choisis par leur nom | au moins un des enregistrements liés est choisi |
| `not in` | ne contient aucun de | idem | aucun des enregistrements liés n'est choisi |
| `ilike` | contient le texte | texte | le nom d'usage d'au moins un enregistrement lié contient ce texte (casse ignorée) |
| `any` | correspond à | sous-filtre sur la ressource liée | au moins un enregistrement lié vérifie le sous-filtre |
| `=` `false` | est vide | — | aucun enregistrement lié |
| `!=` `false` | n'est pas vide | — | au moins un enregistrement lié |

L'entonnoir d'une liste multiple propose « contient le texte » : on tape un bout de nom puis Entrée.

*Dans le navigateur* (`evaluateDomain`, `utils/domain.ts`), la liste ne porte que des numéros
(`teacher_ids: [12, 15]`). Le nom d'usage et l'enregistrement complet viennent des options du
champ, que `fkOptionsCache` remplit déjà pour l'affichage (`rawData`) : `GenericList` en fait un
`DomainContext` (`relation(champ)` → enregistrements liés par numéro, et le contexte de leur propre
ressource, pour un `any` imbriqué). Rien n'est chargé en plus.
Le sous-filtre d'`any` est un domaine complet sur la ressource liée : dans l'arbre de l'éditeur, la
valeur de la condition est un groupe ET/OU, converti en notation préfixée imbriquée
(`["teacher_ids", "any", [["first_name", "ilike", "Jean"]]]`). Ses champs sont ceux de la ressource
liée, fournis par `App.vue::getFormFieldsConfig` (injection `resolveResourceFields`) ; sans ce
fournisseur (liste montée ailleurs), l'opérateur n'est pas proposé.

*Sur le serveur* (`access_control.compile_domain`, qui valide un filtre enregistré et compile les
domaines de droits), mêmes sens :
- un segment de chemin peut être le nom publié d'une collection (`teacher_ids`) aussi bien que la
  relation (`teachers`) ;
- `in`/`not in`/`=`/`!=` sur une collection portent sur les numéros des enregistrements liés
  (`teachers.any(Teacher.id.in_(…))`), `= false` sur l'absence de lien ;
- `any` compile le sous-domaine sur le modèle lié, dans un `.any()` ;
- `ilike`/`like` sur une relation (collection ou many2one) cherche dans les colonnes de nom du
  modèle lié : `_rec_names_search` (comme Odoo), des chemins éventuellement pointés, combinés en OU ;
  à défaut, la colonne `name`. Un modèle sans l'un ni l'autre refuse la recherche par nom
  (message clair). Le nom d'usage, calculé en Python, n'est pas interrogeable en SQL : le navigateur
  cherche dans le nom d'usage complet (« Jean Dupont »), le serveur colonne par colonne — même
  approximation qu'Odoo ;
- valeurs vides, sémantique d'Odoo, la même que le navigateur (audit d'architecture du
  2026-12-29, SEP-2 ; `access_control._scalar_clause`) : sur une colonne, `= false` désigne une
  valeur vide (`IS NULL`, et aussi `false` pour un booléen), `!= false` une valeur renseignée ;
  `!=` et `not in` retiennent aussi les valeurs vides (une ligne sans courriel est « différente de
  a@x.fr »). Avant, `= false` comparait à 0 et `!=` écartait les valeurs vides : sept des cas
  communs divergeaient. Une valeur magique vide (`user.teacher.id` d'un non-enseignant) reste une
  condition inconnue (`_unknown_clause`), dont ni `!` ni `!=` ne rouvrent l'accès : la sûreté des
  droits est inchangée. Effet à connaître sur une règle de droits écrite à la main : `!=` et
  `not in` y incluent désormais les lignes où le champ est vide (aucune règle livrée ne les
  utilise). `!` reste la négation SQL : sur un champ qui peut être vide, écrire `!=` plutôt que
  `!` + `=`. `like` est sensible à la casse dans le navigateur et sous PostgreSQL, pas sous SQLite.

Le jeu de cas `backend/tests/domain_parity_cases.json`, rejoué contre le serveur
(`test_domain_parity.py`) et contre le navigateur (`utils/domain.parity.test.ts`), tient les deux
évaluateurs d'accord (§ 5.F, « Conditions d'interface déclaratives »).

Les sous-listes (one2many possédées, « Salles requises ») restent hors de ce mécanisme : leurs
lignes ne sont pas chargées avec la liste. Les filtrer suppose de confier le filtre au serveur
(feuille de route : chemins pointés dans la popin).

### AP. Barre du haut et menus riches (`PopoverMenu.vue`, `components/topbar/`)

Fonctionnel : `spec.md`, « Barre du haut, aide et choix de la base ». Proposition et maquettes
archivées : `archive/proposition_barre_du_haut.md`.

- **`PopoverMenu.vue`** : bouton qui ouvre un menu au **contenu libre** (icônes, sous-titres, boutons
  radio, sous-menu), pendant riche de `DropdownMenuButton.vue` qui ne sait afficher qu'une liste de
  libellés. Il garde la mécanique : panneau téléporté et positionné par `useFloatingDropdown`
  (`fitViewportHeight`), `z-index` 1300 au-dessus du tiroir du menu (1200), pleine largeur sous
  640 px par une règle CSS du composant ; motif WAI-ARIA « menu button » (Entrée, Espace, flèches,
  Début, Fin parmi `menuitem`/`menuitemradio`/`menuitemcheckbox` **affichés** — `checkVisibility`,
  une règle CSS peut masquer une entrée —, Échap rend le focus au bouton, Tab ferme) ; clic extérieur.
  Un panneau rattaché (sous-menu téléporté à part) porte `data-popover-owner="<ownerId>"`, fourni au
  contenu, pour compter comme intérieur. Un gestionnaire de touches du contenu qui appelle
  `preventDefault` passe avant celui du menu (sous-menu, champ de recherche). Classes d'entrées
  communes non scopées : `popover-menu-item`, `-item-text`, `-item-end`, `-section`, `-separator`,
  `-note`. À réutiliser pour tout nouveau menu de ce genre.
- **`HelpMenu.vue`** : aide de l'écran (clé `guide` des menus, ci-dessous), guide, guide des petits
  écrans (téléphone seulement, règle CSS), forum, nouveautés ; pied « version · base » et « Copier »
  (`navigator.clipboard`, notification de succès ou d'échec).
- **`AccountMenu.vue`** : identité, thème (`composables/useTheme.ts` : `[data-theme]` sur `<html>`,
  mémorisé dans `localStorage` `skolastix.theme`, appliqué par `main.ts` avant le premier rendu),
  langue en **sous-menu** — à côté (`useFloatingDropdown` ancré à la ligne « Langue », `left-start`)
  sur un écran large, à la place du menu sur téléphone (`useViewport().isPhone` : panneau empilé,
  exception admise aux règles du § 32 comme le tiroir) ; nom de chaque langue dans sa langue
  (attribut `lang`), puis dans celle de l'interface par `Intl.DisplayNames`.
- **Liens externes** : `frontend/src/externalLinks.ts`, **seul endroit** des adresses du site, du
  guide et du forum ; `site/.vitepress/config.mts` l'importe pour son lien « Forum » au lieu d'en
  garder une copie. Le fichier ne lit les constantes de compilation qu'à l'appel (il est chargé hors
  de l'interface par la configuration du site). `guideUrl("page#ancre")` vise
  `guide/<version>/` : version du guide = étiquette de version portée exactement par le commit
  compilé (`v1.2.3`, même règle que `site/scripts/sync-docs.mjs`), sinon `latest`.
- **Constantes de compilation** : `frontend/build-constants.ts`, partagé par `vite.config.ts` et
  `vitest.config.ts` (`define`) : `__SKOLASTIX_BUILD_ID__` (§ 32.D), `__SKOLASTIX_VERSION__`
  (`package.json`), `__SKOLASTIX_GUIDE_VERSION__` ; déclarées dans `src/build.d.ts`.
- **Clé `guide` des menus** (`ui.json`, `menuTree.ts`) : `"school-head-guide#52-classes"`, page du
  site (table `GUIDES` de `sync-docs.mjs`) et ancre calculée comme GitHub ; `NotebooksTree.vue` prend
  celle de l'écran ou de l'ancêtre le plus proche. Pas `help` : c'est une clé d'affichage traduite
  (bulles d'aide des champs, `DISPLAY_KEYS` du § 28.L), relevée et traduite comme un texte.
  `backend/tests/test_menu_help_links.py` vérifie que chaque cible existe dans `user_doc/`.

 ### AQ. Ordre de tri des enregistrements (`__default_order__`, paramètre `order`)

Trois niveaux, comme dans Odoo (`_order` du modèle, `default_order` de la vue, `order` d'un
`search`) :

| Niveau | Où | Rôle |
|---|---|---|
| Modèle | `__default_order__ = "name"` sur la classe | ordre naturel, pour toute lecture |
| Vue | `listConfig.defaultOrder` (`ui.json`), `widgetParams.defaultOrder` d'une liste intégrée | surcharge, vue par vue (§ 15 « Liste intégrée ») |
| Requête | `GET /api/generic/{ressource}?order=name desc` | ordre demandé pour cet appel, à la place de celui du modèle |

**Syntaxe** (`CRUDMixin.parse_order`) : celle d'Odoo, `"champ [asc|desc], …"`. Chaque clé est une
colonne du modèle (extensions de module comprises) ; un champ dérivé ou un chemin
`relation.champ` ne se trie pas en SQL. Une clé inconnue ou un sens autre que `asc`/`desc` lève
`ValueError`, donc 400 à travers l'API. `backend/tests/test_default_order.py` relit le
`__default_order__` de chaque modèle : une faute de frappe y casserait toutes ses lectures.

**Clauses** (`CRUDMixin.order_clauses`, appliquées par `read()`) :
- l'ordre demandé, sinon `__default_order__`, sinon l'id ;
- le texte (`String`, donc aussi `Text` et `Enum`) se trie **sans accents ni casse** : collation
  `UNACCENTED_COLLATION` (`und-x-icu`). PostgreSQL la fournit dès qu'il est compilé avec ICU (cas
  des paquets Debian/Ubuntu et des images officielles) ; elle est explicite parce qu'une base créée
  en locale C trierait sinon octet par octet. Sous SQLite, une collation du même nom est déclarée à
  chaque connexion (écouteur `connect` sur `Engine`, clé : texte décomposé sans marques
  combinantes, `casefold`, puis le texte exact pour départager). « Égypte » se range ainsi entre
  « Dominique » et « Émirats arabes unis », pas après « Zimbabwe » ;
- les vides en dernier, dans les deux sens (`NULLS LAST`), comme `compareValues` des listes ;
- l'id départage toujours en dernier : sans lui, deux lignes égales pourraient changer de place
  d'un appel à l'autre, et un chargement par paquets (`fetchAllGenericItems`, `skip`/`limit`)
  sauter ou répéter une ligne.

`browse()` garde l'ordre des ids désignés (§ 18.I), et une ressource virtuelle (`TransientModel`)
calcule ses lignes elle-même : `?order=` y répond 400.

**Côté interface** : les listes chargent toutes leurs lignes (`fetchAllGenericItems`) et
affichent celles-ci dans l'ordre reçu, donc dans l'ordre du modèle, accents compris, sans rien
recevoir de plus ; un `defaultOrder` de vue ou un clic sur une colonne les retrie dans le
navigateur (`localeCompare`). Aucun écran n'envoie donc `?order=` aujourd'hui : il sert aux
lectures partielles (API, `fetchGenericList(…, { order })`, qui le transmet comme tout paramètre).

Modèles ordonnés : `RefCountry` (`"name"` : un pays créé avant la liste ISO, par un import SIECLE,
garde un petit id mais pas la tête de liste), `HalfBoardService`
(`"start_minutes_after_midnight"`).

### AQ. Performance du front à l'échelle d'un gros établissement (audit FRONT-2 à FRONT-6, 2026-12-30)

Vague 1 de l'[audit d'architecture](audit_architecture.md) (section 6). Mesures « avant » de l'audit
sur la base de démonstration (827 cours) ; mesures « après » refaites sous Node avec la réactivité
réelle de Vue et des cours synthétiques de 3 ko (voir `suivi_audit_architecture.md`, entrée 12).

**1. Pas de copie de toute la grille au glisser-déposer ([FRONT-3](audit_architecture.md#front-3)).**
`onMoveCourse`, `onUnassignCourse` et `onTogglePinCourse` (`timetable.ts`) copiaient tous les cours
(`JSON.parse(JSON.stringify(courses))`) avant la mise à jour optimiste, pour pouvoir l'annuler : 81 à
136 ms par dépôt sur la démo, 670 à 785 ms avec 4 000 cours. `patchCourseOptimistically` remplace le
seul cours touché par une copie modifiée et garde l'ancien objet, intact, pour l'annulation
(`snapshotPlaces` reste ce qui sert à « Annuler » le geste). Les cours renvoyés par le serveur sont
appliqués en lot (`applyServerCourses` / `replaceCourses`, une seule table d'index).

**2. Réactivité superficielle sur les gros volumes ([FRONT-2](audit_architecture.md#front-2)).**
- Plus de `watch` profond là où seuls les identifiants ou les références comptent :
  `SearchableSelect.vue` (options, chacune avec l'enregistrement lié complet), `GenericList.vue`
  (purge de la sélection : la référence et la longueur du tableau suffisent ; reconstruction des
  colonnes : `fields` porte les options de toutes les relations).
- `shallowRef` pour `genericItems`, `openApiSpec` et `fkOptionsCache` (`App.vue`) et pour les
  collections de `stores/data.ts`. Règle : **une collection n'est jamais modifiée sur place, elle est
  remplacée** (`setGenericItemAt`, `set…` du store, entrée de `fkOptionsCache` réécrite avec l'objet
  entier). La requête TanStack du panneau maître est `shallow: true` : son résultat n'est plus
  enveloppé dans `readonly(reactive(…))`.
- `fkOptionsCache` n'est reconstruit que si les données de la requête ont changé (le cache émet un
  événement à chaque changement d'état, observateur ajouté compris).
- **Pas de `markRaw` sur `rawData`**, contrairement à la recommandation : ces objets sont ceux du
  cache TanStack, partagés avec la grille (`timetable.ts`, qui les rend réactifs et les modifie) ; les
  marquer couperait sa réactivité. Le `shallowRef` suffit à ne plus les envelopper.
- La grille ne lit plus `dataStore.courseMap` (copie du store, désormais superficielle) : `courses`
  reste la seule vérité, indexée par `courseById`.

**3. Pages en parallèle et annulation ([FRONT-4](audit_architecture.md#front-4), court terme).**
Voir § 15.N : pages après la première en parallèle, `signal` transmis à `fetch` par toutes les
`queryFn` (`App.vue`, `useGenericCache`, `useTimetableLists`, `useMenuGuidance`, `GenericPivot`,
`GenericDashboard`, la grille, l'assistant IA). Quitter un écran ou changer de ressource interrompt les
téléchargements en vol. *Non fait* : retirer des listes les champs calculés lourds
(`student_previews`, 2,5 ko par cours) — aucun moyen côté front de ne pas les demander tant que la
route de liste n'accepte pas `fields=` ([SEP-5](audit_architecture.md#sep-5), temps 1, vague 2).

**4. Visualiseur ([FRONT-5](audit_architecture.md#front-5)).**
- **Cours par case** : `coursesByTimeslot`, un `computed` `Map<timeslot_id, Course[]>`
  (`TimetableGrid.vue`) ; chaque case lit les cours de son créneau, puis filtre ceux de sa ressource
  en mode « une grille par ressource », au lieu de filtrer tous les cours affichés.
- **Volet virtualisé** : `composables/useVirtualList.ts`, liste à hauteurs variables connues
  d'avance (la durée du cours à l'échelle de la grille : `composables/gridCellHeight.ts`, miroir
  réactif de `--grid-cell-height` posé par `BaseGrid.vue`). Seules les cartes visibles, plus 400 px de
  marge, sont rendues ; le `padding` de `.courses-window` tient la place des autres. Sous 50 cours,
  tout est rendu. Un cours sélectionné hors de vue fait défiler la liste jusqu'à lui
  (`scrollToIndex`).
- **Mise à jour ciblée** : une création en dessinant ou une duplication ajoute les cours renvoyés
  par le serveur, avec leurs exigences de salle lues par `?ids=` (`addCoursesToGrid`) ; annuler la
  création ou la duplication les retire (`removeCoursesFromGrid`) ; une ressource modifiée ailleurs
  ne fait relire qu'elle-même et les cours (`GRID_RELOAD_ON_MUTATION` : enseignants → enseignants et
  cours ; classes, salles → elles, les cours et leurs exigences de salle ; cours → cours et exigences ;
  groupes → cours), au lieu des huit ressources et des élèves. Les autres écrans voient les cours
  marqués périmés (`invalidateQueries`, sans relecture forcée). Le rechargement complet (`loadData()`
  sans argument) reste pour l'ouverture, le jeton d'écriture périmé et la fin d'un calcul.

**5. Schéma de l'interface chargé une fois et mis en cache ([FRONT-6](audit_architecture.md#front-6),
point 2).**
- **Serveur** (`ui_endpoints.py::ui_schema`) : pour chaque (schéma de l'application, modules
  inactifs de la base, langue), le schéma traduit est encodé en JSON **une fois**, compressé en gzip
  une fois, et sa **version** est l'empreinte SHA-256 (16 caractères) de ce JSON — elle change donc
  avec l'application, les modules actifs et la langue, et seulement avec eux. `whoami` l'annonce
  (`ui_schema_version`).
- **Adresse versionnée** : `GET /api/ui/schema?v=<version>` répond avec
  `Cache-Control: private, max-age=31536000, immutable` quand `v` est la version courante (sinon
  `private, no-cache`), `ETag` = version (304 sur `If-None-Match`), `Vary: Accept-Encoding`, et le
  corps déjà compressé si le navigateur accepte gzip (le proxy le laisse tel quel). `private` : la
  langue et les modules sont ceux de l'utilisateur et de sa base, aucun cache partagé ne la garde.
- **Front** (`services/uiSchema.ts`) : une requête TanStack `['uiSchema']`, `staleTime: Infinity`,
  lue par `App.vue` et par l'assistant IA via `AppHost.loadUiSchema` (plus de second téléchargement
  par `llm_base/context.ts`). Activer un module ou changer de langue passe par un rechargement de la
  page, donc par une nouvelle version.

**6. Pages chargées à la demande ([FRONT-6](audit_architecture.md#front-6), point 3).** Toutes les
routes (`routes.ts`), `App.vue` comprise, sont des `import()` : la page de connexion ne télécharge
plus l'application, ni l'application la console d'instance. Fichiers chargés par `index.html`
(`vite build`) : **432 ko → 203 ko bruts, 134 ko → 72 ko compressés** (entrée 273 → 98 ko, CSS
d'entrée 74 → 20 ko ; `vendor` inchangé, 85 ko). `routes.test.ts` vérifie qu'aucune page n'est
importée statiquement par `main.ts`.

**7. Dépendance inutile retirée ([FRONT-6](audit_architecture.md#front-6), point 4)** : `vue3-swatches`
(voir § 6.A) ; la référence `knip` du cliquet (§ 9.M) est à zéro.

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

`resolve_database` (`backend/app/core/database.py`) lit l'en-tête **`X-Skolastix-Database`**,
valide le slug contre le registre (`db_registry.is_known_slug`, avec un chemin rapide pour un slug
dont l'existence a déjà été constatée par ce process — évite un `glob`/une requête PostgreSQL à chaque
requête), échoue en
`428 {code: "DATABASE_REQUIRED"}` ou `404 {code: "DATABASE_UNKNOWN"}`, et échoue l'en-tête en
retour. `get_db(slug: str = Depends(resolve_database))` s'appuie dessus explicitement — le graphe de
dépendances FastAPI garantit l'ordre d'exécution, aucun middleware ASGI n'est nécessaire, et
`app.dependency_overrides[get_db]` (déjà utilisé par tous les tests, `backend/tests/conftest.py` et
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
  (`POST`/`PUT`/`PATCH`/`DELETE`) sans l'envoyer, par une réponse 409 fabriquée sur place dont le
  `detail` texte s'affiche comme une erreur serveur, et émet `database:changed-elsewhere` ;
  `DatabaseChangedBanner.vue` (sous la barre du haut) écoute cet évènement, `focus` et
  `visibilitychange`, et « Revenir à cette base » (`restoreTabDatabase`) remet le cookie sur la base
  de l'onglet. Les lectures continuent vers la base de l'onglet.
- **`DatabaseSwitcher.vue`** (sur `PopoverMenu`, § 15.AP) : libellés, initiales, regroupement et
  recherche dans `services/databases.ts` (aussi utilisé par `SelectDatabase.vue`). Changer de base :
  `confirmLeave()` (§ 15.AI), `setSelectedDatabase`, puis `location.href = pathname` (même écran,
  sans la fiche : la requête porte les identifiants d'enregistrements). Menu replié : pastille seule,
  menu ouvert à droite (`right-start`, composant remonté par `:key` quand le repli change).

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
  JS). Pas de table : une session n'a aucune raison de survivre différemment d'un cookie expiré,
  contrairement à `exclusive_mode_state` qui doit être visible par tout le process.
- **`skolastix_db`** : quelle base est active (§16), non-HttpOnly (lu par `apiFetch()`).

**Expiration par INACTIVITÉ, pas par durée fixe depuis la connexion** — `auth.
session_idle_timeout_minutes` (instance.yaml, défaut 30 jours = 43200 minutes, voir
instance.example.yaml) : `require_instance_session` réémet le cookie (nouvel horodatage signé, même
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
no-op réussi, pas une 401) :
- `GET /providers` : fournisseurs actifs de l'instance (jamais `params`, qui porte les secrets
  client OIDC).
- `POST /login/local {identifier, password}` : voir ci-dessous.
- `GET /oidc/login/{provider_key}` / `GET /oidc/callback/{provider_key}` : Authlib standard.
- `POST /password-reset/request {identifier}` / `POST /password-reset/confirm {token,
  new_password}` : voir §17.G.
- `POST /logout`.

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

Avec plusieurs workers (BACK-8), le compteur devra passer en base ou dans un stockage partagé ;
fail2ban reste la première barrière, par adresse IP. Tests : `test_local_login_security.py::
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

## 18. Droits et Habilitations Façon Odoo

Modèle réduit par rapport à Odoo (voir plan) : `IrModelAccess` fusionne `ir.model.access` (perms
par modèle) et le domaine par enregistrement (`ir.rule` chez Odoo) en une seule ligne — pas de
modèle séparé, pas de `res.groups.privilege` (organisation d'IHM chez Odoo, pas un niveau de
contrôle en plus). **Aucune ligne pour un modèle = aucun accès, pour quiconque** — le garde-fou par
défaut.

### A. `ResGroup`/`IrModelAccess` (`backend/app/core/models/access.py`)

```
ResGroup(id, name, implied_groups m2m→res_groups [héritage], users m2m→users)
IrModelAccess(id, model [nom de table], group_id, perm_read/write/create/unlink, domain [JSON])
```
Plusieurs lignes pour un même (modèle, groupe) se combinent en **OR** ; une seule ligne **sans**
domaine dans n'importe quel groupe de l'utilisateur suffit à lever toute restriction (elle rend le
OR toujours vrai), même si une autre ligne, elle, porte un domaine restrictif.

### B. Point d'application : `db.skolastix_user_id`

Le drapeau ambiant déjà en place (§15.G/§15.V), posé UNE SEULE FOIS à la frontière HTTP
(`current_db_user`, voir §17.D), lu par `CRUDMixin` :
```python
user_id = getattr(db, "skolastix_user_id", None)
if user_id is None:
    return query   # mode système — absent = aucun filtrage, tout le code interne (cascades,
                    # @constrains, seed, solveur) continue de voir l'intégralité des données
```
**Depuis le lot 0 du chantier import/export (décembre 2026), la lecture est filtrée partout**, et
plus seulement par `read()`/`count()` : un écouteur de session applique les règles à **toute**
lecture de l'ORM, relations et requêtes directes comprises (voir § M). Les contrôles d'écriture
restent ceux de `CRUDMixin`, détaillés ci-dessous.

Filtré/vérifié à **6 points** de `CRUDMixin` (`base.py`) :
- `read()`/`count()` : `_apply_access_read_filter()` — filtre la requête, ou `where(false())` si
  aucun accès (jamais une exception : une liste vide/un total à zéro, pas une erreur HTTP).
- `create()` : `_check_class_access()` — droit `perm_create` sur le modèle, **aucune** évaluation de
  domaine (contrairement à Odoo, un domaine restrictif n'a pas de sens sur un enregistrement qui
  n'existe pas encore).
- `update()`/`delete()` : `_check_instance_access()` — droit `perm_write`/`perm_unlink` sur le
  modèle, ET si un domaine restrictif s'applique, l'enregistrement précis (`self`) doit le
  satisfaire (requête dédiée `filter(cls.id == self.id).filter(clause)`).

`HasUserAccount.update()`/`create()` (§17.A) délèguent à `CRUDMixin` via `super()` — le contrôle
s'applique donc automatiquement, sans code dédié pour Teacher/NonTeachingStaff/Student/Parent.

### C. Langage du domaine — compilateur récursif (`core/access_control.py`)

Notation façon Odoo, préfixée : `['|', (champ, op, valeur), (champ, op, valeur)]`.
```python
['|', ('class_parts.students.user_id', '=', 'user.id'),
      ('divisions.students.user_id', '=', 'user.id')]
```
(cas d'usage validé par un test dédié — "un élève ne voit que ses cours", via `Course.class_parts`/
`Course.divisions`, `Student.class_parts`/`Student.division` (**`Division.students` ajouté à cette
occasion** — cette relation retour n'existait pas). Compilateur récursif classique (dict/tuple →
clause SQLAlchemy) : un chemin pointé (`a.b.c`) devient un `.any(...)` (collection) ou `.has(...)`
(many-to-one) imbriqué par segment, la dernière étape étant une vraie colonne comparée via
l'opérateur (`= != in "not in" > < >= <= like ilike`). Connecteurs logiques `& | !` en notation
préfixée (comme Odoo), parsés par un descente récursive classique sur la liste à plat.

**Valeurs magiques** (`value` d'un tuple) résolues contre l'utilisateur courant au moment de la
compilation — PAS un `eval()` de code arbitraire (contrairement à Odoo) : `user.id`,
`user.group_ids` (groupes effectifs, héritage compris), `user.teacher.id`/`user.student.id`/
`user.non_teaching_staff.id`/`user.parent.id` (relations réciproques ajoutées sur `User`, voir §17.A,
`viewonly=True` — simples raccourcis de lecture, la FK réelle reste portée par l'objet-personne).

Une valeur magique **vide** (`user.teacher.id` pour un utilisateur qui n'est pas enseignant) ne
désigne aucun enregistrement : le terme devient un `NULL` SQL, jamais `champ IS NULL` — ce qui
ouvrirait l'accès à tous les enregistrements où le champ est vide (ex : les élèves sans tuteur).
`NULL` plutôt que faux, pour que ni `!` ni `!=` ne rouvrent l'accès ; l'autre branche d'un `|` garde
son effet. Un `null` écrit explicitement dans la règle garde son sens (« champ vide »).

### D. Nom des enregistrements liés : renvoyé avec chaque ligne (`relation_names`)

**Principe (Odoo).** Le nom d'un enregistrement lié reste visible, jamais ses autres champs — mais
**seulement parce qu'il figure dans une ligne que l'utilisateur a le droit de lire**. Un professeur
que l'utilisateur ne peut pas lire garde donc son nom dans la ligne d'un cours qu'il peut lire ;
un compte sans aucun droit n'obtient aucun nom. Odoo renvoie `[id, display_name]` pour un
many2one et lit ce nom en `sudo`. Mis en place le 2026-12-29 (audit d'architecture, SEC-4,
FRONT-6 point 1, SEP-5 temps 1).

**Historique : la route supprimée.** Jusqu'au 2026-12-29, `GET /api/generic/{ressource}/{id}/display_name`
(`make_display_name_endpoint`, `access_control.get_display_name_unchecked`) lisait en mode système
le nom de **n'importe quel** enregistrement, sur simple identifiant : un compte sans aucun groupe
voyait `total: 0` sur `/students`, mais obtenait « Arthur MOREAU » par
`/students/{id}/display_name`. Contrairement à ce que disait cette section, le front l'utilisait
depuis le 2026-12-23 (`services/displayNames.ts`) pour une valeur absente des options d'un widget,
une requête par valeur (200 requêtes pour regrouper une liste par une relation dont 200 valeurs
manquaient). La route, `get_display_name_unchecked` et `services/displayNames.ts` sont supprimés.

**Le contrat.** Chaque ligne renvoyée par l'API générique (liste, lecture, création, modification,
duplication, résultat d'une méthode qui renvoie des enregistrements, cours renvoyés par la grille)
porte une clé `relation_names` ; **la valeur des champs ne change pas** (`teacher_id: 5`,
`teacher_ids: [1, 2]`), pour ne rien casser du front qui les lit comme des identifiants :

```json
{"subject_id": 3, "teacher_ids": [1, 2],
 "relation_names": {"subject_id": [3, "Mathématiques"], "teacher_ids": [[1, "DUPONT Jean"], [2, "MARTIN Léa"]]}}
```

Une paire `[id, nom]` pour une valeur simple, la liste des paires pour une valeur multiple, comme
Odoo. La paire porte l'identifiant : si l'utilisateur change la valeur dans un formulaire, l'ancien
nom ne s'affiche jamais pour la nouvelle valeur. Écart voulu avec Odoo, qui remplace la valeur
du champ par la paire : nos écrans, la grille, les domaines et les charges utiles lisent tous
`subject_id` comme un nombre, et le changer partout aurait été un chantier à lui seul.
`relation_names` est déclarée dans le schéma de **lecture** (sans quoi la réponse, validée par ce
schéma, la perdrait), avec `hidden` (jamais une colonne ni un champ de fiche) ; elle n'existe pas
dans les schémas de création et de mise à jour.

**Les champs nommés** (`core/api/relation_names.py::relation_fields`, calculé une fois par
modèle) : exactement ceux que le schéma publie avec une `resource` — clé étrangère, champ lié ou
calculé qui déclare `info["resource"]`, vrai many2many (table d'association), champs d'audit
compris. Pas une relation possédée (one2many) : ses lignes sont lues depuis la ressource enfant
(`OwnedRelationField`), avec leur propre nom.

**Les règles de lecture.**
- Les noms des cibles se lisent en **mode système, en lot** : une requête par modèle cible pour
  toute la page (par lots de 500 identifiants), jamais une par ligne, et **pour le seul nom**
  (traduit s'il reprend une valeur livrée par un module, § 28.L).
- Seuls les identifiants présents dans les lignes renvoyées sont nommés ; ces lignes ont déjà
  passé le filtre de lecture de l'utilisateur (§ M). Rien d'autre n'est lisible par ce chemin.
- Un many2many est relu, lui aussi, en mode système **pour ses identifiants**, quand l'utilisateur
  est restreint : le lien (« ce cours a ce professeur ») appartient à la ligne lisible. Sans cela,
  le chargement de la collection, filtré par les règles de la cible, ferait disparaître le
  professeur de la relation. Une relation possédée reste filtrée (§ M). Limite connue, inchangée :
  à l'écriture, `update()` ne rattache que des cibles lisibles ; un lien vers une cible illisible
  n'est ni ajouté ni retiré par le formulaire (SQLAlchemy ne compare qu'avec la collection
  chargée, filtrée).

**Coût.** `generic.py::serialize_records` sérialise les lignes, puis ajoute les noms
(`attach_relation_names`) : une requête par modèle cible et, pour un utilisateur restreint, une
pour relire les lignes et une par many2many — un coût fixe par page, indépendant du nombre de
lignes. Le nom d'une cible peut lire des relations (« 6e A - Allemand » lit la partition et sa
classe) : elles sont chargées en lot avec les cibles, d'après les relations que déclare le modèle
(`_display_name_depends`, § 15.AN). Mesuré sur la base de démonstration (500 lignes) : cours,
12 requêtes et 15 à 25 ms ; élèves, 8 requêtes, 10 ms (55 et 77 requêtes avant les déclarations
`_display_name_depends`). `sqla_to_dict` (un seul enregistrement) passe par le même chemin. Une
boucle qui sérialise plusieurs enregistrements doit appeler `serialize_records`, jamais
`sqla_to_dict` ligne par ligne.

**Côté front** (`utils/relationNames.ts`) : `relationNamesOf(ligne, champ)` donne les noms par
identifiant. Ils servent :
- aux widgets de relation (`widgets/registry.ts` les passe dans `relation.labels`, lus par
  `useRelationAutocomplete.labelOf`) pour une valeur absente des options (§ 31.E) ;
- au regroupement de `GenericList` (libellé d'un groupe sur une relation, § 15.Z) et au texte
  d'une cellule (`getDisplayValue` : copie, tri, recherche) ;
- au formulaire de modification groupée (noms de la première fiche).
À défaut (valeur choisie dans la session sans nom connu), le libellé est « Élément n° 12 ». Une
valeur choisie par « Rechercher plus… » prend le nom de la ligne choisie (`GenericListModal` émet
les lignes avec les identifiants).

**Tests** : `backend/tests/test_relation_names.py` (contrat, compte sans groupe, professeur
illisible nommé dans un cours lisible, seuls les identifiants des lignes lisibles nommés, coût
indépendant du nombre de lignes et des cibles, déclarations `_display_name_depends` valides) ;
front : `utils/relationNames.test.ts`, `GenericList.groupLabels.test.ts`,
`SearchableSelect.relation.test.ts`, `SearchableMultiSelect.relation.test.ts`,
`widgets/registry.test.ts`.

### E. Garde-fou RPC (`base.py::requires_access`, `generic.py::_check_rpc_access`)

`/api/generic/{resource}/call/{method}` (classe et instance) exécute n'importe quelle méthode
Python du modèle — contourne totalement le CRUD. `@requires_access("read"|"write"|"create"|
"unlink")` marque une méthode comme RPC-appelable ; **refus par défaut (403)** pour toute méthode
non décorée. Nécessaire en plus des contrôles déjà dans `create()`/`update()`/`delete()` :
certaines méthodes RPC (calcul, export, déclenchement du solveur) n'appellent AUCUNE d'elles et y
échapperaient sinon totalement.

💬 **Comparaison avec Odoo** : Odoo n'a **pas** de garde automatique universelle sur ses méthodes
métier personnalisées — il compte sur les appels internes à `write()`/`create()`/`unlink()` (protégés)
et sur des appels manuels explicites à `check_access_rights()` qu'un développeur doit penser à
ajouter. Une méthode métier sans écriture interne et sans vérification explicite n'est donc pas
protégée non plus dans Odoo — le refus par défaut retenu ici est délibérément **plus strict** que le
comportement réel d'Odoo, pas un simple alignement dessus.

### F. Audit des contournements du CRUD (`backend/app/modules/timetable_base/timetable_routes.py`)

`/api/timetable/*` (score, heatmap, solve/stop/reset ; `structures/simulate-change`/`apply-change`
jusqu'à leur suppression, audit SEP-4, § 15.AJ) ne passe jamais par le CRUD générique — deux traitements distincts, selon que la route mute des
données ou non :
- **Routes qui mutent déjà via `Course.update()`** (`PUT /courses/{id}`) :
  héritent automatiquement du contrôle d'instance — mais leur LECTURE initiale utilisait `db.get()`/
  une requête brute, contournant le filtre de lecture. Corrigé : `Course.read(db, domain=...)` (pas
  `db.get()`) pour `update_course`, `Course._apply_access_read_filter()` appliqué à la requête brute
  des routes de placement — un cours hors du domaine de l'utilisateur reste invisible
  (404), pas juste protégé en écriture après avoir déjà révélé son existence.
- **Routes sans équivalent CRUD** (`score`, `heatmap`, `solve`, `stop`, `reset`) :
  vérification explicite (`_require_course_access(db, "read"|"write")`), portant sur le MODÈLE
  Course et non par enregistrement — ces routes agissent sur **tous** les cours à la fois, jamais
  sur un cours précis. D'où un traitement **dissymétrique entre lecture et écriture** :
  - *lecture* (`score`, `heatmap`) : `perm_read` suffit, un domaine restrictif
    n'est pas appliqué. Ces routes renvoient des agrégats calculés sur l'ensemble des cours — un
    lecteur restreint par domaine voit donc un score global. **Limite assumée**, verrouillée par un
    test pour qu'elle ne change pas par inadvertance ;
  - *écriture* (`stop`, `reset`) :
    `perm_write` **ne suffit pas** s'il est assorti d'un domaine. Un domaine signifie « vous pouvez
    écrire sur CE sous-ensemble », or ces routes ne savent pas se restreindre à un sous-ensemble :
    les laisser passer ferait déborder l'écriture hors du domaine, exactement ce que le domaine
    interdit. Refus (403) plutôt qu'une écriture qui déborde. Détection via
    `access_domain_clause()` — `clause is None` ⟺ droit total, donc une seule ligne
    `ir_model_access` sans domaine (même venue d'un autre groupe) suffit à autoriser l'action,
    cohérent avec la combinaison en OR appliquée partout ailleurs.

`_require_course_access` est par ailleurs **fail-closed sur le drapeau `db.skolastix_user_id`
absent** (`RuntimeError`), contrairement au reste du moteur de droits (`base.py`,
`generic.py::_check_rpc_access`) qui traite cette absence comme un mode système légitime. La
différence tient au point d'appel : ces fonctions-là sont aussi traversées par du code interne
(seed, cascades, `@constrains`, solveur), qui doit voir toutes les données ; celle-ci n'est appelée
que depuis des routes HTTP, où `current_db_user` a nécessairement déjà posé le drapeau (dépendance
de routeur, garantie au démarrage par §18.K). Un drapeau absent ne peut donc y signaler qu'un
câblage cassé — cas où laisser passer une remise à zéro de tous les cours serait le pire des
comportements.

⚠️ Ce fail-closed n'a été rendu possible qu'en corrigeant d'abord les **suites de tests HTTP**
(`test_api.py`, `test_generic.py`), qui substituaient `current_db_user` par `lambda: None` : elles
s'exécutaient donc intégralement en mode système, moteur de droits désactivé, et ne validaient rien
du comportement réel des routes vis-à-vis des droits. Elles posent désormais un vrai utilisateur
admin via `db_test_utils.make_admin_user_override()` (même amorçage qu'en production,
`init_db.seed_admin_access`). Un seul test a changé de résultat, et il était révélateur :
`test_generic_dynamic_method_execution` attendait `200` sur un appel RPC à une méthode **non
décorée** `@requires_access` — il ne passait que parce que le garde-fou RPC (§18.E) était inopérant
en mode système. Attendu corrigé à `403`, qui est le comportement réel pour tout utilisateur
authentifié, admin compris.

**Limite connue, documentée plutôt que dissimulée** : les `db.query()`/`db.execute()` internes aux
modèles (cascades, `@constrains`, propriétés `@exposed` type synthèse TRMD) tournent "en système"
par construction — pas de risque nouveau pour ce cas. Une méthode `@exposed`/RPC qui retournerait
elle-même des données agrégées d'un AUTRE modèle échapperait, elle, au filtrage ligne par ligne —
hors du périmètre "droits par modèle" retenu ici (pas de droit au niveau champ).

**Routes de changement de structure** (`simulate-change`, `apply-change`) : **supprimées** (audit
d'architecture du 2026-12-29, SEP-4). La règle qu'elles orchestraient depuis l'interface — retirer de
la grille les cours placés qui utilisent une ressource supprimée — est dans le `delete()` des
modèles, en une transaction, et son impact passe par la confirmation générique (409) : voir § 15.AJ,
« Suppression avec impact ». Leurs écarts (personnel non enseignant oublié par `apply-change`,
`diagnostic_history_id` à 42 en dur) disparaissent avec elles.

### G. Amorçage structurel (`init_db.py::seed_admin_access`)

Groupe "Admin", droits complets sur **tous** les modèles — tables ORM réelles
(`Base.registry.mappers`, comme `MODEL_MAP` dans `generic.py`) **et** ressources virtuelles
(`TransientModel`, ex: `WizardCourseGeneration`, `TrmdLine` — jamais dans `Base.registry.mappers`,
qui ne connaît que les classes mappées sur une vraie table). Découverte par parcours, pas une liste
écrite à la main : tout futur modèle est couvert automatiquement. Un test dédié
(`test_access_control.py::TestAdminSeedCoverage`) échoue si un modèle (réel ou virtuel) n'a pas sa
ligne — le vrai garde-fou est ce test, pas la mémoire du développeur. `ir_model_access`/`res_groups`
sont eux-mêmes mappés, donc inclus par la même boucle.

⚠️ **Deux pièges rencontrés en vérifiant en conditions réelles** (aucun des deux détecté par
`pytest` seul — la raison précise pour laquelle la vérification `curl`/navigateur reste obligatoire
en plus des tests) :
1. Le compte de démonstration (`demo@skolastix.app`, voir §17) n'était initialement rattaché à
   AUCUN `ResGroup` — dès que le moteur de droits est devenu actif sur `app_router`, ce compte se
   serait retrouvé sans aucun accès. Corrigé dans `init_demo.py` : ajouté explicitement au groupe
   "Admin" au moment du seed.
2. **Découverte incomplète des `TransientModel` en dehors du process applicatif normal** :
   `backend/app/core/models/__init__.py` n'importe pas TOUS les fichiers du paquet (`wizard_course_
   generation.py`/`trmd_synthesis.py` n'y sont jamais réexportés — seul `generic.py`, via son
   parcours `pkgutil.iter_modules` au chargement du process API, les importe réellement). Résultat :
   lancé comme script autonome (`python -m backend.app.demo.init_demo`, le flux normal de reseed —
   voir §17), `TransientModel.__subclasses__()` ne voyait PAS ces deux classes (jamais exécutées),
   donc aucune ligne `ir_model_access` générée pour elles — deux entrées de menu (génération des
   cours, TRMD) invisibles même pour Admin dès que le lot 4bis (filtrage du menu, voir H) est devenu
   actif. Ce test `pytest` passait pourtant : la suite de tests importe `generic.py` ailleurs dans
   la même session process, ce qui déclenche accidentellement la découverte complète pour TOUS les
   tests suivants — masquant exactement le chemin qui casse en usage réel (le script `init_demo.py`
   seul, sans jamais importer `generic.py`). Corrigé : `seed_admin_access()` reproduit désormais le
   même parcours `pkgutil.iter_modules` que `generic.py`, au lieu d'un simple `import backend.app.
   models`.

### H. Filtrage du menu par droits, lecture seule automatique (`ui_endpoints.py::filter_menu_for_user`)

`GET /api/ui/menus` exige désormais `Depends(current_db_user)` (route dédiée, pas au niveau routeur
— voir `main.py`) : le menu dépend de l'identité, il ne peut plus être une simple lecture de fichier
statique. Filtrage **bottom-up** de l'arbre `ui.json`, appliqué après `validate_menu_ids` :
- **Nœud intermédiaire** (`children`) : affiché seulement si au moins un enfant filtré subsiste.
- **Feuille `panels`** : affichée seulement si l'utilisateur a un droit de **lecture** sur **chaque**
  `resourceKey` référencé par ses panels — un panel sans `resourceKey` (`TimetableGrid`,
  `PreferenceGrid`, `PeriodTransitionManager`) n'est jamais gatable, toujours affiché par défaut.
  Chaque panel avec `resourceKey` reçoit en plus `panel.access.readOnly` (pas de droit
  d'**écriture** sur cette ressource).
- **Feuille `action`** (ex: "Générer les cours") : affichée seulement si l'utilisateur a un droit
  d'**écriture** (pas juste lecture) sur son `resourceKey` — une action est par nature une opération
  de mutation, pas une simple consultation.
- **Balise `"groups": ["Nom de ResGroup", ...]`**, sur N'IMPORTE QUEL nœud (intermédiaire ou
  feuille) : condition **supplémentaire**, pas un remplacement des règles ci-dessus — l'utilisateur
  doit appartenir à au moins un des groupes nommés (héritage `implied_groups` compris,
  `resolve_effective_group_objects()`) pour que la branche entière soit affichée. Comparaison par
  **nom** de groupe (`ResGroup.name`), pas par id — un fichier `ui.json` statique référence un nom
  stable, jamais un id qui varierait d'une base à l'autre.

**Frontend** (`App.vue::accessAwareListConfig`/`accessAwareFormConfig`) : aucun nouveau composant —
`panel.access.readOnly` est fusionné dans les flags `listConfig`/`formConfig` déjà existants
(`editableInline`/`disableAdd`/`disableDelete` — architecture.md §15.E ; `editableForm`/`deletable`
— déjà supportés par `GenericForm.vue`, découverts en cherchant un mécanisme réutilisable plutôt que
d'en écrire un nouveau, conformément à la règle projet). Le filtrage lui-même se fait **côté
serveur** : une branche non autorisée n'est jamais envoyée au navigateur, pas juste masquée en CSS.

⚠️ Limite assumée : `filter_menu_for_user` réévalue les droits de chaque `resourceKey` à chaque
appel de `/api/ui/menus` (rechargement de page) — négligeable pour le nombre de menus actuel, à
surveiller si l'arbre grossit beaucoup.

### I. `read()` vs `browse()` — recherche et désignation (`base.py::browse`)

Il y a **deux façons de demander des enregistrements**, et elles doivent échouer différemment :

| | Question posée | Comportement |
|---|---|---|
| `read(db, domain=…)` | « les classes que j'ai le droit de voir » | filtrage **silencieux** — le filtrage EST le résultat attendu |
| `browse(db, ids)` | « les enregistrements 12, 45 et 78 » | **`AccessDeniedError`** dès qu'un seul manque |

Sur une recherche, en recevoir 3 sur 8 est la bonne réponse. Sur une désignation, l'appelant a
nommé ce qu'il voulait : en recevoir moins **sans le savoir** produirait un résultat incomplet
d'apparence complète — un PDF amputé de deux classes qui s'imprime et se distribue, un export
tronqué, un traitement par lot qui en oublie la moitié. C'est un pire mode de défaillance qu'un
refus, parce qu'il est indétectable côté appelant.

C'est la distinction `search()`/`browse()` d'Odoo, où elle vit également dans l'ORM et non dans un
contrôleur : la placer dans un endpoint en ferait une habitude locale que le prochain endpoint
oublierait. `browse()` ne contourne rien et n'ajoute aucun contrôle — elle passe par `read()`, donc
par le moteur de droits — elle compare seulement **ce qui a été demandé à ce qui a été obtenu**.

Trois choix de conception :
- **Ne dit jamais QUEL identifiant a échoué**, ni s'il est inexistant ou hors domaine — même
  politique que le 404 de l'API générique sur un identifiant unique, qui refuse déjà de confirmer
  l'existence d'un enregistrement non lisible. Ne divulgue donc rien de plus que l'existant :
  interroger les identifiants un par un donne déjà la même information via les 404.
- **Lève `AccessDeniedError`, jamais une exception HTTP** : c'est la couche modèle, le statut
  appartient à l'appelant (voir §18.J).
- **Rend l'ordre DEMANDÉ**, pas `__default_order__` : sur un lot désigné (imprimer des classes dans
  l'ordre coché), c'est l'ordre de l'appelant qui fait foi. Même comportement qu'Odoo.

⚠️ L'endpoint liste garde son `?ids=` **silencieux** : il y sert à filtrer sur un champ dérivé
calculé côté client (voir `generic.py::make_list_endpoint`), c'est une recherche déguisée, pas une
désignation. `browse()` s'adresse aux nouvelles lectures par désignation — l'endpoint d'impression
PDF en premier.

### J. Traduction HTTP des exceptions métier (`core/error_handlers.py`)

La couche modèle ne connaît pas FastAPI : `base.py` lève `ValueError`, `AccessDeniedError`,
`UnsupportedOperationError`… jamais `HTTPException`. `register_exception_handlers(app)` (appelé
depuis `main.py`) fait la traduction **une fois pour toutes les routes** :

| Exception | Statut | Origine |
|---|---|---|
| `AccessDeniedError` | 403 | moteur de droits (`base.py`, `browse()`, `@requires_access`) |
| `UnsupportedOperationError` | 405 | opération interdite sur ce modèle |
| `ExclusiveModeActiveError` | 423 | écriture pendant une résolution du solveur |
| `CompositionError` | 400 | composition de cours invalide |
| `HeatmapUnavailableError` | 500 | aide au placement impossible (`timetable_solver`) — message générique, cause et pile d'appels au journal |
| `ValueError` | 400 | validation métier — convention du projet (une centaine d'occurrences) |
| `IntegrityError` | 400 | contrainte SQL — message générique, le SQL est journalisé, jamais renvoyé |
| `RequestValidationError` | 422 | données reçues non conformes au schéma (Pydantic) — voir ci-dessous |

**Erreurs de validation de Pydantic, en clair** (2026-12-26). Une requête dont le corps ne respecte
pas le schéma (champ obligatoire absent, texte à la place d'un nombre…) produisait la réponse brute
de FastAPI, une liste `{loc, msg, type}`, que l'interface affichait telle quelle : « body.name :
Field required ». `request_validation_error_handler` la remplace par une phrase par champ, dans la
langue de l'utilisateur, avec le **libellé** du champ (« Le champ « Nom du site » est obligatoire. ») :
le modèle est retrouvé d'après le chemin (premier segment qui est une ressource, `MODEL_MAP`), le
libellé est le `title` de son schéma (`info["label"]`, traduit), le message dépend du `type` de
l'erreur Pydantic 2 (`missing`, `int_parsing`, `string_too_long`, `greater_than_equal`…, repli
générique). `detail` porte ces phrases, que l'interface affiche sans transformation ; le détail
technique reste sous `errors`. Tests : `backend/tests/test_validation_errors.py`.

**Tout le reste remonte en 500, avec sa traceback.** C'est le point de la centralisation. Chaque
endpoint générique répétait auparavant la même cascade de branches, terminée par un `except
Exception` fourre-tout qui transformait n'importe quelle exception en **400** : un `AttributeError`,
un `KeyError`, une erreur SQLAlchemy — c'est-à-dire un **bug serveur** — était annoncé au client
comme « votre requête est invalide », sans trace dans les logs, sans 500 pour la supervision, avec
le texte de l'exception interne renvoyé tel quel. Les vrais défauts se déguisaient en erreurs de
saisie. C'était particulièrement critique sur les endpoints RPC (`/call/{method}`), qui exécutent du
code métier arbitraire — donc la source la plus probable de vrais bugs.

Conséquence directe : `create`/`update`/`delete`/`defaults`/`call` n'ont plus **aucune** traduction
d'exception. `instance_call` conserve un `except Exception: db.rollback(); raise` — il re-lève au
lieu de traduire, le rollback explicite documentant qu'aucune transaction à moitié écrite ne doit
survivre à cet endpoint (`get_db` en ferait un de toute façon).

**Jamais de pile d'appels dans une réponse** (audit d'architecture du 2026-12-29, MOD-4). La pile
d'appels va au journal (`logger.exception`), le navigateur reçoit un `detail` générique. Le dernier
écart était l'adaptateur Timefold de l'aide au placement
(`timefold_engine/course_placement_adapter.py::calculate_course_heatmap`) : en cas d'échec du code
Java, il répondait 200 avec `{"error": …, "traceback": …}`, que le front prenait de surcroît pour une
aide au placement. Il journalise maintenant l'erreur et lève `HeatmapUnavailableError`
(`engine_protocol.py`, déclarée dans les `HTTP_EXCEPTIONS` du module `timetable_solver`), traduite en
500 au format habituel ; le front affiche alors « aide indisponible » (`fetchCourseHeatmap` rend
`null`). Le code Java (`java_heatmap_hook/`) n'est pas modifié (décision du 2026-12-29). Tests :
`timetable_solver/tests/test_solver.py::test_calculate_heatmap_java_propagates_errors_instead_of_swallowing_them`,
`test_heatmap_failure_reaches_the_browser_as_a_generic_error`. L'enveloppe d'erreur unique, avec des
codes déclarés, reste à venir (SEP-6, vague 2).

⚠️ Exception délibérée : `make_onchange_endpoint` garde son `except Exception` et répond **200**
avec `{"status": "error", "message": …, "diff": {}}`. Un onchange qui échoue ne doit pas bloquer la
saisie en cours — contrat distinct, assumé, pas un oubli du nettoyage.

`ValueError` comme erreur de validation métier n'est pas une interception opportuniste : c'est la
convention explicite du projet, déjà énoncée dans la docstring d'`AccessDeniedError` (« plutôt que
le 400 générique réservé aux erreurs de validation métier »).

### K. Garde-fou de portée des routes, vérifié au démarrage (`core/route_guard.py`)

Le moteur de droits ne s'active que si `db.skolastix_user_id` est posé, ce que seul
`current_db_user` fait, à la frontière HTTP (§18.B). Conséquence directe : **un routeur monté sans
cette dépendance ne plante pas — il répond normalement, en mode système, avec l'intégralité des
données.** `read()` croit alors être appelé par du code interne (seed, cascades, solveur) et ne
filtre rien. Aucune erreur, aucun log : le seul type de défaillance qui ne se découvre jamais à
l'usage.

`assert_all_routes_scoped(app)`, appelé dans le `lifespan` de `main.py`, refuse le démarrage si une
route n'est ni authentifiée ni explicitement dispensée. Trois issues possibles pour une route :

| Portée | Marqueur | Ce que ça couvre |
|---|---|---|
| Données d'une base | `Depends(current_db_user)` | moteur de droits complet — toutes les routes applicatives |
| Administration d'instance | `Depends(require_instance_session)` | agit sur des bases, pas sur des lignes : identité vérifiée, moteur de droits sans objet |
| Aucune | `@system_scoped("raison")` | l'authentification elle-même + healthcheck + sélecteur de base |

**Conception : liste blanche d'exceptions, pas liste de zones à protéger.** Une première version
énumérait les préfixes applicatifs à contrôler (`/api/generic`, `/api/timetable`…) — rejetée, elle
reproduisait exactement le problème qu'elle prétendait résoudre (on oublie d'y ajouter le préfixe
suivant, et l'oubli est de nouveau silencieux). Ici, **toute** route est concernée par défaut et la
dérogation se déclare sur la route elle-même : il n'existe aucune liste centrale à tenir à jour, et
ajouter un routeur sans dépendance de portée fait échouer le démarrage en le nommant.

L'argument `reason` de `@system_scoped` n'est pas décoratif : c'est ce qu'on relit en audit, et
`test_route_guard.py` vérifie à la fois **la liste** des dérogations (en ajouter une casse le test
— acte délibéré, pas une ligne qui passe en revue) et le fait que chacune soit motivée.

Le parcours de l'arbre de dépendances est **récursif** : une dépendance posée par
`include_router(dependencies=[...])` et une dépendance d'endpoint se retrouvent au même endroit,
mais `current_db_user` peut aussi être atteint indirectement (il dépend lui-même de
`require_instance_session` et `get_db`). Un parcours du premier niveau seul donnerait des faux
positifs sur les 800+ routes de `generic.py`, qui ne déclarent que `Depends(get_db)` et tiennent
leur protection du niveau routeur.

État à la mise en place : 826 routes protégées par `current_db_user`, 7 par
`require_instance_session`, 10 dispensées (authentification, `/`, `/api/instance/databases`).
**Depuis le lot sécurité (§24) : 9 dispensées** — `/api/instance/databases` a été supprimée au
profit de `my-databases`, qui exige une session.
`GET /test-openapi` — vestige de debug qui exposait le schéma OpenAPI complet et les tracebacks —
a été supprimé à cette occasion plutôt que marqué.

💬 **Comparaison avec Odoo** : Odoo n'a pas d'équivalent, parce qu'il n'en a pas besoin — le
contrôle y est porté par l'ORM (`_read` applique les `ir.rules` quel que soit l'appelant), pas par
le routage. La contrepartie du choix retenu ici (point d'application au niveau `read()`, §18.B) est
précisément qu'il dépend d'un câblage de routage correct — ce garde-fou est ce qui rend ce câblage
non-oubliable.

**Routes `async def` et session SQL** (audit d'architecture du 2026-12-29, BACK-8 point 2). Une route
`async def` s'exécute **sur la boucle d'événements** du worker : tant qu'elle fait un travail
synchrone, aucune autre requête de ce worker n'avance, pour aucun établissement. Une route `def` est
exécutée par FastAPI dans un fil à part. La session SQLAlchemy étant synchrone, `create_database`
figeait tout le worker environ 3 s (création de la base, modules, données de départ) et
`password_reset_request` faisait son SQL sur la boucle : les deux sont passées en `def`.
`generate_report` lisait aussi les modules inactifs sur la boucle avant ses `run_in_threadpool` :
corrigé. Règle vérifiée par `tests/test_async_routes.py`, sans liste d'exceptions : dans une route
`async def`, la session reçue par `Depends(get_db)` ne sert **que** d'argument à
`run_in_threadpool(...)` (seul `db.get_bind()`, qui ne parle pas à la base, est toléré), et aucune
session n'est ouverte à la main (`sessionmaker_for`, `Session(...)`) hors de `run_in_threadpool`.
Le test vérifie aussi qu'il voit bien les routes concernées (rapports, assistant IA) et qu'il
attrape une route fautive fabriquée pour l'occasion. Une route `async` ne se justifie que par une
attente réelle (fournisseur d'identité, assistant IA, pool d'impression) ; sinon, `def`.

### L. Groupes système protégés, groupe "Consultation", dernier administrateur

`ResGroup.is_system_generated`/`IrModelAccess.is_system_generated` (bool, défaut `False`) — même
patron que `Partition.is_system_generated`/`ClassPart.is_system_generated` (§15, `models/group.py`) :
un objet créé par le seed (`init_db.py::seed_admin_access`/`seed_readonly_access`) n'est ni
renommable ni supprimable. `create()`/`update()` protègent le champ lui-même par un sentinel
`_system_write` (poppé du dict, jamais atteignable depuis un payload API filtré par `clean_payload`)
— même convention que `Partition.special_type` ; les `INSERT` bruts du seed contournent de toute
façon `CRUDMixin`, donc n'ont pas besoin de ce sentinel, seule la colonne compte pour eux.

**Carve-out volontaire sur `ResGroup`, absent sur `IrModelAccess`** : un groupe système protège sa
propre structure (`name`, `implied_group_ids`…) mais laisse `user_ids` (l'appartenance) librement
modifiable — `instance_endpoints.py::create_database` en dépend déjà pour rattacher l'admin désigné
d'une nouvelle base au groupe "Admin" via un simple `admin_group.update(db, {"user_ids": [...]})`.
Une ligne `ir_model_access`, elle, n'a pas d'équivalent "appartenance" à faire évoluer : protégée
dans son intégralité.

**Groupe "Consultation"** (`seed_readonly_access`, miroir de `seed_admin_access` — factorisé via
`_all_tablenames()`) : lecture seule sur tous les modèles, à L'EXCEPTION de
`SECURITY_SENSITIVE_TABLENAMES` (`users`, `user_identity_providers`, `res_groups`,
`ir_model_access`, `password_reset_tokens`) — **aucune** ligne `ir_model_access` n'est créée pour ces
tables, donc aucun accès du tout (même principe "aucune ligne = aucun accès" que partout ailleurs,
§18), pas seulement une restriction en écriture. Un simple consultant en lecture seule sur le reste
de la base ne doit pas pouvoir lister les comptes, leurs emails, ni la configuration des droits.
Conséquence gratuite : `filter_menu_for_user` (§18.H) masque déjà, sans code dédié, toute la section
de menu "Comptes & droits" (voir plus bas) à un membre de Consultation.

**Groupes fonctionnels du socle « Export de données » et « Import de données »** (chantier
import/export, § 29) : déclarés par `core/security.json` (clé `groups`, comme un module déclare les
siens), donc groupes système. `compute_rights` les fait impliquer par Admin (constantes
`EXPORT_GROUP`, `IMPORT_GROUP` de `core/modules/security.py`). Le contrôle se fait par
`access_control.user_has_group(db, nom)`, héritage compris, toujours **en plus** des droits sur le
modèle. `sync_rights` ignore désormais une implication vers un groupe hors d'une synchronisation
partielle (`only_groups`) au lieu d'échouer.

**Dernier administrateur — trois chemins indépendants, trois points d'application** (`_admin_group`,
`access.py`, cherche le `ResGroup` nommé "Admin") :
- `ResGroup.update()` : après délégation à `super()` (donc la nouvelle collection déjà appliquée),
  `if instance.name == "Admin" and not instance.users: raise ValueError(...)` — vide le groupe via
  `user_ids`.
- `User.update()` : si `group_ids` fait partie de la requête, revérifie `_admin_group(db).users`
  après délégation — retire le groupe depuis le côté utilisateur.
- `User.delete()` : avant délégation, si `self` est l'UNIQUE membre du groupe "Admin", refuse — couvre
  aussi la suppression indirecte via `HasUserAccount.delete()` (§17.A, un `Teacher`/`Student` lié).

⚠️ **Piège du dict `vals` muté en place, trouvé en écrivant le test correspondant** : `CRUDMixin.
update()` retire ("pop") les clés de relation collection (dont `group_ids`) du dict `vals` PENDANT
son propre traitement — `vals` étant passé par référence, un test `'group_ids' in vals` fait APRÈS
l'appel à `super().update(db, vals)` verrait toujours cette clé absente, qu'elle ait ou non fait
partie de la requête initiale. Le booléen `group_ids_changed = 'group_ids' in vals` doit être capturé
AVANT l'appel à `super()`, pas après.

Trois lignes de droit protégées (`is_system_generated`) ne se substituent PAS au garde-fou "dernier
administrateur" ci-dessus : même un groupe "Admin" verrouillé contre le renommage/la suppression
resterait vidable de tous ses membres sans ce contrôle dédié — deux mécanismes orthogonaux,
répondant à deux risques distincts (structure du groupe vs. composition de ses membres).

**Frontend** : nouvelle section de menu "Comptes & droits" (`ui.json`, nœud `accounts_setting` sous
"Paramètres") exposant `users`/`res_groups`/`user_identity_providers` via trois panneaux `GenericList`
/`GenericForm` — aucun nouveau composant, pure config déclarative (même patron que `groups_setting`/
`schools_setting`). Visibilité entièrement gouvernée par le moteur de droits existant (§18.H) : un
membre de "Consultation" ne la voit pas du tout (aucun accès sur les 3 `resourceKey`, voir plus
haut), un membre de "Admin" y accède en écriture complète.

**Groupe « Gestionnaire »** (22 décembre 2026, `core/modules/security.py::GESTIONNAIRE`) : tous les
droits métier, sans l'administration. C'est le profil de la personne qui construit l'emploi du temps
sans gérer les comptes, et celui du compte public d'une instance de démonstration
(§27.I). Même patron que Consultation : des droits par défaut sur chaque
objet de chaque module (ici, tous les droits, comme Admin), puis des surcharges dans
`core/security.json` : aucun droit sur `users`, `user_identity_providers`, `res_groups`,
`ir_model_access` et `password_reset_tokens`, lecture seule sur `system_settings`. La lecture seule
des paramètres protège aussi l'assistant : un Gestionnaire ne peut ni supprimer le quota, ni changer
l'adresse du fournisseur (ce qui effacerait la clé, §28.P). Comme Admin, il implique « Export de
données » et « Import de données ». Les filtres personnalisés ne sont pas restreints : une surcharge
remplace toutes les règles déjà posées pour le couple groupe/modèle, y compris une règle `access` du
même fichier, ce qui empêche de séparer lecture (les siens et les partagés) et écriture (les siens).
Un profil de confiance n'en a pas besoin. Le groupe apparaît dans une base à sa création, ou à sa
prochaine mise à niveau (synchronisation des droits, §28.C) pour une base existante.

Deux conséquences pour un profil sans droit sur `users` :
- **la recopie du nom vers le compte passe en mode système** (`HasUserAccount._sync_user_account`,
  §17.A) : corriger le nom, le prénom ou l'email d'un enseignant rattaché à un compte est une
  écriture sur l'enseignant, déjà autorisée ; la recopie vers SON compte en est la conséquence, pas
  de la gestion de comptes. Seuls ces champs, et seulement ce compte ;
- **supprimer une personne rattachée à un compte reste refusé** : la suppression emporte le compte
  (`HasUserAccount.delete`), c'est de la gestion de comptes.

### M. Droits appliqués à toute lecture (`with_loader_criteria`) et `sudo` par seconde session (`core/system_mode.py`)

Lot 0 du chantier import/export ([plan_import_export.md](archive/plan_import_export.md) § 3).

**Le manque comblé.** Jusqu'ici, seul `CRUDMixin.read()`/`count()` appliquait les règles. Suivre une
relation (`course.teacher.email`), un `related_field`, un champ `@exposed`, les listes `_ids` de
`sqla_to_dict`, le corps d'un RPC ou une requête écrite à la main lisaient sans filtre. Le trou ne
faisait pas encore de dégâts (seul le groupe Consultation était restreint), mais il en aurait fait
dès les premiers profils restreints (enseignant, élève, parent).

**Le mécanisme.** Un écouteur `do_orm_execute`, posé une fois dans `core/system_mode.py`, ajoute
`with_loader_criteria(modèle, clause, include_aliases=True, propagate_to_loaders=False)` à chaque
`SELECT` de l'ORM quand la session porte un utilisateur. Les clauses sont celles du compilateur de
domaines (§ C), calculées une fois par session et par utilisateur (`read_rules`), en une requête sur
`ir_model_access` : `false()` pour un modèle sans aucun droit de lecture, l'union (OR) des domaines
sinon, rien du tout quand une ligne sans domaine existe. Ce calcul est oublié dès qu'une écriture
touche `users`, `res_groups` ou `ir_model_access` (`forget_read_rules`, à appeler aussi après une
écriture des droits en SQL brut). Pour le chargement d'une relation, seule la cible reçoit son
critère. **Un utilisateur sans aucune restriction de lecture ne reçoit aucun critère** : rien ne
change pour l'administrateur, et rien ne lui coûte.

`propagate_to_loaders=False` est voulu : l'écouteur décide à chaque requête, y compris pour les
relations chargées à la demande. Avec la valeur par défaut, le critère accompagne l'objet chargé et
s'applique à ses relations même dans un bloc système (premier constat du prototype, ci-dessous).

**Le moteur de droits lit sans filtre.** L'utilisateur, ses groupes et les lignes de droits se lisent
par la seconde session (`access_control.current_user`, `system_user`) : un consultant n'a pas le droit
de lire `res_groups`, ce qui ne doit pas l'empêcher d'avoir des droits. `current_user(db)` remplace
les `db.get(User, user_id)` des contrôles (`base.py`, `generic.py::_check_rpc_access`,
`custom_filter.py`, `timetable_routes.py`), et garde l'utilisateur en référence pour la transaction
(le cache d'identité de SQLAlchemy est faible).

**Many2one non lisible : une erreur, comme Odoo (D10).** Quand la clé étrangère est renseignée mais
que la cible est filtrée, SQLAlchemy renverrait `None`, qu'on prendrait pour « pas de valeur ». Le
même écouteur reconnaît le chargement d'un many2one (`state.is_relationship_load`,
`loader_strategy_path.prop.direction is MANYTOONE`), exécute la requête (`invoke_statement`) et lève
`AccessDeniedError` (403) si elle ne renvoie rien. Une clé vide reste `None`, sans requête ni erreur.
Les modèles ne chargent aucune relation en avance (aucun `joinedload`, `selectinload` ni
`lazy="joined"`) : ce point unique couvre tous les cas. Seule la liste générique charge en groupe les
**collections** de sa page (plus bas, « Coût d'une liste ») : une collection ne lève jamais d'erreur,
elle ne contient que les lignes lisibles, en groupe comme à la demande. `Session.get()` d'un
enregistrement caché renvoie `None` (même sémantique que `read()` : une recherche filtre).

**`sudo(db)` : le mode système, porté par une seconde session.** Dans Odoo, le mode sudo est porté
par chaque enregistrement (son environnement) : la même ligne peut exister comme enregistrement
normal et comme enregistrement sudo. Dans SQLAlchemy, une ligne correspond à **un seul objet par
session**, et un drapeau sur la session échoue dans les deux sens (constaté sur un prototype) : le
critère accompagne un objet chargé en mode utilisateur (un `@constrains` qui part de `self` resterait
filtré), et une collection chargée en mode système reste ensuite visible de l'utilisateur. D'où :

```python
with sudo(db) as sdb:   # mode système délibéré : <pourquoi> (exigé par test_system_mode_sessions.py)
    conflicts = sdb.scalars(select(Course).where(...)).all()
```

- **Session sans utilisateur** (seed, solveur, tâche de fond) : `sudo(db)` renvoie `db`.
- **Utilisateur sans restriction de lecture** : le filtre ne faisait rien ; `sudo` suspend
  l'utilisateur sur `db` le temps du bloc (seuls les contrôles d'écriture tombent), sans seconde
  session ni surcoût.
- **Utilisateur restreint** : seconde session sans utilisateur, ouverte sur la **même connexion**
  (`Session(bind=db.connection())`), donc dans la même transaction. Elle voit les écritures pas
  encore validées de l'utilisateur (`sudo` commence par un `flush`), et un rollback de la requête
  annule aussi les siennes. Son cache est séparé : rien de ce qu'elle charge n'arrive dans la session
  de l'utilisateur. Elle est créée au premier besoin, gardée jusqu'à la fin de la transaction
  (`after_transaction_end`), et oublie son cache à chaque entrée si l'utilisateur a écrit entre-temps.
  À la sortie, ses écritures sont envoyées en base et, s'il y en a eu, la session de l'utilisateur
  est rafraîchie (`expire_all`).
- Les drapeaux ambiants de `db` (§ 15.G, § 15.V : `_syncing_…`, `filter_discipline_id`…) sont recopiés
  sur la seconde session à chaque entrée, pour qu'une garde de réentrance posée par l'appelant soit
  vue du code système. **Piège rencontré** : `Session.info` est une propriété mémoïsée, absente de
  `vars()` tant qu'on n'y a pas accédé ; la recopier faisait partager le même `info` aux deux
  sessions. Tout nom défini par la classe `Session` est donc exclu de la recopie.
- **Deux règles** : on n'échange pas d'objets entre les deux sessions, seulement des identifiants
  (`system_copy(sdb, objet)` donne la copie système d'un objet) ; et le code s'écrit de la même façon
  dans les trois cas, `sdb` pouvant être `db` lui-même.
- **Auteur** : la seconde session porte `skolastix_audit_user_id`, que `stamp_audit_fields` utilise à
  défaut d'utilisateur — une écriture système faite pour le compte de quelqu'un garde son auteur,
  comme `sudo()` chez Odoo conserve `env.uid`.
- **Justification écrite** : comme une session ouverte hors requête, chaque `with sudo(` est
  précédé (ou suivi sur la même ligne) d'un commentaire qui dit « mode système » et pourquoi
  (`test_system_mode_sessions.py::test_every_sudo_block_is_justified_in_writing`).
- **Garde-fou de sortie** : `serialize_execution_result` refuse un objet de la seconde session. Une
  donnée lue sans filtre ne repart vers l'utilisateur que sous forme d'un dictionnaire construit
  exprès.

**Ce qui tourne en mode système, et pourquoi.**
- **Les `@constrains`** (`CRUDMixin._run_constraints`) : un contrôle d'intégrité doit voir les lignes
  cachées — sans quoi un doublon ou un chevauchement avec une ligne invisible passerait sans un mot —
  et une cascade écrit ce que la règle métier exige, pas ce que l'utilisateur aurait le droit
  d'écrire. Pour un utilisateur restreint, les contrôles tournent sur la copie système de
  l'enregistrement (`sdb.get(type(self), self.id)` après un `flush`) avec `sdb` comme `db`.
  Conséquence voulue : une création ou modification en cascade faite par un contrôle n'exige plus
  les droits de l'utilisateur sur la table visée. Les deux usages de `get_history` des modules sont
  dans des `@validates`, exécutés au moment de l'affectation sur l'objet de l'utilisateur : la
  copie ne les touche pas.
- **Les cascades de suppression** (`_cascade_delete_dependents`, § 15.H) : elles suivent le schéma
  (`ondelete`), pas les droits ni ce que l'utilisateur voit des tables dépendantes.
- **La relecture après écriture** (`_reload_after_write`) : celui qui vient d'écrire un enregistrement
  en connaît le contenu, même hors de son domaine de lecture (option d'exécution
  `skolastix_system_read`, réservée au socle). Sinon, `refresh()` échouait sur un enregistrement créé
  hors de ce domaine.
- **Les paramètres système** (`SystemSetting.get_system_setting_value`), comme
  `ir.config_parameter.get_param` chez Odoo : un paramètre sert le calcul de l'application, quel que
  soit le droit de l'utilisateur sur l'écran des paramètres.
- **Le score et la carte de chaleur** (`timetable_solver/timetable_routes.py`) : agrégats sur tous les
  cours, limite assumée (§ F).
- **Le problème du calcul** (`GET /api/solver/{kind}/problem`, `solver_routes.py`, depuis le
  2026-12-30) : filtré par les droits, il était partiel (élèves, enseignants ou contraintes illisibles
  pour l'utilisateur), et le calcul, le score et l'aide au placement faits dans le navigateur
  différaient de ceux du serveur. Lu en mode système **sous bail** (le verrou n'est accordé qu'à un
  droit d'écriture sans domaine sur les cours, et le résultat s'écrit sur tous les cours : c'est un
  calcul serveur, qui lit tout), et **en aperçu** (`preview=true`) quand le droit de lecture des
  cours n'a pas de domaine. Un lecteur restreint à une partie des cours garde, en aperçu, un problème
  filtré : ce sont des données brutes des cours, pas un agrégat comme le score ; son score et son aide
  au placement locaux portent sur les cours qu'il voit (`test_access_control.py`).
- **Le nom affiché** (`display_name` dans `sqla_to_dict` pour un utilisateur restreint, et le nom
  des enregistrements liés, `relation_names`) : le nom d'un enregistrement d'une ligne lisible reste
  toujours visible (§ D), même composé de champs d'une cible illisible ; les identifiants des
  many2many d'une ligne lisible y sont relus en mode système.
- **Les trois contournements étroits** qui existaient déjà sous forme de drapeau
  (`change_password`, `set_preferences`, et la lecture de sa propre connexion locale dans `whoami`)
  passent par `sudo` : la lecture de la connexion locale de l'utilisateur est elle aussi filtrée
  désormais.

**Champs liés (`related_field`) : lus en mode système, comme Odoo (D11).** Déclarer un champ lié sur
un modèle vaut décision d'exposer cette valeur à qui peut lire le modèle, même s'il ne peut pas lire
la cible. Le getter suit la relation sur la copie système de l'enregistrement. Pour une liste,
`prefetch_for_serialization` (appelé par la liste générique) précharge en une requête par relation
les copies système et les cibles : le champ lié et le nom affiché ne coûtent pas une requête par
ligne (`test_orm_read_rules.py::TestListSerializationCost`). **L'écriture reste directe** sur la
cible (`_write_related_values`) : la faire passer par `update()` rejouait les contrôles et cascades
de la cible, qui se répercutaient en retour sur l'enregistrement d'origine (récursion constatée : un
MEF propage ses champs à ses services, qui le réécrivent). Ce qui manquait est ajouté : seules les
valeurs qui changent sont écrites, et le droit d'écriture sur la cible est contrôlé.

**Type d'un champ lié : celui de la colonne qu'il recopie, comme un `related` d'Odoo.**
`related_field.target_model(owner)` résout à froid, sans requête, le modèle désigné par la relation :
une vraie relation SQLAlchemy est lue dans le mapper ; une propriété Python (lien sans clé étrangère,
ex. `Teacher.constraint_record`, qui cherche la `ResourceConstraint` par type et identifiant de
ressource) est lue dans l'annotation de son type de retour — `-> Optional["ResourceConstraint"]`,
une chaîne résolue parmi les modèles mappés. Sans annotation, la cible reste inconnue : on n'exécute
jamais la propriété pour la deviner. `target_column(owner)` en déduit la colonne recopiée, en
remontant une chaîne de champs liés (`School.academie_id` → `RefCity.academie_id` →
`RefDepartement.academie_id`) ;
`make_pydantic_model` publie son type (booléen, nombre…) au lieu d'un type inconnu, que l'interface
traitait en texte libre (un booléen s'affichait « false » dans une zone de texte, constaté sur
l'onglet « Contraintes mobiles » de la fiche Enseignant) et que l'API acceptait sans contrôle. Le
module d'import et d'export s'appuie sur la même résolution (`data_exchange/fields.py`).
`_extra_field_types` reste prioritaire pour imposer un autre type.

**Effacer un champ lié** : `clean_payload` (mise à jour, `allow_null=True`) transmet un `None` pour
un champ lié modifiable (pas `readOnly`) qui recopie une colonne nullable — la règle d'une colonne
ordinaire (`_related_accepts_null`). Il était auparavant ignoré pour tout champ lié : vider une
contrainte dans la fiche Enseignant ne l'effaçait pas. Un champ lié en lecture seule
(`Service.division_id`) et une relation `_ids` ignorent toujours `None`.

**L'auteur, en mode système** : un `@constrains` qui dépend de la personne (et pas de ses droits) lit
`access_control.acting_user(db)`, l'utilisateur pour le compte duquel `sudo` travaille ; voir § 29.K.

**Champs calculés (`@exposed`)** : calculés en mode utilisateur. Dans `sqla_to_dict`, un champ calculé
qui suit une relation non lisible vaut `None`, plutôt qu'une erreur qui ferait échouer toute une
liste pour une seule ligne. Un champ calculé qui doit voir les données cachées le fait explicitement
par `sudo`, avec sa justification.

**Coût d'une liste (2026-12-29).** `sqla_to_dict` lit sur chaque ligne toutes les collections du
modèle (listes `_ids`). La liste générique les demande donc dans sa propre requête
(`selectinload`, passé par `read(options=...)`) : une requête par collection pour toute la page au
lieu d'une par ligne. Les règles de lecture s'y appliquent par la branche « chargement d'une
relation » de `_apply_read_rules`. Mesure sur la page de 500 élèves de la base de démonstration :
3 671 → 677 requêtes, 1,2 s → 0,3 s, réponse identique à l'octet. Les champs calculés qui suivent
des relations (`criterion_city_id`, `unaccompanied_courses`) coûtent encore une requête par ligne :
choix assumé, un mécanisme de dépendances déclarées (façon `@api.depends`) a été écarté comme trop
complexe pour le gain. Garde-fou : `test_list_prefetch.py` (coût indépendant du nombre de lignes).

**Taille de page plafonnée** (audit d'architecture du 2026-12-29, BACK-4) : `limit` vaut au plus
1 000 (`generic.py::MAX_LIST_LIMIT`, `Query(le=…)` : 422 au-delà). Sans borne, un seul
`?limit=100000` occupait le worker unique, pour toutes les bases de l'instance, avec le seul droit de
lecture. Le navigateur est compatible : `fetchAllGenericItems` pagine par 500, `fetchGenericList`
demande 1 000 par défaut et les autres appels moins.

**Préchargement pour un utilisateur restreint** (`system_mode.prefetch_for_serialization`, audit
BACK-5) : avant de sérialiser une page, les cibles des champs liés sont chargées en mode système,
une requête par relation. Seules les vraies relations de l'ORM se préchargent
(`sa_inspect(cls).relationships`) : un champ lié peut passer par une propriété Python
(`constraint_record` de `Teacher` et `Division`), que `selectinload` refusait (`ArgumentError`) —
d'où une erreur 500 des listes Professeurs et Classes pour les groupes « Consultation » et
« Gestionnaire », les seuls dont une lecture est filtrée. Une telle propriété est lue ligne par
ligne à la sérialisation. Garde-fou : `test_restricted_lists.py` ouvre **chaque** route de liste
de `MODEL_MAP` pour un membre de chacun des deux groupes (contre-épreuve faite : sans le correctif,
`teachers` et `divisions` répondent 500).

**Changements de comportement.**
- Une requête écrite à la main dans un endpoint ou un RPC est filtrée comme le reste. Deux tests qui
  vérifiaient l'état de la base avec la session d'un utilisateur simulé repassent en mode système
  avant leurs assertions (`test_instance_admin.py`).
- Un many2one non lisible lève `AccessDeniedError` ; les listes `_ids` ne contiennent plus que des
  enregistrements lisibles — sauf, depuis le 2026-12-29, celles d'un vrai many2many dans une ligne
  renvoyée par l'API, relues en mode système avec le nom de chaque cible (§ D).
- La règle § 22.B (« jamais par traversée ») n'est plus une contrainte de sécurité.

**Coût mesuré** (`test_orm_read_rules.py::TestCost`) : aucune requête de plus pour un utilisateur
sans restriction. Pour un utilisateur restreint, cinq requêtes de plus par écriture (copie système,
relecture système, et la seconde session qui oublie son cache après chaque écriture de
l'utilisateur — un oubli plus fin laisserait une collection en cache ignorer une ligne qu'il vient de
créer). Le nombre de critères ajoutés à une requête générale croît avec le nombre de modèles
restreints : à surveiller le jour où un profil réel restreint beaucoup de modèles.

**Tests** : `backend/tests/test_orm_read_rules.py` (chemins de lecture, many2one, champs liés,
règles, `sudo`, intégrité, coût) et `test_system_mode_sessions.py` (justification des `sudo`).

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

### E. Deux garanties de la console : identité liée à sa base, nom validé avant toute connexion

Les deux failles critiques de l'audit d'architecture du 2026-12-29 (`audit_architecture.md`, SEC-1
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

## 20. Affectation Automatique des Besoins aux Professeurs — Algorithme Classique (Flot à Coût Minimal)

Module d'automatisation de la phase pré-rentrée (`backend/app/modules/timetable_preparation/models/teacher_assignment_solver.py` +
`backend/app/models/wizard_teacher_assignment.py`) qui propose une affectation `Teacher` →
`Service` (non verrouillé) sur l'ensemble de l'établissement. Historique de conception complet :
`specs/archive/teacher-assignment-proposal.md`. Argumentaire classique vs
Timefold : `spec.md`, section « Affectation automatique des besoins aux professeurs ».

### A. Pourquoi un flot à coût minimal, pas un glouton

Le problème est un transport/affectation généralisée sous capacité (besoins pondérés par
`Service` × discipline, professeurs à capacité bornée), pas un problème de planification
temporelle — aucun lien avec Timefold, aucune entité de planification, aucun score. L'exigence
produit déterminante est la **minimisation globale des HSA** de l'établissement : un glouton par
ordre de priorité ne la garantit pas (un besoin traité en premier peut accaparer un professeur
préféré sans en avoir réellement besoin, gâchant sa capacité et forçant un besoin suivant à
déborder en HSA évitable — l'ordre de traitement change le résultat). Un flot à coût minimal à
deux paliers de capacité par professeur la garantit **par construction**, indépendamment de tout
ordre de traitement : le palier « normal » (coût quasi nul) est nécessairement saturé avant que la
moindre unité de flot ne passe par le palier HSA (coût volontairement écrasant, dominant toute
combinaison de coûts de priorité/compatibilité horaire à l'intérieur d'un même palier).

### B. Structure du graphe

- Un nœud « besoin » par `Service` non verrouillé, alimenté par `SOURCE` à hauteur du besoin
  pondéré (`Σ ServiceRepartition.weighted_need_weekly_duration_minutes`), avec un arc de secours
  systématique vers un puits « non couvert » (coût le plus élevé des trois paliers) — le flot
  reste toujours faisable même quand aucun professeur qualifié n'a de capacité disponible ; un
  besoin non couvert devient un avertissement, jamais une exception.
- Un nœud « palier 1 » par couple (professeur, discipline), capacité = `assignable_capacity(T, D)`
  (voir §C), coût quasi nul.
- Un nœud « pool HSA » par professeur, **partagé entre toutes ses disciplines** (le débordement de
  chaque palier 1 y converge), capacité = `Teacher.max_hsa_duration_minutes`, coût écrasant.
- Un nœud intermédiaire par (professeur, niveau) borne le **nombre de divisions distinctes** (pas
  un volume horaire) via `TeacherGradePreference.max_class_count` — capacité entrante = ce
  plafond, subdivisée en un arc de capacité 1 par division du niveau.
- Arêtes besoin → professeur uniquement entre disciplines qualifiées (`TeacherDiscipline`).
- Coût pairwise = priorité de niveau (`TeacherGradePreference.priority`, 1 à 5) + un signal de
  compatibilité horaire (proportion de créneaux `Unsuited` en commun entre le professeur et la
  division, via `ResourcePreference`) — un coût d'arête, pas une garantie de faisabilité (cette
  garantie reste le rôle de `COURSE_PLACEMENT`, en aval).

Résolu via `networkx.min_cost_flow` (seule nouvelle dépendance de ce module, `backend/
requirements.txt`) — le sous-problème reste petit (échelle d'un établissement, pas de dimension
temporelle), un flot à coût minimal s'y résout instantanément.

### C. Capacité palier 1 — cohérence avec le TRMD

`assignable_capacity(T, D) = discipline_duration_minutes − ara_duration_minutes +
are_duration_minutes − other_school_duration_minutes`, calculée sous le contexte ambiant
`db.filter_discipline_id` (même mécanisme que `trmd_synthesis.py`, voir §15.G) — ARA/ARE/CSD sont
attribuées à la discipline majeure du professeur par ce même mécanisme, sans code spécifique.
Cohérente terme à terme avec `TrmdLine.def_teached_duration_minutes`/`def_given_duration_minutes`
(ARA et CSD soustraits, identique) — une seule divergence assumée : ARE, ajoutée ici (jamais
décrémentée), quand le TRMD la range côté besoin plutôt que côté ressource (raisonnement en masse
par discipline, pas du point de vue d'un professeur précis affecté à un `Service` réel). Ce
plafond est un **plafond heuristique** qui guide le flot — il n'a pas besoin d'être l'image miroir
exacte de `Teacher.hsa_duration_minutes`, qui est une vérité rétrospective calculée sur les
`Course` réels une fois l'affectation faite, pas une entrée du flot.

### D. Réparation par re-résolution contrainte (incompatibilités, plafond de classes)

Les incompatibilités entre professeurs (portée : jamais dans la même équipe pédagogique, donc
jamais deux professeurs incompatibles affectés à des `Service` de la même division) et le
dépassement de `TeacherGradePreference.max_class_count` ne sont pas représentables proprement dans
le graphe de flot (couplage entre décisions simultanées sur une même division/un même niveau).
Traités par une passe de réparation après résolution, **pas par un essai heuristique borné** :
interdire temporairement l'arête du professeur en conflit et **relancer la résolution complète**
du flot sous cette contrainte. Un flot à coût minimal est un algorithme exact : s'il existe une
réaffectation possible — même en cascade sur plusieurs professeurs — le solveur la trouve
nativement, sans recherche combinatoire séparée à écrire. Si ça échoue, tentative symétrique sur
l'autre professeur du conflit. Seulement si les deux tentatives échouent — une certitude garantie
par l'optimalité du flot, pas une estimation — le conflit est surfacé comme avertissement à
l'utilisateur, non bloquant. Garde-fou implémenté : une "résolution" qui laisse le service du
professeur interdit sans aucun remplaçant n'en est pas une (transformerait silencieusement le
conflit en besoin non couvert) — vérifié explicitement avant d'accepter une réparation.

### E. Wizard (simulate/apply) et aperçu de liste transitoire

`WizardTeacherAssignment` (`TransientModel` + `__actions__`, même patron que
`WizardCourseGeneration`) : trois étapes — simulation (`rpc_simulate`, ne modifie rien en base),
review (`rpc_apply`, écrit dans `Service.teacher_ids`, ignore tout `Service` verrouillé
entre-temps), résultat. L'étape de review affiche les propositions via un nouveau type de champ
`list_preview` (`frontend/src/components/widgets/ListPreviewField.vue`) — un aperçu de lignes déjà
en mémoire (jamais récupérées depuis `/api/generic/{resource}`), habillage léger autour de
`GenericList` : **aucun changement n'a été nécessaire dans `GenericList.vue`**, qui ne fait déjà
que rendre le tableau `items` qu'on lui donne (aucune logique de fetch n'y vit, c'est toujours
l'appelant qui la porte) — la sélection multiple déjà existante de `GenericList` (cases à cocher,
toutes cochées par défaut) est détournée en "à valider" plutôt qu'en action groupée classique :
décocher une ligne la retire de `modelValue`, donc de ce que `rpc_apply` recevra à la validation.

## 21. Génération des Groupes de Spécialité (Réforme du Lycée)

### A. Comparatif des logiciels du marché et positionnement retenu

Les logiciels du marché suivent tous le même pipeline en 6 temps (offre → recueil des vœux →
parcours → constitution des groupes → barrettes → cours), mais divergent sur qui décide des
barrettes. Trois modes de génération se rencontrent :
1. **« En répartissant les groupes sur X alignements »** : barrette précalculée, algorithme de
   bin-packing/coloration de graphe.
2. **« En réservant un créneau supplémentaire pour du tronc commun »** : réaffecte les élèves aux
   classes elles-mêmes selon leurs spécialités — touche un périmètre différent (composition des
   `Division`), écarté de Skolastix pour cette raison (déjà un chantier séparé, l'écran
   "Affectation élèves").
3. **« En minimisant les liens entre les groupes »** : aucun alignement précalculé, la non-collision
   est déléguée au moteur de placement.

**Skolastix retient le mode 3 en v1** : aucun `Alignment` n'est construit par le wizard de
génération — chaque `Service` de spécialité est posé directement sur un `Group` (voir C
ci-dessous), et la non-collision entre les spécialités choisies par un même élève repose
entièrement sur le mécanisme générique déjà en place (`ClassPartLink` auto-généré entre
partitions d'une même division, `group_link_conflict` côté solveur, voir §8) — sans qu'aucun code
nouveau n'ait été nécessaire pour cette garantie. Le mode 1 (barrette précalculée, glouton) reste
un chantier ultérieur distinct, greffé sur le même modèle de données.

Point notable relevé lors de ce comparatif : la génération des cours de spécialité n'est pas
toujours reliée au TRMD prévisionnel. Certains logiciels imposent un report **manuel** du nombre de
groupes calculé vers les besoins prévisionnels ; d'autres font transiter la génération par leur
concept de service, connecté nativement au TRMD. Skolastix suit cette seconde voie — voir C,
génération automatique du gabarit `MefService`.

### B. Modèle de données

- **`RefGrade.specialty_choice_limit`** (Entier optionnel) : plafond de vœux de spécialité pour ce
  niveau (3 en Première, 2 en Terminale, `NULL` = niveau non concerné) — champ explicite plutôt
  que déduit de `RefGrade.name` (texte libre saisi par l'établissement, non fiable pour une règle
  métier). Même frontière que celle déjà utilisée pour la mutualisation de l'effectif réduit (voir
  §4).
- **`StudentSpecialtyChoice`** (`student_id`, `subject_id`, `rank`) : un vœu de spécialité, exposé
  sur `Student` via le widget générique `many2many_ordered_list` (aujourd'hui : le widget `one2many`, défaut d'une relation possédée ; même patron que
  `Mef.mef_services`). Contraintes : la matière doit être `is_specialty=True` ; le rang ne peut pas
  dépasser `specialty_choice_limit` du niveau de l'élève (erreur explicite si ce plafond n'est pas
  configuré — un niveau silencieusement pris pour "sans spécialités" serait une source de bug plus
  discrète qu'une erreur bloquante) ; unicité `(student_id, subject_id)`.
- **`SpecialtyGroupConfig`** (`subject_id`, `ref_grade_id`, `max_students_per_group`,
  `max_groups_count` optionnel) : seuils de constitution des groupes, **par niveau, jamais par
  MEF** — un établissement propose en général une seule offre de spécialités pour tous ses MEF d'un
  même niveau, contrairement au reste de la couche Service (voir §4) qui est structurellement
  ancrée à un MEF. Unicité `(subject_id, ref_grade_id)`.
- **`MefService(mef_id, subject_id)` devient unique** (nouvelle `@constrains()`) : condition
  nécessaire à la recherche "find-or-create" du wizard (voir C) — le besoin en heures d'une matière
  pour un MEF est indépendant des professeurs qui la dispensent ensuite, la multiplicité vient
  toujours de `Service` (un par groupe), jamais de `MefService` lui-même.

### C. Wizard `wizard_specialty_group_generation.py`

Même patron que `WizardTeacherAssignment` (§20.E) : trois étapes (sélection du niveau / aperçu /
résultat), `rpc_preview` en dry-run suivi de `rpc_generate`, deux fois le **même** calcul
(`_compute_specialty_plan`) pour garantir que l'aperçu et la génération ne peuvent jamais diverger.

- **Regroupement en parcours** : les `StudentSpecialtyChoice` d'un élève, triées par rang, forment
  un tuple — les élèves partageant le même tuple sont comptés ensemble à l'aperçu (colonne
  "Parcours").
- **Bin-packing par matière** : glouton round-robin (mode « minimisant les liens », voir A) — pour
  chaque matière choisie, `groups_needed = ceil(effectif / max_students_per_group)`, plafonné par
  `max_groups_count` si renseigné (avec avertissement explicite en cas de dépassement, jamais une
  troncature silencieuse).
- **Partition scopée par (division, matière), pas par les deux stratégies existantes de
  `find_or_create_partition`** (§5bis) : ni `subject_ids` (une seule `ClassPart` par matière, alors
  qu'un groupe de spécialité peut nécessiter d'en distribuer plusieurs par division), ni
  `part_count` (réutiliserait n'importe quelle `Partition` de la division au même nombre de
  parties, sans lien avec la matière). Un code déterministe (`f"SPEC_{subject.code}"`) identifie
  sans ambiguïté la `Partition` propre à cette matière dans cette division — un petit résolveur
  dédié (`_find_or_create_specialty_partition`/`_ensure_specialty_class_parts`, `group.py`, juste
  après `find_or_create_partition`) plutôt qu'un mésusage des deux stratégies génériques
  existantes.
- **`Group` cross-division** : `find_or_create_group` (§6), déjà générique, sans changement.
- **`MefService` auto-généré, jamais recréé s'il existe** (recherche par `(mef_id, subject_id)`,
  voir B) : volume par défaut dérivé du référentiel officiel (6h si `specialty_choice_limit == 3`,
  4h si `== 2`), éditable ensuite comme n'importe quel `MefService`. Si le bin d'un groupe mélange
  plusieurs MEF (rare), le MEF majoritaire est retenu comme porteur du `Service` — **jamais deux
  `Service` sur le même `Group`**, ce que `_courses_from_group_service` (voir D) ne saurait pas
  dédupliquer.
- **`Service` toujours créé, jamais réutilisé** — un par groupe, en copiant les champs miroirs du
  `MefService` (`Service._MEF_SERVICE_MIRROR_FIELDS`, même construction que
  `Service.generate_from_mef_service`, §4bis) avec `group_id` au lieu de `mef_division_id`.
- **Réexécution** : une passe de nettoyage précède la passe d'affectation (retire d'abord tous les
  élèves concernés de toutes les `ClassPart` existantes de leur partition de spécialité, avant de
  les réaffecter à leur nouveau bin) — évite qu'un élève ayant changé de groupe se retrouve
  transitoirement dans deux `ClassPart` de la même `Partition` (interdit par
  `Student._check_student_class_parts`, §6ter). Contrairement à `MEFService`/`MefDivision → Service`
  (§4bis), aucun état `Fait`/`Partiel`/`Reconstruire` n'est construit ici — limite connue de cette
  première itération.

### D. Extension de `wizard_course_generation.py`

`_courses_from_service` (§4bis, génération des `Course` depuis un `Service` non aligné) gagne une
branche pour `service.group_id is not None` (`_courses_from_group_service`) : contrairement au cas
`Service`→`Division` existant, la population est déjà figée par le `Group` (construit par le wizard
ci-dessus) — aucune dérivation de partition/sous-groupe supplémentaire, `school_id` est dérivé de
la `Division` de n'importe laquelle des `ClassPart` du groupe. Seul `RepartitionGroupType.FULL_CLASS`
est accepté sur ce chemin (erreur explicite sinon) : un dédoublement/effectif réduit
supplémentaire *à l'intérieur* d'un groupe déjà cross-division n'est pas géré (le mécanisme
`find_or_create_partition` est scopé à une division, pas à un groupe). Le filtre de dispatch de
`generate_courses_from_services` (qui excluait auparavant tout `Service` à `group_id`, avec le
commentaire "non géré pour l'instant") a été levé en conséquence — `_courses_from_alignment`
(barrettes, mode 1) continue en revanche d'exclure les `Service` liés à un `Group` de son
agrégation, inchangé.

## 22. Impression PDF (`backend/app/core/reports/`, `api/report.py`)

Socle repris d'Odoo — **un rapport est une DONNÉE** (métadonnées + gabarit HTML) servie par un
endpoint générique, pas une route par document. Ajouter un PDF = un module dans `reports/` + un
gabarit + une ligne dans `REGISTRY`. Jamais de route à écrire.

### A. Moteur de rendu : WeasyPrint, pas wkhtmltopdf

| | WeasyPrint (retenu) | Chromium headless (écarté) |
|---|---|---|
| Installation | wheel Python dans le venv | binaire navigateur (~150 Mo) dans l'image de déploiement |
| Rendu | HTML/CSS, **pas de JS** | fidélité pixel avec l'écran |
| Pagination | CSS Paged Media natif | partielle, via l'API `printToPDF` |
| Test | pytest pur, déterministe | nécessite de lancer un navigateur |

Le point décisif est la **pagination**. `@page`, `counter(page)/counter(pages)`,
`display: table-header-group` pour répéter l'en-tête d'un tableau qui déborde : tout est en CSS,
sans sous-processus ni fichiers temporaires. C'est précisément ce que wkhtmltopdf — donc Odoo — fait
mal, au prix d'en-têtes et pieds de page passés en documents HTML séparés (`--header-html`).

Chromium ne redeviendrait pertinent que si l'exigence devenait « le PDF doit être le pixel-perfect
de `TimetableGrid.vue` », ce qui supposerait en plus une route d'impression dans la SPA et une
session authentifiée pilotée en headless.

⚠️ Dépendance système : WeasyPrint a besoin de Pango/cairo (`libpango-1.0-0 libpangoft2-1.0-0
libharfbuzz0b` sur Debian/Ubuntu) — à prévoir dans `deploy/`.
⚠️ Le support CSS Grid de WeasyPrint est récent et incomplet : les gabarits s'en tiennent à
`<table>`, qui pagine par ailleurs bien mieux.

### B. `get_values` lit via `read()`/`browse()`, jamais par traversée

> **Mise à jour (lot 0 du chantier import/export, décembre 2026)** : les droits s'appliquent
> désormais à toute lecture de l'ORM, relations comprises (§ 18.M). Suivre une relation dans un
> gabarit ne contourne plus les règles : la contrainte ci-dessous n'est plus une contrainte de
> sécurité. La séparation `get_values` / gabarit reste utile pour ses autres raisons (tests sans PDF,
> lectures groupées). Texte d'origine conservé ci-dessous pour l'historique de la décision.

Contrainte de **sécurité**, pas de style. Le moteur de droits de Skolastix s'applique à `read()`
(§18.B), pas au graphe d'objets — contrairement à Odoo, dont l'ORM applique les `ir.rules` à toute
lecture, y compris obtenue par traversée. Un `{% for course in division.courses %}` dans un gabarit
sortirait donc **tout**, hors domaine compris.

D'où la séparation stricte : `get_values(db, ids, params)` (pendant de `_get_report_values()` chez
Odoo) collecte les données par lectures dédiées, le gabarit ne fait que mettre en forme. Bénéfice
secondaire : un rapport est testable sans produire un seul octet de PDF.

Conséquence directe et vérifiée par les tests : un élève restreint par domaine n'obtient que ses
cours, et l'en-tête d'établissement reste **vide** s'il n'a pas le droit de lire `schools`. Aucun
contrôle de droits spécifique n'est écrit dans le socle — c'est `read()` qui porte tout.

`ids` vide = **recherche** (filtrage silencieux normal). `ids` fourni = **désignation**, donc
`browse()` (§18.I) : un PDF amputé de deux classes, d'apparence complète, qui s'imprime et se
distribue, est un pire mode de défaillance qu'un refus.

### C. Endpoint générique, et pourquoi pas de `/report/download`

| Route | Rôle |
|---|---|
| `GET /api/report/{name}?ids=…` | le PDF |
| `GET /api/report/{name}?format=html` | même rendu en HTML |
| `GET /api/report/registry` | rapports disponibles |

`format=html` n'est pas un gadget (emprunt direct à `/report/html/` d'Odoo) : c'est ce qui permet
d'itérer sur un gabarit dans le navigateur sans regénérer un PDF, et c'est sur ce rendu que portent
les tests de contenu — bien plus lisibles en cas d'échec qu'une comparaison d'octets.

Odoo a besoin d'une route `/report/download` parce que le navigateur navigue directement vers
l'URL. **Ici c'est structurellement impossible** : `resolve_database` exige l'en-tête
`X-Skolastix-Database` (428 sinon, voir §16), qu'un `window.open()` ou un `<a href>` ne peut pas
porter. Le frontend télécharge donc via `apiFetch()` puis un blob
(`services/api.ts::downloadReport`) — ce qui a l'avantage de garder l'impression sur le chemin
unique qui gère le jeton d'écriture et les redirections d'authentification.

Le nom de fichier voyage dans `Content-Disposition`. Avec le téléchargement par blob, le navigateur
**ignore** nativement cet en-tête (c'est `link.download` qui nomme le fichier) : il ne sert plus
qu'à transporter la chaîne calculée par `filename()` — l'équivalent de `print_report_name` d'Odoo,
qui peut dépendre des enregistrements imprimés. Le garder évite d'avoir deux sources de vérité pour
un même nom, et fait fonctionner correctement tout consommateur qui n'est pas la SPA (`curl`, une
intégration) sans une ligne de code de plus.

⚠️ `Content-Disposition` est ajouté à `expose_headers` du middleware CORS **par précaution, pas par
nécessité** : Vite proxifie `/api` (`vite.config.ts`), donc le navigateur ne voit que du
same-origin et CORS ne s'applique jamais dans la configuration actuelle. La ligne ne devient
load-bearing que si l'IHM est un jour servie depuis une origine distincte de l'API — forme de
déploiement que `allowed_origins` prévoit explicitement. Le symptôme serait alors un nom de fichier
générique, sans aucune erreur visible.

### D. Déclaration côté modèle : type d'action `"report"`

Réutilise `__actions__` plutôt qu'un mécanisme parallèle — le répartiteur, les conditions
d'affichage et le rendu des boutons existaient déjà. Équivalent du `binding_type="report"` d'Odoo :
le bouton apparaît tout seul, aucune vue à modifier.

**Une seule action par rapport, sans `scope`** — c'est le composant appelant qui résout les ids
imprimés, pas la déclaration de l'action :

```python
__actions__ = [
    {
        "id": "print_course_list", "label": "Imprimer les cours (PDF)",
        "type": "report", "report": "course_list",
    },
]
```

Les deux vues génériques (`GenericList.vue`, `GenericForm.vue`) rangent ces actions sous une
section **« Imprimer »** de leur menu « Actions » (§ 15.AH pour la fiche, § 15.AK pour la liste ;
`ReportPrintMenu.vue` ne sert plus qu'au pied de page de la fiche), qui liste les rapports
disponibles pour l'objet ; la section est absente tant qu'aucune action `"report"` n'est déclarée
sur le modèle. Seule la résolution des ids cliqués change selon le composant :

| Composant | Ids imprimés |
|---|---|
| `GenericList.vue` | la sélection courante si elle existe, **toute la liste accessible sinon** |
| `GenericForm.vue` | l'enregistrement affiché, ou tous les enregistrements de l'édition groupée (`isMultiEdit`) |

⚠️ Une action de portée globale (l'ancien `scope="list"`) posée sur un formulaire
mono-enregistrement a été **constaté** imprimer 60 cours au lieu d'un seul dans une première
version — d'où, historiquement, deux actions distinctes. Ce risque n'existe plus : `resolveIds` est
désormais une fonction propre à CHAQUE composant (`GenericForm.vue::resolvePrintIds` /
`GenericList.vue::resolveListPrintIds`), jamais partagée entre les deux, donc structurellement
incapable de mélanger les deux portées — l'action elle-même n'a plus besoin de le distinguer.

Le bouton de liste affiche le nombre de lignes sélectionnées et son infobulle annonce lequel des
deux comportements s'applique — imprimer toute la liste sans sélection est un choix assumé, pas un
effet de bord (l'alternative, désactiver le bouton tant que rien n'est coché, a été envisagée puis
écartée).

### E. Premier rapport : liste des cours (`reports/course_list.py`)

Nom du cours et horaire. Deux points appris en le construisant, tous deux invisibles à la lecture
du code seul :

- **`Course.name` est un libellé dénormalisé**, recomposé à chaque écriture par
  `Course.compute_name()` (« Mathématiques - 6ème A - Dupont »). Aucune matière ni division à aller
  rechercher : la première version le faisait, c'était du code mort.
- **Trier sur le libellé d'horaire donne un ordre alphabétique des jours** (« Jeudi, Lundi,
  Mardi… »), ce qui passe pour un défaut sur une liste imprimée. Défaut vu seulement en regardant
  le PDF produit, pas dans les tests. Le tri porte donc sur `(day_of_week, minutes_from_midnight)`,
  tirés des mêmes enregistrements déjà chargés, cours non placés en fin de liste.

### F. Deuxième rapport : grille d'emploi du temps (`reports/timetable.py`)

Imprime la grille hebdomadaire d'une ressource — professeur, personnel non enseignant, salle,
matériel, classe, groupe ou partie de classe : les **7 relations** que `Course` porte vers une
ressource affectable (`Course._RESOURCE_RELATIONS` + `classroom_requirements`, voir course.py). Un
seul gabarit (`templates/timetable.html`, format paysage) et une seule logique Python
(`get_values_factory(model)`) servent les **7 entrées** du registre — une par modèle, parce que
`ReportDef.model` détermine le `browse()`/`read()` appliqué (§B ci-dessus) : la sécurité impose un
modèle par rapport, mais rien n'empêche de mutualiser tout le reste.

- **Résolution ressource → cours, jamais par traversée ORM** (même contrainte qu'au §B) : les tables
  d'association (`course_teachers`, `course_divisions`...) sont lues en Core pur pour ne récupérer
  que des `id` de corrélation, jamais `resource.courses` — la lecture réelle des cours passe
  ensuite par `Course.read(db, domain={"id": [...]})`, qui applique le domaine d'accès de `Course`.
  `Classroom` est un cas à part : sa table de corrélation est `CourseClassroomRequirement` (une
  vraie entité, pas une association pure), pas `course_classrooms` (supprimée, voir
  course_classroom_requirement.py).
- **Cours retenus : feuilles et placés.** `not is_composed` (colonne déjà stockée sur `Course`,
  jamais recalculée ici) exclut les cours parents — seul un cours sans enfant a un horaire propre à
  imprimer. `timeslot_id is not None` exclut les cours non placés.
- **Grille complète, pas seulement les créneaux occupés** : l'axe des lignes vient de TOUS les
  `Timeslot` existants (groupés par `intraday_sequence_number`), pas seulement ceux de la ressource
  imprimée — cohérent avec la grille écran (`TimetableGrid.vue`), cases vides comprises. Les heures
  affichées par ligne réutilisent telles quelles les propriétés déjà exposées sur `Timeslot`
  (`public_display_start/end_minutes_after_midnight`, pilotées par `PUBLIC_DISPLAY_HOURS_BY_
  SEQUENCE` — une valeur `None` explicite y reste une case blanche, pas un repli). L'ordre des
  colonnes (jours) réutilise `day_of_week_sort_key`/`get_first_day_of_week` (`modules/timetable_base/models/time_utils.py`),
  déjà mutualisé et déjà consommé par `course_list.py`.
- **Couleur, selon ce qui est imprimé** (règle produit, pas une déduction technique) :
  - Professeur / Personnel non enseignant / Salle / Matériel (une ressource qui SERT des classes) →
    couleur de la classe du cours : le `Group` s'il y en a exactement un ; sinon la `Division` s'il
    y en a exactement une ; sinon (plusieurs groupes, plusieurs divisions, ou aucun des deux)
    **aucune couleur** plutôt qu'un choix arbitraire ambigu.
  - Division / Group / ClassPart (une ressource qui EST une audience) → couleur de `Course.subject_id`
    (colonne scalaire directe, aucune traversée nécessaire).
  - Résolution mutualisée : mêmes tables d'association que pour la résolution ressource → cours
    ci-dessus, jamais `course.groups`/`course.divisions` directement.

### G. Ce qui n'est délibérément PAS repris d'Odoo

- **Le cache en pièce jointe** (`attachment`/`attachment_use`) : n'a de sens que pour un document
  légal qui ne doit plus jamais changer (facture). Un emploi du temps est toujours regénéré. À
  reconsidérer si un besoin de « figer l'EDT distribué en septembre » apparaît.
- **Le modèle `report.paperformat`** : Odoo a besoin d'une table parce que ses clients configurent
  les marges depuis l'IHM. Une constante `PAPERFORMATS` suffit tant que ce n'est pas un besoin
  exprimé.
- **Le post-traitement PDF** (fusion pypdf, Factur-X) : sans objet ici.

### H. Rendu PDF et ramasse-miettes — `weasyprint_gc_guard()`

**Symptôme.** Avec Timefold installé, la suite de tests mourait par intermittence (≈ 1 passe
complète sur 3) avec `Fatal Python error: Aborted` (code 134) en plein rendu WeasyPrint
(`test_reports_timetable.py`), précédé d'un message glibc (`double free or corruption (out)`,
`free(): invalid next size (normal)`), et sans `hs_err_pid*.log` : ce n'est pas la JVM qui avorte
mais glibc, sur un tas corrompu.

**Cause.** Deux mécanismes qui, séparément, sont sans danger :
1. WeasyPrint appelle Pango/fontconfig/HarfBuzz par cffi, qui **relâche le GIL** pendant chaque
   appel natif, et confie la libération de ces objets natifs au ramasse-miettes Python
   (`ffi.gc(pango_ft2_font_map_new(), g_object_unref)`, `FcConfigDestroy`, `PangoLayout`…).
2. JPype garde dans la JVM une `PhantomReference` « sentinelle »
   (`org.jpype.ref.JPypeReferenceQueue`) : après **chaque GC Java**, son thread worker Java prend le
   GIL et appelle `PyGC_Collect()` (`JPGarbageCollection::triggered` dans `_jpype`).

Dès qu'une résolution Timefold a démarré la JVM dans le process, une collecte Python peut donc
démarrer sur ce thread Java pendant que le thread principal est dans Pango, GIL relâché : les
destructeurs cffi détruisent des objets Pango/fontconfig en parallèle d'appels Pango/fontconfig, qui
ne sont pas thread-safe. Dans la trace faulthandler, le « thread courant » est alors soit le thread
Java (« Garbage-collecting », `<no Python frame>`), soit le thread du rendu — faulthandler affiche
« Garbage-collecting » pour le thread qui reçoit le signal dès qu'une collecte est en cours dans
l'interpréteur, quel que soit le thread qui la mène.

**Production aussi.** Même configuration dès que `timetable_solver.engine: timefold` a servi une résolution :
`generate_report` est un `def` synchrone, exécuté dans le pool de threads d'uvicorn, pendant que la
JVM tourne. Le même risque existe sans JPype (collecte automatique déclenchée par un autre thread
du pool), jamais observé.

**Correctif** (`core/pdf/weasyprint_engine.py`, réexporté par `reports/base.py`, voir §J). Tout travail WeasyPrint passe par `weasyprint_gc_guard()` :
verrou global (les rendus sont aussi sérialisés entre eux, Pango/fontconfig ne supportant pas deux
rendus simultanés), `gc.disable()` le temps du rendu (ce qui neutralise aussi `PyGC_Collect()`,
sans effet quand le GC est désactivé), et attente d'une éventuelle collecte déjà en cours à l'entrée
(suivie par `gc.callbacks`). Les objets WeasyPrint (Document, pages) doivent être créés ET libérés
dans la garde — `render_pdf()` et `_page_count()` (tests) le font. Coût : aucune collecte cyclique
pendant toute la durée d'un rendu, et les rendus attendent les uns après les autres. Un rendu de
grilles prend plusieurs secondes, voire plusieurs dizaines (voir §I) : pendant ce temps, toute autre
impression servie par le même processus attend.

**Reproduction** (sans la suite) : démarrer une JVM (`jpype.startJVM()`), appeler
`java.lang.System.gc()` en boucle dans un thread Python, et `weasyprint.HTML(string=...).render()`
en boucle dans le thread principal sur un HTML riche en texte et en tableaux : plantage en 5 à 15 s
sur la machine de dev (aarch64), 8 essais sur 8 (7 aborts glibc, 1 segfault) ; aucun en 40 s avec
chaque rendu sous la garde, 5 essais sur 5. Sans collecteur concurrent : aucun, 3 essais sur 3. Pistes écartées : `-Xrs` (signaux de la JVM — sans rapport, c'est glibc qui appelle `abort()`)
et la finalisation des proxys JPype (les objets libérés au moment du crash sont ceux de WeasyPrint).

### I. Performances du rendu des grilles

**Mesure** (base de démo `timetable.db`, 2026-12-18) : le rendu coûte environ **0,17 s par page de
grille**, presque entièrement dans WeasyPrint. La lecture des données et le gabarit Jinja pèsent
moins de 2 % du total.

| Rapport | Pages | Données + HTML | Mise en page | Écriture PDF | Taille |
|---|---|---|---|---|---|
| `timetable_teacher` | 40 | 0,1 s | 3,6 s | 3,3 s | 5,9 Mo |
| `timetable_division` | 8 | 0,04 s | 1,2 s | 0,7 s | 1,2 Mo |
| `course_list` | 3 | 0,02 s | 0,1 s | 0,02 s | 11 Ko |

La base de démo est presque vide (72 cours pour 40 enseignants). Dans un vrai établissement, une
grille porte une vingtaine de cours, et chaque page coûte davantage : imprimer les grilles de tous
les enseignants d'un lycée prend **plusieurs dizaines de secondes**.

**Les pointillés coûtaient la moitié du temps.** WeasyPrint dessine une bordure `dotted` point par
point, chaque point étant un cercle de 4 courbes de Bézier. Le séparateur de créneau
(`.timetable-hour-divider`) en produisait environ 130 000 sur 40 pages. Variantes mesurées sur ce
même rapport :

| Séparateur | Total | PDF |
|---|---|---|
| `1pt dotted` (avant) | 6,9 s | 5,9 Mo |
| **`1pt dashed` (retenu)** | **4,9 s** | **337 Ko** |
| `0.5pt solid` clair | 4,4 s | 151 Ko |
| `repeating-linear-gradient` | 17 s | 2,2 Mo |
| motif SVG répété en fond | 7,7 s | 1,4 Mo |

Règle : **pas de bordure `dotted` dans un gabarit répété sur de nombreuses pages**. Les tests
(`test_divider_is_dashed_and_behind_course_boxes`) le vérifient pour le séparateur de créneau.

**La structure en flexbox coûtait l'autre moitié.** Le temps restant venait de la mise en page,
écrite en Python pur. La grille était construite en flexbox, avec une centaine d'éléments en
position absolue par page : WeasyPrint recalcule plusieurs fois le contenu de chaque enfant flex,
soit environ 1 000 calculs d'éléments positionnés par page (comptés au profileur). La structure
extérieure est désormais un **tableau à largeurs fixes** (`table-layout: fixed`, une ligne
d'en-têtes, une ligne de colonnes), qui calcule chaque case une seule fois. Le positionnement en
pourcentage à l'intérieur de chaque colonne ne change pas : il vit dans une zone interne
`.timetable-col-area` en `position: relative`, parce que `position: relative` sur une case de
tableau n'est pas défini en CSS 2.1. Le gabarit ne gagne que ces deux balises ; ses blocs Jinja,
donc les surcharges des modules, sont intacts.

| Structure (40 grilles enseignants, en tirets) | Grilles de la démo (1 à 2 cours) | Grilles remplies (24 cours, simulées) |
|---|---|---|
| flexbox (avant) | 4,3 s | 10,6 s |
| **tableau fixe (retenu)** | **2,7 s** | **4,3 s** |
| éléments flottants | 2,9 s | 5,0 s |

Soit environ **0,11 s par page remplie**, contre 0,27 s. Rendu comparé à l'image : seule la largeur
des colonnes bouge d'environ un pixel. Depuis le départ (pointillés et flexbox), les 40 grilles de la
démo passent de 6,9 s à 2,7 s, et leur PDF de 5,9 Mo à 340 Ko.

Règle, qui précise le ⚠️ du §A : **pas de flexbox pour la structure d'un gabarit répété sur de
nombreuses pages**, surtout autour d'éléments positionnés ; un tableau à largeurs fixes fait la même
chose en une passe.

**Conséquence sur l'architecture.** Même divisé par deux ou trois, un rendu de grilles reste long
pour un gros établissement (de l'ordre de 15 à 20 s pour 150 enseignants, par extrapolation). Le verrou
global du §H devient un vrai goulot d'étranglement : une seule impression à la fois par processus.
Pour imprimer plusieurs documents en parallèle, il faudra faire les rendus dans des processus
séparés (chacun avec son propre Pango et son propre ramasse-miettes), avec ou sans Timefold. Côté
interface, une attente de cette durée appelle au moins un indicateur, voire un traitement en tâche
de fond comme pour la résolution.

### J. Moteur PDF interchangeable et pool d'impression (`core/pdf/`)

**Besoin.** Un rendu de grilles prend plusieurs secondes, voire plusieurs dizaines (§I), et le
verrou du §H n'en laisse passer qu'un à la fois par processus : une impression attend toutes celles
lancées avant elle, quel que soit l'établissement. Un pool de processus d'impression permet de
traiter plusieurs impressions en même temps. Il ne rend **pas** une impression isolée plus rapide :
les pages d'un même document restent dans un seul processus.

**Découpage.** Seule la conversion HTML → PDF change de place. La lecture des données (droits via
`read()`/`browse()`, §B), les traductions et le gabarit Jinja (`render_html`) restent dans le
processus du serveur, qui a la session de base et l'utilisateur. Le moteur reçoit une chaîne HTML et
rend des octets PDF : il ne touche jamais à la base ni aux droits.

**Interface de moteur.** `PdfEngine.convert(html, base_url) -> bytes`, une implémentation par moteur,
choisie par `printing.engine` dans instance.yaml — même principe que `SOLVER_ENGINE` pour les
moteurs de résolution. Les moteurs vivent dans `backend/app/core/pdf/` et non dans `reports/` :
importer `backend.app.core.reports` charge Jinja, SQLAlchemy, la configuration et le registre des modules,
alors qu'un processus d'impression ne doit importer **que** son moteur (pas de base, pas de JVM, donc
plus aucun risque du §H dans ce processus). `weasyprint_gc_guard()` y a déménagé pour la même raison
(`reports/base.py` le réexporte).

**Pool (`core/pdf/pool.py`).** Le pool ne garde **aucun état entre deux requêtes** : la requête arrive, le
PDF est rendu, la réponse part. Il fonctionne donc tel quel avec plusieurs processus uvicorn, chacun
ayant son propre pool — contrairement à `SolverState` (§16.C), qui impose aujourd'hui `--workers 1`.
Le jour où il y aurait plusieurs processus, régler (processus uvicorn × processus d'impression)
selon les cœurs.

| | WeasyPrint (bibliothèque) | Paper Muncher (ligne de commande, plus tard) |
|---|---|---|
| Forme du pool | processus Python gardés ouverts (`ProcessPoolExecutor`), en **`spawn` partout**, jamais `fork` (threads uvicorn, JVM) | un processus par document, simultanéité bornée |
| Démarrage | 0,3 s (import et préchauffage), mesuré | à mesurer |
| Mémoire | ~95 Mo après préchauffage, 150 à 170 Mo après un rendu de 40 grilles, mesuré | à mesurer |
| Plantage | le pool passe en état « cassé » : le recréer, relancer une fois les rendus en cours, chacun seul dans un processus réservé | seul ce document échoue |
| Délai dépassé | arrêter les processus et recréer le pool | arrêter le processus |
| Fuites de Pango | recyclage (`max_tasks_per_child`) | sans objet |

Mesure d'échelle (8 impressions de 5 grilles, 4 cœurs) : 7,2 s avec 1 processus, 3,8 s avec 2,
2,1 s avec 4. Sur le pool réel, 4 impressions simultanées des 40 grilles enseignants de la démo :

| | Durée totale | Attente de la dernière impression servie |
|---|---|---|
| `workers: 0` (dans le serveur, une à la fois) | 8,9 s | 8,9 s |
| `workers: 1` | 8,1 s | 8,1 s |
| `workers: auto` (3 sur 4 cœurs) | 4,6 s | 4,6 s |
| `workers: 4` | 3,3 s | 3,3 s |

**Relance après un plantage : chaque conversion seule dans son processus.** Quand un processus
meurt, `ProcessPoolExecutor` fait échouer (`BrokenProcessPool`) **toutes** les conversions en cours,
sans dire laquelle l'a tué. Une première version les relançait ensemble dans le pool recréé : le
document fautif, qui plante à chaque fois, y replantait et cassait ce nouveau pool, emportant le
second et dernier essai des conversions innocentes — `PrintEngineError` pour des impressions qui n'y
étaient pour rien, selon le seul ordre dans lequel les processus neufs prenaient les tâches. Le
défaut s'est révélé par l'échec intermittent de
`test_a_crash_does_not_lose_the_other_conversions_in_progress` (une fois sur deux lancé seul, une
fois sur trois ou quatre avec tout le fichier). Désormais, le second essai tourne dans un pool
d'**un seul processus créé pour lui**, arrêté ensuite : un second échec ne peut plus venir que de la
conversion elle-même, ce que promet `PrintEngineError`. Coût, limité aux plantages et délais
dépassés : un démarrage de processus (0,3 s, préchauffage compris) par conversion relancée ; ces
processus s'ajoutent un instant à ceux du pool, leur nombre restant borné par le sémaphore
(`printing.workers` conversions au plus). Ce processus réservé n'a pas de `max_tasks_per_child` :
Python 3.12 le remplacerait après son unique tâche, dans le thread interne de l'exécuteur, en
concurrence avec son arrêt (`TypeError` dans ce thread).

**`spawn` partout, pas `forkserver` sous Linux.** `forkserver` ferait gagner l'import de WeasyPrint
(0,3 s) à chaque création de processus, mais ses enfants ré-importent quand même le script principal
du parent, comme avec `spawn` : aucun avantage d'isolation, et un comportement différent de Windows,
où seul `spawn` existe. Un seul mode, donc le même comportement testé partout.

⚠️ **Contrainte qui en découle** : chaque processus d'impression ré-importe le script principal du
parent (`__main__`). Tout point d'entrée qui démarre le serveur doit donc protéger son lancement par
`if __name__ == "__main__":` — sinon chaque processus d'impression tenterait de démarrer un serveur
(Python lève alors « An attempt has been made to start a new process before the current process has
finished its bootstrapping phase »). Vérifié pour les trois points d'entrée actuels : le script
`uvicorn` (développement, `start_services.sh`, et production, `deploy/systemd`) et
`skolastix_desktop/__main__.py`.

**Réglages** (`printing:` dans instance.yaml, `core/config.py::PrintingConfig`) : `workers` (0 = dans
le serveur ; `auto` = cœurs moins un, entre 1 et 4), `timeout_seconds` (300, conversion seule, attente
non comprise), `max_queue` (20 impressions en attente au-delà de celles en cours), `max_tasks_per_worker`
(50 conversions avant remplacement d'un processus).

**Comportements prévus.** Pool créé à la première impression (pas 100 à 200 Mo par processus sur une
instance où personne n'imprime), arrêté à l'extinction du serveur ; file pleine → 503 « impressions
en cours, réessayez dans un instant » plutôt qu'une attente sans limite ; endpoint `async`, le HTML
préparé dans un thread (`run_in_threadpool`, la session est synchrone), la conversion attendue par
`await` — plus aucun thread uvicorn bloqué pendant un rendu.

**Codes d'erreur, choisis selon ce que l'utilisateur peut y faire** (`core/error_handlers.py`) :

| Situation | Statut | Réessayer aide ? | Affichage (`ReportPrintMenu.vue`) |
|---|---|---|---|
| File pleine (`PrintQueueFullError`) | 503 | oui, dans un instant | information bleue, qui disparaît seule (`PrintBusyError`, `services/api.ts`) |
| Délai dépassé (`PrintTimeoutError`) | 504 | non, le même document échouera de même | erreur rouge |
| Deux échecs du moteur (`PrintEngineError`) | 500 | non | erreur rouge |

Le délai dépassé renvoyait 503 dans une première version : un « réessayez » qui échouerait
forcément. Seul l'état passager du serveur mérite 503.

Version de bureau : un seul processus
d'impression plutôt que le rendu dans le serveur, pour qu'un plantage de Pango ne fasse pas tomber
toute l'application ; `WEASYPRINT_DLL_DIRECTORIES` est posé dans `os.environ` avant le démarrage du
serveur, donc hérité par les processus enfants.

**Interface utilisateur.** L'endpoint répond toujours directement avec le PDF : le bouton
« Imprimer » affichait déjà un sablier et le message d'erreur du serveur, seule la présentation du
503 change (tableau ci-dessus). Des impressions en
tâche de fond (position dans la file, téléchargement à la fin) demanderaient de garder leur état en
base, pour ne pas recréer la limite de `SolverState` : écarté tant que le besoin n'est pas avéré.

**Avancement.**
- Lot 1 (fait) : `PdfEngine`, moteur WeasyPrint, `printing.engine`, `render_pdf` branché sur le
  moteur. Rendu toujours dans le processus du serveur : aucun changement de comportement.
- Lot 2 (fait) : le pool, ses réglages, l'endpoint `async`, les erreurs 503/504/500
  (`core/error_handlers.py`), l'arrêt du pool à l'extinction du serveur, et ses tests
  (`test_pdf_pool.py` : vrais processus, parallélisme, file pleine, délai, plantage relancé une fois,
  plantage répété, conversion voisine préservée — fiabilisé ensuite, voir « Relance après un plantage » —, recyclage ; aucun module de l'application ni JPype
  chargé dans un processus d'impression ; bout en bout dans `test_api.py`).
- Lot 3 (fait) : 503 présenté comme une information, délai dépassé passé de 503 à 504. Vérifié
  dans le navigateur sur une instance de test (`workers: 1`, `max_queue: 0`) : deux impressions
  simultanées des 40 grilles, la première aboutit, la seconde affiche « Trop d'impressions en
  cours : réessayez dans un instant » en information.
- Lot 4 (fait) : valeurs par défaut. **Serveur** : `workers: auto` (cœurs moins un, entre 1 et 4 —
  un cœur reste au serveur). **Version de bureau** : 1 processus, écrit dans le gabarit
  `instance.template.yaml` des nouvelles installations, et imposé par l'environnement
  (`PRINTING__WORKERS=1`, `instance_config.environment`) aux installations antérieures qui n'ont pas
  de section `printing:` — jamais contre un réglage explicite, une variable d'environnement
  l'emportant sur instance.yaml. **Suite de tests** : `workers: 0` (`backend/conftest.py`), pour ne
  pas créer de pool à chaque test qui imprime ; le pool a ses propres tests. Exploitation :
  `user_doc/superadmin_doc.md` §3 et §10, mémoire à prévoir dans `deploy/systemd`.
  Vérifié en mode `--reload` (celui de `start_services.sh`, où le serveur tourne lui-même dans un
  processus enfant) sur une instance de test sans section `printing:` : « Pool d'impression
  démarré : 3 processus », trois impressions simultanées des 40 grilles abouties.
  ⚠️ **Non vérifié sous Windows** (aucune machine disponible) : console, DLL Pango dans le
  processus enfant et arrêt à « Quitter » sont ajoutés à la liste de `desktop/README.md`. Au
  ré-import du script principal par `spawn` (voir plus haut), le processus enfant charge
  `skolastix_desktop.__main__` sous le nom `__mp_main__` : ses imports de premier niveau sont
  légers, et son lancement est protégé.

## 23. Idées pour Plus Tard

Pistes identifiées mais délibérément écartées du périmètre actuel — à reconsidérer si le contexte
qui les rend inutiles aujourd'hui change.

### A. Alembic (migrations de schéma)

Envisagé lors du chantier multi-base/multi-SGBD (voir `specs/`, plan "Klepsydrix — Multi-SGBD,
Multi-Base, Utilisateurs/IDP, Droits, Console Admin") puis explicitement écarté : le modèle de
données bouge encore très souvent en phase de conception active, et `init_db.py`
(`Base.metadata.drop_all()` + `create_all()`) reste le flux le plus rapide tant qu'aucune base de
production ne contient de données réelles à préserver entre deux changements de modèle.

**À reconsidérer** : dès qu'une vraie base de production (créée via la console d'administration
d'instance) contient des données qui doivent survivre à un changement de schéma. Alembic est
l'outil standard pour SQLAlchemy : une suite ordonnée de scripts versionnés
(`upgrade()`/`downgrade()`), une table `alembic_version` par base retenant la dernière migration
appliquée — permet de faire évoluer un schéma sans repartir de zéro. La première migration servirait
de "photo" du schéma à l'instant où elle est introduite.

### B. Intégration continue (CI)

Aucune CI n'existe dans ce repo (`.github/workflows` absent) — écarté pour le chantier
multi-base/multi-SGBD ci-dessus : les tests PostgreSQL (marqueur `pytest -m postgres`, contre le
PostgreSQL local déjà installé sur la machine de dev) et les tests frontend Vitest/Playwright
tournent en local, lancés manuellement.

**À reconsidérer** : dès que plusieurs personnes contribuent au code en parallèle, ou que le rythme
de déploiement rend une vérification manuelle systématique trop coûteuse. Mettrait en place au
minimum : un service PostgreSQL du pipeline (pas de conteneur Docker géré à la main, cohérent avec
l'environnement de dev actuel), l'exécution de `pytest backend/tests/` (SQLite et PostgreSQL) et des
suites frontend à chaque push/PR.

### C. HTTPS en production

Aucune configuration TLS dans le code ni dans `instance.yaml`/`instance.example.yaml` à ce jour —
`start_services.sh` lance uvicorn en HTTP simple (`--host 127.0.0.1 --port 8000` par défaut, sur le
réseau seulement avec `--network`, voir §27.B), cohérent avec un usage de développement local.

**Décision de principe (à affiner le jour du déploiement)** : le HTTPS sera terminé par un
**reverse proxy externe**, jamais par l'application elle-même — pratique standard pour une appli
ASGI Python (uvicorn/Gunicorn). Le proxy détient le certificat et la clé, écoute sur le port 443, et
relaie en HTTP simple vers uvicorn en local (`127.0.0.1:8000`, jamais exposé directement sur le
réseau en prod — `0.0.0.0` n'a de sens qu'en développement, et seulement sur demande). Conséquence directe
pour `instance.yaml` : **pas** de `cert_path`/`key_path` à ajouter à `server:` — cette responsabilité
reste entièrement hors de la configuration applicative, gérée au niveau du proxy/infra, découplée du
déploiement du code Python (un certificat renouvelé ne nécessite alors aucun redémarrage de
l'application). `server.allowed_origins` (voir §16, CORS) est déjà pensé pour ce scénario : une vraie
origine de production (`https://klepsydrix.mon-etablissement.fr`, sans port explicite car 443 est le
port HTTPS implicite), à la place des valeurs de dev `localhost:3000`/`127.0.0.1:3000`.

**Options de reverse proxy, aucune tranchée pour l'instant** :
- **Caddy** : HTTPS automatique (obtention ET renouvellement du certificat Let's Encrypt sans
  intervention manuelle, dès qu'un nom de domaine est déclaré), configuration très concise
  (Caddyfile). Bon candidat par défaut vu l'absence de Docker/CI dans ce projet et un déploiement
  probablement simple (une VM par établissement) — moins de pièces mobiles à opérer à la main que
  l'alternative ci-dessous.
- **nginx** (+ `certbot` pour Let's Encrypt) : plus répandu, plus de documentation/contrôle fin, mais
  le TLS y est un ajout manuel (obtention initiale + configuration d'un renouvellement périodique via
  cron/systemd timer), pas automatique par défaut comme avec Caddy.

**À reconsidérer** : au moment du premier déploiement réel hors machine de développement.

**Tranché : le reverse proxy ne connaît rien de l'application.** Le backend sert lui-même l'IHM
compilée (`server.frontend_dist`, par défaut `frontend/dist`, `core/spa.py`) : repli des routes de
l'IHM sur `index.html`, cache (`/assets/*` immuables, `index.html` revalidé), types MIME, CSP de
l'IHM. Le reverse proxy ne fait que le HTTPS, la compression et le relais de tout le trafic
(`deploy/reverse-proxy/Caddyfile.example`). C'est le même code que la distribution Windows
autonome (plan_migration_multi_solver.md §3.3), donc un seul chemin de service de l'IHM à tester
par release, au lieu de règles recopiées dans un Caddyfile et dans `spa.py`. Il reste
deux chemins en tout : Vite en développement (rechargement à chaud), le backend pour tout ce qui
est compilé. Variante documentée en commentaire dans le Caddyfile, pour un besoin de performance
mesuré : Caddy sert lui-même `/assets/*`, la seule règle sans logique applicative.

**Test de bout en bout sur le bundle servi** (audit d'architecture du 2026-12-29, SEP-2). Les deux
chemins n'ont pas la même politique de sécurité du contenu : Vite n'en pose aucune, `spa.py` pose
`script-src 'self' 'wasm-unsafe-eval'`. Les tests Playwright de `frontend/e2e/` tournent sur Vite ;
c'est ainsi qu'aucun n'a vu les expressions `new Function` des écrans échouer en production (§ 5.F,
« Conditions d'interface déclaratives »). `backend/tests/test_spa_bundle_e2e.py` couvre le chemin
compilé : instance temporaire (SQLite, base préparée par `spa_bundle_bootstrap.py`), bundle servi
par uvicorn et `spa.py`, Chromium du système piloté par `playwright-core` (`spa_bundle_harness.mjs`).
Il vérifie l'en-tête (la politique exacte de `spa.py`, sans `'unsafe-eval'`), qu'elle est appliquée
(un script inline injecté est refusé), qu'aucune violation n'a lieu pendant le parcours, et qu'une
condition d'écran (« Motif de sortie » d'un élève, en lecture seule tant qu'aucune date de sortie
n'est saisie) s'applique et suit la saisie. Contre-épreuve faite : avec le bundle d'avant le
correctif, le test échoue sur quatre violations `script-src eval`. Il est ignoré sans
`SKOLASTIX_E2E_BUNDLE=1` (un bundle plus ancien que le code donnerait un faux échec) :

    cd frontend && npm run build    # ou : npx vite build --outDir <dossier>, puis SKOLASTIX_E2E_DIST=<dossier>
    SKOLASTIX_E2E_BUNDLE=1 backend/.venv/bin/python -m pytest backend/tests/test_spa_bundle_e2e.py

Prérequis : Chromium du système (`/usr/bin/chromium-browser`, ou `SKOLASTIX_E2E_CHROMIUM`), `node`,
`frontend/node_modules`. La CI le lance à chaque poussée, après `vite build`, avec le Chromium de
Playwright (travail `bundle-e2e`, § 27.K).

---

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

- **Compteurs de limitation de débit en mémoire du process** : un redémarrage les remet à zéro, et
  plusieurs process auraient chacun les leurs. Même limite que `SolverState` (§16.C), acceptable
  pour la même raison — un process par déploiement — et un attaquant ne peut pas provoquer ce
  redémarrage.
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

---

## 25. Champs d'Audit (`create_user_id`, `write_user_id`, `create_date`, `write_date`)

Quatre colonnes portées par **tous** les modèles persistants, sur le modèle d'Odoo (`create_uid`,
`write_uid`, `create_date`, `write_date`) : qui a créé un enregistrement, quand, qui l'a modifié en
dernier, et quand.

### A. Déclaration unique sur `Base`

Elles sont déclarées une seule fois, en `declared_attr` sur `Base` (`models/base.py`), jamais
recopiées dans les ~56 modèles : SQLAlchemy applique à chaque classe mappée les attributs déclarés
sur sa base déclarative, en reconstruisant une colonne distincte par table — indispensable pour une
`ForeignKey`, qui ne peut pas être partagée. Un modèle ajouté demain les aura sans que personne y
pense.

`create_user_id`/`write_user_id` référencent `users.id` en `ondelete="SET NULL"` : la suppression
d'un compte ne doit ni être bloquée par les traces qu'il a laissées (`RESTRICT` rendrait tout
utilisateur ayant créé une ligne indélébile), ni emporter ce qu'il a créé (`CASCADE`).

⚠️ **Conséquence sur les relations existantes** : toute table porte désormais deux clés étrangères
supplémentaires vers `users`. SQLAlchemy ne peut plus déduire seul la jointure de
`Teacher.user`/`User.teacher`, `UserIdentityProvider.user`, etc. — elles déclarent maintenant un
`foreign_keys` explicite. Sans lui, la configuration des mappers échoue au démarrage
(`AmbiguousForeignKeysError`), et c'est tant mieux : l'ambiguïté est signalée, jamais tranchée au
hasard.

### B. Renseignées par le serveur, à chaque écriture

`stamp_audit_fields` (`models/base.py`) écoute **`before_flush`**, un événement de SESSION — pas
`before_insert`/`before_update`, qui sont des événements de MAPPER déclenchés une fois le plan de
flush déjà calculé, où modifier une colonne n'est pas garanti d'être repris dans l'ordre SQL émis.
`before_flush` s'exécute avant ce calcul, et c'est aussi le seul point qui donne accès à la
`Session`, donc à `skolastix_user_id` (l'utilisateur courant, posé par `database.py::
current_db_user` — le même drapeau ambiant que lit le moteur de droits, voir §18).

Un événement plutôt que `CRUDMixin.create()`/`update()` : ces méthodes ne sont pas le seul chemin
d'écriture (une modification par `setattr` sur un objet déjà chargé passe directement par le flush).
L'événement les couvre toutes, sans dépendre de la discipline de chaque appelant.

- À la création, les deux horodatages valent le même instant — ce qui permet de reconnaître un
  enregistrement jamais modifié depuis.
- À la mise à jour, seuls `write_*` avancent, et uniquement si l'objet a un changement net de
  colonne (`is_modified(include_collections=False)`, même condition que le garde-fou
  `receive_before_update`) : sans quoi un simple parcours de relation ferait avancer `write_date`.
- **Écriture en mode système** (seed, import, tâche de fond, solveur — aucun utilisateur courant) :
  les dates sont posées, les colonnes utilisateur restent nulles. C'est une information, pas un
  trou : « écrit par le système » se distingue de « écrit par quelqu'un ».

Elles ne sont jamais acceptées en entrée : `generic.py::make_pydantic_model` les exclut des schémas
de création et de mise à jour (exactement comme `id`), et le stamp les réécrit de toute façon après
l'appelant. Une valeur fournie par un client est donc sans effet, ce qui est vérifié
(`tests/test_audit_fields.py`).

### C. Affichage : masqués d'office, affichables sur demande

`id` et ces quatre champs forment les **champs techniques** (`App.vue::TECHNICAL_FIELD_KEYS`,
aligné sur `AUDIT_COLUMNS`). Ils existent sur toutes les ressources mais n'ont d'intérêt que
ponctuellement (audit, support, débogage) : les afficher d'office ajouterait cinq colonnes de bruit
à chaque liste et cinq champs à chaque formulaire. Ils sont donc écartés de la génération
automatique — et réintroduits dès qu'une vue les nomme **explicitement** dans `listConfig.columns`
ou `formConfig.fields` (`ui.json`) :

```json
"listConfig": { "columns": {
  "code": { "visibleByDefault": true },
  "create_user_id": { "visibleByDefault": true, "overrideLabel": "Créé par" },
  "write_date": { "visibleByDefault": true }
}}
```

**Champs du modèle comme les autres, seulement masqués d'office.** Les quatre champs d'audit sont
toujours dans les champs d'un écran (`App.vue::getFormFieldsConfig`, `AUDIT_FIELD_KEYS`), avec
les capacités que le modèle publie (§ X) : triables, filtrables, regroupables — comme Odoo propose
`create_date`, `create_uid`, `write_date` et `write_uid` au filtre et au regroupement
personnalisés. Ils portent `technical: true`, qui les retire de la seule fiche générée sans mise en
page (`GenericForm.vue`) ; les colonnes, elles, ne les montrent que nommés par la vue
(`buildColumnsConfig`). `id` et `external_id` n'entrent dans les champs que nommés. Une date-heure
(`dateTime`) se regroupe par jour, semaine, mois…, et se filtre comme une date : opérateurs de
comparaison et saisie d'un jour (`utils/domain.ts::asFilterField`), comparée sur son jour en heure
locale (`DomainContext.isDateTime`). La liste des utilisateurs (« Créé par ») n'est chargée qu'au
moment où l'on regroupe par l'auteur (`onListStateChange`) ou ouvre le filtre personnalisé
(`ensureResourceOptions`).

Auparavant, `id` était écarté **sans recours** : l'écrire dans la configuration d'une vue ne
produisait rien, en silence. C'est désormais un vrai point d'extension, pour `id` comme pour les
champs d'audit.

Trois détails d'implémentation, tous imposés par le fait que ces champs n'existent que dans le
schéma de LECTURE (`_ReadPayload`) :

1. `getFormFieldsConfig` va les y chercher, alors que la boucle principale lit `_CreatePayload`.
2. `loadFkOptionsForModel` ajoute leur ressource cible (`users`) aux options à charger — sans quoi
   le widget de relation afficherait « Aucun » alors que la valeur existe.
3. Les métadonnées de champ sont collectées sur **tous** les panneaux de l'onglet : elles sont
   portées par la ressource, pas par le panneau — une colonne réclamée par la liste doit être
   résolue même quand c'est le formulaire voisin qui consomme cette configuration.

Ils sont toujours en **lecture seule**. Côté liste, `isColumnReadOnly` retombait déjà sur le
`readOnly` déclaré par le backend ; côté formulaire, ce repli n'existait pas — `GenericForm.vue` ne
regardait que le `readOnly` posé par la vue. Corrigé au passage : les deux vues se comportent
désormais pareil, ce qui vaut aussi pour les autres champs déclarés `info={"readOnly": True}`.

### D. Déploiement — quatre colonnes par table sur une base existante

Même mécanique qu'au §24.C pour `users.session_epoch`, à plus grande échelle : une base créée après
ce lot les porte d'office (`create_all` construit les tables depuis les modèles), une base
**existante** non — `create_all` fonctionne en `checkfirst`, crée les tables manquantes et ignore en
silence celles qui existent déjà, sans jamais comparer les colonnes. Sur la base de développement,
cela représentait 400 `ALTER TABLE` (4 colonnes × 100 tables), joués par un script de balayage
plutôt qu'à la main :

```sql
ALTER TABLE "<table>" ADD COLUMN create_user_id INTEGER;
ALTER TABLE "<table>" ADD COLUMN write_user_id  INTEGER;
ALTER TABLE "<table>" ADD COLUMN create_date    DATETIME;   -- TIMESTAMP en PostgreSQL
ALTER TABLE "<table>" ADD COLUMN write_date     DATETIME;
```

C'est le volume de cette opération, plus que sa difficulté, qui plaide pour l'adoption d'Alembic
avant le premier déploiement réel (voir §23) : tant que toutes les bases sont régénérables, s'en
passer reste tenable ; dès qu'une base contient l'emploi du temps réel d'un établissement, jouer 400
`ALTER` à la main sur N établissements est le genre d'opération dont une erreur ne se voit qu'après.

---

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
├── engine_protocol.py              # contrat SolverEngine, TerminationPolicy, resolve_engine, lazy_engine
├── solver_orchestration.py         # SolverState (état par base), file, mode exclusif, _run_job
├── course_placement_solver.py      # point d'entrée « Placement automatique » (+ score, heatmap)
├── classroom_assignment_solver.py  # point d'entrée « Attribuer les salles »
├── optimize_pipeline_solver.py     # point d'entrée « Optimiser » (pipeline à 2 phases)
├── course_placement_common.py      # collecte en DTOs neutres + écriture en base, partagées
├── classroom_assignment_common.py  # idem pour l'attribution des salles
├── solverforge_engine/             # adaptateurs Python + workspace Rust
│   └── rust/  klepsydrix_solver_core (modèle + contraintes), klepsydrix_solver_py (PyO3),
│              klepsydrix_solver_wasm (wasm-bindgen), build_solverforge.sh
├── timefold_engine/                # adaptateurs Timefold, constraints.py, room_constraints.py,
│                                   # java_heatmap_hook/
└── compare_solver_engines.py       # outil de comparaison des deux moteurs (§26.F)
```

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

Chaque point d'entrée tient un registre `{"timefold": …, "solverforge": …}` de références
**paresseuses** (`lazy_engine("module:ATTR")`) : un moteur n'est importé que s'il est choisi.
C'est ce qui permet au backend de démarrer sans le paquet `timefold` ni JVM (distribution
Windows, installation sans `--with-timefold`). Un moteur absent donne une erreur explicite au
moment du choix, jamais au démarrage.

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
  Timefold, qui ne peut pas tourner dans un navigateur.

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
  `showSiteOnCards` (`stores/grid.ts`, mémorisés dans le navigateur, proposés dans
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

Mesures de l'outil `python -m backend.app.modules.timetable_solver.models.compare_solver_engines` (plan §3.1), même jeu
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
   [FRONT-6](audit_architecture.md#front-6) point 5, `wasmModule.ts`) : au premier besoin, le fil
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

**Mise en veille** (2026-12-23, [plan_pwa_mobile.md](archive/plan_pwa_mobile.md), « Hors lots ») : une veille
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
    en un seul appel ;
  - en mode client, la même fonction Rust tourne dans un Worker dédié
    (`workers/heatmap.worker.js` et `useLocalHeatmap.ts`, module frontend `timetable_solver`), en scoring
    **incrémental** (`ScoreDirector`, environ 2,7 s ramenées à 1 s) et avec un cache local ; ce
    Worker, gardé pour toute la page, reçoit le moteur déjà compilé par la page (`wasmModule.ts`,
    §26.H), le même que les Workers de calcul ;
  - le hook Java (`timefold_engine/java_heatmap_hook/`) ne sert plus qu'au moteur Timefold.
- **Score détaillé** (badge de la grille et alertes après une modification à la main) :
  - en mode serveur, `GET /api/timetable/score` passe par `resolve_engine` comme le reste.
    SolverForge le calcule avec `score_course_placement` ; le détail par contrainte est trié de la
    plus grave à la moins grave, sans les contraintes non déclenchées ;
  - en mode client (2026-12-29, audit d'architecture
    [BACK-1](audit_architecture.md#back-1)), le score passe **aussi par le Worker de la heatmap** :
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

Fonctionnel : spec.md, « Suivre un calcul, puis son bilan » ; maquettes dans `specs/overlay_calcul/`.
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

## 27. Déploiement et Exploitation

### A. Installation et mise à jour : `install.sh`

Procédure unique, idempotente, qui sert aussi aux mises à jour (`git pull && ./install.sh
--skip-system`) : paquets système, Rust (rustup), venv et dépendances Python, `npm ci` (versions
exactes de `package-lock.json`, jamais réécrit), moteur SolverForge (natif et WASM), IHM compilée,
`instance.yaml` initial. Options : `--skip-system`, `--with-timefold`, `--skip-build`, `--dev`
(outils de test).

**Dépendances Python verrouillées** (audit d'architecture du 2026-12-29, SEC-5 point 7). Chaque
ensemble de dépendances a deux fichiers : un `.in`, écrit à la main (dépendances **directes**,
bornes larges, commentaires), et un `.txt` **produit** par `uv pip compile --generate-hashes`
(versions exactes de toutes les dépendances, directes et indirectes, avec l'empreinte SHA-256 de
chaque fichier publié). Seul le `.txt` est installé, toujours avec `--require-hashes` : deux
installations du même commit ont les mêmes versions, et un fichier altéré est refusé.

| Fichier `.in` → `.txt` | Contenu | Installé par |
|---|---|---|
| `backend/requirements` | exécution | `install.sh`, paquet `.deb` |
| `backend/requirements-build` | `maturin` (compilation du moteur SolverForge) | `install.sh` (sauf `--skip-build`) |
| `backend/requirements-dev` | `pytest`, `ruff`, `mypy` (§ 9.M) | `install.sh --dev` (CI, § 27.K, et CI de publication) |
| `backend/requirements-with-timefold` | Timefold et JPype | `install.sh --with-timefold` |
| `desktop/requirements-windows` | sous-ensemble Windows, plus `pystray`, `pillow`, `tzdata` | paquet Windows (§27.E) |
| `security/requirements-audit` | `PyYAML` (lecture des exceptions de l'audit des dépendances) | CI, audit des dépendances (§ 27.K) |

Le fichier d'exécution est **universel** (`--universal --python-version 3.11` : toutes plateformes,
Python 3.11 et plus) ; le fichier Windows est produit pour `x86_64-pc-windows-msvc` et la version
de Python embarquée. Les autres sont **contraints** par `backend/requirements.txt` (`-c`) :
une bibliothèque commune a partout la même version, celle que la suite de tests a validée. Les
commandes de régénération sont en tête de chaque `.in` ; `uv pip compile` garde les versions déjà
verrouillées, sauf `--upgrade` ou `--upgrade-package NOM`. `httpx` est une dépendance
d'exécution (relais de l'assistant IA, Web Push, client OIDC d'Authlib), pas un outil de test.

Les paquets `.deb` et Windows installent ces fichiers avec `--only-binary :all:` (aucune
compilation à l'assemblage), sauf les dépendances en pur Python publiées seulement en sources
(`backend/tools/sdist_only_packages.sh`, aujourd'hui `odfpy`) : uv les construit depuis leurs
sources, dont l'empreinte est vérifiée comme les autres. Le moteur SolverForge, construit par le
script lui-même, est installé à part (`--no-deps`, sans empreinte connue d'avance).

**Failles connues des dépendances.** Les fichiers verrouillés (Python, `package-lock.json` du front
et du site, `Cargo.lock` du moteur, `pom.xml` du crochet Java) sont audités par `osv-scanner`, et lors
de l'audit initial aussi par l'outil propre à chaque famille (`pip-audit`, `npm audit`,
`cargo audit`). Une faille est soit corrigée par une montée de version, soit inscrite dans
`security/exceptions.yaml` avec sa justification et une date de réexamen ;
`security/audit_exceptions.py` en tire les options d'exclusion de chaque outil (pour osv-scanner,
un fichier de configuration dont chaque exclusion vaut jusqu'à sa date de réexamen,
`effectiveUntil`) et signale les exceptions échues (`check`). Audit initial et exceptions
accordées : `specs/audit_architecture.md`, section « Dépendances ». L'audit tourne en CI chaque
semaine et à chaque changement d'un fichier de dépendances (`dependency-audit.yml`, § 27.K) ;
`.github/dependabot.yml` propose les montées de version.

### B. Développement : `start_services.sh`

Lance le backend (`uvicorn --reload`) et Vite. Ports réglables par `SKOLASTIX_BACKEND_PORT` et
`SKOLASTIX_FRONTEND_PORT` (8000 et 3000 par défaut), transmis au proxy `/api` de Vite. Le script
ne reconnaît comme siens que les process de **ce** dépôt (son venv, son Vite) : un port occupé par
un autre programme n'est jamais arrêté, et un frontend qui relaierait vers un autre port que le
backend configuré est relancé. Journaux dans `logs/` (avec les crashs JVM, `logs/log_jvm/`).

**Écoute locale par défaut** (audit d'architecture du 2026-12-29, SEC-5 point 3) : backend et Vite
écoutent sur `127.0.0.1`, joignables de ce seul poste. Pour les ouvrir au réseau (VM jointe depuis la
machine hôte, tablette de test, poste d'un collègue), le demander explicitement :
`./start_services.sh start --network` (ou `restart --network`), ou `SKOLASTIX_LISTEN_HOST=0.0.0.0`.
Les deux sont exposés ensemble : Vite relaie `/api`, ouvrir l'un ouvrait l'autre. Avant, uvicorn
écoutait toujours sur `0.0.0.0`, avec une clé de session de démonstration connue de tous (§24.B).

**Pré-regroupement des dépendances par Vite** (`optimizeDeps.include` dans `vite.config.ts`) : au
démarrage, Vite regroupe dans `node_modules/.vite/deps` les bibliothèques qu'il atteint depuis
`index.html` sans passer par un `import()` dynamique. Une bibliothèque importée seulement par un
écran ou un widget chargé à la demande est découverte plus tard. Vite refait alors tout le
regroupement, en change l'empreinte (`?v=…`) et recharge la page : les modules en cours de
téléchargement échouent (« Échec du chargement pour le module… », `NetworkError`). C'est sans
conséquence durable, mais trompeur. Toute dépendance dans ce cas est donc déclarée d'avance dans
`optimizeDeps.include` (aujourd'hui `@floating-ui/dom`, utilisé par les listes déroulantes).

### C. Production : service systemd derrière un reverse proxy

`deploy/systemd/skolastix.service.example` : uvicorn sur `127.0.0.1` uniquement, **un seul
worker** (l'état des résolutions vit en mémoire du process), sans `--reload`, en-têtes du proxy
acceptés depuis 127.0.0.1 (URL `https` pour OIDC), `TimeoutStopSec=90`, redémarrage automatique,
journaux dans `/var/log/skolastix/backend.log` (attendus par les jails fail2ban). Le backend sert
aussi l'IHM compilée ; le reverse proxy ne fait que le HTTPS, la compression et le relais (§23.C,
`deploy/reverse-proxy/Caddyfile.example`).

### D. Arrêt pendant une résolution

À l'arrêt de l'exécuteur des calculs (§9.J : le site en `server_executor: in_web`, par son
`lifespan` ; le service de calcul en `separate`, sur SIGTERM ou Ctrl+C), `SolverState.stop_all(
timetable_solver.shutdown_timeout_seconds)` (60 s par défaut) interrompt chaque résolution serveur en
cours comme le bouton « Arrêter », et sa meilleure solution est écrite en base avant la sortie. Sans
cela, le travail était perdu. Les demandes encore **en file** restent demandées en base et repartent
au démarrage suivant. En `separate`, relancer le site n'interrompt aucun calcul. `start_services.sh`
attend jusqu'à 90 s avant un `kill -9` (backend comme exécuteur à part), comme `TimeoutStopSec` de
systemd ; les unités systemd sont en `KillMode=mixed`, pour que SIGTERM n'atteigne que le processus
principal, qui arrête lui-même ses processus de calcul. Un calcul **dans le navigateur** n'est pas
concerné : il ne dépend pas du serveur.

### E. Distribution Windows autonome

Pour un poste d'établissement sans serveur ni droits administrateur : un installateur NSIS (ou une
archive portable) installe dans `%LOCALAPPDATA%`, sans UAC, un CPython autonome, le backend, l'IHM
compilée et le moteur SolverForge, avec SQLite. Pas de JVM, pas de Timefold, pas de PostgreSQL.
Un lanceur à icône de notification sert l'application sur `127.0.0.1`, gère le démarrage
automatique à l'ouverture de session (optionnel, désactivé par défaut) et les mises à jour
automatiques (vérifiées par SHA-256, avec retour automatique à la version précédente en cas
d'échec). Détails, construction et vérifications restant à faire sur Windows : `desktop/README.md`.

### F. Rendu PDF et JVM dans le même process

Quand la JVM de Timefold tourne dans le process, chaque rendu WeasyPrint passe par
`weasyprint_gc_guard()` (rendus sérialisés, ramasse-miettes suspendu pendant le rendu), sans quoi
une collecte Python lancée depuis un thread Java peut corrompre la mémoire de Pango. Détail :
§22.H.

### G. Site web public : `site/` (VitePress, GitHub Pages)

Le site de présentation du projet (accueil, fonctionnalités, « Essayer », documentation,
actualités) vit dans `site/`, à côté du code, et se publie sur GitHub Pages à l'adresse
**https://skolastix.app**. Il est indépendant de l'application : ses propres dépendances
(`site/package.json`), aucun lien avec `frontend/`, et il n'appelle aucune API (site statique).

- **Domaine** : `skolastix.app`, enregistré chez OVH, qui en héberge la zone DNS.
  - Le site, à la racine du domaine : quatre enregistrements `A` vers GitHub Pages
    (`185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`) et quatre `AAAA`
    (`2606:50c0:8000::153` à `2606:50c0:8003::153`) ; `www` en `CNAME` vers `skolastix.github.io.`,
    que GitHub redirige vers la racine.
  - Un `TXT` `_github-pages-challenge-…` vérifie le domaine dans les paramètres de l'organisation
    GitHub : personne d'autre ne peut alors le rattacher à un autre dépôt.
  - Côté dépôt, *Settings → Pages → Custom domain*. Pas de fichier `CNAME` dans `site/` : avec une
    publication par GitHub Actions, le domaine se règle dans les paramètres, et l'Action en déduit
    le chemin de base et l'adresse du site.
  - `.app` exige HTTPS dans tous les navigateurs (liste HSTS préchargée) : le site n'est joignable
    qu'une fois le certificat émis par GitHub, quelques minutes après que le DNS est correct.
  - L'instance de démonstration est prévue sur un sous-domaine, `demo.skolastix.app`, pointé vers
    son serveur.

- **Outil** : VitePress, générateur de sites statiques de l'écosystème Vue/Vite. Chaque page est un
  fichier Markdown ; l'accueil utilise la mise en page `home` du thème par défaut. Couleur d'accent
  et logo repris de l'application (`site/.vitepress/theme/custom.css`, `site/public/`).
  VitePress 1.6.4, sa dernière version stable, tire Vite 5, qui n'a plus de correctifs de
  sécurité : `overrides.vite` (`site/package.json`) lui impose Vite 6.4.6 et plus (audit des
  dépendances du 2026-12-29 ; construction et serveur de développement vérifiés). À retirer avec
  VitePress 2.
- **Guides republiés, jamais recopiés** : `site/scripts/sync-docs.mjs` reconstruit `site/guide/` à
  partir de `user_doc/` avant chaque `dev` ou `build`. Ce dossier est généré (ignoré par git) : on
  corrige toujours le guide dans `user_doc/`. Au passage, le script donne à chaque guide un nom de
  page lisible, en anglais (`GUIDES`), et y fait suivre les liens entre guides ; tout autre lien
  relatif que le site ne sert pas (`../install.sh`, un guide absent d'une version) pointe vers le
  fichier sur GitHub, à la même version. Une ancienne version ne peut donc jamais casser la
  construction par un lien mort.
- **Une documentation par version** : un dossier `site/guide/<version>/` par version, et un
  sélecteur « Votre version : » en haut de chaque page de documentation
  (`theme/VersionSelect.vue`, emplacement `doc-before` du thème). Ordre du sélecteur :
  - `latest` : la dernière étiquette sans suffixe de pré-version (`v1.2.0`, pas `v1.3.0-beta.1`),
    ou `main` tant qu'aucune version n'est publiée ;
  - une entrée par étiquette `vX.Y.Z`, de la plus récente à la plus ancienne (ordre SemVer), lue
    dans git (`git archive <étiquette> user_doc`), donc figée ;
  - `dev` (`main`), en dernier, une fois `latest` sur une étiquette.

  Changer de version garde le même guide s'il existe dans la version choisie, sinon ouvre la liste
  des guides de cette version. Une version ancienne ou `dev` affiche un avertissement. Seule
  `latest` est indexée par la recherche (`search: false` sur les autres, sans quoi un même paragraphe
  sortirait une fois par version), et seules `latest` et `dev` ont le lien « Proposer une
  correction » (champ `source`), qui ouvre le fichier sur `main`. `guide/versions.json` décrit les
  versions pour `config.mts` (barres latérales, données du sélecteur). Les pages écrites à la main
  pointent vers `/guide/latest/…`. « latest » est ici calculé à partir des étiquettes : c'est la
  même chose que la « Latest release » de GitHub tant qu'on ne la désigne pas à la main.
- **Ancres compatibles GitHub** : les guides contiennent des liens `#2-installation-et-démarrage`
  calculés comme GitHub (accents gardés, ponctuation retirée). VitePress calcule autrement par
  défaut ; `config.mts` lui donne donc la même règle (`githubSlugify`), pour qu'un guide fonctionne
  à l'identique sur GitHub et sur le site.
- **Deux langues, français et anglais** : le français à la racine, l'anglais sous `/en/` (`locales`
  de `config.mts`, menus, barres latérales, recherche et pied de page traduits). Les deux langues ont
  **exactement les mêmes pages, avec les mêmes noms de fichiers** (`en/features.md` traduit
  `features.md`) : le menu de langue de VitePress, comme la détection, passe de `/page` à
  `/en/page`. **Toutes les adresses sont en anglais, dans les deux langues** (`/features`,
  `/news/`, `/guide/latest/school-head-guide`, ancres de `features.md` comprises) : une adresse
  partagée se lit partout, et ne dépend pas de la langue de la page. Seules les ancres des guides
  restent en français, calculées à partir de leurs titres. Un billet d'actualité se traduit dans
  `en/news/` sous le même nom.
  - **Guides** : ils n'existent qu'en français. `sync-docs.mjs` en écrit une copie dans
    `en/guide/<version>/` (générée, ignorée par git) : même texte, dans un bloc `lang="fr"` pour que
    le navigateur propose de le traduire, sous un bandeau « Available in French only », avec les
    menus en anglais. `versions.json` porte les libellés dans les deux langues. La copie de `latest`
    est indexée par la recherche anglaise : les termes techniques (TRMD, STS-web, `install.sh`) y sont
    les mêmes.
  - **Détection de la langue** (`theme/languageDetection.ts`) : GitHub Pages ne sert que des
    fichiers statiques et ne peut pas lire l'en-tête `Accept-Language` ; le choix se fait donc dans
    le navigateur, au premier chargement d'une page. Priorité au choix déjà fait par le visiteur
    (`localStorage`), sinon la première langue du navigateur qui est le français ou l'anglais, sinon
    l'anglais. Si la page n'est pas dans cette langue, le visiteur est redirigé vers la même page
    dans l'autre (paramètres et ancre conservés). Chaque page vue enregistre ensuite sa langue comme
    choix du visiteur : passer par le menu de langue est retenu. Les robots d'indexation ne sont
    jamais redirigés.
  - **Référencement** : chaque page déclare ses deux versions (`<link rel="alternate" hreflang>`,
    `x-default` vers l'anglais), à partir de l'adresse du site que l'Action fournit (`SITE_URL`).
- **Diagrammes Mermaid** : un bloc ` ```mermaid ` devient le composant `MermaidDiagram`, qui
  importe la bibliothèque à la demande (`import()` dynamique). Elle pèse plusieurs centaines de Ko :
  seules les pages qui contiennent un diagramme la téléchargent (le greffon
  `vitepress-plugin-mermaid`, essayé d'abord, la préchargeait sur toutes les pages).
- **Actualités** : un fichier `site/news/AAAA-MM-JJ-titre-en-anglais.md` par billet, avec `title`,
  `date` et `description` en en-tête ; la liste se construit seule (`posts.data.mts`).
- **Mesure d'audience** : GitHub Pages ne donne aucune statistique (pas d'accès aux journaux du
  serveur) ; le site charge donc le script d'**Umami Cloud**. Choix fait faute de serveur à soi
  (2026-12-24) : offre gratuite, sans cookie, rapports de fréquentation, de parcours (« Journey »)
  et de retour (« Retention »). Tout le mécanisme est dans `theme/analytics.ts`, appelé au démarrage
  de l'application (`startAnalytics`) ; le script suit ensuite seul les changements de page de
  VitePress (`history.pushState`).
  - **Chargé par le thème, pas par le `head`** de `config.mts` : la balise doit porter
    l'identifiant de visiteur, propre à chaque navigateur, que le HTML statique ne connaît pas.
    Identifiant du site Umami (`UMAMI_WEBSITE_ID`) public.
  - **Identifiant de visiteur** (`data-distinct-id`, que le script joint à chaque envoi) : un UUID
    tiré au hasard à la première visite, rangé dans `localStorage["skolastix-visitor"]` avec sa date
    d'expiration, **12 mois après sa création**, jamais prolongée (la CNIL tolère 13 mois). Expiré,
    il est remplacé. Sans lui, Umami ne relie les visites que par un condensé de l'adresse IP et du
    navigateur, renouvelé chaque mois : les retours d'un mois sur l'autre, ou après un changement
    de réseau, seraient perdus. Usage réservé aux statistiques d'ensemble (combien de visiteurs
    reviennent, au bout de combien de temps) : consulter l'historique d'un visiteur précis dans le
    tableau de bord sortirait de la dispense de consentement.
  - **Origine des visites et redirection de langue** : la détection de langue renvoie le visiteur
    par `location.replace`, et la page d'arrivée verrait alors la page quittée comme référent ;
    l'origine réelle (moteur de recherche, forum, lien d'un courriel) serait perdue. La détection
    range donc le référent extérieur dans `sessionStorage` avant de rediriger, et `analytics.ts`
    le rend à la première page vue par le crochet `data-before-send` du script. La page quittée
    ne charge pas le script (pas de page vue en double). Les paramètres `utm_…` des campagnes,
    eux, suivent seuls la redirection, qui garde les paramètres de l'adresse.
  - `data-domains="skolastix.app"` : seules les visites du vrai site comptent ; `npm run dev`, un
    aperçu local ou la copie d'un dépôt n'envoient rien (l'identifiant y est créé quand même, sans
    effet).
  - **Pas de bandeau** : mesure anonyme, réservée aux statistiques du site, traceur de 13 mois au
    plus, donc dispensée de consentement selon les conditions de la CNIL (qui valent pour le stockage
    local comme pour les cookies). L'information reste obligatoire : page `privacy.md`
    (« Confidentialité et mentions légales », `en/privacy.md` en anglais), liée depuis le pied de
    page. Elle porte le refus de la mesure (`theme/AnalyticsOptOut.vue`) : il pose
    `localStorage["umami.disabled"]`, clé que le script d'Umami lit avant tout envoi, supprime
    l'identifiant, et empêche le chargement du script aux visites suivantes. Accepter à nouveau
    recrée un identifiant et relance la mesure sans recharger la page.
  - Tout outil qualitatif (cartes de chaleur, enregistrement de sessions) sortirait de cette
    dispense : il faudrait alors un vrai bandeau de consentement, et ne rien charger avant
    l'accord du visiteur.
  - Les liens du pied de page sont du HTML brut, que VitePress ne réécrit pas : ils reprennent le
    chemin de base (`BASE`, tiré de `SITE_BASE`).
- **Publication** : `.github/workflows/site.yml` construit et publie le site à chaque poussée sur
  `main` qui touche `site/` ou `user_doc/`, à la publication d'une Release (sa version devient
  `latest`), ou à la demande (`workflow_dispatch`). Il part toujours de `main`, avec toutes les
  étiquettes (`fetch-depth: 0`). Le chemin de base (`/skolastix/` sur github.io, `/` avec un domaine
  propre) vient de `actions/configure-pages` et passe par la variable `SITE_BASE` : rien à changer
  dans le code le jour où un domaine est ajouté. Réglage unique côté GitHub : *Settings → Pages →
  Source : GitHub Actions*.
- **En local** : `cd site && npm ci && npm run dev` (rechargement à chaud) ; `npm run build` puis
  `npm run preview` pour voir le site tel qu'il sera publié.

### H. Versions et Releases

- **Numéro de version** : une seule version pour le produit, `workspace.package.version` du
  `Cargo.toml` du moteur (`backend/app/modules/timetable_solver/models/solverforge_engine/rust/`),
  au format SemVer `X.Y.Z` (0.x tant que rien n'est en production). Elle est distincte des versions
  des modules (`__manifest__.py`), qui ne servent qu'aux migrations de base.
- **Étiquette** : `v` + la version (`v0.2.0`). Elle ne bouge plus jamais. Il n'y a pas
  d'étiquette `latest` mobile : « la dernière version » est la *Latest release* de GitHub, que
  suivent l'adresse `releases/latest/download/latest.json` (mise à jour automatique Windows, §27.E)
  et la documentation `latest` du site (§27.G).
- **Personne ne pose l'étiquette à la main** : c'est l'Action « Publier une version »
  (`.github/workflows/release.yml`), lancée depuis l'onglet Actions avec le numéro, qui la pose une
  fois tout vérifié. Une étiquette ne peut ainsi exister que sur un commit testé dont les captures
  d'écran correspondent. Une étiquette poussée à la main ne déclenche rien.
  1. **Contrôle du numéro** : `X.Y.Z`, étiquette encore libre, pas inférieur à la version du
     produit (égal permis : première publication du numéro courant).
  2. **Machine neuve** : `install.sh`, tests backend (pytest), types et tests unitaires du frontend,
     construction du site.
  3. **Tests de bout en bout** (Playwright) sur une base de démonstration neuve (`init_demo`), avec
     le mot de passe maître de développement activé pour l'occasion.
  4. **Captures** : la base de démonstration est recréée (les tests de bout en bout créent des
     comptes et importent des données), ses cours placés par `backend/tools/place_demo_courses.py`
     (placement puis salles, moteur SolverForge, sans serveur web), puis les scripts
     `frontend/scripts/doc-screenshots/` refont les images des guides. Elles ne dépendent donc plus
     de la base de développement de quiconque.
  5. **Commit et étiquette** : la version passe à `X.Y.Z` (`Cargo.toml` et `Cargo.lock`), un commit
     « Version X.Y.Z » part sur `main` avec les captures, l'étiquette `vX.Y.Z` est posée dessus. Si
     `main` a bougé pendant le passage, la poussée est refusée : il suffit de relancer.
  6. **Paquets** (depuis l'étiquette, en parallèle) : la distribution Windows et les paquets
     `.deb` `amd64` et `arm64` (`deploy/deb/build_deb.sh`, chacun sur un runner de son
     architecture, puis installé et vérifié dans un conteneur `ubuntu:26.04`, §27.J). La
     distribution Windows a son propre workflow réutilisable, « Distribution Windows »
     (`.github/workflows/windows-package.yml`), lançable aussi à la main sur n'importe quelle
     branche : construction croisée sous Linux (`build_windows_package.sh`), puis **test de fumée
     sur un runner GitHub Windows** (`desktop/windows/smoke/smoke_test.py`) — installation par un
     compte standard puis par le compte de la session, assistant du premier lancement piloté au
     clavier, connexion, impression d'un PDF, icône de la zone de notification, « Quitter » et
     désinstallation silencieuse. Ses
     captures d'écran, le PDF et les journaux sont joints au passage (*Artifacts*,
     `verification-windows`) ; un échec bloque le brouillon. Un passage VirusTotal (secret
     `VIRUSTOTAL_API_KEY`) complète le résumé, à titre informatif, sans jamais bloquer.
  7. **Release en brouillon** (dernier job) : tous les fichiers, le dépôt APT signé (§27.J), un
     `SHA256SUMS` commun et des notes générées à partir des commits.

  La publication de la Release reste un clic manuel : toute installation Windows suit la dernière
  Release publiée et la propose au démarrage suivant, et tout serveur abonné au dépôt APT la reçoit
  à son prochain `apt upgrade`. On regarde donc avant les captures des guides et celles du test
  Windows, et on fait à la main les quelques vérifications qu'un runner ne peut pas faire (voir
  `desktop/README.md`) ; en cas de problème, supprimer le brouillon et
  l'étiquette, corriger, relancer. Publier déclenche la reconstruction du site (le commit poussé par
  l'Action ne le fait pas : une action authentifiée par `GITHUB_TOKEN` ne déclenche pas d'autre
  Action).
- **Essai à blanc** (option de l'Action) : étapes 1 à 5 sans rien pousser ni construire de paquet ;
  les captures produites sont jointes au passage (*Artifacts*). À utiliser pour un premier essai ou
  après un changement des scripts de capture.
- **Tests instables** : l'Action bloque la version au moindre échec. Un test qui échoue par
  intermittence (aléa du solveur, budget de temps) bloque donc des publications au hasard et doit
  être corrigé, pas relancé jusqu'à ce qu'il passe.

### I. Instance de démonstration publique (`demo_instance`)

Chantier terminé le 22 décembre 2026, conduit selon
[archive/plan_instance_demo.md](archive/plan_instance_demo.md). Règles fonctionnelles : spec.md,
« Instance de démonstration publique ». Mise en ligne : `user_doc/superadmin_doc.md` §12.

**Principe : le moins de code propre à la démo possible.** Un booléen à la racine d'`instance.yaml`,
`demo_instance` (`config.py::Settings.demo_instance`, `false` par défaut), testé à un seul endroit
par effet :

| Effet | Où |
|---|---|
| Réglage publié avant la connexion | `GET /api/ui/language` renvoie `demo_instance` (route publique existante, pas de nouvelle dérogation §18.K) |
| Bandeau | `DemoBanner.vue`, monté à la racine (`main.ts`, avant `RouterView`) ; réglage lu une fois par page (`composables/useDemoInstance.ts`) |
| Mots de passe | `auth_endpoints.py::_refuse_on_demo_instance` (`403`) ; liens masqués dans `Login.vue` et `NotebooksTree.vue` |
| Emails | `mailer.py::_connection_config` (§17.G) |
| Calcul dans le navigateur | `solver_orchestration.py::assert_consistent_solver_configuration` : refus de démarrer hors `execution_mode: client`. Le test est dans le module, le socle ne connaissant pas ses réglages |
| Pas d'indexation | `security_headers.py` : `X-Robots-Tag: noindex, nofollow` sur toutes les réponses, IHM comprise (le middleware enveloppe `spa.py`) ; pas de `robots.txt` |

**Hauteur du bandeau.** Il prend 28 px en haut de page. Plutôt que de laisser déborder les pages
réglées sur `100vh` (le `body` est en `overflow: hidden`), elles utilisent `--app-height`
(`main.css`), qui vaut `calc(100vh - var(--demo-banner-height))`. Le bandeau pose la classe
`demo-instance` sur `<html>`, qui fixe `--demo-banner-height` ; ailleurs elle vaut `0px`. Une
superposition fixe (`position: fixed`) de type modale garde `100vh`.

**Ce qui passe par des mécanismes génériques** :
- **compte public** : membre du groupe « Gestionnaire » (§18.L), qui ferme comptes et droits et met
  les paramètres en lecture seule. La lecture seule protège aussi la clé de l'assistant, que
  changer l'adresse du fournisseur efface de toute façon (§28.P) ;
- **calcul serveur** : en mode client, les RPC de lancement sont refusés même appelés à la main
  (§26.H) ;
- **réinitialisation** : sans code. La démo tourne sous SQLite ; un script lancé par un timer
  systemd arrête le service, recopie la sauvegarde modèle par-dessus le fichier de la base, et
  redémarre. Le redémarrage vide aussi ce que le serveur garde en mémoire pour la base. Le compte
  public garde le même identifiant d'une restauration à l'autre : les sessions des visiteurs restent
  valides ;
- **assistant** : clé saisie dans les paramètres de la base (donc dans la sauvegarde modèle), quota
  quotidien par compte existant, plafond de crédit chez le fournisseur ;
- **impression, envois de fichiers** : réglages existants (`printing.max_queue`,
  `printing.timeout_seconds`, `server.max_upload_mb`).

**Décisions écartées** (voir le plan archivé) : une section `public_demo:` avec ses propres
réglages, une section `llm_base:` d'`instance.yaml` prioritaire sur les paramètres de la base, des
plafonds de l'assistant par adresse IP, la langue gardée dans le navigateur, un filigrane sur les PDF,
le refus des champs binaires (photos), une commande `restore`. Toutes ajoutaient du code propre à la
démo pour un gain jugé insuffisant, ou faisaient double emploi avec un mécanisme existant.

**Tests** : `backend/tests/test_demo_instance.py`, `test_gestionnaire_group.py`,
`timetable_solver/tests/test_solver_config.py` (`TestDemoInstanceRequiresClientMode`,
`TestServerSolveRefusedInClientMode`), `frontend/src/components/DemoBanner.test.ts`.

### J. Paquet Debian/Ubuntu (`.deb`) et dépôt APT

Pour un **serveur** Linux, une alternative à `git clone` + `install.sh` : un paquet `.deb` installé
et mis à jour par `apt`, sans Rust, Node.js ni compilation sur la machine. Construit par
`deploy/deb/build_deb.sh`, publié par l'Action « Publier une version » (§27.H).

**Cible : la dernière Ubuntu LTS (26.04), `amd64` et `arm64`.** Le paquet est construit sur Ubuntu
24.04 (runners GitHub) : sa glibc, plus ancienne, garantit qu'il tourne aussi sur 26.04. Il n'est
testé que sur 26.04 (installation dans un conteneur `ubuntu:26.04` à chaque version).

**Python embarqué, pas celui du système.** Le module Rust (`klepsydrix_solver_py`, PyO3 sans ABI
stable) et plusieurs dépendances compilées (pydantic-core, argon2…) n'existent que pour UNE version
mineure de Python, et un venv garde en dur le chemin de son interpréteur. Dépendre de `python3`
imposerait un paquet par distribution, donc un vrai dépôt avec des dossiers par distribution (une
Release GitHub n'a pas de dossiers). Le paquet embarque donc, comme la distribution Windows (§27.E),
un CPython autonome (python-build-standalone, via `uv python install`) de la même version mineure
que le venv de développement, avec les dépendances du fichier verrouillé `backend/requirements.txt`
(versions exactes et empreintes, §27.A). Contrepartie : un correctif de sécurité de Python passe
par une nouvelle version de Skolastix, comme c'est déjà le cas pour les ~60 dépendances Python.

**Contenu et emplacements :**

| Emplacement | Contenu | Propriétaire |
|---|---|---|
| `/opt/skolastix/python/` | CPython autonome et dépendances (`lib/python3.X/site-packages`), dont le moteur SolverForge et psycopg | paquet, lecture seule |
| `/opt/skolastix/app/backend/app/` | code du backend, sans `timefold_engine/`, sans les sources Rust | paquet, lecture seule |
| `/opt/skolastix/frontend/` | IHM compilée (binaire WASM compris) | paquet, lecture seule |
| `/opt/skolastix/share/` | `instance.example.yaml` (référence complète), gabarit d'`instance.yaml` | paquet |
| `/usr/bin/skolastix` | commande d'exploitation (ci-dessous) | paquet |
| `/usr/lib/systemd/system/skolastix.service`, `skolastix-solver.service` | services (le second seulement avec `server_executor: separate`) | paquet |
| `/etc/logrotate.d/skolastix` | rotation des journaux (`copytruncate`) | fichier de configuration du paquet |
| `/etc/skolastix/instance.yaml` | configuration, créée au premier `configure` (clé `secret_key` tirée au hasard), jamais réécrite ensuite sauf la liste des modules (`ensure-config`) | `root:skolastix`, 0640 |
| `/var/lib/skolastix/data/` | bases SQLite et leurs sauvegardes | `skolastix` |
| `/var/lib/skolastix/run/` | verrous et canal local de l'exécuteur (`SKOLASTIX_RUNTIME_DIR`) ; `secret_key` (0600) seulement si `instance.yaml` n'en porte pas (§24.B) | `skolastix` |
| `/var/log/skolastix/` | `backend.log`, `solver.log` (chemins attendus par fail2ban) | `skolastix` |

Les `.py` sont précompilés au build (`unchecked-hash`) et l'application tourne avec
`PYTHONDONTWRITEBYTECODE=1` : rien n'est écrit sous `/opt/skolastix`, que dpkg peut donc remplacer
et retirer proprement. `run/` n'est pas à côté d'`instance.yaml` (comportement par défaut de
`runtime_files.py`) parce que `/etc` n'est pas inscriptible par le service.

**Commande `skolastix`** : fixe l'environnement (`SKOLASTIX_CONFIG`, `PYTHONPATH`,
`SKOLASTIX_RUNTIME_DIR`, `SERVER__FRONTEND_DIST`, `HOME`) puis lance la bonne commande Python. Lancée
par root (`sudo`), elle reprend l'identité `skolastix` (`setpriv`) : les bases créées appartiennent
au service. Sous-commandes : `serve` et `solver` (ce que lancent les deux services), `init-db`,
`init-demo` (refusées si la base par défaut existe déjà, sauf `--force` : elles l'effaceraient),
`modules …` (`python -m backend.app.core.modules`), `hash-password`, `python …`, `version`. Les
services la lancent aussi, ce qui garde UN seul endroit où l'environnement est décrit. Port, nombre
de workers : variables `SKOLASTIX_PORT` (8000), `SKOLASTIX_WORKERS` (1), réglables par
`systemctl edit skolastix`.

**Scripts du paquet** (`deploy/deb/`) :
- `postinst` : crée l'utilisateur système `skolastix`, les dossiers, `instance.yaml` s'il n'existe
  pas, complète la liste des modules (`ensure-config`, comme `install.sh`), puis active et démarre
  le service à la première installation, ou redémarre les services actifs après une mise à jour ;
- `prerm` : arrête les services avant le remplacement des fichiers (un processus Python en cours
  pourrait sinon importer un module de la nouvelle version au milieu de l'ancienne) ;
- `postrm` : à la purge, supprime `/etc/skolastix` et les journaux, **jamais les bases**
  (`/var/lib/skolastix`), ni l'utilisateur.

Aucune sauvegarde dans les scripts : au redémarrage, chaque base en retard est mise à niveau avec
une sauvegarde préalable et une restauration en cas d'échec (`upgrade_database`, §28.C).

**Périmètre** : SolverForge seul (pas de JVM, comme sous Windows) ; SQLite ou PostgreSQL. Timefold
reste réservé à l'installation par `install.sh --with-timefold`. Sans systemd (conteneur),
`postinst` ne fait que la partie fichiers ; on lance alors `skolastix serve` soi-même.

**Dépôt APT « plat » sur les Releases GitHub.** APT accepte un dépôt sans arborescence : l'index
`Packages`, le fichier `Release` signé (`InRelease`) et les `.deb` dans un même dossier. Une Release
GitHub en est un, et `releases/latest/download/` redirige vers la dernière Release **publiée** (ni
brouillon, ni préversion) : les serveurs ne voient une version qu'au clic « Publier », comme les
postes Windows avec `latest.json`. `deploy/deb/build_apt_repo.sh` produit `Packages`,
`Packages.gz`, `Release`, `InRelease`, `Release.gpg` et la clé publique
(`skolastix-archive-keyring.gpg`) à partir des `.deb` des deux architectures. La clé privée est le
secret `APT_SIGNING_KEY` du dépôt GitHub (exportée en ASCII, sans phrase de passe) ; sans ce
secret, l'Action publie les `.deb` sans dépôt APT, avec un avertissement. Limite : APT ne voit que la
dernière version ; revenir en arrière demande de télécharger l'ancien `.deb` sur la page de sa
Release.

**Vérification à chaque version** (`deploy/deb/test_deb.sh`) : dans un conteneur `ubuntu:26.04`,
installation par `apt`, création d'une base, démarrage du serveur, `/api/health` et page d'accueil,
chargement du moteur SolverForge, rendu d'un PDF (Pango du système), certificats TLS trouvés par le
Python embarqué, puis purge.

### K. Intégration continue : `ci.yml` et `dependency-audit.yml` (2026-12-29)

Audit d'architecture du 2026-12-29, [TRANS-1](audit_architecture.md#trans-1), avec la vague 0 bis
(point 5) et [TRANS-2](audit_architecture.md#trans-2) point 1. Avant, les tests ne tournaient qu'au
moment de publier une version (`release.yml`, lancé à la main).

**`.github/workflows/ci.yml`**, à chaque poussée (toutes les branches) et à chaque demande de fusion
venue d'un fork (celles d'une branche du dépôt sont déjà vérifiées par leur poussée) ; une nouvelle
poussée sur la même branche annule la vérification précédente.

| Travail | Contenu |
|---|---|
| `engine` | Moteur SolverForge, compilé une fois par `build_solverforge.sh` : roue Python du serveur (`--target` de la machine) et binaire WASM (`--wasm`). Gardé en cache tant que le dossier `rust/` et `requirements-build.txt` ne changent pas ; sinon, compilation incrémentale (`Swatinem/rust-cache`). Transmis aux autres travaux en artefact (`solverforge-engine`). |
| `backend` (`complet`, `socle`) | `pytest`, deux passes (§ 28.D) : tous les modules d'`instance.example.yaml`, puis `base_school` et `timetable_base` seulement. |
| `bundle-e2e` | `vite build`, puis `test_spa_bundle_e2e.py` (`SKOLASTIX_E2E_BUNDLE=1`, § 23.C) avec le Chromium installé par Playwright. |
| `frontend` | `npm run typecheck` (vue-tsc), `npm run test:unit` (Vitest). |
| `lint` | ruff, mypy, ESLint, knip à travers le cliquet (§ 9.M) ; `actionlint` sur les workflows (sans shellcheck). |

L'installation est commune (action locale `.github/actions/setup-skolastix`) : Python 3.12 (le
module du moteur est compilé pour une version de Python), Node 24, `./install.sh --dev --skip-build
--skip-system` — donc les fichiers verrouillés avec `--require-hashes` (§ 27.A) et `npm ci` —, les
bibliothèques de WeasyPrint par `apt`, puis la roue et le binaire WASM de l'artefact. Avant
`pytest`, `python -m backend.app.core.init_db` crée la base par défaut de l'instance : importer
l'application lit des paramètres dans cette base (pas d'une base de démonstration), et une machine
neuve n'en a pas — la collecte des tests échouait (`no such table: system_settings`). `release.yml`
avait le même défaut : corrigé de la même façon.

**`.github/workflows/dependency-audit.yml`** : chaque lundi, et à chaque poussée ou demande de fusion
qui touche un fichier de dépendances (fichiers Python verrouillés, `package-lock.json` du front et
du site, `Cargo.lock`, `pom.xml` du crochet Java) ou `security/`. Il échoue si
`security/exceptions.yaml` est mal formé ou contient une exception échue
(`audit_exceptions.py check`), puis si `osv-scanner` trouve une faille connue qui n'est ni corrigée
ni justifiée. Un seul outil pour les cinq familles : la base OSV reprend les avis GitHub, PyPA,
RustSec et Maven. osv-scanner n'a pas de seuil de gravité : **toute** faille non justifiée bloque.
C'est l'état de référence (zéro après l'audit initial), et une faille faible sans effet se justifie
par une exception, comme les autres. Les crates retirées par leur auteur (*yanked*), que seul
`cargo audit` signale, ne sont pas vérifiées en continu.

Les binaires téléchargés (osv-scanner, actionlint) le sont à une version fixée, dont l'empreinte
SHA-256 est écrite dans le workflow et vérifiée avant usage.

**Vérifier un workflow avant de pousser** : `actionlint` (binaire publié, empreinte dans
`actionlint_<version>_checksums.txt`) lit `.github/workflows/` depuis la racine du dépôt.

## 28. Modularité (modules façon Odoo)

Chantier terminé, conduit selon [archive/plan_modularite.md](archive/plan_modularite.md) : un socle
technique (`core`) et des modules qui ajoutent ou modifient modèles, écrans, rapports, droits et
traductions sans toucher au code des autres.

### A. Isofonctionnalité pendant le chantier (outil retiré)

Pendant le chantier (branche 004), une règle absolue s'appliquait : avec tous les modules installés,
l'application devait rester **strictement identique** à celle d'avant. Un outil
(`backend/tools/iso_reference.py`, avec ses écarts acceptés dans `iso_accepted.json` et ses captures
Playwright) enregistrait l'état observable de l'application (schéma de l'API, menus par profil,
contenu des bases, rapports, exports, problème envoyé au solveur, captures de chaque page) et
comparait chaque lot à la référence du lot 0. La règle a été levée à partir de la branche 005, le
produit évoluant désormais librement ; l'outil a été retiré le 22 décembre 2026 (il reste dans
l'historique git).

Deux corrections faites pour obtenir des enregistrements stables restent valables dans le code :

- `CRUDMixin._extra_fields` (champs calculés exposés) était construit par un `set` : leur ordre dans
  le schéma, donc dans les écrans construits à partir du modèle, changeait à chaque démarrage pour dix
  objets (cours, classes, enseignants, élèves, services…). Il suit désormais l'ordre de définition ;
  `sqla_to_dict` fait de même pour les clés d'une réponse ;
- `init_db._all_tablenames()` parcourait deux ensembles : la numérotation des lignes de droits
  créées à l'initialisation changeait d'une base à l'autre. La liste est désormais triée.

### B. Le mécanisme (`backend/app/core/modules/`)

**Où vivent les modules.** Un module est un dossier de `backend/app/modules/` (ou d'un dossier listé
par `modules_paths` dans `instance.yaml`) qui contient au moins `__manifest__.py` et `__init__.py`.
Les dossiers supplémentaires sont greffés au paquet `backend.app.modules` : un module tiers s'importe
lui aussi comme `backend.app.modules.<nom>`. La clé `modules` d'`instance.yaml` dit lesquels charger ;
leurs dépendances suivent d'office.

**Le socle et les modules métier.** `backend/app/` se lit à deux niveaux :

1. **Socle ou métier.** `core/` est le socle : technique, sans aucun mot de métier, toujours chargé,
   absent de la liste des modules. `modules/` contient tout le métier, un dossier par module.
   `main.py` assemble l'application. Les dépendances vont toujours vers le bas : le socle n'importe
   aucun module, un module n'importe que ceux dont il dépend (`backend/tests/test_architecture.py`).
2. **Dans le socle, un dossier par rôle :**

| Dossier | Contenu |
|---|---|
| `core/` (fichiers à la racine) | Configuration, bases de données, sessions, authentification, CSRF, droits, journaux, envoi de courriels |
| `core/models/` | Modèles du socle (comptes, droits, filtres enregistrés, paramètres système) et `Base`/`CRUDMixin`, dont héritent tous les modèles métier |
| `core/api/` | Routes du socle : API générique, connexion, interface (`ui.json`), rapports, administration de l'instance |
| `core/reports/` | Moteur d'impression et mise en page commune ; chaque module y ajoute ses rapports |
| `core/pdf/` | Rendu PDF (WeasyPrint) dans des process dédiés |
| `core/i18n/` | Traductions et catalogue du socle |
| `core/modules/` | La machinerie des modules (manifestes, chargement, extensions, montées de version, purge) — pas des modules |

Chaque module reprend ce découpage à son échelle (`models/`, `wizards/`, `reports/`, routes,
`ui.json`…). À côté du socle et des modules, `demo/init_demo.py` remplit une base de démonstration :
il dépend de tous les modules, n'appartient donc ni au socle ni à aucun d'eux, et reste dans
`backend/app/` parce qu'il est livré (`install.sh`, premier lancement de la version Windows). Les
outils de développement, jamais livrés, sont dans `backend/tools/`.

Jusqu'au 22 décembre 2026, `models/`, `api/` et `reports/` étaient à la racine de `backend/app/` (et `init_demo.py` dans `core/`),
héritage du découpage par rôle de la V1 : pendant le chantier, ils ont porté le métier non encore
détaché (le « bloc provisoire » `timetable_base`, scindé au lot 8 en `base_school` et
`timetable_base`, § J), puis seulement du socle. Ils ont alors rejoint `core/`. Les journaux de
connexion s'écrivent depuis sous le nom `backend.app.core.api.auth_endpoints` ; les filtres fail2ban
acceptent l'ancien et le nouveau nom (§ 17.H).

**Chargement** (`load_modules()`, idempotent). Il est déclenché à la fin de
`backend/app/core/models/__init__.py` : tout code qui importe les modèles — API, solveur, scripts, tests —
voit donc les mêmes classes, extensions comprises. Étapes : lire les manifestes (`ast.literal_eval`,
sans exécuter le module), refuser une dépendance absente ou un cycle, vérifier les bibliothèques de
`python_depends` (jamais installées automatiquement), trier — par profondeur dans l'arbre des
dépendances puis par nom, comme Odoo, pour que l'ordre ne dépende jamais de la liste —, importer chaque
module, puis contrôler les places des champs ajoutés. Une erreur (`ModuleError`) empêche le démarrage et
nomme le module. `generic.py` et `init_db.py` ne font plus aucune découverte par `pkgutil`.

```bash
python -m backend.app.core.modules list               # modules chargés, dans l'ordre
python -m backend.app.core.modules extensions Teacher # extensions appliquées à un modèle
```

**`ModelExtension`.** Une classe qui déclare `__extends__ = Modèle` complète ce modèle, qui reste le
même objet Python :

- ses **champs** (colonnes, relations, `related_field`, champs `@exposed`) sont ajoutés au modèle —
  SQLAlchemy accepte qu'on ajoute un attribut mappé à une classe déjà déclarée, avant la configuration
  des mappers. Pour un `TransientModel`, l'extension complète `_fields` et `_field_info` ;
- ses **méthodes et attributs** passent devant ceux du modèle : une copie de l'extension est insérée en
  tête de `__bases__`, et ce que le modèle définissait lui-même sous le même nom descend dans une couche
  intermédiaire. Chaque `super()` passe ainsi au suivant : `Modèle → Ext2 → Ext1 → couche d'origine →
  Base`.

Deux détails de CPython sont en jeu, isolés dans `extension.py` et couverts par les tests :

- Python n'accepte en tête de `__bases__` qu'une classe de même disposition mémoire que l'actuelle. La
  copie insérée dérive donc de la première classe sans dictionnaire d'instance de la chaîne du modèle
  (`Inspectable` pour un modèle SQLAlchemy, `object` pour un `TransientModel`) ;
- `super()` sans argument lit la cellule `__class__` de la fonction. Les fonctions de la copie sont
  recopiées avec une nouvelle cellule (la classe d'origine est encore en cours de création quand
  l'extension s'applique), celles qui descendent dans la couche intermédiaire voient la leur réécrite.

Règles contrôlées à la déclaration : colonne ajoutée facultative ou dotée d'un `server_default` ;
méthode surchargée qui relaie `**kwargs` ; pas deux modules pour le même champ ; place déclarée
(`info={"after": "<champ>"}`, ou `None` pour la fin) ; pas de redéfinition d'un champ existant.

**Ordre des champs.** Un champ ajouté par un module irait en fin de table, donc en fin d'écran pour
tous les écrans construits à partir du modèle. `generic.py::make_pydantic_model` ordonne colonnes,
champs dérivés et relations avec `ordered_names()`, qui place chaque champ ajouté après celui qu'il
désigne. La clé `after` n'est jamais publiée dans le schéma.

**Écrans** (`core/modules/ui.py`). Le `ui.json` d'un module est une liste d'opérations — où (`menu`,
`panel`, `path` en JSONPath RFC 9535, bibliothèque `python-jsonpath`) et quoi (`insert`, `attributes`,
`replace`, `move`, `remove`) — appliquées dans l'ordre des dépendances, une fois, au premier appel de
`/api/ui/menus`. Le bloc provisoire n'a qu'une opération : insérer l'arbre complet à la racine. Le
chargeur note sur chaque menu et panneau le module qui l'a créé (clé interne `__module__`), ce qui
traduit la forme courte `"panel": "module.id"` en un filtre JSONPath. Pour viser onglets et groupes,
les 47 qui n'avaient pas d'`id` en ont reçu un. En interne, tous les champs de formulaire sont des
objets `{"key": …}` (un filtre sur `key` les trouve tous). **La réponse envoyée à l'interface ne
change pas** : clés internes et `id` des onglets et groupes en sont retirés, et un champ resté sans
propriété reprend sa forme courte. Une rubrique devenue vide (`children: []`) est masquée par le
filtre des droits, ce qui permettra à un module de créer une rubrique que d'autres remplissent.

**Ordre des menus et des tuiles : `sequence`** (depuis le 2026-12-24). Par défaut, des menus voisins gardent l'ordre
des opérations, réglé par `before`/`after` ; quand plusieurs modules remplissent la même rubrique, chacun
doit alors nommer les entrées des autres (Référentiels en était arrivé à des listes `after` de vingt
identifiants, dont certains avaient quitté la rubrique). Une rubrique dont **toutes** les entrées portent
un entier `sequence` les range par ordre croissant, une fois toutes les opérations appliquées
(`UiAssembler.order`, avant la validation) : un module y place son entrée sans connaître les autres.
Mélanger les deux dans une rubrique empêche le démarrage, avec les entrées en cause et leurs modules — un
ordre à moitié déclaré dépendrait encore de celui des modules. Une rubrique sans aucune `sequence` est
inchangée. **La même règle range les tuiles d'un tableau de bord** (§ 28.Q), par la même fonction
(`UiAssembler._sort_by_sequence`) : une seule définition de `sequence` dans les `ui.json`. Entiers
espacés de 10, pour qu'un module puisse s'intercaler.

```json
{"menu": "base_school.ref_staff_root", "insert": [{"id": "ref_inspectors_setting", "title": "Inspecteurs",
  "sequence": 50, "panels": […]}]}
```

Premier emploi : **Paramètres › Référentiels**, rangés en quatre sous-rubriques créées par `base_school`
(Enseignement, Personnels, Postes et moyens, Territoire), chacune remplie par plusieurs modules —
`base_school`, `base_school_french`, `timetable_base`, `timetable_preparation`. Une sous-rubrique qu'aucun
module actif ne remplit est masquée (ci-dessus) : sans le module français, il ne reste que Enseignement
(Disciplines, Niveaux, Modalités de cours), Personnels (Civilités) et Territoire (Pays, Villes, Autres
établissements).

**Rapports.** Le registre (`reports/__init__.py::REGISTRY`) est assemblé, au premier accès, à partir
du paquet `reports` de chaque module : `REPORTS` (ajouter), `HIDE` (masquer), `VALUE_EXTENDERS`
(compléter les données passées au gabarit). Les gabarits sont empilés par
`reports/base.py::LayeredTemplateLoader` : le socle en bas, puis le dossier `reports/` de chaque module.
Dans un gabarit de module, `{% extends "timetable.html" %}` (son propre nom) désigne la version du
dessous, comme `super()`. Un bloc inconnu de la version héritée empêche le démarrage (Jinja l'ignorerait
en silence). Le gabarit d'emploi du temps a reçu des blocs plus fins, sans rien changer au document :
`school_marker`, `page_title`, `hour_header`, `day_header`, `hour_column`, `course_content` — leurs
noms font désormais contrat avec les modules.

**Points d'entrée.** `hooks.py` : `on_startup(app)` et `on_shutdown(app)` (ordre inverse), appelés par
le cycle de vie de l'application ; `pre_install`/`post_install` au lot 2. `routes.py` : un `router`
inclus avec les mêmes dépendances que les routes applicatives, contrôlé par `route_guard`.

**Traductions.** `core/i18n.py::_()` existe dès maintenant : les nouveaux messages s'écrivent
`_("Droit {operation} refusé", operation=…)`. Tant qu'aucune langue n'est ajoutée, il renvoie le texte
français complété.

**Tests.** `backend/tests/test_modules_mechanism.py` : manifeste et ordre, `ModelExtension` sur une base
déclarative isolée (deux extensions empilées, `super()` en méthode d'instance et de classe, les cinq
règles), opérations sur les écrans et leurs erreurs, et un test qui vérifie que tout fichier
définissant un modèle, une extension, un assistant ou un rapport est bien importé. Le module de
démonstration `backend/tests/module_fixtures/demo_extension` étend un modèle (colonne, champ calculé,
contrôle, surcharge de `update`), un écran, un rapport, ajoute une route et un point d'entrée ; il est
chargé dans un processus séparé, la liste des modules étant figée pour un processus.

### C. Faire évoluer les bases existantes (lot 2)

**`ir_modules`** (`core/modules/state.py`) : une table technique par base — nom, version, état
(`installed`, ou `removed` pour un module retiré de la liste, dont la ligne reste pour que son retour
soit une mise à niveau et non une seconde installation). C'est une `Table` SQLAlchemy, pas un modèle :
invisible de l'API générique et des droits.

**Quand.** Au démarrage, pour chaque base de l'instance ; puis à la première requête pour une base
créée, restaurée ou dupliquée ensuite (`database.py::resolve_database`). Le résultat est mémorisé
par processus : une base à jour ne coûte qu'une lecture de `ir_modules`, une seule fois. Une base en
retard est sauvegardée (`db_admin_ops.backup_database`), mise à niveau, et restaurée en cas d'échec :
elle reste alors indisponible (503, `DATABASE_UPGRADE_FAILED`, motif dans les journaux) sans gêner les
autres. Avec `auto_upgrade: false`, une base en retard répond `DATABASE_UPGRADE_REQUIRED` jusqu'à :

```bash
python -m backend.app.core.modules sync --db college-x   # ou --all
```

**Comment** (`core/modules/upgrade.py`). Le plan est calculé avant toute écriture (modules nouveaux,
mis à niveau, inscrits sans installation, retirés), puis appliqué en quatre temps, chaque fois dans
l'ordre des dépendances, dans une seule transaction :

1. `hooks.pre_install(db)` des modules nouveaux, scripts `migrations/vX_Y_Z/pre_*.py` des autres ;
2. ajouts automatiques (`schema.py`) : tables, colonnes, clés étrangères, index manquants — une
   colonne `unique` reçoit un index unique séparé (SQLite refuse `ADD COLUMN … UNIQUE`) ;
   `rebuild_sqlite_table()` est fourni aux scripts qui doivent recréer une table SQLite ;
   `drop_column()` supprime une colonne, clé étrangère comprise : SQLite refuse alors `DROP COLUMN`,
   et la table est recréée d'après sa propre définition, sans la colonne ni sa clause `FOREIGN KEY`
   (`schools.academie_id`, base_school_french 1.4.0) ;
3. données `data/*.json` puis `hooks.post_install(db)` des modules nouveaux ; données suivies
   (`"update": true`) puis scripts `post_*.py` des autres ;
4. droits (`security.py`), puis versions dans `ir_modules`.

Un script de migration expose `migrate(db, installed_version)`. Sont joués ceux des versions
postérieures à la version installée, jusqu'à celle du manifeste incluse, comparées comme des versions
(`packaging`) ; un dossier mal nommé ou plus récent que le manifeste est une erreur. Une base ne
redescend jamais de version.

**Base neuve.** `init_db.init_prod_data()` crée le schéma puis installe tous les modules
(`install_new_database`). Le `post_install` du bloc provisoire est l'ancien contenu d'`init_prod_data`
(`init_db.seed_reference_data`), joué dans le même ordre : les identifiants ne changent pas.

**Bases d'avant les modules** (sans table `ir_modules`, ou table vide : schéma créé hors installation,
comme dans les tests). Elles sont inscrites avec le bloc `timetable_base` en 1.0.0, sans rien rejouer
d'autre que les ajouts automatiques et la reprise des droits. **Modules extraits** : si la base
contient le module d'origine dans une version antérieure à `extracted_from.version`, le module extrait
est inscrit en 1.0.0 sans installation, puis ses migrations suivantes s'appliquent. Chaque extraction
fait donc monter la version de `timetable_base`.

**Données initiales** (`data.py`). `{"model", "key", "update", "records"}` ; références
`{"ref": "<table>", "key": "<valeur>"}` résolues par la clé déclarée pour cette table. Une clé peut
être composée (`"key": ["name", "zip_code"]`, les villes livrées par `base_school_french`), désignée
alors par une liste de valeurs. Une référence vers la nomenclature d'un autre module, dont aucun
fichier du module ne déclare la clé, nomme sa colonne : `{"ref": "ref_countries", "key": "FR",
"field": "code"}`. Fichiers dans l'ordre alphabétique, sauf qu'un fichier passe après ceux du module
dont il désigne les lignes (`ref_cities.json` après `ref_departments.json`). Écriture directe dans la
table, comme les anciennes insertions SQL : une donnée livrée n'a pas d'auteur, certaines
nomenclatures refusent la création par l'API — et les champs calculés par une règle `@constrains`
ne le sont pas : le fichier les porte (`department_id` des villes livrées).

**Droits** (`security.py`, `core/security.json`). Les droits par défaut (tout pour Admin, lecture pour
Consultation, sur chaque objet de chaque module) sont calculés en mémoire, puis complétés par le
`security.json` du socle — objets sensibles fermés à Consultation, domaine des filtres personnels —
et celui de chaque module : `groups` (avec `implies`), `access`, `override` (remplace toutes les
règles déjà rassemblées pour un couple groupe-modèle ; motif obligatoire ; Admin ne se restreint pas ;
deux modules sans lien de dépendance ne remplacent pas la même règle). Chaque ligne porte le `module`
qui l'a livrée — celui qui possède l'objet pour une ligne par défaut —, dans une colonne technique,
jamais publiée (`info={"private": True}`). L'écriture se fait **en place** : une ligne existante
garde son identifiant ; celles d'un administrateur (`module` vide, `is_system_generated` faux) ne sont
jamais touchées. La reprise d'une base d'avant les modules revient à reconnaître ses lignes générées
(`is_system_generated`) par leur groupe et leur modèle, et à leur donner leur `module`.
`init_db.seed_admin_access()`/`seed_readonly_access()` restent, pour les tests, comme calcul limité à
un groupe.

**La liste `modules` d'`instance.yaml`** est désormais obligatoire : sans elle, le serveur refuse de
démarrer et affiche la ligne à ajouter. `instance.example.yaml` et le gabarit Windows listent tous les
modules (un test le vérifie). Pour une installation existante, `install.sh` et le lanceur Windows
appellent `ensure-config` (`instance_file.py`) : la ligne est ajoutée la première fois avec tous les
modules ; ensuite, seul un module extrait d'un module listé est ajouté, une fois, et les vraies
nouveautés sont signalées. `modules_acknowledged` retient ce qui a déjà été proposé, pour ne jamais
remettre un module que l'administrateur a retiré. Le fichier est complété comme du texte : ses
commentaires sont conservés.

**Tests** (`backend/tests/test_modules_upgrade.py`, SQLite et PostgreSQL) : une base d'avant les
modules est inscrite sans réinstallation (un réglage supprimé par l'établissement le reste, les droits
gardent leurs identifiants, une saisie d'administrateur n'est pas touchée) ; avec le module
`module_fixtures/demo_upgrade` : ajout à une base existante (table, colonne unique, données,
`post_install`, groupe impliqué, `access` et `override`), migration 1.0 → 1.1, retrait puis retour sans
réinstallation, et échec d'une migration suivi de la restauration de la base.

### D. Premier module extrait : `timetable_french` (lot 3)

`backend/app/modules/timetable_french/` porte la **remontée vers STS-web** : audit et export
(`models/sts_audit.py`, `models/sts_export.py` et le schéma `models/emp_sts.xsd`, venus de `core/`),
l'assistant « Remonter vers STS-web » (`wizards/sts_export.py`), et les attributs qu'ils lisent,
ajoutés par extension :

| Modèle | Ajouté par `timetable_french` |
|---|---|
| `Subject`, `Division`, `MefService`, `Service`, `Course` | `is_excluded_from_sts` (trois niveaux d'exclusion volontaire) — miroir `Service` ← `MefService`, recopié sur les cours générés |
| `Course` | `election_method_id` et sa relation, `is_in_sts_scope`, `is_exported_to_sts` |
| `Modality`, `RefWeightingCoefficient` | `is_sts_compliant` et sa protection (mêmes contrôles que `StsComplianceMixin`, exposés en `check_create`/`check_update`/`check_delete`) |

Ses écrans (`ui.json`) remettent à leur place le filtre prédéfini des classes, la colonne et les deux
champs du cours, et l'entrée « Remonter vers STS-web » du menu Pré-rentrée. Ses données (`data/`)
livrent les neuf modalités de la nomenclature nationale et la conformité des pondérations ; le bloc
ne fournit plus que la modalité par défaut « CG ».

Trois points d'extension ont été ajoutés au bloc pour l'occasion, sans rien changer à son
comportement : `WizardCourseGeneration._course_vals_from_service()` (valeurs recopiées du service sur
chaque cours généré), `Service._MEF_SERVICE_MIRROR_FIELDS` complétable par une extension, et un filtre
prédéfini vide dans la liste des classes, où le module insère le sien.

`timetable_base` passe en 1.1.0 et `timetable_french` déclare `extracted_from` : une base créée avant
l'extraction l'inscrit sans réinstallation. La synchronisation des droits garde l'identifiant d'une
ligne dont l'objet change de module (ici `wizard_sts_exports`).

**Tests avec et sans le module.** Les tests d'un module vivent dans son dossier `tests/` (ici
`test_sts_export.py`, et le test d'échappement du rapport d'audit, déplacés sans changer leurs
vérifications). `backend/app/modules/conftest.py` ignore les tests des modules que l'instance ne
charge pas. Les fixtures communes sont remontées dans `backend/conftest.py`. `pytest.ini` (à la racine)
fixe la racine des tests et le mode d'import `importlib`, avec les paquets d'espace de noms : sans
cela, pytest importerait les paquets des modules une seconde fois sous un autre nom, ce qui rejouerait
leurs extensions. La suite se lance deux fois :

```bash
backend/.venv/bin/python -m pytest                                          # tous les modules
SKOLASTIX_CONFIG=<instance.yaml listant seulement timetable_base> backend/.venv/bin/python -m pytest
```

Le jeu de démonstration (`init_demo.py`) suppose tous les modules installés.

La CI fait les deux passes à chaque poussée (§ 27.K) : la passe réduite y charge `base_school` et
`timetable_base`. Un fichier de tests dont les données de départ supposent un module (par exemple
`School.uai`, ajouté par `base_school_french`) le déclare par `requires_modules`, au niveau du
fichier (`pytestmark = pytest.mark.requires_modules(...)`, il n'est alors même pas importé) ou du
test.

La suite de tests désactive la mise à niveau automatique (`backend/conftest.py`) : les tests qui
démarrent l'application réelle vérifient les bases du dossier configuré — en développement, celles du
développeur —, et le passage « sans module » les aurait mises à niveau dans un sens, le passage complet
dans l'autre (constaté). Les tests de la mise à niveau tournent dans leurs propres processus.

### E. `base_school_french` : identifiants nationaux, carrière, imports (lot 4)

`backend/app/modules/base_school_french/` regroupe ce dont une application de notes aurait aussi
besoin en France :

- **onze nomenclatures** (académies, modes d'élection, fonctions, supports et types de support,
  diplômes, corps, grades, modalités d'affectation et de service, inspecteurs), leurs fichiers de
  modèles déplacés dans `models/`, avec `StsComplianceMixin` ;
- **les attributs français** des objets communs, ajoutés par extension (voir le plan, § 6.3) :
  `School` (UAI, académie, codes nature et catégorie…), `Subject.code_nomenclature`, `Teacher`
  (EPP et carrière : corps, grade, échelon, poste, dernière inspection — dix relations comprises),
  `Student` (INE, INE BEA, ELENOET, identifiant SIECLE), `Parent`, `Mef.code_national`,
  `election_method_id` sur `MefService`, `Service` (champ miroir) et `StudentSpecialtyChoice`,
  `RefCity.insee_code`, `RefExternalSchool.rne_code` ;
- **les règles de nommage de STS-web** (`models/naming.py`, `models/sts_naming.py`) : contrôles des
  noms de groupes et des codes de classes, et assainissement des noms générés ;
- **les imports SIECLE et STS-web, l'export SIECLE et OMOGEN** (`wizards/`), avec leurs utilitaires
  venus de `core/` (`eleves_*`, `sts_flux`, `ref_lookup`, `zip_xml`, schéma XSD) ;
- **les valeurs** des nomenclatures nationales (`data/*.json`) : civilités, régimes, responsables
  légaux, dispositifs d'accompagnement, niveaux, diplômes, corps, grades, modalités, fonctions,
  supports, modes d'élection — mêmes lignes, même ordre que l'ancien `init_db.py`.
  S'y ajoutent en 1.3.0 la liste des académies (`ref_academies.json`, codes BCN, `"update": true`),
  jusque-là créées une à une par l'import STS-web, et en 1.4.0 les départements avec leur académie
  (`ref_departments.json`) et les villes que leur code postal place dans un autre département
  (`ref_cities.json`) — voir spec.md, cas particulier `RefDepartement`.

**Codes nationaux obligatoires.** `School.uai`, `Subject.code_nomenclature` et `Mef.code_national`
deviennent facultatifs en base — le module doit pouvoir être retiré — et restent obligatoires :
une règle `@constrains` du module les exige, et `info={"required": True}` les publie dans le schéma
exactement comme une colonne obligatoire (même astérisque, pas de bouton d'effacement). Les bases
existantes passent par la migration `timetable_base/migrations/v1_2_0` :
`schema.relax_not_null()` fait un `DROP NOT NULL` sur PostgreSQL et, sur SQLite, recrée la table à
partir de sa propre définition (`sqlite_master`) — et non des modèles chargés, pour ne perdre aucune
colonne d'un module absent.

`schema.set_foreign_key_ondelete()` suit le même principe pour la règle `ON DELETE` d'une clé
étrangère : contrainte supprimée puis recréée sous son nom sur PostgreSQL, table recréée depuis
`sqlite_master` sur SQLite. Première utilisation : `base_school/migrations/v1_5_0` (élève sans
classe, spec.md §6ter), où `students.division_id` devient facultatif et passe de `CASCADE` à
`SET NULL` — supprimer une classe rend ses élèves « sans classe » au lieu de les supprimer.
Le changement de classe clôt les rattachements de l'élève aux parties de l'ancienne classe
(`Student._close_class_part_links_outside_division`, une cascade en mode système comme toute
contrainte).

**Points d'extension ajoutés au bloc**, sans effet sur son comportement :
`Group._sanitize_generated_name()` (préfixe d'un nom de groupe généré),
`WizardStsImport._programme_entry()` (valeurs tirées d'un programme du flux ; `timetable_french`
y ajoute l'horaire hebdomadaire, arrondi au pas de la grille), et l'`info` des relations à liste
intégrée (`Mef.mef_services`, `Student.specialty_choices`), où le module réinsère sa colonne
« Modalité d'élection » (`models/inline_columns.py`). Écrans : les champs français de la fiche
enseignant (dont l'onglet « Dossier administratif » entier), la colonne du détail des services, les
quatre assistants et les onze nomenclatures du menu reprennent leur place (`ui.json`, généré à
partir des positions d'origine). Les champs ajoutés par un module peuvent désormais se placer après
le champ d'un module chargé plus tard (`ordered_names`).

`timetable_base` passe en 1.2.0 ; `timetable_french` dépend désormais de `base_school_french`.

**Renommage de `RefLevel` en `RefTeacherRank`** (version 1.1.0 du module) : table
`ref_teacher_ranks`, `Teacher.rank_id`, `rank_entry_date` et la relation `rank`. Le script
`migrations/v1_1_0/pre_rename_ref_levels.py` renomme la table (en retirant les anciens index, recréés
sous leur nouveau nom par les ajouts automatiques), les colonnes, les lignes de droits et les filtres
enregistrés ; il est joué avant les ajouts automatiques et testé sur une base à l'ancien schéma
(SQLite, PostgreSQL). Le menu garde son identifiant, donc l'adresse de la page ; les libellés ne
changent pas. Les lignes de droits par défaut étant créées dans l'ordre des noms techniques, celle de
cet objet change de rang dans une base neuve.

**Garde-fou.** Un module que l'instance ne charge pas ne peut plus appliquer ses extensions, même si
son code est importé par erreur (`extension.ALLOWED_MODULES`) : constaté avec un test qui importait
le flux STS dans le passage « sans module ».

**Tests.** Les tests des imports, de l'export SIECLE et du flux STS ont rejoint le module, avec leurs
fichiers XML d'exemple. Vingt fichiers de `backend/tests/` construisent leurs données avec des codes
nationaux : ils portent le marqueur `requires_modules("base_school_french")` et sont ignorés sans ce
module (238 tests passent alors, 749 sont ignorés). Scinder ces données de départ fait partie du
lot 8.

### F. `timetable_preparation` : préparation de la rentrée (lot 5)

`backend/app/modules/timetable_preparation/` regroupe tout ce qui prépare la rentrée avant le
placement des cours :

- **dix-sept objets** déplacés : répartitions et alignements des services
  (`models/service_planning.py`, avec les fonctions de synchronisation qui les entretiennent),
  budgets et synthèse TRMD, lignes de volumes annexes des enseignants (ARA, ARE, missions, autres
  établissements — `models/teacher.py`), préférences par niveau, pondérations par intervenant,
  configurations des groupes de spécialité, contraintes de regroupement des élèves, et cinq
  nomenclatures (ARA, ARE, missions Pacte et particulières, pondérations) ;
- **les attributs** des objets communs, par extension : durées, effectif réduit, pondération,
  alignement et verrouillage des enseignants de `Service` (et ses actions « Aligner » /
  « Désaligner »), durées et pondération de `MefService`, plafond HSA, support temporaire,
  incompatibilités et les neuf totaux d'heures de `Teacher`, durée de `TeacherDiscipline`, mission
  et pondérations de `Course`, critères de répartition de `Student`, `Subject.is_etp`,
  `Discipline.trmd_budgets`, et la création des préférences par niveau avec chaque `RefGrade` ;
- **les assistants** de génération des cours, d'affectation des enseignants (et son solveur à flot
  de coût minimal, venu de `solver/`), de création des groupes de spécialité et de répartition des
  élèves ;
- **les écrans** : les cinq tableaux des services, le TRMD, les groupes de spécialité, les
  regroupements d'élèves, les quatre assistants, cinq nomenclatures, et les champs de la fiche
  enseignant (dont l'onglet « Préférences d'affectation ») et du cours.

**Points d'extension ajoutés au bloc**, sans effet sur son comportement :
`MefService._mirror_vals_for_services()` (valeurs répercutées sur les services d'un gabarit), et la
liste intégrée des matières d'une MEF, où le module réinsère ses colonnes
(`models/inline_columns.py`).

**Douze colonnes obligatoires** passées dans le module reçoivent une valeur par défaut en base,
identique à leur défaut applicatif (plan, § 6.2) : on peut encore créer services, gabarits,
enseignants et matières sans le module. Migration des bases existantes :
`timetable_base/migrations/v1_3_0` (`schema.set_server_default()`, même principe que
`relax_not_null()`). `timetable_base` passe en 1.3.0 ; `timetable_french` dépend désormais de
`timetable_preparation` et de `base_school_french`, comme prévu au plan.

**Ancres de repli.** Quand l'ordre d'origine mêle les éléments de plusieurs modules facultatifs, une
place peut désigner une liste d'ancres, la première présente l'emportant : `info={"after": [...]}`
pour un champ, `"after": [...]` / `"before": [...]` dans `ui.json` (à défaut, en fin ou en tête). Les
menus insérés par les modules désignent ainsi tous leurs prédécesseurs d'origine, du plus proche au
plus lointain : l'ordre d'origine se reconstitue quel que soit le jeu de modules. Une colonne française
d'un écran de préparation est insérée par `timetable_french`, qui dépend des deux. Un test démarre
chaque combinaison valide de modules (`test_every_valid_module_combination_starts`).

**Compatibilité.** `backend.app.core.models` retrouve, à la demande, une classe déplacée dans un module
chargé (`from backend.app.core.models import RefWeightingCoefficient` continue de fonctionner, PEP 562).

**Tests.** Six fichiers de tests propres à la préparation ont rejoint le module. Un fichier dont le
marqueur de niveau module `requires_modules` n'est pas satisfait n'est même pas importé (ses imports
peuvent viser les classes de ces modules). Sans les modules extraits, 245 tests passent ; avec tous,
1201.

### G. Frontend : modules miroirs (lot 6)

Un module qui a ses propres composants graphiques fournit un dossier miroir
`frontend/src/modules/<nom>/index.ts`, du même nom que son module backend, qui déclare ses panneaux
et ses widgets (voir `frontend/src/modules/registry.ts`). Vite découvre seul ces dossiers
(`import.meta.glob('./*/index.ts')`) : ajouter un module revient à ajouter son dossier. Chaque module
forme un fichier séparé, téléchargé seulement si le serveur l'annonce comme chargé.

- **Annonce par le serveur** : `GET /api/ui/modules` (route technique, hors du schéma publié) liste les
  modules chargés et leurs `frontend_depends`. Au démarrage, `App.vue` active les modules annoncés
  (`activateModules`) et signale par une notification tout dossier frontend attendu mais absent de
  l'interface compilée (`missingFrontendModules`).
- **Panneaux** : `App.vue` délègue à `components/ModulePanel.vue` tout panneau dont il ne connaît pas
  le composant ; les panneaux existants ne changent pas. Un module ajoute donc un type de panneau
  sans toucher `App.vue`.
- **Widgets** : `components/widgets/registry.ts::getWidgetForContext` cherche dans le registre des
  modules un widget qu'il ne connaît pas.
- **Couches** (`overlays`, lot 7) : composants sans propriétés, montés en permanence à la racine
  d'App.vue (ex. : la progression d'un calcul). Ils lisent l'état de leur module et l'hôte
  (`getAppHost()`).
- **Branchements** (`setup(host)`, lot 7) : appelé une fois à l'activation, avec l'hôte
  (`AppHost` : indicateur `loading`, rechargement des données, notifications), il renvoie des
  branchements (`AppHooks`, tous facultatifs) qu'App.vue appelle à des moments précis : démarrage,
  remplacement d'un RPC d'assistant, traitement lancé en arrière-plan, aide au placement, score et
  message après une modification à la main, cours déplacé, données changées ; depuis le lot 8 aussi
  rechargement des données du module, ressource modifiée, changement de feuille, impact d'une
  suppression (confirmé dans la boîte d'App.vue, puis appliqué) et options des champs horaires ; et
  le placement automatique d'une sélection de cours (`placeCourses(courseIds, { origin, softFreeze,
  silent })`, fourni par `timetable_solver` : sans `silent`, l'assistant de placement s'ouvre sur la
  sélection par `triggerAction` ; avec `silent`, le calcul part sans assistant, dans le mode
  d'exécution courant, par le même chemin que l'assistant — `rpcOverride`, sinon le RPC puis
  `backgroundJobStarted`). Sans module qui les fournit, l'application fait sans. App.vue active les modules **avant** le premier
  chargement des données, dont le score dépend. L'hôte prête aussi le cache des requêtes, les
  établissements et types de période, et la sélection en cours (ressource, lignes, enregistrement,
  feuille).
- **Pages** (`pages`, lot 8) : panneaux qui occupent toute leur page (la grille). Leur feuille n'est pas
  un écran générique de liste et de formulaire ; App.vue recharge les données des modules quand on y
  revient.

Activer ou désactiver un module livré ne demande jamais de recompiler l'interface, compilée avec les
composants de tous les modules livrés. Un module tiers avec ses propres composants graphiques
demanderait une recompilation (hors périmètre, plan § 5.10).

Tests : `frontend/src/modules/registry.test.ts` (un panneau de module, déclaré par un faux module,
s'affiche dans l'hôte générique ; un module non annoncé n'est jamais chargé ; dossiers manquants
signalés). La comparaison à la référence normalise désormais la console du navigateur (messages
distincts, sans les traces de pile, dont les noms de fichiers changent à chaque compilation).

### H. `timetable_solver` : le calcul automatique (lot 7)

`backend/app/modules/timetable_solver/` porte tout le calcul automatique de l'emploi du temps :

- **les moteurs** (`models/`, venu de `backend/app/solver/`) : orchestration, SolverForge et son
  espace de travail Rust (`models/solverforge_engine/rust/`, dossier de compilation compris),
  Timefold (`models/timefold_engine/`, importé seulement s'il est choisi). Aucun modèle de données :
  rien n'y est importé au chargement du module, chaque fichier l'est à l'usage. Le déplacement
  touche les scripts qui en connaissent le chemin (`build_solverforge.sh`, `install.sh`, paquet
  Windows) ; le binaire WebAssembly compilé depuis le nouvel emplacement est identique, octet pour
  octet ;
- **les trois assistants** (placement des cours, attribution des salles, optimisation —
  `wizards/`) et leurs entrées de menu ;
- **les routes du calcul** — `timetable_routes.py` (`/api/timetable/status`, `score`,
  `courses/{id}/heatmap`, `stop`) et `solver_routes.py` (`/api/solver/*`, calcul dans le
  navigateur), mêmes adresses et mêmes noms de fonctions, donc même schéma publié ;
- **ses points d'entrée** (`hooks.py`) : contrôle de cohérence du moteur et du mode d'exécution au
  démarrage, arrêt propre des calculs en cours à l'arrêt (appelé dans un thread) ;
- **ses réglages** (`models/config.py`), section `timetable_solver:` d'`instance.yaml` ;
- **sa partie frontend**, `frontend/src/modules/timetable_solver/`.

**Réglages d'instance d'un module** (`core/modules/instance_config.py`, plan § 5.12). Un module
décrit ses réglages par un modèle pydantic et les lit avec `module_config(nom, Modèle, legacy)`.
`Settings` garde les clés qu'il ne connaît pas (`extra="allow"`, aussi dans `server:`) : la section
du module y est relue. Priorité, de la plus forte à la plus faible : variable d'environnement
`TIMETABLE_SOLVER__<RÉGLAGE>`, variable d'environnement de l'ancien nom, section du module,
ancien nom dans `instance.yaml`, valeur par défaut. Une clé inconnue dans la section est refusée
au démarrage (`extra="forbid"`). Le socle ne connaît plus aucun réglage du calcul.

| Réglage (`timetable_solver:`) | Ancien nom, toujours lu | Défaut |
|---|---|---|
| `engine` | `SOLVER_ENGINE` | `solverforge` |
| `execution_mode` | `SOLVER_EXECUTION_MODE` | `client` |
| `time_limit_seconds`, `unimproved_time_limit_seconds` | `SOLVER_TIME_LIMIT_SECONDS`, `SOLVER_UNIMPROVED_TIME_LIMIT_SECONDS` | 300, 10 |
| `course_placement_ceiling_seconds` | `SOLVER_COURSE_PLACEMENT_CEILING_SECONDS` | 300 |
| `optimize_max_compute_ceiling_seconds`, `optimize_default_max_compute_seconds`, `optimize_default_max_no_progress_seconds` | `SOLVER_OPTIMIZE_…` | 43200, 3600, 900 |
| `max_concurrent_solves` | `SOLVER_MAX_CONCURRENT_SOLVES` | nombre de cœurs |
| `jvm_max_heap_mb` | `SOLVER_JVM_MAX_HEAP_MB` | 2048 |
| `shutdown_timeout_seconds` | `server.shutdown_solver_timeout_seconds` | 60 |

**Partie frontend.** Le module frontend contient la couche de progression
(`SolverProgressOverlay.vue`), le suivi d'une résolution serveur (sondage de `/status`), le calcul
dans le navigateur (`useClientSolve.ts`, `workers/`, binaire `wasm-solver/pkg/`), l'aide au
placement et le score du mode client (`useLocalHeatmap.ts`, § 26.I), le score et les alertes après
une modification à la main (`scoreDetail.ts`, `scoreComparison.ts`), et ses appels à l'API
(`api.ts`). Il se branche sur l'application par les
deux points d'extension ajoutés au registre (§ 28.G) : une couche (`overlays`) et des
branchements (`setup`, voir `solver.ts`). App.vue n'en connaît plus rien ; la grille non plus,
qui reçoit seulement une fonction d'aide au placement et l'indication qu'un score existe.

**Sans le module**, on place les cours à la main : aucun menu de calcul, aucune requête vers les
routes du calcul, pas de score ni d'interrupteur « Placement assisté » sur la grille (vérifié
dans le navigateur, avec une copie de base). Avec le module, rien ne change (comparaison à la
référence, captures d'écran comprises).

`timetable_base` est passé en 1.4.0 (extraction). Tests : `test_solver.py`,
`test_rules_enforced_by_both_engines.py` et `test_solver_config.py` (réglages : anciens noms,
priorités, clé inconnue ; cohérence au démarrage) sont dans le module ; les tests des routes du
calcul restés ailleurs portent le marqueur `requires_modules("timetable_solver")` et n'importent
le code du module qu'à l'intérieur des tests (importer son paquet chargerait ses assistants même
sans lui). `pytest.ini` ne parcourt ni le code Rust ni les scripts manuels du hook Java
(`norecursedirs`).

### I. Paramètres système déclarés par les modules (fin du lot 4)

`SystemSetting` (`models/system_setting.py`) reste un objet du socle — sa table, son écran, la lecture
et l'écriture d'une valeur, le refus d'une clé que personne n'a déclarée (`@constrains`) — mais ne
connaît plus aucune clé métier. Chaque module déclare les siennes :

```python
declare_setting("SIECLE_GROUP_EXPORT_SEQ", "Dernier envoi SIECLE des élèves et groupes", read_only=True, after=["SCHOOL_YEAR"], section="import_export")
```

- **le bloc** (`modules/timetable_base/models/system_settings.py`) : grille horaire, nommage des
  parties de classe et des groupes, année scolaire, avec leurs contrôles (jour de la semaine, année,
  récréations, changement du pas horaire et ses effets sur les cours placés, suppression interdite,
  invalidation du cache de la grille) — par extension de `SystemSetting` ;
- **`timetable_preparation`** : la mutualisation de l'effectif réduit ;
- **`base_school_french`** : le compteur d'envois SIECLE et ses méthodes.

Ce qui est publié est calculé à partir des déclarations, dans l'ordre que fixent leurs places (même
mécanisme que les champs, `ordered_names`) : la liste des clés et leurs libellés, `requiredExpr` et
`readOnlyExpr`. La colonne `key` devient un simple texte en base (même longueur, `VARCHAR(49)`) ; le
schéma la publie toujours comme l'énumération `SystemSettingKey` des clés déclarées
(`info={"python_type": …}`, lu par `generic.py`). Une valeur d'un module retiré reste en base.
**Type de saisie déclaré** (`declare_setting(..., value_type="boolean" | "number" | "select" |
"time" | "json", options=[{value, label}], min=, max=, unit=)`, « text » par défaut). Le socle
contrôle la valeur à l'écriture (`_validate_value_for_key` de base : `true` / `false`, entier
positif dans ses bornes, heure de la journée en minutes après minuit, texte JSON, valeur parmi les
options ; une valeur vide reste l'affaire de `required`). Un module ajoute donc un paramètre sans
toucher le frontend.

**Page de réglages** (2026-12-28, [archive/proposition_parametres_systeme.md](archive/proposition_parametres_systeme.md),
proposition E). L'écran **Paramètres › Réglages** (`system_settings_setting`, identifiant gardé :
l'encart du solveur et l'assistant IA y renvoient) n'est plus une liste de la table, mais une fiche :

- **Rubriques déclarées** : `declare_setting_section(id, libellé, sequence=)` — chaque module déclare
  les siennes, rangées par `sequence` (année scolaire 10, grille horaire 20, nommage des parties de
  classe 30 et des groupes 40, demi-pension et sites 50, pré-rentrée 60, import et export 80,
  assistant IA 90, administration 100). `declare_setting(..., section=, help=, default=,
  placeholder=)` range le paramètre, lui donne son aide et sa valeur par défaut (texte stocké, lue
  quand la ligne manque). Le libellé redevient court : le préfixe « [Grille horaire] : » est la
  rubrique. `display_name` d'une ligne reste « Rubrique : libellé ».
- **Ressource virtuelle** `system_settings_form` (`SystemSettingsForm`, `TransientModel`, même
  fichier) : un enregistrement unique (`id` 1) dont chaque paramètre déclaré est un champ. Ses
  `_fields` et `_field_info` sont recalculés à chaque déclaration (les modules déclarent à l'import,
  avant la construction du schéma) : libellé, aide, type (`clock_time` pour une heure, résumé pour un
  JSON, widget `secret` pour un secret), `unitLabel`, `min`/`max`, obligatoire, lecture seule, et
  `formGroup` (libellé de la rubrique, traduit comme tout texte affiché, `DISPLAY_KEYS`). Chaque
  champ est inscrit au nom du module qui le déclare (`_FIELD_OWNERS`) : un module désactivé dans une
  base n'y publie ni n'écrit ses paramètres (`activation.py`), sans code propre.
- **Lecture** : valeurs de la table, typées (booléen, entier, objet JSON), ou valeur par défaut ;
  secrets masqués (`_api_masked_values`, comme la table). **Écriture** : seuls les paramètres
  modifiés, chacun par `SystemSetting.update` (ou `create` si la ligne manque) avec les contrôles des
  modules, dans la transaction de la requête — une erreur n'en enregistre aucun. Le message d'erreur
  nomme le paramètre par son libellé, pas par sa clé. Un paramètre en lecture seule, ou JSON, n'est
  jamais écrit par ce chemin. Droits : ceux de `system_settings` s'appliquent à chaque écriture ;
  le Gestionnaire lit la page, sans écrire (`core/security.json`).
- **Écran** : panneau générique `SingleRecordForm.vue` (`resourceKey`, `recordId`, `invalidates`) —
  la fiche d'un enregistrement unique, sans liste. Sans `formConfig.fields`, la disposition se déduit
  des `formGroup` des champs (un groupe titré par rubrique). Après enregistrement, `resource:mutated`
  part pour la ressource et pour celles d'`invalidates` (`system_settings`, que relisent la grille
  horaire et l'assistant). Options génériques de `GenericForm` employées ici :
  `formConfig.outline` (sommaire des groupes titrés du premier niveau, défilement jusqu'au groupe,
  nombre de champs modifiés) et `formConfig.showModifiedBadges` (badge « Modifié » d'une fiche
  ordinaire). Leur référence est l'état enregistré de la fiche (`pristineValues`) :
  `initialModelValue`, qui sert à l'édition groupée, suit la saisie dans une fiche reliée par
  `v-model`. `JsonSummaryField` accepte un `unitLabel` (« 20 séquences »), `ClockTimeField` prend le
  cadre des champs dans une fiche, l'API frontend gagne `fetchGenericItem`, et la route de mise à
  jour ne recharge (`db.refresh`) qu'un objet réellement en base.
- **Supprimé** : le widget `SystemSettingValueField.vue`, qui choisissait la saisie ligne par ligne
  dans une liste, et la liste brute elle-même. La partie secrète est devenue le widget générique
  `secret` (`SecretField.vue`).

Tests : `backend/tests/test_settings_form.py`, `test_secret_settings.py`, `test_half_board.py`
(types publiés) ; `GenericForm.outline.test.ts`, `SingleRecordForm.test.ts`, `SecretField.test.ts`.

**Paramètres secrets** (`declare_setting(..., secret=True)`, ex. une clé d'API) : la valeur ne quitte
jamais le serveur en clair. Aucune clé livrée ne l'utilise encore ; le premier usage prévu est la clé
d'accès au LLM ([archive/reflexion_integration_llm.md](archive/reflexion_integration_llm.md) § 5).

- **Lecture** : l'API générique renvoie un masque (`mask_secret_value` : vide si aucune valeur,
  `••••` et les 4 derniers caractères à partir de 16 caractères, `••••••••` en deçà). Le
  mécanisme est générique : `sqla_to_dict` applique le `_api_masked_values()` de tout objet qui en
  déclare un, et `make_update_endpoint` retire d'une écriture un champ renvoyé égal à son masque
  (le client n'a jamais eu la vraie valeur : « inchangé »), avant que le modèle et ses extensions ne
  le voient. Une valeur vide efface le secret.
- **Filtre** : un filtre sur `value` ne trouve jamais une ligne secrète
  (`SystemSetting._apply_domain`), sans quoi on pourrait deviner la valeur par essais successifs.
- **Clé** : celle d'un paramètre secret ne peut pas être changée (la valeur deviendrait lisible sous
  une autre clé).
- **Code serveur** : `get_system_setting_value` lit la valeur en clair.
- **Écran** : un paramètre secret est publié dans la page de réglages avec le widget `secret`
  (`SecretField.vue`) : saisie masquée, vide, avec le masque enregistré en indication, un œil pour
  relire la saisie en cours et un bouton « Effacer ».
- **Droits** : rien de propre aux secrets. Comme tout objet du socle, `system_settings` n'est
  modifiable que par le groupe Admin ; Consultation lit, et ne voit donc que le masque.

Tests : `backend/tests/test_secret_settings.py`.

### J. Lot 8 : un socle sans métier, puis `base_school` et `timetable_base`

Avant de séparer `base_school` et `timetable_base`, le socle cesse de connaître le métier :

- **valeurs magiques des domaines de droits** : `core/access_control.py` ne connaît plus que
  `user.id` et `user.group_ids` ; `register_magic_value()` permet à un module d'ajouter les siennes.
  Le bloc déclare `user.teacher.id`, `user.student.id`, `user.non_teaching_staff.id`,
  `user.parent.id` (`modules/timetable_base/models/user_accounts.py`) ;
- **comptes et personnes** : les relations `User.teacher` / `non_teaching_staff` / `student` /
  `parent` sont ajoutées par extension depuis le même fichier, et `HasUserAccount` trouve les
  modèles-personnes parmi ses propres sous-classes au lieu d'une liste écrite en dur ;
- **exceptions métier** : `core/error_handlers.py` ne connaît plus `CompositionError` ; chaque paquet
  de module peut déclarer `HTTP_EXCEPTIONS = [(Exception, statut), …]` ;
- **données initiales** : le contenu de base d'une base neuve (réglages, grille, modalité « CG »,
  pondérations) est passé de `core/init_db.py` au `post_install` du bloc
  (`modules/timetable_base/hooks.py`) ; `init_db.py` ne fait plus que créer le schéma, installer les
  modules et poser les droits.

`backend/tests/test_architecture.py` fige les règles de dépendance, en analysant le code (imports
placés dans des fonctions compris) : le socle n'importe aucun module ni aucun modèle métier (sauf le
jeu de démonstration, script hors ligne, justifié par écrit) ; le code du bloc n'importe aucun module
extrait, ni le code des moteurs (réservé à `timetable_solver`) ; un module n'importe que lui-même et
ses dépendances.

**La séparation (lot 8).** Le bloc est scindé en deux modules, et chaque fichier a rejoint le sien :

| Module | Contenu | Dépend de |
|---|---|---|
| `base_school` (« Établissement ») | Établissements, disciplines, matières et familles, enseignants, personnels, élèves et responsables, classes, partitions, parties de classe (et leurs liens) et groupes, MEF, services, périodes, vacances, nomenclatures générales ; personnes rattachées aux comptes (`user_accounts.py`) ; année scolaire et nommage des parties de classe et des groupes (`settings.py`) | — |
| `timetable_base` (« Emploi du temps ») | Cours, créneaux et grille horaire (et son assistant, `wizards/grid_settings.py`), salles et sites, matériels, alternances, calendrier des semaines, modalités, vœux, contraintes, composition des cours, placement à la main (`timetable_routes.py`, routes `/api/timetable/*`), rapports « emploi du temps » et « liste des cours » (`reports/`, gabarits compris) | `base_school` |

`backend/app/core/models/` ne garde que le socle (`base.py`, comptes, droits, filtres, paramètres système) ;
`backend/app/core/reports/` ne garde que le moteur et la mise en page commune (`layout.html`, `base.css`).
`base_school_french` dépend désormais du seul `base_school`, comme prévu au plan.

**Ce que `timetable_base` ajoute aux objets de `base_school`** (extensions, `timetable_base/models/`) :
les cours de l'enseignant, de la classe, du groupe, de la matière, de la famille et du personnel ; la
matière et la salle préférées de l'enseignant, la salle préférée de la classe ; leurs limites horaires
(champs tirés de `ResourceConstraint`) ; le poids pédagogique de la matière et les limites de
l'établissement ; l'action « Imprimer l'emploi du temps » ; le refus de supprimer une partie de classe
utilisée par un cours et l'exclusion de son nettoyage automatique (`ClassPart._is_in_use`, point
d'extension de `base_school`).

**Place « avant ».** Le premier champ d'un genre (ex. : `course_ids`, première liste de l'enseignant)
n'a aucun champ derrière lequel se placer : une extension peut désormais déclarer
`info={"before": "<champ>"}` à la place de `after` (`core/modules/extension.py::field_place`).

**Écart au plan.** `ClassPartLink` (liens entre parties de classe) reste dans `base_school` : chaque
partie de classe le crée à sa création, et les groupes s'en servent ; le plan le plaçait dans
`timetable_base`.

**Paramètres et données initiales.** `base_school` déclare l'année scolaire et le nommage, placés
derrière les paramètres de la grille (ancre de repli) : la liste reste dans l'ordre d'avant. Les
valeurs d'une base neuve sont posées par `base_school/hooks.py::seed_school_settings`, appelé par le
`post_install` de `timetable_base` à leur place d'avant (mêmes identifiants), ou par celui de
`base_school` quand `timetable_base` n'est pas chargé.

**Bases existantes.** `timetable_base` passe en 1.5.0 et `base_school` est inscrit sans installation
(module extrait). Le script `timetable_base/migrations/v1_5_0` donne à `subjects.pedagogic_weight`,
obligatoire, une valeur par défaut en base (même principe qu'en 1.3.0).

**Menus.** `base_school` crée la rubrique « Établissement » (`school_root` : classes, groupes,
enseignants, personnels, matières, MEF, élèves) et « Paramètres » (comptes, paramètres système,
établissements, disciplines, périodes, référentiels généraux). `timetable_base` crée « Emploi du
temps » et y **déplace** classes, groupes, enseignants, personnels et matières (`move`), en leur
ajoutant les onglets « Vœux et contraintes », ainsi que la grille horaire et trois référentiels dans
« Paramètres ». `timetable_preparation` crée « Pré-rentrée » et y déplace MEF et élèves ;
`base_school_french` met ses imports dans « Établissement », d'où `timetable_french` les ramène dans
« Pré-rentrée ». Avec tous les modules, « Établissement » est vide, donc masqué : le menu est identique à
celui d'avant (comparaison à la référence). Avec `base_school` seul : « Établissement » et
« Paramètres ».

**Interface : module frontend `timetable_base`** (`frontend/src/modules/timetable_base/`). La grille
d'emploi du temps et la saisie des vœux ont quitté `App.vue` (environ 440 lignes) : panneaux
`TimetableGrid` et `PreferenceGrid` (mêmes noms dans `ui.json`, rendus par `ModulePanel`), Fiche T en
couche (`overlays`), état et placement à la main dans `timetable.ts` (cours, créneaux, ressources,
filtres, sélection, score, déplacer, retirer, verrouiller, réinitialiser), listes propres à la grille
chargées pendant son affichage (`useTimetableLists.ts`), composants dans `components/`. `App.vue` ne
connaît plus l'emploi du temps : il appelle les branchements du module (rechargement, ressource
modifiée, changement de feuille, impact d'une suppression, options des champs horaires) et lui prête,
par l'hôte, son cache de requêtes, les établissements et types de période, et la sélection en cours
dans les écrans génériques. Sans le module (`base_school` seul), rien de l'emploi du temps n'est
téléchargé ni appelé. La page d'accueil est la première feuille du menu ; l'assistant de grille horaire
n'est lancé d'office que si son menu existe.

**Tests.** La suite se lance avec `base_school` seul (252 tests), avec `base_school` et
`timetable_base`, puis avec tous les modules. Les données de départ des tests qui ne dépendent pas de
l'emploi du temps ne posent le pas horaire que si `timetable_base` est chargé
(`db_test_utils.seed_standard_timeslot_duration`) ; les tests qui prennent les cours pour exemple sont
marqués `requires_modules("timetable_base")`. Le test des combinaisons de modules vérifie aussi les
rubriques du menu, `base_school` seul compris.

### K. Relecture du mécanisme (17 décembre 2026)

Une relecture indépendante a trouvé, et ces défauts ont été corrigés avec un test chacun :

- **blocage du serveur si une mise à niveau échoue** : le verrou des états de base n'était pas
  réentrant, or la restauration qui suit un échec reprend ce verrou (`forget`). Verrou réentrant ;
  test par le chemin du serveur (`ensure_database_ready`) ;
- la **sauvegarde** d'une base était supprimée même si sa restauration échouait : elle est désormais
  conservée (et signalée dans les journaux) ;
- avec `auto_upgrade: false`, l'état « à mettre à niveau » restait mémorisé après un `sync` lancé dans
  un autre processus : il n'est plus mémorisé ;
- une **base neuve dont l'installation échoue** voit son schéma retiré, au lieu de passer ensuite
  pour une base d'avant les modules sans ses données initiales ;
- `remove`/`move` sur plusieurs cibles (`"multiple": true`) visaient les mauvais éléments après la
  première suppression : les cibles sont traitées de la dernière à la première ;
- `ensure-config` corrompait une liste `modules` écrite en ligne (`[a, b]`) ou non indentée ;
- `rebuild_sqlite_table` faisait réécrire par SQLite les clés étrangères des autres tables vers la
  table temporaire : ordre sûr (nouvelle table, copie, suppression, renommage) ;
- règle 5 étendue aux attributs ordinaires (une méthode ne peut pas remplacer une colonne) ; une
  place `after` doit désigner un champ du même genre (colonne, champ calculé, liste).

`core/time_utils.py` (pas horaire, jours de la semaine) a rejoint le bloc
(`modules/timetable_base/models/time_utils.py`) : aucun fichier du socle ne s'en servait.

### L. Traductions (lot 9, puis catalogues séparés)

**Principe.** Le texte **français sert de clé** : tant qu'une langue n'est pas choisie, rien ne
change. Les traductions sont dans des fichiers `.po` (format gettext, ouverts par Poedit ou Weblate),
**un par module, là où il se trouve**, et **séparés entre serveur et interface** (chantier
[archive/plan_traductions.md](archive/plan_traductions.md)) :

| Côté | Fichiers | Relevé par | Utilisé par |
|---|---|---|---|
| Serveur, socle | `backend/app/core/i18n/<langue>.po` | Babel | `core/i18n` |
| Serveur, module | `backend/app/modules/<module>/i18n/<langue>.po` | Babel + nos extracteurs | `core/i18n` |
| Interface, commun | `frontend/src/i18n/<langue>.po` | `vue-gettext-extract` | vue3-gettext |
| Interface, module | `frontend/src/modules/<module>/i18n/<langue>.po` | `vue-gettext-extract` | vue3-gettext, chargé à l'activation du module |

Le serveur ne contient, ne relève ni ne sert aucun texte de l'interface : il ne lui fournit que la
**langue** de l'utilisateur. Un texte présent des deux côtés (« Enregistrer ») est traduit dans chacun.
Chaque côté utilise l'outil gettext standard de son écosystème : **Babel** (serveur) et
**vue3-gettext** (interface). Langues proposées : `core/i18n::LANGUAGES` (français, anglais).

**Langue de chaque requête.** `User.language` (colonne du socle, vide = langue de l'instance,
`language:` d'`instance.yaml`, `fr` par défaut). Elle est `private` : l'API générique ne la lit ni ne
l'écrit ; l'utilisateur la choisit depuis le menu de son compte (`PUT /api/ui/preferences`, limitée à
ce champ de son propre compte, même contournement étroit du moteur de droits que le changement de
mot de passe). `LanguageMiddleware` ouvre la langue de la requête d'après le navigateur
(`Accept-Language`) ; `current_db_user` la remplace par celle du compte. Le code métier n'a rien à
transmettre : `_()` la lit (objet mutable dans un `ContextVar`, que les dépendances synchrones,
exécutées dans un fil de travail, peuvent modifier). La colonne est ajoutée aux bases existantes par
la montée de `base_school` en 1.1.0.

**Écrire un texte traduisible.**

| Où | Comment | Pourquoi |
|---|---|---|
| Serveur, code exécuté pendant une requête | `_("Droit « {operation} » refusé sur {tablename}.", operation=…, tablename=…)` | Traduit tout de suite, dans la langue de l'utilisateur. Jamais de f-string (un texte complété ne se traduit plus) |
| Serveur, texte évalué au chargement (libellés `info={"label": …}`, `__actions__`, `declare_setting`, constantes) | `N_("Libellé")` | Évalué une fois, au démarrage, sans utilisateur : marqué pour le relevé, traduit à l'affichage (`_lt` chez Odoo, `gettext_lazy` chez Django) |
| Serveur, message fixe d'exception | `raise ValueError(_("Texte."))` | |
| Serveur, pluriel | `ngettext("{count} cours", "{count} cours", n, count=n)` | Forme choisie selon la règle de la langue (en-tête du `.po`) ; sans traduction, règle du français (0 et 1 au singulier) |
| Serveur, même texte et deux sens | `pgettext("menu", "Ouvrir")` | Le contexte distingue les traductions |
| Gabarits de rapports | `{{ _("Aucun cours à afficher.") }}`, `{{ ngettext(…) }}` | Fonctions globales de Jinja |
| `ui.json`, `data/*.json`, `__manifest__.py` | Rien à écrire | Nos extracteurs relèvent les valeurs des clés d'affichage |
| Interface, gabarit | `{{ $gettext('Supprimer « %{name} » ?', { name }) }}` | Paramètres `%{nom}` ; TypeScript vérifie que chacun est fourni |
| Interface, script | `import { $gettext } from '…/i18n'` | Mêmes fonctions, utilisables aussi hors composant |
| Interface, pluriel et contexte | `$ngettext('%{n} élément', '%{n} éléments', n, { n })`, `$pgettext('menu', 'Ouvrir')` | |
| Heures, durées, dates, nombres | `formatTime`, `formatDuration`, `formatDate`, `formatDateTime`, `formatNumber` (`frontend/src/utils/format.ts`) ; `format_time`… (`core/i18n`) | Jamais de format écrit à la main, voir plus bas |

Le premier argument d'une fonction de traduction est **toujours un texte littéral** : ni variable, ni
concaténation (`$gettext('a' + 'b')` serait relevé « a »). Côté interface, un appel placé dans un
gabarit de chaîne lui-même imbriqué dans un autre (`` `${a ? `${b}` : c} ${$gettext('…')}` ``)
échappe à `vue-gettext-extract` : le texte passe en obsolète au relevé suivant. Sortir l'appel dans
une variable ; le test `src/i18n/catalogs.test.ts` signale le cas.

**Traduction à la sortie.** Les structures assemblées une fois restent en français et ne sont jamais
modifiées : menus (`/api/ui/menus`), actions (`/api/generic/<ressource>/actions`) et schéma sont
traduits pour chaque requête (`translate_tree`, une copie par langue pour le schéma). Le schéma
traduit est servi par `GET /api/ui/schema` (authentifié) ; le schéma public `/api/openapi.json` reste
en français. Les **valeurs livrées** par les données des modules (`data/*.json` : « Demi-pensionnaire »,
modalités…) sont traduites à l'affichage tant que l'établissement ne les a pas modifiées
(`translate_delivered_values`, dans `sqla_to_dict`). Les **rapports** sortent dans la langue de celui
qui imprime (textes, jours, date d'édition). Un message d'erreur non marqué est encore traduit à la
sortie s'il figure tel quel au catalogue (`translate_detail`).

**Interface.** `main.ts` installe vue3-gettext (`createGettext`, `i18n.ts`) et attend `initI18n()`
avant le montage : connecté, la langue effective du compte (`GET /api/ui/preferences`) ; avant la
connexion, celle que le serveur déduit du navigateur (`GET /api/ui/language`, publique : l'écran de
connexion en a besoin, aucune donnée de base). Les `.po` de l'interface sont **compilés avec elle**
par un greffon Vite (`frontend/vite-plugin-po.ts`), aux règles de `vue-gettext-compile` (entrées
`fuzzy`, obsolètes et non traduites écartées ; un test vérifie l'égalité avec la commande) : un
fichier par langue et par module, que le navigateur ne télécharge que pour la langue de
l'utilisateur, et pour un module seulement s'il est activé (`modules/registry.ts::activateModules`
appelle `loadModuleCatalog`). En français, rien n'est téléchargé. Le greffon évite des fichiers JSON
intermédiaires à produire avant chaque compilation : ni `install.sh` ni le paquet Windows n'ont
besoin des outils gettext. Changer de langue enregistre le choix puis recharge la page.

**Heures, durées, dates et nombres.** Une seule fonction par type de format et par côté, dans la
langue de l'utilisateur. Le **français** garde exactement ses conventions (« 08h30 », « 8h30 » dans
les en-têtes de la grille, « 1h30 », « 2h00 » sur les cartes de cours, « 17/12/2026 à 15h47 », nombres
bruts), écrites explicitement : les formats standard du français donneraient « 08:30 ». Les **autres
langues** prennent les formats standard (`Intl` dans le navigateur, Babel et ses données CLDR sur le
serveur ; anglais britannique : « 08:30 », « 17/12/2026, 15:47 », « 1,234.5 »). Les **durées** n'ont
pas de format standard compact : un modèle traduisible (`%{h}h%{m}` côté interface, `{h}h{m}` côté
serveur ; en anglais, même forme qu'en français, « 1h30 », choix de l'utilisateur). Ne changent **jamais** de format : les échanges (dates ISO, minutes
depuis minuit, valeur des `<input type="time">`), les fichiers administratifs (STS-web, SIECLE), les
noms de fichiers, et les textes **enregistrés en base** (nom d'une répartition :
`time_utils.minutes_to_hours`). Limite connue : les champs natifs du navigateur (date, nombre)
suivent la langue du navigateur, pas celle de l'application.

**Mettre à jour les catalogues.**

```bash
python -m backend.app.core.i18n extract   # serveur : relevé par Babel, fusion des .po (traductions gardées)
python -m backend.app.core.i18n stats     # serveur : traduits / total, par fichier
cd frontend && npm run i18n:extract       # interface : relevé par vue-gettext-extract, un catalogue par module
```

- **Serveur** (`core/i18n/extract.py`) : Babel relève le Python (`_`, `gettext`, `N_`, `ngettext`,
  `pgettext`, `npgettext`), les gabarits (`jinja2.ext:babel_extract`) et, par nos extracteurs branchés
  sur Babel (`core/i18n/extractors.py`, comme Odoo branche son extracteur de vues XML), `ui.json`,
  `data/*.json` et `__manifest__.py` (dictionnaire lu par `ast.literal_eval`, donc sans `N_()`). Un
  texte du socle n'est écrit que dans le `.po` du socle ; un texte présent dans plusieurs modules, dans
  chacun ; un texte qui change de fichier garde sa traduction. La fusion est celle de Babel
  (`Catalog.update`) : un texte légèrement modifié garde sa traduction, marquée `fuzzy` (« à relire »,
  non utilisée tant qu'un traducteur ne l'a pas validée).
- **Interface** (`frontend/scripts/i18n-extract.mjs`) : lance `vue-gettext-extract` une fois par
  catalogue, avec sa propre configuration. Il exige **GNU gettext** (`msgmerge` ; `apt install
  gettext`), sur les seuls postes qui relèvent les textes. Le script crée lui-même un `.po` absent
  (laissé à `msginit`, l'outil recopierait chaque texte français comme traduction anglaise).
- **Défaut connu du relevé de vue3-gettext** : il n'analyse pas vraiment la syntaxe et ne reconnaît une
  chaîne qu'après `(` ou `,`. Une virgule suivie d'un guillemet dans une autre chaîne ou un commentaire
  (`"a,"`), ou un appel placé dans un gabarit littéral juste après une virgule
  (`` notify('error', `🚨 ${$gettext('…')}`) ``), lui fait sauter des textes **sans prévenir**. Le test
  `frontend/src/i18n/catalogs.test.ts` le rattrape : il relève les textes avec un vrai analyseur
  (compilateurs de Vue et de TypeScript) et exige que chacun figure dans le `.po` de son catalogue.
- **Tests de catalogues à jour**, des deux côtés (`test_i18n.py::TestExtraction::test_catalogs_are_up_to_date`,
  `catalogs.test.ts`) : un texte ajouté au code sans relevé fait échouer les tests ; le message dit
  quelle commande lancer.

**Isofonctionnalité.** En français, tout est identique à la référence : textes et formats inchangés,
routes nouvelles hors du schéma publié, colonne `users.language` invisible (seul écart : le schéma de
la base, accepté). Les pluriels convertis gardent en français les deux formes du texte d'origine
(« séance(s) ») : choix confirmé par l'utilisateur (18 décembre 2026) ; seules les autres langues
accordent. Un nouveau pluriel peut, lui, écrire ses deux vraies formes françaises.

**Tests.** `backend/tests/test_i18n.py` : catalogues (lecture et écriture par Babel, échappements,
`fuzzy`), fusion (texte modifié, texte qui change de catalogue), relevé (toutes les sources,
répartition par module, catalogues à jour), choix de la langue (navigateur, compte, instance), `_()`,
pluriels et contextes, formats dans les deux langues, traduction des arbres, messages d'erreur, valeurs
livrées, routes, et le critère du lot 9 : deux utilisateurs d'une même base voient l'un le français,
l'autre l'anglais, écrans et rapports compris. Interface : `i18n.test.ts` (traduction, paramètres,
pluriels, contextes, chargement du catalogue d'un module, rien en français), `utils/format.test.ts`,
`i18n/catalogs.test.ts`.

**Pas encore fait** : les textes français *enregistrés en base* (nom d'un cours composé,
« Composé : … ») restent dans la langue de celui qui les a créés ; les traductions anglaises, produites
automatiquement, attendent une relecture humaine.

### M. Activation des modules base par base (lot 10)

Les modules restent des **modules d'instance** (choix B du plan, § 4) : mêmes classes et mêmes tables
dans toutes les bases. Une base peut en revanche **désactiver** un module chargé ; il y est alors
*masqué*, jamais désinstallé. Tout est dans `core/modules/activation.py`.

**État.** Colonne `ir_modules.active` (vraie par défaut, ajoutée aux bases existantes par la montée de
`base_school` en 1.2.0). `inactive_modules(db)` la lit **une fois par session** (une requête) et la
garde dans `db.info` : le réglage vaut dès la requête suivante, sans redémarrage ni cache à vider
entre processus. Seuls comptent les modules chargés par l'instance.

**Ce que retire un module inactif, et où :**

| Quoi | Où | Comment |
|---|---|---|
| Menus, écrans, champs ajoutés aux écrans des autres | `ui.py::assembled_ui(inactive)` | Arbre assemblé sans les opérations du module, mémorisé par ensemble de modules inactifs |
| Champs dans les écrans construits à partir du modèle | `GET /api/ui/schema` → `filter_openapi()` | Retire ses ressources (routes et schémas), les champs qu'il ajoute (`_FIELD_OWNERS`, noms publiés), ses clés de paramètres système ; une copie par ensemble, puis une traduction par langue. `/api/openapi.json` reste celui de l'instance |
| Droits | `security.py::compute_rights(inactive=…)`, appelé par `sync_rights` | Ni droits par défaut sur ses objets, ni règles de son `security.json` ; un `override` qu'il posait disparaît et la règle d'origine revient. Ses groupes restent, avec leurs membres |
| API | `resource_guard` (chaque route générique), `module_guard` (chaque route de `routes.py`) | 403 « Le module … n'est pas activé dans cette base » |
| Écritures | `generic.py`, création et modification | Un champ d'un module inactif est ignoré : il garde sa valeur (un formulaire renvoie l'enregistrement complet) |
| Méthodes appelables (`/call/…`) | `_check_rpc_access` | Refus si la méthode n'existe que par une couche du module |
| Actions | `GET …/actions` | `__actions__` relu dans la chaîne des classes sans les couches du module (`active_attribute`), puis sans les actions qui ouvrent l'un de ses rapports ou assistants |
| Rapports | `reports/__init__.py::available_reports(inactive)`, `render_html` | Registre, `HIDE`, `VALUE_EXTENDERS` et couches de gabarits sans le module ; un rapport à lui répond 403 |
| Interface | `GET /api/ui/modules` | Ne l'annonce pas : ses composants ne sont pas chargés |

**Règles** (`check_change`) : un module dont dépend un module actif ne se désactive pas ; un module ne
s'active pas tant qu'un module dont il dépend est inactif. `set_module_active()` écrit l'état puis
resynchronise les droits, dans la transaction de l'appelant.

**Console** (`api/instance_endpoints.py`, `pages/AdminConsole.vue`) :
`GET /api/instance/admin/databases/{slug}/modules` et `PUT …/modules/{nom}` (`{"active": bool}`),
pour un super-administrateur ou un administrateur de la base (`require_admin_of`). La base est
d'abord mise à niveau si besoin (`ensure_database_ready`). Un refus des règles répond 409 avec le
message. Dans la console, un interrupteur par module, appliqué aussitôt.

**Règles d'un module inactif sur les modèles partagés** (audit d'architecture du 2026-12-29, MOD-1).
Un module inactif n'applique plus ses règles dans la base qui l'a désactivé — avant, désactiver
`base_school_french` y interdisait encore de créer un établissement sans code UAI, un champ pourtant
retiré des écrans :
- **contrôles `@constrains`** : `CRUDMixin._run_constraints` cherche chaque méthode couche par couche
  dans la chaîne des classes (`base.py::_active_constraint_methods`) et saute une couche dont le
  module est inactif (`activation.class_module`) ; la définition du dessous, s'il y en a une, reprend
  sa place — comme `active_attribute` pour `__actions__`. Seules les fonctions sont examinées
  (jamais une propriété ou une relation, qu'un `getattr` évaluait) ;
- **surcharges d'écriture** : `create`, `update`, `delete`, `copy`, `default_get` et
  `delete_confirmations` d'une extension (`ModelExtension`) sont enveloppées à l'application de
  l'extension (`extension.py::_gate_by_activation`) : si le module est inactif dans la base de la
  session reçue (`db`), l'appel passe directement à `super(couche, …)`, comme si le module n'était
  pas là (ex. la protection STS-web des modalités, `RefCityFrench.create` qui place une ville en
  France). L'état est lu une fois par session (`inactive_modules`), comme ailleurs.

**Limite qui reste** (plan, § 4) : les autres méthodes qu'un module ajoute ou surcharge sur un modèle
*partagé* (un calcul appelé par un autre module, une propriété) restent celles du module chargé ; de
même, les valeurs de paramètres système d'un module inactif restent listées dans l'écran des
paramètres. Des règles incompatibles entre deux clients demandent deux instances. Tests :
`test_modules_activation.py::TestInactiveModuleRules` (contrôles appliqués module actif, ignorés
module inactif pour l'établissement, la matière, le MEF ; contrôles du socle maintenus ; surcharges
`create`/`default_get`/`delete` rendues à `super()`).

**Isofonctionnalité.** Avec tous les modules actifs, rien ne change : chaque filtre a un chemin direct
quand l'ensemble des modules inactifs est vide (schéma, actions, rapports), et l'arbre des menus est
assemblé exactement comme avant.

**Tests** (`backend/tests/test_modules_activation.py`) : règles de dépendance, lecture une fois par
session, droits retirés puis rendus à l'identique, assemblage des menus sans chaque module (et sans
tous ceux qui en dépendent), schéma filtré sans toucher à celui de l'instance, écritures, actions,
rapports, et un parcours complet par l'API (module désactivé, route refusée, champ masqué qui garde
sa valeur, retour sans perte).

### N. Purge d'un module retiré (`core/modules/purge.py`)

Retirer un module de la liste `modules` d'`instance.yaml` ne supprime rien (§ C) : il revient sans
perte. La **purge** efface d'une base ce qu'il y avait apporté ; elle est explicite, base par base :

```bash
python -m backend.app.core.modules purge timetable_french --db college-x         # compte rendu seulement
python -m backend.app.core.modules purge timetable_french --db college-x --yes   # purge
```

**Conditions**, vérifiées avant toute écriture : le module n'est plus chargé par l'instance ; la base
a constaté son retrait (`ir_modules.state = removed`, après une synchronisation) ; son code est
toujours sur le disque ; aucun autre module encore présent dans la base (installé ou retiré) n'en
dépend — ceux-là se purgent d'abord.

**Ce qui lui appartient** est relevé dans le processus de la commande, jamais dans le serveur : les
modules de l'instance sont chargés et le schéma qu'ils décrivent est noté ; les modules dont dépend
le module à purger, s'ils ne sont plus chargés, sont importés ; puis le module lui-même. La
différence est exactement ce qu'il apporte : tables (modèles et tables d'association), colonnes
ajoutées aux tables des autres, ressources (pour les droits), clés de paramètres système. Les groupes
sont ceux de son `security.json`.

**Ce qui est supprimé**, dans une transaction, après une sauvegarde gardée (dossier `backups/` à côté
des bases SQLite ; fichier de `pg_dump` sinon) et restaurée au moindre échec : ses lignes de droits
(par `module` et par ressource), ses groupes et ce qui les désigne (membres, groupes impliqués), les
valeurs de ses paramètres système, ses colonnes ajoutées, ses tables, puis sa ligne d'`ir_modules` —
s'il revient, c'est une installation neuve. En SQLite, une colonne qui porte une clé étrangère ou un
index ne se supprime pas en place : la table est recréée à partir de **sa propre définition**
(`sqlite_master`), privée de ces colonnes et des contraintes qui les citent, comme `relax_not_null`
(§ C) — les colonnes d'un module que l'instance ne charge pas sont ainsi conservées. Une contrainte
ou un index sur plusieurs colonnes dont une seule est à supprimer arrête la purge (cas à traiter à la
main). Aucune référence orpheline nouvelle n'est acceptée (`PRAGMA foreign_key_check`, comparé avant
et après).

**Ce qui reste** : les lignes qu'il avait livrées dans les tables d'autres modules (`data/*.json`,
`post_install`). Elles sont devenues des données comme les autres, que d'autres enregistrements
peuvent désigner.

**Tests** (`backend/tests/test_modules_upgrade.py::TestPurge`, SQLite et PostgreSQL) : avec le module
`demo_upgrade` (tables, colonne unique et clé étrangère ajoutées à `materials`, groupe impliqué,
`access` et `override`, paramètre système) : refus tant qu'il est chargé puis tant que la base n'a
pas constaté son retrait, compte rendu sans `--yes`, purge complète sans toucher au reste (mêmes
droits, mêmes paramètres qu'avant son installation), puis retour par une installation neuve.

### O. Langue du destinataire dans les rapports (lot 11)

**Donnée.** `document_language` (« Langue pour les documents », facultative) sur les quatre modèles de
personnes de `base_school` — `Teacher`, `NonTeachingStaff`, `Student`, `Parent` —, déclarée une fois
dans `base_school/models/document_language.py` : la colonne (`document_language_column()`, liste de
choix des langues proposées, chacune sous son propre nom) et son contrôle (`HasDocumentLanguage`,
déclaré avant `Base` comme `HasUserAccount`). Ajoutée aux bases existantes par la montée de
`base_school` en 1.3.0. Dans le formulaire des enseignants (décrit dans `ui.json`), elle termine le
groupe « Données administratives » ; les autres formulaires, construits à partir du modèle, la montrent
en dernier.

**Déclaration.** `ReportDef.language_field` : un chemin d'attributs à partir de l'objet imprimé sur une
page (`"document_language"`, ou `"responsable.document_language"`). Contrôlé au premier accès au
registre (`reports/__init__.py::_check_language_field`) : chaque étape existe, les étapes
intermédiaires désignent **un** enregistrement (jamais une liste), la dernière une colonne.
`reports/base.py::recipient_language(language_field, record)` suit le chemin et rend une langue
proposée, ou `None` (langue de celui qui imprime). Les emplois du temps d'un enseignant et d'un
personnel déclarent `document_language`.

**Rendu, page par page.** Le rapport rédige chaque page dans sa langue : `timetable.py` calcule ce qui
en dépend (jours, heures, titre) une fois par langue, sous `use_language`, et le place dans la page ;
il annonce les langues employées dans `page_languages`. Le gabarit appelle `page_language(page.language)`
au début de chaque page : les textes qu'il écrit lui-même (`_("Horaire")`) suivent. `render_html`
rend le gabarit sous sa propre langue courante (`use_language`), si bien que ce changement ne touche
ni le nom du fichier ni le reste de la requête.

**En-tête répété.** « Édité le… — Page » vit dans `@page { @top-right }` (§ 22). Quand une page au
moins n'est pas dans la langue de celui qui imprime, il suit chaque page par le même mécanisme que
l'établissement : chaque page dépose son libellé (`.page-printed-marker`, `string-set`), lu par
`string(printed-label, first)`. Sinon le libellé reste écrit une fois dans la feuille de style, et le
document est identique à celui d'avant le lot 11.

**Non fait** (aucun rapport n'en a besoin aujourd'hui) : un chemin qui désigne **plusieurs**
destinataires (deux responsables d'un élève) et produirait une page pour chacun ; il est refusé au
démarrage.

**Tests** (`backend/tests/test_reports_recipient_language.py`) : une page par destinataire dans sa
langue (textes calculés et texte du gabarit), en-tête par page, document dans une seule langue
inchangé, destinataire anglophone imprimé seul, rapport sans `language_field`, langue de la requête
intacte après le rendu, valeur refusée, chemins contrôlés. Vérifié aussi sur le PDF réel : un document
de trois pages porte « Édité le… », « Printed on… », « Édité le… ».

### P. Assistant conversationnel (module `llm_base`, lots 0 à 7 de la spec LLM archivée)

Conception, choix et lots : [archive/reflexion_integration_llm.md](archive/reflexion_integration_llm.md). Fonctionnel :
`spec.md`, « Assistant ». Ce qui suit décrit les mécanismes en place.

**Deux modules miroirs.** `backend/app/modules/llm_base/` (paramètres, relais, état, skills,
documentation, groupe « Assistant ») et `frontend/src/modules/llm_base/` (panneau, harnais, outils
génériques), déclaré par `frontend_depends`. `llm_base` ne dépend que du socle.

**Paramètres.** `models/settings.py` déclare `LLM_ENDPOINT`, `LLM_API_KEY` (`secret=True`, §28.I),
`LLM_MODEL` et `LLM_DAILY_TOKEN_QUOTA`, placés en fin de liste (ancres de repli). `hooks.py::post_install` pose les valeurs
d'Albert (clé vide), écrit tout de suite le groupe « Assistant » (`sync_rights(only_groups=…)` : les
groupes des modules ne sont sinon écrits qu'après `post_install`) et y range tous les comptes ;
`models/user.py` y ajoute chaque compte créé.

**Changer l'adresse du fournisseur efface la clé** (`SystemSettingLlm.create`/`update`, 22 décembre
2026). Le relais envoie la clé à l'adresse configurée (en-tête `Authorization`) : masquer la clé à
l'écran ne suffisait pas, car qui peut modifier les paramètres sans lire la clé n'avait qu'à mettre
l'adresse de son propre serveur pour la recevoir à la question suivante. Toute nouvelle adresse
efface donc `LLM_API_KEY`, par l'une des trois voies possibles : modifier la valeur, recréer la
ligne après l'avoir supprimée, renommer une autre ligne en `LLM_ENDPOINT`. L'effacement passe par
`sudo` (qui change l'adresse n'a pas forcément le droit d'écrire la clé). Une barre finale ajoutée ou
retirée ne compte pas comme un changement (`read_config` la retire). Conséquence pour
l'administrateur : changer d'abord l'adresse, puis saisir la clé du nouveau fournisseur.

**Relais (`routes.py`, `provider.py`).** `GET /api/llm/status` (configuration, droit, fenêtre de
contexte lue dans `/v1/models` du fournisseur, mise en cache une heure) et `POST /api/llm/chat`. Routes
`async` : paramètres et droits lus dans un thread (`run_in_threadpool`), session fermée **avant**
l'appel au fournisseur, client `httpx.AsyncClient` partagé (un par boucle d'événements), une seule
nouvelle tentative si le fournisseur a fermé la connexion gardée ouverte. Le relais impose le modèle
configuré, ajoute la clé, limite le débit par compte (30 par minute, `core/rate_limit.py`, qui accepte
désormais des bornes propres à chaque usage) et la taille (200 messages, 64 outils, 1,5 million de
caractères), traduit les erreurs du fournisseur (clé refusée, modèle inconnu, quota, délai) et ne
journalise qu'une ligne de métadonnées par échange. La raison que donne le fournisseur
(`provider.py::provider_reason` : `error.message`, `error.metadata.raw` d'OpenRouter, `detail` ; une
ligne de 300 caractères au plus, jamais de HTML, clé retirée) part **au journal** ; elle n'est plus
jointe au message affiché depuis l'audit d'architecture (SEC-4) : elle faisait de l'assistant une
sonde du réseau de l'instance.

**Fournisseurs autorisés par l'instance** (audit d'architecture du 2026-12-29, SEC-4 « SSRF »,
§24.F). `config.py` lit la section `llm_base:` d'`instance.yaml` (`module_config`) :
`allowed_hosts` (Albert, `albert.api.etalab.gouv.fr`, par défaut) et `allow_private_addresses`
(faux). L'administrateur d'un établissement ne choisit `LLM_ENDPOINT` que parmi ces hôtes
(`SystemSettingLlm._validate_value_for_key`, qui cite les hôtes possibles) ; `chat_completion` la
revérifie à chaque appel (une adresse enregistrée avant la liste n'est plus contactée), et
`context_window` rend la valeur prudente sans appel. Le client `httpx` partagé passe par
`AsyncGuardedTransport` : connexion seulement vers une adresse publique, vérifiée après résolution
DNS, sauf `allow_private_addresses`.

**Prompt imposé par le relais (`prompt.py`).** Le relais compose le prompt système (rôle, périmètre,
règles, liens, glossaire, contexte, skills des modules actifs) et le place en tête ; le schéma de la
requête n'admet pas le rôle `system` (422). Sans cela, `/api/llm/chat` serait un accès généraliste au
modèle pour qui l'appelle directement, avec la clé de la base. Le navigateur envoie le champ
`context` (`screen_title`, `record_label`, `resource` contrôlé par motif, `record_id`, `language`
`fr`/`en`) ; chaque texte est ramené à une ligne de 120 caractères au plus et cité entre guillemets.

**Quota quotidien (`models/usage.py`).** Table brute `llm_usage` (compte, jour, requêtes, jetons de la
question et de la réponse) — pas un modèle ORM, que l'API générique exposerait. Le relais refuse
(429) un compte qui a atteint `LLM_DAILY_TOKEN_QUOTA` avant d'appeler le fournisseur, puis ajoute
l'`usage` renvoyé, dans une session ouverte après l'appel. En base plutôt qu'en mémoire : le quota
survit à un redémarrage et vaut pour tous les workers. Paramètre absent ou vide : valeur par défaut,
jamais « sans plafond ». Module en 1.1.0 : la table vient des ajouts automatiques, le paramètre d'une
migration `post_` pour les bases où le module était installé. `GET /api/llm/status` renvoie
`daily_token_quota` et `tokens_used_today`.

**Connaissance (`knowledge.py`).** `GET /api/llm/skills`, `/skills/{nom}` : procédures Markdown des
modules actifs (`<module>/llm/skills/*.md`, en-tête `name`/`description`). `POST /api/llm/docs/search` (la
recherche dans le corps, jamais dans l'URL : rédigée d'après la question, elle peut citer un nom, et
le journal d'accès d'uvicorn ou un proxy recopient les URL) :
BM25 en Python pur sur `user_doc/*.md` et les `doc/*.md` des modules actifs, découpés par section (fil
des titres), racinisation minimale du français, index reconstruit quand un fichier change.

**Extensions du socle frontend (`modules/registry.ts`).**

- `llmTools` : contrat `LlmTool` (nom, description, schéma JSON, `execute(args, context)`,
  `summarize`) et `LlmToolContext` (`readAll`, `displayName`, `budget`), dans le socle pour qu'un module
  métier déclare ses outils sans dépendre de `llm_base` ; fichier chargé à la demande
  (`loadModuleLlmTools`), nom en double refusé.
- `topbarItems` : composants ajoutés à la barre du haut (`NotebooksTree.vue`).
- `banners` (2026-12-29) : bandeaux montés sous la barre du haut, après ceux du socle (« autre base
  ouverte », « nouvelle version ») — ex. `SolverRunningBanner.vue` du module `timetable_solver` (§9.K).
- `AppHost.navigate(url)` : même chemin qu'un retour navigateur (`App.vue::restoreFromLocation`).
- `AppHost.setSidePanelWidth(px)` : variable `--module-side-panel-width`, que `.shell` retranche de sa
  largeur ; l'écran se resserre au lieu de passer sous le panneau.
- `BaseIcon.vue` : icônes au trait du jeu commun (§ 30.C), réutilisées par le panneau (étincelles,
  corbeille, croix, bouclier, base de données, liste, grille, envoi…) ; taille réglable par la
  variable CSS `--icon-size`.

**Panneau (`AssistantPanel.vue`).** Les traces des outils d'une même question tiennent sur une ligne,
sans répéter le verbe (`state.ts::appendTrace`). Un lien vers un écran porte l'icône de ce qu'il
ouvre, déduite du composant du premier panneau de la feuille (`screens.ts::screenIcon` : liste,
grille d'emploi du temps ou de préférences, tableau croisé, fiche quand le lien vise des
enregistrements précis) ; un rapport, l'icône de téléchargement. L'état « non configuré » renvoie à
`user_doc/choisir_un_fournisseur_llm.md` sur GitHub (`links.ts`).

**Actions sur les bulles.** Chaque question ouvre un **tour** (`state.ts::newTurn`), dont l'identifiant
est porté par sa bulle, son message « user » de l'historique et l'erreur éventuelle, et conservé dans
le `sessionStorage` ; `relayChat` le retire avant l'envoi. `truncateFromTurn` efface la question et la
suite, bulles et historique (en coupant au premier message d'un des tours effacés : celui du tour
peut manquer, après un échec ou un allègement par `compactHistory`) ; `conversation.ts::restartFrom`
s'en sert pour **réessayer** (même question, bouton sous la dernière erreur) et **modifier une
question** (la zone de saisie reprend son texte, un bandeau prévient que la suite sera effacée).
**Copier** (`copy.ts`) produit, depuis l'analyse du Markdown, du texte brut (liens par leur libellé,
tableaux en colonnes séparées par des tabulations) et du HTML échappé ; l'API du presse-papiers est
essayée d'abord, puis, si elle est refusée (navigateur intégré, permission), une sélection hors écran
copiée par `execCommand('copy')`.

**Harnais (`harness.ts`, `conversation.ts`).** Boucle d'au plus 8 appels au modèle par question ;
paramètres vérifiés contre le schéma JSON de l'outil ; erreurs d'outil renvoyées au modèle ; résultat
hors budget remplacé par une consigne ; historique allégé près de la fenêtre (résultats d'outils
anciens, puis échanges anciens) ; tour inachevé retiré de l'historique en cas d'erreur. Le
navigateur ne compose pas le prompt : `prompt.ts` ne produit que le contexte de l'écran, et le relais
reçoit une copie de l'historique à chaque appel.

**Outils.** Génériques (`tools/generic.ts`, `tools/navigation.ts`) : `list_resources`,
`describe_resource` (schéma publié, libellés des options, aide des champs), `search_records`,
`get_record`, `aggregate`, `list_screens`, `list_reports`, `load_skill`, `search_documentation`. Lecture
par le cache partagé (`queryClient.fetchQuery(genericCacheKey(…))`), filtrage par `evaluateDomain`,
relations rendues par leur nom, budget de taille (20 % de la fenêtre, 3 caractères par jeton), champs
personnels exclus des valeurs par défaut, durées (`ui_type` « duration », stockées en minutes)
rendues en heures dans les valeurs, les filtres (valeur donnée en heures) et les agrégats, avec la
liste `durations_in_hours` dans chaque résultat. Métier : `timetable_base` (`get_timetable`,
`find_free_rooms`), `timetable_solver` (`get_score`, `explain_placement` sur `fetchHeatmap`,
`get_solver_status`). Une ressource générique n'a pas besoin d'outil propre : le TRMD
(`trmd_syntheses`, `timetable_preparation`) est lu par les outils génériques, sans dossier frontend.

**Domaines côté interface (`utils/domain.ts`).** `evaluateDomain` suit désormais la notation d'Odoo sur
un champ multiple (`*_ids` : « = » et « in » testent l'appartenance) et pour `false` (valeur vide) :
nécessaire aux recherches de l'assistant et aux listes ouvertes par ses liens.

**Rendu (`markdown.ts`, `ChatMarkdown.ts`).** Markdown restreint analysé en blocs puis rendu en nœuds
Vue, jamais par `innerHTML` ; un lien n'est actif que si `screens.ts::resolveInternalLink` (écran
présent dans `/api/ui/menus` de l'utilisateur) ou le motif `skolastix-report:` le reconnaît.

**Évaluation.** `llm_base/reference/questions.yaml` (30 questions) et `backend/tools/llm_reference.py`,
qui les pose dans un vrai navigateur (Playwright) et vérifie les outils appelés. Les skills candidats
attendent ce passage dans `<module>/llm/skill_drafts/` (non chargés).

Tests : `llm_base/tests/` (relais, erreurs, journal, installation, skills, documentation),
`frontend/src/modules/llm_base/*.test.ts` (harnais, outils, Markdown, conversation), `llmTools.test.ts`
des modules métier, `registry.test.ts`, `utils/domain.test.ts`.

**Restes** (feuille de route, « Assistant IA » ; conception : lots 8 à 10 de la spec archivée).
L'**écriture par l'assistant** se branchera sur les mécanismes ci-dessus sans les contourner :

- le contrat `LlmTool` (`modules/registry.ts`) reçoit la notion d'outil d'écriture, dont l'exécution
  passe par une confirmation de l'utilisateur dans le panneau avant tout appel ; le harnais
  (`harness.ts::runTurn`) suspend le tour le temps de cette confirmation, et un refus revient au
  modèle comme résultat de l'outil ;
- les écritures passent par l'API générique et les routes métier existantes, avec la session de
  l'utilisateur : droits, validations (aucun chevauchement strict) et jeton d'écriture
  (`check_write_token`) s'appliquent tels quels ; un refus 409 est montré, jamais contourné ;
- outils génériques (créer, modifier, supprimer) dans `llm_base`, outils métier (déplacer un cours…)
  dans le `llmTools` de chaque module ;
- `prompt.py` : la règle « tu ne peux rien modifier » devient « propose, l'utilisateur confirme » ;
  le périmètre reste imposé par le relais ;
- le jeu de questions de référence reçoit des questions d'écriture, dont des tentatives d'injection
  qui cherchent à déclencher une écriture.

Avant toute mise en service : le passage des 30 questions sur gpt-oss-120b et l'écriture des skills
utiles (lot 8). Ensuite, les pièces jointes en lecture (lot 9), converties dans le navigateur.

### Q. Tableau de bord : tuiles génériques déclarées dans `ui.json`

*Statut : implémenté (décembre 2026), première version.* Fonctionnel : `spec.md`, « Tableau de bord ».

**Vocabulaire.** Les éléments du tableau de bord s'appellent des **tuiles** (`tiles`), jamais des
« widgets » : dans ce code, un widget est un **widget de champ** de formulaire
(`components/widgets/registry.ts`, clé `widgets` des dossiers miroirs, § 28.G).

**Principe.** Trois couches, chacune réutilisant un mécanisme qui existe déjà :

| Couche | Ce qu'elle porte | Mécanisme réutilisé |
|---|---|---|
| Socle (frontend) | Le panneau générique `GenericDashboard` et quatre types de tuiles, sans aucun métier | panneaux génériques comme `GenericPivot` (§ 15.L), cache `genericCacheKey`, registre des modules miroirs (§ 28.G) |
| `ui.json` des modules | L'**instanciation** des tuiles et leurs paramètres : ressource, domaine, écran à ouvrir, champs à sommer… | opérations `insert` (§ 28.B), filtrage par droits (§ 18.H), traductions (§ 28.L) |
| Modèles des modules | La **donnée** : champs calculés, et `TransientModel` pour ce qui n'est pas une ligne d'une table | API générique (§ 5), `@exposed`, `TransientModel` (comme `TrmdLine`) |

Il n'y a ni route ni registre Python propres au tableau de bord : une tuile lit une ressource de
l'API générique, comme une liste.

**Le constat qui le permet : les domaines sont évalués dans le navigateur.** Une liste charge tous les
enregistrements que l'utilisateur a le droit de lire (`fetchAllGenericItems`, mis en cache par TanStack
Query, § 15.B), puis les filtre avec `utils/domain.ts::evaluateDomain` ; l'assistant compte et agrège de
la même façon (`llm_base/tools/generic.ts`). Une tuile qui compte avec la même ressource, le même domaine
et la même fonction obtient donc **le même nombre que la liste qu'elle ouvre**, par construction : c'est
l'invariant fonctionnel de la spec (« le nombre affiché égale le nombre de lignes de la liste ouverte »).
`evaluateDomain` suit la sémantique d'Odoo sur une relation multiple (`*_ids`) : `["teacher_ids", "=",
false]` trouve les services sans enseignant, sans champ calculé supplémentaire.

#### Les tuiles (socle frontend)

```
App.vue
 └─ panel.component === 'GenericDashboard'     (chargé à la demande, comme GenericPivot)
     └─ components/GenericDashboard.vue       disposition, chargement des données, filtre par étape
         └─ TileHost → <component :is="tileComponent(tile.type)">   pour chaque tuile de panel.tiles
              components/tiles/StepTile.vue · CounterTile.vue · DonutTile.vue · StatsTile.vue
```

- `components/GenericDashboard.vue` — **le panneau**. App.vue le reconnaît comme `GenericPivot`
  (`panel.component === 'GenericDashboard'`, `defineAsyncComponent`) et lui passe `panel.tiles`. Il
  rassemble les ressources de ses tuiles (`utils/tiles.ts::tileResources` : `resourceKey`, et celle de
  la comparaison d'un anneau), charge chacune **une seule fois** par le cache partagé avec les listes
  (`queryClient.fetchQuery({queryKey: genericCacheKey(r), queryFn: fetchAllGenericItems})`), puis
  passe à chaque tuile les enregistrements de sa ressource. Un `TileHost` interne isole chaque tuile :
  type inconnu ou ressource illisible (403, erreur du moteur) affichent une ligne d'erreur nommée, sans
  faire tomber le panneau.
- `components/tiles/*Tile.vue` — **l'affichage seul**. Contrat commun : props `{ tile, records,
  context? }` (`context` : ce que le panneau a calculé pour elle — état et détail d'une étape, nombre
  d'un point à traiter, lien cliquable, enregistrements de comparaison), émissions `open(domain)` et,
  pour une étape, `select(id)`. Une tuile n'appelle jamais le serveur. `components/tiles/format.ts`
  formate une valeur selon son unité (`minutes`, `hours`, `count`) avec `utils/format.ts`.
- `utils/tiles.ts` — **les calculs**, en fonctions pures sans Vue, dans l'esprit de `utils/domain.ts` :
  `countMatching`, `stepState`/`stepDetail`, `sortCounters`, `donutData`, `statsRows` (moyenne pondérée
  dont le dénominateur est la somme des poids de TOUTES les lignes du groupe). Testées par Vitest sans
  monter de composant (`utils/tiles.test.ts`).
- `components/tiles/registry.ts` — correspondance `type` → composant, sur le modèle de
  `components/widgets/registry.ts` : les quatre types du socle, puis ceux qu'un module déclare sous la
  clé `tiles` de son dossier miroir (`modules/registry.ts::getModuleTile`).

`GenericDashboard` est un panneau comme un autre : il se place dans **n'importe quelle feuille**. L'écran
« Qualité » en est l'exemple : un `GenericDashboard` (statistiques de trous) à gauche d'une `GenericList`.

Chaque tuile porte un `id` (unique dans le panneau, pour être visée par les opérations `ui.json`), un
`type`, un `title`, un `sequence` (ordre d'affichage, les modules s'ignorant les uns les autres) et un
`resourceKey`. Les tuiles sont rangées par `sequence` à l'assemblage des `ui.json`, avec la règle des
menus (§ 28.B, « Ordre des menus ») : toutes les tuiles d'un tableau de bord en portent une, sinon le
démarrage échoue ; `GenericDashboard.vue` les affiche dans l'ordre reçu. (Jusqu'au 2026-12-24, le panneau
les triait lui-même, une tuile sans `sequence` valant 0.)

| `type` | Paramètres | Rendu |
|---|---|---|
| `step` | `startedDomain` (commencée si ce domaine trouve au moins une ligne ; absent : au moins une ligne) ; `detail` : `{label, domain?, totalDomain?}`, libellé à variables `%{count}`/`%{total}` | une étape de la frise ; toutes les `step` sont rassemblées dans le serpentin, en tête de la colonne de gauche |
| `counter` | `step`, `severity` (`blocking`, `error`, `warning`), `domain`, `screen` | une ligne des points à traiter ; masquée à zéro une fois le chargement terminé |
| `donut` | `segments` : `[{field, label, tone}]` sommés sur les lignes du `domain`, total au centre (`center.label`) ; `outside` : `{field, label}`, valeur montrée hors de l'anneau ; `compare` : `{field, label, resourceKey, allowedField, allowedUnit?, allowedLabel}` (« nécessaire / alloué ») ; `unit`, `screen` | anneau SVG et légende, colonne de droite |
| `stats` | `field` (valeur numérique), `weightField` (poids d'une ligne, défaut 1), `groupBy` et `categories` (`[{value, label}]` ; pas `groups`, balise de droits lue par le filtre du menu), `overDomain` (lignes au-delà de leur seuil), `populationLabel`, `unit`, `screen` | par groupe : moyenne, maximum, effectif, nombre au-delà (cliquable), colonne de droite |

Les tuiles `deferred: true` sont chargées après les autres (calcul serveur coûteux). Un point à
traiter encore en calcul est rangé **à son rang définitif** dès le départ — le tri (`sortCounters`) ne
dépend que de la gravité, de l'étape et de `sequence`, jamais du nombre —, avec « … » à la place du
nombre et un bouton « Ouvrir » présent mais invisible (`visibility: hidden`, désactivé). Tant qu'un
point est en calcul, les points à zéro restent affichés, grisés (`keepZero`) ; ils ne disparaissent
qu'une fois tout arrivé. La liste ne bouge donc pas sous le pointeur pendant le chargement : un clic
visé sur un bouton ne tombe plus à côté parce qu'une ligne s'est insérée au-dessus.

**État d'une étape.** *À faire* si `startedDomain` ne trouve rien ; *terminée* si elle est commencée et
qu'aucun `counter` de `severity` `blocking` ou `error` rattaché à cette étape (`step`) n'est au-dessus de
zéro ; *en cours* sinon. Les compteurs `warning` n'empêchent pas une étape d'être terminée. Un clic sur
une étape filtre la colonne des points à traiter sur son `id`, sans nouvelle requête.

**Rendu.** Deux colonnes. À gauche, les `step` en serpentin (`components/tiles/StepTrail.vue`), puis
les `counter`, triés par gravité puis par ordre des étapes ; à droite, les autres tuiles, par
`sequence`. Le serpentin place au plus trois étapes par ligne (deux sous 380 px de large, mesurés par un
`ResizeObserver`), en lignes aussi égales que possible (quatre étapes : 2 + 2), les lignes impaires de
droite à gauche ; il dessine le trait (tronçons horizontaux et virages en CSS) et laisse le panneau
rendre chaque étape par un slot, avec le composant de son type. Un tronçon est coloré quand toutes les
étapes jusqu'à celle d'où il part sont terminées. Le calcul est pur et testé :
`utils/tiles.ts::trailLayout`. L'anneau est un SVG écrit à la
main (arcs `stroke-dasharray`) : il ne justifie pas une bibliothèque de graphiques. Le panneau se
recharge à son montage (activation de la feuille), sur « Actualiser » (invalidation du cache des
ressources concernées) et sur l'événement `resource:mutated` d'une de ses ressources.

**Liens.** `screen` est l'`id` d'une feuille du menu ; l'URL est construite par
`services/screens.ts::screenUrl` (§ 15.S, `buildUrl`) avec le domaine de la tuile, puis ouverte par
`getAppHost().navigate` — exactement le chemin des liens `skolastix:` de l'assistant. Le recensement
des écrans (`loadScreens`, `screenById`, `screenUrl`, `screenForResource`) a été **remonté dans le
socle** (`frontend/src/services/screens.ts`) ; `llm_base/screens.ts` le réexporte et ne garde que ce qui
est propre à l'assistant (adresses `skolastix:`, icônes). Un écran absent du menu filtré de
l'utilisateur rend la tuile non cliquable, sans la masquer.

#### L'instanciation (`ui.json`)

`base_school/ui.json` insère en tête de racine (`"before": "school_root"`) la feuille `dashboard`
(icône `dashboard`, du jeu de `components/icons.ts`), dont le panneau unique `dashboard_panel` (composant
`GenericDashboard`) porte une liste `tiles` — avec ses propres tuiles. Étant la première feuille, elle
est sélectionnée par le comportement historique de `NotebooksTree.vue` (§ 15.S) quand l'URL ne désigne
rien d'autre : aucune logique de page d'accueil à écrire. Chaque autre module y insère ses tuiles par la
collection `tiles` :

```json
{"panel": "base_school.dashboard_panel", "collection": "tiles", "insert": [
  {"id": "placement", "type": "step", "sequence": 40, "title": "Placement", "resourceKey": "courses",
   "startedDomain": [["status", "=", "PLACED"], ["is_composed", "=", false]],
   "detail": {"label": "%{count} / %{total} cours placés",
              "domain": [["status", "=", "PLACED"], ["is_composed", "=", false]],
              "totalDomain": [["is_composed", "=", false]]}},
  {"id": "unplaced_courses", "type": "counter", "sequence": 40, "step": "placement", "severity": "error",
   "title": "Cours non placés", "resourceKey": "courses",
   "domain": [["status", "=", "UNPLACED"], ["is_composed", "=", false]], "screen": "courses_list_tab"}
]}
```

Tuiles livrées, par module (frise : `sequence` 10 à 60) :

| Module | Étapes | Points à traiter | Encarts |
|---|---|---|---|
| `base_school` | `school` | `divisions_without_students` | |
| `timetable_preparation` | `mefs`, `services`, `students` (classes avec élèves, sur `divisions`), `courses` | `divisions_without_mef`, `services_without_teacher`, `teachers_under_service`, `teachers_over_service` (`Teacher.hsa_duration_minutes` < 0 / > 0, champ existant), `disciplines_hsa_over_budget` | `dotation` (anneau) |
| `timetable_base` | `placement`, `rooms` | `unplaced_courses`, `unventilated_composed_courses`, `courses_waiting_for_room` | |
| `timetable_solver` | | `placement_violations` (différé) | `quality` (statistiques, différé) |
| `timetable_french` | `sts` | `sts_blocking`, `sts_warnings` | |

Dans le mécanisme d'écrans (`core/modules/ui.py`) : `tiles` a rejoint `CONTENT_KEYS` (une opération
`attributes` ne peut pas remplacer d'un coup la liste d'un autre module) ; `_collection_of` reconnaît la
collection `tiles`, et `_prepare_tiles` exige un `id` et un `type` et inscrit le module dans la clé
interne `__module__`, comme pour menus et panneaux ; `UiAssembler.validate` refuse deux tuiles de même
`id` dans un panneau, en nommant les deux modules. Les libellés des tuiles utilisent les clés
d'affichage existantes (`title`, `label`) : ils sont relevés par l'extracteur de traductions et traduits
à la sortie (§ 28.L) sans rien ajouter. Un module désactivé dans une base n'applique pas ses opérations
(§ 28.M) : ses tuiles disparaissent avec lui.

**Droits, tuile par tuile.** `filter_menu_for_user` (§ 18.H) filtre **les tuiles d'un panneau** une à
une, selon le droit de lecture sur leur `resourceKey` et leur balise `groups` : un compte qui ne lit pas
les élèves voit le tableau de bord sans les tuiles d'élèves. Le panneau `GenericDashboard`, sans
`resourceKey`, reste affiché même si toutes ses tuiles disparaissent. Une tuile filtrée n'est jamais
envoyée au navigateur.

#### La donnée (modèles)

Un domaine ne lit que des **champs directs** de la ressource (pas de chemin `a.b.c`, pas de calcul). Ce
qu'il ne sait pas exprimer devient un **champ calculé du modèle**, exposé par l'API générique : la règle
métier reste en Python, à côté du modèle, et le champ sert aussi aux filtres des listes et à
l'assistant. Ajouts de la première version :

| Champ | Module | Rôle |
|---|---|---|
| `Course.unassigned_classroom_count` (`@exposed`) | `timetable_base` | salles encore demandées sur un GROUPE de salles (quantités des exigences non résolues par l'attribution) |
| `TrmdLine.covered_duration_minutes`, `allocated_hsa_duration_minutes`, `hsa_over_budget` (`hidden`) | `timetable_preparation` | anneau de dotation et point à traiter « HSA au-delà de la dotation » ; `hidden` : jamais des colonnes de l'écran TRMD, qui ne décrit pas ses colonnes |

Trois `TransientModel` exposent ce qui n'est pas une ligne d'une table. Comme `TrmdLine`, ils sont
recalculés à chaque lecture ; leur `read()` applique les filtres simples et la pagination que l'API
générique transmet (égalité, liste = `IN`, `limit`/`offset`), pour que `fetchAllGenericItems` ne relise
jamais deux fois la même page :

- `StsAuditLine` (`sts_audit_lines`, `timetable_french`) : une ligne par anomalie de
  `sts_audit.audit()`, pour chaque établissement de la base — écran « Contrôle de la remontée STS-web »
  et points à traiter `sts_blocking`/`sts_warnings` ;
- `PlacementIssueLine` (`placement_issues`, `timetable_solver`) : un cours placé par ligne, avec les
  règles strictes qu'il enfreint (`rules`, libellé français pour les plus courantes ; `constraint_names`,
  noms de contraintes séparés par `|`, caché) ;
- `TimetableQualityLine` (`timetable_quality_lines`, `timetable_solver`) : une ligne par enseignant qui
  a au moins un cours et par **profil d'élèves**, avec `resource_type`, `name`, `student_count` (1 pour
  un enseignant), `gap_minutes`, `tolerance_minutes` (`max_gap_hours_per_week` de la classe ou de
  l'enseignant) et `over_tolerance`. **Toutes les lignes sont produites, y compris celles à zéro trou** :
  les profils couvrent tous les élèves, et la somme des `student_count` égale leur nombre. La tuile
  `stats` en tire, par `resource_type`, `Σ(gap_minutes × student_count) / Σ student_count` — le
  dénominateur est toute la population — ; son `domain` ne doit jamais exclure les lignes à zéro.

`timetable_solver/models/__init__.py` importe désormais `timetable_quality` (et le paquet du module
importe `models`) : un `TransientModel` doit être connu au chargement pour entrer dans `MODEL_MAP` ; le
fichier n'importe le moteur (`klepsydrix_solver_py`) qu'à la lecture.

**Droits des nouvelles ressources.** Admin et Consultation reçoivent leurs droits par défaut
(`core/modules/security.py`), mais `sync_rights` ne tourne qu'à la mise à niveau d'un module : les
versions de `timetable_french` (1.0.1) et `timetable_solver` (1.1.1) ont été montées, sans script de
migration (aucun changement de schéma), pour que les bases existantes reçoivent ces lignes.

**Qualité et violations : calculées par le cœur Rust.** `klepsydrix_solver_core::course_placement::
quality` (lecture seule, comme `heatmap.rs`), relayé par deux fonctions PyO3 de `klepsydrix_solver_py`
(`course_placement_quality`, `course_placement_issues`), sur le problème collecté comme pour le score
détaillé (`course_placement_adapter._build_course_placement_problem`) :

- `timetable_quality(schedule, profiles)` : pour chaque enseignant et chaque profil, les cours placés
  qu'il suit, puis `constraints::weekly_gap_minutes_of` — le corps de `weekly_gap_minutes`, extrait tel
  quel et partagé avec les contraintes `Teacher/Division gap minimization` : jour par jour, entre le
  premier et le dernier cours, pire des semaines A et B (et plus tard la déduction du repas de BR-006).
  Un trou n'a donc **qu'une définition** ; un test vérifie que le trou d'un enseignant mesuré par le
  tableau de bord égale la pénalité `Teacher gap minimization` du score.
- `placement_issues(schedule)` : un seul `ScoreDirector` (machinerie incrémentale de `heatmap.rs`) ; pour
  chaque cours placé, on le retire (`do_change`) et on regarde si le score hard **s'améliore** — retirer
  un cours coûte 1 point (`penalize_unassigned_course`), toute autre règle stricte en coûte 1000 (§ 14.C) :
  un gain signifie que le cours participait à une violation. Le détail par contrainte (recalcul complet,
  `constraint_match_totals`) n'est fait que pour ces cours-là. Rien n'est cherché si le score hard est
  déjà nul. L'analyse de SolverForge (`analyze`) ne donne que des totaux par contrainte, pas les cours en
  cause : d'où cette méthode.

Toujours exécutés par SolverForge, côté serveur, quel que soit `timetable_solver.engine` : ce sont des
mesures, pas des résolutions, et Timefold n'en aurait qu'une seconde copie à maintenir.

**Profils d'élèves** (`timetable_quality.py::student_profiles`). Le problème de placement ne connaît
pas les élèves. Un profil réunit les élèves d'une même classe qui ont les mêmes parties de classe en
cours (`Student.class_parts`, liens sans date de fin) ; il porte son effectif. Côté Rust,
`quality::profile_attends` : un profil suit un cours qui vise sa classe entière (`division_ids`) ou l'une
de ses parties (`class_part_ids`, qui comprend celles des groupes du cours, voir
`course_placement_common.py`). Quelques centaines de profils au plus, là où un lycée compte des
milliers d'élèves. Les profils restent hors du modèle résolu : ils pourront y entrer le jour où l'on
voudra une contrainte de trous par élève, avec le même code.

#### Le menu guidé : pastilles d'état et compteurs dans le menu

*Statut : implémenté (décembre 2026) ; pastilles et compteurs sur la seule rubrique « Pré-rentrée », icône des assistants dans tout le menu.* Fonctionnel : `spec.md`,
« Menu de la pré-rentrée ».

Le menu réutilise les tuiles du tableau de bord, sans nouvelle déclaration de chiffres : un sous-groupe
désigne une tuile `step` par son `id`, et un compteur s'affiche à côté de l'écran que désigne le
`screen` d'une tuile `counter`. Deux clés de menu, lues par `NotebooksTree.vue` :

| Clé | Sur | Effet |
|---|---|---|
| `guided: true` | une rubrique (niveau 1) | active le guidage de cette rubrique ; sans elle, rien ne change |
| `step: "<id>"` | un sous-groupe (niveau 2) d'une rubrique guidée | pastille d'état de l'étape `<id>` (`todo`, `running`, `done`) |

```json
{"path": "$", "after": "timetable_root", "insert": [{"id": "prerentree_root", "title": "Pré-rentrée",
  "guided": true, "children": [
    {"id": "prerentree_structure", "title": "1. Structure", "step": "mefs", "children": []},
    {"id": "prerentree_controls", "title": "3. Contrôler", "children": []}, …]}]}
```

- `utils/tiles.ts::menuTiles(menu)` rassemble les tuiles de tous les panneaux `GenericDashboard` du
  menu filtré (le tableau de bord, l'écran « Qualité »…), dédoublonnées par `id` ; `guidedPlan(root,
  tiles)` en tire, pour une rubrique guidée, les étapes de ses sous-groupes, les compteurs utiles
  (ceux qui pèsent sur l'état d'une de ces étapes — `blocking` et `error` — et ceux dont l'écran est une
  feuille de la rubrique) et la liste des ressources à charger. Fonctions pures, testées par Vitest.
  Les tuiles `deferred` (calcul coûteux du moteur) sont ignorées : le menu ne lance jamais ce calcul.
- `composables/useMenuGuidance.ts` charge ces ressources avec `useQueries` sur le cache partagé
  (`genericCacheKey`, `fetchAllGenericItems`), seulement tant qu'une rubrique guidée est dépliée ou
  affichée en fenêtre (menu replié). Comme les listes, il suit donc toute invalidation du cache
  (`resource:mutated`, assistants qui déclarent `mutated_resources`) sans écouteur propre. Les états
  viennent de `stepState`, les nombres de `countMatching` : **mêmes fonctions, mêmes chiffres que le
  tableau de bord**. Une ressource illisible ou pas encore chargée ne donne ni pastille ni compteur.
- **Une entrée du menu = un composant, `components/MenuEntry.vue`**, employé par `NotebooksTree.vue`
  (racines) et `MenuBranch.vue` (tout le reste, § 15.S « Menu latéral récursif ») pour chaque entrée, à tous les niveaux (rubrique, sous-groupe, écran) et dans les deux affichages
  (menu déplié, fenêtre du menu replié). Il rend le libellé, la pastille d'état et le compteur qu'on
  lui passe, et **l'icône `play` de toute feuille `action`** — les assistants, qui écrivent en base —,
  quels que soient son niveau et sa rubrique, sans rien déclarer : la clé `action` suffit. Une règle
  d'affichage d'une entrée ne s'écrit donc qu'à un endroit. `MenuBranch.vue` ne garde que la place
  de l'icône dans chaque sorte d'entrée (elle remplace la puce ou le tiret, repérés par
  `:has(.menu-wizard-icon)`).

Les identifiants des écrans ne changent pas quand on les range dans des sous-groupes (opérations `move`
et `insert` dans un sous-groupe, § 28.B) : `services/screens.ts` recalcule leur chemin, et les liens des
tuiles et de l'assistant suivent. Seul le chemin de l'URL change.

#### Coût et limites assumées

- Le menu guidé charge, rubrique dépliée, les ressources de ses tuiles (`mefs`, `divisions`, `services`,
  `courses`, `trmd_syntheses` pour la pré-rentrée) — par le même cache que le tableau de bord et les
  listes, donc sans requête de plus quand ils les ont déjà chargées (fraîcheur d'une minute, § 15.B).
- Le tableau de bord charge en entier les ressources qu'il compte (cours, classes, services,
  enseignants…). C'est déjà ce que font les listes, avec le même cache : ouvrir ensuite une liste depuis
  le tableau de bord ne recharge rien. Les deux calculs du moteur (violations, qualité) sont différés.
- Pas de calcul arbitraire dans `ui.json` : toute règle métier devient un champ de modèle. C'est une
  contrainte voulue, qui garde `ui.json` déclaratif et rend chaque règle filtrable ailleurs.
- Le point « ressources dont les heures dépassent leurs créneaux disponibles » n'est pas livré : il
  demande un champ calculé fiable (alternances, périodes, indisponibilités) qui reste à écrire.

**Tests.** Backend : `test_modules_mechanism.py::test_tiles_are_inserted_by_other_modules_and_checked`
(insertion par un autre module, `id` en double, `id`/`type` manquants, `attributes` refusé),
`test_ui_menu_access.py::TestDashboardTiles` (filtrage tuile par tuile, panneau conservé),
`test_trmd_synthesis.py::TestTrmdLineDashboardFields`, `test_sts_export.py::TestLignesAuditTableauDeBord`,
`test_classroom_closure.py::test_unassigned_classroom_count_counts_group_requirements_only`,
`timetable_solver/tests/test_timetable_quality.py` (profils, classe dédoublée — la classe sans trou,
chaque élève avec un trou —, alternance A/B, dénominateur, égalité avec la contrainte, violations).
Frontend : `utils/tiles.test.ts` (calculs, dont la moyenne sur toute la population),
`components/GenericDashboard.test.ts` (chargement unique par ressource, disposition, état des étapes,
filtre par étape, lien vers la liste filtrée, tuile en échec isolée).

---

## 29. Import et Export Génériques (`core/data_exchange/`)

Chantier : [plan_import_export.md](archive/plan_import_export.md). Fonctionnel : spec.md, « Import et export
de données ». Lot 0 (droits sur toute lecture) : § 18.M.

### A. Découpage

| Fichier | Rôle |
|---|---|
| `core/data_exchange/formats/` | Lecteurs et écrivains **purs** (CSV, XLSX, ODS, TSV) : contenu ↔ en-tête et lignes, sans base ni modèle |
| `core/data_exchange/fields.py` | Catalogue des champs exportables et importables, **déduit du modèle** |
| `core/data_exchange/export.py` | Lignes d'un export, lues avec les droits de l'utilisateur |
| `core/data_exchange/external_ids.py` | Identifiants externes : complétion des lignes insérées en SQL brut, recherche (§ H) |
| `core/data_exchange/importer.py` | Moteur d'import : correspondance, conversions, relations, tout ou rien (§ I) |
| `core/data_exchange/wizard.py` | Assistant d'import (`wizard_data_imports`), conduit par `GenericWizard.vue` (§ J) |
| `core/data_exchange/settings.py` | Paramètre système `DATA_IMPORT_MAX_ROWS` |
| `core/models/export_template.py`, `core/models/data_import_mapping.py` | Modèles d'export, correspondances mémorisées (§ K) |
| `core/api/generic.py` | Routes `GET …/{ressource}/exchange_fields`, `GET …/{ressource}/import_action`, `POST …/{ressource}/export` |
| `frontend/src/components/DropdownMenuButton.vue` | Bouton à menu déroulant, partagé par les menus « Actions » de la liste et de la fiche, et par « Imprimer » (pied de page de la fiche) |
| `frontend/src/components/DataExportDialog.vue` | Export avec choix des colonnes et modèles d'export (§ K) |
| `frontend/src/utils/clipboardTable.ts` | Tableau ↔ texte séparé par des tabulations (presse-papiers) |
| `frontend/src/utils/dataExchange.ts` | Arbre des champs exportables, collage → fichier d'import (§ K) |

### B. Formats purs (patron § 15.AB)

Même séparation que les flux tiers : le lecteur ne connaît ni modèle ni règle métier, se teste sans
base (`test_data_exchange_formats.py`, 23 tests en moins d'une seconde) et lève une exception dédiée
(`DataExchangeFormatError`, une `ValueError`) dont le message est affichable tel quel.

- **CSV** : séparateur détecté (`csv.Sniffer`, repli sur le caractère le plus fréquent de la première
  ligne), UTF-8 avec ou sans BOM, repli Windows-1252 (fichier d'un Excel français). Écriture en UTF-8
  avec BOM, point-virgule et virgule décimale.
- **XLSX** : `openpyxl`, lecture `read_only` (pas de chargement complet) et `data_only` (valeur calculée,
  jamais la formule). Les dates reviennent en `datetime` : l'import les ramène à la date.
- **ODS** : `odfpy`. Les répétitions de cellules et de lignes (`number-columns-repeated`,
  `number-rows-repeated`, par lesquelles LibreOffice décrit le vide jusqu'au bout de la feuille :
  16 384 colonnes, un million de lignes) sont bornées et ne comptent que si une valeur les suit.
- **TSV** : le texte du presse-papiers des tableurs ; même écriture côté navigateur
  (`clipboardTable.ts`) et côté serveur (`tsv_format.py`).
- **Archives** : XLSX et ODS sont des ZIP. `check_archive` refuse une archive de plus de 200 Mo
  décompressée ou dont le taux de compression dépasse 200 (« bombe ZIP »), avant toute lecture.
- **Lignes** : la première ligne non vide est l'en-tête ; les lignes vides sont retirées, les lignes
  courtes complétées.

**Injection de formules.** Une cellule de texte qui commence par `=`, `+`, `-` ou `@` serait exécutée
par un tableur. Chaque écrivain la neutralise à sa façon : apostrophe en tête en CSV et TSV
(convention des tableurs, invisible à l'affichage), type texte forcé en XLSX (`cell.data_type = "s"` :
sans cela `openpyxl` enregistre toute chaîne commençant par `=` comme une formule) ; une cellule ODS
de type texte n'est jamais une formule. À la lecture, l'apostrophe ajoutée est retirée
(`unneutralize`) : un export se réimporte à l'identique.

### C. Catalogue des champs, déduit du modèle

`model_fields(model)` suit les règles du schéma publié (`make_pydantic_model`) et son ordre
(`field_order`, `ordered_names`) : un champ ajouté par un module y figure d'office, à sa place. Exclus :
`id`, les colonnes `private`, les binaires (type `LargeBinary` ou `info["type"]` binaire/image). Les
champs d'audit et calculés (`@exposed`) sont exportables mais pas importables. Un many2one est
reconnu par sa clé étrangère ; un champ lié qui recopie une clé étrangère (`ClassPart.division_id`,
la classe de la partition) connaît sa cible (`_related_target`), pour exporter son nom. Les libellés
sont ceux des modèles, traduits (`gettext`) ; les options `{value, label}` d'un champ de sélection
donnent les libellés exportés.

`resolve_path(model, "teacher_id/email")` résout un chemin : relations traversées puis champ final ;
`champ/id` désigne l'identifiant externe de la cible (lot 2).

### D. Export

`export_table(db, model, paths=…, ids=… | domain=…)` :
- **lignes désignées** (`ids`) : `browse()`, qui refuse un lot incomplet ; **recherche** (`domain`) :
  `read()`, qui filtre. L'interface envoie toujours des identifiants — la sélection, ou la liste
  filtrée telle qu'affichée : le filtrage de l'écran est évalué dans le navigateur (§ 15, filtres
  personnalisés), le serveur ne pourrait pas le reproduire ;
- **relations** : préchargées en une requête par niveau (`selectinload` en chaîne), avec les règles de
  lecture de l'utilisateur (§ 18.M). L'erreur d'un many2one illisible ne concerne que le chargement à
  la demande (`state.lazy_loaded_from`) : un chargement groupé laisse vide la cible illisible ;
- **noms affichés** : lus par lot en mode système (`_Names`), comme partout (§ 18.D) ;
- **valeurs** : affichées (libellé d'option, nom de la cible, noms séparés par « , ») ; un export
  compatible import (lot 2) écrit à la place les valeurs que l'import relira.

**Route** : `POST /api/generic/{ressource}/export` (`ExportPayload` : `fields`, `ids` ou `domain`,
`format`, `labels`, `import_compatible`). Deux contrôles, dans cet ordre : groupe « Export de
données » (`_require_exchange_group`, 403 avec le nom du groupe), puis droit de lecture sur le modèle
(`_check_class_access`). Réponse : le fichier, nommé par le serveur (`<ressource>_<date>_<heure>.<ext>`,
en-tête `Content-Disposition`), enregistré côté navigateur par le même `saveResponseAsFile` que
l'impression. Les routes d'échange sont enregistrées avant `/{item_id}` (sinon `exchange_fields`
serait pris pour un identifiant) et seulement pour les modèles réels (pas les `TransientModel`).

**Capacités** : `whoami` renvoie `capabilities: {export, import}` ; l'interface n'affiche le menu
« Importer / Exporter » qu'à qui peut s'en servir, le serveur revérifie à chaque appel.

### E. Interface

- **Section « Importer / Exporter »** du menu « Actions » de la liste (`GenericList.vue`, § 15.AK ;
  intitulé selon les capacités du compte : « Importer / Exporter », « Exporter » ou « Importer »).
  C'était d'abord un menu à part, pour lequel `DropdownMenuButton.vue` avait été extrait de
  `ReportPrintMenu.vue`. Absente d'une liste transitoire (`list_preview`, `title` vide). Infobulle
  et compteur sur le modèle de l'impression (sélection, sinon toute la liste).
- **Colonnes exportées** : les colonnes visibles qui correspondent à un champ du modèle, avec leurs
  libellés d'écran (`labels`).
- **Ctrl+C** (`copySelectionToClipboard`) : seulement pour la liste que l'utilisateur vient de toucher
  (`pointerdown` suivi par chaque liste : plusieurs listes sont affichées côte à côte en
  maître/détail, et toutes écoutent le clavier de la fenêtre), avec une sélection, sans texte
  sélectionné à l'écran, hors champ de saisie, et avec la capacité `export`.

### F. Mise à niveau des bases : ajouts du socle

Le socle n'a pas de numéro de version comme un module : une base existante ne recevait une colonne
ou un groupe du socle qu'à la prochaine montée de version d'un module. `upgrade.py::detect_core_changes`
compare désormais la base aux modèles (`schema.py::missing_schema`, lecture seule : tables et
colonnes) et aux groupes que calcule `compute_rights` ; `plan_for` l'ajoute au plan (`Plan.core_changes`),
qui déclenche alors la mise à niveau habituelle (sauvegarde, ajouts automatiques, droits). C'est ce
qui crée les deux groupes du lot 1 — et la colonne `external_id` du lot 2 — sur les bases existantes.

### G. Limites connues

- **Ctrl+V associe par position** : les colonnes collées doivent suivre l'ordre des colonnes visibles
  de la liste ; un champ obligatoire absent de ces colonnes (l'établissement d'un enseignant, par
  exemple) fait échouer le test, avec son libellé — passer alors par un fichier.
- **Une seule relation one2many par import** : un fichier ne peut remplir qu'une relation à plusieurs
  lignes à la fois (refus explicite sinon).
- **Lignes enfants cachées** : un import ne garde ni ne supprime un enfant one2many que
  l'utilisateur ne peut pas lire.
- **Un identifiant externe par enregistrement** (D2) : deux logiciels tiers ne peuvent pas désigner la
  même ligne chacun avec son propre code.
- **Champ lié qui recopie une clé étrangère** : exporté par le nom de sa cible, il ne passe pas en
  `champ/id` dans un export compatible import (rarement importable : ces champs sont le plus souvent
  en lecture seule).
- **Chromium installé en snap** : un test Playwright ne peut pas relire le fichier téléchargé (le
  navigateur confiné n'écrit pas dans le dossier de Playwright) ; `data-export.spec.ts` vérifie donc
  la réponse du serveur et l'événement de téléchargement.

### H. Identifiants externes : une colonne `external_id` par table

**Décision** ([plan](archive/plan_import_export.md), D1 et D2) : des identifiants externes façon Odoo, mais
dans **une colonne de chaque table**, plutôt qu'une table de correspondances (`ir_model_data`). La
suppression est automatique, la recherche se fait sur la table du modèle, sans écouteur ni
identifiant orphelin à nettoyer ; on renonce à plusieurs identifiants par enregistrement, un cas rare
ici (les échanges nationaux ont leurs assistants et leurs colonnes d'identifiants). Écartés aussi :
l'identifiant technique seul (un export de la base A réimporté dans B mettrait à jour les mauvais
enregistrements, sans erreur) et des clés primaires en UUID (migration de toutes les clés étrangères,
de l'API, du solveur, sans régler le cas des fichiers d'un autre logiciel).

- **Déclaration unique** sur `Base` (`declared_attr`, comme les champs d'audit, § 25) :
  `String(255)`, `unique=True`, nullable en base pour pouvoir être ajoutée à une table existante.
- **Attribué dès la création** par une valeur par défaut calculée côté Python (`_new_external_id`,
  qui lit le nom de la table dans `context.current_column`) : `__auto__.<table>_<12 hexadécimaux>`.
  L'ORM comme une insertion Core (`core/modules/data.py`) l'appliquent. **L'export ne fait donc que
  lire** — écart voulu avec Odoo, qui crée ses identifiants au moment de l'export (une écriture
  pendant une lecture : date de modification changée, mode exclusif, utilisateur en lecture seule
  qui écrit).
- **Insertions SQL brutes** (jeu de démonstration, tables qui viennent de recevoir la colonne) :
  `external_ids.backfill_external_ids` les complète, **en une requête par table**, le suffixe aléatoire
  étant tiré par le moteur pour chaque ligne (`lower(hex(randomblob(6)))` sous SQLite,
  `substr(md5(random()::text), 1, 12)` sous PostgreSQL ; repli ligne par ligne ailleurs). Une requête
  par ligne prenait des minutes sur la base de démonstration. Appelé à la fin de chaque mise à niveau
  (`upgrade.apply_plan`) et du jeu de démonstration ; filet de sécurité à l'export compatible
  (`ensure_external_ids`). Ces écritures sont des requêtes Core : ni date de modification ni auteur
  ne changent, et le mode exclusif (qui contrôle les objets de l'ORM au flush) ne s'en mêle pas.
- **Jamais modifiable par l'API générique** : absent des schémas de création et de modification
  (`EXTERNAL_ID_COLUMN`, même traitement que `AUDIT_COLUMNS`) et filtré par `clean_payload` ; masqué
  d'office dans les écrans (`App.vue::TECHNICAL_FIELD_KEYS`). Seuls l'import et le chargeur des données
  de modules le fixent.
- **Piège rencontré au démarrage** : le schéma de l'API, construit au chargement, lisait un paramètre
  système en chargeant l'objet entier, donc toutes ses colonnes, AVANT la mise à niveau de la base par
  défaut ; ajouter une colonne au socle empêchait le serveur de démarrer.
  `SystemSetting.get_system_setting_value` ne lit plus que la colonne `value`.

### I. Moteur d'import (`core/data_exchange/importer.py`)

- **Cibles** (`resolve_target`) : `id` (identifiant externe), un champ importable, `champ/id` (cible
  désignée par son identifiant externe), `relation/champ` et `relation/id` pour l'enfant d'une
  relation one2many possédée. Champ calculé, cible en double, plusieurs relations one2many dans un
  même import : refusés avant toute lecture (`ImportMappingError`).
- **Correspondance proposée** (`suggest_mapping`) : nom technique, puis libellé, après normalisation
  (accents et casse retirés) ; une cible ne sert qu'une fois.
- **Regroupement** : une ligne dont les colonnes du parent sont vides continue l'enregistrement
  précédent ; ses colonnes d'enfant forment une commande one2many.
- **Conversions** (`convert_scalar`) selon le type Python de la colonne : booléens (oui/non, vrai/faux,
  1/0, x…), entiers et décimaux (virgule ou point, espaces de milliers), dates (`JJ/MM/AAAA`,
  `AAAA-MM-JJ`, `datetime` d'un classeur), heures, sélections (valeur, libellé ou membre d'énumération),
  texte (un code saisi comme nombre dans un tableur, `12.0`, redevient `12`). Le type d'un champ lié
  est celui de la colonne cible.
- **Relations** (`_Resolver`) : par nom affiché, parmi les identifiants **lisibles** (requête filtrée
  par § 18.M), noms lus en mode système par lot ; nom exact, puis sans la casse ; introuvable ou ambigu
  → erreur qui conseille la colonne `…/id`. Par identifiant externe : `find_by_external_id` lit la
  colonne sans filtre (requête sur la table, pas sur l'entité), puis `db.get()` vérifie que
  l'utilisateur peut lire l'enregistrement — sinon « introuvable », sans révéler qu'il existe.
- **Écriture** : `Model.create()` ou `instance.update()`, donc droits, `@constrains`, cascades, mode
  exclusif — aucune règle métier réécrite. Un champ obligatoire absent d'une création est signalé par
  son libellé (`_missing_required`) plutôt que par l'erreur brute de la base.
- **One2many** : commandes de `CRUDMixin._apply_owned_collection_commands` (dict avec `id` : mise à
  jour, sans `id` : création, enfant absent : suppression). Par défaut, les enfants existants que le
  fichier ne mentionne pas sont repassés en identifiants nus (« garder tel quel ») ;
  `replace_children` les laisse de côté, donc les supprime, et le rapport les compte. Seuls les
  enfants **lisibles** sont concernés : un enfant caché n'est ni gardé ni supprimé par l'import.
- **Tout ou rien, toutes les erreurs** : chaque enregistrement est isolé dans un `begin_nested()` ;
  à la fin, la moindre erreur (ou le mode Test) annule la transaction (`db.rollback()`). Deux
  conditions, découvertes en écrivant les tests :
  - `CRUDMixin` appelait `db.rollback()` sur toute erreur d'écriture, ce qui annule la transaction
    ENTIÈRE, savepoints compris : il ne le fait plus à l'intérieur d'un point de sauvegarde
    (`_rollback_unless_nested`), où l'appelant décide ;
  - **piège du pilote Python de SQLite** : en mode de transaction historique, il n'ouvre une
    transaction qu'avant une écriture ; un `SAVEPOINT` en première instruction devient la transaction
    elle-même, et son `RELEASE` la VALIDE — le test « à blanc » écrivait pour de bon.
    `database.ensure_transaction_begun(db)` ouvre une vraie transaction (`BEGIN`) avant les points de
    sauvegarde. Sans effet sur PostgreSQL. À appeler par tout code futur qui utilise
    `begin_nested()` sur une session fraîche.
- **Plafond** : paramètre système du socle `DATA_IMPORT_MAX_ROWS` (`core/data_exchange/settings.py`,
  déclaré avec les modèles du socle), 10 000 lignes par défaut, contrôlé avant toute écriture.

### J. Assistant d'import (`core/data_exchange/wizard.py`) et export compatible import

- **`WizardDataImport`** (`wizard_data_imports`), `TransientModel` du socle conduit par
  `GenericWizard.vue` — aucun composant dédié. `GenericList.vue` l'ouvre dans une `BaseModal` depuis le
  menu « Importer / Exporter » ; l'enregistrement initial reçoit `target_resource`, que chaque étape repasse au
  serveur (`rpcParams`), comme le fichier (patron § 15.AB : le fichier transite par le formulaire).
- **Étapes construites pour la ressource** : `GET /api/generic/{ressource}/import_action` (groupe
  « Import de données » exigé) renvoie l'action, dont la liste des champs de la correspondance
  (`importable_targets`) dépend du modèle ; l'option « Remplacer les lignes enfants » n'apparaît que
  si le modèle a une relation one2many. La correspondance est un `list_preview` éditable (colonne
  « Champ » à options statiques) : le widget existant suffit.
- **Appels** : `rpc_analyze` (en-têtes, exemple de valeur, correspondance proposée), `rpc_test` (import
  à blanc), `rpc_import` (import réel) — même calcul (`import_table`). Chacun exige le groupe
  (`AccessDeniedError` → 403), et le droit d'écriture sur l'assistant, que `core/security.json` donne
  au groupe d'import (clé `access`). Le rapport est rendu en HTML (erreurs par ligne et colonne), et
  aussi renvoyé structuré (`test_report`, `result_report`) pour les tests.
- **Après l'import**, la liste émet `resource:mutated` : App.vue recharge la liste et ses caches.
- **Export compatible import** (menu « Exporter pour réimporter ») : `compatible_paths` ajoute la
  colonne `id`, passe les relations en `champ/id`, ajoute `relation/id` devant les colonnes d'enfants ;
  `_child_rows` écrit une ligne par enfant one2many, colonnes du parent sur la première seulement —
  exactement ce que l'import relit (`test_data_exchange_import.py::TestOne2many::test_round_trip…`).
- **Mise à niveau** : `detect_core_changes` compare aussi les droits voulus aux lignes
  `ir_model_access` en base. Un assistant du socle n'a pas de table : sans cette comparaison, ses
  droits n'arrivaient sur une base existante qu'à la prochaine mise à niveau d'un module (constaté
  en vérifiant l'assistant dans le navigateur).

### K. Lot 3 : choix des colonnes, modèles d'export, correspondances mémorisées, Ctrl+V

- **Fenêtre d'export** (`frontend/src/components/DataExportDialog.vue`) : seul composant propre au
  chantier, parce qu'un téléchargement de fichier et un arbre chargé au fil des dépliages ne rentrent
  pas dans `GenericWizard.vue` (qui ne sait que renvoyer du JSON d'une étape à l'autre). L'arbre lit
  `GET /api/generic/{ressource}/exchange_fields` de la liste, puis de chaque cible dépliée (droit de
  lecture sur la cible exigé) ; profondeur bornée à trois (`utils/dataExchange.ts::MAX_PATH_DEPTH`).
  La logique pure (chemins, libellés, colonnes d'un modèle dont un chemin a disparu, collage) est dans
  `utils/dataExchange.ts`, testée par Vitest. Le suivi des relations côté serveur est celui du § D (une
  requête par niveau, droits du § 18.M).
- **Modèles d'export** (`core/models/export_template.py`, ressource générique `export_templates`) :
  patron de `CustomFilter` — propriétaire injecté par `create()` (anti-usurpation), jamais réassigné
  par `update()`, invariant vérifié par un `@constrains()`, chemins validés à l'enregistrement par
  `resolve_path`. Droits dans `core/security.json` : le groupe « Export de données » lit ses modèles et
  ceux partagés (`["|", user_id = user.id, is_shared]`) et n'écrit que les siens (`user_id = user.id`,
  deux lignes de droits) ; Consultation lit les siens et ceux partagés (override). Exempté du mode
  exclusif (préférence d'affichage), non importable. L'interface passe par l'API générique (lecture,
  création, suppression) : aucune route dédiée.
- **Correspondances mémorisées** (`core/models/data_import_mapping.py`) : clé (ressource, empreinte
  SHA-256 de l'en-tête normalisé — accents, casse, espaces). Écrites après un import **réussi**
  (`wizard._remember_mapping`), relues par `rpc_analyze` (`_remembered_mapping`, qui écarte un chemin
  devenu invalide) ; mémoire technique, lue et écrite en mode système, partagée par la base.
- **Ctrl+V** (`GenericList.vue::onPaste`, événement `paste` du document) : mêmes conditions que Ctrl+C
  (liste que l'utilisateur vient de toucher, pas de champ de saisie) plus la capacité `import`.
  `pasteToImportUpload` transforme le collage en fichier texte séparé par des tabulations dont
  l'en-tête porte les **noms techniques** des colonnes visibles — que `suggest_mapping` reconnaît à
  coup sûr, là où les libellés d'écran (`overrideLabel`) peuvent différer de ceux du modèle. Une
  première ligne égale aux en-têtes de la liste est retirée. Le fichier est passé à l'assistant **à son
  ouverture** (`openImportWizard({data_file})`) : `GenericWizard.vue` ne lit son état initial qu'une
  fois, à sa création.
- **`acting_user(db)`** (`core/access_control.py`) : depuis que les `@constrains` tournent en mode
  système (§ 18.M), `current_user(db)` y vaut `None` ; un contrôle qui dépend de la PERSONNE (ex.
  `CustomFilter._validate_domain`, qui compile un domaine `user.id` pour l'auteur du filtre) lit
  `acting_user`, l'utilisateur pour le compte duquel `sudo` travaille. Jamais pour un contrôle de
  droits. Seul cas trouvé dans le code (recherche des lectures de l'utilisateur courant).

### L. Tests

- `backend/tests/test_export_templates.py` : modèles privés et partagés (visibilité, modification et
  suppression par l'auteur seul, propriétaire jamais usurpé), chemins validés, chemin disparu toléré ;
  correspondance mémorisée après un import réussi puis reproposée pour le même en-tête (à la casse
  près), rien de mémorisé après un échec.
- `frontend/src/utils/dataExchange.test.ts` : chemins et libellés de l'arbre, profondeur, colonnes
  d'un modèle dont un chemin a disparu, collage (association par position, en-tête retiré, colonnes en
  trop, collage vide).
- `frontend/e2e/data-paste-and-templates.spec.ts` : coller trois lignes ouvre l'assistant, test puis
  import ; modèle d'export enregistré, réappliqué, et colonnes exportées en conséquence.
- `backend/tests/test_external_ids.py` : colonne sur toutes les tables des modèles, attribution à la
  création (ORM et Core), unicité entre deux bases, balayage idempotent, ajout de la colonne et de
  l'index à une base existante, ni modifiable par l'API ni perdue à la mise à jour, export sans
  écriture.
- `backend/tests/test_data_exchange_import.py` : correspondance, création et mise à jour, réimport sans
  doublon, identifiant inconnu puis resynchronisation, identifiant en double, relations (nom exact,
  identifiant, introuvable, ambigu, many2many), conversions, tout ou rien avec erreurs des lignes
  suivantes, mode Test (y compris le piège SQLite), plafond, modèle non importable, one2many (ajout,
  remplacement compté, aller-retour d'un export compatible), droits, champ obligatoire nommé ;
  savepoints sous PostgreSQL quand il est configuré.
- `frontend/e2e/data-import.spec.ts` : import valide (test puis import, liste rafraîchie), fichier
  fautif (erreurs, rien d'écrit), réimport par `id` qui met à jour.
- `backend/tests/test_data_exchange_formats.py` : allers-retours des quatre formats, types, CSV
  (séparateurs, encodages, guillemets), neutralisation des formules, feuilles, répétitions ODS,
  fichiers abîmés, archives trop grosses et bombe ZIP.
- `backend/tests/test_data_exchange_export.py` : catalogue (libellés, exclusions, champ ajouté par un
  module, chemins), valeurs affichées, ordre demandé, collections, champ lié, suivi de relations, coût
  borné (une requête par niveau), droits (lot désigné incomplet refusé, recherche filtrée, cible
  illisible).
- `backend/tests/test_data_exchange_rights.py` : par HTTP, avec un compte connecté — groupe et droit de
  lecture exigés, domaine appliqué, formats, catalogue, capacités de `whoami`, Admin impliquant les
  deux groupes.
- `backend/tests/test_modules_upgrade.py::TestCoreChanges` : détection puis application des ajouts du
  socle.
- `frontend/src/utils/clipboardTable.test.ts` et `frontend/src/components/GenericList.dataExchange.test.ts`
  (menu selon la capacité, colonnes et ordre exportés, Ctrl+C).


## 30. Charte graphique : jetons, typographie, icônes

Mise en œuvre le 2026-12-23 des recommandations R1 à R6 de l'audit design
([audit_design_rgaa.md](archive/audit_design_rgaa.md), § 1.4, maquettes avant/après comprises). Ce
paragraphe fixe les règles durables ; l'audit garde le constat et la justification.

### A. Jetons de couleur à deux niveaux (`frontend/src/assets/tokens.css`)

- **Primitives** (`--mist-*`, `--zinc-*`, `--teal-*`, `--red-*`, `--green-*`, `--amber-*`) : la
  palette brute. `--mist-*` (« brume ») sont des gris légèrement teintés de sarcelle, neutres du
  thème clair ; `--zinc-*` sert aux thèmes sombre et strict.
  Elles ne servent **que** dans `tokens.css`, pour définir les jetons sémantiques.
- **Jetons sémantiques** (`--color-*`) : les seuls employés par les composants. Chacun dit à quoi il
  sert, pas quelle couleur il a :

  | Famille | Jetons | Usage |
  |---|---|---|
  | Surfaces | `--color-bg-canvas`, `-bg-subtle`, `-bg-muted`, `--color-surface`, `-surface-raised`, `--color-hover`, `--color-overlay` | fond de page (teinté, sous les cartes) ; en-têtes de tableau ; zones secondaires ; cartes, panneaux, champs, barre du haut ; menus, modales, notifications ; survol ; voile de modale |
  | Bordures | `--color-border`, `-border-strong`, `-border-control`, `--color-card-border` | séparateurs ; séparateurs lisibles et boutons neutres ; **bordure de champ, ≥ 3:1** sur la carte comme sur le fond ; contour de carte (transparent en clair, l'ombre suffit) |
  | Menu latéral | `--color-nav-*` (`bg`, `surface`, `text`, `text-strong`, `muted`, `hover`, `active-bg`, `indicator`, `border`, états) | surface claire (sombre en thème sombre) ; voir « Ambiance » ci-dessous |
  | Teintes de module | `--hue-<nom>`, `--hue-<nom>-subtle`, `--hue-<nom>-ink` (`teal`, `slate`, `violet`, `raspberry`) | teinte d'un module de la suite (barre, pastille, bande ; ≥ 3:1), fond pâle, encre sur ce fond (≥ 4,5:1) ; voir « Une couleur par module » |
  | Textes | `--color-text`, `-text-secondary`, `-text-muted`, `-text-disabled`, `-text-on-accent` | tous ≥ 4,5:1 sur les fonds clairs, y compris `--color-bg-muted` |
  | Accent | `--color-accent`, `-accent-hover`, `-accent-subtle`, `-accent-subtle-hover`, `-accent-border`, `--color-on-accent-subtle`, `--color-focus-ring` | action principale, sélection, liens, focus — **rien d'autre** |
  | États | `--color-{success,warning,danger,info}` + `-bg` et `-border`, `--color-danger-hover` | texte, fond pâle et bordure de chaque état |

- **Accent : « sarcelle » `#0F766E`** (sombre : `#2DD4BF`), retenu le 2026-12-23. Aucun bleu : le
  Système de design de l'État (DSFR, bleu France, police Marianne) est réservé aux services de
  l'État, et un bleu proche en donnerait l'apparence (audit, § 1.4 R2). L'état « info » reprend
  l'accent.
- **Usage réservé de l'accent** : un seul bouton plein par zone (`BaseButton variant="primary"`) ;
  les boutons secondaires sont neutres ; les titres de section sont en `--color-text`, sans
  majuscules ni barre colorée ; un élément actif du menu ou une ligne sélectionnée prend
  `--color-accent-subtle` (avec un liseré `inset 3px 0 0 var(--color-accent)` dans le menu).
- **Couleurs données** : les couleurs qu'un utilisateur choisit pour un enregistrement (classe,
  matière…) sont stockées en base et affichées telles quelles ; elles vivent dans
  `utils/recordColors.ts` (`DEFAULT_RECORD_COLOR`, `RECORD_COLOR_PALETTE`), hors des jetons.
- **Garde** : `src/designTokens.test.ts` échoue sur toute couleur littérale (`#hex`, `rgb(a)`,
  `hsl(a)`, `white`/`black`) hors de `tokens.css` et d'une courte liste motivée
  (`recordColors.ts` ; repères dessinés sur l'image de la webcam ; HTML collé dans une autre
  application par `llm_base/copy.ts` ; panneaux du visualiseur d'emploi du temps
  `modules/timetable_base/` et `timetable_solver/`, hors périmètre de l'audit, dont seul l'indigo a
  été remplacé). Il vérifie aussi que toute variable `var(--x)` employée est définie quelque part.
  Il remplace la règle stylelint envisagée par l'audit, sans nouvelle dépendance.

### B. Surfaces, focus, formes et typographie (R3, R4, R6)

- **Champs** : fond `--color-surface` (blanc) et bordure `--color-border-control` (≥ 3:1, RGAA
  3.3), jamais un aplat gris sur un fond gris. Les groupes du formulaire ne sont plus des cartes :
  un titre, puis un filet (`.form-layout-group + .form-layout-group`).
- **Focus** : règle globale `:focus-visible { outline: 2px solid var(--color-focus-ring);
  outline-offset: 2px }` dans `main.css`. Un composant qui masque l'outline natif (case cachée
  de `BaseToggle`, par exemple) reporte cet anneau sur l'élément visible.
- **Contrôles natifs** : `accent-color: var(--color-accent)` et `color-scheme` selon le thème.
- **Effets** : ni dégradé décoratif, ni verre dépoli (`backdrop-filter`), ni halo coloré. Les
  ombres `--shadow-sm/md/lg` sont réservées aux éléments flottants ; `--shadow-card` détache une
  carte du fond de page (aucune en strict). `prefers-reduced-motion` coupe les animations.
- **Rayons** : trois jetons, `--radius-control` (6 px : champs, boutons), `--radius-container`
  (12 px : cartes, menus, modales), `--radius-pill` (étiquettes, badges). Le thème strict les met à 0.
- **Ambiance** (audit § 5 : piste A, puis piste D, retenues le 2026-12-23) : des plans au lieu d'un
  écran tout blanc découpé par des filets, et une couleur par module.
  - **Menu latéral clair** (`--color-nav-*`). `NotebooksTree.vue` redéfinit sur `.sidebar` les jetons
    sémantiques (texte, survol, accent, focus, états) à partir de ces jetons : tout ce qui est posé
    dans le menu (pastilles d'état de `MenuEntry`, logo, bouton de repli) suit sans règle
    particulière. (La piste A l'avait fait sarcelle foncé, jugé trop prenant ; ce mécanisme permet de
    changer de surface en ne touchant que les jetons.)
  - **Fond de page teinté** (`--color-bg-canvas`) et **panneaux en cartes** : `SplitPanel.vue` met
    chaque panneau dans une carte blanche (`--shadow-card`, `--radius-container`) avec une marge et
    un espace de 12 px entre cartes (qui porte la poignée de redimensionnement) ; un panneau « nu »
    (`GenericDashboard`, qui dessine ses propres cartes, ou tout panneau `"bare": true` dans
    `ui.json`, comme le visualiseur, § 15.AL) n'en reçoit pas.
  - **Pas de titre d'écran au-dessus des cartes** (essayé puis retiré à la demande : place perdue,
    doublon du fil d'Ariane, qui garde le `<h1>`) ; titre de fiche en `--text-lg` gras ; barre
    d'accent sur la ligne choisie d'une liste.
  - **Listes** : barre d'actions, pagination et en-tête de colonnes sur le blanc de la carte (aucun
    fond teinté) ; **pas de filets verticaux** entre colonnes, un seul filet sous l'en-tête (qui
    prend une ombre légère quand le tableau défile, `.table-wrapper.is-scrolled`) ; libellés
    d'en-tête en 12 px gras **à l'encre du module** (`var(--hue-ink)`), calés comme leurs valeurs (à
    droite pour un nombre ou une durée) ; flèche de tri à la teinte du module sur la colonne triée,
    flèche d'indice au survol des autres ; frontière de redimensionnement visible au survol.
  - **Grilles horaires** (visualiseur, vœux et contraintes) : barre de filtres et barre latérale
    des cours à planifier (`.app-sidebar`) sur fond blanc ; fond
    de grille, en-têtes des jours et colonne des horaires (`--color-grid-bg`, `--color-grid-header`)
    et hachures des créneaux fermés (`--color-hatch-light`, `--color-hatch-dark`) restent en **gris
    neutres** (`zinc`), hors de la teinte « brume » : une absence ne doit pas paraître verte.
- **Une couleur par module** (audit § 5.6, piste D). Chaque module de la suite Skolastix a une
  teinte, et une seule : Klepsydrix (tout ce qui est codé aujourd'hui) en `teal`, les entrées
  communes à la suite (Tableau de bord, Import / exports, Paramètres) en `slate` ; les modules à
  venir prendront par exemple `violet` (Notes) et `raspberry` (Absences). Jamais de bleu (DSFR) ni
  de rouge (réservé aux erreurs).
  - **Déclaration** : la clé `borderColor` d'une **racine** du menu, dans le `ui.json` du module, par
    un **nom** de la palette (jamais un code libre). Ancienne clé du « liseré d'onglet », reprise pour
    cet usage ; les valeurs éparses des sous-entrées ont été retirées. `test_ui_json.py` refuse un
    nom hors palette ou une teinte sous une racine. Une valeur absente ou inconnue retombe sur `slate`.
  - **Application** : `NotebooksTree.vue::hueClass` pose la classe `hue-<nom>` (définie dans
    `main.css`) sur chaque racine du menu et sur la zone principale (d'après la racine de l'écran
    actif) ; tout ce qui est dedans lit `--hue`, `--hue-subtle` et `--hue-ink`.
  - **Repérage seulement** : pastille d'icône des racines (pleine pour la rubrique de l'écran),
    entrée active du menu (fond pâle, encre, barre), **bande de 4 px** en tête de la zone principale,
    onglet actif d'une fiche (`var(--hue, var(--color-accent))`). Ni icône ni nom de module en tête
    d'écran (place perdue). **Les actions ne changent jamais de couleur** : boutons, cases, ligne
    choisie restent à l'accent dans tous les modules, et les couleurs d'état gardent leur sens.
- **Cibles** : `--target-min` (24 px, WCAG 2.2 critère 2.5.8) pour tout bouton qui n'affiche qu'une
  icône (retrait d'étiquette, réordonnancement, pagination…).
- **Typographie** : **Inter**, police variable hébergée avec l'application
  (`assets/fonts/inter-roman-latin*.woff2`, licence SIL OFL dans `assets/fonts/LICENSE-Inter.txt`),
  sans aucun appel à Google Fonts (RGPD, version de bureau hors ligne). Six tailles, et rien sous
  12 px : `--text-xs` 12, `--text-sm` 13, `--text-md` 14, `--text-lg` 16, `--text-xl` 20,
  `--text-2xl` 24. Chiffres à chasse fixe (`tabular-nums`) dans les tableaux et compteurs.

### C. Icônes (`components/BaseIcon.vue`, `components/icons.ts`)

- **Une seule famille** : tracés au trait de 2 px sur une grille de 24, style Feather/Lucide
  (tracés repris de Feather, licence MIT), dans `icons.ts`. `BaseIcon` les rend en `currentColor`,
  à la taille `--icon-size` (16 px par défaut, 18 px dans le menu). Elle remplace l'ancien
  `MenuIcon.vue`, dont les anciens noms (`school`, `user-tie`…) restent acceptés comme alias.
- **Ni emoji ni glyphe Unicode comme icône** (☀️, 🗄️, ✏️, 📥, ▼, ×, ✓…) : leur rendu change selon
  le système, ils ignorent le thème et les lecteurs d'écran les prononcent. Ajouter une icône, c'est
  ajouter un tracé à `icons.ts`. L'audit proposait la bibliothèque `lucide-vue-next` : le jeu
  existant de `MenuIcon` couvrait déjà ce style, il a été étendu plutôt que d'ajouter une dépendance.
- **Accessibilité** : `BaseIcon` est décorative par défaut (`aria-hidden="true"`) ; avec la prop
  `label`, elle devient une image nommée. Un bouton qui n'affiche qu'une icône porte un
  `aria-label` (en plus de son `title`).

### D. Hors de l'application : site, logos, version de bureau

- **Source unique** : le favicon `frontend/public/favicon.svg` (sablier blanc sur carré
  `#0F766E`). `branding/build.sh` en dérive tout le reste : logos du forum Discourse
  (`branding/discourse/`, SVG avec le mot « Skolastix » vectorisé en Inter par
  `branding/make_logos.py`, puis PNG 1x et 2x), `site/public/favicon.svg` et `logo.svg`, l'icône
  de la zone de notification (`desktop/skolastix_desktop/resources/icon.png`) et l'icône Windows
  (`desktop/windows/skolastix.ico`, 16 à 256 px). Changer de couleur d'accent, c'est modifier le
  favicon et la constante `ACCENT` de `make_logos.py`, puis relancer le script.
- **Site public** : `site/.vitepress/theme/custom.css` reprend l'accent (`--vp-c-brand-*`), sans
  dégradé ni halo. En thème sombre, comme dans l'application, les boutons sont `#2DD4BF` avec un
  texte `#18181B` (un texte blanc sur l'accent clair serait illisible). La police est déjà Inter
  (celle de VitePress). La coloration syntaxique des blocs de code suit aussi la charte
  (`site/.vitepress/shikiThemes.ts`, à la place des thèmes GitHub violets et bleus de VitePress) :
  sarcelle pour les commandes et les clés, zinc pour le texte et les chaînes, ambre pour les
  variables, tous ≥ 4,5:1 sur le fond des blocs.
- **Captures de la documentation** : `npm --prefix frontend run docs:screenshots:chef` et
  `docs:screenshots:superadmin` (§ 27.H) ; à relancer après toute évolution visible de la charte.


## 31. Accessibilité (RGAA 4.1, niveau AA)

Mise en œuvre le 2026-12-23 des recommandations du chapitre 2 de l'audit
([audit_design_rgaa.md](archive/audit_design_rgaa.md), avec ses maquettes). Ce paragraphe fixe les
mécanismes réutilisables ; tout nouveau composant s'y conforme.

### A. Structure de page

- **Régions** : la coquille (`NotebooksTree.vue`) rend `<nav aria-label="Menu principal">` (menu
  latéral), `<header>` (barre du haut, avec le fil d'Ariane en `<nav aria-label="Fil d'Ariane">`) et
  `<main id="main-content">`.
- **Titres** : le dernier élément du fil d'Ariane est le `<h1>` de l'écran ; le titre d'une fiche
  est un `<h2>`, ses groupes des `<h3>` (`role="group"` nommé par ce titre). Une fenêtre modale a
  son titre en `<h2>`.
- **Lien d'évitement** « Aller au contenu » : premier élément atteint par Tab, il place le focus
  sur `<main>`.
- **Titre de l'onglet** : `composables/usePageTitle.ts` compose « enregistrement — écran —
  Skolastix ». La coquille pose l'écran (`setPageScreen`), le formulaire en panneau
  l'enregistrement (`setPageRecord`), chaque page hors coquille (connexion, mot de passe, console
  d'administration) son nom.

### B. Contrat d'accessibilité des widgets de formulaire

`FormLayoutGrid` (dans `GenericForm.vue`) donne à chaque champ un id unique
(`<formId>-f-<clé>`), un `<label for>` relié et un id de libellé. Il transmet à tout widget, natif
ou non, le même contrat :

| Prop | Rôle |
|---|---|
| `inputId` | id du contrôle focusable, cible du `<label for>` |
| `labelId` | id du libellé ; un widget composite le reprend en `role="group" aria-labelledby` |
| `describedBy` | ids de l'aide et du message d'erreur (`aria-describedby`) |
| `invalid` | champ en erreur (`aria-invalid="true"`) |

Hors formulaire (cellule de liste), un widget est nommé par `ariaLabel` (libellé de la colonne).
Un nouveau widget du registre déclare ces props et les pose sur son contrôle principal.

- **Libellé** : le `<label>` ne contient que le texte et l'astérisque (`aria-hidden`, l'obligation
  étant annoncée par `aria-required`) ; l'aide « ? » (`BaseTooltip`, bouton nommé, bulle
  `role="tooltip"` reliée par `aria-describedby`) et le badge « Modifié » sont à côté. Une légende
  « Les champs marqués d'un astérisque (*) sont obligatoires » ouvre tout formulaire qui en a.
- **Erreurs** : un champ obligatoire vide affiche son message sous le champ (`fieldErrors`),
  relié par `aria-describedby`, avec `aria-invalid` ; le focus y est envoyé et l'onglet qui le
  contient s'ouvre. Le message disparaît dès que le champ est renseigné. Les champs natifs gardent
  en plus la validation du navigateur.

### C. Composants interactifs (motifs WAI-ARIA)

- **Fenêtres modales** : `composables/useDialogFocus.ts`, utilisé par `BaseModal` et par
  `GenericForm` en mode modale. `role="dialog"` (ou `alertdialog` pour `ConfirmModal`, focus sur
  « Annuler »), `aria-modal`, nom par le titre ; focus placé dans la fenêtre à l'ouverture, piégé
  (Tab tourne), rendu à l'élément d'origine à la fermeture ; Échap ferme, sauf si une liste ouverte
  dans la fenêtre l'a déjà consommé (`preventDefault`).
- **Menus** (`DropdownMenuButton`) : motif « menu button » (`aria-haspopup`, `aria-expanded`,
  flèches, Début/Fin, Échap qui rend le focus).
- **Listes de choix** (`SearchableSelect`, `SearchableMultiSelect`) : motif « combobox » (`role`,
  `aria-expanded`, `aria-controls`, `aria-activedescendant` ; options `role="option"` avec
  `aria-selected`) ; Échap ne ferme que la liste ouverte, Tab la ferme ; effacer et retirer une
  étiquette sont de vrais boutons nommés.
- **Onglets du formulaire** : `role="tablist"` / `tab` / `tabpanel`, un seul arrêt de tabulation,
  flèches, Début et Fin.
- **Liste générique** : lignes focusables (tabindex itinérant), flèches et Début/Fin, Entrée ouvre
  la ligne comme un clic, Espace la sélectionne ; la case de sélection pilote la sélection
  (« Sélectionner « nom » ») ; le tri est un bouton dans l'en-tête, avec `aria-sort` sur la colonne
  triée ; arbres et regroupements se déplient par des boutons `aria-expanded`.
- **Interrupteur** (`BaseToggle`) : `role="switch"` ; **couleur** (`ColorSwatchPicker`) : bouton
  nommé « Couleur : Bleu », grille de pastilles nommées parcourue aux flèches.
- **Messages de statut** : le conteneur des notifications est une région vivante polie ; une
  erreur est `role="alert"`, un succès ou une info `role="status"`, avec une icône qui double la
  couleur.

### D. Présentation

- **Focus visible** : anneau global `:focus-visible` (§ 30.B). Un composant qui masque l'outline
  natif reporte l'anneau sur l'élément visible (piste de l'interrupteur, cadre du many2many, ligne
  de liste) ; seuls les conteneurs de dialogue et `<main>`, cibles de focus de dernier recours,
  n'en ont pas.
- **Zoom à 200 %** : sous 1 024 px de large, le menu latéral se replie et la barre du haut ne garde
  que ses icônes ; sous 560 px de large, un formulaire passe sur une colonne (requête de conteneur
  sur `.form-body`, dans `main.css` : le compilateur des styles « scoped » ne traite pas `:deep()`
  dans `@container`).
- **Tests** : `BaseModal.test.ts`, `GenericForm.a11y.test.ts`, `GenericList.keyboard.test.ts`,
  `DropdownMenuButton.test.ts`, `BaseTooltip.test.ts`, `ColorSwatchPicker.test.ts`.

### E. Widgets de relation et widgets de champ (chapitre 3 de l'audit)

Mise en œuvre le 2026-12-23 des lots 5 et 7 de l'audit (§ 3.1 à 3.12, récapitulés au § 3.14).

**Choix du widget d'un champ relationnel** (depuis le 2026-12-28, comme Odoo ; démarche et
maquettes : archive/proposition_widgets_relationnels.md). Une seule règle,
`widgets/registry.ts::resolveWidget(nom, champ, contexte)`, appelée par `FormLayoutGrid` (fiche) et
`GenericList` / `GenericListRow` (cellule) :

1. le widget déclaré — `widget` de la vue (`ui.json`), sinon celui du modèle (`info`) — s'il existe
   dans ce contexte (`contexts`) et accepte la nature du champ (`types`) ;
2. sinon le **défaut de sa nature**, lue dans le schéma par `fieldKind` : many2one (`resource`),
   many2many (`resource`, type `multiselect`), one2many (`resource` + `parentField`) ;
3. sinon aucun : le champ est rendu d'après son type (texte, nombre, liste de valeurs fixes…).

Un widget déclaré sur une nature qu'il n'accepte pas cède la place au défaut, avec un avertissement
en console (une fois par champ). `widgetParams` ne porte que les options du widget choisi, jamais
un autre rendu.

| Widget | Nature | Contextes | Rendu |
|---|---|---|---|
| `many2one` | many2one | fiche, cellule | `SearchableSelect` (défaut) |
| `many2many_tags` | many2many | fiche, cellule | `SearchableMultiSelect`, étiquettes (défaut) |
| `many2many` | many2many | fiche | `Many2ManyOrderedList`, liste : colonnes, ajout par recherche, retrait annulable, poignée |
| `one2many` | one2many | fiche | `OwnedRelationField` + `embedded` : liste générique intégrée, éditable, brouillon jusqu'à l'enregistrement (défaut en fiche) |
| `one2many_tags` | one2many | fiche, cellule | `OwnedRelationField` : étiquettes + crayon ouvrant la liste en fenêtre (défaut en cellule, où la fenêtre enregistre aussitôt, `liveSync`) |
| `relation_browser` | one2many, many2many | fiche, cellule | bouton « 12 éléments » + fenêtre |
| `many2one_avatar` | many2one | fiche, cellule | `SearchableSelect` avec la photo (ou les initiales, `RecordAvatar.vue`) devant le nom de la valeur et des options ; `widgetParams.avatarField`, `photo` par défaut |
| `many2many_tags_avatar` | many2many | fiche, cellule | `SearchableMultiSelect`, chaque étiquette et chaque option précédée de la photo ou des initiales (même `avatarField`) |
| `many2many_checkboxes` | many2many | fiche | une case par choix (`Many2ManyCheckboxes.vue`), pour un petit ensemble |
| `radio` | many2one (ou liste fixe) | fiche | boutons radio sur les options chargées du champ, domaine compris |

`many2one` et `many2many_tags` sont des enveloppes du contrat commun (`modelValue`, `field`,
`widgetParams`, `disabled`, `parentRecord`) ; l'appelant y ajoute ce qui lui est propre (fiche :
options filtrées, `dynamicSource`, texte d'attente, caractère obligatoire ; cellule : `inline`,
relation titrée par la colonne, `commit`). Les widgets d'`OwnedRelationField` passent par une
enveloppe qui ne lit le composant qu'au rendu : le registre est importé par `GenericForm.vue`,
qu'`OwnedRelationField` importe lui-même (import circulaire).

**Colonnes d'un widget relationnel** : une seule syntaxe, `widgetParams.columns`, liste ordonnée
de `{ key, label?, optional?, width?, readOnly?, widget?, invisibleExpr? }` (`utils/relationColumns.ts`)
— pour `many2many`, `one2many`, la fenêtre de `one2many_tags` et celle de `relation_browser`
(traduite pour elles en `listConfig.columns`). `key` seul suffit : libellé, type et éditeur
viennent du modèle cible. `optional: "hide"` : colonne masquée au départ, proposée dans le choix des
colonnes. Un module ajoute une colonne par un chemin (`"path": "$..[?@.key=='…'].widgetParams.columns",
"after": "<clé>", "insert": [{"key": …}]`, `core/modules/ui.py`). Les listes des panneaux gardent
leur `listConfig.columns` (objet par clé).

**Poignée** : une colonne `widget: "handle"` ordonne les lignes (`composables/useRowReorder.ts`,
partagé : Espace saisit, flèches déplacent, Espace pose, Échap annule, position annoncée ;
glisser-déposer). Dans un `one2many`, sa `key` est le champ de rang de l'enfant : lignes rangées par
ce champ, rang suivant pour une ligne ajoutée, renumérotation 1, 2, 3… à chaque déplacement, pas
de tri par colonne (ex. `Student.specialty_choices`, colonne `rank`). Dans un `many2many`, sa `key`
nomme la colonne d'ordre de la table d'association (`ordered_by` du modèle) ; `invisibleExpr` la
masque selon la fiche (ex. `CourseToCourseConstraint.courses`, seulement pour `ORDER`).

**Options des widgets relationnels, comme Odoo** (2026-12-28, relevé : archive/
proposition_widgets_relationnels.md § 3.7 ; mécanisme : `utils/fieldExpressions.ts`). Une
condition est un booléen ou un domaine (§ 5.F, « Conditions d'interface déclaratives » : plus de
JavaScript depuis l'audit SEP-2), évalué sur `model` (l'enregistrement qui porte le champ : la
fiche, ou la ligne d'une liste), `parent.<champ>` désignant un champ de la fiche qui contient une
liste intégrée (posée par `OwnedRelationField` sur chaque colonne en `relationParent`) ; dans un
domaine ou un contexte, une valeur calculée s'écrit `{ "field": "parent.id" }` ou
`{ "field": "model.<champ>" }` (absente, elle vaut `false`, comme chez Odoo ; l'ancienne forme
`{ "expr": "parent.id" }` est encore lue quand c'est un simple chemin, jamais évaluée).
Ces options se déclarent dans `widgetParams` (vue ou `info` du modèle) ou sur une colonne de
`widgetParams.columns` :

- `domain` (many2one, many2many, radio, cases à cocher) : domaine Odoo (`utils/domain.ts`), évalué
  sur l'enregistrement complet de chaque option (`rawData`). Il limite la liste des choix et
  « Rechercher plus… » (`allowedIds`, passé en `ids` à `GenericListModal`) ; la valeur déjà choisie
  reste proposée, même hors domaine. Contrôle d'interface seulement, comme chez Odoo : une règle
  qui doit tenir est aussi vérifiée par le serveur (`@constrains`). Ex. la colonne Dispositif
  d'« Emploi du temps aménagé » (`[["student_id", "=", {"field": "parent.id"}]]`), les périodes d'un
  cours (`[["period_type_id", "=", {"field": "model.period_type_id"}]]`).
- `context` : `{ "default_<champ>": valeur }`, valeurs d'une création — « Créer « xxx » » et
  « Créer et modifier… » d'un many2one (`RelationConfig.defaults`), ligne ajoutée d'un `one2many`.
  Ex. un responsable créé depuis la fiche d'un élève prend son nom (`parent.last_name`).
- Liste intégrée (`one2many`, sa fenêtre `one2many_tags`, et `many2many` pour ce qui le concerne,
  `utils/relationColumns.ts::x2manyListConfig`) : `createText` (texte du bouton d'ajout,
  `listConfig.addLabel`, clé traduite) ; `defaultOrder` (`"start_date desc, id"`, ordre au
  chargement : une ligne ajoutée reste en bas ; il prime sur l'ordre du modèle, § 15.AQ) ; `decorations` (`{ "muted": [["state", "=",
  "past"]] }`, classes `decoration-muted|danger|warning|success|info|bf|it` sur la ligne) ;
  `create`, `edit`, `delete` (booléen ou domaine sur la fiche, qui retirent l'ajout, l'édition
  ou la suppression) ; `aggregator: "sum" | "avg"` sur une colonne (pied de liste avec ces seules
  colonnes ; moyenne des valeurs renseignées, arrondie). La liste générique porte les mêmes réglages
  pour tout panneau (`ListConfig.addLabel`, `defaultOrder`, `decorations`, `ColumnConfig.aggregator`).

**Avatars des personnes** (2026-12-28) — rendu repris d'Odoo (`RecordAvatar.vue`) : carré à
coins arrondis, recadré, de la hauteur d'une ligne de texte (24 px dans un champ ou une étiquette,
20 px dans une liste de choix) ; sans photo, les initiales en blanc sur une couleur de la palette
des enregistrements (`utils/recordColors.ts`) tirée du nom, stable d'une vue à l'autre (Odoo :
l'initiale sur une teinte calculée, `avatar_mixin.py`). Une étiquette avec avatar n'a pas de fond
de pastille, comme chez Odoo : `many2one_avatar` / `many2many_tags_avatar` sont déclarés
sur le modèle (`info.widget`) de tout champ qui désigne un enseignant, un élève ou un personnel et
qui s'affiche (professeur principal, tuteur, enseignants / personnels / élèves détachés d'un cours,
enseignants d'un service, pondérations, incompatibilités, élèves d'une partie de classe ou d'une
contrainte de regroupement, `student_id` des lignes rattachées à un élève, lignes de qualité) : la
fiche comme la cellule en héritent. En cellule, un champ `binary` à `widget: "image"` montre la
vignette de la ligne elle-même (`GenericListRow.vue`, `.inline-photo`, 32 px) au lieu du badge
« Fichier » ; une colonne `photo` ouvre les listes des enseignants et des personnels, pas celle des
élèves (trop longue pour charger toutes les photos). Limite : la photo voyage avec l'enregistrement complet dans les listes et
les options (`rawData`) ; si des photos d'élèves sont importées en nombre, il faudra une adresse
qui renvoie la photo seule, mise en cache par le navigateur, plutôt que la valeur base64 dans
chaque liste.

Les enveloppes du registre étant des composants fonctionnels, `GenericForm` leur passe le contrat
d'accessibilité (`inputId`, `labelId`…) comme à un composant (`typeof tag === 'function'`) : sans
cela l'étiquette d'un many2one n'était plus reliée à son champ (régression du 28 décembre, corrigée
et testée dans `GenericForm.a11y.test.ts`).

**Autocomplétion des relations** — `composables/useRelationAutocomplete.ts`, partagé par le many2one
(`SearchableSelect`), le many2many (`SearchableMultiSelect`) et son affichage « liste »
(`Many2ManyOrderedList`). Il s'active par la prop `relation: { resource, params, label }`, que
`FormLayoutGrid` (fiche) et `GenericListRow` (cellule de liste, `relationFor`) passent à tout champ
relationnel ; sans elle (liste de valeurs fixes), le widget garde son comportement d'origine.

**En cellule de liste**, deux adaptations :
- une valeur posée par une fenêtre ou une création émet `commit`, et la ligne l'envoie aussitôt
  (`GenericListRowContext.commitInline`) : l'édition en ligne n'envoie d'ordinaire qu'au départ du
  focus de la ligne (`onRowFocusOut`), or le focus a déjà quitté la ligne quand le choix revient de
  la fenêtre ; un choix direct dans la liste garde l'envoi au départ de la ligne ;
- le bouton d'ouverture n'apparaît qu'au survol ou au focus de la cellule, pour laisser la largeur
  au libellé ; en lecture seule, la valeur reste un texte simple, sans lien. La liste déroulante,
  téléportée dans `<body>`, porte la classe `is-inline-dropdown` (240 px au moins).

- **Recherche** dans les options déjà en cache (`fkOptionsCache`, § 15.T), casse et accents ignorés
  (`utils/searchText.ts::normalizeForSearch`), **8 résultats** au plus, valeurs déjà choisies
  exclues pour un many2many. Un champ à source filtrée (`dynamicOptionsFilter`, § 15.R) interroge
  toujours le serveur.
- **Entrées de pied**, options comme les autres pour le clavier : « Rechercher plus… »,
  « Créer « xxx » », « Créer et modifier… ».
- **Options du widget** (`widgetParams`, sur le modèle d'Odoo) :

  | Option | Effet | Odoo |
  |---|---|---|
  | `noQuickCreate` | masque « Créer « xxx » » | `no_quick_create` |
  | `noCreateEdit` | masque « Créer et modifier… » | `no_create_edit` |
  | `noCreate` | masque toute création, y compris « Créer… » de « Rechercher plus… » | `no_create` |
  | `noOpen` | masque l'ouverture de la fiche liée | `no_open` |
  | `openTarget` | `new` (défaut) : fiche liée en fenêtre ; `current` : écran de la ressource | `target` des actions |
  | `openOnClick` | many2many : l'étiquette ouvre la fiche liée | — |

  Dans Odoo, `target` est un attribut des actions de fenêtre (`current`, `new`…), pas une option
  du many2one, qui navigue par défaut ; Skolastix ouvre la fiche en fenêtre par défaut pour ne pas
  quitter la saisie en cours, et reprend ces deux valeurs pour l'autre choix.
- **Droits** : `GET /api/ui/access?resources=a,b` (`core/api/ui_endpoints.py::resource_access`)
  rend `{read, write, create, unlink}` par ressource (`services/access.ts`, un appel par ressource
  et par session de page). Sans droit de création, les entrées de création disparaissent d'office ;
  sans droit de lecture, le bouton d'ouverture ; sans droit d'écriture, la fiche liée s'ouvre en
  lecture seule. Ce n'est qu'un affichage : le moteur de droits reste seul juge à l'écriture.
- **Création rapide** (`quickCreateFieldOf`) : permise quand le modèle cible n'a qu'un champ
  obligatoire sans valeur par défaut, de type texte (le `name_create` d'Odoo) ; le libellé saisi
  le remplit. Sinon seule « Créer et modifier… » est proposée, préremplie sur ce champ ou sur
  `name`.
- **Valeurs hors liste** : une valeur enregistrée absente des options (source filtrée, droit de
  lecture restreint, options pas encore chargées) reste affichée, en pointillés, avec l'infobulle
  « Valeur hors de la liste proposée ». Son libellé est le nom renvoyé avec la ligne
  (`relation_names`, § 18.D), que `widgets/registry.ts` passe au widget (`relation.labels`) ;
  repli « Élément n° 12 ». Aucune requête : la route de nom à la demande a été supprimée.
- **Many2one** : au focus, la valeur reste affichée et son texte est sélectionné ; un bouton
  « Ouvrir « 6A » » ouvre la fiche liée ; en lecture seule, la valeur est un lien vers elle.
- **Many2many** : sélection fermante (choisir ferme la liste et vide la saisie, la sélection
  multiple passe par « Rechercher plus… ») ; étiquette à la couleur de l'enregistrement (champ
  `color`, texte blanc ou noir par `utils/recordColors.ts::readableTextOn`), gris neutre sinon.

**« Rechercher plus… »** réutilise `GenericListModal` en **mode sélection** (`selectMode: 'single'
| 'multiple'`, `initialSearch`, `excludeIds`, `allowCreate`) : la liste générique complète de la
ressource, avec le `listConfig` de son écran, en lecture seule, chargée depuis le cache des options
(enregistrements complets, `rawData`) ; un champ « Rechercher » prérempli par la saisie filtre sans
accents ; `single` choisit d'un clic sur la ligne, `multiple` coche et « Ajouter (n) » ; « Créer… »
en pied si la création est permise. Événements `select(ids)` et `create(saisie)`.

**Supprimer depuis un module** — `AppHost.deleteRecords(resource, items)` reprend le parcours de la
corbeille des listes (`App.vue::deleteRecords` : confirmation, suppression — dont l'impact éventuel
est annoncé et appliqué par le serveur, § 15.AJ —, rechargement), sur une liste à part qui ne touche ni la liste ni
la fiche affichées. La promesse se résout à la fin du parcours : vrai si la suppression a eu lieu,
faux si l'utilisateur a renoncé ou si elle a échoué (erreur déjà notifiée). Premier usage : la
corbeille du pied de la Fiche T.

**Fiche en fenêtre** — `AppHost.openRecordForm(resource, { id?, defaults?, readOnly? })`
(`modules/registry.ts`, mis en œuvre dans `App.vue`) : `GenericForm` en mode fenêtre, empilable,
avec les champs de `getFormFieldsConfig` et la mise en page ui.json de l'écran qui affiche la
ressource (`services/screens.ts`, qui garde désormais les `panels` de chaque écran). Rend
l'enregistrement sauvegardé, ou `null` si l'utilisateur annule. Sert à « Ouvrir la fiche »,
« Créer et modifier… » et « Créer… ».

**Affichage « liste » du many2many** (`Many2ManyOrderedList`) : une ligne par valeur ; ajout par
l'autocomplétion commune (`SearchableSelect` avec `searchMoreMultiple`, qui émet `select-many`) ;
**poignées** de réordonnancement quand l'ordre est enregistré (colonne `widget: "handle"`, composable `useRowReorder.ts`, partagé avec la liste intégrée d'un one2many) —
bouton « Déplacer « Salle 101 » » : Espace saisit, flèches déplacent, Espace pose, Échap annule,
position annoncée dans une région vivante ; glisser-déposer à la souris depuis la poignée. Retrait
annulable par la notification. Le mode association (`pickResource`) et ses colonnes éditables ont
été retirés le 2026-12-28 : les tables de liaison passent par le widget `one2many`.

**Notification avec action** : `showNotification(type, message, { action: { label, handler } })`
(`stores/notifications.ts`) affiche un bouton (« Annuler ») ; la notification reste alors 10 s.

**Booléens** : case à cocher (`BaseCheckbox`, case native, indéterminée en édition groupée
divergente) par défaut, en fiche comme en liste ; l'interrupteur (`BaseToggle`) par
`widget: "boolean_toggle"`, réservé aux réglages à effet immédiat.

**Couleurs** : palette de 12 teintes (`RECORD_COLOR_PALETTE`, quatre par ligne), toutes lisibles
sous un texte blanc (≥ 4,5:1, vérifié par test) ; une couleur hors palette se nomme
« Personnalisée (#RRGGBB) ».

**Lecture seule** : texte secondaire sur fond atténué, sans opacité réduite. **Résumé JSON**
(`JsonSummaryField`) : le détail s'ouvre par un bouton « Voir le détail », au lieu d'une infobulle
au seul survol.

**Autres widgets** (lot 7) :

- **One2many possédé** (`OwnedRelationField`), deux widgets nommés (`widgets/registry.ts`) :
  - **`one2many`**, le **défaut dans une fiche** depuis le 2026-12-28 (comme Odoo) : liste
    générique éditable dans la fiche (`ListPreviewField`, prop `embedded`), « Ajouter une ligne… »,
    mêmes lignes en brouillon que la fenêtre : la fiche reste seule à écrire, à son
    enregistrement. Ni « Regrouper par » ni « Filtrer » (`listConfig.showGroupByWidget` /
    `showFilterWidget` à `false`). Colonnes : `widgetParams.columns` (ordre, libellés ; une colonne
    absente du schéma de création reste en lecture), `"optional": "hide"` pour une colonne masquée
    au départ mais proposée dans le choix des colonnes ; à défaut, `listConfig.columns` (celui de la
    fenêtre) ou tous les champs de la ressource enfant — ses relations multiples (one2many,
    many2many) alors en `optional: "hide"` : éditées dans la cellule, elles déroulaient toute leur
    liste et rendaient chaque ligne haute de centaines de pixels ;
  - **`one2many_tags`** : étiquettes et crayon ouvrant la liste en fenêtre, pour les petites
    relations empilées (volumes horaires annexes d'un enseignant).

  En cellule de liste, la relation garde ses étiquettes, quel que soit le widget. Les deux widgets
  passent par une enveloppe qui ne lit `OwnedRelationField` qu'au rendu : le registre est importé
  par `GenericForm.vue`, qu'`OwnedRelationField` importe lui-même (import circulaire). Il n'y a
  plus d'option `widgetParams.display` (ni pour le one2many, ni pour le many2many) : un autre
  rendu est un autre widget, nommé (archive/proposition_widgets_relationnels.md).
- **`RelationBrowserField`** : bouton résumé « 12 éléments » (ou `widgetParams.countLabel`, paire
  singulier/pluriel déjà traduite par le serveur), nommé « Gérer : … » / « Consulter : … » ; « — »
  quand la relation est vide en lecture seule. Colonne de liste de 120 px.
- **`ListPreviewField`** : `disabled` coupe ajout, suppression et édition en ligne, plus seulement
  la sélection multiple.
- **Heure bornée** (`ClockTimeField`) : plus aucun écrêtage ; une heure hors de
  `[minField, maxField]` reste affichée, le champ passe en erreur (`aria-invalid`, message relié
  sous le champ). L'assistant de grille la **refuse côté serveur**
  (`grid_settings.py::_validate_display_rows`, bornes recalculées par le serveur, jamais lues dans
  la requête), dès l'étape de calcul d'impact.
- **Créneau** (`TimeslotPickerField`) : `widgetParams.minField` / `maxField` bornent les créneaux
  proposés ; une valeur hors bornes reste affichée. Les récréations de l'assistant de grille sont
  bornées par l'ouverture au plus tôt + un pas et la fermeture au plus tard − un pas (champs
  cachés `break_earliest/latest_start_minutes_after_midnight`, mêmes règles que
  `SystemSetting._validate_break_start`) ; les heures d'ouverture et de fermeture gardent la
  journée entière.
- **Réglage secret** (widget `secret`, `SecretField.vue` ; jusqu'au 2026-12-28
  `SystemSettingValueField`) : un œil dans le champ, présent pendant la seule saisie d'une nouvelle
  valeur (`aria-pressed`) ; la valeur enregistrée n'est jamais renvoyée par le serveur.
- **Photo** (`ImageField`) : visionneuse au clic (ou par le bouton « Agrandir la photo »), avec
  téléchargement ; actions visibles « Prendre une photo », « Ajouter une photo… » / « Remplacer… »,
  « Supprimer » (annulable). Webcam : erreur `role="alert"`, SVG masqué, id de masque unique
  (`useId`).
- **Fichier** (`BinaryFileField`) : zone de dépôt (glisser un fichier sur le champ), erreur de
  taille dans la page (`role="alert"`, reliée au champ) au lieu de `window.alert`, effacement
  annulable, boutons nommés d'après le fichier (« Télécharger rapport.pdf »). Ses fonctions
  (`fileSizeError`, `readFileAsBinary`, `downloadBinary`, `notifyUndoableClear`) servent aussi à
  `ImageField`.
- **Cellules de liste** : un widget du registre reçoit `ariaLabel` (libellé de la colonne).

- **Tests** : `useRelationAutocomplete.test.ts`, `SearchableSelect.relation.test.ts`,
  `SearchableMultiSelect.relation.test.ts`, `GenericListModal.selection.test.ts`,
  `Many2ManyOrderedList.test.ts`, `BaseCheckbox.test.ts`, `OwnedRelationField.test.ts`,
  `RelationBrowserField.test.ts`, `ListPreviewField.test.ts`, `ClockTimeField.test.ts`,
  `TimeslotPickerField.test.ts`, `SecretField.test.ts`, `ImageField.test.ts`,
  `WebcamCaptureModal.test.ts`, `BinaryFileField.test.ts`, `GenericList.relation.test.ts` ; côté serveur,
  `test_ui_menu_access.py::TestResourceAccess` et `test_grid_settings.py`.

## 32. Application installable (PWA), tablette et téléphone

Chantier du 2026-12-23, terminé (suivi : [archive/plan_pwa_mobile.md](archive/plan_pwa_mobile.md),
avec les écarts de chaque lot). Ce paragraphe en garde les choix techniques, les règles que suit le
code nouveau (§ B) et les mécanismes (§ C à F). Fonctionnel : `spec.md`, « Tablette et téléphone » ;
guide : `user_doc/tablette_et_telephone.md`.

### A. Choix techniques retenus

- **Service worker écrit à la main** (`frontend/public/sw.js`, § D), sans outil de génération : il
  n'a rien à précharger que sa page de repli.
- **Le service worker ne garde que l'interface** : fichiers à empreinte de `/assets/` en cache au
  premier usage, page de repli hors ligne ; **navigation toujours par le réseau**, **`/api/*` jamais
  interceptée**. Aucune donnée d'un établissement sur l'appareil (RGPD, tablettes partagées, droits
  relus à chaque requête, §18.M).
- **Pas de bandeau de mise à jour** : la navigation passant toujours par le réseau, une nouvelle
  version est prise dès le chargement suivant ; jamais d'ancienne interface face à un nouveau
  serveur. Script du service worker, manifeste et page hors ligne servis en `no-cache` par
  `spa.py`.
- **Notifications Web Push** (RFC 8291 et 8292), dans le socle (`backend/app/core/notifications/`,
  § E) : une clé VAPID par instance, abonnements rangés dans chaque base, types d'événements
  déclarés par les modules. Coupées sans clé (version Windows) et sur l'instance de démonstration.
  Un calcul en mode client (§26.H), dont le serveur ne sait rien, est signalé par une notification
  **locale** de l'onglet qui calcule, soumise aux mêmes préférences.
- **Le mode de calcul reste un réglage d'instance** (`execution_mode`), le même pour tous les
  appareils : une tablette calcule et affiche l'aide au placement dans son navigateur en mode
  client, avec la même protection contre la mise en veille qu'un ordinateur (§26.H). Seul le téléphone masque les boutons de calcul, par choix d'usage.
- **Glisser-déposer au doigt par un pont unique** (§ F) : le glisser-déposer HTML5 existant reste
  tel quel ; un geste tactile est traduit en ces mêmes événements, pour tous les composants.

### B. Règles pour le code nouveau

Pour que l'application reste utilisable au doigt et sur petit écran :

1. **Glisser-déposer : le HTML5 standard** (`draggable`, `dragstart`/`dragover`/`drop`,
   `dataTransfer`), que le pont tactile (§ F) rend utilisable au doigt ; jamais un glisser maison à
   base de `mousedown`/`mousemove`, qui n'existerait qu'à la souris.
2. **Rien qui n'existe qu'au survol** : toute information ou action révélée au survol a un équivalent
   au toucher et au clavier (`@media (hover: none)`, comme `AssistantPanel.vue`), ce que demande déjà
   le RGAA (§31).
3. **Cibles tactiles** : un bouton ou une icône cliquable prend sa taille de `var(--target-min)`
   (24 px à la souris, 44 px au doigt, `tokens.css`), jamais une taille fixe plus petite.
4. **La base vient de l'en-tête `X-Skolastix-Database`, jamais du nom d'hôte** : la PWA pourra
   changer d'origine (plan de montée en charge, §3.6).
5. **Les largeurs se règlent par les points de rupture** (§ C : < 640 px, 640–1023 px, ≥ 1024 px),
   par des règles `@media` dans les composants communs, pas par des valeurs écrites écran par écran.
6. **Pas de test d'appareil en JavaScript** (`isPhone`…) dans un écran, un widget ou App.vue, ni de
   balisage dupliqué par appareil : CSS d'abord ; JavaScript seulement là où le comportement change
   (§ C).

### C. Petits écrans (lot 1, 2026-12-23)

- **Points de rupture** (`composables/useViewport.ts`, rappelés en tête de `tokens.css`) : téléphone
  `@media (max-width: 639px)`, tablette `@media (max-width: 1023px)` (vaut aussi pour le zoom à
  200 %), doigt `@media (pointer: coarse)`. Le composable donne les mêmes requêtes en refs partagées
  (une écoute par requête pour toute l'application) ; il n'a que deux utilisateurs.
- **Tiroir du menu** (`NotebooksTree.vue`) : sur téléphone, le menu est un tiroir fixe (`.is-drawer`),
  inerte quand il est fermé (`inert`), ouvert par le bouton ☰ (focus sur sa croix), refermé par le
  fond, Échap ou `selectLeaf`. Le rail replié (`railMode`) ne vaut qu'au-delà du téléphone.
- **Panneaux empilés** (`SplitPanel.vue`, `SplitPanelSlot.vue`, `composables/usePanelFocus.ts`) : sur
  téléphone, un panneau à la fois (`v-show`, les autres restent montés : page, filtres, défilement
  conservés) et un bouton « Retour à la liste ». Le panneau affiché est d'abord le premier ; ensuite,
  c'est **le contenu qui le demande** : `SplitPanelSlot` fournit à chaque panneau une fonction
  `REVEAL_PANEL`, que `useRevealInPanel(source)` appelle quand `source` prend une nouvelle valeur non
  vide — `GenericForm` sur l'identifiant de sa fiche (ou `'new'`), une `GenericList` détail
  (`listConfig.filterFromMasterField`) sur ses lignes. Hors d'un SplitPanel, l'appel est sans effet.
- **Fenêtres** (`BaseModal.vue`) : plein écran sous 640 px (la largeur reçue en prop est en style en
  ligne, d'où `!important`).
- **Panneau latéral d'un module** (l'assistant, `AssistantPanel.vue`) : jamais plus large que l'écran
  (`max-width: 100vw`) ; sous 640 px, pleine largeur par-dessus l'application, sans poignée, et la
  coquille ne se resserre plus (`.shell { width: 100vw }`, `NotebooksTree.vue`) ; les notifications
  restent dans l'écran (`main.css`).
- **Tiroir bas** (`.phone-sheet`, `main.css`) : sous 640 px, tout panneau qui porte cette classe se
  pose en bas de l'écran, pleine largeur, le reste voilé par son ombre (`box-shadow` de 100vmax, sans
  élément de plus) ; les `!important` battent la position en ligne de `useFloatingDropdown`. Sans
  effet au-delà. Utilisateurs : réglages de la grille (`GridSettingsPanel.vue`, seule la classe
  ajoutée), filtres du visualiseur (`GridFilterBar.vue` : bloc en `display: contents` au-delà du
  téléphone, bouton d'ouverture qui rappelle la sélection et fond de fermeture masqués par CSS),
  volet « Cours à planifier » (`GridContainer.vue` : sur téléphone, le volet n'apparaît qu'ouvert par
  sa languette, `sidebarOpen`, que `TimetableGrid.vue` donne désormais dès qu'il reste un cours à
  placer et que CSS masque à côté du volet affiché ; pendant un glisser, `dragging` lui donne
  `visibility: hidden`, ce qui libère la grille et le retire de `elementFromPoint`). La croix de
  l'en-tête (`Sidebar.vue`, événement `close`) pose `sidebarClosed` dans `TimetableGrid.vue` : le
  volet se replie en languette quel que soit le réglage, jusqu'à ce qu'on la touche ou qu'il ne
  reste plus rien à placer ; elle remplace l'ancien bouton « Masquer le volet » du mode « Jamais ».
- **Cibles** : `--target-min` passe à 44 px sous `@media (pointer: coarse)` ; la barre du haut s'y
  aligne (`max(32px, var(--target-min))`) ; sur téléphone, elle garde trois boutons (assistant,
  aide, compte) et la base se change en tête du tiroir (§ 15.AP, § 16.H).
- **Emploi du temps** : `BaseGrid.vue` donne à chaque jour `minmax(var(--grid-day-min, 0px), 1fr)` ;
  sous 640 px, `main.css` pose `--grid-day-min: calc(100cqw - 60px)` (le `.grid-wrapper` devient
  conteneur, `container-type: inline-size`) et un défilement aimanté sur les en-têtes de jour. Les
  grilles miniatures gardent la semaine. Trois précautions, qui valent pour toutes les grilles
  (visualiseur, contraintes : même `BaseGrid` et mêmes règles) : la grille prend la largeur de ses
  jours (`width: max-content`), sans quoi la colonne « Horaire », collée, ne peut sortir de son bloc
  et part au-delà d'un écran ; seuls les en-têtes de jour s'aimantent, pas la cellule « Horaire » du
  coin, collée elle aussi, qui ferait de toute position un arrêt ; les barres de défilement sont
  masquées, car une barre verticale de bureau n'est pas déduite de `100cqw` et rendrait un jour plus
  large que l'écran, où l'aimantation tolère les arrêts.
- **Entrées réservées aux grands écrans** : propriété `wideScreenOnly` d'un nœud de menu (`ui.json`),
  rendue en classe `.wide-screen-only`, masquée par une règle CSS sous 640 px — les trois calculs de
  `timetable_solver`.
- **« Mon emploi du temps »** (`modules/timetable_base/timetable.ts::updateDefaultSelection`) : sans
  sélection, le visualiseur choisit l'enseignant dont `user_id` est le compte connecté
  (`fetchWhoAmICached`), sinon la première classe.
- **Tests** : `e2e/mobile.spec.ts`, projets Playwright « phone » et « tablet »
  (`playwright.config.ts`, Chromium ; `SKOLASTIX_E2E_CHROMIUM` pour le Chromium du système).

### D. Application installable (lot 2, 2026-12-23)

- **Manifeste** (`frontend/public/manifest.webmanifest`) : `display: standalone`, `start_url` et
  `scope` à la racine, couleur sarcelle ; icônes 192 et 512 px, 512 px *maskable*, favicon SVG.
  `index.html` le relie, avec `theme-color` et, pour iOS, `apple-touch-icon` (180 px) et les balises
  `apple-mobile-web-app-*`. Les icônes sont produites par `branding/build.sh` à partir du favicon
  (variante plein cadre, logo réduit à 72 % au centre, pour *maskable* et iOS).
- **Service worker** (`frontend/public/sw.js`) : navigation par le réseau, `/offline.html` s'il ne
  répond pas ; `/assets/*` en cache au premier usage (*cache first*, un fichier à empreinte ne
  change jamais) ; tout le reste, `/api/*` compris, non intercepté. `skipWaiting` et
  `clients.claim` : rien de la version précédente n'est à garder.
- **Version des caches** : `vite.config.ts` définit `__SKOLASTIX_BUILD_ID__` à chaque compilation ;
  `services/pwa.ts::registerServiceWorker` enregistre `/sw.js?build=<id>`, et le service worker lit
  cet identifiant pour nommer ses caches. Une nouvelle version installe donc un nouveau service
  worker, qui supprime à l'activation les caches `skolastix-*` des précédentes (sinon les anciens
  fichiers à empreinte, dont le binaire WASM de 8 Mo, s'accumuleraient).
- **Nouvelle version disponible** (2026-12-29, audit d'architecture SEP-3 point 3, avancé avec SEP-1) :
  `vite build` écrit aussi l'identifiant de compilation dans `dist/build-id.txt`
  (`build-constants.ts::buildIdFile`) ; le serveur le relit (`core/build_id.py`, au plus toutes les
  10 s, d'après la date du fichier) et le pose sur chaque réponse d'API (`X-Skolastix-Build`, exposé
  au CORS). `apiFetch` le compare à `__SKOLASTIX_BUILD_ID__` (`services/appVersion.ts`) : un écart, ou
  un refus `SOLVER_ENGINE_OUTDATED` du moteur de calcul (§9.K), affiche `NewVersionBanner.vue` (« Une
  nouvelle version de Skolastix est disponible… [Recharger] ») et bloque le lancement d'un calcul dans
  le navigateur jusqu'au rechargement. Sous Vite (développement), pas de fichier, donc pas d'en-tête.
- **Serveur** (`core/spa.py`) : `sw.js`, `manifest.webmanifest` et `offline.html` en `no-cache`, type
  `application/manifest+json` imposé ; la CSP de l'IHM couvre déjà le service worker
  (`worker-src 'self'`) et le manifeste (`default-src 'self'`).
- **Installer depuis le menu du compte** (`NotebooksTree.vue`, `services/pwa.ts::installApp`) :
  `registerServiceWorker` garde l'événement `beforeinstallprompt` (Chromium seulement, bannière du
  navigateur supprimée) ; l'entrée « Installer l'application », masquée une fois installé
  (`display-mode: standalone`), le déclenche, ou affiche la marche à suivre du navigateur (iPhone,
  Safari sur Mac, Firefox qui ne sait pas installer, autres).
- **Distribution Windows** : le même service worker, depuis `http://127.0.0.1:47390` (port fixe,
  origine stable) ; Chrome et Edge peuvent y installer Skolastix en fenêtre d'application.
- **Tests** : `backend/tests/test_spa_and_lazy_engines.py::test_installable_app_files_are_never_cached`,
  `frontend/e2e/pwa.spec.ts` (enregistrement, manifeste, page de repli sans réseau).

### E. Notifications (lot 3, 2026-12-23)

- **Clé VAPID d'instance** : `push.vapid_private_key` (`instance.yaml`, `config.py::PushConfig`), clé
  P-256 en base64url générée par `python -m backend.app.core.notifications.keys` ; `push.subject`
  (contact RFC 8292), à défaut `server.public_base_url`. Sans clé, ou si `demo_instance`, tout est
  coupé (`notifications.is_enabled()`) : `GET /api/push/config` répond `enabled: false` et l'interface
  ne propose rien.
- **Chiffrement et signature** (`core/notifications/webpush.py`) : RFC 8291 (`aes128gcm`, RFC 8188)
  et jeton VAPID ES256 (RFC 8292), écrits avec `cryptography` sans bibliothèque de plus ; le test
  reproduit à l'octet près l'exemple chiffré de la RFC 8291 (annexe A). Envoi par `httpx`.
- **Abonnements** : table `push_subscriptions` du socle, **hors ORM** (comme `exclusive_mode_state`) —
  jamais exposée par l'API générique ni soumise aux droits de groupe : un appareil abonné est un
  réglage de la personne, pas une donnée de l'établissement. Une ligne par appareil (adresse d'envoi
  unique, clés `p256dh` et `auth`, libellé, `disabled_events` en JSON, dates). Un appareil réabonné
  sous un autre compte passe à ce compte. Créée par `create_all` et la mise à niveau des bases
  (§29.F) ; `ON DELETE CASCADE` sur le compte.
- **Routes** (`core/api/push_endpoints.py`, `current_db_user`, sans jeton d'écriture) :
  `GET /api/push/config`, `GET|POST /api/push/subscriptions`, `DELETE /api/push/subscriptions/{id}`,
  `POST /api/push/test` — toutes limitées au compte connecté.
- **Services de notification autorisés** (audit d'architecture du 2026-12-29, SEC-4 « SSRF »,
  §24.F) : le serveur poste à l'adresse que fournit le navigateur, donc que choisit n'importe quel
  utilisateur connecté ; la route de test permet de le déclencher à la demande. L'adresse doit être
  en `https` et viser un hôte de `push.allowed_hosts` (`notifications.endpoint_allowed`, défaut :
  `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `web.push.apple.com`,
  `*.notify.windows.com`), à l'enregistrement (400 sinon) **et** à l'envoi (`webpush.send`, qui
  refuse un abonnement enregistré avant la liste) ; l'envoi passe par `GuardedTransport`, qui ne se
  connecte qu'à une adresse publique vérifiée après résolution DNS.
- **Événements** : `notifications.register_event(code, libellé, default)`, appelé à l'import par le
  module qui émet ; `notifications.notify(slug, user_id, event, titre, corps, chemin)` remet l'envoi à
  un petit groupe de threads et rend la main aussitôt. L'envoi ignore les appareils qui ont décoché
  l'événement et les comptes désactivés, supprime les abonnements expirés (404, 410) et note le
  dernier envoi réussi. Premier émetteur : `timetable_solver` (`executor.py::_notify_job_end`, appelé
  par `_finished` dans les deux modes de calcul), qui prévient le demandeur de l'issue
  (`solver_done`, `solver_stopped`, `solver_failed`) ; un calcul arrêté par un administrateur de la
  base (recours, §9.K) nomme celui-ci (`job_stop_requested_by` : « calcul arrêté par … »).
- **Pas de file d'envoi en base** (contrairement au plan) : aux volumes des personnels, un envoi en
  thread suffit ; un redémarrage pendant un envoi perd au pire une notification. La file viendra
  avec l'emploi du temps quotidien et les familles (plan de montée en charge §3.6).
- **Navigateur** : `public/sw.js` affiche le message (`push`) sauf si une fenêtre de Skolastix est au
  premier plan, et ouvre au clic l'écran du message dans sa base (`?skolastix_db=`, lu par
  `services/pwa.ts::applyDatabaseFromUrl` avant le montage), en réutilisant une fenêtre ouverte.
  `services/pwa.ts` porte l'abonnement (permission demandée sur un clic seulement), la page
  `pages/NotificationSettings.vue` (`/notifications`, menu du compte s'il y a une clé) et
  `notifyLocally` pour le mode client (`modules/timetable_solver/solver.ts`).
- **Non traité** : `pushsubscriptionchange` (renouvellement d'abonnement par le navigateur, rare) —
  l'abonnement expiré est supprimé au premier envoi refusé, et l'utilisateur le réactive.
- **Tests** : `backend/tests/test_push_notifications.py` (vecteur RFC 8291, jeton VAPID vérifié,
  routes limitées au compte, services autorisés, envoi et purge, fin de calcul). La remise réelle sur un appareil n'est
  pas automatisable (pas de service de notification dans un Chromium sans écran) : à vérifier sur
  les appareils de référence.

### F. Glisser-déposer au doigt (lot 4, 2026-12-23)

- **Pont tactile** (`utils/touchDragBridge.ts`, installé une fois par `main.ts`) : un appui long
  (350 ms) sur un élément `draggable="true"` démarre un glisser ; bouger de plus de 10 px avant fait
  défiler normalement. Il envoie ensuite les événements HTML5 habituels, synthétiques, avec un
  `DataTransfer` partagé (`getData` répond au `drop`) : `dragstart` sur la source (annulé = refus du
  composant, rien ne se passe), `dragenter`/`dragover`/`dragleave` sur l'élément sous le doigt
  (`elementFromPoint`), `drop` au lâcher si le dernier `dragover` a été annulé, puis `dragend` (sur
  le document si la source a été retirée par le dépôt).
- **Pendant le geste** : aperçu cloné qui suit le doigt, décalé au-dessus ; `touchmove` annulé (pas
  de défilement de la page) ; défilement automatique de la zone qui défile sous le doigt, près de ses
  bords ; `touchend` annulé (pas de clic simulé). Une vibration courte au démarrage quand l'appareil
  le permet. En CSS (`main.css`, `pointer: coarse`), un élément `draggable` ne sélectionne pas son
  texte et n'ouvre pas le menu de l'appui long.
- **Installation inconditionnelle** : pas de test de `ontouchstart`, que Firefox n'expose pas toujours
  alors qu'il émet des événements tactiles (vue adaptative avec simulation tactile, écran tactile) ;
  sans écran tactile, les écouteurs ne reçoivent rien. Vérifié dans Firefox 158 piloté par
  `geckodriver` (événements tactiles WebDriver).
- **Coexistence** : rien ne change à la souris (événements tactiles seulement) ; si le navigateur
  démarre lui-même un glisser natif au doigt (iPadOS), son `dragstart` (`isTrusted`) arrive pendant
  l'appui et le pont s'efface. Un navigateur qui ignore `dataTransfer` à la construction d'un
  `DragEvent` le reçoit par `defineProperty`.
- **Couverture** : grille horaire et panneau des cours non placés (`CourseCard`, `TimetableGrid`,
  `Sidebar`), listes ordonnées (`Many2ManyOrderedList`), colonnes de `GenericList` — sans toucher à
  ces composants. L'aide au placement se calcule au `dragstart`, comme à la souris (WASM en mode
  client, sur la tablette aussi).
- **Voile de chargement de l'aide au placement** (`TimetableGrid.vue`, `.heatmap-loading`) : simple
  indicateur, en `pointer-events: none`. Il recevait sinon le survol et refusait le dépôt tant que
  l'aide se calculait (au-delà de 300 ms, plusieurs secondes sur téléphone en mode client) — à la
  souris comme au doigt.
- **Tests** : `utils/touchDragBridge.test.ts` ; `e2e/mobile.spec.ts`, projet « tablet » (gestes
  tactiles par le protocole de Chromium, écriture interceptée : le test vérifie que le déplacement
  est demandé sans toucher aux données).


## 33. Élèves détachés et aménagements d'emploi du temps

Fonctionnel : [spec.md](spec.md), « Élèves détachés et aménagements d'emploi du temps ». Ce chapitre
décrit les mécanismes ; deux d'entre eux sont génériques et servent ailleurs : les **actions par
ligne des listes** (§ 33.E) et la **confirmation à l'enregistrement** (§ 33.F).

### A. Données

| Objet | Module | Rôle |
|---|---|---|
| `StudentCourseAdjustment` (`student_course_adjustments`) | `timetable_base` | Ligne d'un élève : cours, mode `DETACHED` / `NOT_FOLLOWED`, dispositif facultatif (`accompaniment_project_id`, `RESTRICT`), dates (vides : celles du projet, `effective_begin_date`/`effective_end_date`), état calculé `current`/`upcoming`/`past` |
| `RefAccompanimentProjectType.has_timetable_adjustment` | `base_school` | Le dispositif porte un emploi du temps aménagé (ULIS, UPE2A, PPS) ; données et script `post_` dans `base_school_french` 1.2.0 (UPE2A ajouté) |
| `StudentAccompanimentProject.notified_accompaniment_minutes`, `staff_links` | `base_school` | Heures d'aide humaine notifiées ; accompagnants datés (`StudentAccompanimentStaffLink`) |

Règles bloquantes de la ligne (`@constrains`) : cours réel (jamais composé) ; *détaché* sur un cours
que l'élève ne suit pas par sa structure, *non suivi* sur un cours qu'il suit
(`student_timetable.follows_structurally`, même règle que la liste des élèves d'un cours) ; pas
deux lignes du même élève sur le même cours à périodes recouvrantes ; projet de l'élève, dont le type
porte un emploi du temps aménagé, et dates dans celles du projet ; date de début obligatoire sans
projet. Une ligne créée depuis la fiche du projet reçoit l'élève du projet (`create`).

Les lignes sont exposées sur l'élève et sur le projet (extensions `StudentTimetable`,
`StudentAccompanimentProjectTimetable`, widget `one2many` depuis le 2026-12-28), et à plat dans
**Emploi du temps › Aménagements** (`ui.json`).

### B. Emploi du temps effectif (`timetable_base/models/student_timetable.py`)

**Le seul** calcul de ce qu'un élève suit, à une date : cours de sa structure (classe entière, ou une
de ses parties de classe en cours — les parties des groupes sont recopiées sur le cours), plus les
cours où il est détaché, moins, pour chaque cours de la structure, sa plage commune avec un cours où
il est détaché (heures et semaines, semaine par semaine : `remaining_intervals`), moins les cours non
suivis. Résultat : des **morceaux** (`TimetableFragment` : cours, jour, début, fin, semaines,
`structure`/`detached`, `partial`), qui ne se chevauchent jamais et tombent sur les multiples du pas
horaire (§ 10.C). Un cours est actif à une date s'il n'a pas de période ou si une de ses périodes la
contient ; seuls les cours réels comptent.

Consommateurs :
- `effective_roster(db, course)` → (élève, mention `detached`/`partial`/None) : liste des élèves d'un
  cours (`Course._resolve_roster`, `student_ids`, `student_previews` avec la colonne « Mention »). Un
  cours composé garde sa liste structurelle (`_resolve_structural_students`) ;
- l'état imprimé de l'élève (§ 33.D) ;
- les heures d'accompagnement (§ 33.G).

Le tableau de bord (trous par élève, `timetable_quality.student_profiles`) ne refait pas ce calcul :
il ajoute au profil (classe + parties) les cours de premier niveau ajoutés et retirés aujourd'hui,
transmis au moteur Rust (`QualityProfile.added_course_ids`/`removed_course_ids`). La règle de priorité
n'y a pas lieu d'être : un trou ne dépend que de la réunion des heures occupées.

### C. Ressource du cours et du solveur

**Côté cours.** `Course.detached_students` : relation en lecture seule vers `Student` par
`student_course_adjustments`, lignes *détaché* en cours ou à venir. La condition compare `end_date`
à la **date locale** du serveur par un `bindparam(callable_=date.today)` évalué à chaque requête — pas
`CURRENT_DATE`, en UTC sous SQLite, qui retardait d'un jour juste après minuit. Elle est sérialisée
en `detached_student_ids` (fiche cours, Fiche T) et sert de chemin au moteur de droits
(`detached_students.user_id`). Une écriture de `detached_student_ids` est interceptée par
`Course.create`/`update` et traduite en lignes (`_sync_detached_students` : ajout → ligne qui
commence aujourd'hui, ou au début de la plus ancienne période si l'année n'a pas commencé ;
retrait → ligne close la veille si commencée, supprimée sinon). La règle de la dernière ressource
compte les élèves détachés.

**Contrôle à l'enregistrement.** La requête de chevauchement de `validate_placement_conflicts` est
extraite en `Course._conflict_query_builder` (et `placed_conflict_query` pour la position actuelle) :
une seule définition du chevauchement (jour, heures, hiérarchie, alternance, périodes), réutilisée
par `_check_detached_student_conflicts` (au placement d'un cours) et par
`StudentCourseAdjustment._check_detached_conflicts` (à l'écriture d'une ligne). Seuls deux cours où le
même élève est détaché, avec des lignes aux périodes recouvrantes, sont comparés ; jamais un cours de
sa classe (règle de priorité).

**Côté solveur**, ajouté pas à pas sur le modèle du personnel non enseignant :

| Étape | Où |
|---|---|
| Données neutres : `DetachedStudentData(student_id, begin_day, end_day)` en jours ordinaux (`DETACHED_OPEN_*` pour une borne ouverte), regroupées sur le cours de **premier niveau** (`gather_detached_students`) | `course_placement_common.py` |
| Timefold : `PlanningDetachedStudent`, `PlanningCourse.detached_students`, règle `detached_student_conflict` (« Detached student conflict », dure, 1000) | `timefold_engine/constraints.py`, `course_placement_adapter.py` |
| Rust : `DetachedStudent`, `Course.detached_students` (`#[serde(default)]` dans `CourseInput`), `check_detached_student_overlap`, `detached_student_conflict` en copie structurelle de `non_teaching_staff_conflict` | `domain.rs`, `constraints.rs`, `mod.rs` |
| Passerelle PyO3 : triplets `(élève, début, fin)` ; le bundle JSON du navigateur les sérialise en tableaux, que serde lit comme la structure | `klepsydrix_solver_py/src/course_placement.rs`, `solverforge_engine/course_placement_adapter.py` |
| Libellé « Conflit d'élève détaché », ressource `detached_student_ids` | `timetable_quality.py`, `frontend/…/solver.ts` |

⚠️ `impl_constraint_set_for_tuple!` (crate `solverforge-scoring`) plafonne un groupe de contraintes à
32 éléments : le premier groupe de `define_constraints` était plein, la règle est dans le troisième.
La seule condition propre à cette ressource est le recouvrement des périodes des deux lignes. Les
élèves n'ont pas de vœux. Le glisser-déposer est contrôlé sans code à part (la grille recalcule le
score). Tests : parité Python / Rust, périodes disjointes, cours de la classe jamais en conflit,
cascade enfant → parent (`test_solver.py`).

### D. Impression (`timetable_base/reports/timetable.py`)

`get_values_factory` reçoit un `page_items(db, model, resources, timeslot_lookup)` (par défaut, une
page par ressource et ses cours feuilles placés). Deux nouveaux états réutilisent tout le reste
(grille, couleurs, boîtes) : `timetable_student` (élèves) et `timetable_division_students` (classes,
« Emplois du temps des élèves », élèves par ordre alphabétique). Un morceau d'emploi du temps
effectif est présenté au gabarit par `_StudentFragmentCourse` : id du vrai cours (associations),
créneau de début du morceau (correspondance directe avec un `Timeslot`, § 10.C), durée et semaines
du morceau, mention « partiel ». Actions `report` sur `Student` et `Division`.

### E. Actions par ligne des listes (mécanisme générique)

`listConfig.rowActions` (type `RowAction`, `components/genericListRowContext.ts`) : `{id, label,
method, icon?, domain?, confirm?}`. `GenericListRow.vue` affiche un bouton libellé par action dans la
cellule d'actions, pour les seules lignes qui satisfont `domain` (`utils/domain.ts::evaluateDomain`,
le même évaluateur que les filtres). Au clic (`GenericList.vue::onRowAction`) :
- liste de ressource : `callInstanceMethod(title, item.id, method)` (appel générique de méthode,
  droits habituels), puis `resource:mutated` sur la ressource ;
- liste intégrée (`ListPreviewField.vue`, prop `rowActionHandler`) : ses lignes ne sont pas des
  enregistrements ; la méthode est celle de l'**enregistrement de la fiche**
  (`parentResource`, désormais passé à tout widget par `GenericForm.vue`), avec la ligne en
  paramètre `row`. Elle peut renvoyer `{mutated: [ressources]}` : ces ressources sont signalées
  modifiées, en plus de celle de la fiche, rechargée.

Premier usage : « Affecter » sur la liste des cours sans accompagnant (§ 33.G). Tests :
`GenericList.rowActions.test.ts`.

### F. Confirmation à l'enregistrement (mécanisme générique)

Un modèle peut déclarer `save_confirmations(self, db, vals) -> dict | None` : les effets d'une
modification à confirmer avant d'écrire, `{title, message, items: [{key, label, detail, choices:
[{value, label}], default}]}`. Le point d'entrée générique `PATCH /api/generic/{resource}/{id}`
(`generic.py::make_update_endpoint`) l'appelle : sans réponses, **409** avec
`detail.confirmation_required` ; avec `?confirmations=<json>` (`{key: value}`), les réponses sont
posées sur l'enregistrement (`_save_confirmation_answers`), que son `update()` applique. Côté
interface, `services/api.ts::updateGenericItem` intercepte le 409, ouvre
`SaveConfirmationDialog.vue` (montée une fois dans `App.vue`, état dans
`composables/useSaveConfirmation.ts`, un groupe de boutons radio par effet, le défaut pré-choisi) et
rejoue l'enregistrement avec les choix ; annuler lève « Enregistrement annulé. ». Toute modification
générique en profite (formulaire, liste, widgets).

Usages :
- `StudentAccompanimentProject` (changement de dates) : `base_school/models/dated_periods.py`
  classe chaque ligne datée qui a ses propres dates (`classify` : décaler/garder, raccourcir/détacher
  ou supprimer, supprimer/détacher) ; `update()` met à jour le projet, applique les choix
  (`apply_period_change`), puis vérifie qu'aucune ligne ne sort des dates (`outside_lines`). Sans
  réponses alors qu'il y a des effets (appel Python direct), `update()` refuse. Les lignes concernées
  viennent de `_period_dependents()` : accompagnants dans `base_school`, lignes d'emploi du temps
  ajoutées par l'extension `timetable_base` (qui revérifie aussi les conflits d'élève détaché) ;
- `StudentCourseAdjustment` : rattachée après coup à un projet aux mêmes dates, proposition de vider
  ses dates pour qu'elle suive le projet.

Tests : `test_save_confirmations_api.py` (409, puis enregistrement avec les choix),
`test_student_course_adjustment.py::TestDatesQuiSuiventLeProjet`.

**À la suppression** (audit d'architecture du 2026-12-29, SEP-4) : même mécanisme, par
`delete_confirmations(self, db, **kwargs) -> dict | None` (`CRUDMixin`, None par défaut ; une
surcharge complète `super()` avec `models/base.py::merge_confirmations`). `DELETE /{id}` et
`bulk_delete` (`generic.py::require_delete_confirmation`) répondent 409 `confirmation_required` tant
que l'appel ne porte pas `?confirmations=…` ; l'effet lui-même est appliqué par `delete()`, dans la
même transaction, confirmé ou non. Un effet seulement annoncé n'a pas de choix (`choices: []`) :
`SaveConfirmationDialog` le montre dans une liste, et `danger: true` met le bouton de confirmation
en couleur d'alerte. Usage : cours retirés de la grille par la suppression d'une ressource (§ 15.AJ).

### G. Accompagnants (`timetable_base/models/accompaniment.py`)

- `accompaniment_hours(db, project)` : heures de cours (moyenne des semaines A et B), heures
  accompagnées (un accompagnant actif du projet sur le cours), cours sans accompagnant — champs
  calculés du projet (`course_minutes`, `accompanied_minutes`, `unaccompanied_course_count`,
  `below_notification`), recalculés à chaque lecture (jamais mis en cache sur l'objet, qui survit aux
  modifications dans la même session). Compteur différé du tableau de bord sur
  `unaccompanied_course_count > 0`, évalué dans le navigateur (§ 28.Q) ;
- `accompaniment_plan(db, project)` : affectations, cours laissés de côté (suivi en partie,
  accompagnant déjà pris — `staff_busy`, même requête de chevauchement —, indisponible —
  `staff_unavailable`, vœu `Unsuited` sur un créneau du cours), retraits proposés. Assistant
  générique `assign_accompaniment` sur le projet (`rpc_preview_accompaniment`,
  `rpc_apply_accompaniment`), lignes à case « Affecter »/« Retirer » ;
- `unaccompanied_rows(db, student)` : champ calculé `Student.unaccompanied_courses` (liste intégrée)
  avec l'action par ligne « Affecter » (`rpc_assign_staff_to_course`).

### H. Corrections génériques faites au passage

- **Champs en lecture seule d'une fiche sans mise en page déclarée** (`GenericForm.vue`) : la mise
  en page automatique posait `disabled: false` en dur ; elle suit désormais `readOnly`, comme une
  mise en page déclarée. Une liste intégrée qui porte des actions par ligne ne doit donc pas être
  `readOnly` (elle serait désactivée) ; une liste intégrée désactivée masque ses actions.
- **Cellules modifiables de `many2many_ordered_list`** (mode association, retiré le 2026-12-28 : ces cellules sont désormais celles de la liste intégrée `one2many`) : toute colonne modifiable qui n'était pas une
  relation était un champ numérique (les dates des projets d'accompagnement ou des parties de classe
  d'un élève s'y affichaient vides). Le type vient maintenant du schéma publié du modèle des lignes
  (`columnKind` : date, liste de choix d'une énumération, case à cocher, texte, nombre).
- **Durée plus longue qu'un cours** (`DurationInput.vue`, `utils/duration.ts`) : la liste s'arrêtait
  à la durée maximale d'un cours (8 h) ; un champ peut déclarer `info={"max": …}` en minutes (heures
  hebdomadaires notifiées : 40 h).


## 34. Jeu de démonstration : la cité scolaire Claude Bernard

`python -m backend.app.demo.init_demo` (`backend/app/demo/`) crée une base réaliste, d'une taille
d'établissement réel, **par les chemins de l'application elle-même** autant que possible : les
assistants d'import STS-web et SIECLE, l'ORM pour les cours. Refondu le 2026-12-28 ; l'ancien jeu,
écrit à la main en SQL brut, comptait 3 classes de collège et 36 élèves.

### A. Le collège : les fichiers d'exemple « exemple2 »

`data/college_0750001A/` (voir son `README.md`) : Collège Claude Bernard, RNE `0750001A`,
2026-2027 — 20 classes dont une section sportive et une section musique par niveau, 60
enseignants, 24 matières aux codes nationaux, 500 élèves et 1 000 responsables, 507 séances
placées dont 36 groupes (barrettes de langues, groupes de section).
- `sts_imports.py` appelle `WizardStsImport` puis `WizardElevesImport` comme le formulaire, et
  tranche les deux points de l'étape « Correspondances » : niveau des MEF de section (quatre
  premiers chiffres du code), discipline des matières qu'aucun enseignant ne porte.
- `emp_sts_courses.py` lit le fichier montant `emp_sts` (que l'application exporte mais n'importe
  pas) : une séance = un `Course` placé ; un groupe de barrette (`6LV1.ALL1`) prend dans chaque
  classe une partie de la partition de sa barrette (`LV1`), les parties d'une partition étant
  disjointes — les langues d'une barrette se tiennent au même moment ; un groupe d'une seule classe
  (`6E2.HANDB`) a sa propre partition ; les élèves rejoignent la partie de leur langue (options
  SIECLE) ou de leur MEF de section ; les enseignants sont aussi rattachés aux services.
- Écarts avec exemple2 : `emp_sts` **régénéré** (copie adaptée de `generer_emp_sts.py`) pour
  qu'une matière n'ait lieu qu'une fois par jour pour une classe — le placement d'origine violait
  37 fois la règle par défaut ; **codes de groupe sans le point** (`6LV1ALL1`), l'application
  limitant un nom de groupe STS à 8 caractères (`sts_naming.py`).
- Résultat : emploi du temps faisable (0 au niveau dur hors les deux cours d'élèves détachés,
  laissés à placer).

### B. Le lycée : mêmes fichiers, construits

`data/lycee_0750002B/` (voir son `README.md`) contient les mêmes quatre fichiers pour le Lycée
Claude Bernard (`0750002B`), lus et importés comme ceux du collège. Ils sont construits par
`generer_lycee.py`, rangé dans le même dossier : il clone les éléments des fichiers du collège, à
graine fixe, et réécrit les mêmes fichiers à chaque lancement (`python3 generer_lycee.py`). 13 classes de la voie générale (5 secondes, 4 premières, 4 terminales, 35 élèves),
455 élèves venus en majorité de 3e du collège, 29 enseignants aux services de 12 à 20 h,
horaires officiels de la réforme du lycée :
- tronc commun en classe entière, anglais (langue A) compris ; EMC une heure par quinzaine ;
- langue B (espagnol, allemand, italien) en barrette par niveau ;
- spécialités en barrettes, une par élève et par barrette, chacune offerte dans une seule
  barrette : trois de 4 h en première, deux de 6 h en terminale ; maths expertes ou
  complémentaires dans une barrette d'options de terminale ;
- un groupe de barrette réunit les élèves de classes voisines, 36 au plus (nom de 8 caractères :
  `1S1MATH1`) ;
- **318 cours non placés** : son `emp_sts_0750002B_2026.xml` n'a ni `JOUR` ni `HEURE_DEBUT` —
  extension propre à la démonstration. Le lycée est un vrai problème pour le
  placement automatique.

### C. Ce que les fichiers ne portent pas

Ajouté par `init_demo.py` par-dessus les imports : réglages (année, récréations, demi-pension dans
la pause méridienne), semestres, alternances et vacances, calendrier des semaines, couleurs et
spécialités des matières, matières enseignées et préférée de chaque enseignant, budgets TRMD (heures
des cours par discipline), personnels non enseignants, un vœu « Indisponible » par établissement
(sur un créneau où l'enseignant n'a pas cours), deux élèves de 6e sans classe, salles et groupes de
salles (ci-dessous), deux sites à 10 minutes,
élèves détachés (ULIS en 6E1 avec AESH, UPE2A en 6E2), sept contraintes entre matières aux vrais
codes, compte `demo@skolastix.app`.

**Salles et groupes de salles.** Insérés en SQL brut : `add_room` écrit aussi la table d'arbre
(`classroom_closure`) de chaque salle, sa ligne réflexive comprise, que l'ORM écrirait de lui-même.
- **Collège** : « Salles banalisées » (22 salles), demandées par tous les cours sauf sciences,
  technologie, arts, musique et EPS ; « Salles de sciences du collège », avec « Salles de physique-chimie » et
  « Salles de SVT » (4 salles chacune), demandées par les cours de ces matières. Ces tailles suivent
  l'emploi du temps placé du fichier `emp_sts` (jusqu'à 19 cours ordinaires, 4 de physique-chimie et 4
  de SVT en même temps) : la capacité des groupes est respectée et l'attribution des salles du collège
  se fait entièrement (372 besoins, vérifié le 2026-12-29). Technologie, arts, musique et EPS ont une
  salle chacune, sans besoin déclaré : plusieurs de ces cours ont lieu en même temps.
- **Lycée** : 15 salles banalisées sans besoin ; « Salles de sciences », avec « Labos de SVT »,
  « Labos de physique-chimie » et « Salles informatique » (4 salles chacune), demandées par les cours
  de ces matières (cours non placés : rien à respecter).

Abandonnés faute d'équivalent dans les fichiers : le cours composé « Pôle Sciences »,
l'alignement des maths de 6e, les seuils de l'assistant des groupes de spécialité (les groupes du
lycée existent déjà).

### D. Ce que la démonstration a révélé

- **Un défaut de l'import SIECLE** : deux villes homonymes sans code postal (les arrondissements de
  Paris, créés depuis le seul code INSEE de l'établissement d'origine) tombaient sous la règle
  d'unicité nom + code postal et faisaient échouer l'import. La règle tient désormais compte du code
  INSEE (`base_school_french/models/ref_city.py`).
- **Un défaut de l'assistant des groupes de spécialité** : son volume par défaut était inversé
  (6 h en première, 4 h en terminale au lieu de 4 h et 6 h).
- **Une lenteur du solveur sur un lycée réel** : le placement des 318 cours du lycée calait vers 85
  cours en 300 s. Mesuré en retirant une fonction à la fois, les règles de matière dominaient
  (46 cours placés en 60 s avec elles, 215 sans) ; corrigé (§ 26.L, « Suite, avec des règles
  saisies ») : le lycée est placé, faisable, en 75 s. La demi-pension, les sites, les liens entre
  parties de classe et les besoins en labos pèsent peu chacun.
- **Un trou du modèle de conflits** : un cours de classe entière et un cours de groupe de la même
  classe n'étaient vus en conflit qu'à travers les liens entre parties de partitions différentes ;
  une classe qui n'a qu'une partition (les seules langues de 6e) pouvait se voir placer un cours en
  même temps que sa barrette sans alerte, et deux cours d'un même groupe aussi. Corrigé par la
  règle « Conflit de partie de classe » (`class_part_conflict`, deux moteurs, spec.md BR-001) :
  deux cours qui contiennent une même partie de classe ne se chevauchent pas — une paire qui
  partage déjà une classe directe reste au seul conflit de classe. Test :
  `test_class_part_conflict_class_course_against_its_own_barrette`.
