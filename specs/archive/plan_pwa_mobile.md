# Plan : Skolastix sur tablette et téléphone (application web installable, PWA)

> **Statut : terminé le 23 décembre 2026** — lots 0 à 4 et 6 faits, « Hors lots » fait, lot 5
> (consultation hors ligne) non engagé. Conclusions durables reportées dans `spec.md` (« Tablette et
> téléphone ») et `architecture.md` (§ 26.H « Mise en veille », § 32) ; restes dans `roadmap.md`
> (« Tablette et téléphone »). Chaque lot dit ce qui a été réalisé et ses écarts avec le plan. Ordre des lots fixé à la demande : les **notifications** (lot 3) viennent juste après
> l'application installable (lot 2) et **avant** la grille horaire au toucher (lot 4).

## 1. L'essentiel

**Objectif.** Ouvrir Skolastix aux personnes qui travaillent sur tablette ou sur téléphone, sous
la forme d'une **PWA** (*Progressive Web App*, application web progressive) : le même site,
installable sur l'écran d'accueil, qui s'ouvre dans sa propre fenêtre et peut recevoir des
notifications. Pas d'application native, pas de magasin d'applications obligatoire.

**Ce qu'est une PWA, techniquement.** Trois ingrédients, rien de plus :

1. un **manifeste** (`manifest.webmanifest`) : nom, icônes, couleur, mode d'affichage — ce que le
   système d'exploitation lit pour proposer « Installer » ;
2. un **service worker** : un script que le navigateur fait tourner à côté des pages, qui
   intercepte les requêtes réseau (cache, page hors ligne) et reçoit les notifications, même
   application fermée ;
3. le **HTTPS** (déjà exigé en production, architecture §23.C ; `localhost` en est dispensé).

**Le vrai travail n'est pas là.** Poser ces trois ingrédients prend quelques jours. Ce qui coûte,
c'est que l'interface soit **utilisable au doigt sur un petit écran** : aujourd'hui elle est
pensée pour un poste de travail (souris, survol, grands écrans, glisser-déposer HTML5).

**Décisions proposées.**

1. **Chaque appareil a son usage** (§3) : le téléphone consulte, la tablette consulte et retouche,
   l'ordinateur construit. On n'adapte pas tout l'écran par écran : on adapte les widgets
   génériques et les vues de consultation.
2. **Aucune donnée de l'API en cache** dans le service worker (§4.2) : il ne garde que l'interface
   (JS, CSS, polices, icônes). RGPD et tablettes partagées en salle des professeurs.
