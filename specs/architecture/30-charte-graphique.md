[Architecture technique](../architecture.md) › § 30

## 30. Charte graphique : jetons, typographie, icônes

Mise en œuvre le 2026-12-23 des recommandations R1 à R6 de l'audit design
([audit_design_rgaa.md](../archive/audit_design_rgaa.md), § 1.4, maquettes avant/après comprises). Ce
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
- **Hauteur des champs** (2026-12-31) : `--control-height` (36 px), la même pour tous les champs
  d'une fiche — texte et nombre (`.form-input`), liste de choix (`.form-select`), relation
  (many2one), étiquettes (many2many_tags, même cadre : bordure `--color-border-control`, rayon
  `--radius-control`), durée (liste encadrée, et en lecture seule l'allure d'un champ désactivé).
  Les cellules de liste (`inline`) gardent leur rendu compact. La recherche d'un champ à
  étiquettes ne réserve aucune place tant qu'on n'y tape pas (60 px au focus) : elle ne passe plus
  à la ligne derrière une seule étiquette.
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
