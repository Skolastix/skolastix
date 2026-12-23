# Audit design et accessibilité (RGAA) de l'interface Skolastix

*Audit du 2026-12-23, branche `005-improve-ui`. **Archivé le 2026-12-23**, une fois les lots
traités : les règles durables sont dans [`architecture.md`](../architecture.md) (§ 30 charte et
ambiance, § 31 accessibilité et widgets), le comportement dans [`spec.md`](../spec.md) (« Champs de
saisie des fiches », § 16) ; les restes à faire sont dans [`roadmap.md`](../roadmap.md), § 10.
Maquettes et captures régénérables : `node specs/archive/audit_design_rgaa/capture.mjs`.*

## 0. Périmètre et méthode

**Ce qui est couvert.** Tout le frontend Vue, hors panneaux du visualiseur d'emploi du temps,
réservés à un chantier d'UX séparé :

- la coquille : menu latéral, barre supérieure, fil d'Ariane, notifications ;
- le tableau de bord ;
- la liste générique et le formulaire générique, qui portent à eux deux l'essentiel des écrans ;
- tous les widgets de champ ;
- les fenêtres modales et menus déroulants ;
- les pages de connexion ;
- les thèmes clair, sombre et strict.

**Comment.**

1. **Lecture du code.** Les fichiers lus sont `assets/main.css`, `App.vue`, `GenericForm.vue`,
   `GenericList*.vue`, et `components/widgets/*` avec tous les widgets.
2. **Parcours réel dans le navigateur**, sur la base de démo, aux tailles 1440×900 et 720×900, en
   thème clair et sombre. Écrans parcourus : Classes, Groupes, tableau de bord, connexion.
3. **Mesures par script** dans la page :
   - contraste de chaque texte visible, calculé avec la formule WCAG ;
   - noms accessibles des boutons et des champs ;
   - titres et régions de la page ;
   - ordre de tabulation et visibilité du focus.

**Ce n'est pas un audit RGAA de conformité au sens strict.** Un tel audit exige :

- un échantillon de pages fixé à l'avance ;
- les 106 critères évalués un par un ;
- des tests avec lecteurs d'écran (NVDA, JAWS, VoiceOver).

Ce document est un **pré-audit** : il repère les non-conformités systémiques, c'est-à-dire celles
qui touchent tous les écrans parce qu'elles vivent dans un composant partagé. Il ne calcule pas de
taux de conformité. On peut toutefois l'affirmer sans risque : le taux actuel est **faible**. Des
critères bloquants échouent sur 100 % des écrans : libellés de champs, titre de page, régions,
messages de statut, fenêtres modales.

**Pourquoi s'en soucier.** Skolastix vise des établissements publics et des collectivités. Leurs
applications métier entrent dans le champ de l'obligation d'accessibilité de l'article 47 de la
loi du 11 février 2005 (RGAA 4.1.2, niveau AA). Les acheteurs publics demandent de plus en plus
une déclaration d'accessibilité. Bonne nouvelle : l'architecture générique est ici un atout. Une
trentaine de composants corrigés rendent accessibles des centaines d'écrans.

---

## 1. Audit design

### 1.1 Le diagnostic en une phrase

L'impression de « dégradés de gris et de mauve partout » a une cause précise. L'interface repose
sur la palette **par défaut de Tailwind** (gris *slate* bleutés + indigo-500 `#6366F1`), appliquée
**sans hiérarchie** : le gris sert à la fois de fond, de carte et de champ, et l'indigo à tout ce
qui doit ressortir. Résultat : rien ne ressort vraiment, et l'ensemble a un air de « modèle SaaS
2021 ».

### 1.2 Constats détaillés

#### a) Une couleur d'accent banale, et surexploitée

- `#6366F1` est la couleur indigo par défaut de Tailwind, des gabarits shadcn et de milliers de
  tableaux de bord. Elle ne crée **aucune identité**.
- Elle sert en même temps, sur un même écran (fiche Classe) :
  - à l'élément de menu actif et à son groupe parent ;
  - aux titres de section (en MAJUSCULES, avec barre verticale) ;
  - à l'onglet actif ;
  - aux boutons « Actions », « Trier » et « Imprimer » (contour indigo) ;
  - au badge « 8 éléments sur 8 » et au badge de sélection ;
  - au lien « Ajouter une ligne… » et au bouton « Assistant » ;
  - au fond des étiquettes many2many ;
  - au focus des champs.

  Une couleur d'accent qui sert à tout ne signale plus rien. L'œil ne sait pas où est l'action
  principale.
- `rgba(99, 102, 241, …)` est **codé en dur 51 fois**, en dehors des variables. On compte en tout
  126 couleurs hexadécimales en dur dans les composants. Changer la charte demanderait aujourd'hui
  de modifier des dizaines de fichiers.
- Plusieurs variables utilisées **n'existent pas** : `--color-primary`, `--bg-hover`,
  `--bg-subtle`, `--color-danger` (par exemple `ImageField.vue`, `WebcamCaptureModal.vue`). Ces
  composants retombent sur des valeurs par défaut imprévisibles.

#### b) Du gris sur du gris : une hiérarchie des surfaces écrasée

| Surface | Couleur actuelle |
|---|---|
| Menu latéral | `--bg-surface` `#F1F5F9` |
| Carte de groupe du formulaire (« Identification ») | gris très clair |
| **Champ de saisie** | `--bg-surface` `#F1F5F9` (fond gris plein) |
| Bordure « discrète » | `#E2E8F0` : contraste **1,13:1** avec le fond des champs |

Un champ gris posé sur une carte gris clair, avec une bordure presque invisible, ne se repère pas
comme une zone de saisie. Le formulaire devient une suite de bandes grises. C'est aussi une
non-conformité RGAA 3.3 : la limite d'un champ doit contraster à 3:1 au moins.

Les gris *slate* tirent sur le bleu. `--border-color-strong` vaut `#97B0D4`, un gris franchement
bleu (le commentaire du code le donne à tort pour slate-500). Mêlés à l'indigo, ils produisent la
teinte « mauve délavé » ressentie.

#### c) Des effets datés, en partie morts

- **Effet de verre dépoli** : 17 `backdrop-filter: blur`, et une classe `.glass-morphism`
  redéfinie dans 11 composants. C'était une tendance de 2021 ; l'effet est coûteux au rendu et
  quasi invisible sur fond blanc.
- **Dégradés** :
  - bouton principal en dégradé indigo vers `#4F46E5`, avec halo coloré et soulèvement au survol ;
  - halos radiaux indigo et cyan en fond de `.app-container`.
- **Code mort dans `main.css`** : `.app-header`, avec un fond sombre `rgba(17,20,26,.85)`, ainsi
  que `.brand-name` (texte en dégradé blanc vers indigo) et `.brand-tagline` ne sont plus utilisés
  nulle part. Ce sont les restes d'une ancienne version à en-tête sombre.

#### d) Typographie

- **Police Outfit**, une géométrique « de titrage » aux formes rondes, employée à 11–13,5 px pour
  des données denses. Ses chiffres sont proportionnels, sans chasse fixe, et les colonnes de
  nombres ne s'alignent pas.
- **Incohérence de marque** : le site public et les logos (`branding/make_logos.py`) utilisent
  **Inter**, l'application Outfit.
- **Chargement depuis Google Fonts** (`@import` en tête de `main.css`). Cela pose deux problèmes :
  - **RGPD** : l'adresse IP de chaque utilisateur est envoyée à Google, ce que la CNIL et la
    jurisprudence européenne déconseillent, a fortiori pour un public scolaire ;
  - **version de bureau hors ligne** : la police ne se charge pas sans réseau, et l'interface
    retombe sur une police système.
- **Pas d'échelle typographique.** On relève une trentaine de tailles distinctes :
  - 13px ×93, 12px ×44, 11px ×28, 14px ×26 ;
  - 0,85rem ×21, 0,9rem ×14, 12,5px ×10, 10px ×10 ;
  - 9px ×3, 11,5px, 13,5px, 0,95rem…

  **44 déclarations sont sous 12 px** : étiquettes many2many (11 px), chevrons (9 px), badges
  d'onglet, menus.

#### e) Une iconographie hétéroclite

Trois systèmes cohabitent sur un même écran :

- des **icônes SVG au trait** soignées (`MenuIcon.vue`, menu latéral) ;
- des **emoji** : ☀️ (thème), 🗄️ (base de données), ⚙️ (réglages) dans la barre supérieure, 👉
  pour l'état vide, ✏️ 👁 📷 📥 🗑 🌳 dans les widgets. Les emoji s'affichent différemment selon le
  système (Windows, macOS, Linux), ignorent la couleur du thème et sont lus à voix haute par les
  lecteurs d'écran (« armoire à dossiers »…) ;
- des **glyphes Unicode** en guise d'icônes : ▼ ▲ ▶ × ✕ ✓ ⋮ Ø « ‹ › ».

#### f) Formes et finitions

- **Rayons incohérents.** Les variables prévoient 2, 4, 6 et 10 px, mais le code impose aussi 12 px
  (modale), 14 px, 20 px, 34 px et 9999 px. Le thème strict met tout à 0.
- **Défauts visibles** :
  - pied de liste où « par page » passe sur deux lignes ;
  - barre d'outils de liste aux icônes minuscules, entre boutons contourés indigo et corbeille
    rouge ;
  - bouton de suppression d'étiquette de **7×16 px** ;
  - interrupteur au rond gris foncé sur fond blanc.
- **Thème sombre** : l'indigo n'y est pas réajusté. Les textes d'accent tombent à **2,3:1** sur
  fond sombre (13 occurrences sur la fiche Groupe). Le sélecteur de couleur, lui, a été dessiné
  pour fond sombre : son champ hexadécimal est quasi noir `rgba(10,12,16,.6)` même en thème clair.

### 1.3 Ce qui est bien et qu'il faut garder

- L'**ossature** est saine :
  - variables CSS déjà en place (1 313 `var(--…)`) ;
  - trois thèmes ;
  - menu latéral repliable ;
  - fil d'Ariane ;
  - disposition liste + fiche à la Odoo, efficace pour un utilisateur aguerri.
- Les **icônes du menu** et la **frise d'avancement** du tableau de bord sont réussies : c'est le
  bon niveau de sobriété.
- Les **listes déroulantes** sont positionnées par Floating UI, la **page de connexion** est
  propre et sobre, et le titre « Connexion » y est un vrai `<h1>`.

### 1.4 Recommandations design