3. **Les notifications suivent le mécanisme déjà décrit** pour la future application des familles
   (plan de montée en charge, §3.6) : une clé d'envoi unique pour l'instance, les abonnements
   rangés dans chaque base, une file d'envoi en base. Le lot 3 le construit pour les personnels,
   avec des événements qui existent déjà (fin d'un calcul) ; les événements de l'emploi du
   temps quotidien s'y brancheront.
4. **Pas d'édition hors ligne** (§7). La consultation hors ligne est un lot optionnel, après
   l'emploi du temps quotidien (lot 5).

## 2. Point de départ (relevé le 23 décembre 2026)

| Sujet | État actuel | Conséquence pour le chantier |
|---|---|---|
| Balise `viewport` | Présente (`frontend/index.html`) | Rien à faire |
| Adaptation à la taille d'écran | 4 règles `@media` en tout : `GenericDashboard.vue` (900 px), `NotebooksTree.vue` (1023 px), `AssistantPanel.vue` (`hover: none`), `main.css` (mouvement réduit) | Points de rupture à définir dans les jetons (`tokens.css`), widgets à reprendre (lot 1) |
| Glisser-déposer | HTML5 natif (`draggable`, `@dragstart`) : `CourseCard.vue`, `TimetableGrid.vue`, `Sidebar.vue`, `Many2ManyOrderedList.vue`, `GenericList.vue` | Marche mal ou pas du tout au doigt (lot 4) |
| Infobulles | Floating UI, ouvertes au survol (infobulle du visualiseur, §15.AL) | Le survol n'existe pas au doigt (lot 1) |
| Service de l'IHM | `backend/app/core/spa.py` : `/assets/*` immuables un an, `index.html` revalidé, CSP de l'IHM avec `worker-src 'self' blob:` | Le script du service worker et le manifeste, à la racine, doivent être revalidés à chaque visite ; type MIME du manifeste à forcer (lot 2) |
| Moteur WASM | ~8 Mo ; calcul et aide au placement dans le navigateur par défaut (`execution_mode: client`, §26.H). Le réglage vaut pour **toute l'instance** : en mode client, le serveur refuse de calculer | Jamais préchargé, chargé au premier calcul ou au premier affichage de l'aide au placement (lot 2) ; à éprouver sur les tablettes de référence : mémoire, mise en veille (lot 4) |
| Comptes des enseignants | `Teacher.user_id`, domaines de droits `user.teacher.id` (§18.C) | « Mon emploi du temps » se construit sur l'existant (lot 1) |
| Session et choix de la base | Session d'instance (cookie) ; base choisie à chaque requête (en-tête `X-Skolastix-Database`) | Compatible avec une origine unique (§4.4) |
| Exécuteur des calculs | File en base, changements d'état en base (§9.J) | Premier événement à notifier : fin d'un calcul (lot 3) ; modèle pour la file d'envoi |
| Distribution Windows | Même `spa.py` (`desktop/`) ; l'interface s'ouvre dans le navigateur habituel, sur `http://127.0.0.1:47390` (adresse sûre pour le navigateur, port fixe) | Service worker comme ailleurs : Chrome et Edge peuvent installer Skolastix en fenêtre d'application (lot 2) ; pas de Web Push, seulement la notification locale de fin de calcul (lot 3) |
| Instance de démonstration | Compte partagé (`demo_instance`, §27.I) | Notifications désactivées (lot 3) |

## 3. Qui fait quoi, sur quel appareil

| Usage | Téléphone | Tablette | Ordinateur |
|---|---|---|---|
| Consulter un emploi du temps (le sien, une classe, une salle) | Oui, vue jour | Oui, vue semaine | Oui |
| Consulter une fiche, une liste | Oui (cartes) | Oui | Oui |
| Petites retouches (une fiche, un champ) | Possible | Oui | Oui |
| Déplacer un cours dans la grille | Non | Oui (lot 4) | Oui |
| Lancer un calcul | Non (bouton masqué) | Oui, comme sur ordinateur (navigateur ou serveur, selon le réglage de l'instance) | Oui |
| Construire un emploi du temps, importer, paramétrer | Non | Non | Oui |
| Recevoir une notification | Oui (PWA installée sur iPhone) | Oui | Oui (navigateur) |

« Non » veut dire : l'écran reste accessible et ne casse pas, mais il n'est pas optimisé ; un
bandeau peut suggérer un écran plus grand. Ce tableau est la **décision n° 1** (§8), validée le
23 décembre 2026 ; il fixe la taille des lots 1 et 4.

## 4. Choix techniques

### 4.1 `vite-plugin-pwa`, en mode `injectManifest`

Le greffon de référence pour Vite : il génère le manifeste, la liste des fichiers à précharger
(avec leur empreinte, à chaque `vite build`) et enregistre le service worker. Il s'appuie sur
Workbox (Google) pour les stratégies de cache.

Deux modes : `generateSW` (le service worker est entièrement généré) ou `injectManifest` (on écrit
le service worker, le greffon y injecte la liste des fichiers). **`injectManifest` dès le lot 2**,
parce que le lot 3 ajoute la réception des notifications (`push`, `notificationclick`,
`pushsubscriptionchange`), qu'on doit écrire soi-même. Le fichier vit dans `frontend/src/sw.ts`,
typé comme le reste.

### 4.2 Stratégies de cache

| Ressource | Stratégie | Pourquoi |
|---|---|---|
| `index.html`, JS, CSS, polices, icônes (sortie de Vite) | **Préchargés** à l'installation | Démarrage instantané, interface disponible même réseau lent |
| Binaire WASM du moteur (~8 Mo) | **Pas de préchargement** ; mis en cache au premier usage (*cache first*) | Ne faire télécharger 8 Mo qu'à qui calcule ou affiche l'aide au placement, ce que ne fait jamais un téléphone |
| `/api/*` | **Réseau seul**, jamais en cache | Données personnelles, droits relus à chaque requête, tablettes partagées |
| Navigation hors ligne | **Page de repli** « Vous êtes hors ligne » (préchargée) | Plutôt que l'écran d'erreur du navigateur |

À la **déconnexion**, l'interface vide les caches qui ne sont pas l'interface elle-même (aucun
aujourd'hui, mais le lot 5 en ajoutera).

### 4.3 Mises à jour

Le piège classique des PWA : le service worker sert l'**ancienne** interface tant qu'on ne lui
dit pas d'en changer. Un utilisateur pourrait garder pendant des semaines un frontend qui ne
correspond plus au backend (contrats d'API, `ui.json` des modules).

- `registerType: 'prompt'` : quand une nouvelle version est prête, un bandeau propose
  « Nouvelle version disponible — Recharger » ; jamais de rechargement imposé au milieu d'une
  saisie (la garde des modifications non enregistrées, §15.AI, s'applique) ;
- vérification à chaque retour au premier plan de l'application, pas seulement au démarrage ;
- côté serveur, le script du service worker et le manifeste sont servis en `Cache-Control:
  no-cache` (`spa.py`), comme `index.html` ;
- **garde-fou** : l'API renvoie la version de l'application (déjà connue pour les releases,
  §27.H) ; si l'interface est plus ancienne que le serveur, le bandeau devient insistant.

### 4.4 L'origine de l'application

Une PWA, son service worker et ses abonnements aux notifications sont liés à une **origine**
(`https://college-a.skolastix.app`). Si l'adresse change, l'utilisateur doit réinstaller
l'application et réaccepter les notifications.

Le plan de montée en charge (§3.6, lot 4) prévoit une **origine unique** (par exemple
`app.skolastix.app`), indépendante des bases, pour qu'un parent ait une seule application pour
plusieurs établissements. Pour ce chantier :

- **les lots 1 à 4 n'en dépendent pas** : la PWA s'installe depuis l'adresse actuelle du
  gestionnaire, ce qui suffit aux personnels ;
- **avant d'ouvrir largement** (communication aux enseignants, guide d'installation), trancher si
  l'adresse actuelle est définitive ou si l'origine unique arrive d'abord : changer d'origine après
  coup oblige chacun à réinstaller (décision n° 2, §8) ;
- le code ne doit rien supposer de l'origine : la base vient toujours de l'en-tête
  `X-Skolastix-Database`, jamais du nom d'hôte.

### 4.5 Notifications (*Web Push*)

**Principe.** Le navigateur s'abonne auprès de son service de notification (Google pour Chrome,
Mozilla pour Firefox, Apple pour Safari) et nous remet un **abonnement** : une adresse d'envoi et
des clés de chiffrement. Le serveur chiffre le message (norme *Web Push*, RFC 8291) et le poste à
cette adresse en se signant avec sa **clé VAPID** (RFC 8292). Le service de notification ne voit
que l'adresse et la taille du message, jamais son contenu.

**Repris tel quel du plan de montée en charge (§3.6)** :

- **une seule paire de clés VAPID pour l'instance**, dans la configuration d'instance
  (`instance.yaml`, la clé privée hors dépôt), partagée par toutes les cellules le jour où il y en
  aura : un abonnement est lié à la clé publique utilisée au moment de s'abonner ;
- **les abonnements sont rangés dans chaque base**, auprès de leur utilisateur ; pas d'index
  central ;
- **une file d'envoi dans chaque base**, vidée par un processus à part, hors des requêtes, sur le
  modèle de l'exécuteur des calculs (§9.J) ;
- **cycle de vie** : une réponse 404 ou 410 du service de notification supprime l'abonnement ; un
  renouvellement (`pushsubscriptionchange`) est renvoyé par le service worker à la base ;
- **confidentialité** : message minimal ; jamais de motif d'absence ni de donnée sensible.

**Modèle de données proposé** (socle) :

| Table | Colonnes |
|---|---|
| `push_subscription` | utilisateur, adresse d'envoi (unique), clés `p256dh` et `auth`, libellé de l'appareil (« Safari sur iPhone », déduit du navigateur, modifiable), date de création, date du dernier envoi réussi |
| `push_preference` | utilisateur, type d'événement, actif (oui/non) |
| `push_outbox` | utilisateur, type d'événement, titre, corps, lien (chemin dans l'application), date de création, état (`pending`, `sent`, `failed`), nombre d'essais, dernière erreur |

**Types d'événements déclarés par les modules**, comme les tuiles du tableau de bord (§28.Q) : le
socle ne connaît pas le métier. Chaque type a un code, un libellé traduit, un groupe de droits
destinataire et une valeur par défaut (actif ou non). Premiers types, disponibles dès le lot 3 :

| Module | Événement | Destinataire |
|---|---|---|
| `timetable_solver` | Calcul terminé (avec le score) | Celui qui l'a lancé |
| `timetable_solver` | Calcul en échec | Celui qui l'a lancé |
| `timetable_solver` | Calcul arrêté par un autre utilisateur | Celui qui l'a lancé |

**En mode client** (le réglage par défaut, architecture §26.H), le serveur ne calcule pas et ne sait
rien du calcul : c'est l'onglet qui l'a lancé qui affiche la notification de fin ou d'échec, par son
service worker (notification locale, sans passer par le service de notification), s'il n'est pas au
premier plan. Elle suit les mêmes préférences que les notifications envoyées par le serveur.

Ce premier usage justifie de placer les notifications avant la grille tactile : un calcul dure de
quelques minutes à une heure, et le gestionnaire n'a pas à surveiller l'écran (en mode serveur, il
peut même fermer l'onglet ; en mode client, l'onglet doit rester ouvert, mais pas au premier plan).
Il sert **sur ordinateur aussi** : Chrome, Edge et Firefox reçoivent les notifications sans
installation.
Viendront ensuite, avec l'emploi du temps quotidien et sa diffusion (réflexion sur les années,
§5.5) : séance annulée, salle changée, remplacement.

**Expérience utilisateur.**

- La permission n'est **jamais demandée au chargement** (Safari l'interdit, et c'est un refus
  assuré) : une page « Notifications » dans le profil, avec un bouton « Activer sur cet
  appareil », la liste des appareils abonnés (supprimables) et les types d'événements à cocher.
