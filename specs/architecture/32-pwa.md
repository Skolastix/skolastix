[Architecture technique](../architecture.md) › § 32

## 32. Application installable (PWA), tablette et téléphone

Chantier du 2026-12-23, terminé (suivi : [archive/plan_pwa_mobile.md](../archive/plan_pwa_mobile.md),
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