> **Mis en œuvre le 2026-12-23** : les règles durables sont fixées dans
> [architecture.md § 30](../architecture.md). Trois écarts assumés par rapport au texte ci-dessous :
> - pour les icônes (R5), le jeu existant de `MenuIcon.vue` a été étendu et généralisé en
>   `BaseIcon.vue`, plutôt que d'ajouter la dépendance `lucide-vue-next` ;
> - pour la règle stylelint (R1), un test Vitest (`designTokens.test.ts`) la remplace, sans nouvel
>   outil ;
> - l'interrupteur des booléens est conservé (restylé, focus visible), alors que la maquette R3
>   montrait une case à cocher : ce choix relève du widget (§ 3.6, lot 7).
>
> Hors du frontend, le site public (`site/`), les logos (`branding/`), les icônes de la version
> de bureau, la vidéo de démo et les captures de `user_doc/` ont suivi le même jour (lot 2 bis).

**À propos des maquettes.** Chaque recommandation est illustrée par une maquette avant/après.

- **« Avant »** reprend les valeurs réelles relevées le 2026-12-23 dans `main.css`, dans les
  composants et dans le navigateur : couleurs, tailles, rayons, police Outfit.
- **« Après »** applique la proposition. Les maquettes « après » sont **cumulatives** : R3 inclut
  la palette de R2, R4 la typographie, etc. R1 fait exception, puisque c'est un changement
  invisible.
- Les pastilles numérotées renvoient aux notes sous chaque panneau.

Les sources sont versionnées dans [`audit_design_rgaa/`](audit_design_rgaa/) : `maquettes.html`
(chapitre 1), `maquettes-rgaa.html` (chapitre 2) et `maquettes-widgets.html` (chapitre 3), avec un
gabarit commun `maquettes-commun.css`. Pour retoucher une maquette, on modifie sa page, puis on
régénère les images depuis la racine du dépôt (une page peut être nommée en argument) :

```bash
node specs/audit_design_rgaa/capture.mjs
```

#### R1 — Des jetons de couleur à deux niveaux (prérequis à tout le reste)

Il s'agit de séparer :

- des **primitives**, la palette brute (`--gray-50 … --gray-950`, `--brand-50 … --brand-900`) ;
- des **jetons sémantiques**, les seuls autorisés dans les composants.

```css
--color-bg-canvas        /* fond de page */
--color-bg-subtle        /* menu latéral, en-têtes de tableau */
--color-surface          /* cartes, champs */
--color-surface-raised   /* menus, modales (avec ombre) */
--color-border-subtle    /* séparateurs décoratifs */
--color-border-control   /* bordure de champ : ≥ 3:1 (RGAA 3.3) */
--color-text / -secondary / -muted   /* tous ≥ 4.5:1 sur canvas ET subtle */
--color-accent / -hover / -subtle-bg / -on-accent
--color-focus-ring       /* ≥ 3:1, utilisé par :focus-visible partout */
--color-{success,warning,danger,info}-{fg,bg,border}
```

Pour verrouiller ces règles, une règle stylelint (`color-no-hex` et
`declaration-property-value-disallowed-list` sur `rgba(`) **interdira toute couleur en dur hors
du fichier de jetons**. On corrige aussi les quatre variables inexistantes.