- Un clic sur la notification ouvre l'application **sur la bonne base et le bon écran** : le
  message porte la base et le chemin ; le service worker réutilise une fenêtre déjà ouverte.
- Sur iPhone et iPad, les notifications ne marchent **que si la PWA est installée** sur l'écran
  d'accueil (iOS 16.4 et plus) : la page l'explique, avec la marche à suivre.

**Désactivées** sur l'instance de démonstration (compte partagé) et, par un paramètre d'instance,
chez qui n'en veut pas. **Dans la distribution Windows**, pas de Web Push (le serveur et le navigateur
sont sur le même poste, et l'envoi passerait par internet) : seule la notification locale de fin de
calcul existe, l'onglet qui calcule l'affichant lui-même.

**Rangement : le socle** (`backend/app/core/notifications/`), comme l'import et l'export
génériques (§29) : c'est un mécanisme transverse, et un module métier ne doit pas dépendre d'un
autre module pour notifier. Décision n° 4 (§8). Bibliothèque d'envoi : `pywebpush` (chiffrement
et signature VAPID), à confirmer au lot 3.

## 5. Les lots

### Hors lots — Empêcher la mise en veille pendant un calcul dans le navigateur (tous appareils) — *fait le 23 décembre 2026*

Indépendant du chantier et utile **dès maintenant sur ordinateur** : il peut se faire avant le
lot 1. En mode client (architecture §26.H), le calcul tourne dans un Web Worker de l'onglet ; si
l'ordinateur ou la tablette se met en veille, la page est suspendue et le calcul s'arrête.

