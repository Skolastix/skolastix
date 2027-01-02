[Architecture technique](../architecture.md) › § 27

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
accordées : `specs/archive/audit_architecture.md`, section « Dépendances ». L'audit tourne en CI chaque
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
worker** avec `server_executor: in_web` (l'exécuteur des calculs vit alors dans le site, §9.J ;
conseillé en production : `separate`, le service de calcul à part et un worker par cœur, 4 au plus,
comme le paquet, §27.J), sans `--reload`, en-têtes du proxy
acceptés depuis 127.0.0.1 (URL `https` pour OIDC), `TimeoutStopSec=90`, redémarrage automatique,
journaux dans `/var/log/skolastix/backend.log` (attendus par les jails fail2ban). Le backend sert
aussi l'IHM compilée ; le reverse proxy ne fait que le HTTPS, la compression et le relais (§23.C,
`deploy/reverse-proxy/Caddyfile.example`).

**Unités durcies** (audit d'architecture, SEC-5 point 6, 2026-12-30). Les deux services du paquet
(`deploy/deb/*.service`) et les deux exemples (`deploy/systemd/*.service.example`) portent le même
bloc, commenté ligne à ligne dans les exemples : `ProtectSystem=strict` (tout le système en lecture
seule, code compris), `ReadWritePaths=` limité aux données, à `run/` et aux journaux de la JVM
(paquet : `/var/lib/skolastix`, qui contient bases, `run/` et `HOME` ; exemples : `data/`, `run/`
et `logs/` du dépôt, à créer avant le premier démarrage, avec `database.directory` réglé sur
`data/`), journaux par `LogsDirectory` ; `PrivateTmp`, `PrivateDevices`, `ProtectHome` (`true` pour
le paquet, `read-only` pour un dépôt qui peut vivre sous `/home`), `ProtectKernel*`,
`ProtectControlGroups`, `ProtectClock`, `ProtectHostname`, `ProtectProc=invisible`,
`RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, `RestrictNamespaces`, `RestrictRealtime`,
`RestrictSUIDSGID`, `LockPersonality`, `CapabilityBoundingSet=` vide, `SystemCallFilter=@system-service`
avec `SystemCallErrorNumber=EPERM` (un appel refusé échoue au lieu de tuer le service), `UMask=0027`,
`MemoryMax=75%`. Les exemples ajoutent `CacheDirectory=skolastix` (cache des polices hors de `HOME`).
**Écartés volontairement** : `MemoryDenyWriteExecute` (la JVM de Timefold compile à la volée),
`ProcSubset=pid` (la JVM et l'impression lisent `/proc/meminfo`), `RemoveIPC` (le site et le service
de calcul partagent le même compte), `PrivateNetwork`. Note de `systemd-analyze security` (0 sûr,
10 exposé, systemd 259) : 8,4 → 1,5 pour le paquet, 8,7 → 1,6 pour les exemples. Vérifié sous ce
bloc (unités transitoires `systemd-run --user`) : démarrage du site, connexion, impression PDF (pool
de processus), tests Timefold avec une vraie JVM. Test de contrat : `backend/tests/test_systemd_units.py`
(bloc identique dans les quatre fichiers, options interdites, note si `systemd-analyze` est présent).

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
- **Vidéo de présentation** (ajoutée le 2027-01-01) : la version courte de la vidéo
  (`user_doc/demo_video/generate_demo_edgetts.py --intro-only`, § L) et son image d'attente sont les
  pièces jointes de la version GitHub **`demo-video`**, sous des noms fixes (`skolastix.mp4`,
  `skolastix.jpg`). `site.yml` les télécharge dans `site/public/`, sous-dossier videos (ignoré par
  git), avant la construction : le site les sert depuis son propre domaine, sans tiers ni cookie (une vidéo
  YouTube intégrée déposerait des traceurs, contraire à la page de confidentialité). Le composant
  `theme/DemoVideo.vue` les affiche sur les deux pages d'accueil (mention « Narrated in French » en
  anglais) et se masque si le fichier manque : sans la version `demo-video`, ou en construction
  locale, le site se construit quand même (avertissement dans l'Action). Publier la version
  relance la construction ; remplacer une pièce jointe (`gh release upload --clobber`) non :
  relancer alors le workflow à la main. L'étiquette `demo-video` n'est pas une version de la
  documentation (`sync-docs.mjs` ne lit que `v*`) ; créée avec `--latest=false` pour ne pas
  devenir la « Latest release ». Procédure complète : docstring du script.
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
[archive/plan_instance_demo.md](../archive/plan_instance_demo.md). Règles fonctionnelles : spec.md,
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
| `/usr/lib/systemd/system/skolastix.service`, `skolastix-solver.service` | services : le site, et l'exécuteur des calculs à part, démarré avec lui (`Wants=`, ordonné avant lui) et sauté sans erreur avec `server_executor: in_web` (`ExecCondition=`) | paquet |
| `/etc/logrotate.d/skolastix` | rotation des journaux (`copytruncate`) | fichier de configuration du paquet |
| `/etc/skolastix/instance.yaml` | configuration, créée au premier `configure` (clé `secret_key` tirée au hasard), jamais réécrite ensuite sauf la liste des modules (`ensure-config`) et un réglage dont le défaut du paquet change, ajouté s'il est absent (`ensure-setting`) | `root:skolastix`, 0640 |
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
de workers : variables `SKOLASTIX_PORT` (8000), `SKOLASTIX_WORKERS`, réglables par
`systemctl edit skolastix`.

**Exécuteur à part et plusieurs workers par défaut** (audit d'architecture, BACK-8 point 1,
2026-12-30). Le gabarit d'`instance.yaml` porte `timetable_solver.server_executor: separate` ; le
modèle (`SolverConfig`), `instance.example.yaml`, `start_services.sh` et la version de bureau
gardent `in_web` et un worker. Sans `SKOLASTIX_WORKERS`, `skolastix serve` lance un worker par cœur
(`nproc`, qui suit `CPUAffinity`), 4 au plus, si la configuration demande l'exécuteur à part, un
seul sinon — calculé à chaque démarrage, et écrit au début de `backend.log`. La configuration est
lue par l'application elle-même : `python -m backend.app.modules.timetable_solver.executor --check`
(sortie 0 avec `separate`, 1 sinon, rien n'est démarré), la même commande que l'`ExecCondition=` du
service de calcul. Un `SKOLASTIX_WORKERS` posé l'emporte, même incohérent (le deuxième worker
refuse alors de démarrer, avec le message du §9.J). Le service de calcul ne redémarre pas en boucle
sur une configuration incohérente (`RestartPreventExitStatus=2`), et met à niveau les bases en
retard avant de les reprendre, sous le verrou d'instance du site (§9.J) : l'ordre de démarrage des
deux services n'importe donc pas pour les mises à niveau.

**Scripts du paquet** (`deploy/deb/`) :
- `postinst` : crée l'utilisateur système `skolastix`, les dossiers, `instance.yaml` s'il n'existe
  pas, complète la liste des modules (`ensure-config`, comme `install.sh`), ajoute
  `timetable_solver.server_executor: separate` avec un commentaire à une configuration qui n'en dit
  rien (`ensure-setting` : installations d'avant le 2026-12-30, où le défaut était `in_web` ; une
  valeur écrite, `in_web` comprise, n'est jamais touchée), puis active et démarre les deux services
  à la première installation, ou, après une mise à jour, active le service de calcul si le site
  l'est et redémarre les services actifs ;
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

Audit d'architecture du 2026-12-29, [TRANS-1](../archive/audit_architecture.md#trans-1), avec la vague 0 bis
(point 5) et [TRANS-2](../archive/audit_architecture.md#trans-2) point 1. Avant, les tests ne tournaient qu'au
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

### L. Médias du dépôt : vidéos hors du dépôt, captures compressées

Audit d'architecture du 2026-12-29, TRANS-2 point 2 (mis en place le 2026-12-30). Chaque version
d'un binaire versionné reste dans l'historique pour toujours : tout clone la télécharge, même
après sa suppression.

- **Vidéos hors du dépôt.** La vidéo de démonstration se régénère par
  `user_doc/demo_video/generate_demo_edgetts.py` : sa capture brute (`temp_video/`), l'état de la
  dernière capture (`last_meta_edgetts.json`) et la vidéo finale (`DEMO_*.mp4`) sont ignorés
  (`.gitignore`). La vidéo finale se publie en pièce jointe d'une version GitHub
  (`gh release upload`) ; la version courte, celle du site, est celle de la version `demo-video`,
  que le site copie à sa construction (§ G). Les
  segments audio (`temp_audio/`, quelques dizaines de Ko) restent versionnés : c'est le cache qui
  évite de rappeler le service de synthèse vocale.
- **Captures compressées sans perte visible** (`tools/media/compress_png.py`, Pillow) : palette de
  256 couleurs par coupe médiane affinée par k-moyennes, sans tramage ; remplacée seulement si le
  PSNR reste d'au moins 40 dB, si 0,1 % au plus des pixels s'écartent de plus de 32/255, et si le
  gain dépasse 20 %. Le PSNR seul ne suffit pas : sans k-moyennes, 40,7 dB assombrissaient encore
  les petites pastilles saturées. Les scripts de capture (`frontend/scripts/doc-screenshots/lib.mjs`,
  `specs/**/capture.mjs`) l'appellent sur ce qu'ils écrivent (`tools/media/compress_png.mjs`) ; une
  capture n'échoue jamais pour autant (environnement Python absent : avertissement). Passe
  initiale : les 20 PNG suivis de plus de 500 Ko, 10,2 Mo de moins dans l'arbre (les anciennes
  versions restent dans l'historique). Test : `backend/tests/test_compress_png_tool.py`.
- **Pas de Git LFS pour l'instant.** Le seul gros média restant au dépôt est la capture PNG : une
  règle LFS sur `*.png` convertirait les 136 images existantes en pointeurs au prochain `git add`,
  exigerait `git lfs` de chaque contributeur et de la CI (le site public se construit depuis le
  dépôt), et consommerait le quota de bande passante LFS de GitHub. Une règle sur `*.mp4`/`*.webm`
  ne servirait à rien : ces fichiers sont ignorés. Démarche si un média lourd devait vraiment
  entrer au dépôt : `git lfs track "<motif>"` (qui écrit `.gitattributes`) **avant** le premier
  ajout d'un fichier du motif, `lfs: true` dans les `actions/checkout` de `ci.yml` et du site, et
  une ligne ici. Mieux encore : un stockage hors du dépôt (pièce jointe de version, site public).
- **Réécrire l'historique** (`git filter-repo`) pour en sortir les anciennes vidéos reste une
  décision à part, non planifiée : elle oblige chacun à recloner.
