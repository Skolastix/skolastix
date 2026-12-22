# Distribution Windows autonome (sans droits administrateur)

Mise en œuvre de `plan_migration_multi_solver.md` §3.3 : un serveur Skolastix **local**, installé
et mis à jour **sans élévation UAC**, pour un poste d'établissement sans infrastructure serveur.

**Périmètre volontairement restreint** : SQLite + SolverForge (moteur Rust) uniquement. **Aucune
JVM** n'est embarquée (pas de Timefold), aucun service Windows, pas de PostgreSQL. Le lanceur refuse
de démarrer avec un autre réglage. Un poste qui a besoin de PostgreSQL ou de Timefold reste sur
l'installation serveur classique (`install.sh`).

## Ce que voit l'utilisateur

1. `Skolastix-<version>-setup.exe` : installation pour l'utilisateur courant, sans invite UAC,
   dans `%LOCALAPPDATA%\Programs\Skolastix`. Trois cases :
   - Skolastix (obligatoire) ;
   - **« Démarrer Skolastix à l'ouverture de session » : décochée par défaut** ;
   - raccourci sur le Bureau : décochée par défaut.
   Variante sans installateur : extraire `Skolastix-<version>-win-x64.zip` n'importe où (sur un
   disque NTFS), puis double-cliquer sur `Skolastix.cmd`.
2. Premier lancement : un assistant propose une **base vide**, avec la création du compte
   administrateur (email et mot de passe soumis à la politique de robustesse habituelle), ou une
   **base de démonstration**.
3. Le navigateur s'ouvre sur `http://127.0.0.1:47390`. Une icône dans la zone de notification
   donne accès aux actions suivantes :
   - ouvrir l'application ;
   - voir l'état du serveur, et si une résolution est en cours ;
   - ouvrir les dossiers des données et des journaux ;
   - **cocher/décocher « Démarrer avec Windows »** ;
   - activer ou désactiver la recherche de mises à jour au démarrage, ou chercher une mise à jour
     maintenant ;
   - revenir à la version précédente ;
   - redémarrer le serveur ;
   - quitter (arrêt propre, port libéré).

## Organisation sur le poste

