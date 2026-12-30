# Guide super-administrateur

Ce document s'adresse au **super-administrateur** de l'instance Skolastix : la personne qui
héberge et exploite le serveur, distincte du chef d'établissement (voir
[chef_etablissement_doc.md](chef_etablissement_doc.md)), qui n'a lui accès qu'aux données de sa
propre base.

Un super-administrateur agit au niveau de l'**instance** (le serveur, potentiellement partagé par
plusieurs établissements/bases) ; un admin de base n'agit que sur **sa** base (sauvegarde,
restauration, suppression — ni création, ni duplication).

> Les captures d'écran de ce document sont générées automatiquement par
> `frontend/scripts/doc-screenshots/capture-superadmin.mjs`. Ne pas les remplacer à la main :
> relancer le script après une évolution de l'interface.

## Sommaire

1. [Introduction](#1-introduction)
2. [Installation et démarrage](#2-installation-et-démarrage)
3. [Configuration de l'instance (`instance.yaml`)](#3-configuration-de-linstance-instanceyaml)
4. [Sécurité](#4-sécurité)
5. [Fournisseurs d'identité](#5-fournisseurs-didentité)
6. [Accès à la console super-admin](#6-accès-à-la-console-super-admin)
7. [Console d'administration](#7-console-dadministration)
8. [Emails sortants (SMTP)](#8-emails-sortants-smtp)
9. [Sauvegardes — bonnes pratiques](#9-sauvegardes--bonnes-pratiques)
10. [Dépannage / logs](#10-dépannage--logs)
11. [Assistant (module `llm_base`)](#11-assistant-module-llm_base)
12. [Instance de démonstration publique](#12-instance-de-démonstration-publique)
13. [Notifications (tablette, téléphone, navigateur)](#13-notifications-tablette-téléphone-navigateur)

## 1. Introduction

### Architecture globale

Vue d'ensemble de l'instance Skolastix et de ses échanges avec l'extérieur, notamment avec
SIECLE / STS-web (l'échange de données d'établissement utilisé dans l'Éducation nationale) :

```mermaid
flowchart TD
    subgraph Client["Postes clients (navigateur)"]
        Admin["Chef d'établissement<br/>(profil admin d'une base)"]
        Super["Super-administrateur"]
        WASM["Moteur SolverForge<br/>en WebAssembly<br/>(calcul dans le navigateur, par défaut)"]
    end

    subgraph Instance["Instance Skolastix (serveur)"]
        FE["Frontend SPA<br/>Vue 3 + Vite"]
        BE["Backend API<br/>FastAPI"]
        Solver["Moteur de contraintes côté serveur<br/>SolverForge (Rust)<br/>ou Timefold (JVM, optionnel)"]
        DB[("Base établissement<br/>SQLite ou PostgreSQL")]
    end

    OIDC["Fournisseur d'identité fédéré<br/>ex. EduConnect"]
    SMTP["Serveur SMTP<br/>envoi d'emails"]
    STS["SIECLE / STS-web<br/>Ministère / Académie"]

    Admin -->|HTTPS| FE
    Super -->|HTTPS| FE
    FE -->|API REST / JSON| BE
    BE -->|mode serveur| Solver
    Admin -.->|mode client| WASM
    BE -->|lecture / écriture| DB
    BE -->|authentification déléguée| OIDC
    BE -->|envoi d'emails| SMTP
    STS -->|"import : sts_emp_RNE_ANNEE.xml"| BE
    BE -->|"export : emp_sts_RNE_ANNEE.xml"| STS
```

- **Import descendant** (`sts_emp_<RNE>_<ANNEE>.xml`) : classes, groupes, enseignants, MEF...
  récupérés depuis STS-web via l'assistant d'import (voir
  [chef_etablissement_doc.md §5.1](chef_etablissement_doc.md#51-importer-depuis-sts-web-recommandé)).
- **Export montant** (`emp_sts_<RNE>_<ANNEE>.xml`) : groupes, affectations d'élèves et emploi du
  temps renvoyés vers STS-web.
- Ces échanges sont des **fichiers XML transmis par l'utilisateur** (dépôt/téléchargement manuel
  dans l'IHM) : Skolastix n'établit aucune connexion réseau directe vers SIECLE/STS-web.
- Une même instance peut héberger **plusieurs bases** (une par établissement), chacune isolée des
  autres (voir §7) — le schéma ne représente qu'une seule base pour rester lisible.

- **Où tourne le calcul de l'emploi du temps** : par défaut **dans le navigateur** de
  l'utilisateur (mode client), le serveur ne faisant que fournir les données et enregistrer le
  résultat ; en mode serveur, dans le backend. Voir §3, réglages du moteur.

Pour le détail technique de chaque composant, voir `specs/architecture.md`.

### Qu'est-ce que Skolastix

Skolastix est une suite de gestion d'établissement scolaire, dont la première application,
**Klepsydrix**, construit les emplois du temps. Skolastix est déployé sous forme d'une
**instance** de serveur qui peut héberger plusieurs **bases** indépendantes, une base
par établissement, chacune avec ses propres ressources (classes, enseignants, salles, emplois du
temps) et ses propres comptes.

### À qui s'adresse ce manuel

Ce manuel s'adresse au **super-administrateur** : la personne qui installe, configure et
maintient le serveur (souvent un service informatique académique ou un prestataire
d'hébergement), par opposition au chef d'établissement (voir
[chef_etablissement_doc.md](chef_etablissement_doc.md)) qui, lui, ne travaille qu'à l'intérieur
d'une base pour construire l'emploi du temps de son établissement. Le super-administrateur n'a
normalement pas vocation à modifier les données métier d'une base — son rôle porte sur
l'instance : création/duplication/suppression des bases, fournisseurs d'identité, sécurité,
sauvegardes.

## 2. Installation et démarrage

Deux façons d'installer un serveur :

- **le paquet Ubuntu** (`apt`, §2.9) : le plus simple pour un serveur de production sous Ubuntu
  26.04 LTS. Rien à compiler, mises à jour par `apt upgrade`, service déjà configuré. Moteur
  SolverForge uniquement (pas de Timefold) ;
- **le dépôt et `install.sh`** (§2.1 à §2.7) : pour le développement, une autre distribution ou
  macOS, ou le moteur Timefold.

### 2.1 Prérequis (communs à tous les systèmes)

| Dépendance | Version | Pourquoi |
|---|---|---|
| Git | — | cloner le dépôt |
| Python | 3.11+ (3.12 utilisé en développement) | backend FastAPI |
| Node.js / npm | Node **20+** | build et exécution du frontend Vue 3 / Vite |
| Rust (rustup) + compilateur C | toolchain stable | compiler le moteur de résolution SolverForge, pour le serveur et pour le navigateur (WASM) |
| Bibliothèques Pango/harfbuzz | — | rendu PDF par WeasyPrint (impression des emplois du temps) |
| JDK + paquet `timefold` | JDK 17+ — **optionnels** | uniquement pour le moteur Timefold (comparaisons entre moteurs, tests différentiels ; sans lui, ces tests sont marqués « skipped ») : `./install.sh --with-timefold`, qui installe aussi `backend/requirements-with-timefold.txt` |
| GNU gettext (`msgmerge`) | — (optionnel) | uniquement pour les **développeurs qui relèvent les textes de l'interface** à traduire (`npm run i18n:extract`, voir architecture.md § 28.L) : `apt install gettext`, `brew install gettext`, WSL sous Windows. Ni l'installation, ni la compilation de l'interface, ni le serveur n'en ont besoin |
| PostgreSQL | — (optionnel) | uniquement si `database.backend: postgresql` dans `instance.yaml` — SQLite (par défaut) ne demande rien de plus |

Tout le reste s'installe dans le dépôt lui-même : environnement virtuel Python (`backend/.venv`),
`node_modules`, chaîne Rust de l'utilisateur (`~/.cargo`). Aucune dépendance globale autre que les
paquets ci-dessus.

### 2.2 Installation — Linux (Debian / Ubuntu)

```bash
git clone <url-du-dépôt> skolastix
cd skolastix
./install.sh
```

Le script ([`install.sh`](../install.sh), détail en §2.5) installe les paquets système (sudo
requis), Rust, les dépendances Python et npm, compile le moteur SolverForge et l'IHM, puis crée
`instance.yaml` (à adapter, voir §3).

⚠️ Le paquet `nodejs` des dépôts Debian/Ubuntu est parfois ancien (bien en-dessous de la version
20 requise). Si `node -v` affiche moins que `v20`, installer Node.js via
[NodeSource](https://github.com/nodesource/distributions) ou [nvm](https://github.com/nvm-sh/nvm)
plutôt que le paquet `apt` par défaut, puis relancer `./install.sh --skip-system`.

**Autre distribution Linux** : installer à la main git, curl, python3 (+venv), Node.js 20+, un
compilateur C (gcc ou clang) et les bibliothèques Pango/harfbuzz, puis lancer
`./install.sh --skip-system`.

### 2.3 Installation — macOS

Même procédure, avec Homebrew (https://brew.sh) déjà installé :

```bash
git clone <url-du-dépôt> skolastix
cd skolastix
./install.sh
```

### 2.4 Installation — Windows (via WSL2)

Il n'existe pas de chemin d'installation natif Windows : `start_services.sh`, `install.sh` et les
scripts d'outillage sont tous des scripts bash, et l'activation d'un venv Python en PowerShell
diverge du reste de cette documentation. La voie recommandée — et la seule testée — est
**WSL2** (Windows Subsystem for Linux) avec une distribution Ubuntu :

```powershell
# Dans PowerShell (administrateur), une seule fois :
wsl --install -d Ubuntu
```

Une fois dans le terminal Ubuntu (WSL2), suivre exactement la procédure **Linux (Debian/Ubuntu)**
ci-dessus (§2.2). Le code peut être cloné directement dans le système de fichiers Linux de WSL2
(`~/klepsydrix`, pas `/mnt/c/...`) pour de meilleures performances de démarrage (`--reload`,
`node_modules`).

**Alternative pour un poste autonome, sans droits administrateur** : la distribution Windows
autonome (`Skolastix-<version>-setup.exe`, ou l'archive portable `.zip`). Elle s'installe pour
l'utilisateur courant, sans invite UAC et sans WSL2, et se met à jour toute seule, sur accord de
l'utilisateur. Le démarrage automatique à l'ouverture de session est optionnel et désactivé par
défaut. Elle fait tourner un serveur local réservé à ce poste (`127.0.0.1`), et son périmètre est
volontairement restreint : **SQLite + moteur SolverForge uniquement**, sans PostgreSQL ni
Timefold/JVM. Construction, publication et fonctionnement : voir `desktop/README.md`.

### 2.5 Script d'installation (`install.sh`) : installation ET mise à jour

[`install.sh`](../install.sh) (racine du dépôt) est la procédure unique, pour Linux
(Debian/Ubuntu, via `apt`) et macOS (via Homebrew). Dans l'ordre :

1. paquets système (sauf `--skip-system`), et Rust via rustup s'il est absent ;
2. venv backend et dépendances Python ;
3. dépendances npm (`npm ci` : versions exactes de `package-lock.json`, jamais réécrit) ;
4. moteur SolverForge compilé : module Python du serveur et binaire WASM du navigateur
   (`backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh`, compilation release, plusieurs Go dans
   `backend/app/modules/timetable_solver/models/solverforge_engine/rust/target/`). Les deux
   doivent venir des mêmes sources : ils annoncent une version des règles, et le serveur refuse un
   calcul fait dans le navigateur par un autre moteur que le sien (les utilisateurs voient alors
   « Une nouvelle version de Skolastix est disponible » ; recharger la page suffit après une mise à
   jour complète) ;
5. IHM compilée (`npm run build` → `frontend/dist`, servie par le backend) ;
6. `instance.yaml` créé depuis `instance.example.yaml` s'il n'existe pas, avec une `secret_key`
   tirée au hasard pour cette installation (fichier lisible par votre seul compte, puisqu'il la
   contient), comme le fait le paquet `.deb`.

Idempotent : c'est aussi la **procédure de mise à jour** après un `git pull` (venv et
`instance.yaml` jamais recréés, compilations incrémentales) :

```bash
git pull
./install.sh --skip-system
```

| Option | Effet |
|---|---|
| `--skip-system` | pas de paquets système, donc pas de sudo (mise à jour courante) |
| `--with-timefold` | installe aussi le moteur Timefold (`backend/requirements-with-timefold.txt`) et le JDK qu'il exige |
| `--skip-build` | dépendances seules, sans compilation Rust, WASM ni IHM |
| `--dev` | installe aussi les outils de développement (`backend/requirements-dev.txt` : `pytest`, et les analyseurs `ruff` et `mypy`), pour lancer la suite de tests du backend |

Les dépendances Python sont installées depuis des fichiers **verrouillés** (`backend/requirements.txt`
et ses voisins) : versions exactes de toutes les bibliothèques, et empreinte de chaque fichier
téléchargé, vérifiée à l'installation. Deux installations du même commit ont donc exactement les
mêmes versions, et un fichier altéré sur le dépôt de paquets est refusé.

Sous Windows, le lancer **depuis un terminal WSL2** (voir §2.4).

### 2.6 Premier démarrage et vérification

Avant le tout premier démarrage, la base par défaut (`timetable`) doit exister — `resolve_database`
refuse toute connexion sur une base inconnue (404 `DATABASE_UNKNOWN`, voir §10) :

```bash
source backend/.venv/bin/activate

# Base de démonstration (jeu de données complet, pratique pour découvrir l'application) :
python -m backend.app.demo.init_demo

# — OU — base vide de production (schéma + réglages système uniquement, sans données métier) :
python -m backend.app.core.init_db

deactivate
```

Pour créer d'autres bases par la suite (un vrai établissement supplémentaire), préférer la
console d'administration (§7, action **Créer une base**) plutôt que rejouer `init_db.py` en ligne
de commande — c'est le chemin qui gère aussi la création du compte admin désigné.

Démarrage des services :

```bash
./start_services.sh start
./start_services.sh status
```

**Adresse d'écoute** : `127.0.0.1` par défaut, c'est-à-dire **ce poste seulement**. Pour ouvrir
l'application au réseau (machine virtuelle jointe depuis la machine hôte, tablette de test, poste
d'un collègue), le demander explicitement :

```bash
./start_services.sh start --network          # ou : ./start_services.sh restart --network
# équivalent : SKOLASTIX_LISTEN_HOST=0.0.0.0 ./start_services.sh start
```

Backend et frontend suivent le même réglage (le frontend relaie `/api` vers le backend : ouvrir
l'un ouvrait l'autre). `start` rappelle l'adresse retenue à la fin de son affichage.

**Ports** : 8000 pour le backend et 3000 pour le frontend, par défaut. Si un autre programme les
occupe déjà sur la machine, en choisir d'autres. Il faut alors utiliser les mêmes valeurs pour
`stop`, `status` et `restart` : le plus simple est de les exporter une fois, par exemple dans
`~/.bashrc`.

```bash
export SKOLASTIX_BACKEND_PORT=8010 SKOLASTIX_FRONTEND_PORT=3010
./start_services.sh start
```

Le script ne reconnaît comme siens que les process de **ce** dépôt : son venv pour le backend,
son Vite pour le frontend. Un port occupé par un autre programme n'est jamais arrêté par `stop`.
`start` le signale au lieu de croire Skolastix déjà lancé. Si c'est le port du backend, il ne
démarre pas non plus le frontend, qui relaierait `/api` vers cet autre programme. Un frontend
déjà lancé qui relaie vers un autre port que le backend configuré (par exemple après un premier
`start` sans l'`export`) est relancé automatiquement ; `status` affiche vers quel port il
relaie.

Vérification :
- Backend : [http://localhost:8000/api/docs](http://localhost:8000/api/docs) (Swagger UI) doit
  répondre.
- Frontend : [http://localhost:3000](http://localhost:3000) doit afficher l'écran de connexion.
- `./start_services.sh logs` en cas de doute — voir aussi §10 pour les erreurs courantes.

**Arrêter ou redémarrer pendant une résolution serveur** (`stop`, `restart`, Ctrl+C, SIGTERM) :
l'exécuteur des calculs (dans le backend par défaut, à part avec `server_executor: separate`, §2.8)
interrompt d'abord proprement les résolutions en cours, comme le bouton « Arrêter », et
**enregistre leur meilleure solution** avant de s'arrêter. Le journal affiche alors
« Arrêt : interruption propre de N résolution(s) en cours ». Les demandes encore **en file
d'attente** ne sont pas perdues : elles restent demandées et repartent au démarrage suivant. Le délai accordé est
`timetable_solver.shutdown_timeout_seconds` (60 s par défaut, voir `instance.example.yaml`) ; au-delà,
la résolution est perdue. `start_services.sh stop` attend la fin du process jusqu'à 90 s avant
un arrêt forcé (`kill -9`). Un `kill -9` direct, lui, perd toujours la résolution en cours.

En production sous systemd, garder `TimeoutStopSec` au-dessus de ce délai : la valeur par défaut
(90 s) convient avec le réglage par défaut. Ne pas utiliser `KillSignal=SIGKILL`.

### 2.7 Production : service systemd

`start_services.sh` est un outil de **développement** (Vite, rechargement automatique, écoute sur
toutes les interfaces). En production, le backend tourne seul, comme service systemd, derrière le
reverse proxy qui fait le HTTPS. Il sert alors aussi l'IHM compilée.

Exemple prêt à adapter : [`deploy/systemd/skolastix.service.example`](../deploy/systemd/skolastix.service.example).
Ses commentaires couvrent l'installation, la mise à jour et la rotation des journaux. Les points
importants :

- écoute sur `127.0.0.1` uniquement : joignable seulement via le reverse proxy ;
- **un seul worker** avec le réglage par défaut du dépôt (`timetable_solver.server_executor: in_web`) :
  l'exécuteur des calculs vit dans le site, et un deuxième worker refuse de démarrer. Conseillé en
  production, comme le fait le paquet (§2.9) : `server_executor: separate`, le service de calcul à
  part et un worker par cœur, 4 au plus (§2.8) ;
- `TimeoutStopSec=90`, au-dessus de `timetable_solver.shutdown_timeout_seconds` : un arrêt ou un
  redémarrage pendant une résolution enregistre sa meilleure solution ;
- journaux dans `/var/log/skolastix/backend.log`, l'emplacement attendu par les jails fail2ban
  (§4) ;
- redémarrage automatique en cas de plantage ;
- **durci** : tout le système est en lecture seule pour le service, code du dépôt compris, sauf
  trois dossiers à créer avant le premier démarrage, `data/` (bases SQLite et leurs sauvegardes
  automatiques), `run/` (clé de session générée, verrous) et `logs/` (journaux de la JVM de
  Timefold) ; plus ni droits root, ni périphériques, ni `/tmp` partagé, appels système limités, et
  au plus les trois quarts de la mémoire (`MemoryMax`). Les commentaires de l'exemple expliquent
  chaque ligne ; `systemd-analyze security skolastix` note l'exposition (1,6 sur 10, contre 8,7
  avant ce durcissement). Les bases SQLite doivent donc vivre dans `data/` :
  `database.directory: /chemin/vers/skolastix/data` dans `instance.yaml` (sur une installation
  existante, déplacer les `*.db` de la racine du dépôt vers `data/`, service arrêté). Inutile avec
  PostgreSQL.

```bash
sudo install -d -o skolastix -g skolastix -m 0750 /chemin/vers/skolastix/{data,run,logs}
sudo cp deploy/systemd/skolastix.service.example /etc/systemd/system/skolastix.service
sudo nano /etc/systemd/system/skolastix.service       # chemins, utilisateur, port
sudo systemctl daemon-reload
sudo systemctl enable --now skolastix
```

Mise à jour : `git pull && ./install.sh --skip-system && sudo systemctl restart skolastix`.

### 2.8 Calculs serveur : où et comment ils tournent, plusieurs workers

Ne concerne que les calculs faits **sur le serveur** (`timetable_solver.execution_mode: server`,
seul mode possible avec Timefold). En mode `client` (défaut), les calculs tournent dans le
navigateur et l'exécuteur n'a rien à faire ; mais `server_executor` décide toujours du nombre de
workers possible pour le site (un seul avec `in_web`).

Trois acteurs :

- **le site** : les workers uvicorn, qui répondent aux clics, affichent les pages, impriment ;
- **l'exécuteur des calculs** : le chef de file, toujours **unique** par instance. Il tient la file
  d'attente de toutes les bases, démarre un calcul quand une place se libère
  (`max_concurrent_solves`), et sait où en est chacun (score, temps écoulé) ;
- **les calculs** eux-mêmes.

Deux réglages indépendants de la section `timetable_solver:` :

- `server_executor` — où vit l'exécuteur : `in_web` (défaut), dans le site, qui n'a alors qu'**un**
  worker ; `separate`, dans son propre programme, avec son service systemd
  ([`deploy/systemd/skolastix-solver.service.example`](../deploy/systemd/skolastix-solver.service.example)) :
  le site peut avoir autant de workers qu'on veut, tous à égalité, et se relancer sans interrompre
  aucun calcul ;
- `server_calculations` — comment tourne chaque calcul : `thread` (défaut), dans le processus de
  l'exécuteur, le moins de mémoire, mais un plantage du moteur emporte tous les calculs en cours ;
  `process`, un processus par calcul : un plantage n'emporte que le sien.

| Case | Réglages | Processus (8 calculs, 3 workers) | Un calcul plante | On relance le site | À installer | Pour qui |
|---|---|---|---|---|---|---|
| A | `in_web` + `thread` | 1 | Tout tombe : site et calculs | Calculs perdus | Rien de plus | Version de bureau, petit serveur (défaut) |
| B | `in_web` + `process` | 1 web + jusqu'à 8 | Seul ce calcul est perdu | Calculs perdus | Rien de plus | Petit serveur qui veut isoler les plantages |
| C | `separate` + `thread` | 3 web + 1 exécuteur | Tous les calculs perdus, le site reste debout | Les calculs continuent | Le service de calcul | Plusieurs workers, mémoire comptée |
| D | `separate` + `process` | 3 web + 1 exécuteur + jusqu'à 8 | Seul ce calcul est perdu | Les calculs continuent | Le service de calcul | Plusieurs workers, le plus robuste |

Dans les quatre cases, l'utilisateur voit la même chose : mêmes écrans, même progression, même
bouton « Arrêter », arrêt immédiat. La base ne reçoit que les changements d'état d'un calcul
(demandé, en cours, terminé), jamais sa progression.

**Passer à plusieurs workers** (cases C et D) :

1. `server_executor: separate` dans `instance.yaml` ;
2. installer et démarrer le service de calcul, avec le **même** `SKOLASTIX_CONFIG` et le **même**
   utilisateur que le site (ils se retrouvent par le dossier `run/` à côté d'`instance.yaml`). Le
   site le démarre avec lui (`Wants=` de l'exemple) ; repassé en `in_web`, il se met de côté tout
   seul (`ExecCondition=`), sans erreur :
   ```bash
   sudo cp deploy/systemd/skolastix-solver.service.example /etc/systemd/system/skolastix-solver.service
   sudo nano /etc/systemd/system/skolastix-solver.service      # chemins, utilisateur
   sudo systemctl daemon-reload
   sudo systemctl enable --now skolastix-solver
   ```
3. dans `skolastix.service`, `--workers N` (le nombre de cœurs, `nproc`, 4 au plus : c'est le
   choix du paquet), puis `sudo systemctl restart skolastix`.

En développement, `./start_services.sh start` lance aussi l'exécuteur à part quand
`server_executor` vaut `separate` (journal `logs/executor-<port>.log`), sans rechargement
automatique : `./start_services.sh restart` après une modification du code des calculs.

**Mémoire à prévoir** : chaque worker a ses processus d'impression (`printing.workers`, 100 à
200 Mo chacun) ; avec `server_calculations: process`, chaque calcul simultané a son processus (150
à 250 Mo de plus — environ 200 Mo mesurés avec SolverForge sur la base de démonstration), et sa
propre JVM avec Timefold — `jvm_max_heap_mb` borne alors **chaque**
calcul, et le total peut atteindre `max_concurrent_solves × jvm_max_heap_mb` (l'exécuteur l'écrit
dans son journal au démarrage).

**Limiteur de débit de la connexion** : ses compteurs sont propres à chaque worker. Avec N workers,
chaque plafond est multiplié par N (au pire 4 × 10 essais par heure sur un compte depuis une
adresse, avec le paquet). C'est un choix (2026-12-30) : pas de compteur partagé, une fenêtre d'une
heure, et fail2ban (§4), qui lit le journal commun à tous les workers, comme protection principale.

Avec le paquet Ubuntu (§2.9), c'est le réglage par défaut : `server_executor: separate` dans
`/etc/skolastix/instance.yaml`, les deux services activés, et un worker par cœur, 4 au plus.

### 2.9 Installation par paquet (Ubuntu 26.04 LTS, `apt`)

Chaque version de Skolastix publie un paquet `.deb` pour Ubuntu 26.04 LTS, en `amd64` (Intel, AMD)
et en `arm64`, dans un dépôt APT signé hébergé sur les Releases GitHub du projet. Le paquet contient
tout : son propre Python, les dépendances, le moteur SolverForge et l'interface compilée. Il n'y a
rien à compiler sur le serveur. Seules les bibliothèques d'impression (Pango) viennent d'Ubuntu.

**Installer** (une fois) :

```bash
sudo install -d -m 0755 /etc/apt/keyrings
sudo curl -fsSL -o /etc/apt/keyrings/skolastix.gpg \
  https://github.com/skolastix/skolastix/releases/latest/download/skolastix-archive-keyring.gpg
sudo tee /etc/apt/sources.list.d/skolastix.sources >/dev/null <<'EOF'
Types: deb
URIs: https://github.com/skolastix/skolastix/releases/latest/download/
Suites: ./
Signed-By: /etc/apt/keyrings/skolastix.gpg
EOF
sudo apt update
sudo apt install skolastix
```

Sans le dépôt, on peut aussi télécharger le `.deb` depuis la page d'une Release et l'installer avec
`sudo apt install ./skolastix_X.Y.Z_amd64.deb` ; il faudra alors refaire la même chose à chaque
version.

L'installation crée l'utilisateur système `skolastix`, la configuration et les deux services (le
site, et l'exécuteur des calculs à part, §2.8), qu'elle démarre aussitôt :

| Emplacement | Contenu |
|---|---|
| `/etc/skolastix/instance.yaml` | configuration (§3), avec une clé `secret_key` tirée au hasard pour cette machine. Lisible seulement par root et le service. La référence complète des réglages est dans `/opt/skolastix/share/instance.example.yaml` |
| `/var/lib/skolastix/data/` | bases SQLite et leurs sauvegardes. Chaque base est en journal WAL : pendant que le service tourne, deux fichiers `<base>.db-wal` et `<base>.db-shm` l'accompagnent (normaux, effacés à l'arrêt). Ne copiez pas un `.db` à chaud : arrêtez le service, ou utilisez le bouton « Sauvegarder » de la console. Le dossier doit être sur un disque local, pas sur un partage réseau |
| `/var/log/skolastix/` | `backend.log` (et `solver.log`), avec rotation hebdomadaire |
| `/opt/skolastix/` | l'application, remplacée à chaque mise à jour : ne rien y modifier |

**Premier démarrage** : créer la base par défaut, puis régler l'adresse publique.

```bash
sudo skolastix init-db        # base vide, pour un établissement
# — OU —
sudo skolastix init-demo      # base de démonstration
```

Ces deux commandes refusent d'écraser une base existante (`--force` pour l'effacer et la recréer).
Ensuite, dans `/etc/skolastix/instance.yaml`, renseigner au moins `server.public_base_url` (l'adresse
HTTPS publique) et, si le reverse proxy tourne sur la même machine, `server.trusted_proxies`. Puis
`sudo systemctl restart skolastix`. Le service écoute sur `127.0.0.1:8000` : il faut un reverse
proxy HTTPS devant ([`deploy/reverse-proxy/Caddyfile.example`](../deploy/reverse-proxy/Caddyfile.example)),
et la checklist de sécurité (§4) reste valable.

**La commande `skolastix`** remplace les `python -m …` des sections précédentes. Elle s'utilise avec
`sudo`, et travaille sous l'identité du service :

| Commande | Effet |
|---|---|
| `sudo skolastix init-db` / `init-demo` | crée la base par défaut (vide ou de démonstration) |
| `sudo skolastix modules list` | modules chargés ; `modules sync --db <base>` pour mettre une base à niveau à la main |
| `sudo skolastix hash-password` | hash du mot de passe maître (§6), à coller dans `master_db_local_auth.password_hash` |
| `skolastix version` | version installée |

**Mettre à jour** :

```bash
sudo apt update && sudo apt upgrade
```

Le service est arrêté pendant la mise à jour, puis relancé. L'arrêt enregistre la meilleure
solution des calculs serveur en cours. Au redémarrage, chaque base en retard est mise à niveau,
avec une sauvegarde préalable et un retour en arrière automatique en cas d'échec.

**Mise à jour d'une installation d'avant le 30 décembre 2026** : l'exécuteur des calculs y vivait
dans le site, avec un seul worker. Si `instance.yaml` ne dit rien de `timetable_solver.server_executor`,
la mise à jour y ajoute `server_executor: separate` (avec un commentaire), active le service de
calcul et relance le site avec un worker par cœur, 4 au plus. Une valeur écrite par vous, `in_web`
comprise, n'est jamais modifiée : le site garde alors un seul worker, et le service de calcul se met
de côté tout seul. Une version
n'arrive dans le dépôt qu'une fois publiée par l'équipe du projet. Le dépôt ne propose que la
dernière version : pour revenir à une version précédente, télécharger son `.deb` sur la page de sa
Release.

**Réglages du service** : port et nombre de workers se changent sans toucher au fichier du
paquet, par `sudo systemctl edit skolastix` :

```ini
[Service]
Environment=SKOLASTIX_PORT=8010
Environment=SKOLASTIX_WORKERS=2
```

Sans `SKOLASTIX_WORKERS`, `skolastix serve` lance un worker par cœur (4 au plus) avec
`server_executor: separate`, un seul avec `in_web` ; le nombre retenu est écrit au début de
`backend.log`. Plusieurs workers demandent `server_executor: separate` (§2.8). Chaque worker a ses
processus d'impression (`printing.workers`), créés à la première impression : sur une petite
machine, baisser l'un ou l'autre.

Les deux services du paquet sont **durcis** (même bloc que l'exemple du §2.7) : seul
`/var/lib/skolastix` est inscriptible, en plus des journaux, et la mémoire est plafonnée aux trois
quarts de celle de la machine (`MemoryMax=75%`). Pour changer ce plafond, ou ouvrir un dossier de
plus en écriture (bases sur un autre disque, par exemple), même méthode :

```ini
[Service]
MemoryMax=4G
ReadWritePaths=/srv/skolastix-bases
```

**Désinstaller** : `sudo apt remove skolastix` retire l'application et garde la configuration ;
`sudo apt purge skolastix` supprime aussi la configuration et les journaux. Les bases
(`/var/lib/skolastix`) ne sont **jamais** supprimées par le paquet.

**Limites** : Ubuntu 26.04 LTS seulement (le paquet peut fonctionner sur d'autres distributions
récentes, mais il n'y est pas testé) ; moteur SolverForge seulement (pour Timefold, installer par
`install.sh --with-timefold`). PostgreSQL fonctionne comme avec l'autre installation : réglages
`database:` d'`instance.yaml` (§3).

## 3. Configuration de l'instance (`instance.yaml`)

Fichier à la racine du dépôt (gitignoré, jamais commité — il peut contenir des secrets), copié
depuis `instance.example.yaml` (le gabarit documenté et versionné). Le chemin peut être surchargé
via la variable d'environnement `SKOLASTIX_CONFIG`. L'ancien nom `KLEPSYDRIX_CONFIG`, que pose
l'unité systemd d'un serveur installé avant le changement de nom, reste lu à défaut ; les autres
variables (`KLEPSYDRIX_BACKEND_PORT`…) sont à renommer en `SKOLASTIX_…`.

```yaml
modules:                     # obligatoire — modules chargés, voir « Modules » ci-dessous
  - base_school
  - timetable_base

language: fr                 # langue par défaut des utilisateurs (fr, en) — chacun peut choisir la sienne

database:
  backend: sqlite            # sqlite | postgresql
  directory: .                # obligatoire si backend=sqlite (répertoire des fichiers *.db)
  # host: /var/run/postgresql # obligatoire si backend=postgresql (socket local si commence par "/")
  # port: 5432
  # user: skolastix
  # password: ${env:PGPASSWORD}
  # database_prefix: skolastix_

server:
  allowed_origins:
    - http://localhost:3000
  # trusted_proxies:          # IP/CIDR du reverse proxy en production (voir §4) — vide par défaut
  #   - 127.0.0.1
  public_base_url: http://localhost:3000   # URL publique de CETTE instance (liens d'emails)

# Signe les cookies de session — voir §4. Absente : clé tirée au hasard au premier démarrage.
secret_key: ${env:SKOLASTIX_SECRET_KEY}

identity_providers:
  - key: local
    label: Compte local
    protocol: local_password
    active: true
  # - key: educonnect             # fournisseur OIDC fédéré — voir §5
  #   ...

super_admins: []                  # paires OIDC nommées — voir §6
# - provider_key: educonnect
#   subject: 1234567890abcdef

master_db_local_auth:             # voie de secours super-admin sans OIDC — voir §6
  enabled: false
  password_hash: ${env:SKOLASTIX_MASTER_PASSWORD_HASH}
  ip_allowlist: []

smtp:                             # voir §8
  host: smtp.example.com
  port: 587
  user: noreply@skolastix.example.com
  password: ${env:SMTP_PASSWORD}
  from_address: noreply@skolastix.example.com
  use_tls: true

auth:
  password_reset_ttl_minutes: 60
  session_idle_timeout_minutes: 720       # 12 heures sans activité
  session_absolute_timeout_minutes: 720   # 12 heures après la connexion, même actif

printing:                         # impression PDF, section facultative
  workers: auto                   # processus d'impression (0 = dans le serveur)
  timeout_seconds: 300
  max_queue: 20
  max_tasks_per_worker: 50
```

- **Impression (`printing:`)** : chaque impression PDF est convertie dans un processus séparé, ce
  qui permet à plusieurs utilisateurs d'imprimer **en même temps** sans s'attendre les uns les autres
  (une impression seule ne va pas plus vite). `workers: auto` (défaut) prend le nombre de cœurs moins
  un, entre 1 et 4 ; compter **100 à 200 Mo de mémoire par processus**, créés seulement à la
  première impression. `0` revient à l'ancien fonctionnement : une impression à la fois, dans le
  serveur. Au-delà de `max_queue` impressions en attente, les suivantes sont refusées avec « Trop
  d'impressions en cours : réessayez dans un instant ». Détails : `specs/architecture.md` §22.J.
- La convention `${env:NOM_VAR}` substitue la variable d'environnement correspondante — utile
  pour tout secret (mot de passe SMTP, `secret_key`...) sans l'écrire en clair dans le fichier.
- **Cas PostgreSQL** : renseigner `database.host` (chemin de socket local commençant par `/`, ou
  hôte/IP distant), `port`, `user`, `password`, `database_prefix` (préfixé à chaque nom de base —
  ex. `skolastix_timetable`). Le rôle PostgreSQL de l'application doit avoir les droits
  **`CREATEDB` et `CREATEROLE`** (et ne pas être super-utilisateur en production) :
  `CREATE ROLE skolastix LOGIN CREATEDB CREATEROLE;` (ou, pour un rôle existant,
  `ALTER ROLE skolastix CREATEROLE;`). `CREATEROLE` sert à créer, pour chaque base, son **rôle
  dédié** `skolastix_db_<base>` (sans connexion ni aucun droit, propriétaire de cette seule base),
  sous lequel une restauration s'exécute (voir §7 « Sauvegarder / Restaurer »). Depuis
  PostgreSQL 16, ce droit ne vaut que pour les rôles que l'application a créés elle-même. Sans lui,
  les bases se créent comme avant, mais la restauration est refusée. **Instance antérieure au changement de nom** : le préfixe par défaut
  était `klepsydrix_` ; pour garder les bases existantes, écrire `database_prefix: klepsydrix_`.
  L'authentification "peer" (socket Unix, sans mot de passe) convient
  pour un PostgreSQL local. Chaque base logique Skolastix devient alors une base PostgreSQL
  distincte, nommée `<database_prefix><slug>`.
- **Calcul automatique** (section `timetable_solver:`, module du même nom ; les anciens noms
  `SOLVER_*`, au premier niveau du fichier, restent lus — rien à réécrire sur une installation
  existante). Deux réglages indépendants :
  - `execution_mode` : `client` (défaut) fait tourner les calculs **dans le navigateur**
    de l'utilisateur, avec le moteur SolverForge compilé en WebAssembly ; `server` les fait
    tourner dans le backend. En mode client, la charge de calcul ne pèse pas sur le serveur, mais
    le serveur ignore les calculs en cours : fermer l'onglet les interrompt, et ni la file
    d'attente ni le mode exclusif ne s'appliquent ;
  - `engine` : `solverforge` (défaut) ou `timefold`, pour le mode serveur seulement.
    Timefold exige `./install.sh --with-timefold` (paquet et JDK) ; le backend **refuse de
    démarrer** avec `execution_mode: client` et `engine: timefold`, Timefold ne pouvant pas
    tourner dans un navigateur.

  La même section règle les durées de calcul, le nombre de résolutions simultanées
  (`max_concurrent_solves`), le délai d'arrêt, et, pour les calculs serveur, où vit l'exécuteur des
  calculs et comment tourne chaque calcul (`server_executor`, `server_calculations` : voir §2.8 et
  `instance.example.yaml`). Une variable d'environnement
  `TIMETABLE_SOLVER__<RÉGLAGE>` (ex. `TIMETABLE_SOLVER__ENGINE`) l'emporte sur le fichier. Sans le
  module `timetable_solver`, les cours se placent à la main : ni assistants de calcul, ni score,
  ni aide au placement.
- **Modules** : la liste `modules` dit quelles fonctions cette instance utilise, pour toutes ses
  bases. Par défaut, elle contient tous les modules livrés ; on retire ceux dont on ne veut pas,
  puis on redémarre. Sans cette ligne, le serveur refuse de démarrer et affiche la ligne à ajouter.
  Lors d'une mise à jour, `install.sh` l'ajoute à un `instance.yaml` qui ne l'a pas encore (avec
  tous les modules), puis signale les nouveaux modules sans les ajouter — sauf un module issu d'un
  module déjà listé, ajouté une fois pour que la fonction ne disparaisse pas. Au démarrage, chaque
  base est **mise à niveau automatiquement** (sauvegarde préalable ; en cas d'échec, la base est
  restaurée et reste indisponible avec son motif dans les journaux, les autres bases continuent de
  fonctionner). Pour choisir soi-même le moment, sur un serveur qui héberge beaucoup de bases :
  `auto_upgrade: false`, puis `backend/.venv/bin/python -m backend.app.core.modules sync --db <base>`
  (ou `--all`). Retirer un module ne supprime aucune donnée : ses écrans disparaissent, ses données
  restent et reviennent avec lui.
- Le fichier grandit au fil des chantiers (voir `instance.example.yaml` pour la version la plus à
  jour et entièrement commentée) — une seule section par domaine, jamais de fichier de config
  supplémentaire.

## 4. Sécurité

- **`secret_key`** : signe les cookies de session (instance et OIDC). La connaître suffit à se
  faire passer pour n'importe qui, y compris le super-administrateur. **Il n'existe plus de clé de
  démonstration** :
  - `install.sh` et le paquet `.deb` la tirent au hasard à l'installation et l'écrivent dans
    `instance.yaml` ;
  - si elle est absente (ou `${env:SKOLASTIX_SECRET_KEY}` sans variable définie), l'application en
    tire une au **premier démarrage** et la range dans `run/secret_key`, à côté d'`instance.yaml`
    (paquet `.deb` : `/var/lib/skolastix/run/secret_key`), lisible par le seul compte du service
    (droits 0600, resserrés au démarrage si quelqu'un les a élargis). Elle est réutilisée ensuite ;
  - l'ancienne valeur de démonstration (`klepsydrix-dev-secret-change-me`), si un vieux
    `instance.yaml` la porte encore, est **ignorée** (un avertissement au démarrage demande de
    retirer la ligne) : c'est la clé générée qui signe ;
  - **plusieurs machines** servent la même instance : renseigner la **même** `secret_key` sur
    chacune, sinon une session ouverte sur l'une est refusée par l'autre ;
  - **renouveler la clé** (fuite, départ d'un administrateur) : changer `secret_key`, ou effacer
    `run/secret_key` si elle est générée, puis redémarrer. Tout le monde est déconnecté ;
  - le répertoire `run/` doit être inscriptible par le service : sinon le démarrage s'arrête avec
    un message qui le dit.
- **`server.trusted_proxies`** : à renseigner dès qu'un reverse proxy (nginx, Caddy...) est placé
  devant l'application pour terminer le HTTPS — sinon `master_db_local_auth.ip_allowlist` filtrerait
  sur l'IP du proxy plutôt que celle du client réel (toujours accepté ou toujours refusé selon les
  cas, voir le commentaire dans `instance.example.yaml`).
- **`master_db_local_auth.ip_allowlist`** : restreint par IP/CIDR l'accès au mot de passe maître —
  vide par défaut (aucune restriction).
- **`auth.session_idle_timeout_minutes`** : durée d'inactivité avant expiration d'une session
  instance (12 heures par défaut) — chaque requête authentifiée fait glisser cette fenêtre.
- **`auth.session_absolute_timeout_minutes`** : durée de vie d'une session depuis la connexion
  (12 heures par défaut), au-delà de laquelle il faut se reconnecter même en restant actif. Un
  cookie volé ne sert donc jamais plus longtemps. Une instance où chacun travaille sur son propre
  poste peut l'allonger (par exemple 10080, sept jours) en gardant l'inactivité courte.
- **Déconnexion** : « Se déconnecter » révoque la session (le cookie recopié ailleurs ne sert plus) ;
  « Me déconnecter de tous mes appareils », dans le menu du compte, ferme toutes les sessions du
  compte. Les sessions révoquées sont notées dans chaque base (table `revoked_sessions`, qui se vide
  d'elle-même) ; celles de la console d'instance (mot de passe maître, super-administrateurs), dans
  `run/console_session_epoch` : se déconnecter de la console y ferme toutes les sessions de console
  ouvertes avant. Au déploiement de cette version (2026-12-30), tout le monde se reconnecte une
  fois.
- **Limitation de débit de la connexion locale** (`auth:`) : trois compteurs d'échecs sur une
  fenêtre de `rate_limit_window_minutes` (60 min ; 15 avant le 30 décembre 2026) —
  `rate_limit_attempts` (10) pour un compte depuis
  une adresse, `rate_limit_attempts_per_ip` (50) pour une adresse tous comptes confondus (contre la
  « pulvérisation » d'un mot de passe courant sur de nombreux comptes), `rate_limit_attempts_per_account`
  (20) pour un compte toutes adresses confondues. Au-delà du dernier, le compte est bloqué pour tout
  le monde le temps de la fenêtre, titulaire compris : relever la valeur si cela gêne. Un identifiant
  inconnu prend le même temps de réponse qu'un mauvais mot de passe. Ces compteurs sont propres à
  chaque worker du serveur : avec N workers (4 au plus avec le paquet), chaque plafond est multiplié
  par N. C'est voulu (pas de compteur partagé) : fail2ban, ci-dessous, reste la protection
  principale.
- **Taille des requêtes** : `server.max_upload_mb` (25 Mo) et `server.max_restore_upload_mb`
  (500 Mo, restauration) sont comptés sur les octets réellement reçus, quelle que soit la façon
  d'envoyer le corps. Le reverse proxy d'exemple pose en plus `request_body { max_size 500MB }`
  (nginx : `client_max_body_size 500m;`) : à aligner si `max_restore_upload_mb` change.
- **`deploy/fail2ban/`** : filtres et exemples de jails fail2ban pour la connexion locale
  (`skolastix-local-login.conf`) et le mot de passe maître (`skolastix-master-auth.conf`).
  **Non optionnel en production** : fail2ban est la protection anti-brute-force PRINCIPALE. Le
  plancher applicatif ci-dessus compte par worker, et ne remplace pas un bannissement réseau qui lit
  le journal commun à tous les workers (`architecture.md` §17.H). Les jails gardent leur fenêtre
  `findtime` de 15 minutes : elles comptent par adresse, tous comptes confondus, et un établissement
  sort souvent par une seule adresse. Les jails attendent les logs au format écrit par `main.py`
  (`WARNING [db=...] backend.app.core.api.auth_endpoints: Échec de connexion...`), typiquement dans
  `/var/log/skolastix/backend.log` en production, là où écrit le service systemd fourni (§2.7).
  **Mise à jour d'une instance installée avant le 22 décembre 2026** : le nom écrit dans ces lignes
  est passé de `backend.app.api.auth_endpoints` à `backend.app.core.api.auth_endpoints`. Recopier
  les filtres `skolastix-local-login.conf` et `skolastix-password-reset.conf` dans
  `/etc/fail2ban/filter.d/` puis `sudo systemctl reload fail2ban` : les anciens ne reconnaissent pas
  le nouveau nom, et la protection cesserait sans bruit. Les nouveaux acceptent les deux noms.
  **Depuis le 30 décembre 2026**, ces lignes ne contiennent plus l'identifiant saisi (une adresse
  e-mail) mais son **empreinte** de 8 caractères (`empreinte de l'identifiant : 3fa9c21b`, voir
  « Registre RGPD » ci-dessous) : fail2ban n'en a pas besoin, seule l'adresse IP compte. Les filtres
  livrés acceptent les deux formats ; un filtre recopié avant cette date ne reconnaît que l'ancien,
  le recopier de la même façon.
- **HSTS** (`Strict-Transport-Security: max-age=31536000`, un an) : posé par l'application dès que
  `server.public_base_url` est en `https`, et par le Caddyfile d'exemple. Un navigateur qui a vu
  l'instance une fois en HTTPS n'y revient plus jamais en clair. Conséquence : une fois publié, le
  domaine doit **rester** en HTTPS pendant un an (un certificat expiré bloque l'accès au lieu
  d'afficher un avertissement contournable). `includeSubDomains` et `preload` ne sont pas posés :
  ils engagent tous les sous-domaines, à ajouter dans le Caddyfile en connaissance de cause.
- **Aucune ressource tierce dans l'interface** : la politique de sécurité du contenu (CSP) n'autorise
  que l'instance elle-même. Les polices (Inter) sont livrées avec l'application ; aucune adresse IP
  d'utilisateur ne part chez un fournisseur de polices.
- **HTTPS obligatoire en production**, terminé par un reverse proxy (Caddy ou nginx) qui relaie
  TOUT le trafic vers le backend : c'est le backend qui sert aussi l'IHM compilée, avec son cache
  et sa CSP. Exemple prêt à adapter : `deploy/reverse-proxy/Caddyfile.example`, qui documente en
  commentaire une variante optionnelle où Caddy sert lui-même `/assets/*`, si un besoin de
  performance est mesuré.
- **IHM compilée** : `./install.sh` la compile, à l'installation comme à chaque mise à jour du code
  (§2.5). Sans build, la page d'accueil répond 503 (l'API reste disponible).

### Checklist avant mise en production

- [ ] `secret_key` tirée au hasard (`install.sh` et le paquet `.deb` le font ; sinon, la clé
      générée au premier démarrage dans `run/secret_key` convient pour une machine seule). Même
      valeur sur chaque machine si plusieurs servent l'instance (ex.
      `python -c "import secrets; print(secrets.token_urlsafe(48))"`, fournie via `${env:...}`).
- [ ] `server.public_base_url` pointe vers le vrai nom de domaine public (pas `localhost`).
- [ ] `server.trusted_proxies` renseigné si un reverse proxy est utilisé.
- [ ] Backend lancé par le service systemd (§2.7), pas par `start_services.sh`.
- [ ] IHM compilée (`./install.sh` s'en charge) ; le reverse proxy relaie tout vers le
      backend (`deploy/reverse-proxy/Caddyfile.example`). **Mise à jour d'une instance existante** :
      l'ancien Caddyfile qui servait lui-même `frontend/dist` doit être remplacé par cet exemple.
      Le healthcheck de supervision passe de `/` à `/api/health`.
- [ ] Au moins un fournisseur d'identité fédéré (§5) actif, avec une paire `super_admins` (§6)
      nommée pour au moins une personne.
- [ ] `master_db_local_auth.enabled` repassé à `false` une fois la voie OIDC opérationnelle (un
      second point d'entrée permanent affaiblirait l'authentification fédérée déjà en place).
- [ ] Jails fail2ban (`deploy/fail2ban/`) installées et actives, `logpath` cohérent avec
      l'emplacement réel des logs en production.
- [ ] SMTP configuré (§8) — sans lui, aucune réinitialisation de mot de passe self-service n'est
      possible pour les comptes locaux.
- [ ] Sauvegardes testées (§9), pas seulement programmées.
- [ ] PostgreSQL : rôle applicatif avec `CREATEDB` et `CREATEROLE`, **non** super-utilisateur
      (§3, cas PostgreSQL).
- [ ] Assistant IA et notifications : listes `llm_base.allowed_hosts` et `push.allowed_hosts`
      relues (§11, §13).
- [ ] Rotation des journaux en place, durée de conservation fixée (§10) ; traitements inscrits au
      registre RGPD de chaque établissement (ci-dessous).

### Registre RGPD

Chaque établissement tient un **registre des traitements** (article 30 du RGPD), sous la
responsabilité de son chef d'établissement, avec l'aide de son délégué à la protection des données
(DPD, souvent celui du rectorat). L'hébergeur de l'instance lui fournit les éléments ci-dessous pour
les deux traitements que Skolastix ajoute à la gestion de l'emploi du temps elle-même.

**1. Journaux de sécurité des accès.**

| Rubrique | Contenu |
|---|---|
| Finalité | Sécurité des accès : détecter et bloquer les tentatives de connexion par force brute et les abus de réinitialisation de mot de passe (fail2ban), diagnostiquer les incidents. |
| Base légale | Mission d'intérêt public, obligation de sécurité du responsable de traitement (article 32). |
| Personnes concernées | Utilisateurs de l'instance, et toute personne qui tente de s'y connecter. |
| Données | Date et heure, adresse IP, base visée, **empreinte** de l'identifiant saisi (8 caractères, HMAC avec la clé secrète de l'instance : on relie les tentatives sur un même compte sans écrire l'adresse e-mail ; seul qui détient la clé peut vérifier si une adresse donnée correspond), identifiant numérique de l'utilisateur pour les échanges avec l'assistant. Jamais un mot de passe, jamais le contenu d'une conversation. |
| Destinataires | L'hébergeur de l'instance (administrateurs système). |
| Durée de conservation | Six mois (rotation hebdomadaire, 26 fichiers ; voir §10). |
| Sous-traitant | L'hébergeur, s'il n'est pas l'établissement lui-même. |

**2. Assistant IA (module `llm_base`), si activé.**

| Rubrique | Contenu |
|---|---|
| Finalité | Répondre aux questions des personnels sur l'emploi du temps, l'organisation de l'établissement et l'usage du logiciel. |
| Base légale | Mission d'intérêt public. |
| Personnes concernées | Utilisateurs de l'assistant ; élèves, responsables et personnels dont les données sont consultées pour répondre. |
| Données transmises | La question, le contexte de l'écran (titre, fiche ouverte) et les résultats des outils de lecture (emplois du temps, listes, agrégats). Par défaut, **aucune donnée personnelle** n'est lue (état civil, coordonnées, photo, responsables, projets d'accompagnement, scolarité antérieure) : l'assistant ne les demande que si la question l'exige, champ par champ. |
| Destinataire, sous-traitant | Le fournisseur du modèle choisi par la base (paramètres système), parmi ceux qu'autorise l'instance (`llm_base.allowed_hosts`, §11). Par défaut **Albert**, opéré par la DINUM, sous-traitant au sens de l'article 28, hébergé sur une infrastructure qualifiée SecNumCloud. |
| Conservation chez Skolastix | Aucune pour le contenu : la conversation reste dans le navigateur et disparaît à la déconnexion. Le serveur garde des métadonnées (date, nombre de jetons, durée) : table `llm_usage` et journal (six mois). |
| Conservation chez le fournisseur | Celle de son contrat (Albert : pas de conservation des contenus). À vérifier pour tout autre fournisseur avant de l'autoriser, avec [Choisir un fournisseur conforme](choisir_un_fournisseur_llm.md). |
| Information des personnes | Le panneau de l'assistant le dit avant la première question, et dans sa dernière ligne ; le guide du chef d'établissement (§13, « Confidentialité ») aussi. |

## 5. Fournisseurs d'identité

Déclarés dans `instance.yaml::identity_providers` — un provider `local` actif par défaut, et des
fournisseurs OIDC fédérés (ex. EduConnect) à configurer avec de vrais paramètres pour la
production.

### Ajouter un fournisseur OIDC fédéré

1. Auprès du fournisseur (ex. EduConnect), enregistrer une application cliente pour cette instance
   et récupérer : `client_id`, `client_secret`, et l'URL de découverte OIDC
   (`server_metadata_url`, un document `.well-known/openid-configuration`).
2. Ajouter une entrée dans `identity_providers` :
   ```yaml
   identity_providers:
     - key: educonnect          # identifiant technique interne, utilisé dans les URLs de login
       label: EduConnect        # libellé affiché sur l'écran de connexion
       logo: https://...        # optionnel
       active: true
       protocol: oidc
       params:
         server_metadata_url: https://<fournisseur>/.well-known/openid-configuration
         client_id: ${env:EDUCONNECT_CLIENT_ID}
         client_secret: ${env:EDUCONNECT_CLIENT_SECRET}
         scopes: [openid, profile, email]
         claim_mapping:
           sub: external_subject     # claim OIDC -> champ interne (voir core/oidc.py)
           given_name: first_name
           family_name: last_name
           email: email
   ```
3. Redémarrer le backend. Authlib ne récupère le document de découverte qu'au moment réel d'une
   tentative de connexion — activer un fournisseur ne déclenche aucun appel réseau immédiat.
4. `claim_mapping` : associe les noms de claims renvoyés par CE fournisseur précis à nos champs
   internes (`external_subject` est le seul obligatoire — c'est l'identifiant utilisé pour
   apparier ou créer le compte). Deux fournisseurs OIDC différents peuvent nommer différemment le
   même concept (ex. `sub` vs `id`) : `claim_mapping` absorbe cette différence sans code
   supplémentaire. La revendication standard `email_verified` est lue d'office ; un fournisseur
   qui la nomme autrement l'associe au champ `email_verified`.
5. **Adresse e-mail vérifiée, et `trust_email`.** L'administrateur désigné à la création d'une
   base (§7) attend « en attente », repéré par son adresse e-mail. Il n'est rattaché à une
   connexion OIDC que si le fournisseur **garantit** cette adresse : sa revendication
   `email_verified` vaut vrai. Sans cela, chez un fournisseur où chacun déclare l'adresse de son
   choix, n'importe qui pourrait déclarer celle de l'administrateur désigné et prendre sa place.
   Certains annuaires font autorité sans envoyer cette revendication (un annuaire académique, qui
   n'émet que des adresses qu'il gère lui-même) : pour eux seulement, ajouter `trust_email: true`
   à l'entrée du fournisseur (au même niveau que `active`) :
   ```yaml
     - key: annuaire-academique
       label: Annuaire académique
       protocol: oidc
       trust_email: true        # désactivé par défaut ; JAMAIS pour un fournisseur ouvert à tous
       params: { ... }
   ```
   Les adresses sont comparées sans tenir compte de la casse ni des espaces. Symptôme d'une
   adresse non garantie : l'administrateur désigné se connecte, mais la base le refuse (« compte
   inconnu de cette base ») ; vérifier alors que le fournisseur envoie `email_verified`, ou que
   `trust_email` est justifié pour lui.
6. Un seul fournisseur actif et non-local redirige automatiquement l'utilisateur dessus (aucun
   écran de choix affiché) ; avec plusieurs fournisseurs actifs, `/login` affiche un bouton par
   fournisseur.

## 6. Accès à la console super-admin

Deux voies, non exclusives :

- **Mot de passe maître** (`instance.yaml::master_db_local_auth`) : voie de secours/dev, un
  secret partagé, désactivée par défaut.
- **Paires `super_admins` nommées** (`provider_key` + `subject` OIDC) : voie normale en
  production, nécessite un fournisseur fédéré actif.

<!-- SCREENSHOT: master-login -->
![Connexion maître (super-admin)](screenshots/superadmin/master-login.png)

### Générer le hash du mot de passe maître

`master_db_local_auth.password_hash` attend un hash **Argon2id**, jamais le mot de passe en
clair :

```bash
source backend/.venv/bin/activate
python -c "from argon2 import PasswordHasher; print(PasswordHasher().hash('mon-mot-de-passe'))"
```

Coller le résultat dans `instance.yaml` (ou, mieux, dans une variable d'environnement référencée
via `${env:SKOLASTIX_MASTER_PASSWORD_HASH}`), puis passer `enabled: true`.

### Nommer un super-admin via un fournisseur OIDC

Une paire `super_admins` identifie une personne par son `subject` (`sub`) OIDC — **jamais** par
son adresse email, qui peut changer. `provider_key: local` est explicitement refusé (un admin de
base pourrait sinon se créer un compte local avec le même identifiant et usurper un statut
super-admin instance-wide).

1. La personne se connecte **une première fois normalement**, via ce fournisseur, sur n'importe
   quelle base où elle a (ou obtient) un compte — son identité OIDC est alors enregistrée.
2. Un admin de cette base consulte **Paramètres > Comptes & droits > Traces de connexions**
   (voir [chef_etablissement_doc.md §10.1](chef_etablissement_doc.md#101-comptes--droits)) et relève
   la valeur `external_subject` de la ligne correspondant à cette personne et à ce fournisseur.
3. Ajouter la paire dans `instance.yaml` :
   ```yaml
   super_admins:
     - provider_key: educonnect
       subject: "<external_subject relevé à l'étape 2>"
   ```
4. Redémarrer le backend. La personne obtient le statut super-admin à sa prochaine connexion via
   ce même fournisseur — sans action de sa part.

## 7. Console d'administration

Accessible sur `/admin` une fois authentifié. Liste les bases administrables et propose, selon le
niveau d'accès : choisir les modules actifs, sauvegarder, dupliquer, restaurer, supprimer, et
(super-admin uniquement) créer une base.

<!-- SCREENSHOT: admin-console -->
![Console d'administration — liste des bases](screenshots/superadmin/admin-console.png)

Deux niveaux d'accès à cette console (bandeau en haut de page) :
- **Super-administrateur** : voit et administre **toutes** les bases de l'instance.
- **Admin d'une base** (membre du groupe "Admin" dans cette base précise) : ne voit que cette
  base, et seulement les actions Modules/Sauvegarder/Restaurer/Supprimer (jamais Créer, Dupliquer
  ni Renommer).

La colonne **Nom** montre le nom affiché de chaque base (voir ci-dessous).

### Créer une base

<!-- SCREENSHOT: admin-console-create -->
![Créer une base](screenshots/superadmin/admin-console-create.png)

Réservé au super-administrateur. Renseigner :
- **Nom technique de la base** (`slug`) : identifiant technique de la base (ex.
  `college-jean-jaures`), utilisé ensuite dans les URLs et pour retrouver le fichier `*.db` (SQLite)
  ou la base PostgreSQL. Il ne se change plus ensuite.
- **Nom affiché** (facultatif) : ce que les utilisateurs voient dans le sélecteur de base, après
  l'établissement et l'année scolaire (ex. « Emploi du temps », « Essai demi-groupes »). Sans nom,
  le sélecteur affiche le nom technique. Il se change ensuite par **Renommer**.
- **Email de l'admin désigné** : un compte est créé pour cette adresse, membre du groupe "Admin"
  de la nouvelle base. Par défaut il reste "en attente" (`provider_key: pending`) et se rattache
  automatiquement à la première connexion par un fournisseur OIDC fédéré qui **garantit** cette
  adresse (revendication `email_verified`, ou `trust_email: true`, voir §5) ; casse et espaces ne
  comptent pas. Un compte local ne le rattache jamais : pour une instance sans OIDC, cocher la case
  suivante.
- **Envoyer un lien de réinitialisation** (case à cocher) : uniquement pertinent si le provider
  `local` est actif sur l'instance. Si coché, crée directement un compte local (sans mot de passe)
  pour cet email et lui envoie un lien de réinitialisation par SMTP (§8) — nécessaire si `local`
  est le SEUL fournisseur disponible (sans lien, personne ne pourrait jamais se connecter à ce
  compte local créé sans mot de passe).

Créer une base reconstruit tout le schéma depuis zéro (`init_db.py::init_prod_data`) — sensiblement
plus lent (quelques secondes) que les autres actions.

### Modules

Les modules chargés par l'instance (liste `modules` d'`instance.yaml`) sont actifs dans toutes les
bases. **Modules** ouvre, pour une base, la liste de ces modules, chacun avec un interrupteur :

- **désactiver** un module le fait disparaître de **cette base seulement** — ses menus, ses écrans,
  les champs qu'il ajoute aux écrans des autres, ses droits, ses rapports et ses routes d'API (qui
  répondent alors par un refus). Ses tables et ses données restent ;
- **réactiver** un module le fait revenir tel qu'il était, données comprises.

Le changement vaut dès la requête suivante, sans redémarrage ; les utilisateurs connectés le voient
en rechargeant la page. Un module dont dépend un module actif ne peut pas être désactivé (désactiver
d'abord ceux qui en dépendent), et un module ne se réactive pas avant ceux dont il dépend : la
console affiche alors le message du serveur et remet l'interrupteur à sa place.

⚠️ Limite : une règle de contrôle qu'un module ajoute à un objet partagé (par exemple une
vérification à l'enregistrement d'un cours) reste appliquée dans toutes les bases de l'instance.
Pour retirer **complètement** un module, et le cas échéant ses données, voir « Retirer un module de
l'instance » ci-dessous.

### Retirer un module de l'instance, et purger ses données

Pour retirer un module de **toute l'instance**, l'enlever de la liste `modules` d'`instance.yaml`
puis redémarrer le service : ses écrans disparaissent de toutes les bases, mais **rien n'est
supprimé** — remis dans la liste, il revient avec toutes ses données.

Pour effacer aussi ses données d'une base (tables, colonnes ajoutées, droits, groupes, paramètres),
une commande explicite, base par base, en ligne de commande sur le serveur :

```bash
python -m backend.app.core.modules purge <module> --db <base>          # affiche ce qui serait supprimé
python -m backend.app.core.modules purge <module> --db <base> --yes    # supprime
```

La base est sauvegardée avant (le chemin de la sauvegarde est affiché), et restaurée si la purge
échoue. La commande refuse tant que le module est dans la liste d'`instance.yaml`, tant que la base
n'a pas été synchronisée depuis son retrait (`python -m backend.app.core.modules sync --db <base>`,
ou un redémarrage), et tant qu'un autre module présent dans la base en dépend (le purger d'abord).
Après une purge, remettre le module dans la liste le réinstalle comme neuf.

### Dupliquer une base

Réservé au super-administrateur. Copie intégrale d'une base existante (schéma + données) vers un
nouveau `slug` — utile pour préparer un environnement de test à partir de données réelles, ou
comme filet de sécurité avant une opération risquée sur une base de production. Le **nom affiché**
de la nouvelle base se saisit au même moment ; laissé vide, elle garde celui de la base copiée.

### Renommer une base

Réservé au super-administrateur (le droit de créer une base). Change le **nom affiché** d'une base
dans le sélecteur de base des utilisateurs, jamais son nom technique ; un nom vide le retire. Il
apparaît aussi, en lecture seule, dans « Paramètres système » de la base (`DATABASE_LABEL`).

### Sauvegarder / Restaurer

- **Sauvegarder** : télécharge un fichier contenant l'état complet de la base au moment présent.
  À stocker hors du serveur (voir §9).
- **Restaurer** : ré-importe un fichier de sauvegarde sur une base existante — **remplace
  entièrement** son contenu actuel. Demande de confirmer explicitement le nom de la base cible
  (garde-fou contre un clic sur la mauvaise ligne). Le fichier est d'abord restauré **à côté** de la
  base, contrôlé, puis seulement il prend sa place : en cas d'échec, la base reste telle quelle.
  Sous PostgreSQL, la restauration s'exécute sous le rôle dédié de la base (`skolastix_db_<base>`,
  créé à la première restauration pour une base existante) : un fichier forgé ne peut agir que sur
  cette base. Sont refusés, avec la liste des objets en cause : un fichier qui contient du code
  (déclencheur, vue, fonction, extension…), un fichier de la même version que l'instance qui
  contient des tables ou colonnes inconnues, une sauvegarde plus récente que les modules de
  l'instance, un fichier SQLite endommagé. Une sauvegarde plus ancienne passe, et la base est mise à
  niveau dans la foulée. Sous PostgreSQL, il faut que plus aucun autre processus ne soit connecté à la
  base (comme avant) ; le message de PostgreSQL le dit sinon.

### Supprimer

Suppression **définitive** et irréversible d'une base et de toutes ses données. Demande de saisir
à nouveau le nom exact de la base pour confirmer (le bouton seul ne suffit pas) — aucun moyen de
récupération après coup en dehors d'une sauvegarde préalable (§9).

## 8. Emails sortants (SMTP)

Configuré dans `instance.yaml::smtp`. Utilisé pour les emails de réinitialisation de mot de passe
(demande self-service `/password-reset/request`, et création de base avec admin désigné + case
"envoyer un lien de réinitialisation", §7).

Paramètres attendus :

```yaml
smtp:
  host: smtp.example.com
  port: 587          # 587 = STARTTLS (use_tls: true) ; 465 = SSL implicite (use_tls: false)
  user: noreply@skolastix.example.com
  password: ${env:SMTP_PASSWORD}
  from_address: noreply@skolastix.example.com
  use_tls: true
```

Comportement en cas de configuration absente ou incomplète (`host`/`user`/`password`/
`from_address` manquant) : l'envoi échoue avec une **erreur explicite** au moment où il est
tenté — jamais de repli silencieux qui laisserait croire à tort qu'un email a été envoyé. Un test
simple : déclencher `/password-reset/request` pour un compte local connu et vérifier dans
`backend.log` que l'envoi réussit (ou lire le message d'erreur précis sinon).

## 9. Sauvegardes — bonnes pratiques

- **Fréquence** : au minimum quotidienne pour une base en production active (les emplois du temps
  et affectations évoluent en continu pendant les périodes de construction/ajustement).
- **Où stocker** : jamais sur le même disque/serveur que l'instance elle-même — la sauvegarde
  téléchargée depuis la console (§7) doit être rapatriée vers un stockage distinct (autre machine,
  stockage objet, etc.). Une automatisation simple : un job planifié qui appelle
  `GET /api/instance/admin/databases/{slug}/backup` (authentifié) et dépose le résultat sur ce
  stockage distant.
- **Procédure de restauration testée** : une sauvegarde jamais restaurée pour de vrai n'est qu'une
  hypothèse. Périodiquement, restaurer une sauvegarde récente sur une base **jetable** (créée pour
  l'occasion, jamais sur une base de production) pour vérifier que le fichier est exploitable et
  que la procédure (§7, Restaurer) est bien comprise par l'équipe qui l'exécutera un jour en
  urgence.
- **Avant toute opération risquée** (montée de version, restauration, suppression) sur une base de
  production : prendre une sauvegarde immédiate, même hors du cycle planifié.

## 10. Dépannage / logs

`logs/backend.log` et `logs/frontend.log` en développement (voir `start_services.sh
logs`) ; en production, rediriger les logs du process backend vers un emplacement stable (voir
§4, prérequis des jails fail2ban). Les crashs de la JVM du solveur (rares, réels si Timefold est
mal configuré) écrivent un fichier `hs_err_pid*.log` dans `logs/log_jvm/`.

### Durée de conservation des journaux

Les journaux contiennent des adresses IP et des empreintes d'identifiants (§4, « Registre RGPD ») :
des données personnelles, à ne pas garder indéfiniment. **Durée retenue : six mois**, dans la
fourchette que recommande la CNIL pour les journaux de sécurité (six mois à un an) : assez pour
reconstituer un incident découvert tard, pas davantage.

- **Paquet `.deb`** : `/etc/logrotate.d/skolastix` le fait (rotation chaque semaine, 26 fichiers
  gardés, compressés). Une instance installée avant le 30 décembre 2026 garde l'ancien réglage
  (8 semaines, fichier de configuration modifiable que la mise à jour ne remplace pas) : le
  remplacer par `rotate 26`, ou garder 8 semaines si l'établissement le préfère.
- **Installation par `install.sh`** : poser la même règle (voir le commentaire en tête de
  `deploy/systemd/skolastix.service.example`).
- **Copies** : une sauvegarde de `/var/log/skolastix/` suit la même durée ; ne pas archiver les
  journaux au-delà.
- **fail2ban** garde aussi les adresses bannies dans sa propre base (`dbpurgeage`, un jour par
  défaut) : rien à changer.

### Erreurs courantes côté instance

| Symptôme | Code | Cause / résolution |
|---|---|---|
| Redirection vers `/login` en boucle | 401 `NOT_AUTHENTICATED` | Session instance absente ou expirée (voir `auth.session_idle_timeout_minutes`) — reconnexion normale, rien à corriger côté serveur. |
| Redirection vers `/select-database` | 404 `DATABASE_UNKNOWN` | Le slug de base (cookie `skolastix_db`) ne correspond à aucune base connue — base supprimée, ou fichier `*.db` absent (voir §2.6, `init_demo`/`init_db`). |
| Erreur 428 sur tout appel API | `DATABASE_REQUIRED` | Aucune base sélectionnée côté client (cookie absent) — l'utilisateur doit repasser par `/select-database`. |
| Connecté mais aucune action possible | 403 `MASTER_IDENTITY_FORBIDDEN` | Identité issue du mot de passe maître utilisée en dehors de la console `/admin` — cette identité ne correspond à aucun vrai compte dans aucune base, c'est attendu : se reconnecter avec un vrai compte pour travailler dans une base. |
| Compte bloqué à la connexion | 403 `USER_INACTIVE` | Compte désactivé (`User.active = false`) — à réactiver depuis Comptes & droits (dans la base concernée) si c'est une erreur. |
| Redirigé vers `/password-change` de force | 403 `PASSWORD_CHANGE_REQUIRED` | `must_change_password` posé sur ce compte — comportement voulu (ex. après création par un admin), pas une anomalie. |
| Écriture rejetée juste après une résolution automatique | 409 (jeton d'écriture périmé) | Une autre opération (résolution, import...) a changé l'état de la base entretemps — recharger la page (l'IHM le fait généralement seule) et réessayer l'action. |
| Le solveur ne démarre jamais / erreur JPype au premier appel | — | Seulement avec `timetable_solver.engine: timefold` : JDK absent, version < 17, ou `JAVA_HOME` mal positionné — voir §2.1 et `./install.sh --with-timefold`. |
| Le backend refuse de démarrer : « Moteur de calcul 'timefold' (timetable_solver.engine) indisponible : … timefold.solver introuvable(s) » | — | `timetable_solver.engine: timefold` alors que Timefold n'est pas installé (le paquet `.deb` ne l'embarque pas) : repasser à `solverforge`, ou lancer `./install.sh --with-timefold`. Contrôlé au démarrage depuis le 30 décembre 2026 (avant : au premier calcul). |
| Le backend refuse de démarrer : « engine … Input should be 'solverforge' or 'timefold' » | — | Faute de frappe dans `timetable_solver.engine` (instance.yaml) : seules ces deux valeurs existent. |
| Le backend refuse de démarrer : « server_executor « in_web » n'accepte qu'un seul worker web » | — | Lancé avec `--workers` > 1 (ou deux backends sur la même instance) alors que l'exécuteur des calculs vit dans le site : `--workers 1`, ou `timetable_solver.server_executor: separate` avec son service de calcul (§2.8). |
| « Exécuteur des calculs injoignable » dans le journal ; calculs serveur bloqués « en file d'attente » | — | `server_executor: separate` sans service de calcul démarré : `systemctl status skolastix-solver` (§2.8). Les demandes restent en file et partent dès qu'il démarre. |
| « Le service de calcul ne répond pas : le calcul en cours n'a pas pu être arrêté » | 503 | « Arrêter » pendant que le service de calcul est arrêté ou planté : le relancer (`systemctl restart skolastix-solver`) ; à son démarrage, un calcul resté « en cours » est marqué interrompu et la base redevient modifiable. |
| PDF d'emploi du temps vide ou en erreur | — | Bibliothèques Pango/cairo/harfbuzz absentes du système (WeasyPrint) — voir §2.1. |
| « Trop d'impressions en cours : réessayez dans un instant » | 503 | File d'impression pleine (`printing.max_queue`) : passager. Si c'est fréquent, augmenter `printing.workers` (mémoire : 100 à 200 Mo par processus) ou `max_queue`. |
| « Le document a pris trop de temps à générer » | 504 | Conversion plus longue que `printing.timeout_seconds` : imprimer moins de ressources à la fois, ou augmenter ce délai. |
| « La génération du document a échoué » | 500 | Le processus d'impression a échoué deux fois de suite sur ce document : voir `backend.log` (souvent Pango absent, §2.1). |
| « Le fournisseur refuse la clé d'accès… » / « Le quota du fournisseur est atteint » | 502 / 429 | Assistant : clé de la base invalide, ou quota du compte Albert épuisé — voir §11. La fin du message (« Réponse du fournisseur : … ») reprend la raison donnée par le fournisseur. |
| « Le fournisseur ne connaît pas ce modèle ou cette adresse… » | 502 | Assistant : nom du modèle ou adresse erronés ; la « Réponse du fournisseur » indique souvent le bon nom (ex. une variante gratuite retirée). |
| « Vous avez atteint le quota quotidien de l'assistant pour votre compte » | 429 | Quota de la base (`LLM_DAILY_TOKEN_QUOTA`) atteint par ce compte : rétabli le lendemain, ou relever le paramètre — voir §11. |

## 11. Assistant (module `llm_base`)

Le module **Assistant** (`llm_base`) ajoute un chat qui répond aux questions sur les données et sur le
logiciel (voir le guide du chef d'établissement, §13). Il est chargé comme les autres modules
(`modules:` d'`instance.yaml`) et se règle **base par base**, par l'administrateur de chaque base,
dans ses paramètres système : adresse du fournisseur, clé, modèle, quota. L'instance, elle, dit
**quels fournisseurs** les bases peuvent choisir :

```yaml
llm_base:
  allowed_hosts:                    # défaut : Albert seul
    - albert.api.etalab.gouv.fr
    # - openrouter.ai               # nom exact, ou *.domaine pour ses sous-domaines
  allow_private_addresses: false    # vrai seulement pour un fournisseur du réseau interne
```

C'est le serveur de l'instance qui appelle le fournisseur : sans cette liste, l'administrateur d'un
établissement pouvait lui faire interroger le réseau interne de l'hébergement. Une base dont
l'adresse n'est pas (ou plus) dans la liste reçoit « Ce fournisseur n'est pas autorisé sur cette
instance » ; **après une mise à jour**, ajouter ici le fournisseur de chaque base qui n'utilisait pas
Albert. Le serveur refuse en outre de se connecter à une adresse non publique (boucle locale, réseau
privé, métadonnées d'hébergeur), vérifiée au moment de la connexion ; `allow_private_addresses: true`
lève ce refus pour un modèle hébergé sur le réseau interne. Le message affiché après une erreur du
fournisseur ne reprend plus sa réponse : elle est dans `backend.log`.

- **Fournisseur.** La première version prend en charge **Albert** (DINUM), compatible OpenAI, hébergé
  sur des infrastructures qualifiées SecNumCloud, sans conservation des contenus. Chaque
  établissement obtient sa propre clé (ProConnect) : une clé par base, ce qui répartit les quotas.
- **Réseau.** Le serveur Skolastix appelle le fournisseur (sortie HTTPS vers
  `albert.api.etalab.gouv.fr`) ; le navigateur, jamais. Ouvrir ce flux sortant si un pare-feu le
  bloque.
- **Charge.** Le relais est asynchrone : une conversation en attente n'occupe aucun thread du
  serveur. Chaque compte est limité à 30 questions par minute.
- **Usage borné.** Le serveur impose lui-même les consignes du modèle, dont le périmètre (emplois du
  temps et organisation de l'établissement) : un appel direct à l'API ne peut pas les remplacer. Le
  paramètre `LLM_DAILY_TOKEN_QUOTA` plafonne la consommation de chaque compte par jour (2 millions de
  jetons par défaut, soit de l'ordre de vingt à quarante questions ; 0 = sans plafond). La
  consommation est tenue en base (table `llm_usage`).
- **Journal.** `backend.log` porte une ligne « Assistant : base=… utilisateur=… jetons=… durée=…
  statut=… » par échange : des métadonnées seulement (l'utilisateur par son numéro), jamais le
  contenu.
- **Données transmises au fournisseur.** La question et les résultats des outils de lecture partent
  chez le fournisseur, qui rédige la réponse. Les outils n'y mettent **par défaut aucune donnée
  personnelle** (état civil, coordonnées, photo, responsables, accompagnement, scolarité
  antérieure) : le modèle ne les obtient qu'en les demandant champ par champ, quand la question
  l'exige. Les utilisateurs en sont informés dans le panneau. Ce traitement est à inscrire au
  registre de chaque établissement qui l'active (§4, « Registre RGPD »).
- **Retirer l'assistant.** Retirer `llm_base` de `modules:` (ou le désactiver pour une base depuis la
  console) : le bouton disparaît ; ses paramètres, le groupe « Assistant » et la table `llm_usage`
  restent en base, sans effet.

## 12. Instance de démonstration publique

Une instance de démonstration fait essayer Skolastix à n'importe qui, sans inscription : tous les
visiteurs se connectent avec **un même compte public**, qui n'est pas administrateur. C'est une
instance serveur ordinaire (§2.7), avec un réglage de plus et une préparation particulière de sa
base. Règles fonctionnelles : `specs/spec.md`, « Instance de démonstration publique ».

### 12.1 Ce que change `demo_instance: true`

Dans `instance.yaml` :

```yaml
demo_instance: true
timetable_solver:
  execution_mode: client   # obligatoire : le serveur refuse de démarrer sinon
```

- un **bandeau** sur toutes les pages : « Instance de démonstration publique. N'intégrer aucune
  donnée personnelle réelle ! Cette base est réinitialisée régulièrement. » ;
- **aucun changement ni réinitialisation de mot de passe**, pour aucun compte : le premier visiteur
  ne peut pas fermer la démo aux suivants ;
- **aucun email envoyé**, même si la section `smtp:` est remplie (elle peut rester absente) ;
- **calcul automatique dans le navigateur** du visiteur, jamais sur le serveur ;
- **pages non indexées** par les moteurs de recherche (`X-Robots-Tag: noindex`).

Le reste de la configuration est celui d'une instance de production (§3 et §4) : `secret_key`
secrète, HTTPS, fail2ban. Valeurs conseillées pour limiter ce qu'un visiteur peut demander au
serveur :

```yaml
server:
  max_upload_mb: 5
printing:
  max_queue: 5
  timeout_seconds: 60
master_db_local_auth:
  enabled: false           # ou une ip_allowlist stricte
```

### 12.2 Préparer la sauvegarde modèle

La base de démo repart chaque nuit d'une **sauvegarde modèle**. On la construit une fois, puis à
chaque mise à jour du logiciel (une sauvegarde plus ancienne serait mise à niveau à chaque
réinitialisation, ce qui marche mais ralentit le redémarrage).

1. **Créer la base avec le jeu de démonstration** (base `timetable`, dans `database.directory`) :

   ```bash
   SKOLASTIX_CONFIG=/chemin/vers/instance.yaml backend/.venv/bin/python -m backend.app.demo.init_demo
   ```

   Le jeu crée le compte `demo@skolastix.app` (mot de passe `Demo1234!`), administrateur.
2. **Changer les droits du compte public.** Il passe du groupe **Admin** au groupe
   **Gestionnaire** (tous les droits sur les données, aucun sur les comptes et les droits,
   paramètres système en lecture seule). La base doit garder un administrateur : créez le vôtre en
   même temps, avec un mot de passe fort jamais publié. L'interface ne permet pas de fixer le mot de
   passe d'un compte (il passe par un lien envoyé par email, désactivé sur une démo) : d'où cette
   commande ponctuelle, en mode système, sur le serveur :

   ```bash
   SKOLASTIX_CONFIG=/chemin/vers/instance.yaml PYTHONPATH=. backend/.venv/bin/python - <<'PY'
   from backend.app.core.database import SessionLocal
   from backend.app.core.models import ResGroup, User, UserIdentityProvider
   db = SessionLocal()
   admin = User.create(db, {"first_name": "Prénom", "last_name": "Nom", "email": "vous@exemple.fr"})
   UserIdentityProvider.register_local_password(db, admin.id, "vous@exemple.fr", "un mot de passe fort")
   demo = db.query(User).filter(User.email == "demo@skolastix.app").one()
   db.query(ResGroup).filter(ResGroup.name == "Admin").one().update(db, {"user_ids": [admin.id]})
   db.query(ResGroup).filter(ResGroup.name == "Gestionnaire").one().update(db, {"user_ids": [demo.id]})
   db.commit()
   PY
   ```

3. **Assistant** (facultatif) : connecté avec votre compte administrateur, dans *Paramètres ›
   Réglages*, rubrique **Assistant IA**, saisir l'adresse du fournisseur (d'abord, car la changer
   efface la clé), puis la clé et le modèle. Pour OpenRouter : adresse
   `https://openrouter.ai/api/v1`, un modèle bon marché qui sait appeler des outils. Ajustez au besoin
   « Jetons par compte et par jour » (`LLM_DAILY_TOKEN_QUOTA`) : il vaut pour le compte public, donc pour **tous** les visiteurs
   ensemble. Dans le tableau de bord d'OpenRouter, fixez un **plafond de crédit** sur la clé (le vrai
   garde-fou contre une facture), et n'autorisez que des fournisseurs qui n'entraînent pas leurs
   modèles sur les requêtes.
4. **Copier la base** : c'est la sauvegarde modèle.

   ```bash
   sudo systemctl stop skolastix
   sudo cp /chemin/vers/donnees/timetable.db /chemin/vers/demo/modele.db
   sudo systemctl start skolastix
   ```

Les identifiants du compte public (`demo@skolastix.app` / `Demo1234!`) se publient là où vous annoncez
la démo, par exemple sur le site du projet.

### 12.3 Réinitialiser chaque nuit

Aucun code : sous SQLite, la base est un simple fichier, qu'un script remplace par la sauvegarde
modèle. La démo est coupée quelques secondes ; le redémarrage vide aussi tout ce que le serveur
garde en mémoire pour la base. Les visiteurs connectés le restent : le compte public a le même
identifiant dans chaque copie.

`/usr/local/sbin/skolastix-demo-reset` (exécutable, `chmod 755`) :

```bash
#!/bin/sh
# Réinitialisation de la base de démo — chemins à adapter (database.directory d'instance.yaml).
set -e
systemctl stop skolastix
rm -f /chemin/vers/donnees/timetable.db-wal /chemin/vers/donnees/timetable.db-shm
cp /chemin/vers/demo/modele.db /chemin/vers/donnees/timetable.db
chown skolastix: /chemin/vers/donnees/timetable.db
systemctl start skolastix
```

`/etc/systemd/system/skolastix-demo-reset.service` :

```ini
[Unit]
Description=Réinitialisation de la base de démonstration Skolastix

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/skolastix-demo-reset
```

`/etc/systemd/system/skolastix-demo-reset.timer` :

```ini
[Unit]
Description=Réinitialisation nocturne de la démonstration Skolastix

[Timer]
OnCalendar=*-*-* 04:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now skolastix-demo-reset.timer
sudo systemctl start skolastix-demo-reset.service   # essai immédiat
```

### 12.4 Limites à connaître

Avec un compte partagé, les visiteurs simultanés travaillent sur les mêmes données, voient ce que
les précédents ont saisi jusqu'à la réinitialisation, partagent la langue choisie, et un seul peut
épuiser le quota quotidien de l'assistant. Les écrans qui écrivent des paramètres système (réglages
de la grille horaire, par exemple) refusent l'enregistrement au compte public. Si les contenus
indésirables deviennent un problème, réinitialisez plus souvent (`OnCalendar=hourly`).

## 13. Notifications (tablette, téléphone, navigateur)

Skolastix peut envoyer des notifications aux appareils des utilisateurs (aujourd'hui : fin, arrêt ou
échec d'un calcul serveur qu'ils ont lancé). Elles passent par le service de notification du
navigateur (Google, Mozilla, Apple), chiffrées de bout en bout : ce service ne voit que l'adresse de
l'appareil et la taille du message. Côté utilisateur, voir le guide
[Skolastix sur tablette et téléphone](tablette_et_telephone.md).

Elles sont **coupées par défaut**. Pour les activer, générez **une fois** la clé de l'instance (clé
VAPID) :

```bash
backend/.venv/bin/python -m backend.app.core.notifications.keys
```

puis renseignez-la dans `instance.yaml`, de préférence par une variable d'environnement :

```yaml
push:
  vapid_private_key: ${env:SKOLASTIX_VAPID_PRIVATE_KEY}
  subject: mailto:support@skolastix.example.com   # contact transmis aux services ; défaut : server.public_base_url
```

et redémarrez le service. L'entrée « Notifications » apparaît alors dans le menu du compte de chaque
utilisateur.

- **Une seule clé pour toute l'instance**, à garder secrète et à sauvegarder avec la configuration :
  la changer invalide tous les abonnements, et chacun doit réactiver ses appareils.
- **HTTPS obligatoire** (§4) : un navigateur ne propose ni l'installation ni les notifications sur une
  adresse non sécurisée (sauf `localhost`).
- **Le serveur doit joindre internet** en HTTPS sortant (services de notification de Google,
  Mozilla, Apple, Microsoft).
- **Services acceptés** : le serveur n'envoie qu'aux services de notification des navigateurs,
  listés dans `push.allowed_hosts` (défaut : `fcm.googleapis.com`, `updates.push.services.mozilla.com`,
  `web.push.apple.com`, `*.notify.windows.com`). Un abonnement vers un autre hôte est refusé, et la
  connexion ne part jamais vers une adresse non publique. À compléter seulement si un navigateur
  utilise un autre service.
- Toujours coupées sur une **instance de démonstration** (§12), et non proposées par la version
  Windows autonome.
- Les abonnements sont rangés dans chaque base (table `push_subscriptions`), supprimés avec le compte
  et purgés d'eux-mêmes quand un service les déclare expirés.