- **Écran gardé allumé** pendant tout calcul dans le navigateur (*Screen Wake Lock API*,
  `navigator.wakeLock.request('screen')`, dans `useClientSolve.ts`) : pris au lancement, rendu à
  la fin, à l'arrêt ou en cas d'échec. Empêcher l'écran de s'éteindre empêche aussi la mise en
  veille automatique du système pour inactivité. Pris en charge par Chrome et Edge, Safari 16.4 et
  plus, Firefox 126 et plus ; sans prise en charge, le bandeau seul.
- **Le verrou tombe quand la page est masquée** (autre onglet au premier plan, fenêtre réduite,
  changement d'application) : il est **repris** au retour sur la page (`visibilitychange`), tant
  que le calcul tourne.
- **Bandeau** pendant le calcul : « Calcul en cours dans ce navigateur : gardez cet onglet ouvert
  et l'appareil allumé », adapté à l'appareil (« ne quittez pas l'application » sur tablette).
- **Limites, dites dans le guide** : rien n'empêche la mise en veille demandée par l'utilisateur
  (capot fermé, bouton de veille), ni celle du système quand la page est masquée depuis plus
  longtemps que le délai de veille réglé sur le poste.
- **Pas en mode serveur** : le calcul y survit à la veille du poste, rien à protéger.
- **Tests** : unitaires sur la prise et la remise du verrou (API simulée), y compris la reprise
  au retour sur la page.

### Lot 0 — Décisions et documentation — *fait le 23 décembre 2026*

- Valider le tableau des usages (§3) et les décisions du §8.
- Ouvrir dans `spec.md` une section « Tablette et téléphone » (usages par appareil, ce qui est
  masqué) et dans `architecture.md` une section « Application installable » (renvoyant ici le
  temps du chantier).
- Choisir les appareils de test réels : au minimum un iPhone (Safari), une tablette Android
  (Chrome), un iPad.

Fait : décisions au §8 ; `spec.md`, « Tablette et téléphone » ; `architecture.md` §32.

### Lot 1 — Consultation sur téléphone et tablette — *fait le 23 décembre 2026*

Adapter les **widgets génériques**, pas les écrans un par un (une correction dans `GenericList`
profite à toutes les listes).

- **Points de rupture** dans les jetons (`tokens.css`) : téléphone (< 640 px), tablette
  (640–1023 px), ordinateur (≥ 1024 px). Le zoom à 200 % (RGAA) tombe dans la même logique : un
  écran étroit est un écran étroit.
- **Menu** : en tiroir sur téléphone et tablette en portrait.
- **`GenericList`** : en cartes sous 640 px (une ligne = une carte, les colonnes déclarées
  principales en tête), sans colonnes figées ni redimensionnement.
- **`GenericForm`** : une colonne ; onglets (`notebook`) en liste déroulante ou défilement
  horizontal ; barre d'actions en bas d'écran.
- **Popins** (`GenericListModal`, assistants) : plein écran sur téléphone.
- **Cibles tactiles d'au moins 44 × 44 px** : déjà un critère RGAA, et ce qui rend une interface
  utilisable au pouce.
- **Survol** : tout ce qui n'apparaît qu'au survol (infobulles, actions de ligne) a un équivalent
  au toucher (`@media (hover: none)`, comme `AssistantPanel.vue`) — infobulle du visualiseur au
  toucher sur la carte, fermée au toucher ailleurs.
- **Visualiseur d'emploi du temps en lecture** : vue jour sur téléphone (glisser horizontalement
  pour changer de jour), vue semaine sur tablette ; fiche T en panneau bas.
- **« Mon emploi du temps »** pour un compte rattaché à un enseignant (`user.teacher`), écran
  d'accueil par défaut sur téléphone.
- **Calculs** : boutons de calcul masqués sur téléphone, par choix d'usage (§3). Sur tablette, rien
  ne change : le calcul se fait là où le règle l'instance (`execution_mode`, architecture §26.H),
  pour tous les appareils ; le calcul dans le navigateur d'une tablette est traité au lot 4.
- **Tests** : projets Playwright « téléphone » et « tablette » (`devices['iPhone 14']`,
  `devices['iPad Pro 11']`) sur les parcours de consultation.

**Réalisé, et écarts avec ce qui précède** (consigne du 23 décembre 2026 : le plus générique possible,
le moins de code propre à un appareil) :

- **Deux seuls tests d'appareil en JavaScript** (`composables/useViewport.ts`), là où le comportement
  change : le tiroir du menu (`NotebooksTree.vue`) et l'empilement des panneaux (`SplitPanel.vue`).
  Tout le reste passe par des règles `@media` dans les composants communs.
- **Panneaux empilés** : ni App.vue ni l'écran ne disent quel panneau montrer ; chaque panneau le
  demande lui-même (`useRevealInPanel`, appelé par `GenericForm` et par une `GenericList` détail).
- **Pas de cartes dans les listes** : le tableau prend toute la largeur et défile horizontalement.
  Moins de code, et l'édition dans la liste reste la même partout.
- **Fiches** : une colonne d'elles-mêmes à cette largeur ; ni onglets en liste déroulante ni barre
  d'actions en bas (non nécessaires à l'usage).