![R1, avant/après : sept recettes d'« indigo pâle » codées en dur (12 opacités relevées dans le code, dont un bleu étranger et une variable inexistante), remplacées par trois jetons sémantiques définis dans un seul fichier](audit_design_rgaa/r1.png)

#### R2 — Une nouvelle palette : des neutres vrais et une couleur de marque distinctive

1. **Neutres** : passer des *slate* bleutés à des gris neutres (gamme *zinc* ou *neutral*). C'est
   ce qui fera disparaître l'effet mauve.
2. **Accent** : quatre pistes, toutes mesurées pour du texte de 14 px sur blanc et sur `#F4F4F5`.

   | Piste | Accent | Sur blanc | Sur `#F4F4F5` | Écart avec le rouge d'erreur | Ton |
   |---|---|---|---|---|---|
   | **A. Sarcelle** (retenue) | `#0F766E` (survol `#115E59`) | 5,5:1 | 5,0:1 | 175° | Calme, « éducation », hors de la famille des bleus |
   | B. Bleu encre | `#1D4ED8` | 6,7:1 | 6,1:1 | 136° | Institutionnel, classique |
   | C. Indigo assumé, plus profond | `#4F46E5` | 6,3:1 | 5,7:1 | 117° | Continuité avec l'existant |
   | D. Framboise (rouge SIECLE) | `#B13660` (survol `#9D3055`) | 5,9:1 | 5,4:1 | **20°** | Couleur de l'interface SIECLE, familière des personnels |

   En thème sombre, l'accent s'éclaircit : `#2DD4BF` (A), `#93C5FD` (B), `#A5B4FC` (C) ou `#F48FB1`
   (D), tous au-dessus de 7,9:1 sur `#18181B`.

   L'« écart avec le rouge d'erreur » est la distance de teinte, sur le cercle des couleurs, avec
   le rouge des actions destructrices (`#B91C1C`). Plus elle est faible, plus l'action principale
   risque d'être lue comme une suppression.
3. **Usage de l'accent, réservé** à :
   - l'action principale (un seul bouton plein par zone) ;
   - la sélection (ligne, menu, onglet) ;
   - les liens ;
   - le focus.

   Les **titres de section passent en gris foncé**, sans majuscules ni barre colorée : une
   hiérarchie par la graisse et la taille, pas par la couleur.
4. **Couleurs d'état** : vert `#15803D`, ambre `#B45309`, rouge `#B91C1C`, toutes au-dessus de 5:1
   en texte. Chaque état se décline en trois tons (texte, fond pâle, bordure).

Une fois R1 fait, la palette n'est plus qu'un fichier : on pourra comparer les quatre pistes sur de
vraies captures avant de choisir.

**Pourquoi écarter les bleus : le cas du DSFR.** Deux voies sont fermées.

- **Se caler sur le DSFR n'est pas possible.** Le Système de design de l'État, avec le bleu France
  `#000091`, la police Marianne et le bloc-marque, est réservé aux services et opérateurs de l'État,
  sur des sites en `.gouv.fr`. Le dépôt officiel l'écrit en toutes lettres : il « ne doit pas être
  utilisé par des entités extérieures à l'administration ». Sources :
  [README du dépôt](https://github.com/GouvernementFR/dsfr) et
  [modalités d'utilisation](https://github.com/GouvernementFR/dsfr/blob/main/doc/legal/cgu.md),
  art. 4, 7, 14 et 20.
  - Skolastix, projet indépendant installé dans des collectivités et des EPLE, n'entre pas dans
    ce périmètre. Pour les collectivités et les EPLE, c'est une déduction des textes, pas une
    mention explicite.
  - Marianne est exclue de la licence Etalab et relève de conditions propres à la marque de
    l'État.
- **S'en approcher est risqué.** Les textes ne protègent pas une couleur prise isolément. Mais ils
  visent toute utilisation qui créerait une confusion avec un service public (art. 8 et 18, renvoi
  à l'article 433-13 du code pénal). Un bleu institutionnel, qu'il s'agisse de la piste B ou d'un
  bleu proche du bleu France, rapprocherait Skolastix de l'apparence d'un service de l'État, sans
  le droit d'en adopter la charte.

**Recommandation, retenue : piste A, sarcelle.** Elle sort franchement de la famille des bleus, donc de
toute ambiguïté avec l'État. Elle reste sérieuse et calme pour un outil d'établissement, passe les
seuils RGAA en clair comme en sombre, et se distingue des couleurs par défaut des cartes de cours
(bleues). La piste C, l'indigo, reste proche de l'indigo par défaut de Tailwind qu'on cherche à
quitter.

**Le cas de la piste D, framboise.** Cette couleur est relevée dans le *Guide utilisateur SIECLE
Vie de l'établissement* (version 24.4.0, octobre 2024). Ce n'est pas seulement celle de ses
titres : c'est surtout `#B13660` qui domine les captures d'écran de l'application elle-même
(onglets, barres de section, boutons « Téléverser », encadrés d'information), avec une variante
foncée `#9D3055`. Elle passe les seuils RGAA, mais elle a deux défauts :

- **Elle se confond avec le rouge d'erreur.** Elle n'en est qu'à 20° de teinte, contre 117° à 175°
  pour les autres pistes. Un bouton « Enregistrer » framboise ressemble à un bouton « Supprimer » :
  il faudrait déplacer le rouge d'erreur, ou le doubler systématiquement d'une icône et d'un
  libellé explicite.
- **Elle renvoie à une application du ministère.** Ce n'est pas un élément du DSFR, mais on
  retrouve, en plus faible, le risque de confusion évoqué plus haut. La familiarité recherchée
  peut être lue comme une affiliation à SIECLE.

![Planche de choix : les pistes A (sarcelle), B (bleu encre), C (indigo) et D (framboise SIECLE) appliquées aux mêmes écrans, en thème clair et en thème sombre, avec leurs contrastes mesurés, l'écart de teinte avec le rouge d'erreur et un bouton « Enregistrer » à côté d'un bouton « Supprimer »](audit_design_rgaa/pistes.png)

**Décision (2026-12-23) : piste A, sarcelle, retenue.** Accent `#0F766E` (survol `#115E59`, fond de
sélection `#E3F1EF`), accent sombre `#2DD4BF`. Les pistes B, C et D sont écartées. Les maquettes
« après » de R2 à R6 sont déjà dessinées avec cette piste.

![R2, avant/après sur la fiche Classe : menu, onglet, titres, boutons et liens tous en indigo sur des gris bleutés, puis des gris neutres où l'accent sarcelle ne marque que l'élément actif, l'onglet courant, le lien et le bouton « Enregistrer » ; en bas, les quatre pistes d'accent A, B, C et D avec leur contraste](audit_design_rgaa/r2.png)

#### R3 — Des surfaces lisibles

- **Fond de page blanc**, menu latéral en gris très pâle (`#FAFAFA`) séparé par une bordure.
- **Champs blancs avec une vraie bordure**, d'environ `#8A8A93` (3,4:1). Les groupes du formulaire
  ne sont plus des cartes grises, mais de simples sections séparées par un titre et un espacement.
- **Une ombre réservée** aux éléments flottants (menus, modales, notifications).
- On **supprime** le verre dépoli, les dégradés, les halos et le soulèvement au survol, ainsi que
  le code mort de `main.css` (§1.2 c). Le bouton principal devient un aplat d'accent.

![R3, avant/après sur le corps de la fiche Classe : des champs gris dans des cartes du même gris, avec un focus à peine visible, puis des champs blancs bien bordés, des sections séparées par un filet et un anneau de focus net](audit_design_rgaa/r3.png)

#### R4 — La typographie

- **Inter**, alignée sur le site et les logos, **hébergée localement** : un fichier woff2 variable
  dans `frontend/public/fonts/`, sans aucun appel à Google.
- **Chiffres à chasse fixe** dans les listes, compteurs et colonnes d'heures :
  `font-variant-numeric: tabular-nums`.
- **Une échelle de six jetons** : `--text-xs: 12px`, `--text-sm: 13px`, `--text-md: 14px`,
  `--text-lg: 16px`, `--text-xl: 20px`, `--text-2xl: 24px`. On interdit toute taille sous 12 px.

![R4, avant/après sur une liste d'enseignants : en Outfit, les nombres ne s'alignent pas, et l'on compte une trentaine de tailles de police ; en Inter, les chiffres à chasse fixe s'alignent à droite, sur une échelle de six tailles](audit_design_rgaa/r4.png)

#### R5 — Une seule bibliothèque d'icônes

[Lucide](https://lucide.dev) (licence ISC) est la candidate naturelle : son style au trait de
24 px est celui de `MenuIcon.vue`, et `lucide-vue-next` charge uniquement les icônes importées. On
remplace **tous les emoji et glyphes** utilisés comme icônes : ☀️ 🗄️ ⚙️ 👉 ✏️ 👁 📷 📥 🗑 🌳 ▼ ▲ ▶ × ✕
✓ ⋮ Ø « ‹ ›. Chaque icône décorative reçoit `aria-hidden="true"` ; chaque bouton qui n'affiche
qu'une icône reçoit un `aria-label`.

![R5, avant/après sur la barre supérieure et les widgets : emoji et glyphes, lus « armoire à dossiers » ou « triangle noir » par les lecteurs d'écran, remplacés par des icônes au trait de la même famille que le menu, aux noms accessibles explicites](audit_design_rgaa/r5.png)

#### R6 — Les formes et la densité

- **Trois rayons seulement** : 4 px pour les champs et boutons, 8 px pour les cartes et menus,
  9999 px pour les pastilles. Le thème strict garde 0.
- **Une grille d'espacement de 4 px**, déjà présente dans les variables : il faut l'appliquer
  partout.
- **Des cibles cliquables de 24×24 px au moins** : croix d'étiquette, chevrons, icônes de barre
  d'outils. C'est une bonne pratique WCAG 2.2.

![R6, avant/après : des étiquettes many2many de 11 px dont la croix mesure 7×16 px, puis de 13 px avec un bouton de retrait de 24×24 px ; un pied de liste qui passe sur deux lignes, puis tient sur une seule ; une dizaine de rayons d'angle, puis trois](audit_design_rgaa/r6.png)

---

## 2. Audit RGAA, thématique par thématique

> **Mis en œuvre le 2026-12-23** (lots 1, 4, 6 et 8, détail au § 4 ; mécanismes dans
> [architecture.md § 31](../architecture.md)). Restent : redimensionner et déplacer une colonne de
> liste au clavier, les champs inactifs à `opacity: .55` (§ 3.12), et l'audit de conformité au sens
> strict, avec lecteurs d'écran. Les constats ci-dessous décrivent l'état au moment de l'audit.

**Maquettes.** Chaque recommandation de ce chapitre est illustrée par une maquette avant/après,
sources dans [`audit_design_rgaa/maquettes-rgaa.html`](audit_design_rgaa/maquettes-rgaa.html).
« Avant » montre le comportement **actuel**, dessiné avec la charte de la refonte (R1 à R6) ;
deux figures, marquées « audit du 23/12 », comparent l'état de l'audit à l'état corrigé. Ce qui ne
se voit pas à l'écran est expliqué par des repères : le cartouche au haut-parleur reproduit ce
qu'annonce un lecteur d'écran, les touches indiquent l'usage au clavier, les pointillés rouges
montrent où le focus arrive à tort.

Légende : 🔴 non conforme sur tous les écrans (composant partagé) · 🟠 non conforme localement ou
fragile · 🟢 conforme d'après les tests · ⚪ non applicable ou non testé.

| # | Thématique | État | Constats principaux |
|---|---|---|---|
| 1 | Images | 🟠 | Emoji décoratifs restitués (🗄️ « armoire à dossiers ») ; SVG des boutons sans `aria-hidden` ; photo d'élève avec `alt=""` (`ImageField.vue:11`) alors que c'est une information. 🟢 Le graphique en anneau du tableau de bord a `role="img"` et `aria-label`. |
| 2 | Cadres | ⚪ | — |
| 3 | Couleurs | 🔴 | Voir §2.1. Contrastes de texte insuffisants (indigo, gris secondaire, astérisque d'obligation, champs inactifs à `opacity:.55`, thème sombre) ; limites des champs à 1,13:1 ; onglet actif signalé par la seule couleur. |
| 4 | Multimédia | ⚪ | Capture par webcam : sans objet. |
| 5 | Tableaux | 🟠 | `<table>` avec `<th>` : 🟢. Mais en-têtes vides (colonnes de cases et d'actions), pas de `scope`, tri sans `aria-sort`. |
| 6 | Liens | 🟠 | Liens « Ouvrir » répétés au tableau de bord, peu explicites hors contexte (rattacher l'intitulé de la ligne par `aria-describedby`). |
| 7 | Scripts | 🔴 | Voir §2.2. Composants maison sans rôle ni état ARIA ; actions à la souris seulement ; aucun message de statut restitué. |
| 8 | Éléments obligatoires | 🔴 | 🟢 `lang="fr"` et doctype. 🔴 Le titre de page vaut toujours « Skolastix » (critère 8.6) : il devrait suivre l'écran, par exemple « 6A — Classes — Skolastix ». |
| 9 | Structuration | 🔴 | **Aucune région** (`header`, `nav`, `main`) dans l'application. **Pas de `<h1>`** : la fiche commence à `<h3>` (nom de l'enregistrement), les groupes sont en `<h4>`. Le menu n'est pas une liste. |
| 10 | Présentation | 🔴 | Voir §2.3. Focus invisible ou très faible sur plusieurs composants ; pas d'adaptation à 200 % (720 px de large) ; aide qui ne s'ouvre qu'au survol. |
| 11 | Formulaires | 🔴 | Voir §2.4. **Aucun libellé associé à son champ** ; obligation signalée par un « * » rouge seul ; erreurs par notification éphémère, sans lien avec le champ. |
| 12 | Navigation | 🔴 | 🟢 Menu + fil d'Ariane (deux systèmes de navigation). 🔴 Pas de lien d'évitement ; pas de régions ; ordre de tabulation perturbé (listes déroulantes restées ouvertes, menus téléportés inatteignables). |
| 13 | Consultation | 🟠 | Animations sans `prefers-reduced-motion` ; accessibilité des exports PDF et des impressions non vérifiée ; expiration de session à vérifier (critère 13.1). |

### 2.1 Contrastes mesurés (thème clair, fiche Classe)

| Élément | Couleurs | Ratio | Exigé |
|---|---|---|---|
| Sous-menu (« Liste », « Vœux », « Périodes »…) | `#64748B` sur `#E9EBED` | **3,99** | 4,5 |
| Menu actif « Classes » | `#6366F1` sur `#E9EFF6` | **3,87** | 4,5 |
| « Ressources », « Actions », titres de groupe | `#6366F1` sur `#F1F5F9` | **4,08** | 4,5 |
| « Ajouter une ligne… », « Assistant », onglet actif | `#6366F1` sur blanc ou presque | 4,27–4,47 | 4,5 |
| Badge « 8 éléments sur 8 » | `#6366F1` sur `#DBDFF7` | **3,40** | 4,5 |
| Badge de sélection « ✓ 1 » | `#6366F1` sur `#CDD1F7` | **3,00** | 4,5 |
| Astérisque d'obligation | `#EF4444` sur `#F1F5F9` | **3,44** | 4,5 |
| Chevrons ▼ des listes déroulantes (9 px) | `#64748B` sur `#F1F5F9`, avec opacité | **1,35** | 3 (composant) |
| Séparateur du fil d'Ariane | — | 1,94 | décoratif, toléré |
| Limite d'un champ | `#E2E8F0` sur `#F1F5F9` | **1,13** | 3 (composant) |
| **Thème sombre** : textes d'accent | `#6366F1` sur `#1E293B` | **2,32** | 4,5 |

Tout se corrige d'un coup par les jetons de la recommandation R2, sans retoucher les composants un
par un.

> **Corrigé le 2026-12-23** par la refonte (lot 2) : aucun texte sous le seuil n'a été relevé
> depuis, en thème clair comme en thème sombre.

![2.1, avant/après : les éléments relevés à l'audit avec leurs couleurs d'alors (de 1,13:1 à 4,08:1) puis avec les jetons actuels (de 3,42:1 pour la bordure de champ à 17,7:1)](audit_design_rgaa/rgaa-21-contrastes.png)

### 2.2 Scripts et composants interactifs (thématique 7)

**Messages de statut (critère 7.5).** Toutes les notifications (`App.vue:181`) apparaissent sans
`aria-live` : succès d'enregistrement, erreurs de validation, échecs serveur. Un utilisateur de
lecteur d'écran n'est **jamais informé** du résultat de ses actions. Le seul `aria-live` de
l'application est dans le panneau de l'assistant.

![Messages de statut, avant/après : la même notification d'erreur, muette pour un lecteur d'écran, puis annoncée grâce à role="alert" et doublée d'une icône](audit_design_rgaa/rgaa-22-statut.png)

**Fenêtres modales** (`BaseModal.vue`, `ConfirmModal.vue`) :

- pas de `role="dialog"` ni d'`aria-modal`, et pas d'`aria-labelledby` vers le titre ;
- **pas de touche Échap**, pas de focus placé à l'ouverture, pas de piège à focus, pas de retour
  du focus au bouton d'origine à la fermeture ;
- un bouton de fermeture `×` sans nom accessible.

Comme toutes les popins passent par ce composant (assistants, filtres, exports, confirmations),
**une correction au même endroit les règle toutes**.

![Fenêtres modales, avant/après : le focus s'échappe dans la liste masquée et Échap est sans effet, puis le dialogue nommé garde le focus et se ferme avec Échap](audit_design_rgaa/rgaa-22-modale.png)

**Menus déroulants** (`DropdownMenuButton.vue`, utilisé notamment par le menu « Actions ») :

- `role="menu"` est déclaré, mais sans le comportement attendu : pas d'`aria-expanded`, pas de
  flèches, pas d'Échap, pas de déplacement du focus ;
- le panneau est téléporté en fin de `<body>`, donc Tab ne l'atteint jamais après l'ouverture.

![Menus déroulants, avant/après : le menu Actions inatteignable au clavier, puis parcouru aux flèches, fermé par Échap et annoncé comme menu](audit_design_rgaa/rgaa-22-menu.png)

**Actions à la souris seulement (critère 7.3) :**

| Action | Composant | Effet |
|---|---|---|
| **Choisir une couleur** | `ColorSwatchPicker.vue` : déclencheur en `<div @click>` | **Impossible au clavier** (vérifié dans le navigateur : l'élément est absent de l'ordre de tabulation) |
| Ouvrir ou sélectionner une ligne de liste | `GenericListRow.vue` : `<tr @click>` sans `tabindex` | Bloquant : la fiche est inaccessible au clavier depuis une liste |
| Cocher une ligne | la case a `pointer-events:none` et aucun `@change` | Au clavier, Espace coche la case mais la sélection ne suit pas : état incohérent |
| Trier une colonne | `<div @click>` | Impossible |
| Retirer une étiquette many2many | `<span @mousedown>×` | Impossible, sauf Retour arrière sur la dernière |
| Vider un many2one | `<span @mousedown>×` | Impossible |
| Libellés « Oui » / « Non » de l'interrupteur | `<span @click>` | Contourné : la case cachée reste atteignable |
| Ouvrir l'aide « ? » | `<span>` au survol | Impossible |
| « Ajouter une ligne… », redimensionner ou déplacer une colonne | `<tr @click>`, `mousedown` | Impossible |

![Liste générique, avant/après : lignes et tri à la souris seulement et case désynchronisée, puis ligne focusable ouverte par Entrée, sélection par Espace et tri annoncé](audit_design_rgaa/rgaa-22-liste.png)

**Rôles et états absents (critère 7.1)** :

- **listes de choix** : `role="combobox"`, `listbox`, `option`, `aria-expanded`,
  `aria-activedescendant`, `aria-selected` ;
- **onglets** : `tablist`, `tab`, `tabpanel`, `aria-selected` ;
- **interrupteur** : `role="switch"` ;
- **groupes du formulaire** : ni `fieldset`/`legend` ni `role="group"`.

![Onglets, avant/après : de simples boutons dont l'état n'est signalé que par la couleur, puis un groupe d'onglets parcouru aux flèches et annoncé « sélectionné, 1 sur 4 »](audit_design_rgaa/rgaa-22-onglets.png)

### 2.3 Présentation (thématique 10)

**Focus visible (critère 10.7).**

- 🟢 Les boutons gardent l'anneau natif du navigateur.
- 🔴 L'interrupteur cache sa case (`width:0; height:0; opacity:0`) sans styliser le curseur au
  focus : **le focus devient invisible** (vérifié : il y passe entre « Établissement » et
  « Professeur principal » sans rien montrer).
- 🟠 19 `outline: none` remplacent l'anneau par une ombre indigo à 15–20 % d'opacité, de 1,3:1
  environ, parfois accompagnée d'un changement de couleur de bordure de 1 px. C'est trop faible.

Le correctif est une règle globale :

```css
:focus-visible {
  outline: 2px solid var(--color-focus-ring);
  outline-offset: 2px;
}
```

On retire ensuite tous les `outline: none`.

> **Corrigé en grande partie le 2026-12-23** par l'anneau global de la refonte ; restent les
> `outline: none` cités ci-dessus (lot 1).

![Focus visible, avant/après : une ombre à peine perceptible et un interrupteur sans focus visible à l'audit, puis l'anneau plein de 2 px sur les deux](audit_design_rgaa/rgaa-23-focus.png)

**Adaptation au zoom (critères 10.4 et 10.11).** À 720 px de large, soit un zoom de 200 % sur un
écran de 1440 px :

- la barre supérieure coupe le menu utilisateur ;
- les champs se tronquent (« 6A » devient « 6A( »), et le contenu déborde hors de l'écran sans
  barre de défilement, car `body { overflow: hidden; height: 100vh }` ;
- le menu latéral reste déplié et mange un tiers de la largeur.

Il faut au moins :

- replier le menu automatiquement sous 1024 px ;
- passer le formulaire sur une colonne (paires libellé/champ empilées) ;
- autoriser le défilement vertical du panneau de fiche.

![Zoom à 200 %, avant/après à l'échelle 1/2 : menu trop large, champs tronqués et contenu coupé, puis menu replié en icônes et formulaire sur une colonne qui défile](audit_design_rgaa/rgaa-23-zoom.png)

**Contenus au survol (critère 10.13).** L'infobulle « ? » ne s'ouvre qu'au survol et ne
s'atteint pas au clavier. Les nombreux `title` (90 occurrences) n'apparaissent ni au clavier ni
sur écran tactile.

![Contenus au survol, avant/après : une aide « ? » réservée à la souris, puis un bouton focusable qui ouvre l'aide au focus et la relie au champ](audit_design_rgaa/rgaa-23-survol.png)

### 2.4 Formulaires (thématique 11) : le point le plus grave

**Libellés (critère 11.1).**

- `FormLayoutGrid` émet `<label for="code">`, mais **aucun champ ne porte l'`id` correspondant**
  (`GenericForm.vue:1338`). Mesure faite sur la fiche Classe : **0 champ nommé sur 23**.
- Un lecteur d'écran annonce donc « zone d'édition » sans dire laquelle, et cliquer sur le
  libellé ne place pas le curseur.

La correction est simple et centrale :

- générer un `id` unique par champ (`field-${formUid}-${key}`) ;
- le transmettre aux champs natifs ;
- le transmettre aussi à chaque widget, par une prop `inputId` du contrat de widget
  (`widgets/registry.ts`).

**Ce qui reste hors libellé.** Le badge « ✏️ Modifié » et l'infobulle vivent aujourd'hui dans le
`<label>` : ils en sortent, ou deviennent un `aria-describedby`.

**Champs obligatoires (critère 11.10).**

- Le « * » rouge seul ne suffit pas : il faut une mention « * champ obligatoire » en tête de
  formulaire, et `aria-required` sur les widgets maison.
- `SearchableSelect` et `SearchableMultiSelect` **reçoivent la prop `required` mais l'ignorent**.

![Libellés, avant/après : un champ annoncé « zone d'édition » sans nom et un astérisque inexpliqué, puis un champ relié à son libellé, annoncé « obligatoire », et une légende de l'astérisque](audit_design_rgaa/rgaa-24-libelles.png)

**Erreurs (critères 11.10 et 11.11).**

- L'erreur s'affiche par une notification qui disparaît, loin du champ.
- Il faudrait un message sous le champ, relié par `aria-describedby`, plus
  `aria-invalid="true"` et le focus envoyé sur le premier champ fautif.

![Erreurs de saisie, avant/après : une notification éphémère loin du champ, puis un message sous le champ, une bordure d'erreur, le focus envoyé sur le champ et l'erreur annoncée](audit_design_rgaa/rgaa-24-erreurs.png)

**Champs des listes.** Les cases à cocher des lignes, la case « tout sélectionner », les cellules
éditées en ligne et le `<select>` d'ajout de `Many2ManyOrderedList` n'ont **aucun nom
accessible**.

---

### 2.5 Structure de page (thématiques 6, 8, 9 et 12)

Les constats de structure du tableau ci-dessus se corrigent ensemble, dans la coquille
(`App.vue`, `NotebooksTree.vue`) et le formulaire générique :

- un **titre de page** par écran, par exemple « 6A — Classes — Skolastix » (critère 8.6) ;
- des **régions** `header`, `nav` et `main`, et un **`<h1>`** par écran (thématique 9). Mis en
  œuvre : le `<h1>` est le nom de l'écran (dernier élément du fil d'Ariane), la fiche ouverte un
  `<h2>`, ses groupes des `<h3>` — une hiérarchie stable même quand aucune fiche n'est ouverte ;
- un **lien d'évitement** « Aller au contenu », visible au premier <kbd>Tab</kbd> (critère 12.7) ;
- des **liens explicites** : les « Ouvrir » du tableau de bord sont rattachés à l'intitulé de leur
  ligne (critère 6.1).

![Structure de page, avant/après : titre d'onglet identique partout, aucune région, titres h3 et h4 et liens « Ouvrir » ambigus, puis titre par écran, lien d'évitement, régions, h1 et h2, liens nommés](audit_design_rgaa/rgaa-25-structure.png)

## 3. Revue des widgets génériques, un par un

**Maquettes.** Chaque widget est illustré par une maquette avant/après, sources dans
[`audit_design_rgaa/maquettes-widgets.html`](audit_design_rgaa/maquettes-widgets.html), selon les
mêmes conventions qu'au chapitre 2 : « avant » montre le widget tel qu'il est aujourd'hui, avec la
charte de la refonte.

> **Consigne d'implémentation : le texte prime sur la maquette.** Les maquettes illustrent une
> intention ; elles simplifient et ne sont pas un rendu à reproduire au pixel près. Quand une
> recommandation désigne un composant existant (`GenericListModal`, `GenericList`,
> `ListPreviewField`, `BaseModal`, `SearchableSelect`…), on **réutilise ce composant**, au besoin
> étendu par une option, et l'écran obtenu est celui de ce composant, même s'il diffère de la
> maquette. On ne réimplémente jamais un composant parallèle pour coller à une maquette.

> **Mis en œuvre le 2026-12-23** (lots 5 et 7, détail au § 4 et au § 3.14 ; mécanismes dans
> `architecture.md` § 31.E, comportement dans `spec.md`, « Champs de saisie des fiches »).
> Choix faits à l'implémentation :
> - « Rechercher plus… » est `GenericListModal`, étendu d'un mode sélection ; une ressource sans
>   écran à elle n'y montre que la colonne « Nom » ;
> - la fiche liée s'ouvre en fenêtre par défaut ; `openTarget: 'current'` mène à l'écran de la
>   ressource (valeurs reprises de l'attribut `target` des actions d'Odoo ; le many2one d'Odoo,
>   lui, n'a que `no_open` et navigue par défaut) ;
> - « Créer « xxx » » n'apparaît que pour un modèle dont le seul champ obligatoire est un texte ;
> - les libellés hors liste viennent du point d'accès `display_name` existant : aucun changement de
>   l'API générique ; seul ajout serveur, `GET /api/ui/access` (droits par ressource) ;
> - l'heure hors bornes (`clock_time`, cellules de l'assistant de grille) est refusée par le
>   serveur, qui recalcule lui-même les bornes ;
> - la palette compte 12 teintes foncées, toutes lisibles sous un texte blanc.

Pour chaque widget : ce qu'il fait, ce qui manque par rapport à Odoo (référence naturelle, puisque
l'architecture s'en inspire), puis le clavier, l'ARIA et le visuel.

### 3.1 Many2many : `SearchableMultiSelect.vue` (priorité n° 1)

**Ce qu'il fait aujourd'hui** (observé sur le champ « Parties de classe » d'un groupe) :

- les valeurs sont des étiquettes indigo pâle de 11 px, avec une croix de 7×16 px ;
- un clic ouvre une liste **pleine largeur** de **toutes** les options, les options déjà choisies
  restant visibles avec une coche ✓ ;
- la saisie filtre la liste côté navigateur ;
- un clic sur une option **coche ou décoche** sans fermer la liste ;
- Retour arrière retire la dernière étiquette.

**Écarts avec le `many2many_tags` d'Odoo.**

| Fonction | Odoo | Skolastix |
|---|---|---|
| Liste proposée | ~8 résultats, **déjà choisis exclus**, recherche serveur | Toutes les options préchargées (ou 50 au plus en source dynamique), filtre côté client |
| « Rechercher plus… » | Ouvre une fenêtre de liste avec recherche, filtres, regroupement et sélection multiple | **Absent** : avec 800 élèves ou 60 enseignants, on fait défiler |
| Création à la volée | « Créer « xxx » » et « Créer et modifier… » | **Absent** |
| Étiquettes | Couleur propre (champ `color`), clic pour ouvrir la fiche liée (option) | Toutes identiques, sans lien |
| Recherche | Insensible à la casse et aux accents (`ilike` + `unaccent`) | Casse ignorée, **accents non** : « eleve » ne trouve pas « Élève » |
| Valeur absente des options | Toujours affichée (le `display_name` vient du serveur) | **Masquée silencieusement** (`selectedOptions` filtre ce qui n'est pas dans `options`) : risque de croire un champ vide |
| Modes par élément | — | 🟢 `itemModeOptions`, un vrai plus métier |

**Clavier et ARIA.**

- 🟢 Flèches, Entrée et Échap fonctionnent dans la saisie.
- 🔴 La flèche ▼ est un `<span @click>` et la croix d'étiquette un `<span @mousedown>`.
- 🔴 Aucun rôle `combobox` / `listbox` / `option`, pas d'`aria-expanded`,
  d'`aria-activedescendant` ni d'`aria-selected`.
- 🔴 Pas de libellé associé (§2.4).
- 🔴 Après Tab, la liste reste ouverte, comme pour le many2one.

**Proposition de refonte** (arbitrée le 2026-12-23).

1. **Composant d'autocomplétion commun au many2one et au many2many**, construit sur le motif ARIA
   *combobox* : saisie, liste, option active annoncée. *Fait pour l'ARIA le 2026-12-23 (lot 1) ;
   le reste de ce paragraphe reste à faire.*
2. **Recherche dans le cache du navigateur**, et non sur le serveur. Les options d'une relation
   sont déjà toutes chargées d'avance et gardées en cache (`fetchAllGenericItems`, TanStack
   Query) : la recherche filtre ce cache sur le libellé, **sans tenir compte des accents ni de la
   casse** (comparaison sur le texte normalisé, `normalize('NFD')` sans diacritiques), et exclut
   les valeurs déjà choisies. Seul un champ à source filtrée (`dynamicOptionsFilter`, §15.R)
   interroge le serveur, comme aujourd'hui.
3. **Liste limitée à 8 résultats**, suivie de trois entrées :
   - « Rechercher plus… » ouvre la **vue liste générique complète** du modèle cible, dans une
     fenêtre : c'est la même que celle du crayon du one2many possédé (`GenericListModal` →
     `GenericList`). **À l'implémentation, on réutilise `GenericListModal` tel quel**, étendu au
     besoin d'un mode « sélection » (cases, pied « Ajouter (n) »), et non une fenêtre écrite pour
     ressembler à la maquette ; cette vue arrive avec toutes ses fonctions (recherche, filtres et
     filtres enregistrés, regroupement, tri, choix des colonnes, pagination, sélection multiple au
     clavier). Elle s'ouvre
     en lecture seule et en mode sélection, préfiltrée par la saisie. **En pied de fenêtre, un
     bouton « Créer… »** ouvre le formulaire de création, à côté de « Annuler » et « Ajouter (n) » ;
   - « Créer « xxx » » crée l'enregistrement par son libellé quand le modèle le permet (droit de
     création et un seul champ obligatoire) ;
   - « Créer et modifier… » ouvre le formulaire en modale, prérempli avec la saisie.
4. **Options du widget** (`widgetParams` dans `ui.json`), sur le modèle de celles d'Odoo, pour les
   champs où l'on ne doit que choisir dans une liste fermée (niveaux, civilités…) :

   | Option | Masque | Équivalent Odoo |
   |---|---|---|
   | `noQuickCreate` | « Créer « xxx » » | `no_quick_create` |
   | `noCreateEdit` | « Créer et modifier… » | `no_create_edit` |
   | `noCreate` | les deux, **et** le bouton « Créer… » de « Rechercher plus… » | `no_create` |
   | `noOpen` | le bouton d'ouverture de la fiche liée (§ 3.2) | `no_open` |

   Sans droit de création sur le modèle cible, les entrées de création sont masquées d'office.
5. **Sélection fermante** : choisir une option ferme la liste et vide la saisie, comme dans Odoo.
   La sélection multiple passe par « Rechercher plus… ».
6. **Étiquettes**, de 12–13 px :
   - couleur de l'enregistrement si le modèle a un champ `color`, gris neutre sinon ;
   - **vrai `<button>` de retrait** de 24 px, avec `aria-label="Retirer 6A – Groupe 1"` (*fait le
     2026-12-23*) ;
   - option `openOnClick` pour ouvrir la fiche liée.
7. **Deux affichages** pour un même widget : **étiquettes** (par défaut, compact) ou **liste**
   (une ligne par valeur, avec des colonnes facultatives). Le many2many ordonné (§ 3.3) n'est que
   l'affichage « liste » avec des poignées de réordonnancement.
8. **Ne jamais faire disparaître une valeur enregistrée.** Le widget affiche le libellé d'une
   valeur en le cherchant dans sa liste d'options. Si la valeur enregistrée n'y figure pas, il ne
   l'affiche pas du tout aujourd'hui : l'étiquette disparaît (many2many) ou le champ paraît vide
   (« -- Choisir -- », many2one). Pourtant la valeur est toujours en base, et elle est renvoyée
   telle quelle à l'enregistrement. Cela arrive quand :
   - le champ a une source filtrée (`dynamicOptionsFilter`) et que la valeur ne passe plus le
     filtre, par exemple une salle liée à un cours puis exclue par un critère ;
   - la valeur pointe vers un enregistrement que l'utilisateur n'a pas le droit de lire, ou qui
     n'est plus proposé (archivé) ;
   - la liste d'options n'est pas encore chargée.

   L'utilisateur croit alors le champ vide alors qu'il ne l'est pas. Correction (validée le
   2026-12-23) : afficher ces
   valeurs avec leur libellé, que l'API devra renvoyer avec les identifiants (à défaut,
   « Élément n° 12 »), sous une forme
   qui signale qu'elles sont hors liste (étiquette en pointillés, infobulle « Valeur hors de la
   liste proposée »).

![Many2many, avant/après : la saisie « edu » ne trouve rien faute d'ignorer les accents, puis deux propositions Éducation…, « Rechercher plus… », « Créer » et « Créer et modifier… »](audit_design_rgaa/w-31-many2many.png)

![Rechercher plus…, avant/après : une liste de 800 noms à faire défiler, puis la vue liste générique complète dans une fenêtre (recherche, filtres, regroupement, tri, colonnes, pagination, sélection multiple) avec en pied « Créer… », « Annuler » et « Ajouter (2) »](audit_design_rgaa/w-31-rechercher-plus.png)

### 3.2 Many2one : `SearchableSelect.vue`

- **Mêmes manques que le many2many** : pas de « Rechercher plus… », pas de création, pas de bouton
  d'ouverture de la fiche liée (le lien interne d'Odoo). En lecture seule, la valeur est un simple
  texte.
- **Au focus, la valeur affichée disparaît** (`handleFocus` vide la saisie), alors que le
  commentaire du code annonce « sélectionner tout le texte ». On croit le champ vidé, comme je
  l'ai constaté en tabulant sur « Établissement ».
- **Après Tab**, la liste reste ouverte, et on se retrouve avec deux listes ouvertes à l'écran.
  Tab ne valide pas l'option active.
- **La croix d'effacement** répond à `mousedown` seulement : on ne peut pas vider le champ au
  clavier.
- **La prop `required` est ignorée**. Un sélecteur CSS invalide (`:contains('Aucun')`,
  l. 402) fait ignorer toute sa règle.

→ À traiter avec le composant commun de la §3.1. On y ajoute un bouton « Ouvrir » (flèche
interne) quand l'utilisateur a le droit de lecture sur le modèle cible.

![Many2one, avant/après : valeur effacée au focus, deux listes ouvertes et croix inaccessible, puis valeur gardée et sélectionnée, bouton d'ouverture de la fiche, « Rechercher plus… » et « Créer… »](audit_design_rgaa/w-32-many2one.png)

### 3.3 Many2many ordonné : `Many2ManyOrderedList.vue`

- **Fonctions.** Tableau, ▲▼ pour réordonner, ✕ pour retirer, et un `<select>` natif suivi d'un
  bouton « Ajouter », **un élément à la fois et sans recherche**.
- **Manques.**
  - Pas de glisser-déposer pour réordonner (le widget `handle` d'Odoo) ; à garder au clavier avec
    les boutons existants.
  - Pas d'ajout multiple ni de recherche : il faut l'autocomplétion de la §3.1.
  - En mode association, le retrait est immédiat, sans confirmation ni annulation.
- **Bogue.** Les boutons ▲▼✕ font `@click.prevent` et non `.stop` : avec `openScreen`, le clic
  remonte à la ligne et déclenche aussi la navigation.
- **Accessibilité.**
  - Ligne cliquable à la souris seulement.
  - Boutons ▲▼✕ nommés par `title` seul ; un lecteur d'écran lit « triangle noir pointant vers le
    haut ».
  - En-têtes `<th>` vides ; `<select>` et cellules numériques sans libellé.
- **Visuel.** Rouges en dur `#fef2f2`, `#fecaca`, `#fee2e2` ; une boîte bordée dans une boîte.

**Décision (2026-12-23)** : ce widget devient l'**affichage « liste » du many2many** du § 3.1,
avec des **poignées** de réordonnancement. Il en reprend tout : ajout par l'autocomplétion,
« Rechercher plus… », création et ses options de masquage ; il garde ce qui lui est propre, les
colonnes éditables du mode association.

- Les boutons ▲▼ disparaissent : ils feraient doublon avec la poignée.
- Pour que le réordonnancement reste possible **au clavier** (RGAA 7.3), la poignée est un bouton
  focusable, nommé « Déplacer « Salle 101 » » : <kbd>Espace</kbd> saisit la ligne, les flèches la
  déplacent, <kbd>Espace</kbd> la pose, <kbd>Échap</kbd> annule ; la nouvelle position est
  annoncée (« Salle 101, position 1 sur 3 »).
- Le retrait reste un bouton par ligne, annulable (« Salle 102 retirée. Annuler »).

![Many2many ordonné, avant/après : flèches et liste d'ajout sans recherche, puis l'affichage « liste » du many2many avec une poignée par ligne, utilisable aussi au clavier, ajout par recherche et retrait annulable](audit_design_rgaa/w-33-ordonne.png)

### 3.4 One2many possédé : `OwnedRelationField.vue`

- **Fonctions.** Étiquettes ou petit tableau en lecture, plus un crayon ✏️ qui ouvre une fenêtre
  de liste.
- **Manque majeur face à Odoo** : la **liste éditable directement dans le formulaire**, avec
  « Ajouter une ligne » et des cellules modifiables sur place. Ici, tout passe par une popin, et
  une ligne nouvelle s'affiche « Nouveau ».
- **Proposition** : réutiliser `ListPreviewField` / la liste générique en mode intégré éditable
  dans la fiche, la popin restant une option.
- **Décision (2026-12-23)** : l'affichage en **étiquettes reste disponible**, c'est un choix du
  widget (`widgetParams.display`) :
  - `tags` : étiquettes, plus le bouton qui ouvre la fenêtre de liste. Compact, adapté quand on
    consulte surtout le contenu, ou quand les lignes n'ont qu'un libellé ;
  - `list` : liste éditable dans la fiche, quand on saisit plusieurs colonnes par ligne.

  Le défaut reste `tags`, pour ne rien changer aux écrans existants.
- **Accessibilité.** Bouton emoji ✏️ / 👁 nommé par `title` seul ; ligne cliquable à la souris
  seulement.

![One2many possédé, avant/après : des étiquettes et un crayon qui ouvre une fenêtre, puis deux affichages au choix du widget, étiquettes (par défaut) ou liste éditable dans la fiche](audit_design_rgaa/w-34-one2many.png)

### 3.5 `RelationBrowserField.vue` et `ListPreviewField.vue`

- **`RelationBrowserField`** affiche une loupe seule, **sans résumé** de ce qui est lié (ni
  nombre, ni étiquettes). Vide en lecture seule, il n'affiche rien, pas même « — ». Proposition :
  afficher « 12 élèves » suivi de l'icône, sur le modèle du bouton intelligent d'Odoo.
- **`ListPreviewField`** hérite de tous les défauts de la liste générique (§2.2). Point
  d'attention : `disabled` ne coupe que la sélection multiple. Ajout, suppression et édition
  restent possibles si `listConfig` les autorise. **À vérifier côté droits.**

![Relations, avant/après : une loupe seule et un aperçu modifiable en lecture seule, puis un bouton « 12 élèves » et un aperçu réellement en lecture seule](audit_design_rgaa/w-35-relation.png)

### 3.6 Booléen : `BaseToggle.vue`

- **Interrupteur partout.** Odoo réserve l'interrupteur (`boolean_toggle`) aux réglages à effet
  immédiat et utilise une **case à cocher** dans les formulaires enregistrés en bloc. Proposition :
  une case par défaut, l'interrupteur en option par `widget`.
- **Focus invisible** (§2.3). **Pas de nom accessible** : le `<label>` n'enveloppe que le curseur,
  et le libellé du formulaire n'est pas associé. Pas de `role="switch"`.
- **Libellés « Oui » / « Non »** en `<span @click>`. Rond gris foncé peu élégant ; couleurs d'état
  en dur.
- **Incohérence** : `SystemSettingValueField` affiche le booléen par une case native brute.

![Booléen, avant/après : un interrupteur sans nom, puis une case à cocher nommée, l'interrupteur étant réservé aux réglages à effet immédiat](audit_design_rgaa/w-36-booleen.png)

### 3.7 Durée, heure, créneau : `DurationInput`, `ClockTimeField`, `TimeslotPickerField`

- 🟢 Ces widgets reposent sur des `<select>` ou `<input type="time">` natifs, utilisables au
  clavier.
- 🔴 **Bordure transparente au repos** : le champ ne ressemble pas à un champ. Focus en ombre à
  15 % d'opacité : invisible ou presque. Pas de nom accessible.
- 🟠 **`ClockTimeField`** ramène la valeur dans les bornes **sans prévenir**. **Décision
  (2026-12-23)** : ne plus corriger la saisie. Une heure hors bornes reste affichée telle quelle et
  le champ passe en erreur (« 19:00 dépasse la fin de la journée (18:00) »), avec le mécanisme
  d'erreur commun (`invalid`, message relié, § 2.4) ; l'enregistrement est refusé tant que
  l'erreur demeure.
- 🟠 **`TimeslotPickerField`** propose les créneaux sur 24 h, soit 96 options au pas de
  15 minutes. **Décision (2026-12-23)** : il se limite à la plage horaire de l'établissement.

![Durée, heure et créneau, avant/après : champs sans bordure, 96 créneaux et correction silencieuse, puis champs bordés, créneaux bornés à la journée et heure hors bornes signalée en erreur sans être corrigée](audit_design_rgaa/w-37-duree-heure.png)

### 3.8 Couleur : `ColorSwatchPicker.vue`

- 🔴 **Inutilisable au clavier** : le déclencheur est une `<div>` (§2.2) et le panneau ne reçoit
  pas le focus.
- **Pastilles** de 22 px, nommées par leur seul code hexadécimal (`title="#3498DB"`), sans
  `aria-pressed` pour l'état actif. Saisie hexadécimale sans libellé ni validation.
- **Visuel pensé pour fond sombre** : blancs translucides invisibles sur fond clair, champ
  hexadécimal quasi noir, `Ø` pour « aucune couleur ». Positionnement manuel, alors que tout le
  reste utilise Floating UI.
- **Couleur par défaut incohérente** : `#3B82F6` en liste, `#3498DB` en formulaire.
- **Proposition** : un bouton déclencheur (pastille plus nom de la couleur), un panneau en grille
  navigable aux flèches, des pastilles nommées (« Bleu », « Vert »…), une palette de 12 couleurs
  harmonisée avec la nouvelle charte et contrastée avec un texte blanc ou noir. C'est utile aussi
  pour les cartes de cours de l'emploi du temps.

![Couleur, avant/après : une pastille hors de l'ordre de tabulation et des couleurs nommées par leur code, puis un bouton « Bleu » et une grille parcourue aux flèches](audit_design_rgaa/w-38-couleur.png)

### 3.9 Image et webcam : `ImageField.vue`, `WebcamCaptureModal.vue`

- **Photo d'élève avec `alt=""`** : il faudrait `alt="Photo de {nom}"`. Pas d'agrandissement au
  clic (Odoo propose un aperçu). Emoji 📷. Variable `--color-primary` inexistante.
- **Webcam** :
  - message d'erreur sans `role="alert"` ;
  - SVG non masqué aux lecteurs d'écran ;
  - identifiant de masque SVG fixe (`face-hole`), qui entrerait en collision si deux instances
    coexistaient ;
  - hérite des défauts de `BaseModal`.

![Image, avant/après : une photo au texte alternatif vide, puis une photo nommée, agrandissable, avec des actions explicites](audit_design_rgaa/w-39-image.png)

### 3.10 Fichier : `BinaryFileField.vue`

- **Boutons emoji** 📥 (« boîte de réception », un sens faux pour « télécharger ») et 🗑, nommés
  par `title` seul.
- **Taille dépassée** signalée par un `window.alert`, incohérent avec les notifications.
- **Effacement sans confirmation** ni annulation. Pas de zone de glisser-déposer.

![Fichier, avant/après : une alerte du navigateur et un effacement immédiat, puis une zone de dépôt, une erreur dans la page et un effacement annulable](audit_design_rgaa/w-310-fichier.png)

### 3.11 `SystemSettingValueField.vue`

- 🟢 **Secret** bien traité (`autocomplete="new-password"`), mais sans bouton afficher/masquer.
- **Précision (2026-12-23)** : une valeur secrète **déjà enregistrée** ne peut jamais être
  affichée, car le serveur ne la renvoie jamais en clair (c'est le cas de la clé d'API du
  fournisseur de l'assistant). C'est déjà le cas : le champ, **unique sur sa ligne**, reste vide
  avec l'indication « Enregistrée (sk-…a1b2) : saisir pour remplacer », et un bouton « Effacer »
  l'accompagne. Seul ajout proposé : un œil **dans ce même champ**, qui n'apparaît que pendant la
  saisie d'une nouvelle clé et permet de la relire avant d'enregistrer.
- **Case native brute** pour le booléen (§3.6) ; champs sans `id`, donc sans libellé.

![Réglage secret, avant/après : un seul champ, montré dans ses deux états — clé enregistrée indiquée par un masque avec « Effacer », puis saisie d'une nouvelle clé, impossible à relire avant, vérifiable grâce à un œil dans le champ après](audit_design_rgaa/w-311-secret.png)

### 3.12 Champs natifs du formulaire (texte, nombre, date, liste)

- **Bons choix techniques** : les champs natifs sont accessibles par nature. Il ne leur manque que
  l'`id` du libellé (§2.4).
- **Fond gris, bordure invisible** (§1.2 b). Champs inactifs à `opacity:.55`, qui rend le texte
  illisible : utiliser plutôt une couleur de texte secondaire.

![Champs natifs, avant/après : un champ en lecture seule rendu illisible par une opacité de 55 %, puis un champ en lecture seule au fond atténué et au texte bien contrasté](audit_design_rgaa/w-312-natifs.png)

### 3.13 Coquille et composants transverses

- **Onglets du formulaire** : boutons simples, sans motif `tablist` ; l'onglet actif est signalé
  par la seule couleur. Badge de compteur de 11 px en blanc.
- **Infobulle « ? »** (`BaseTooltip`) : `<span>` non focusable, ouverte au survol seulement.
  Couleur sarcelle `rgba(1,128,165)` étrangère à la charte.
- **Pagination** `« ‹ › »` : boutons qui n'affichent qu'une icône, **sans aucun nom**, pas même un
  `title`.

*Maquettes : les onglets au § 2.2, l'infobulle au § 2.3 ; la pagination est corrigée par la refonte (R5, R6).*

### 3.14 Récapitulatif : les widgets du frontend et les modifications à apporter

*État au 2026-12-23, avant les lots 5 et 7. « Fait » désigne ce que les lots 1 à 4, 6 et 8 avaient
déjà apporté (contrat d'accessibilité `inputId` / `labelId` / `describedBy` / `invalid`, focus
visible, icônes SVG, jetons de couleur — `architecture.md` § 30 et § 31) ; « À faire » renvoie au
paragraphe et au lot du plan d'action (§ 4).*

> **Mis en œuvre le 2026-12-23** : toute la colonne « À faire » est faite (lots 5 et 7), en fiche
> comme dans les cellules de liste. Dans une cellule, une valeur choisie par une fenêtre
> (« Rechercher plus… », création) est enregistrée aussitôt, et le bouton d'ouverture de la fiche
> liée n'apparaît qu'au survol ou au focus.

**Les 20 widgets du frontend, sans exception.** Deux origines :

- **registre** (`components/widgets/registry.ts`) : le widget est demandé par la clé `widget` de
  `ui.json` ou du modèle (`info={"widget": …}`). Il en compte 7, et ce sont les seules valeurs
  `widget` employées dans le code. Aucun module n'en déclare : le point d'extension `widgets` de
  `modules/registry.ts` existe mais reste inutilisé ; un widget de module devra respecter le même
  contrat ;
- **type de champ** : sans clé `widget`, `FormLayoutGrid` (`GenericForm.vue`) choisit le widget
  d'après le type du champ ; les cellules de liste (`GenericListRow.vue`) emploient les mêmes
  composants.

| # | Widget | Origine | Composant | Contextes | Fait | À faire | Lot |
|---|---|---|---|---|---|---|---|
| 1 | `many2many_ordered_list` | registre | `Many2ManyOrderedList.vue` | fiche | Groupe nommé par le libellé ; boutons ▲▼✕ nommés ; liste d'ajout et cellules numériques nommées | Devenir l'**affichage « liste » du many2many** (§ 3.1, 3.3) : ajout par l'autocomplétion commune, « Rechercher plus… », création et options `noQuickCreate` / `noCreateEdit` / `noCreate` ; **poignées** focusables à la place de ▲▼ (Espace, flèches, position annoncée) ; retrait annulable ; corriger le clic des boutons qui remonte à la ligne et ouvre son écran (`.prevent` → `.stop`) | 5 |
| 2 | `system_setting_value` | registre | `SystemSettingValueField.vue` | fiche, liste | Contrôle relié au libellé (`id`, `aria-describedby`) | Secret : un œil **dans le champ**, présent pendant la seule saisie d'une nouvelle valeur ; la valeur enregistrée reste invisible (§ 3.11). Booléen : même rendu que le booléen commun (n° 15), au lieu d'une case native brute | 7 |
| 3 | `image` | registre | `ImageField.vue` (+ `BinaryFileField`, `WebcamCaptureModal`) | fiche | Texte alternatif « Photo de … » ; groupe nommé ; bouton webcam nommé ; icône SVG | Agrandissement au clic (visionneuse fermée par Échap) ; actions explicites « Prendre une photo », « Remplacer… », « Supprimer » ; webcam : erreur en `role="alert"`, id de masque SVG unique par instance (§ 3.9) | 7 |
| 4 | `relation_browser` | registre | `RelationBrowserField.vue` | liste, fiche | Bouton nommé (« Gérer » / « Consulter »), icône masquée aux lecteurs d'écran | Résumer ce qui est lié (« 12 élèves ») au lieu d'une loupe seule ; afficher « — » quand la relation est vide en lecture seule (§ 3.5) | 7 |
| 5 | `list_preview` | registre | `ListPreviewField.vue` | fiche | Hérite de la liste au clavier (lot 6) | En lecture seule, couper aussi l'ajout, la suppression et l'édition (aujourd'hui seule la sélection multiple l'est ; à vérifier aussi côté droits) ; servir de base à l'affichage `list` du one2many (n° 14, § 3.4, 3.5) | 7 |
| 6 | `timeslot_picker` | registre | `TimeslotPickerField.vue` | liste, fiche | Contrat d'accessibilité ; anneau de focus ; vraie bordure dans une fiche | Ne proposer que les créneaux de la plage horaire de l'établissement, au lieu de 96 créneaux sur 24 h (§ 3.7) | 7 |
| 7 | `clock_time` | registre | `ClockTimeField.vue` | liste, fiche | Contrat d'accessibilité ; anneau de focus ; vraie bordure dans une fiche | Ne plus ramener l'heure dans les bornes : la garder et passer le champ en erreur (« 19:00 dépasse la fin de la journée (18:00) »), enregistrement refusé (§ 3.7) | 7 |
| 8 | texte | type `text` | `<input type="text">` natif | fiche, liste | Libellé relié ; `aria-required`, `aria-invalid`, `aria-describedby` ; erreur sous le champ avec focus ; nom en cellule | Lecture seule lisible : texte secondaire au lieu d'`opacity: .55` (§ 3.12) | 7 |
| 9 | nombre | type `number` | `<input type="number">` natif | fiche, liste | Comme n° 8 | Lecture seule lisible, comme n° 8 (§ 3.12) | 7 |
| 10 | date | type `date` | `<input type="date">` natif | fiche, liste | Comme n° 8 | Lecture seule lisible, comme n° 8 (§ 3.12) | 7 |
| 11 | liste fermée (valeurs fixes) | type `select` sans relation | `<select>` natif en fiche, `SearchableSelect` en cellule | fiche, liste | Comme n° 8 en fiche ; combobox nommée en cellule | Lecture seule lisible, comme n° 8 (§ 3.12) | 7 |
| 12 | many2one (clé étrangère) | type `select` avec relation | `SearchableSelect.vue` | fiche, liste | Motif ARIA « combobox » ; bouton « Effacer la valeur » ; Tab ferme la liste ; contrat d'accessibilité ; nom en cellule (`ariaLabel`) | Composant d'autocomplétion commun (§ 3.1, 3.2) : recherche dans le cache sans accents, 8 résultats, « Rechercher plus… » (`GenericListModal` réutilisé), créations et options `noQuickCreate` / `noCreateEdit` / `noCreate` / `noOpen` ; valeur gardée et sélectionnée au focus ; bouton d'ouverture de la fiche liée ; valeur hors liste affichée ; retirer le sélecteur CSS invalide `:contains('Aucun')` | 5 |
| 13 | many2many | type `multiselect` | `SearchableMultiSelect.vue` | fiche, liste | Motif ARIA « combobox » ; retrait d'étiquette en bouton nommé de 24 px ; étiquettes en pastilles | Même composant commun (§ 3.1) : valeurs déjà choisies exclues, sélection fermante, couleur de l'enregistrement, option `openOnClick`, deux affichages (`tags`, ou `list` = n° 1), valeurs hors liste affichées | 5 |
| 14 | one2many possédé | relation avec `parentField` | `OwnedRelationField.vue` | fiche, liste | Bouton crayon / œil nommé ; groupe nommé | Option `display` : `tags` (défaut, étiquettes + fenêtre de liste) ou `list` (liste éditable dans la fiche, via n° 5) (§ 3.4) | 7 |
| 15 | booléen | type `boolean` | `BaseToggle.vue` | fiche, liste | `role="switch"`, nom, anneau de focus sur la piste | Case à cocher par défaut ; l'interrupteur devient un `widget` (`boolean_toggle`) réservé aux réglages à effet immédiat (§ 3.6) | 7 |
| 16 | couleur | type `color` | `ColorSwatchPicker.vue` | fiche, liste | Bouton nommé « Couleur : Bleu » ; grille au clavier ; couleurs nommées ; code hexadécimal contrôlé ; `disabled` ; hauteur d'un many2one | Palette de 12 teintes harmonisée avec la charte, chacune lisible sous un texte blanc ou noir ; couleur par défaut (`#3498DB`) prise dans la palette (§ 3.8) | 7 |
| 17 | durée | type `duration` | `DurationInput.vue` | fiche, liste | Contrat d'accessibilité ; anneau de focus ; vraie bordure dans une fiche | **Rien à faire** | — |
| 18 | fichier | type `binary` | `BinaryFileField.vue` (fiche) ; badge de présence (cellule) | fiche, liste | Boutons « Télécharger » et « Effacer » nommés, en icônes | Zone de dépôt ; erreur de taille dans la page (`role="alert"`) au lieu de `window.alert` ; effacement annulable ; noms incluant le fichier (« Télécharger rapport.pdf ») (§ 3.10) | 7 |
| 19 | texte riche (affichage) | type `html` | `<div>` (HTML fourni par le serveur) | fiche | Lecture seule, sans interaction | **Rien à faire** | — |
| 20 | résumé JSON (affichage) | type `json` | `<div>` « n type(s) de ressource » | fiche, liste | Lecture seule | Son détail n'est lisible qu'au survol (`title`) : l'exposer par un bouton « Voir le détail » (RGAA 10.13) | 7 |

## 4. Plan d'action

*État au 2026-12-23, après la mise en œuvre de R1 à R6. Légende : ✅ fait · 🟡 entamé · ⬜ à faire.*

Les lots sont ordonnés pour que chacun rende le suivant moins coûteux. Chaque lot se vérifie
ainsi :

- **tests Vitest** ajoutés aux tests de composants existants (rôle, nom accessible, clavier) ;
- **contrôle automatique** avec `@axe-core/playwright` dans les tests e2e déjà en place
  (`frontend/e2e/`), sur un échantillon d'écrans fixé ;
- **passage au lecteur d'écran** (NVDA sous Windows, Orca sous Linux).

| Lot | État | Déjà fait | Reste à faire | Effet | Ampleur |
|---|---|---|---|---|---|
| **1. Fondations accessibles** | ✅ | Le 2026-12-23 : libellés reliés aux champs (contrat `inputId`/`labelId`/`describedBy`/`invalid`), légende de l'astérisque, `aria-required`, erreurs sous le champ avec focus ; anneau `:focus-visible` et `outline:none` retirés ; notifications en région vivante (`alert`/`status`) ; titre de page par écran ; régions `header`/`nav`/`main`, `h1` à `h3` ; lien d'évitement ; boutons à icône seule nommés. Voir `architecture.md` § 31 | — | Lève les non-conformités qui touchent 100 % des écrans | — |
| **2. Jetons et charte** | ✅ | R1 à R4, R6 : jetons sémantiques dans `tokens.css` (accent sarcelle), test de garde `designTokens.test.ts` à la place de stylelint, variables manquantes et code mort supprimés, surfaces et champs revus, Inter locale, six tailles, trois rayons, cibles de 24 px. Voir `architecture.md` § 30 | — | Visage de l'application ; contrastes corrigés d'un coup | — |
| **2 bis. Charte hors frontend** | ✅ | Site public (`site/.vitepress/theme/custom.css`, sans dégradé ; en sombre, accent `#2DD4BF` et texte de bouton sombre comme l'application), logos Discourse, favicons et icônes de la version de bureau régénérés par `branding/build.sh`, couleurs de la page de garde de la vidéo de démo, captures de `user_doc/` refaites. Voir `architecture.md` § 30.D | La vidéo de démo elle-même n'est pas re-tournée | Cohérence de marque | — |
| **3. Icônes** | ✅ | R5 : jeu unique `BaseIcon.vue` / `icons.ts` (tracés Feather, extension de l'ancien `MenuIcon` plutôt que la dépendance Lucide), emoji et glyphes retirés des composants génériques, icônes décoratives masquées aux lecteurs d'écran | Les panneaux du visualiseur d'emploi du temps gardent leurs emoji (hors périmètre) | Cohérence visuelle, restitution vocale propre | — |
| **4. Modales et menus** | ✅ | `useDialogFocus` (BaseModal, ConfirmModal en `alertdialog`, formulaire en modale) : rôle, nom, focus initial, piégé et rendu, Échap ; `DropdownMenuButton` au motif « menu button » complet | — | Toutes les popins d'un coup | — |
| **5. Autocomplétion many2one / many2many** | ✅ | Étiquettes refaites ; motif ARIA « combobox » ; retrait et effacement en vrais boutons. Le 2026-12-23 : composant commun `useRelationAutocomplete`, recherche dans le cache sans accents (8 résultats), « Rechercher plus… » (`GenericListModal` en mode sélection, avec « Créer… »), « Créer « xxx » » et « Créer et modifier… », options `noQuickCreate` / `noCreateEdit` / `noCreate` / `noOpen` / `openTarget` / `openOnClick` / `display`, droits par ressource (`/api/ui/access`), sélection fermante, valeur gardée au focus, fiche liée en fenêtre (`AppHost.openRecordForm`), étiquettes colorées, valeurs hors liste affichées, affichage « liste » à poignées utilisables au clavier, retrait annulable ; mêmes fonctions dans les cellules de liste, avec enregistrement immédiat d'un choix fait par une fenêtre. Voir `architecture.md` § 31.E | — | Le plus gros gain d'ergonomie au quotidien | — |
| **6. Liste générique au clavier** | ✅ | Lignes focusables (tabindex itinérant, flèches, Début/Fin), Entrée ouvre, Espace sélectionne ; case de sélection synchronisée et nommée ; tri en bouton avec `aria-sort` ; arbres et groupes dépliables par boutons ; « Ajouter une ligne » en bouton ; champs en ligne nommés | Redimensionner et déplacer une colonne au clavier ; en mode virtuel, une ligne qui sort de l'affichage perd le focus | Rend les listes utilisables sans souris | Petit |
| **7. Autres widgets** | ✅ | Couleur au clavier, pastilles nommées ; interrupteur `role="switch"` ; texte alternatif des photos. Le 2026-12-23 : booléen en case à cocher (`BaseCheckbox`, interrupteur par `boolean_toggle`) ; one2many `display: list` ; résumé du `relation_browser` ; lecture seule de `list_preview` ; heure hors bornes en erreur et refusée par le serveur ; créneaux bornés ; œil du secret ; palette de 12 teintes ; visionneuse et actions explicites de la photo ; dépôt de fichier, erreur dans la page, effacement annulable ; champs inactifs lisibles ; détail JSON par bouton. Voir `architecture.md` § 31.E | — | Finitions | — |
| **8. Zoom à 200 %** | ✅ | Sous 1 024 px, menu replié en icônes et barre du haut compacte ; sous 560 px de large, formulaire sur une colonne qui défile | La liste en panneau étroit reste dense (colonnes tronquées) | Critères 10.4 et 10.11 | — |

**Prochaine étape conseillée : l'audit de conformité au sens strict** (échantillon de pages, 106
critères, lecteurs d'écran) : les chapitres 2 et 3 sont mis en œuvre. Restes connus : le clavier
sur les colonnes et le mode virtuel de la liste (lot 6), la liste en panneau étroit (lot 8).

**Règles durables reportées** dans `specs/architecture.md` (jetons et icônes au § 30, contrat
d'accessibilité au § 31, widgets de relation au § 31.E) et dans `specs/spec.md` (« Champs de saisie
des fiches »).

---

## 5. Ambiance générale : trois pistes

*Ajouté le 2026-12-23, après la mise en œuvre des chapitres 1 à 3.* Constat partagé une fois tout
cela livré : l'interface est correcte, accessible, mais **lugubre** — une succession de gris avec
un ou deux traits de sarcelle. Les maquettes ci-dessous montrent l'état actuel, puis trois pistes,
sur deux écrans réels (tableau de bord ; liste et fiche des enseignants). Le contenu est
strictement le même d'une maquette à l'autre : seule la charte change.

*Sources : [`audit_design_rgaa/maquettes-ambiance.html`](audit_design_rgaa/maquettes-ambiance.html),
images produites par `capture.mjs`.*

### 5.1 Diagnostic

Le sarcelle n'est pas en cause ; c'est son dosage, et tout ce qui l'entoure.

1. **Aucun plan.** Dans `tokens.css`, le fond de page, les cartes et les champs valent tous
   `zinc-0` (blanc pur), le menu latéral `zinc-25` (quasi blanc). Rien ne distingue la page de ce
   qui est posé dessus.
2. **Les filets font tout le travail.** Faute de fonds, chaque carte, cellule et champ est cerné
   de gris : l'écran ressemble à un fil de fer.
3. **Gris froids.** La gamme `zinc` tire vers le bleu-gris ; avec un sarcelle foncé et sourd
   (`#0F766E`), l'effet est clinique.
4. **L'accent n'occupe aucune surface** : un soulignement d'onglet, l'élément de menu actif, des
   liens. Aucun bouton plein.
5. **Pas de hiérarchie typographique** : titres d'écran et de fiche au corps du texte (13–15 px).
6. **Grands vides blancs** sur les écrans peu remplis.

Seules les étiquettes de matière, aux couleurs des données, donnent un peu de vie.

![Aujourd'hui](audit_design_rgaa/amb-0-actuel.png)

### 5.2 Piste A — Sarcelle assumé

Gris teintés de sarcelle, fond de page teinté, cartes blanches posées par une ombre douce au lieu
de filets, menu latéral sarcelle foncé, titre d'écran avec une phrase d'état, boutons principaux
pleins, barre d'accent sur la ligne choisie. Ne touche que les jetons, la coquille et quelques
composants transverses.

![Piste A — Sarcelle assumé](audit_design_rgaa/amb-a-sarcelle.png)

### 5.3 Piste B — Chaleur

Neutres chauds (beige gris), seconde couleur corail pour l'action et les mises en avant, formes
plus rondes, boutons en pilule, menu clair. Plus accueillant, moins « logiciel d'administration ».
Point d'attention : le corail voisine avec le rouge des alertes et avec les couleurs des données.

![Piste B — Chaleur](audit_design_rgaa/amb-b-chaleur.png)

### 5.4 Piste C — Une couleur par rubrique (sur la base de A)

Chaque rubrique du menu a sa teinte (Ressources bleu, Emploi du temps violet, Pré-rentrée ambre,
Import / exports cyan, Paramètres ardoise) : pastille d'icône du menu, bande et icône en tête
d'écran, onglet actif, ligne choisie ; au tableau de bord, chaque étape porte la teinte de sa
rubrique. Le sarcelle reste la couleur des actions. Les teintes ne portent jamais seules une
information (RGAA 3.1) : texte et icône les doublent.

![Piste C — Une couleur par rubrique](audit_design_rgaa/amb-c-rubriques.png)

### 5.5 Recommandation et décision

**Recommandation : A comme socle, enrichi de C.** A corrige la cause profonde (plans, filets,
accent invisible, titres) ; C apporte de la couleur qui a un sens. B est un changement de ton, à
retenir si l'on veut un produit plus chaleureux que professionnel.

> **Décision (2026-12-23) : piste A seule, pour le moment** ; C reste possible ensuite.
> **Mise en œuvre le 2026-12-23** (`architecture.md` § 30, « Ambiance ») : neutres « brume »
> teintés de sarcelle, fond de page teinté, panneaux en cartes ombrées (`SplitPanel`), menu latéral
> sarcelle foncé par redéfinition locale des jetons, titre d'écran (retiré ensuite, voir § 5.6),
> titre de fiche agrandi, barre
> d'accent sur la ligne choisie, rayons de 6 et 12 px. Thème sombre : menu sarcelle très foncé,
> cartes cernées ; thème strict : menu clair, cartes cernées, angles droits. Contrastes vérifiés
> dans la page : textes ≥ 4,5:1 (texte discret 4,57:1 au plus bas, sur fond de sélection),
> bordure de champ ≥ 3:1 sur la carte (3,58:1) comme sur le fond (3,29:1), menu ≥ 6:1.
> Écart avec la maquette : la phrase d'état sous le titre d'écran (« 40 enseignants · 3 sans
> discipline ») et le bouton « Ajouter » d'en-tête ne sont pas faits ; ils demandent des données
> propres à chaque écran.

### 5.6 Piste D — Une couleur par module

*Ajouté le 2026-12-23, après la mise en œuvre de A.* Retour sur A : le menu sarcelle foncé est
**trop prenant**. La piste C avait été écartée parce qu'elle donnait plusieurs couleurs à
l'intérieur d'un même module ; l'intention est plutôt **une couleur par module** de la suite
Skolastix (Klepsydrix pour l'emploi du temps, puis Notes, Absences…).

**Décisions du 2026-12-23 :**
- **Klepsydrix reste sarcelle**, et **tout ce qui est codé aujourd'hui lui appartient**
  (Ressources, Emploi du temps, Pré-rentrée) ;
- **pas de rouge** pour un module (il se lirait comme une alerte : c'est la couleur des erreurs et
  des points « bloquant ») ni de **bleu** (DSFR) : les modules à venir prendront par exemple le
  violet (Notes) et le framboise (Absences).

**Principes de la maquette** (base de A, menu clair) :
- menu groupé par module, un titre de section par module ; pastille d'icône à la teinte du module ;
  l'entrée active prend la pastille pleine, un fond pâle et une barre de la teinte ;
- les entrées communes à la suite (Tableau de bord, Import / exports, Paramètres) sont en ardoise ;
- en tête d'écran, une bande et une icône de la teinte, et le nom du module au-dessus du titre ;
  l'onglet actif prend la teinte ;
- **la teinte sert au repérage, jamais à l'action** : boutons, case cochée, ligne choisie restent
  sarcelle dans tous les modules ; les couleurs d'état gardent leur sens partout ;
- côté code, un module déclarerait sa teinte dans son `ui.json` par un nom de palette contrôlée
  (`teal`, `violet`…), jamais un code libre, pour garantir les contrastes.

*Source : [`audit_design_rgaa/maquettes-modules.html`](audit_design_rgaa/maquettes-modules.html)
(mêmes écrans que les pistes A à C, plus un écran fictif du module Notes).*

![Piste D — Une couleur par module](audit_design_rgaa/mod-d-modules.png)

> **Retenue et mise en œuvre le 2026-12-23**, à la place du menu sarcelle foncé de A (le reste de
> A demeure : fond teinté, cartes, titres d'écran). Écarts avec la maquette, décidés à la relecture :
> **ni icône ni nom du module, ni titre d'écran au-dessus des cartes** (place perdue ; le fil
> d'Ariane garde le `<h1>`), seule la **bande** reste ; pas de
> titre de section « Klepsydrix » dans le menu tant qu'il n'existe qu'un module. La teinte est
> déclarée par la clé existante `borderColor` du `ui.json`, sur la racine du menu, par nom de palette
> (`architecture.md` § 30, « Une couleur par module » ; `spec.md` § 16). Contrastes vérifiés dans la
> page : encre sur fond pâle ≥ 6,4:1, teinte sur blanc ≥ 5,4:1 pour les quatre teintes.
