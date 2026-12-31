[Architecture technique](../architecture.md) › § 31

## 31. Accessibilité (RGAA 4.1, niveau AA)

Mise en œuvre le 2026-12-23 des recommandations du chapitre 2 de l'audit
([audit_design_rgaa.md](../archive/audit_design_rgaa.md), avec ses maquettes). Ce paragraphe fixe les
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

`form/FormFieldCells.vue` (fiche générique, § 15.AX) donne à chaque champ un id unique
(`<formId>-f-<clé>`), un `<label for>` relié et un id de libellé. Il transmet à tout widget — les
éditeurs des types simples compris (§ 15.AW), qui les posent sur leur contrôle natif — le même
contrat :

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
  dans la fenêtre l'a déjà consommé (`preventDefault`). Le focus d'ouverture sur une liste de choix
  (`role="combobox"`) ne la déplie pas (`data-focus-silent`, lu par
  `useSearchableDropdown.ts::handleFocus`, 2026-12-31) : un clic, une frappe ou ↓ la déplient. La fiche en
  fenêtre (`GenericForm`) est placée en fin de page, comme `BaseModal` et au même z-index : ouverte depuis
  une autre fenêtre (bouton « Détail » d'une liste en fenêtre), elle passe devant (2026-12-31).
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
`widgets/registry.ts::resolveWidget(nom, champ, contexte)`, appelée par `form/FormFieldCells.vue`
(fiche) et `GenericList` / `GenericListRow` (cellule) :

1. le widget déclaré — `widget` de la vue (`ui.json`), sinon celui du modèle (`info`) — s'il existe
   dans ce contexte (`contexts`) et accepte la nature du champ (`types`) ;
2. sinon le **défaut de sa nature**, lue dans le schéma par `fieldKind` : many2one (`resource`),
   many2many (`resource`, type `multiselect`), one2many (`resource` + `parentField`) ;
3. sinon le **widget de son type** (texte, nombre, liste de valeurs fixes… — inscrits au registre
   depuis l'audit GEN-3, § 15.AW).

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

- `domain` (many2one, many2many, radio, cases à cocher) : domaine Odoo (`utils/domain.ts`), résolu
  sur la fiche puis envoyé au serveur avec la recherche (`name_search`, § 15.AS) et à « Rechercher
  plus… » (prop `domain` de `GenericListModal`) ; avec une liste d'options fournie par l'appelant, il
  est évalué sur l'enregistrement complet de chaque option (`rawData`, `allowedIds`). La valeur déjà choisie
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

- **Recherche au serveur** (`name_search`, depuis le 2026-12-30, § 15.AS) : à l'ouverture de la
  liste, puis à la frappe après une pause de 250 ms ; **8 résultats** au plus (le neuvième demandé
  annonce « Rechercher plus… »), mot à mot, valeurs déjà choisies d'un many2many et domaine du champ
  envoyés au serveur. Une liste d'options fournie par l'appelant (valeurs fixes, listes d'un module)
  reste filtrée sur place, casse et accents ignorés (`utils/searchText.ts::normalizeForSearch`). Un
  champ à source filtrée (`dynamicOptionsFilter`, § 15.R) garde sa propre requête.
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
ressource, avec le `listConfig` de son écran, en lecture seule, lue à l'ouverture de la fenêtre (le
seul nom quand l'écran n'a pas de colonnes ; plus de cache d'options préchargé, § 15.AS), restreinte
par le domaine du champ (prop `domain`, évalué sur chaque enregistrement lu) ; un champ « Rechercher » prérempli par la saisie filtre sans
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