- **Survol** : le navigateur simule le survol au toucher ; rien d'ajouté.
- **Emploi du temps** : un jour par écran par une seule variable CSS (`--grid-day-min`, unité de
  conteneur `cqw`) et le défilement aimanté ; fiche T inchangée (elle tient à la largeur de l'écran).
- **« Mon emploi du temps »** : le visualiseur s'ouvre sur l'enseignant du compte, sur tout appareil,
  plutôt qu'un écran d'accueil propre au téléphone.
- **Calculs masqués** : propriété déclarative `wideScreenOnly` des entrées de menu (`ui.json`) et une
  règle CSS.
- **Tests** : `e2e/mobile.spec.ts`, projets « phone » (Pixel 7) et « tablet » (Galaxy Tab S4), sur
  Chromium (WebKit n'est pas installé) ; `SKOLASTIX_E2E_CHROMIUM` désigne le Chromium du système.

### Lot 2 — Application installable — *fait le 23 décembre 2026*

- **Manifeste** : `name` « Skolastix », `short_name`, `display: standalone`, `start_url` et
  `scope` à la racine, `theme_color` sarcelle `#0F766E`, `background_color`, `lang: fr`.
- **Icônes** tirées de `branding/` : 192 et 512 px, plus une version *maskable* (Android découpe
  l'icône en rond ou en carré arrondi : le logo doit tenir dans la zone sûre centrale) ; pour iOS,
  `apple-touch-icon` 180 px et les balises `apple-mobile-web-app-*`, Safari lisant encore mal le
  manifeste.
- **Service worker** (`frontend/src/sw.ts`, `injectManifest`) : préchargement de l'interface,
  page hors ligne, stratégies du §4.2.
- **Mises à jour** : bandeau et garde-fou de version du §4.3.
- **`spa.py`** : `sw.js` et `manifest.webmanifest` en `no-cache` ; type MIME
  `application/manifest+json` ajouté aux types forcés (le registre Windows ne s'en mêle pas
  ainsi) ; vérifier que la CSP de l'IHM autorise le manifeste et le service worker.
- **Distribution Windows** : service worker enregistré comme ailleurs (décidé le 23 décembre 2026).
  L'adresse `http://127.0.0.1:47390` compte comme sûre pour le navigateur et son port ne change
  pas : l'origine est stable, et Chrome ou Edge peuvent installer Skolastix en fenêtre d'application,
  avec une icône dans le menu Démarrer. Le bandeau de mise à jour (§4.3) couvre le passage à une
  nouvelle version de Skolastix. À vérifier : le lanceur, qui ouvre le navigateur à chaque démarrage,
  reste utilisable quand l'application est installée ; une désinstallation de Skolastix laisse
  l'application installée dans le navigateur (le guide dit comment la retirer).
- **Tests** : panneau *Application* des outils de développement de Chrome (manifeste installable,
  service worker actif, cache) ; un test Playwright qui vérifie l'enregistrement et la page hors
  ligne ; installation réelle sur les appareils du lot 0.

**Réalisé, et écarts** : pas de `vite-plugin-pwa` ni de Workbox. Le service worker est écrit à la
main (`frontend/public/sw.js`, une cinquantaine de lignes) : la navigation passe **toujours par le
réseau** (page de repli sans réseau), seuls les fichiers à empreinte de `/assets/` sont gardés, au
premier usage. D'où **ni bandeau de mise à jour ni garde-fou de version** (§4.3) : une nouvelle
version est prise au chargement suivant, il n'y a jamais d'ancienne interface en cache. Les caches
d'une version portent l'identifiant de compilation (`/sw.js?build=…`), et une nouvelle version vide
ceux de la précédente. Le binaire WASM n'est jamais préchargé (mis en cache au premier calcul).
Détail : architecture.md § 32.D.

### Lot 3 — Notifications — *fait le 23 décembre 2026*

Le mécanisme du §4.5, pour les personnels.

- **Clés VAPID** : génération par une commande d'administration, rangement dans la configuration
  d'instance, clé publique exposée par l'API.
- **Tables** `push_subscription`, `push_preference`, `push_outbox` dans le socle ; mise à niveau
  des bases existantes par le mécanisme des modules (§28.C), migration écrite avant la montée de
  version.
- **Déclaration des types d'événements** par les modules, et API d'émission
  (`notify(user, event_type, title, body, link)`) qui écrit dans la file, dans la transaction de
  l'événement : si l'événement est annulé, la notification aussi.
- **Expéditeur** : processus qui vide la file (essais limités, attente croissante, purge des
  abonnements en 404/410), sur le modèle de l'exécuteur des calculs — dans le processus web par
  défaut, à part en production chargée.
- **Service worker** : affichage (`push`), clic (`notificationclick` : bonne base, bon écran,
  fenêtre réutilisée), renouvellement (`pushsubscriptionchange`).
- **Page « Notifications »** du profil : activation par appareil, liste des appareils, types
  d'événements.
- **Premiers événements** : fin, échec ou arrêt d'un calcul (`timetable_solver`) ; en mode client,
  notification locale affichée par l'onglet qui calcule (§4.5).
- **RGPD** : abonnements supprimés à la désactivation ou à la suppression d'un compte ;
  traitement à inscrire au registre (finalité, durée de conservation de la file d'envoi).
- **Tests** : unitaires sur la file et l'expéditeur (service de notification simulé, réponses
  201, 404, 410, 429) ; bout en bout sur Chrome (permission accordée par Playwright) ; réel sur
  iPhone avec la PWA installée.

**Réalisé, et écarts** (détail : architecture.md § 32.E) :

- **Une seule table**, `push_subscriptions`, hors ORM : les préférences sont celles de chaque
  appareil (`disabled_events`), pas une table `push_preference` ; pas de table `push_outbox` ni de
  processus d'envoi — un petit groupe de threads suffit aux volumes des personnels. La file en base
  viendra avec l'emploi du temps quotidien et les familles.
- **Routes dédiées** limitées au compte connecté, plutôt que le CRUD générique et des droits de
  groupe : un abonnement est un réglage de la personne.
- **Chiffrement et VAPID écrits avec `cryptography`**, sans `pywebpush` : vérifiés sur le vecteur de
  la RFC 8291.
- **Événements** : « calcul terminé », « calcul arrêté », « calcul en échec » (pas de score dans le
  message, pas de distinction de qui a arrêté le calcul) ; rien ne s'affiche si Skolastix est au
  premier plan. Bouton « Envoyer un essai ».
- **Non traité** : `pushsubscriptionchange` ; remise réelle à vérifier sur les appareils de
  référence (pas automatisable).

### Lot 4 — La grille horaire au toucher (tablette) — *fait le 23 décembre 2026*

Le glisser-déposer HTML5 natif est fait pour la souris : au doigt, il est absent ou peu fiable
selon les navigateurs, et il entre en conflit avec le défilement de la page.

- **Un mécanisme commun** de glisser-déposer par *pointer events* (événements unifiés souris,
  doigt, stylet), dans un composable (`usePointerDrag.ts`), qui remplace le HTML5 natif **partout**
  (`CourseCard`, `TimetableGrid`, `Sidebar`, `Many2ManyOrderedList`, `GenericList`) plutôt
  qu'une seconde implémentation réservée au toucher.
- **Au doigt** : appui long (~300 ms) pour saisir une carte, sinon le geste fait défiler ;
  défilement automatique près des bords ; aperçu de la carte sous le doigt, décalé pour rester
  visible.
- **Rien ne change à la souris** : le déplacement reste instantané (principe n° 3 d'AGENTS.md),
  la carte de chaleur d'aide au placement s'affiche pendant le geste.
- **Alternative sans glisser** (RGAA, et confort au doigt) : sélectionner une carte, puis toucher
  la case d'arrivée.
- **Moteur WASM sur la tablette** (calcul et aide au placement, en mode client) :
  - **mise en veille** : la protection commune à tous les appareils (« Hors lots », ci-dessus) ;
    à vérifier sur iPad et tablette Android, où quitter l'application suspend la page aussitôt ;
  - **mémoire** : Safari sur iPad borne la mémoire d'un onglet plus strictement qu'un ordinateur ;
    mesurer sur l'iPad de référence la taille de problème qui passe (un collège, une cité
    scolaire), et afficher un message clair si le moteur manque de mémoire, plutôt qu'un onglet
    qui se recharge.
- **Tests** : unitaires sur le composable ; Playwright avec écran tactile émulé (`hasTouch`) ;
  essai réel sur iPad et tablette Android.

**Réalisé, et écarts** (détail : architecture.md § 32.F) :

- **Pas de réécriture du glisser-déposer** : au lieu d'un composable *pointer events* qui
  remplacerait le HTML5 partout, un **pont tactile unique** (`utils/touchDragBridge.ts`, ~200 lignes)
  traduit l'appui long et le geste en événements HTML5. Aucun composant ne change, la souris non
  plus, et tout ce qui se glisse (grille, cours non placés, listes ordonnées, colonnes) en profite.
- **Pas d'alternative « toucher la carte puis la case »** : non nécessaire au doigt avec le pont ;
  l'alternative au clavier reste un reste de l'audit RGAA.
- **Moteur WASM sur la tablette** : la mise en veille est traitée (« Hors lots ») ; la mesure de la
  taille de problème qui passe sur l'iPad de référence et le message en cas de mémoire insuffisante
  restent à faire sur l'appareil réel.
- **Limite antérieure relevée** : le voile de chargement de l'aide au placement refuse le dépôt tant
  qu'il est affiché (souris comme doigt).

### Lot 5 — Consultation hors ligne (optionnel)

À n'engager que sur une demande réelle, et **après l'emploi du temps quotidien** (sinon on met en
cache un modèle annuel qui ne dit pas ce qui se passe mardi).

- Mettre en cache **quelques lectures ciblées** (« mon emploi du temps », semaine en cours et
  suivante) dans IndexedDB (la base de données du navigateur), à chaque consultation en ligne.
- Hors ligne : lecture seule, bandeau « Hors ligne — données du lundi 12 à 8 h 05 ».
- Purge à la déconnexion et à l'expiration de la session ; rien pour un compte partagé.

### Lot 6 — Guide utilisateur et clôture

- **Guide utilisateur** (`user_doc/`) : installer Skolastix sur iPhone, iPad, Android, ordinateur,
  version Windows comprise ; activer les notifications. Republié sur le site (`site/`).
- **Clôture** : conclusions durables reportées dans `spec.md` et `architecture.md`, ce document
  rejoint `specs/archive/`, AGENTS.md mis à jour.

## 6. Dépendances entre les lots

- Lot 1 → lot 2 : on ne propose pas d'installer une application inutilisable au doigt.
- Lot 2 → lot 3 : les notifications passent par le service worker.
- Lot 3 ne dépend pas du lot 4, et le lot 4 ne dépend pas du lot 3 : l'ordre retenu (notifications
  d'abord) sert d'abord les gestionnaires, qui attendent la fin de leurs calculs, avant les
  retouches sur tablette.
- Lot 5 dépend de l'emploi du temps quotidien (réflexion sur les années, §9, étapes 3 à 5).
- §4.4 : l'origine définitive doit être tranchée avant le lot 6 (communication large).

## 7. Ce qu'on ne fait pas, et pourquoi

- **Une application native** (Swift, Kotlin) : deux codes de plus à maintenir pour un gain faible ;
  la PWA couvre la consultation et les notifications.
- **La publication dans les magasins d'applications** (Play Store, App Store, Microsoft Store),
  écartée le 23 décembre 2026 : la PWA s'installe depuis le navigateur, sans magasin. Y publier
  demanderait d'emballer le site dans une petite application par magasin, avec un compte
  développeur, une relecture à chaque version et, pour Apple, des fonctions natives en plus (un
  site simplement emballé y est refusé).
- **L'édition hors ligne** : elle suppose de synchroniser des modifications concurrentes et de
  résoudre des conflits, alors que l'intégrité (jamais de chevauchement enregistré sur une
  ressource, AGENTS.md) ne peut être garantie que par le serveur, au moment de l'écriture.
- **Le cache des réponses de l'API** dans le service worker : données personnelles sur des
  appareils parfois partagés, droits relus à chaque requête (§18.M) ; le lot 5 se limite à des
  lectures ciblées, purgées à la déconnexion.
- **Une PWA par établissement** : voir le plan de montée en charge, §7.
- **Le calcul sur téléphone** : boutons masqués par choix d'usage (on ne construit pas un emploi du
  temps sur un téléphone), pas par limite technique. Le mode de calcul (navigateur ou serveur) reste
  un réglage d'instance, le même pour tous les appareils.
- **Les courriels et SMS** : d'autres canaux de la feuille de route (« Communication avec les
  acteurs »), qui pourront réutiliser les types d'événements et les préférences du lot 3.
