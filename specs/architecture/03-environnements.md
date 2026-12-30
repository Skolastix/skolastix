[Architecture technique](../architecture.md) › § 3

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
passe) est utilisé tel quel en local. `backend/conftest.py` purge les tables au début de la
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