| Emplacement | Contenu | Touché par une mise à jour ? |
|---|---|---|
| `%LOCALAPPDATA%\Programs\Skolastix\app-X.Y.Z\` | une version complète (CPython, dépendances, moteur Rust, IHM, Pango) | jamais modifié : une nouvelle version = un nouveau dossier |
| `…\Programs\Skolastix\current.txt`, `previous.txt` | version active, version de retour arrière | oui (bascule) |
| `…\Programs\Skolastix\current\` | jonction NTFS vers la version active, cible des raccourcis et de l'entrée Run | oui (bascule) |
| `%LOCALAPPDATA%\Skolastix\` | `instance.yaml`, `desktop.json`, `data\*.db`, `logs\`, `run\` (verrou de l'exécuteur des calculs) | **jamais** |

`instance.yaml` est généré au premier lancement, avec une `secret_key` aléatoire propre au poste,
puis n'est plus jamais réécrit. Il n'est pas nécessaire de le modifier.

Le port se règle dans `desktop.json` (`"port"`). Le démarrage automatique **n'est pas** stocké
là : sa seule source de vérité est la valeur `Skolastix` sous
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

## Architecture du lanceur (`skolastix_desktop/`)

Un seul process `pythonw.exe` (aucune fenêtre console) :
- le thread principal fait tourner l'icône `pystray`, ce que Win32 exige ;
- uvicorn tourne dans un thread, sur **127.0.0.1 uniquement**, donc sans invite du pare-feu ;
- le même process sert l'API **et** l'IHM compilée (`server.frontend_dist`,
  `backend/app/core/spa.py`).

| Module | Rôle |
|---|---|
| `__main__.py` | séquence de démarrage (voir sa docstring) |
| `paths.py` | séparation code/données |
| `instance_config.py` | instance.yaml + environnement du serveur, refus hors périmètre |
| `single_instance.py` | verrou système (libéré même après un plantage) + `instance.json` ; un second lancement ouvre simplement le navigateur |
| `server.py` | uvicorn embarqué, résolutions en cours (`SolverState.active_jobs`) |
| `first_run.py` | création de la base par défaut |
| `versions.py` | dossiers versionnés, pointeur, jonction, nettoyage (garde la version active + la précédente) |
| `updater.py` | manifeste, téléchargement, SHA-256, Authenticode, extraction sûre |
| `app.py` | décisions des entrées de menu, séquence de mise à jour |
| `autostart.py` | entrée HKCU Run (désactivée par défaut) |
| `tray.py` | icône de notification |

### Mise à jour

- **Quand** : au démarrage du serveur uniquement, jamais en tâche de fond pendant la saisie, plus
  à la demande depuis l'icône. La recherche au démarrage se désactive depuis l'icône.
- **Toujours sur demande** : la question posée est « Installer maintenant / Plus tard / Ignorer
  cette version ».
- **Résolutions en cours** :
  - une résolution **serveur** en cours est signalée, et l'arrêter exige l'accord explicite de
    l'utilisateur. La meilleure solution trouvée est enregistrée, comme avec « Arrêter ». Le
    backend fait de toute façon ce même arrêt propre quand le process s'arrête (fermeture de
    session, `--no-tray` + Ctrl+C), voir `SolverState.stop_all` ;
  - une résolution **dans le navigateur** (mode client) n'a aucun état côté serveur. La boîte de
    dialogue demande donc d'attendre sa fin.
- **Contrôles** :
  - HTTPS obligatoire, sauf pour un flux de test local ;
  - SHA-256 systématique ;
  - si la version installée est signée, signature Authenticode exigée sur la suivante ;
  - archive « zip slip » refusée ;
  - le `build-info.json` de l'archive doit annoncer la version promise par le manifeste.
- **Bascule** : le nouveau process, lancé depuis le nouveau dossier, attend la fin de l'ancien,
  bascule le pointeur, puis démarre. **Si la nouvelle version ne démarre pas**, il revient
  automatiquement à la précédente et ne repropose plus cette version.
- `min_version` (manifeste) : en dessous, la mise à jour est signalée mais jamais appliquée
  automatiquement. L'utilisateur est renvoyé vers l'installateur complet.

## Construire

```bash
desktop/windows/build_windows_package.sh
```

Le script tourne depuis Linux, sans machine Windows, et produit dans `desktop/dist/` l'archive
(portable et paquet de mise à jour), l'installateur, `latest.json` et `SHA256SUMS`. Ces fichiers
sont à publier tels quels sur une GitHub Release `v<version>`. La version vient de
`workspace.package.version` (`solverforge_engine/rust/Cargo.toml`) : c'est la version unique du
produit.

En pratique, on ne lance pas ce script à la main pour publier : l'Action « Publier une version »
(`.github/workflows/release.yml`, onglet Actions, avec le numéro) teste, refait les captures des
guides, pose l'étiquette `v<version>`, puis lance ce script et crée la Release en brouillon avec ses
fichiers. Il reste à vérifier l'installateur, puis à publier la Release (voir
`specs/architecture.md` §27.H).

Outils requis sur la machine de build :
- tout ce que demande `backend/app/modules/timetable_solver/models/solverforge_engine/rust/build_solverforge.sh` (Rust, cargo-xwin pour la cible
  `x86_64-pc-windows-msvc`, wasm-bindgen) ;
- `uv`, qui sert à deux choses : télécharger le CPython Windows (python-build-standalone, checksum
  vérifié) et installer les wheels `win_amd64` en croisé ;
- `npm` ;
- `zstd`, pour les paquets MSYS2 ;
- `makensis`, via `apt install nsis`. Sans droits root, on peut extraire le paquet .deb puis lancer
  le build avec `MAKENSIS=…/usr/bin/makensis NSISDIR=…/usr/share/nsis`.

Ce que le script garantit :
- **aucun `timefold`/`jpype`/`psycopg`** dans le paquet : la présence d'un de ces modules fait
  échouer le build ;
- `backend/app/modules/timetable_solver/models/timefold_engine/` et les sources Rust sont exclus ;
- les dépendances sont contraintes aux versions exactes du venv de développement, celles que la
  suite de tests a validées ;
- tous les `.pyc` sont précompilés, ce qui laisse le dossier de version en lecture seule ;
- l'archive est déterministe (ordre et dates fixes).

### Impression PDF (WeasyPrint)

WeasyPrint a besoin de Pango, absent de Windows. `windows/fetch_pango_runtime.py` récupère
uniquement les DLL dont Pango dépend, avec leurs licences. Concrètement, le script :
- calcule la fermeture des dépendances de `pango` dans le dépôt MSYS2 UCRT64 (27 paquets, environ
  24 Mo) ;
- vérifie le SHA-256 de chaque paquet contre l'index du dépôt ;
- produit `gtk\bin`, `gtk\etc\fonts`, `gtk\licenses` et `gtk\PACKAGES.txt`.

Limite assumée : la signature GPG de l'index MSYS2 n'est pas vérifiée. L'intégrité repose sur
HTTPS et sur les SHA-256 de l'index.

### Antivirus (plan §3.3 point 4)

- **Pas d'exécutable auto-extractible.** Pas de PyInstaller ni de Nuitka, pas d'UPX : on embarque
  un interpréteur CPython standard et des fichiers en clair.
- **VersionInfo renseigné** sur l'installateur.
- **Aucune écriture au démarrage** dans le registre système, le pare-feu ou hors de
  `%LOCALAPPDATA%`. La seule écriture dans le registre est la valeur HKCU Run, et seulement si
  l'utilisateur l'a demandée.
- **Signature de code** : avec `--sign-cmd '<commande>'`, par exemple `osslsigncode` et un
  certificat, ou Azure Trusted Signing via `jsign`. La commande signe chaque `.exe`/`.dll`/`.pyd`
  embarqué, puis l'installateur. **Sans signature**, SmartScreen avertit au premier lancement de
  l'installateur. À mettre en place avant toute diffusion large.
- **Avant diffusion** : passer l'installateur et l'archive sur VirusTotal, et soumettre les faux
  positifs sur le portail Microsoft Security Intelligence.

## Tester

```bash
backend/.venv/bin/python -m pytest desktop/tests -q
```

Les tests tournent sous Linux. `test_update_e2e.py` rejoue la vérification du point 5 avec de
vrais process du lanceur et un flux local :
- la mise à jour est détectée, téléchargée, vérifiée, extraite, basculée et redémarrée ;
- puis un hash invalide, et un flux injoignable : aucune mise à jour n'est appliquée.

Lancer le lanceur depuis le dépôt, données dans un dossier jetable :

```bash
cd desktop && SKOLASTIX_HOME=/tmp/skolastix-home ../backend/.venv/bin/python -m skolastix_desktop --no-tray --init-demo
```

## Dépannage

| Symptôme | Que faire |
|---|---|
| Rien ne se passe au clic sur le raccourci | Consulter `%LOCALAPPDATA%\Skolastix\logs\launcher.log` puis `console.log`. Un second clic quand Skolastix tourne déjà se contente d'ouvrir le navigateur. |
| « Le port local … est déjà utilisé » | Une autre application occupe le port : changer `"port"` dans `%LOCALAPPDATA%\Skolastix\desktop.json`. |
| Une nouvelle version ne démarre plus | Normalement, le retour à la version précédente est automatique (voir le journal). Si même le lanceur ne démarre plus, écrire le nom de la version précédente (`app-X.Y.Z`, voir `previous.txt`) dans `current.txt` du dossier d'installation, puis lancer `Skolastix.cmd` : la jonction `current` est réalignée au démarrage. |
| Réinstallation : « impossible d'écrire le fichier » | Quitter d'abord Skolastix (icône > Quitter). |

## Vérifications restant à faire sur un vrai Windows

Aucune machine Windows n'était disponible pour ce chantier. Les points suivants sont implémentés,
mais **pas encore observés** sur Windows :

1. L'installateur sur une session **standard non admin** :
   - aucune fenêtre UAC, du premier clic jusqu'au serveur qui répond ;
   - la case « Démarrer à l'ouverture de session » est bien **décochée** par défaut.
2. La jonction `current` (`mklink /J`) est créée sans droits, et les raccourcis fonctionnent.
3. `pythonw.exe -m skolastix_desktop` démarre sans console, et l'icône apparaît.
4. L'assistant Tk du premier lancement s'affiche, et la connexion fonctionne avec le compte créé.
5. L'impression d'un rapport PDF fonctionne (DLL Pango, fontconfig et polices Windows), **dans le
   processus d'impression séparé** (`printing.workers: 1`, architecture.md §22.J) :
   - aucune fenêtre de console ne s'ouvre au moment de la première impression (processus enfant
     lancé par `pythonw.exe` en mode `spawn`) ;
   - le processus enfant trouve bien les DLL Pango (`WEASYPRINT_DLL_DIRECTORIES`, hérité) : un
     échec ici donne « La génération du document a échoué » et une trace dans les journaux ;
   - un deuxième `pythonw.exe` apparaît dans le gestionnaire des tâches après la première
     impression, et disparaît à « Quitter » (voir aussi le point 8).
6. La bascule « Démarrer avec Windows » : fermer puis rouvrir la session, et vérifier que le
   serveur est actif sans conflit de port.
7. La mise à jour réelle 0.x → 0.y depuis une GitHub Release, ainsi que le remplacement de la
   jonction pendant que l'explorateur a le dossier ouvert.
8. « Quitter » : aucun `pythonw.exe` résiduel, et le port est libéré.
9. Un passage VirusTotal du paquet.
10. L'exécuteur des calculs serveur (architecture.md §9.J ; la version de bureau garde les réglages
    par défaut, `server_executor: in_web` et `server_calculations: thread`) :
    - `%LOCALAPPDATA%\Skolastix\run\solver_executor.lock` apparaît au démarrage (verrou
      `msvcrt.locking`), et un deuxième lancement de l'application sur le même port est refusé
      sans toucher au premier ;
    - après un arrêt brutal (fin de tâche pendant un calcul serveur), le redémarrage lève le
      verrou d'écriture de la base (calcul marqué interrompu) ;
    - pour qui voudrait `server_calculations: process` : aucune console ne s'ouvre, et le
      processus de calcul disparaît à « Quitter ».

## Pistes non traitées (volontairement)

- **Service Windows `LocalSystem`** : il exige une élévation, ce qui contredit l'objectif même de
  ce mode.
- **Mise à jour différentielle** : le remplacement de dossier complet suffit tant que la taille ne
  pose pas de problème mesuré.
- **Police Outfit auto-hébergée** : l'IHM la charge depuis Google Fonts, et la CSP l'autorise pour
  garder un rendu identique à la version serveur. Hors ligne, le navigateur retombe sur une
  police système.
- **VersionInfo du module Rust** : `klepsydrix_solver_py.pyd` n'en porte pas. Il faudrait une
  ressource `.rc` liée par `build.rs`, et un compilateur de ressources dans la chaîne cargo-xwin.
- **Windows ARM64** : pas de wheel croisé fiable (voir §3.2).