- **Un score « PWA » de Lighthouse** comme critère : la catégorie a disparu de Lighthouse 12 ; on
  vérifie l'installabilité dans les outils de développement et sur de vrais appareils.

## 8. Décisions

Validées le 23 décembre 2026 (lot 0) :

1. **Usages par appareil** : le tableau du §3, tel quel.
2. **Origine définitive** : **reportée**, puisque les lots 1 à 4 n'en dépendent pas (§4.4). Elle
   se tranche avant le lot 6 (communication large) : installer depuis l'adresse du gestionnaire, ou
   attendre l'origine unique du plan de montée en charge (son lot 4).
3. **Appareils de référence** pour les tests réels : un iPhone (Safari), un iPad (Safari), une
   tablette Android (Chrome), en plus des ordinateurs habituels.
4. **Rangement des notifications** : dans le **socle** (`backend/app/core/notifications/`), les
   types d'événements déclarés par les modules (§4.5).
5. **Valeurs par défaut des notifications** : les trois événements du calcul sont
   **actifs par défaut** (ils ne concernent que celui qui a lancé le calcul, et rien n'arrive tant
   qu'il n'a pas activé les notifications sur un appareil) ; un **interrupteur d'instance** coupe
   tout le mécanisme ; désactivées d'office sur l'instance de démonstration ; dans la
   distribution Windows, seulement la notification locale de fin de calcul (pas de Web Push). Chaque nouveau type déclare sa valeur par défaut.
6. **Lot 5 (hors ligne)** : non engagé ; à réexaminer une fois l'emploi du temps quotidien livré.
