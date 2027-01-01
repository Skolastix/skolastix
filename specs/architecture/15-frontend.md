[Architecture technique](../architecture.md) › § 15

## 15. Architecture Frontend (Performance et Design System)

Le frontend a été réarchitecturé pour garantir des performances d'affichage (60 FPS) même avec de gros volumes de données, tout en réduisant la dette technique.

### A. Gestion d'État Centralisée (Pinia)
Les ressources métiers de base (Cyles, Classes, Enseignants, Salles, etc.) sont chargées une seule fois via l'API et stockées dans des stores Pinia (`modules/timetable_base/stores/data.ts` depuis l'audit MOD-2, § 15.AV).
- **Indexation O(1)** : Plutôt que de rechercher dans des listes via `Array.find()` (complexité O(N)), le store maintient des index sous forme de dictionnaires ou de `Map` indexés par ID. Cela accélère de manière exponentielle le rendu des grosses grilles.
- **Réactivité Ciblée** : Les composants ne s'abonnent qu'aux fragments d'état nécessaires.

### B. Stratégie de Cache SWR (TanStack Vue Query)
Pour soulager le backend et améliorer l'expérience utilisateur, les appels d'API (listes génériques, options de filtres) sont interceptés par **TanStack Vue Query**.
- **Stale-While-Revalidate (SWR)** : depuis le 2026-12-30 (décision n° 19 du suivi de l'audit, § 15.AT « Fraîcheur des données »), les **données** sont périmées dès qu'elles sont lues (`staleTime: 0`, `services/queryClientConfig.ts`), comme Odoo qui relit les données à chaque ouverture d'une vue : un écran revisité s'affiche instantanément depuis le cache en RAM, puis le serveur est relu en arrière-plan et l'écran mis à jour. Les **métadonnées** (schéma de l'interface, actions des modèles) portent chacune `staleTime: Infinity` et restent en cache pour la session. (Avant : `staleTime: 60000` par défaut, 30 s pour les listes et les comptages.)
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

**`info={"label": None}` — champ sans libellé, dont le widget récupère la place (fiche uniquement)** : un libellé connaît **trois** états, et `None` n'est ni « clé absente » ni `""`. Clé absente : aucun libellé déclaré, repli sur le nom du champ. Chaîne, **même vide** : libellé affiché tel quel — `""` réserve sa colonne sans rien y écrire, ce qui reste utile pour aligner un champ sous les autres. `None` : aucun libellé, et le widget de saisie occupe **en plus** la colonne du label (`span 2` au lieu de `auto`, `span 4` au lieu de `span 3` pour un champ `fullWidth`). C'est un cumul de largeur, pas un masquage : rien ne doit rester en blanc à gauche du champ. **`fullWidth`** (champ sur toute la largeur de la fiche) se déclare sur la référence de champ du layout (`ui.json`) ou dans l'`info` du champ côté modèle ; `formLayout.ts` reporte sur l'élément celle du layout, sinon celle du modèle (recopiée par `screenFields.ts::buildFormFields`), et `FormFieldCells.vue` la lit. Jusqu'au 2027-01-01, seuls les champs des assistants en profitaient : la déclaration du layout et celle du modèle étaient perdues en route.

La règle ne vaut **que pour la fiche** (`GenericForm.vue`) : une colonne de liste sans en-tête n'aurait pas de sens, donc `App.vue::buildColumnsConfig` continue de retomber sur le nom du champ. D'où un drapeau `labelHidden` porté séparément sur le champ de formulaire, plutôt qu'un `label` mis à `null` dans le tableau `fields` partagé par les deux vues.

Le libellé se surcharge aussi côté `ui.json` : `label` sur une référence de champ de la mise en page comme sur un champ d'étape de wizard (`overrideLabel`, son ancien synonyme, est refusé depuis l'audit GEN-4, § 28.R). `null` y a le même sens que sur le modèle. Attention au piège que cela crée dans le code : `elem.label || original.label` retombe sur le libellé du modèle, `null` étant *falsy*, ce qui annulait silencieusement la surcharge. La résolution passe donc par une comparaison à `undefined` (`resolveLabel`, `GenericForm.vue`), seule capable de distinguer « pas de surcharge » de « surcharge à null ».

Côté backend, ce troisième état ne peut pas transiter par le `title` de Pydantic : un `title=None` est purement et simplement omis du schéma, donc indiscernable d'un libellé non déclaré. `generic.py::_apply_label` le porte donc dans le schéma étendu, où il se sérialise en `"label": null`, et le frontend lit cette clé.

Contrepartie assumée : l'astérisque de champ requis, l'infobulle d'aide (`info={"help": ...}`) et le badge « Modifié » du multi-édition vivent **dans** le label et disparaissent avec lui. Ce choix ne convient donc qu'aux champs qui se passent des trois — typiquement un encart HTML, un widget auto-porteur, ou un champ dont le sens est évident dans son contexte.

**Exception : le titre de groupe tient lieu de libellé.** Un groupe titré dont le **seul** élément est un champ sans libellé (`label: null`, cas typique d'une liste pleine largeur sous un titre qui la nomme) affiche l'aide du champ à côté de son titre (`groupTitle`, `GenericForm.vue`, rangée `.group-title-row`) : sans quoi le titre ou l'aide devait être sacrifié. L'aide reste hors du `<h3>`, pour ne pas entrer dans le nom accessible du groupe, et garde l'id de l'aide d'un champ libellé (`<champ>-help`) : l'`aria-describedby` du champ la retrouve. Un groupe à plusieurs éléments garde un titre simple. Usage : fiche Élève, onglets Scolarité et Accompagnement. Testé dans `GenericForm.groupTitle.test.ts`.

**Groupe repliable, unité d'un nombre, case en ligne, encart** (`GenericForm.vue`, 28 décembre
2026 ; [archive/proposition_assistants_calcul.md](../archive/proposition_assistants_calcul.md)). Quatre options
génériques, nées pour les paramètres avancés des assistants de calcul, utilisables par tout
formulaire et toute étape d'assistant. Testées dans `GenericForm.foldableGroup.test.ts`.

- **Bandeau conditionnel** (2026-12-31, le `<div class="alert" invisible="…">` d'Odoo) :
  `{"type": "alert", "label": "…", "severity": "warning", "invisible": [domaine]}`, un nœud de mise
  en page sur toute la largeur (`formLayout.ts`, `FormLayoutGrid.vue`, `role="status"`), retiré du
  DOM (`v-if`, pas `v-show`) tant que `invisible` est vrai sur l'enregistrement — un bandeau
  seulement caché fausserait le compte `:nth-child` des onglets à panneau (plus bas) ; `severity` : `info`, `warning` (défaut),
  `danger`. Le texte est `label` (clé traduite). Premier usage : la fiche d'un cours composé
  partiel. Testé dans `GenericForm.alertHighlight.test.ts`.

- **Groupe repliable** : `{"type": "group", "label": "Paramètres avancés", "foldable": true,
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
- **Encadré sémantique** (audit SEP-6, 2026-12-30) : le serveur dit **ce que c'est**, l'interface
  décide de l'apparence. `core/html_text.py::callout_html(kind, body_html)` entoure un fragment déjà
  sûr d'un `<div class="sk-callout is-info | is-warning | is-danger | is-success">` (bordure gauche
  et fond aux jetons `--color-<kind>` et `--color-<kind>-bg`, thème sombre compris) ;
  `sk-danger-text` colore une phrase d'alerte sans cadre. Classes définies **une seule fois**, dans
  le widget `html` de la fiche (`widgets/fields/HtmlField.vue`, `.form-html-content :deep(.sk-…)`). `warnings_html(messages)` est la liste
  d'avertissements commune à tous les assistants (« Aucun avertissement. », ou un encadré
  d'avertissement titré par un pluriel traduit, chaque message échappé) : elle remplace les trois
  copies de `_render_warnings_html`. Plus aucun style en ligne ni couleur dans le HTML du serveur
  (les huit styles bleus et rouges des imports et exports SIECLE et STS-web sont partis), et la classe
  `wizard-danger-text` de la grille horaire, qui n'avait aucun style, est devenue `sk-danger-text` ;
  `test_wizard_html_escaping.py` le vérifie. **Règle d'échappement** : toute valeur interpolée passe
  par `esc()` ; un texte traduit (`_()`, `ngettext()`) vient de nos catalogues et peut porter des
  balises de mise en forme (`<strong>`), les valeurs qu'on lui passe étant, elles, échappées. Cible à
  plus long terme, inchangée : des données structurées (message, gravité) rendues par un widget.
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
  première option (`labelAlignTop` de l'entrée du registre, rendu par `resolveWidget`), pour se
  lire avec elle : « Les autres cours ○ restent à leur place ». Usages : « Attribuer les salles »,
  et le gel souple du placement d'une sélection, un booléen (`soft_freeze`, options `false` / `true`). Testé dans `widgets/RadioGroupField.test.ts`. Les boutons radio écrits à la main de
  `GridSettingsPanel.vue` et `SaveConfirmationDialog.vue` restent tels quels (décidé le 28 décembre).
  **Choix lus dans une ressource** (2026-12-31) : avec `dynamicOptionsFilter` (le widget reçoit
  `dynamicSource`, entrée du registre en `fieldState`), les choix sont relus à chaque changement du
  champ source (comparé par son contenu, 300 ms d'attente), comme la liste déroulante ; chaque
  enregistrement donne `name`, et `help` / `image` s'il les a. Une option peut porter un
  pictogramme (`image`, URL ou image intégrée, décoratif : `alt=""`). `widgetParams.emptyText` :
  ce que le champ affiche tant qu'il n'a aucun choix — dire quoi faire pour en avoir ;
  `widgetParams.optionColumns` : les choix en cartes, sur ce nombre de colonnes. Premier usage :
  l'« Organisation dans le temps » de l'assistant « Décomposer le cours »
  (`composition_mode_options`). Testé dans `widgets/RadioGroupField.dynamic.test.ts`.

- **Pastille** (`"widget": "badge"`, 2026-12-31, le `widget="badge"` d'Odoo) : un champ à options
  affiché en pastille colorée, en liste comme en fiche (`widgets/BadgeField.vue`) ;
  `widgetParams.colors` associe chaque valeur à un ton (`danger`, `warning`, `success`, `info`,
  `muted` par défaut) ; rien pour une valeur vide. Premier usage : le statut de décomposition d'un
  cours. Testé dans `widgets/BadgeField.test.ts`.

- **Barre des périodes** (`"widget": "period_bar"`, 2026-12-31) : un champ many2many vers les
  périodes en barre chronologique (`widgets/PeriodBarField.vue`), un segment par période, sa largeur
  selon ses dates, case à cocher native (clavier) : allumée, la période est dans la valeur. Périodes :
  `field.options`, sinon la ressource `periods` du cache partagé ; filtrées par type via
  `widgetParams.periodTypeField` (le champ de la fiche qui porte le type) ou `periodTypeId`.
  Premier usage : la séance choisie dans la mini-grille de l'assistant « Décomposer le cours » (D4 :
  l'assistant seulement). Testé dans `widgets/PeriodBarField.test.ts`.

Côté assistant (`__actions__`), deux réglages de présentation vont avec : `"dialogWidth": "640px"`
sur l'action donne une fenêtre étroite aux assistants à une colonne de réglages (par défaut
`1600px`, pour les assistants à tableaux), et une étape **sans `title`** n'affiche plus d'en-tête
vide : la fenêtre porte déjà le nom de l'action.

**`info={"hidden": True}` — champ calculé exclu des colonnes/champs auto-générés** : pour une propriété `@exposed` qui n'existe que pour nourrir le `readOnlyExpr` d'un AUTRE champ de la même ligne (ex: `CourseClassroomRequirement.classroom_is_group`, qui expose "la salle référencée par `classroom_id` est-elle un groupe ?" pour que `quantity.readOnlyExpr` — `[["id", "!=", false], ["classroom_is_group", "=", false]]` — puisse le lire sans aller-retour serveur supplémentaire), sans jamais devoir apparaître comme sa propre colonne ou son propre champ de formulaire. Respecté par les trois boucles qui énumèrent `schema.properties` pour construire une liste de colonnes/champs auto-générée (`App.vue` ×2 — colonnes de liste et champs de formulaire —, `GenericListModal.vue` pour les popins de collection possédée), au même titre que l'exclusion historique de `id`/`display_name`. `GenericForm.vue`/`GenericPivot.vue` n'ont pas leur propre énumération de `schema.properties` (ils consomment des `fields`/`pivotConfig` déjà construits ou explicitement déclarés par l'appelant) : rien à y ajouter, la donnée sous-jacente reste simplement disponible dans `model` pour toute expression qui la référence, jamais promue en colonne/champ à part entière.

**Ajout de ligne depuis le panneau détail** : comme pour l'édition, le panneau détail n'a par défaut aucun handler `@add` câblé (le bouton "Ajouter" du `GenericList` reste un no-op tant que rien n'écoute l'événement) — il faut à la fois `"disableAdd": false` dans son `listConfig` et un handler `@add` explicite (`onAddDetailGeneric`, calqué sur `onAddGeneric` mais opérant sur `detailListItems`). La ligne créée est un brouillon local (`id` préfixé `new_`) non persisté tant qu'aucune cellule n'a été éditée — la création réelle (`createGenericItem`) n'a lieu qu'à la première édition inline, exactement comme pour le panneau maître. Pour pré-remplir automatiquement une FK structurante à partir de l'élément maître sélectionné, voir la section I (`default_get`) — pas de config `ui.json` dédiée à ce panneau, le mécanisme est générique et s'applique à tout point d'entrée de création. `onAddDetailGeneric` reste câblé même si aucun panneau détail actuel ne l'active (voir ci-dessous) : c'est une capacité générique prête pour un futur panneau, pas du code mort.

**Masquer l'ajout et la suppression pour une ressource "gérée par propagation"** : certaines ressources ne doivent jamais être créées/supprimées à la main dans l'IHM parce qu'un autre mécanisme s'en charge entièrement (ex: `Service`, toujours généré/supprimé via la propagation `MEFService`/`MefDivision` — voir modèle `Service`). Deux flags symétriques dans `listConfig`, tous deux à `false` par défaut :
- `disableAdd` : masque la ligne "Ajouter" (déjà existant)
- `disableDelete` : masque le bouton de suppression par ligne (`GenericList.vue`, ajouté à cette occasion)

Ce sont des restrictions **UI uniquement** — l'API générique (`POST`/`DELETE /api/generic/{resource}`) reste fonctionnelle (utile pour l'administration directe, les scripts, les migrations). La garantie de fond (ex: "un `Service` a toujours un `mef_service_id`") doit être imposée séparément au niveau du modèle (`nullable=False`, `@constrains()`) — `ui.json` ne fait que guider l'utilisateur vers le bon flux, il ne remplace jamais la validation métier.

**Sélection d'office de l'unique ligne (2026-12-30, décision 12 de `proposition_pre_rentree.md`)** :
une liste principale qui **pilote** une fiche ou une liste de détail, qui n'affiche **qu'une** ligne
enregistrée et où rien n'est sélectionné, sélectionne cette ligne d'elle-même ; les panneaux qu'elle
pilote se chargent comme après un clic. Aucune clé à poser : le contrôleur d'écran en décide d'après
la forme de l'écran (`useListFormScreen.ts::masterAutoSelectSingle`, prop `autoSelectSingle` de
`GenericList`) ; `listConfig.autoSelectSingle: false` l'interdit pour un écran où ce serait gênant.
La règle (`useListSelection.ts::autoSelectSingleRow`) se vérifie à chaque arrivée de lignes
(ouverture, filtre, recherche, suppression qui ne laisse qu'une ligne) : une désélection de
l'utilisateur tient donc jusqu'au prochain rechargement. Rien en regroupement ni en arbre, ni quand
une sélection est demandée (URL, copies d'une duplication), ni pour une ligne en cours d'ajout. Sur
**téléphone**, pas de sélection d'office : ouvrir la fiche la ferait passer devant la liste
(`usePanelFocus.ts`) ; l'utilisateur reste sur la liste et touche la ligne. Testé :
`GenericList.autoSelectSingle.test.ts`.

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
  "label": "Répartitions",
  "listConfig": {
    "editableInline": true,
    "columns": {
      "occurrence_count": { "visibleByDefault": true, "label": "Occurrences" },
      "duration_minutes": { "visibleByDefault": true, "label": "Durée" },
      "periodicity": { "visibleByDefault": true, "label": "Périodicité" }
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

**Repli des étiquettes (`maxTagRows`, `SearchableMultiSelect`, 2027-01-01)** : au repos, seules les étiquettes qui tiennent sur `maxTagRows` lignes sont montrées, suivies d'un bouton « +N » (`aria-expanded`, nom « Afficher les N étiquettes masquées ») ; « +N », ou l'entrée dans le champ pour le modifier, déplie tout, « Réduire » replie. La ligne d'une étiquette se lit à sa position (`offsetTop`) : toutes sont montrées, mesurées, puis celles qui dépassent masquées par `v-show` — avant que le navigateur ne dessine (`nextTick`), sans clignotement —, et des étiquettes sont retirées tant que « +N » dépasse la dernière ligne permise. La mesure se refait quand les valeurs changent et quand la **largeur** du champ change (`ResizeObserver`, la hauteur variant avec le repli lui-même). Étiquettes repliées, le champ de saisie ne prend aucune place. Absent : toutes les étiquettes, comportement d'origine. Premier usage : la Fiche T (`CoursePopin.vue`, deux lignes), où une barrette de langues a dix parties de classe. Testé dans `SearchableMultiSelect.tagRows.test.ts` (positions simulées, happy-dom ne calculant aucune mise en page).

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
{"key": "student_ids", "label": null, "fullWidth": true, "readOnly": false,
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
- **Lier un enregistrement existant** : un bandeau dédié (`SearchableSelect`, affiché seulement si `manageMembership` et que l'ajout n'est pas désactivé), dont les choix sont cherchés au serveur (`name_search`, sans les éléments déjà liés — § 15.AS ; auparavant le cache `fkOptions` préchargé). Sélectionner une option lit la ligne choisie (`?ids=`, une requête) et émet `update:draftItems` (`onAttachExisting`, nouvelle fonction — distincte de `onAdd`, qui crée une ligne vierge et reste réservé au cas "enfant possédé").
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
      { "key": "total_hours", "field": "total_weekly_duration_minutes", "agg": "sum", "label": "Total heures (min)" }
    ],
    "matrix": {
      "field": "mef_id",
      "cell": { "type": "aggregate", "field": "total_weekly_duration_minutes", "agg": "sum" }
    }
  }
}
```

- `row` : un objet `{field, explode?, label?}`, ou un **tableau** de tels objets pour un groupement composé (cas 2 : `[{"field": "teacher_ids", "explode": true, "label": "Professeur"}, {"field": "subject_id", "label": "Matière"}]` — une ligne par couple (professeur explosé, matière), pas juste par professeur ; l'énoncé du cas 2 listait "professeur" ET "matière" comme deux colonnes fixes distinctes, ce qui n'a de sens que si elles forment ensemble la clé de groupement). Une colonne d'en-tête est générée automatiquement par dimension, dans l'ordre du tableau — pas besoin d'entrées `type: "label"` dans `columns`.
- `columns` : uniquement les mesures agrégées fixes (non explosées en colonnes), ex. "Total heures". Un seul type existe en pratique (`agg: "sum"` sur un champ numérique, y compris un champ `@exposed`) — les 4 cas validés n'ont jamais eu besoin d'un type `"field"`/`"label"` distinct, donc il n'a pas été construit (pas de code pour un besoin qui ne s'est pas présenté).
- `matrix.field` / `matrix.cell` : identique à la conception d'origine.
- `allowSelection` (vrai par défaut) et `selectionLabel` : cases à cocher et barre d'actions
  groupées ; le compteur dit « N lignes sélectionnées », ou le texte de `selectionLabel` (clé de
  libellé traduite par le serveur, `%{count}` remplacé : « Services sélectionnés : %{count} » pour les
  trois tableaux de services). La sélection se nomme `selectedRecordIds` : le pivot porte sur
  n'importe quelle ressource (audit GEN-6 point 5).
- `frozenColumns` : nombre de premières colonnes figées à gauche au défilement horizontal, comptées
  parmi les en-têtes de ligne puis les mesures fixes (`columns`), jamais parmi les colonnes
  explosées ; même nom que `listConfig.frozenColumns`. Le pivot ne déclare pas de largeurs : elles
  sont mesurées dans le tableau rendu (`ResizeObserver`).
- `showColumnTotals` : ligne de total en pied de tableau, collée en bas de la zone qui défile ; même
  nom que `listConfig.showColumnTotals`. Chaque enregistrement y compte **une fois** par colonne,
  même quand une dimension de ligne est explosée (`explode`) : un service à deux enseignants occupe
  deux lignes, mais ses heures ne comptent qu'une fois, si bien que le total n'est alors pas la
  somme des cases affichées. Seuls comptent les enregistrements présents dans le tableau (toutes
  les dimensions de ligne renseignées). En mode `read_group`, une troisième requête groupée sur la
  seule colonne explosée, avec le domaine `[[champ de ligne, "!=", false], …]`, donne ces totaux ;
  sinon, ils sont calculés sur les lignes lues. Pas de total pour une case « liste ».
- **Filtrer** (2026-12-31) : `domain`, filtre fixe du ui.json, appliqué à toute lecture du tableau ;
  `predefinedFilters`, filtres prédéfinis du bouton « Filtrer » des listes, **réutilisé tel quel**
  (`GenericListFilterPicker`, `list/useListFilters.ts` : OU dans un groupe, ET entre groupes,
  filtres personnalisés enregistrés et leur fenêtre, application d'office). Le domaine actif (fixe ET
  cochés) part dans chaque `read_group`, ou dans la lecture des lignes ; un changement de filtre relit
  le tableau sans le sablier. **`showFilterWidget: false`** retire le bouton (même clé que
  `listConfig.showFilterWidget`) ; le domaine fixe reste appliqué. Une ressource virtuelle, que le
  serveur ne sait pas filtrer, n'a ni bouton ni domaine. Le choix n'est pas gardé dans l'adresse.
- **Colonnes** : bouton « Colonnes » (`pivot/PivotColumnPicker.vue`, retiré par
  **`showColumnPicker: false`**) — chaque valeur de colonne à cocher, rangée par groupe, « Tout
  afficher », et deux interrupteurs, colonnes vides et lignes vides, dont `hideEmptyColumns` et
  `hideEmptyRows` donnent l'état de départ. Une case est vide sans valeur (0 h pour une case agrégée)
  ou sans rien à lister (case « liste » : « — ») ; une ligne est vide quand toutes ses cases dessinées le
  sont. **Masquer n'est pas filtrer** : une colonne masquée compte encore dans le sous-total de son
  groupe, dans les colonnes fixes et dans la ligne de total ; seuls les filtres changent les nombres.
  Rien n'est gardé d'une visite à l'autre, comme les colonnes d'une liste. Quand ni « Filtrer » ni
  « Colonnes » ni une sélection n'est là, la barre d'outils disparaît.
- **Ordonner et regrouper les colonnes** : `matrix.orderBy`, champs de la ressource qui ordonnent les
  colonnes avant leur libellé ; `matrix.groupBy`, champ qui les range sous un en-tête commun, avec un
  **sous-total « Σ »** en fin de groupe (aucun pour un groupe d'une seule colonne) ; chaque groupe se
  plie (une colonne, son sous-total, sur les deux lignes d'en-tête) et se déplie d'un clic sur son
  en-tête ; `matrix.groupsFolded` les plie au chargement. Une case « liste » ne s'additionne pas :
  un groupe déplié n'a pas de colonne « Σ » ; plié, sa colonne réunit les valeurs de ses cases, en
  étiquettes sans doublon (ex. les professeurs d'une discipline pour tout un niveau), avec son
  crayon : la même fenêtre que celle d'une case, sur les enregistrements de toutes les colonnes du
  groupe, titrée « ligne — groupe », la colonne explosée (ex. la classe) ajoutée en tête pour les
  distinguer. Bouton
  **« Regrouper les colonnes »** (`pivot/PivotGroupByPicker.vue`) : un seul regroupement à la fois,
  parmi `matrix.groupByChoices` (champs de la ressource), ou aucun ; `matrix.groupBy` est celui du
  chargement ; sans `groupByChoices`, pas de bouton. Changer de regroupement relit les colonnes et
  remet les groupes dans leur état de départ. Ordre et groupes viennent du serveur, en une
  requête `read_group` sur la colonne explosée, son groupe et ses clés d'ordre (`orderby`), qui porte
  aussi les totaux du pied : un lien s'y range dans l'**ordre déclaré de sa cible** (§ 5.I,
  `name_order_keys` : le niveau suit son `sequence`, 6EME avant TERMINALE). Les sous-totaux additionnent
  les cases du groupe : chaque enregistrement n'a qu'une valeur de colonne. Une ressource virtuelle lit
  le groupe dans ses lignes, et ses colonnes restent par libellé. Logique pure dans
  `pivot/pivotColumns.ts` (ordre, groupes, pliage, colonnes masquées ou vides), testée seule.
- Exemple, Pré-rentrée › Besoins › Heures par discipline / MEF : `matrix.groupBy` et
  `matrix.orderBy` sur `ref_grade_id`, groupes pliés au chargement (une colonne par niveau),
  filtres « Sans enseignant / Avec enseignant » et « Alignés / Non alignés ». Les trois autres
  tableaux de services (heures par professeur / division, professeurs et répartitions par
  discipline / division) rangent leurs classes par niveau de la même façon, dépliées, avec
  colonnes figées, ligne de total et les mêmes filtres ; les quatre proposent de regrouper par
  niveau ou par établissement (`school_id`) — sauf « Sans enseignant » là où les lignes
  sont les enseignants, qui donnerait un tableau vide ; un filtre par
  établissement passe par un filtre personnalisé sur `school_id` (les identifiants d'établissement
  sont des données, pas du ui.json). Maquettes dans
  [archive/proposition_pivot_filtres/](../archive/proposition_pivot_filtres/).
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

**3bis. Le contrat `widgetParams` en détail** — mécanisme récurrent mais jamais expliqué de bout en bout jusqu'ici (voir `TimeslotPickerField.vue`/`ClockTimeField.vue`, `wizards/grid_settings.py`, pour un exemple concret) :

- **Déclaration** : un littéral JSON figé au même endroit que `"widget": "nom_du_widget"` — dans le dict `info={}` d'une colonne backend (ex: `GridDaySettings.hour_day_start_minutes_after_midnight`), dans le dict d'un champ d'étape de wizard (`__actions__`), ou dans `listConfig.columns[clé].widgetParams` d'un `ui.json`. Le moteur générique (`generic.py`) le propage tel quel jusqu'au frontend (schéma OpenAPI pour un champ backend, JSON de l'action pour un wizard) — **aucune transformation en chemin**, c'est le MÊME objet qui atterrit, inchangé, dans la prop `widgetParams` du composant résolu par le registre (`getWidgetForContext`).
- **Ce que `widgetParams` EST** : de la configuration **statique**, identique pour chaque ligne/instance de ce champ. `{"includeEmpty": true}` (`TimeslotPickerField.vue`) ou `{"minField": "start_display_min_minutes_after_midnight", "maxField": "start_display_max_minutes_after_midnight"}` (`ClockTimeField.vue`) sont rigoureusement les MÊMES objets sur les 20 lignes d'un `list_preview` — rien dans `widgetParams` ne varie ligne par ligne.
- **Ce que `widgetParams` N'EST PAS** : une valeur dynamique. `{"minField": "..."}` ne transporte PAS la borne elle-même — seulement le **nom** du champ qui la porte. Un widget qui a besoin de la valeur COURANTE d'un champ frère (celui de la MÊME ligne, pour un champ qui change à chaque ligne) va la chercher lui-même, à l'exécution, dans `parentRecord` — la cinquième prop du contrat commun (`modelValue`, `field`, `widgetParams`, `disabled`, `parentRecord`) — en utilisant le nom que `widgetParams` lui a fourni : `props.parentRecord?.[props.widgetParams.minField]`. C'est cette indirection (le nom est statique dans `widgetParams`, la valeur — ici calculée côté serveur — est dynamique dans `parentRecord`) qui permet à un seul `widgetParams` déclaré une fois de rester correct sur toutes les lignes, et au widget de rester générique (aucune connaissance métier de ce qu'il borne).
- **D'où vient `parentRecord`, selon le contexte de rendu** : même nom de prop, deux sources différentes selon où le widget est monté — pour un champ de formulaire classique (`GenericForm.vue`), c'est le modèle réactif LOCAL du formulaire entier (`gridProps.localModel`, donc potentiellement les valeurs d'AUTRES champs du même formulaire, y compris non encore enregistrées) ; pour une cellule de tableau (`GenericList.vue`/`GenericListRow.vue`), c'est la LIGNE courante (`item`) — jamais le formulaire ou la ligne d'à côté. Un widget déclaré `contexts: ['list', 'form']` (comme `timeslot_picker`/`clock_time`) doit donc rester correct dans les deux cas, sachant que `parentRecord` n'y désigne pas la même étendue.
- **Imbrication à deux niveaux (`list_preview`)** : `widgetParams.columns` d'un champ `list_preview` (ex: `_DAY_ROWS_WIDGET_PARAMS` de `wizards/grid_settings.py`) est lui-même un tableau où CHAQUE entrée peut porter son propre `widget`/`widgetParams` — un `widgetParams` de premier niveau (celui du champ `day_rows`) qui configure `GenericList`, contenant des `widgetParams` de second niveau (ceux de chaque colonne) qui configurent le widget de CHAQUE cellule éditable de cette colonne.
- **Fiche qui contient un `list_preview` (`relationParent`, 2026-12-31)** : comme
  `OwnedRelationField.vue`, `ListPreviewField.vue` pose sa fiche (`parentRecord` : l'enregistrement
  du formulaire, ou le brouillon d'un assistant) sur chacune de ses colonnes ; le domaine d'une
  colonne peut donc lire `{"field": "parent.<champ>"}`. Premier usage : les listes de l'étape 1 de
  « Décomposer le cours », limitées aux ressources du cours (`[["id", "in", {"field":
  "parent.group_ids"}]]`). Testé dans `widgets/ListPreviewField.test.ts`.
- **Ne pas confondre avec `readOnlyExpr`/`requiredExpr`** : mécanisme voisin mais séparé — une condition déclarative (domaine, § 5.F) évaluée sur le même `parentRecord`, mais ce n'est PAS transporté par `widgetParams` (ce sont des clés dédiées, `readOnlyExpr`/`requiredExpr`, lues directement par `GenericForm.vue`/`GenericList.vue` avant même de déléguer au widget).

**Régression rencontrée en étendant ce registre à `GenericList.vue`** : `widget` est déclaré au niveau du **modèle** (dict `info`, ex: `Division.mef_links` → `"widget": "many2many_ordered_list"`), donc valable pour *toute* vue affichant ce champ — mais un widget conçu pour l'espace généreux d'un formulaire (une mini-table éditable complète, ex. `Many2ManyOrderedList.vue`) n'est pas adapté à une cellule de tableau compacte. Faire honorer `widget` en liste sans distinction a fait apparaître ce mini-tableau en pleine cellule dans la colonne "Effectifs par MEF" de la liste "Classes" — d'autant plus visible que `mef_link_ids` porte *aussi* `resource`+`parentField` (relation possédée), donc avant ce changement il retombait correctement sur `OwnedRelationField` (tags + crayon), un rendu compact déjà adapté à la liste ; le registre codé en dur avec priorité absolue a court-circuité ce repli. Correctif : chaque entrée du registre porte désormais un `contexts?: ('list' | 'form')[]` (défaut `['form']` uniquement — un widget doit *demander* explicitement le support liste plutôt que s'y retrouver par accident), via `getWidgetForContext(name, context)` plutôt qu'un accès direct au registre.

**4. Migration du wizard de décomposition de cours, comme validation du mécanisme** : l'ancien `CourseCompositionWizard.vue` (bespoke, supprimé) est devenu 2 étapes déclarées sur `Course.__actions__`, initialement portées par 2 widgets dédiés (`CourseCompositionMapping.vue`, `CourseCompositionPreview.vue`) — **eux-mêmes supprimés depuis**, voir point 4bis.

**4bis. Suppression des 2 derniers widgets dédiés — le wizard de composition devient 100% générique** : les deux widgets du point 4 ont été remplacés par des champs génériques, fermant la seule exception qui restait à la philosophie "config plutôt que composant" de ce projet. Trois capacités génériques ont dû être ajoutées pour y arriver, chacune réutilisable au-delà de ce wizard :
- **Colonnes `list_preview` résolvant leurs options FK par `resource`** (`ListPreviewField.vue`) : jusqu'ici, une colonne FK d'un `list_preview` (comme de tout `GenericList`, voir `GenericListRow.vue::getFieldDef`) ne résolvait ses options que depuis un tableau `options` **statique**, jamais depuis un fetch dynamique par `resource` — obligeant tout wizard à précharger lui-même ces options dans un widget bespoke (c'était tout le rôle de `CourseCompositionMapping.vue`). `ListPreviewField.vue` le fait maintenant lui-même : toute colonne déclarant `resource` sans `options` statique est résolue via `useGenericCache(resource)`, un seul appel par ressource distincte référencée. Les lignes de mapping (`teacher_ids`, `subject_id`, `group_ids`/`class_part_ids`/`division_ids` en exclusion mutuelle via `readOnlyExpr` croisé, `classroom_ids`) et le tableau d'aperçu des cours enfants (`children_vals`) sont ainsi de purs champs `list_preview` configurés par `widgetParams.columns`, sans plus aucun code Vue spécifique à ce wizard.
- **`dynamicOptionsFilter.recordIdQueryParam`** (voir §15.R) : le choix du mode de répartition temporelle (1-9, grille de cartes cliquables dans l'ancien widget) devient un `<select>` FK classique sur une nouvelle ressource virtuelle, `CompositionModeOption` (`TransientModel`, `composition_mode.py`, `__tablename__ = "composition_mode_options"` — auto-enregistrée par `generic.py::MODEL_MAP` comme tout modèle, aucune registration manuelle). Son `read()` a besoin de DEUX filtres simultanés (le mapping en cours de saisie ET le cours en décomposition), alors que `dynamicOptionsFilter` ne portait jusqu'ici qu'un seul filtre issu d'un champ frère — `recordIdQueryParam` ajoute un second filtre statique, l'id de l'enregistrement en cours d'édition lui-même (`widgetParams.recordId`, déjà injecté par `GenericWizard.vue` pour tout champ d'étape). Corrigé au passage : le fallback de layout sans `formConfig.fields` explicite (celui qu'utilisent tous les wizards, `GenericForm.vue::layoutTree`) ne recopiait jamais `dynamicOptionsFilter` du `FormField` vers son `LayoutElement` — `dynamicOptionsFilter` n'avait donc, dans les faits, jamais pu fonctionner sur un champ de wizard avant ce correctif.
- **Cohérence des modes entre lignes (`crossRowExclusiveColumn`, `crossRowMaxRowsByMode`)** : dans la colonne des classes (`division_targets`, entrées `{id, mode}`), une classe ne porte qu'un mode dans tout le tableau et un dédoublement se limite à deux lignes (`ListPreviewField.vue::applyCrossRowRules`, miroir du contrôle serveur `CompositionModes._validate_division_target_coherence`). Quand on change le mode d'une classe déjà présente sur une ligne, cette ligne fait foi : la classe est retirée des lignes qui la portent dans un autre mode. Une classe qu'on vient d'**ajouter** arrive avec le premier mode de la liste (« Partie de classe », `SearchableMultiSelect.vue`) : si elle figure déjà sur une autre ligne, elle prend le mode qu'elle y porte (correctif du 2026-12-30 ; auparavant elle évinçait l'autre ligne, ce qui rendait impossible la saisie d'un dédoublement ou d'une classe entière sur deux lignes). Tests : `ListPreviewField.crossRow.test.ts`.
- **Sérialisation JSON des filtres non scalaires** (`fetchGenericList`, `api.ts`) : un filtre dynamique portait jusqu'ici toujours une valeur scalaire (`String(value)` suffisait) — le mapping est un tableau d'objets, sérialisé désormais en JSON avant l'URL-encodage (lu côté serveur via `json.loads` dans `CompositionModeOption.read()`).

**Écriture différée jusqu'à la confirmation finale, en miroir du wizard Grille horaire (§5.D)** : à l'occasion de cette suppression, le wizard a aussi été aligné sur le patron "aucune écriture avant confirmation" déjà établi par `wizards/grid_settings.py` — jusqu'ici, "Générer l'aperçu" créait déjà pour de vrai (via `find_or_create_group`/`find_or_create_partition`) toute `Partition`/`ClassPart`/`Group` nécessaire, avec un `rpc_cancel_composition` chargé de nettoyer ces écritures intermédiaires si l'utilisateur abandonnait le wizard — mécanisme qui fuyait silencieusement pour un cours pas encore composé (`is_composed=False`, cas pourtant explicitement supporté). `find_or_create_group`/`find_or_create_partition` (`group.py`) sont désormais scindées en une moitié `find_*` (lecture seule, réutilisable pour un aperçu) et la façade `find_or_create_*` (réservée à la matérialisation). En aperçu, toute ressource introuvable reçoit un **jeton virtuel déterministe** (`CompositionModes._partition_token`/`_group_token`, dérivé de la division/matière ou de l'ensemble des parties de classe — stable d'une régénération à l'autre, donc jamais dupliqué) plutôt qu'un id réel, porté par `pending_class_parts`/`pending_group` sur chaque ligne de `children_vals` ; `rpc_save_composition` les résout pour de vrai (`CompositionModes.materialize_pending_resources`) juste avant de créer chaque enfant — le seul moment où ces ressources existent réellement. `rpc_cancel_composition` est désormais un pur no-op : il n'y a structurellement plus rien à nettoyer, la classe de bug entière disparaît plutôt que d'être corrigée au cas par cas.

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
  ressources partagées, et lève `PlacementConflictError` : une `AppError` de code
  `PLACEMENT_CONFLICT` (409, § 18.J), qui reste aussi une `ValueError` (message du premier conflit),
  avec `details.conflicts` (les cours gênants) et `details.course` (le cours refusé et la place
  demandée : `id`, `name`, `timeslot_id`, `week_type`, `duration_minutes` ; absent pour un cours que
  la requête créait, qui n'existera plus après l'annulation).
- **Salle ajoutée seule à un cours placé** (audit d'architecture, SEP-1, vérifié le 2026-12-30) :
  `validate_placement_conflicts` ne se déclenche que quand le **cours** change ; une exigence de
  salle-feuille créée seule (`POST /api/generic/course_classroom_requirements`, liste intégrée,
  import) échappait au contrôle (test écrit, il passait). `CourseClassroomRequirement.
  _check_room_not_double_booked` applique la même requête `_conflict_query_builder`, restreinte à
  cette salle, et lève la même `PlacementConflictError`. Ni exigence de groupe, ni cours non placé,
  ni ligne écrite par un calcul (attribut transitoire `_solver_result`, posé par
  `write_back_classroom_assignment_requirements` et jamais accepté de l'API) : le résultat d'un
  calcul n'est pas revalidé à l'enregistrement (décision SEP-1 du 2026-12-29). Tests :
  `backend/tests/test_api.py::test_room_*`.
- **Gestes de la grille = méthodes de `Course`** (audit d'architecture GEN-5, 2026-12-30). Les six
  routes `/api/timetable` de placement (`PUT courses/{id}`, `place-displacing`, `swap`,
  `swap-weeks`, `restore-places`, `reset`) existaient surtout pour renvoyer un 409 enrichi et
  répétaient le même `try/except/rollback`. Elles sont remplacées par des méthodes
  `@requires_access("write")` de `Course` (`models/course_placement_actions.py`, mixin
  `CoursePlacementActions`), appelées par le mécanisme générique des méthodes (§ 18.E) :
  `POST /api/generic/courses/{id}/call/<méthode>` (`set_placement`, `place_displacing`, `swap_with`)
  ou `POST /api/generic/courses/call/<méthode>` (`swap_weeks`, `restore_places`, `reset_placements`),
  corps `{"kwargs": {…}}`. Chacune rend `{status, courses}` (cours touchés et leurs enfants, même
  sérialisation que l'API générique). Jeton d'écriture et mode exclusif : ceux du routeur générique ;
  tout ou rien : l'appel d'une méthode d'instance annule la transaction sur erreur (`get_db` aussi) ;
  un chevauchement remonte tel quel en 409 `PLACEMENT_CONFLICT` par le gestionnaire unique.
  `set_placement` n'accepte que `timeslot_id`, `is_pinned`, `classroom_requirement_ids`,
  `week_type`, `duration_minutes` (le reste passe par la fiche, PATCH générique) ; une erreur de
  validation y est un 400 (`VALIDATION_ERROR`) comme partout, et non plus le 409 de l'ancienne route.
  `reset_placements` garde le contrôle « tous les cours » (`require_model_access(db,
  Course, "write")` du socle, § 18.F). Budget de requêtes : `test_query_budgets.py::
  test_grid_gesture_query_budget` (69 requêtes pour placer un cours, sans pente).
- **Réponse et fenêtre de conflit** : le front (`services/api.ts`) reçoit une `ApiError` de code
  `PLACEMENT_CONFLICT` ; le module `timetable_base` a enregistré pour ce code le comportement
  `timetable.ts::openPlacementConflict` (§ 15.AU), qui ouvre la fenêtre
  (`PlacementConflictDialog.vue`, montée à la racine par la couche `PlacementConflictOverlay.vue`)
  avec `details.conflicts` et `details.course` — **que le refus vienne de la grille, de la Fiche T ou
  du formulaire générique d'un cours** (PATCH : même 409 qu'à la grille, depuis SEP-6). La règle
  n'est jamais recopiée dans le navigateur. Depuis une fiche, la saisie part avec la place : voir
  « Retirer et placer depuis une fiche » ci-dessous.
- **Retirer et placer** : `Course.place_displacing {timeslot_id, displace_ids, week_type?,
  duration_minutes?}` retire les cours puis place celui-ci dans la transaction de la requête
  (`update()` ne fait que des flush ; la transaction est annulée sur erreur). Un cours épinglé n'est
  jamais retiré (400). S'il reste un conflit : rien n'est enregistré, 409 avec ce qui gêne encore, et
  la fenêtre se rouvre. Le replacement des cours retirés passe par le branchement `placeCourses` en
  `silent`, gel strict.
- **Retirer et placer depuis une fiche** (suivi de l'audit, décision n° 11, 2026-12-30) : la place
  **et** la saisie de la fiche dans la même transaction, tout ou rien. Choix : **élargir
  `place_displacing`** d'un argument facultatif `values` plutôt qu'une variante pour la fiche — un
  seul chemin pour retirer et placer, la grille et la Fiche T l'appellent sans `values`, et la
  validation des champs vient du socle. `values` (ce qu'envoyait le PATCH refusé) passe par
  `core/api/generic.py::form_update_values` : schéma de mise à jour de la ressource
  (`UPDATE_SCHEMAS`, même 422 `VALIDATION_ERROR` champ par champ que le PATCH), puis
  `prepare_update_values`, **le chemin d'écriture du PATCH générique, désormais partagé** (nettoyage
  `clean_payload`, champs d'un module désactivé, masques, confirmation à l'enregistrement — un modèle
  qui en demande une la verrait refusée en 409 `CONFIRMATION_REQUIRED`, `Course` n'en demande pas).
  Les valeurs sont validées **avant** tout retrait, puis écrites avec la place par **un seul**
  `self.update()` (droits d'écriture du domaine, `@constrains`, champs stockés : ceux de toute
  écriture) ; la place demandée l'emporte sur la même clé de `values`. Une erreur sur un champ annule
  toute la transaction, retrait des cours gênants compris. Jeton d'écriture et mode exclusif : ceux
  du routeur générique. **Front** : rattrapage d'un enregistrement refusé (§ 15.AU, point 3) —
  `updateGenericItem` lance `timetable.ts::recoverCourseWrite`, qui ouvre la fenêtre avec la saisie
  (`PendingConflict.values`, sans l'`id`) et fait **attendre** l'enregistrement de la fiche : après
  « Retirer et placer » réussi, il rend la fiche relue (`fetchGenericItem`) — l'écran la traite comme
  un enregistrement réussi (fiche plus « modifiée », ligne de liste à jour) ; un conflit restant
  rouvre la fenêtre en gardant la saisie ; une autre erreur est affichée et l'enregistrement échoue
  sans second message (`handled`) ; « Annuler » et « Échanger » (qui ne pose que les places)
  n'enregistrent pas la fiche. La notification n'offre pas « Annuler » (`restore_places` ne remet
  que des places). Concerne tout enregistrement par le PATCH générique d'un cours existant :
  formulaire, ligne de liste, fenêtre d'une fiche, champ de la Fiche T.
- **Échanger** : `Course.swap_with {other_id, timeslot_id, week_type?}` :
  l'autre cours est d'abord retiré, celui-ci posé à la place visée, puis l'autre posé à l'ancienne
  place de celui-ci (avec sa semaine, si les deux sont en quinzaine) — ou laissé dans les cours à
  placer si celui-ci n'était pas placé. Tout ou rien.

- **Inverser A et B** : `Course.swap_weeks {course_ids}` retire tous les cours
  puis les replace avec l'autre semaine, dans la même transaction — les changer un par un ferait
  passer la paire par un état où les deux cours sont dans la même semaine, que le contrôle refuse.
- **Durée à la souris** : `Course.set_placement` accepte `duration_minutes` (avec `timeslot_id` pour
  le bord haut) et passe par le même contrôle, donc la même 409 ; `place_displacing` accepte aussi
  `duration_minutes`. Côté grille, `CourseCard.vue` mesure un pas
  (hauteur de la carte / nombre de pas), arrondit le déplacement du pointeur au pas, redessine la
  carte pendant le geste et n'émet qu'au relâchement (`resize`, en minutes). Les poignées sont des
  `mousedown` avec `preventDefault`, ce qui empêche le glisser-déposer HTML5 de la carte de partir.

Tests : `backend/tests/test_api.py` (liste complète, retrait-placement, refus d'un cours épinglé,
conflit restant annulé, échange, inversion des semaines, durée, même 409 par le PATCH générique,
cours en création sans place à reprendre, droit d'écriture exigé) ;
`test_client_solve_lease.py::test_grid_gesture_keeps_the_exclusive_mode_and_the_write_token` ;
`PlacementConflictDialog.test.ts`, `timetable.conflict.test.ts`, `CourseCard.resize.test.ts`,
`CoursePopin.footer.test.ts`. Retirer et placer depuis une fiche : `test_api.py::
test_place_displacing_saves_the_form_values_with_the_place`, `…_with_a_refused_form_value_writes_nothing`
(422 et `@constrains`), `…_with_form_values_needs_the_write_right` ;
`test_client_solve_lease.py::test_place_displacing_with_form_values_keeps_the_exclusive_mode_and_the_write_token` ;
`timetable.conflict.test.ts` (« PLACEMENT_CONFLICT à l'enregistrement d'une fiche »).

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

**Filtre « Élèves »** : la méthode de lecture `timetable` de l'élève
(`timetable_base/models/student.py`, extension de `Student`), appelée par le mécanisme générique
(`POST /api/generic/students/{id}/call/timetable`, `fetchStudentTimetable` dans
`modules/timetable_base/api.ts` ; route `GET /api/timetable/students/{id}/timetable` jusqu'au
2026-12-30, § 18.F ; élève lu par l'appel générique avec ses droits — 404 `NOT_FOUND` hors de
portée —, `@requires_access("read")` sur `students`, droit de lecture des cours) renvoie l'élève (nom, classe, groupes), la date retenue et les
morceaux de `student_timetable.fragment_rows` — créneau de début, durée, semaines, partiel — à la
date de `timetable_date` (aujourd'hui, ou le début de la plus ancienne période). L'impression
(`reports/timetable.py::_student_pages_for`) prend la même date et les mêmes morceaux posés sur la
grille (`placed_fragments`) : les deux ne divergent pas. Côté
écran, l'élève est un cinquième type de ressource (`timetable.ts::RESOURCE_LISTS.student`), donc
ordre, en-têtes de grille et ◀ ▶ viennent seuls ; `studentTimetables` est rechargé à chaque
changement de la signature des cours (id, créneau, durée, semaine) et `studentCourses` en fait des
copies de cours marquées `student_piece` (`modules/timetable_base/types.ts`). `TimetableGrid.vue::displayedItems`
les ajoute aux cours affichés, `belongsTo` range un morceau dans la seule grille de son élève, et
les chevauchements sont calculés par clé de morceau (deux morceaux d'un même cours). Le sélecteur
réutilise `ResourceFilterPicker` avec l'option `group` (en-têtes par classe, recherche sur le
groupe). Le bandeau passe par l'emplacement `banner` de `GridContainer`. Tests :
`test_student_course_adjustment.py::TestGrilleDeLEleve`, `test_api.py::test_student_timetable_for_the_viewer`,
`test_access_control.py::TestStudentTimetableMethod`, `modules/timetable_base/api.test.ts`,
`ResourceFilterPicker.test.ts`, `CourseCard.resize.test.ts`.

**Annuler un geste** : chaque geste de `timetable.ts` note avant l'appel la place des cours touchés
(`snapshotPlaces` : créneau, semaine, durée) et passe à `refreshScoreAndNotify` (ou à `notify`) une
`UndoEntry` ; `offerUndo` en fait le bouton « Annuler » de la notification et la mémorise dans
`lastUndo`, que Ctrl+Z (`TimetableView.vue`) rejoue par `undoLast` ; celle-ci ferme la notification du
geste (`notify` renvoie son identifiant, `AppHost.dismissNotification` la retire). Rendre une place passe par
`Course.restore_places` (`POST /api/generic/courses/call/restore_places`) : tous les cours sont retirés, reçoivent semaine et
durée, puis sont reposés, en une transaction (un échange s'annule sans chevauchement
intermédiaire ; conflit : 409, rien n'est enregistré). Duplication et création s'annulent par
`deleteGenericItems`. Tests : `timetable.undo.test.ts`, `test_api.py::test_restore_places_*`.

### P. Layout à Onglets Générique (`notebook`/`page`, façon Odoo)

**Le besoin** : le formulaire Enseignant, largement enrichi (état civil, coordonnées, dossier administratif...), ne tient plus dans un unique formulaire à défilement — il faut un découpage en onglets, entièrement piloté par `ui.json` comme tout le reste du moteur de formulaire générique, sans composant Vue dédié à écrire pour chaque nouveau formulaire à onglets.

**Déclaration** : deux nouveaux types de `LayoutElement` (`GenericForm.vue`), au même niveau que `field`/`group`/`separator`/`newline` — un `notebook` contient une liste de `page`, chaque `page` porte un `label` (libellé de l'onglet ; `string` avant l'audit GEN-4) et une liste `children` d'éléments de layout **quelconques** :
```json
{
  "type": "notebook",
  "children": [
    { "type": "page", "label": "État civil", "children": [ { "type": "group", "children": [...] } ] },
    { "type": "page", "label": "Dossier administratif", "children": [ ... ] }
  ]
}
```
`parseLayoutElement()` traite `notebook`/`page` avec exactement la même récursion générique que `group` (parse chaque enfant quel que soit son type) — l'imbrication est donc native et non un cas spécial à coder : un `group` dans une `page`, ou un `notebook` dans un `group`, fonctionnent sans code supplémentaire.

**Rendu (`form/FormNotebook.vue`, § 15.AX)** : un groupe rend une instance imbriquée de `FormLayoutGrid` ; un notebook a besoin en plus d'un état — l'onglet actif, tenu par la fiche (`FormContext.notebookActiveIndex`, pour que la validation bascule sur l'onglet d'un champ requis resté vide). `FormNotebook` rend la barre d'onglets puis la **seule page active**, par une instance imbriquée de `FormLayoutGrid` (emplacement `page`, même mécanisme que `group`).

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
`gridConfig`), rendue par `ScreenView` (ex-`ModulePanel`, § 15.AV) comme tout panneau. Le nœud n'est adossé à aucun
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
`:has(> .form-notebook--panel-page:nth-child(n))`) ; un bandeau conditionnel masqué n'est pas
dans le DOM, donc pas compté (2027-01-01 : la fiche d'un cours non composé laissait sinon la grille
de l'onglet « Contraintes fixes » s'arrêter avant le bas de la fenêtre).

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
- **Par défaut** (`type === 'binary'` sans `widget` déclaré, `BinaryFileField.vue`) : bouton **Parcourir…**, nom de fichier / état, puis boutons Télécharger / Effacer (upload via `<input type="file">` + `FileReader`, remplace la valeur existante). L'ordre n'est pas arbitraire : « Parcourir… » est la seule action toujours disponible, et la seule qui ait un sens sur un champ vide — elle est donc placée en tête et nommée en toutes lettres, là où une icône seule se faisait rejeter à l'extrême droite par le `flex: 1` du nom de fichier. Télécharger reste offert en lecture seule (consulter n'est pas modifier), Parcourir et Effacer non. C'est le widget du type `binary` du registre (§ 15.AW) : le comportement de **tout** champ binaire qui ne demande rien de plus.
- **Spécialisé** (`info={"widget": "image"}`, `ImageField.vue`) : ajoute un aperçu `<img>` au-dessus des mêmes actions Télécharger/Effacer/Parcourir, en réutilisant `BinaryFileField.vue` tel quel plutôt que de dupliquer sa logique. Enregistré dans `widgets/registry.ts` (`contexts: ['form']`, variante de cellule `ImageThumbnail.vue`, § 15.AW) : le widget déclaré passe avant celui du type.

**Cellule de liste** : un champ `type === 'binary'` n'affiche **jamais** le contenu du fichier — seulement un badge de présence (« 📎 Fichier » / « — », variante de cellule `BinaryBadge.vue`), une photo (`widget: "image"`) une vignette (`ImageThumbnail.vue`). `ImageField` ne peut pas s'y substituer : l'entrée `image` n'a que `'form'` dans ses `contexts`, la cellule prend sa variante (§ 15.AW).

**Ce que ça garantit** : un futur champ "pièce jointe" quelconque (PDF, tableur...) réutilise `type: "binary"` sans rien écrire de nouveau ; seul un besoin d'aperçu visuel spécifique justifierait un nouveau widget dans le registre, sur le modèle d'`ImageField.vue`.

**Jamais dans une liste** (§ 15.AR, audit FRONT-7) : une colonne binaire est chargée à la demande et
seule la fiche la renvoie ; une image a en plus une vignette de 128 px et son empreinte
(`<champ>_128_version`), calculées à l'enregistrement. La colonne photo d'une liste et les avatars des
relations affichent la vignette, servie par `/api/avatar/…`.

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
- `GenericList.vue` : nouvelle prop `initialSelectedIds?: (string|number)[]`, appliquée **une seule fois par chargement de ressource** (flag `hasAppliedInitialSelection`, réarmé au changement de `title`) dès que `items` se peuple — en respectant `listConfig.allowMultiSelect` (une vue à sélection unique ne garde que le premier id valide, comme un clic simple). Le `watch(selectedIds)` déjà existant émet alors `selection-change` normalement : **toute la chaîne avale (panneau détail maître/détail, `PreferenceGrid`, formulaire) réagit sans modification**, exactement comme pour un clic utilisateur — aucun état parallèle à maintenir. Une liste **regroupée ou en arbre** servie par le serveur n'a pas de lignes de page (ses lignes sont celles des groupes) : la restauration est donc aussi relancée à la fin du chargement, avec les identifiants demandés (`useListSelection.ts`, 2026-12-31 — sans quoi `?id=` était perdu sur l'écran MEF et « Services par classe », regroupés par niveau). Un identifiant demandé qui n'est pas sur la page est d'abord **vérifié au serveur** (`ids=…&fields=id`, comme après une suppression) : seuls ceux qui existent sont sélectionnés. Sans cette vérification, un `?id=` inconnu (lien d'une autre base, ligne supprimée) donnait une sélection fantôme — « 1 sélectionné(s) » sans ligne cochée, et un panneau détail filtré sur rien (2026-12-31). La ligne ainsi sélectionnée est ensuite **amenée à l'écran** si elle est hors de vue (`GenericList.vue::revealSelectedRow`, compteur `revealRequest` de `useListSelection.ts`, 2026-12-31) : la zone défile pour la placer au milieu, une fois les lignes ou les groupes arrivés ; en fenêtrage virtuel, sa place se déduit de son rang. Rien ne bouge si elle est déjà visible, et l'essai est abandonné si elle n'est pas affichée (autre page, groupe replié) — jamais de défilement tardif.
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

**Jeton d'écriture — d'abord `WriteTokenMiddleware` (`core/write_token_middleware.py`, supprimé), aujourd'hui la dépendance `check_write_token` de `core/database.py` (§ 16.A), pas une vérification route par route** : doit envelopper aussi bien les endpoints génériques que les routes métier (`/api/timetable/*`, RPC), d'où un middleware plutôt qu'un `Depends()` posé au cas par cas. Attache l'en-tête `X-Write-Token` (valeur courante) à **chaque** réponse, lecture ou écriture. Pour les méthodes d'écriture (POST/PUT/PATCH/DELETE), rejette (409, avant même d'atteindre le handler) si le jeton envoyé par le navigateur diffère du jeton courant — un jeton **absent** n'est jamais rejeté (client qui ne participe pas encore à ce mécanisme, script interne, tests `TestClient`) : c'est un filet de sécurité additif, pas une authentification obligatoire. `CORSMiddleware` doit déclarer `expose_headers=["X-Write-Token"]` — sans ça, `allow_headers` autorise bien la requête à porter l'en-tête, mais le navigateur bloque silencieusement sa LECTURE côté JS sur la réponse.

Complémentaire, pas redondant, avec le mode exclusif : le jeton détecte "vos données sont périmées" (utile même en dehors de toute résolution, ex: modification faite par un collègue), le mode exclusif bloque "une résolution tourne là, maintenant, peu importe la fraîcheur de votre jeton" (utile pour une requête déjà en vol au moment où une résolution démarre).

**Frontend (`services/api.ts::apiFetch`, exporté)** : wrapper unique autour de `fetch()`. Utilisé par les ~20 fonctions du fichier (migration mécanique : seul le `fetch()` interne au wrapper lui-même reste un appel brut) **et** par tout appel `fetch()` fait ailleurs dans l'app (`App.vue`, `PreferenceGrid.vue`, `useTimeslotGrid.ts`, `TimetableGrid.vue`, `GenericForm.vue`) — aucun `fetch()` direct ne subsiste nulle part dans le frontend, y compris pour de simples lectures (`system_settings`, `period_types`, heatmap, schéma OpenAPI, `onchange`) : la détection *proactive* de péremption fonctionne donc désormais sur toute requête, pas seulement les écritures. Attache le dernier jeton connu sur chaque requête sortante ; sur chaque réponse, compare le `X-Write-Token` reçu à celui connu — un jeton différent (et un jeton déjà connu, pas le tout premier appel) déclenche un `CustomEvent('write-token:stale', {detail: {wasWriteAttempt}})` sur `window`, même pattern que `resource:mutated` (section 15.E). `App.vue` l'écoute une seule fois (`onMounted`) : `wasWriteAttempt` distingue une simple lecture devenue périmée (rechargement silencieux via `reloadAllData()`, aujourd'hui `dataLoading.reloadAll()`, `composables/appDataLoading.ts`, § 15.AT « Fraîcheur des données ») d'une écriture activement rejetée en 409 `WRITE_TOKEN_STALE` (notification explicite, donnée depuis SEP-6 par le comportement de ce code, § 15.AU, en plus du rechargement — l'utilisateur doit comprendre pourquoi son action n'a pas été appliquée, pas juste voir ses données changer sous ses yeux sans explication).

**Correctif : le panneau maître/détail actuellement affiché se rafraîchit désormais génériquement, quelle que soit la ressource.** `genericItems` (panneau maître, alimenté par `App.vue::loadGenericItems()`) et `detailListItems` (panneau détail, `loadDetailListItems()`) ne se rechargeaient auparavant que sur navigation (changement de `activeAdminModel`/`activeLeaf`) — jamais en réaction à une mutation externe (une popin ailleurs, la fin d'une résolution), quelle que soit la ressource affichée. C'était le même trou structurel que le handler `resource:mutated` juste au-dessus : les deux mécanismes ne rafraîchissaient que le jeu fixe de caches qu'`App.vue` possède directement (`schools`, `period_types`, etc.), jamais le panneau générique à l'écran.

Corrigé sans réécrire `GenericList.vue`/`GenericForm.vue` en consommateurs réactifs `useQuery()` (le refactor le plus "propre" dans l'absolu, mais qui aurait touché leur mécanisme interne de bout en bout, pour un gain marginal ici) : deux nouvelles fonctions dans `App.vue`, qui réutilisent telles quelles `loadGenericItems()`/`loadDetailListItems()`/`getDetailPanel()` déjà existantes (aucune modification de `GenericList.vue`/`GenericForm.vue`) —
- `refreshActiveGenericPanel()` : inconditionnel (si `activeTab === 'admin'`), rafraîchit maître puis détail (`await` séquentiel — `detailListItems` dérive de `genericItems`, le rafraîchir avant serait une lecture obsolète). Appelé depuis `reloadAllData()` (aujourd'hui `reloadAll`, `composables/appDataLoading.ts`), donc déclenché par `write-token:stale` : un jeton périmé ne dit pas précisément quelle ressource a changé, on rafraîchit large. Plus au démarrage depuis le 2026-12-31 (§ 15.AT, « Fraîcheur des données ») : l'écran affiché charge lui-même ses données.
- `refreshActiveGenericPanelIfMatches(resource)` : ciblé, appelé depuis le handler `resource:mutated` — ne rafraîchit que si la ressource mutée correspond effectivement au panneau maître (`resource === activeAdminModel.value`) ou détail (`resource === detailPanel?.resourceKey`) actuellement affiché.

**Fait, dans un second temps : `genericItems` (panneau maître) est passé d'un fetch impératif à une vraie source de vérité réactive (`useQuery`).** Avant : `queryClient.fetchQuery()` ponctuel + recopie manuelle dans une ref, redéclenché à la main à chaque site de mutation (le symptôme concret discuté plus haut : `schoolsList`/`genericItems`/`fkOptionsCache` comme copies indépendantes de la même donnée). Après : `genericListQuery = useQuery({queryKey: genericListQueryKey, ...})`, avec `genericListQueryKey` un `computed()` dépendant de `activeAdminModel`/des filtres du panel actif — la query se redéclenche nativement dès que sa clé change, plus besoin du `watch([activeTab, activeAdminModel])` qui existait pour ça. `genericItems`/`genericLoading` restent des refs "à plat" ordinaires (aucun site de lecture/mutation existant à toucher — patchs optimistes, ligne brouillon ajoutée localement, etc.), simplement synchronisées depuis `genericListQuery.data`/`.isLoading` via deux `watch()`. `loadGenericItems()` (tous ses appelants existants inchangés) ne fait plus qu'un `genericListQuery.refetch()`.

Bénéfice concret : `invalidateFkCache('teachers')` (qui invalide déjà `queryClient` sur le préfixe `['genericList', 'teachers']` pour ses propres besoins) rafraîchit désormais **aussi**, automatiquement, `genericItems` si un panneau Enseignants est ouvert ailleurs dans l'app — sans qu'aucun code n'ait eu besoin de le demander explicitement. Vérifié en conditions réelles (dérogation ponctuelle à la règle "pas de navigateur pour tester l'IHM", accordée pour ce refactor précis) : navigation, édition réelle avec sauvegarde serveur, et déclenchement manuel de `resource:mutated`/`write-token:stale` déclenchent chacun un refetch automatique du panneau actif, sans erreur console.

**Redondance réseau constatée puis réduite (pas éliminée à 100 %, par choix).** Juste après ce premier passage, une sauvegarde déclenchait 5 `GET /teachers` en cascade — deux causes distinctes, corrigées séparément :
- `invalidateFkCache(targetResource)` était appelée deux fois par sauvegarde : une fois explicitement dans `onSubmitGeneric`/`onUpdateGenericInline`/`onDeleteGeneric`, une seconde fois via le handler `resource:mutated` (qui l'appelle déjà inconditionnellement pour la ressource mutée). Les 5 appels directs redondants ont été supprimés (remplacés par un commentaire renvoyant vers l'appel fait par le handler) ; le seul qui n'était PAS redondant (`pendingDeleteCallback` dans `onDeleteGeneric`, chemin "suppression avec impact" — ne dispatche pas `resource:mutated`) a été conservé.
- `refreshActiveGenericPanel()`/`refreshActiveGenericPanelIfMatches()` appelaient `loadGenericItems()` (refetch forcé) plutôt que `queryClient.invalidateQueries()` (coalescent) — remplacé pour la fonction inconditionnelle (`refreshActiveGenericPanel`, seule utilisée par `write-token:stale`, où rien d'autre n'invaliderait la clé). **Non remplacé pour `refreshActiveGenericPanelIfMatches`** (utilisée par `resource:mutated`, où `invalidateFkCache` cascade déjà sur la même clé) : son propre `await queryClient.invalidateQueries(...)` reste le seul point de synchronisation fiable garantissant que `genericItems` est à jour avant que `loadDetailListItems()` (qui en dérive) ne s'exécute juste après — le supprimer aurait réintroduit la course déjà corrigée plus haut (`flush: 'sync'`), pour un gain marginal. Résultat mesuré après ces deux corrections : 3 `GET /teachers` par sauvegarde (au lieu de 5), toutes légitimes (le cache `fkOptionsCache` à 2 segments de clé et le cache `genericListQuery` à 3 segments — avec filtres — restent deux entrées de cache distinctes, jamais fusionnées).

**Piège rencontré en généralisant aux 7 autres caches "globaux" (`schoolsList`, `periodTypesList`, `periodsList`, `groupsList`, `classPartsList`, `materialsList`, `subjectsList`) — fait, via le même `bindGenericListQuery()`.** Appeler explicitement un refresh de ces 7 au montage (`reloadAllData()`, comme avant ce second passage) entrait en course avec DEUX autres déclencheurs simultanés visant la même clé de cache : le fetch automatique de `useQuery` lui-même (sans `enabled: false`, il fetch dès sa création) et `loadFkOptionsForModel()` (`watch` `immediate` sur `activeAdminModel`). TanStack Query annule tout fetch déjà en vol dès qu'un second est déclenché pour la même clé, peu importe le mécanisme (`refetch()` ou même `invalidateQueries()`) — observé en conditions réelles sous forme de `CancelledError` répétées au montage (bénignes, rattrapées par le `try/catch` de `refreshFkOptionsForResource`, mais bruyantes et révélatrices d'un vrai problème de conception). Correctif retenu, pas une rustine : supprimer purement et simplement l'appel explicite de `reloadAllData()` pour ces 7 — le fetch automatique de `useQuery` suffit au chargement initial, et une mutation externe reste rafraîchie via `resource:mutated` → `invalidateFkCache` (même clé exacte). Bénéfice additionnel identifié en creusant : un solve (déclencheur de `write-token:stale`, l'autre appelant de `reloadAllData()`) ne touche de toute façon jamais ces 7 ressources — les rafraîchir à cette occasion était un travail inutile depuis le début, pas seulement une source de bug.

*(Depuis le 2026-12-30, § 15.AT : la liste détail d'une ressource est servie par le serveur, avec le
domaine des valeurs du maître.)* `detailListItems` (panneau détail) restait, lui, sur son fetch impératif `api.fetchAllGenericItems()` classique — non converti en `useQuery()` réactif (son filtrage dépend de `genericItems`/`selectedParentIds`, une dérivation plus complexe qu'une simple clé de ressource ; resterait un candidat pour une prochaine itération si besoin).

**Chargement paresseux des 7 caches globaux, réellement au moment où la grille EDT en a besoin plutôt qu'à l'ouverture de l'app.** Les 7 (`schoolsList`, `periodTypesList`, `periodsList`, `groupsList`, `classPartsList`, `materialsList`, `subjectsList`) se chargeaient jusque-là inconditionnellement au montage, alors que 6 d'entre eux ne servent qu'à la grille EDT et aux panneaux admin qui la préparent — pas à l'écran d'accueil ni aux autres panneaux admin (Enseignants, Établissements, etc.), et rien ne garantit que la grille EDT restera la page d'accueil. `bindGenericListQuery()` accepte désormais un paramètre `enabled` optionnel : 6 des 7 appels passent `enabled: timetableTabActive` (`computed(() => activeTab.value === 'timetable')`) ; `schoolsList` reste inconditionnel — consommé aussi par `PreferenceGrid`/`PeriodTransitionManager`, deux panneaux de l'onglet admin, pas seulement de la grille EDT.

Deux bugs de course distincts trouvés et corrigés en vérifiant ce changement sur un onglet fraîchement ouvert, en arrivant directement sur une URL profonde admin (`/settings_root/referentiels_root/disciplines_setting`) :
- **`activeTab` valait `'timetable'` par défaut** (valeur figée du `ref`), corrigée seulement plus tard par `onLeafChange` une fois `NotebooksTree` monté et la feuille de l'URL résolue — trop tard : le `computed` `enabled` des 6 `useQuery` gérées avait déjà pu s'évaluer `true` à leur création. Corrigé en dérivant la valeur initiale directement depuis l'URL, de façon synchrone, sans attendre `NotebooksTree` : `const activeTab = ref<string>(parseLocationPath()[0] === 'timetable_root' ? 'timetable' : 'admin');`.
- **`GET /api/generic/periods` persistait malgré tout**, alors que `period_types`/`groups`/`class_parts`/`materials` avaient bien disparu — accompagné, en creusant, de `teachers`/`divisions`/`classrooms`/`courses` (absents de la liste des 7, donc sans rapport apparent). Racine trouvée en confrontant ce quintette à `schools_CreatePayload` : c'étaient exactement ses 5 relations possédées (`teacher_ids`, `division_ids`, `classroom_ids`, `course_ids`, `period_ids`) — **ces collections inverses ont depuis été retirées de `School`**, ce qui supprime la source de ce quintette mais ne rend pas le correctif ci-dessous caduc : il vaut pour n'importe quelle ressource par défaut. Cause réelle : `activeAdminModel` vaut `'schools'` par défaut (`ref('schools')`, jamais corrigé pour une feuille sans panneau `GenericList`/`GenericForm` comme `timetable_root`) et le `watch([activeAdminModel, openApiSpec], ..., {immediate:true})` déclenchant `loadFkOptionsForModel()` s'exécutait dès que `openApiSpec` finissait de charger — potentiellement avant que `onLeafChange` n'ait eu la chance de corriger `activeAdminModel` vers la vraie feuille ciblée par l'URL. Corrigé en ajoutant `activeLeaf` aux sources du watch et un garde `if (!activeLeaf.value) return;` : ce fetch n'a plus aucune raison de s'exécuter avant qu'une feuille réelle (URL profonde ou repli historique sur la première feuille de l'arbre) n'ait été résolue par `NotebooksTree` et traitée par `onLeafChange`.

**Comportement résiduel, non corrigé, sans rapport avec ce qui précède** : `loadFkOptionsForModel('schools')` continue de s'exécuter aussi en arrivant sur la grille EDT elle-même (`timetable_root` n'a pas de panneau `GenericList`/`GenericForm`, donc `onLeafChange` ne fait jamais évoluer `activeAdminModel` hors de son défaut `'schools'`) — préchargeant sans nécessité les options FK du premier panneau admin même quand aucun panneau admin n'a encore été ouvert. Le coût de ce résidu a fondu depuis que `School` ne porte plus ses cinq collections inverses : il ne reste que les clés étrangères propres de la fiche. Ce comportement précède ce chantier (le `watch` sur `activeAdminModel`/`openApiSpec` existait déjà, inconditionnel) — non traité ici, hors périmètre de la demande initiale (les 7 caches globaux).

**Unification complète : un seul endroit de persistance par collection `generic/*` dans toute l'app, pas seulement les 8 déjà migrées vers `useQuery`.** Avant ce passage, coexistaient trois mécanismes de cache distincts pour la même donnée : `queryClient` (TanStack Query, utilisé uniquement par `App.vue`), `fkOptionsCache` (un second cache géré à la main, sa propre clé `['genericList', resource]` à 2 segments — déjà la même que les 7 caches globaux, mais alimentée par une écriture manuelle distincte plutôt que par le cache lui-même), et une bonne dizaine de fetchs impératifs locaux, un par composant, chacun sa propre copie de la même donnée en mémoire navigateur (ex: `PreferenceGrid.vue` refaisait son propre `period_types`/`periods`/`system_settings`, `CourseCompositionPreview.vue` ses propres `periods`/`subjects`/`class_parts`/`groups`/`materials` — dupliquant exactement 5 des 7 caches globaux).

- **Clé canonique unifiée** (`genericCacheKey(resource, filters?)`, `composables/useGenericCache.ts`) : `['genericList', resource]` sans filtre, `['genericList', resource, filters]` avec — utilisée désormais PARTOUT (App.vue, tous les composants convertis). `genericListQueryKey` (panneau admin actif) omet maintenant le segment `filters` quand il est vide (cas de loin le plus courant) : ouvrir le panneau Enseignants et référencer `teacher_ids` comme FK ailleurs partagent désormais la MÊME entrée de cache et une seule requête réseau, au lieu de deux clés distinctes pour la même donnée non filtrée.
- **`useGenericCache(resource, filters?, enabled?)`** (nouveau composable) : wrapper `useQuery()` fin sur cette clé canonique, retourne `{items, query}`. N'importe quel composant qui a besoin d'une collection `generic/*` entière (filtrée ou non) l'utilise directement — pas de prop-drilling depuis `App.vue` nécessaire, TanStack Query dédoublonne automatiquement toute requête concurrente sur la même clé, d'où qu'elle vienne.
- *(Supprimé le 2026-12-30 avec les options préchargées, audit FRONT-1 : § 15.AS.)* **`fkOptionsCache` devient un miroir réactif PASSIF du cache `queryClient`** (`queryClient.getQueryCache().subscribe(...)`, filtré sur les clés `['genericList', resource]` à 2 segments) plutôt qu'une écriture manuelle propre à `refreshFkOptionsForResource()`. Conséquence : n'importe quel déclencheur du même fetch (un des 7 caches globaux, un panneau admin sans filtre, ou n'importe quel `useGenericCache(resource)` dans un composant tiers) tient désormais `fkOptionsCache` à jour, pas seulement un appel explicite à cette fonction précise — la duplication n'était pas seulement réseau, mais aussi d'*ownership* (deux propriétaires distincts pour une même collection).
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

### V. Contexte Ambiant Générique sur `db` pour des Propriétés Calculées (extension de la section G) — retiré le 2026-12-30

> **Retiré le 2026-12-30** avec les champs calculés stockés (§ 5.I, point 5). Le drapeau ambiant
> `db.filter_discipline_id` changeait la valeur des propriétés `Teacher.discipline_duration_minutes`,
> `are_duration_minutes`, `ara_duration_minutes`, `particular_mission_duration_minutes`,
> `pacte_mission_duration_minutes` et `other_school_duration_minutes` selon l'appelant (la synthèse
> TRMD et l'affectation automatique le posaient pour ne compter qu'une discipline). Une valeur
> stockée ne peut pas dépendre de qui la lit : ces six champs sont désormais **stockés et
> totalisent toutes les disciplines** du professeur, et la part d'une discipline se demande
> explicitement, par une méthode à paramètre :
>
> ```python
> share = teacher.durations_for_discipline(discipline.id)
> share["are_duration_minutes"]  # ARE, si `discipline` est la discipline majeure du professeur ; 0 sinon
> ```
>
> Les deux règles de ventilation sont inchangées : `discipline_duration_minutes` filtre ligne à
> ligne (chaque `TeacherDiscipline` porte sa `discipline_id`) ; les cinq autres sont attribuées en
> bloc à la **discipline majeure** (`Teacher._discipline_majeure_id`, la ligne `discipline_lines`
> au `duration_minutes` le plus élevé). Appelants : `TrmdLine.read()` (`trmd_synthesis.py`) et
> `_teacher_capacity_by_discipline` (`teacher_assignment_solver.py`, § 20.C). L'idiome du drapeau
> ambiant reste celui des gardes de réentrance (§ G) ; il ne sert plus de paramètre de calcul.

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

*En-têtes collants sur plusieurs lignes* (2026-12-31) : chaque cellule d'en-tête colle en haut au
défilement (`position: sticky`) ; à `top: 0` toutes, la ligne des libellés recouvrait celle des
sur-en-têtes, qui disparaissait (TRMD). Chaque `<tr>` d'en-tête porte `--header-row-top`, la somme
des hauteurs des lignes au-dessus, mesurée au montage et à chaque changement de taille de l'en-tête
(`ResizeObserver`) ; les cellules l'emploient comme `top`.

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
| colonne ordinaire, many2one, champ d'audit, champ calculé **qui a une expression SQL** (§ 5.I : champ lié, `hybrid_property`) ou **stocké** (`@exposed(store=True)`, § 5.I point 5) | oui | oui | oui |
| champ calculé **sans expression SQL** (§ 5.I) | non | non (sauf `display_name` : recherche par nom) | non |
| many2many | non (pas d'ordre) | oui | oui (une ligne dans le groupe de chacune de ses valeurs) |
| one2many (relation possédée, `parentField`) | non | non (ses lignes ne sont pas chargées avec la liste) | non |
| JSON, fichier (`type: json/binary`) | non | non | non |
| texte long (`Text`), texte mis en forme (`RichText`) | oui | oui | non (comme le `text` et le `html` d'Odoo) |

**Surchargeables** : une clé `info={"sortable": False}` (ou `filterable`, `groupable`) du modèle
l'emporte — elle est recopiée telle quelle dans le schéma avant que les défauts ne s'appliquent
(`setdefault`) —, sauf pour rendre capable un champ calculé qui n'a pas d'expression SQL. Un panneau peut encore surcharger le tri et le filtre d'une colonne
(`listConfig.columns[key].sortable` / `.filterable`, prioritaires : `isColumnSortable`,
`isColumnFilterable`).

**Comme Odoo, depuis le 2026-12-30** (audit SEP-5 temps 2, § 5.I) : un champ calculé non stocké ne
se trie, ne se filtre et ne se regroupe que s'il a une expression SQL, parce que la liste le fait au
serveur. Avant, nos listes triaient et regroupaient en mémoire, sur toutes les lignes chargées, et
tout champ calculé était capable (écart voulu avec Odoo, abandonné). L'inventaire des champs
calculés et la décision prise pour chacun sont au § 5.I. Le schéma publie aussi l'agrégat d'un
champ dans un regroupement (`aggregator`, § 5.I point 3).

**Lecture côté interface** : `App.vue::getFormFieldsConfig` (comme `GenericListModal` et la liste
intégrée d'`OwnedRelationField`) recopie les trois capacités sur chaque `FormField` ;
`GenericList.vue` s'en sert pour le tri (`isColumnSortable`), le regroupement (`isFieldGroupable`)
et le filtre (`utils/domain.ts::isFieldFilterableInDomain`, l'entonnoir d'en-tête comme le filtre
personnalisé). Les champs viennent du schéma de création ; s'y ajoutent, lus dans le schéma de
lecture, les champs **en lecture seule regroupables** — champs calculés stockés (§ 5.I point 5),
champs liés — (`screenFields.ts::buildFormFields`, 2026-12-31) : sans eux, un `listConfig.groupBy` sur
un champ stocké était ignoré en silence. Comme les champs techniques (`technical`), ils ne sont pas
des saisies : une fiche générée sans mise en page ne les montre pas. Un tri restauré depuis l'URL sur une colonne non triable (`?sort=-subject_ids`) est
ignoré : la comparaison de deux listes d'identifiants ne triait rien, en silence. Tests :
`tests/test_field_capabilities.py`, `GenericList.capabilities.test.ts`.

**Tri sur ce que la colonne affiche** (audit d'architecture du 2026-12-29, section 1.4) : une liste
de choix (libellé de l'option) ou une relation (nom de l'enregistrement lié, lu dans
`relation_names`, § 18.D) se trie sur son texte affiché (`useMemoryListData.ts::sortsByLabel`, puis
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
- `autoExpandMaxGroups?: number` (défaut `50`, 2026-12-30) — garde-fou de `autoExpandLevel` : au-delà
  de ce nombre de groupes affichés ensemble (la page de groupes de premier niveau, ou les sous-groupes
  d'un même groupe : `ListGroupNode.siblings`), aucun n'est déplié d'office — chacun ouvert coûterait
  ses lignes. Même borne envoyée au serveur (`expand_max_groups`, § 15.AT), même règle pour une liste
  en mémoire ; un clic déplie toujours un groupe.
- `showGroupByWidget?: boolean` (défaut `true`) — affiche le widget de sélection des champs de
  regroupement (voir plus bas).

**Regroupe sur l'intégralité du jeu de données, pas seulement la page affichée** — contrairement à
la ligne de total de pied de page (section W, scopée à `displayedItems`). *Depuis le 2026-12-30
(§ 15.AT), une liste d'une ressource demande ses groupes au serveur (`read_group`), et les lignes d'un
groupe quand on le déplie ; ce qui suit ne vaut plus que pour une liste en mémoire
(`useMemoryListData.ts`), dont l'effectif d'un groupe compte désormais ses lignes, comme Odoo.* Ceci ne
nécessitait AUCUN changement backend : `props.items` reçu par `GenericList.vue` contient déjà l'intégralité de la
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
(node.level < autoExpandLevel && node.siblings <= autoExpandMaxGroups)`. Purgé (`watch`) à chaque changement de `internalGroupBy` — changer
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
d'Odoo (année, trimestre, mois, semaine, jour — sans le trimestre pour une liste servie par le
serveur, que `read_group` ne sait pas faire, prop `granularities`, § 15.AT) ; celles déjà prises par un autre niveau du même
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

### AB. Lecture de Fichier Externe : Parseur Pur + Wizard (`sts_flux.py` / `wizards/sts_import.py`)

**Le pattern** : quand l'application ingère un fichier d'un format qu'elle ne maîtrise pas, la lecture et l'écriture sont **deux modules séparés**.

- **`core/<format>.py` — le parseur, pur** : fichier → dataclass/dicts. Aucun import de modèle, aucune session, aucun `db`. Il ne connaît ni les correspondances ni les règles métier. Il lève une exception dédiée (`StsFluxError`) dont le message est directement affichable à l'utilisateur final.
- **`models/wizard_<action>.py` — l'écriture** : résolution des correspondances, contrôles bloquants, création/mise à jour.

**Ce que la séparation achète** :
- Le parseur se teste **sans base** — `test_sts_flux.py` ne monte aucune session, 17 tests en 0,03 s.
- Le format est reconstitué par rétro-ingénierie, donc **faux par endroits** : le jour où un vrai fichier le corrigera, un seul module change, et ses tests disent immédiatement ce qui casse.
- Les fichiers d'exemple servent de fixtures partagées (`backend/app/modules/base_school_french/tests/fixtures/`), reprises du dossier d'analyse où elles sont validées contre les schémas XSD.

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

### AE. Désactiver la Pagination (`listConfig.disablePagination`, `GenericList.vue`)

**Le besoin** : certains panneaux (ex: une liste de préférences bornée par nature, jamais assez longue pour justifier de naviguer par pages) n'ont aucun intérêt à afficher une barre de pagination — elle n'occuperait que de la place pour un contrôle sans objet.

**Déclaration** : `listConfig.disablePagination?: boolean` (défaut `false`, non-breaking pour tout panneau existant ; nommé `enableFrontEndPagination`, à l'envers, jusqu'au 2026-12-31 — le nom laissait croire qu'il ne valait que pour une liste paginée par le navigateur, alors qu'il vaut aussi pour une liste servie par le serveur, qui lit alors toutes les pages). À `true` :
- `perPage` est forcé au sentinel `PAGINATION_ALL` dès l'initialisation du composant, et à chaque restauration depuis l'URL (un `perPage` restauré ne peut pas contourner ce forçage) — c'est la MÊME position que "Tout" dans le sélecteur "Afficher N par page".
- La barre du bas (`.list-pagination` — badge d'éléments, sélecteur de taille de page, navigation de page) est entièrement masquée (`v-if`), devenue sans objet : plus de page à naviguer, plus de taille de page à choisir.

**`PAGINATION_ALL` est un sentinel de POSITION dans le sélecteur, jamais une taille de page réelle.** C'est le piège corrigé à l'introduction de ce paramètre : plusieurs endroits de `GenericList.vue` qui paginent (`totalPages`, `paginatedItems`, `pagedTreeRootRows` en mode arbre, `pagedGroupTree` en mode groupé) comparaient déjà `perPage.value === 10000` en dur pour détecter "Tout" et court-circuiter vers l'ensemble COMPLET (non tronqué) — correct par construction, mais fragile : un magic number répété à plusieurs endroits, sans garantie qu'un futur point de pagination s'en souvienne. Centralisé désormais dans une constante nommée (`PAGINATION_ALL = 10000`) et un computed dédié (`isUnlimitedPerPage`), pour qu'il n'existe plus qu'UN SEUL endroit à faire confiance — et pour que la règle soit explicite : quelle que soit la taille réelle de la ressource (bien au-delà de 10000 lignes y compris), "Tout"/`disablePagination: true` affiche l'intégralité du jeu filtré, jamais tronqué à cette valeur. La performance sur un très grand jeu plat (non groupé, non arbre) reste assurée par le rendu virtuel (voir section C ci-dessus, `isVirtualMode`), pas par une troncature.

### AF. Redimensionnement unifié des panneaux (`useDragResize.ts`, `ResizeHandle.vue`)

Un seul geste de redimensionnement dans toute l'application (lot 0 de
[archive/reflexion_integration_llm.md](../archive/reflexion_integration_llm.md), §7). Avant, il était écrit trois fois,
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
- **Panneaux imbriqués (2026-12-30, lot 6 de `proposition_pre_rentree.md`, décision 13).** Un
  panneau peut être un **conteneur** : sans `component`, il porte sa propre disposition (`layout`) et
  ses propres `panels`, par exemple une liste et une fiche côte à côte au-dessus d'un tableau
  (`{"id": "top", "layout": "VERTICAL", "height": "34%", "panels": [ {…liste…}, {…fiche…} ]}` dans
  un écran `layout: "HORIZONTAL"`). Le schéma (`ui_schema.py::PanelConfig`) exige soit `component`,
  soit `panels`, et refuse sur un conteneur toute ressource ou configuration de liste ou de fiche.
  *Dessin* : `SplitPanel.vue` se rend lui-même pour un conteneur (`nested` : ni marge ni carte
  propres, ses poignées ne voient que ses panneaux directs, `:scope >`), et retransmet la fente de
  contenu à l'écran. *Logique* : tout ce qui cherche un panneau le lit **à plat**, dans l'ordre de
  l'arbre — `utils/panels.ts::flattenPanels` côté interface (contrôleur d'écran, `screens.ts`,
  tuiles), `core/modules/ui.py::iter_panels` côté serveur (droits de lecture du menu et drapeaux
  d'accès de chaque panneau, `ui_endpoints.py` ; titres des ressources ; tuiles) : les rôles liste
  principale, détail et fiche ne dépendent pas de la place d'un panneau. Un module vise un panneau
  imbriqué par son id, comme un autre (`$..` de l'assemblage). *Téléphone* : l'écran s'aplatit, un
  panneau à la fois dans l'ordre de l'arbre. Testé : `SplitPanel.test.ts`,
  `SplitPanel.phone.test.ts`, `panels.test.ts`, `test_ui_schema.py`, `test_ui_menu_access.py`.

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
  `?confirmations=…`, **409** `CONFIRMATION_REQUIRED` (`details.confirmation_required`), rien n'est écrit. Les cours que l'utilisateur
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

Tests : `backend/app/modules/timetable_base/tests/test_delete_impact.py` (pour chacune des cinq ressources : 409 sans rien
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

**Action mise en avant** (`highlight`, 2026-12-31, le `oe_highlight` d'Odoo) : une action du
modèle (`__actions__`) peut porter, en plus de sa `condition`, une condition `highlight` ; vraie sur
la fiche affichée, l'action sort du menu « Actions » et devient un bouton principal de l'en-tête,
avant le menu (`useFormActions.ts::highlightedActions`, `FormHeader.vue`, même chemin que l'entrée du
menu). Premier usage : « Décomposer le cours » tant que le cours est à décomposer. Testé dans
`GenericForm.alertHighlight.test.ts`.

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
   `resource:mutated` pour recharger la liste ; un échec s'affiche en notification (exemples : sur
   les cours, « Regrouper en un cours composé » et « Dissocier les cours composés »,
   `Course.group_courses_bulk` / `ungroup_courses_bulk`, 2026-12-30). Une action déclarée
   `"selection": "optional"` est aussi offerte **sans sélection** (liste vide comprise) et reçoit
   alors `ids: []` (2026-12-30 ; premier usage : « Ajouter les spécialités demandées » de l'écran
   « Groupes de spécialité », qui crée des lignes quand la liste est encore vide). Les actions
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

Revue d'ergonomie du 2026-12-23, maquettes dans [`archive/visualiseur_ergonomie/maquettes.html`](../archive/visualiseur_ergonomie/maquettes.html)
(règles fonctionnelles : `spec.md`, « Spécifications de l'Architecture de la Grille Temporelle »,
§ 5 et § 6, et US 3). Mécanismes :

- **Panneau « nu » déclaré dans `ui.json`** : `SplitPanel.vue` ne pose ni carte ni marge autour
  d'un panneau qui porte `"bare": true` (en plus de `GenericDashboard`, nu par nature). Le
  visualiseur (`timetable_base.main_grid`) l'utilise : c'est un poste de travail, chaque pixel de
  grille compte. Un autre écran de grille peut l'adopter en une ligne, sans toucher au CSS.
- **Réglages de la grille mémorisés** (`modules/timetable_base/stores/grid.ts`) : mise en page, cours composés
  (compact/détaillé), ciblage auto, placement assisté, volet des cours à placer, semaines affichées,
  période et jours masqués (`hiddenDays`) sont lus au démarrage et réécrits à chaque changement dans `localStorage`, sous une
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
- **Jours affichés** (2026-12-30) : le store garde les jours **masqués** (`hiddenDays`), pas les
  jours montrés, pour qu'un jour ajouté à la grille horaire apparaisse d'office. `TimetableGrid`
  reçoit `hiddenDays` de son enveloppe (`TimetableView.vue` : le store dans le visualiseur, une
  liste vide dans un onglet de fiche) et le passe à `GridContainer`, qui retire des créneaux
  donnés à `BaseGrid` ceux des jours masqués : les jours d'une grille viennent de ses créneaux
  (`useTimeslotGrid`), donc la colonne et ses cartes disparaissent sans autre changement. Les
  calculs (heatmap, conflits, volet, score) gardent tous les créneaux. Si tous les jours d'une
  grille sont masqués, elle les montre tous. `TimetableGrid` calcule la liste complète des jours
  (`useTimeslotGrid`, qui a besoin du cache des réglages système) et la passe, par
  `GridContainer`, à la barre et au panneau (case par jour, puce « Lun., mar. × »).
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
  spécialité, et les lignes dont l'unicité — SQL ou métier — porte sur le couple (lien MEF/classe,
  passé à `__copyable__ = False` avec sa règle `_unique` (§ 5.K), pondération cours/intervenant, besoin cours/salle, vœu par niveau, temps de trajet, contrainte entre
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


**Fiche T en brouillon et mini-grille de l'assistant « Décomposer le cours »** (2026-12-31,
[proposition_decomposition_cours.md](../proposition_decomposition_cours.md), P3). `CoursePopin.vue`
prend trois options : `draft` — chaque changement est émis (`patch`, champ et valeur) au lieu d'être
écrit (`updateCourseField`), les salles sont une simple liste (`{classroom_id, quantity}`), le pied
d'actions propre à la grille disparaît, et les groupes et parties de classe deviennent glissables
(`dragTypeFor`) ; `docked` — posée à sa place, sans Floating UI ni accroche à une carte ;
`readOnly` — rien n'est modifiable ni fermable, les ressources restent glissables. Elle sert à la
**mini-grille** `course_composition_grid` (`modules/timetable_base/components/CourseCompositionGrid.vue`,
widget de champ du module, contexte formulaire) : à l'étape 1 de l'assistant (`widgetParams.mode:
"preview"`), elle redemande l'aperçu au serveur (`rpc_preview_composition`, sans écriture) 300 ms
après chaque changement du brouillon et affiche le bilan des ressources « à créer » ; à l'étape 2
(`"edit"`), elle modifie le champ `children_vals` — glisser (pointeurs) : décalage au pas de la grille
borné au cours, durée par le bord bas, semaine par le tiers de colonne, échange en posant sur une
autre séance ; clavier : flèches, Maj, A/B/H ; ressource glissée depuis une Fiche T
(`application/x-skolastix-resource`) posée sur une séance. Dessin léger, propre au widget (une
journée relative, une colonne par professeur), pas `BaseGrid`. Les noms viennent du cache partagé
(`useGenericCache`), les listes du visualiseur n'étant chargées qu'à son ouverture. Testés dans
`CourseCompositionGrid.test.ts` et `CoursePopin.draft.test.ts`.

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

*Dans le navigateur* (`evaluateDomain`, `utils/domain.ts`), pour une liste en mémoire seulement
(§ 15.AT), la ligne ne porte que des numéros (`teacher_ids: [12, 15]`). Le nom d'usage, pour
« contient le texte », est celui que la ligne porte (`relation_names`, § 18.D). **`any` n'est évalué
que par le serveur** (depuis le 2026-12-30, § 15.AT) : l'opérateur n'est proposé que pour une liste
servie par le serveur, qui l'envoie tel quel ; plus de ressource liée lue entière pour l'évaluer
(`loadResourceRecords`, `DomainContext.relation` et `utils/domainContext.ts` sont supprimés).
Le sous-filtre d'`any` est un domaine complet sur la ressource liée : dans l'arbre de l'éditeur, la
valeur de la condition est un groupe ET/OU, converti en notation préfixée imbriquée
(`["teacher_ids", "any", [["first_name", "ilike", "Jean"]]]`). Ses champs sont ceux de la ressource
liée, fournis par `App.vue::getFormFieldsConfig` (injection `resolveResourceFields`) ; sans ce
fournisseur (liste montée ailleurs), ou pour une liste en mémoire, l'opérateur n'est pas proposé.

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
(`test_domain_parity.py`, et à travers la route de liste `?domain=` par `test_generic_search.py`) et
contre le navigateur (`utils/domain.parity.test.ts`), tient les deux évaluateurs d'accord (§ 5.F,
« Conditions d'interface déclaratives »). Depuis le 2026-12-30, la route de liste et `read_group`
acceptent un domaine de recherche (§ 5.I) : un many2one s'y désigne aussi par sa clé étrangère
(`subject_id.name`, `subject_id any …`, `subject_id ilike …`), les valeurs de date et d'énumération
sont converties, et les champs non publiés filtrables sont refusés.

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

**Côté interface** : depuis le 2026-12-30 (§ 15.AT), une liste servie par le serveur envoie
`?order=` — la colonne triée, sinon le `defaultOrder` de la vue —, et reçoit ses lignes dans cet
ordre, accents compris ; seule une liste en mémoire (liste intégrée, assistant, ressource virtuelle)
trie encore dans le navigateur (`localeCompare`).

Modèles ordonnés : `RefCountry` (`"name"` : un pays créé avant la liste ISO, par un import SIECLE,
garde un petit id mais pas la tête de liste), `HalfBoardService`
(`"start_minutes_after_midnight"`).

### AQ. Performance du front à l'échelle d'un gros établissement (audit FRONT-2 à FRONT-6, 2026-12-30)

Vague 1 de l'[audit d'architecture](../archive/audit_architecture.md) (section 6). Mesures « avant » de l'audit
sur la base de démonstration (827 cours) ; mesures « après » refaites sous Node avec la réactivité
réelle de Vue et des cours synthétiques de 3 ko (voir `specs/archive/suivi_audit_architecture.md`, entrée 12).

**1. Pas de copie de toute la grille au glisser-déposer ([FRONT-3](../archive/audit_architecture.md#front-3)).**
`onMoveCourse`, `onUnassignCourse` et `onTogglePinCourse` (`timetable.ts`) copiaient tous les cours
(`JSON.parse(JSON.stringify(courses))`) avant la mise à jour optimiste, pour pouvoir l'annuler : 81 à
136 ms par dépôt sur la démo, 670 à 785 ms avec 4 000 cours. `patchCourseOptimistically` remplace le
seul cours touché par une copie modifiée et garde l'ancien objet, intact, pour l'annulation
(`snapshotPlaces` reste ce qui sert à « Annuler » le geste). Les cours renvoyés par le serveur sont
appliqués en lot (`applyServerCourses` / `replaceCourses`, une seule table d'index).

**2. Réactivité superficielle sur les gros volumes ([FRONT-2](../archive/audit_architecture.md#front-2)).**
- Plus de `watch` profond là où seuls les identifiants ou les références comptent :
  `SearchableSelect.vue` (options, chacune avec l'enregistrement lié complet), `GenericList.vue`
  (purge de la sélection : la référence et la longueur du tableau suffisent ; reconstruction des
  colonnes : `fields` porte les options de toutes les relations).
- `shallowRef` pour `genericItems`, `openApiSpec` et `fkOptionsCache` (`App.vue` ; `fkOptionsCache`
  supprimé depuis, § 15.AS) et pour les
  collections de `modules/timetable_base/stores/data.ts`. Règle : **une collection n'est jamais modifiée sur place, elle est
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

**3. Pages en parallèle et annulation ([FRONT-4](../archive/audit_architecture.md#front-4), court terme).**
Voir § 15.N : pages après la première en parallèle, `signal` transmis à `fetch` par toutes les
`queryFn` (`App.vue`, `useGenericCache`, `useTimetableLists`, `useMenuGuidance`, `GenericPivot`,
`GenericDashboard`, la grille, l'assistant IA). Quitter un écran ou changer de ressource interrompt les
téléchargements en vol. *Non fait* : retirer des listes les champs calculés lourds
(`student_previews`, 2,5 ko par cours) — aucun moyen côté front de ne pas les demander tant que la
route de liste n'accepte pas `fields=` ([SEP-5](../archive/audit_architecture.md#sep-5), temps 1, vague 2).

**4. Visualiseur ([FRONT-5](../archive/audit_architecture.md#front-5)).**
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

**5. Schéma de l'interface chargé une fois et mis en cache ([FRONT-6](../archive/audit_architecture.md#front-6),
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

**6. Pages chargées à la demande ([FRONT-6](../archive/audit_architecture.md#front-6), point 3).** Toutes les
routes (`routes.ts`), `App.vue` comprise, sont des `import()` : la page de connexion ne télécharge
plus l'application, ni l'application la console d'instance. Fichiers chargés par `index.html`
(`vite build`) : **432 ko → 203 ko bruts, 134 ko → 72 ko compressés** (entrée 273 → 98 ko, CSS
d'entrée 74 → 20 ko ; `vendor` inchangé, 85 ko). `routes.test.ts` vérifie qu'aucune page n'est
importée statiquement par `main.ts`.

**7. Dépendance inutile retirée ([FRONT-6](../archive/audit_architecture.md#front-6), point 4)** : `vue3-swatches`
(voir § 6.A) ; la référence `knip` du cliquet (§ 9.M) est à zéro.

### AR. Photos hors des listes : colonne chargée à la demande, vignette, adresse d'avatar (audit FRONT-7, 2026-12-30)

[FRONT-7](../archive/audit_architecture.md#front-7) de l'audit d'architecture. La photo d'un enseignant, d'un
élève ou d'un personnel (champ binaire, § 15.Q) partait avec chaque ligne de liste, donc dans chaque
liste de choix des widgets `many2one_avatar` et `many2many_tags_avatar` : sur une copie de la base de
démonstration où chaque fiche a reçu une photo de 22 ko, 2,9 Mo pour la liste des enseignants,
29,8 Mo pour celle des élèves, 36 Mo pour l'écran Cours › Liste. Ce sont en outre des photos de
mineurs : elles ne circulent plus que là où elles sont affichées.

**1. Règle générique, déduite d'`info`** (`backend/app/core/images.py`) — jamais modèle par modèle :

- toute colonne d'un champ binaire (`info={"type": "binary"}`) est **chargée à la demande**
  (`deferred`), posé par `Base.__init_subclass__` avant la mise en correspondance déclarative, et
  par `modules/extension.py::apply_extension` pour un champ ajouté par un module : lire une liste ne
  lit pas les photos dans la base ;
- une colonne image (`"widget": "image"` en plus) reçoit deux **colonnes compagnes**, ajoutées au
  modèle de la même façon (`binary_field_companions`), comme l'`avatar_128` d'Odoo :
  - `<champ>_128` : la vignette, 128 px au plus de côté, proportions gardées, orientation EXIF
    appliquée, métadonnées retirées ; JPEG (qualité 85), PNG si l'image a de la transparence ;
    3 à 6 ko pour une photo d'identité. Colonne `LargeBinary` **privée** (jamais publiée ni acceptée
    par l'API générique) et chargée à la demande ;
  - `<champ>_128_version` : l'**empreinte** de la vignette (12 caractères hexadécimaux de SHA-256),
    vide sans photo. Champ de support publié (`hidden`, `readOnly`) : c'est **la seule trace de la
    photo dans une ligne de liste**.
- vignette et empreinte sont **calculées à l'enregistrement**, sur tout chemin d'écriture, par un
  écouteur `before_flush` (`refresh_thumbnails`, comme les champs d'audit) ; une valeur envoyée par un
  client pour l'une ou l'autre est recalculée d'après la photo. Une image que Pillow ne sait pas lire
  (SVG, fichier abîmé) n'a pas de vignette : l'avatar montre les initiales. Pillow, déjà installé par
  WeasyPrint, est désormais une dépendance directe (`requirements.in`).
- les colonnes compagnes ne sont ni dupliquées (`copy: False`) ni échangées (`data_exchange/fields.py`
  les écarte par le marqueur `thumbnail_of` de leur `info`, comme la photo elle-même).

**2. Sérialisation : la fiche seule porte la photo** (`api/generic.py`).
`serialize_records` (listes, résultats d'appel de méthode qui renvoient une liste, copies, cours de
la grille) ne lit ni ne renvoie **aucune colonne binaire** ; `sqla_to_dict` (fiche : lecture, création,
mise à jour d'un enregistrement) les renvoie (`binaries=True`), et la route de lecture d'un
enregistrement les lit avec la ligne (`undefer`, une seule requête). La route de liste publie son
propre schéma de ligne, `<ressource>_ListRow` (la fiche sans ses colonnes binaires), pour un modèle qui
en a : sans lui, la validation de la réponse remettait `photo: null` dans chaque ligne — et une ligne
renvoyée telle quelle par l'interface (PATCH de la ligne entière, § 15.R bis) aurait **effacé** la
photo. Ressources virtuelles (`TransientModel`) : inchangées, elles n'ont pas de colonne.

**3. L'adresse de l'avatar** (`api/avatar_endpoints.py`) :

    GET /api/avatar/{db_slug}/{ressource}/{id}/{champ}?v=<empreinte>

- **La base est dans l'adresse** : une balise `<img>` n'envoie pas l'en-tête `X-Skolastix-Database`.
  `resolve_database` lit le paramètre d'adresse `db_slug` quand la route en a un (§ 16.A), avec les
  mêmes vérifications que pour l'en-tête. Le cookie de session part avec l'image (même origine ; un
  site tiers ne l'obtient pas, `SameSite=Lax`).
- **Droits d'une lecture ordinaire** : `current_db_user`, puis `CRUDMixin.read` filtré par les droits et
  les règles de l'utilisateur. Fiche illisible ou inexistante, champ qui n'est pas une image, image sans
  vignette, ressource virtuelle : 404, sans distinction.
- **Cache sans revalidation** : avec l'empreinte courante, `Cache-Control: private, max-age=31536000,
  immutable` — quand la photo change, l'adresse change ; sans empreinte ou avec une empreinte périmée,
  `private, no-cache` ; `ETag` = empreinte, 304 sur `If-None-Match`. `private` : donnée personnelle,
  aucun cache partagé ne la garde.
- **Route allégée** (parade 1 de l'audit) : ni jeton d'écriture (`check_write_token`), ni relations
  chargées ; une seule requête lit l'enregistrement filtré par les droits, sa vignette et son empreinte
  (`load_only`, `undefer`, `lazyload("*")`). Reste le surcoût fixe de toute requête authentifiée
  (identité, modules inactifs, compte et groupes vus par la session système, droits) : **8 requêtes
  SQL**, contre 12 pour une lecture ordinaire (`test_avatar_fixed_overhead_with_real_authentication`).
  Ne pas résoudre ce contexte reviendrait à réécrire le moteur de droits pour une route ; avec le cache
  du navigateur, ce coût se paie une fois par photo et par navigateur.

**4. Interface** (`utils/avatarUrl.ts`, `RecordAvatar.vue`).
`recordAvatarUrl(ressource, ligne, champ)` construit l'adresse à partir de l'identifiant et de
l'empreinte que porte la ligne (`thumbnailVersionKey`), avec la base de l'onglet ; `null` sans photo.
`RecordAvatar` reçoit cette adresse (`src`) et affiche `<img loading="lazy" decoding="async">` : seules
les vignettes visibles sont téléchargées, et une seule fois ; une vignette introuvable laisse place aux
initiales. Lecteurs : `SearchableSelect` (`many2one_avatar` : la valeur et les options),
`SearchableMultiSelect` (`many2many_tags_avatar` : étiquettes et options), et la colonne photo d'une
liste (`GenericListRow.vue`, ressource de la liste fournie par le contexte des lignes,
`resourceKey`).

**5. La fiche relit ce que la ligne n'a pas** (`GenericForm.vue`). La plupart des fiches s'ouvrent sur
la ligne de la liste, sans relecture. Quand un champ binaire du formulaire est **absent** du modèle
(et non `null`, qui veut dire « pas de photo »), la fiche lit l'enregistrement
(`GET /api/generic/{ressource}/{id}`) et pose la valeur comme état enregistré : ni onchange, ni badge
« Modifié », ni bouton Enregistrer. Tant qu'elle manque, `buildSubmitPayload` ne l'envoie pas (il ne
reprend que les clés présentes) : la photo n'est jamais effacée par mégarde. Limite connue : un champ
binaire non image n'a pas d'empreinte, son badge « Fichier » de cellule de liste (§ 15.Q) ne voit donc
le fichier que dans une ligne déjà complétée par la fiche — aucun modèle persistant n'en a aujourd'hui.

**6. Bases existantes.** Les colonnes compagnes sont ajoutées par la mise à niveau automatique du
schéma (§ 28.C) ; le script `base_school/migrations/v1_11_0/post_photo_thumbnails.py` calcule les
vignettes des photos déjà enregistrées (`images.backfill_thumbnails` : une photo lue à la fois, lignes
qui ont déjà leur empreinte passées). Sur la copie de démonstration avec 1 046 photos : 1,5 s au
premier accès, sauvegarde préalable comprise.

**7. Pas de stockage hors base** (décision de l'audit) : une fois la colonne chargée à la demande et la
vignette servie à part, les listes ne touchent plus aux photos ; 957 photos et leurs vignettes font
environ 25 Mo par base, ce que SQLite et PostgreSQL (TOAST) portent sans difficulté ; un dossier de
fichiers compliquerait sauvegarde, duplication, stockage à froid et déplacement d'une base. À
reconsidérer pour de gros documents (pièces jointes de plusieurs Mo), en stockage objet.

**Mesures** (copie de la base de démonstration, une photo JPEG de 22 ko — 30 ko en base64 — sur chacun
des 89 enseignants et des 957 élèves, administrateur connecté par un vrai cookie de session) :

| Liste | Lignes | Avant | Après |
|---|---|---|---|
| Enseignants | 89 | 2,93 Mo | 0,28 Mo |
| Élèves | 957 | 29,83 Mo | 1,26 Mo |
| Cours (sans photo) | 827 | 3,69 Mo | 3,69 Mo |
| Écran Cours › Liste (les trois) | | 36,5 Mo | 5,2 Mo |

Nombre de requêtes des listes inchangé (la photo n'était déjà lue qu'avec la ligne). Une vignette :
5,2 ko au plus (photo de bruit, le pire cas ; une vraie photo d'identité en fait moins), 8 requêtes,
moins de 10 ms. **Tests** : `backend/tests/test_avatar.py` (vignette, calcul à l'enregistrement,
chargement à la demande, sérialisation, schémas publiés, échange, route : cache, 304, 404, droits,
base dans l'adresse, migration), `test_query_budgets.py` (taille des listes avec des photos : pas plus
de 16 octets par ligne, même nombre de requêtes ; requêtes d'un avatar avec la vraie authentification),
`RecordAvatar.test.ts`, `utils/avatarUrl.test.ts`, `widgets/avatarWidgets.test.ts`,
`GenericForm.binaryFields.test.ts`.

### AS. Schéma lu par un seul service, relations chargées à la demande, listes projetées (audit GEN-2, FRONT-1, SEP-5 temps 1, 2026-12-30)

**Le problème** ([FRONT-1](../archive/audit_architecture.md#front-1), [GEN-2](../archive/audit_architecture.md#gen-2)).
Chaque écran téléchargeait **en entier** toutes les ressources liées à ses relations, pour remplir
les listes de choix (`App.vue::loadFkOptionsForModel`, miroir `fkOptionsCache`), et forçait leur
rechargement à chaque affichage (`refreshFkOptionsForResource` invalidait toujours avant de relire) :
l'écran Cours › Liste chargeait 23 ressources liées (élèves deux fois). Les listes recevaient tous les
champs, calculés compris (2,5 Ko d'élèves par cours). Et la lecture du schéma publié était recopiée
dans neuf fichiers (`schemas[`${resource}_CreatePayload`]`, `anyOf.find(o => o.resource)`), chacun
réinterprétant le contrat, par une injection non typée (`inject<any>('openApiSpec')`).

**1. Un service de schéma** (`services/resourceSchema.ts`, GEN-2). Le schéma reste chargé une fois
par page (`services/uiSchema.ts`, § 15.AQ). `App.vue` pose le service (`provideResourceSchema`),
sous une clé d'injection typée (`RESOURCE_SCHEMA_KEY: InjectionKey<ResourceSchema>`) ; les
composants le lisent par `useResourceSchema()` (un service vide hors de l'application, pour les
tests isolés) : `schema(r, kind)`, `properties`, `property`, `relationOf`, `relationFields`,
`listProperties` (le schéma de ligne `_ListRow` quand le modèle en a un, sans colonne binaire, § 15.AR),
`isCopyable`. Le contrat du serveur s'interprète en un seul endroit, par des fonctions pures que le
code hors composant (outils de l'assistant) appelle aussi : `nonNullBranch` (branche non nulle d'un
`anyOf`), `relationTarget`, `jsonTypeOf` (un `date` facultatif garde son format), `interfaceTypeOf`
(type d'interface : `select` / `multiselect` d'une relation, liste fixe, `ui_type`). Les trois
dérivations de champs qui coexistaient (fiche d'`App.vue`, fenêtre `GenericListModal`, liste intégrée
`OwnedRelationField`) passent par `interfaceTypeOf` : la fenêtre et la liste intégrée reconnaissent
désormais une date facultative, et un choix multiple déclaré parmi des valeurs fixes y reste multiple,
comme dans la fiche.

**2. Les choix d'une relation sont cherchés au serveur** (`name_search`, FRONT-1). Plus aucune
ressource liée n'est préchargée : `fkOptionsCache`, `loadFkOptionsForModel`,
`refreshFkOptionsForResource` et `ensureResourceOptions` sont supprimés, et les champs de relation
n'ont plus d'`options`.
- **Widgets** (`useRelationAutocomplete.ts::useRemoteRelationOptions`, `SearchableSelect`,
  `SearchableMultiSelect`) : le registre (`widgets/registry.ts`) marque `remote` toute relation sans
  options fournies. Rien n'est demandé tant que la liste est fermée (une cellule qu'on ne fait que
  lire ne coûte rien) ; à l'ouverture, `GET /{ressource}/name_search?q=&limit=9` ; à la frappe, après
  250 ms de pause, une seule requête, la précédente annulée (`AbortController`). Neuf demandés, huit
  montrés : le neuvième annonce « Rechercher plus… ». Le domaine du champ (résolu sur la fiche), les
  valeurs déjà choisies d'un many2many et, pour un champ qui désigne sa propre ressource, la fiche
  elle-même (`excludeValues`, `GenericForm`) restreignent la recherche **au serveur**. Pas de second
  filtre local : le serveur cherche mot à mot (« jean dupont » trouve « DUPONT Jean »). La saisie n'est
  jamais remplacée par l'arrivée des résultats. Une liste d'options fournie par l'appelant (valeurs
  fixes, listes d'un module, `dynamicOptionsFilter`) garde son comportement.
- **Cases à cocher** (`Many2ManyCheckboxes`, petit ensemble) : `name_search` avec le domaine résolu,
  200 choix au plus, relu quand le domaine change (les périodes d'un cours suivent son type de période).
- **« Rechercher plus… »** (`GenericListModal` en sélection) lit la ressource à l'ouverture de la
  fenêtre, sur un geste de l'utilisateur, le seul nom quand l'écran n'a pas de colonnes ; le domaine
  du champ (prop `domain`) s'évalue sur chaque enregistrement lu. Le bandeau « lier un élément
  existant » cherche au serveur, sans les éléments déjà liés, et lit la ligne choisie.
- **Filtre personnalisé** (`GenericListDomainGroupEditor`) : la valeur d'une relation (« est égal
  à », « fait partie de ») se choisit par les mêmes widgets, cherchés au serveur.

**3. Ce que le nom ne dit pas se lit par identifiants, pour les seules valeurs affichées**
(`services/relatedRecords.ts`). Le nom d'une valeur vient de la ligne (`relation_names`, § 18.D).
Restent : la couleur d'une étiquette (`color` du modèle lié), l'empreinte d'une vignette (§ 15.AR),
les colonnes d'un many2many en liste (`Many2ManyOrderedList`), le nom des étiquettes d'une relation
possédée (le serveur ne nomme pas les one2many dans `relation_names`), le nom d'une valeur qu'aucune
ligne ne porte (brouillon d'assistant, valeur par défaut, ligne d'un `list_preview`), le champ source
d'un pré-remplissage (`prefillFromField`). `requestRelatedRecords(ressource, ids, champs)` met la
demande en attente ; **toutes les demandes d'un même tour (une page de liste) partent en une requête
par ressource** (`GET /{ressource}?ids=…&fields=display_name,…`, 200 identifiants par requête au
plus). Un cache par ressource garde les champs lus (jamais redemandés) ; `resource:mutated` le vide, et
une réponse partie avant la modification est ignorée. Seuls les champs que la ressource publie sont
demandés (`publishedFields`), sans quoi la projection serait refusée (400). Ce n'est pas la route de
libellé au pluriel écartée par l'audit : la route de liste ordinaire, avec ses droits de lecture,
pour les identifiants affichés.

**4. Fin de l'invalidation forcée.** Une ressource modifiée (`resource:mutated`) marque ses listes en
cache périmées (`invalidateResourceCache`, invalidation TanStack par préfixe `['genericList', r]`) :
celles qu'un écran affiche se rechargent, les autres se reliront à leur prochain usage. Le nom des
lignes liées régénérées par le serveur (ex. répartitions d'un service) arrive avec l'enregistrement
renvoyé (`relation_names`) : plus rien à recharger pour les nommer.

**5. Les listes demandent leurs champs** (`?fields=`, § 5.H ; `utils/listFields.ts`), comme la vue
liste d'Odoo son `read(fields)`. Tant que les listes filtrent, trient et regroupent dans le navigateur
(avant SEP-5 temps 2), un champ lu sans avoir été demandé donnerait un résultat faux sans rien dire ;
d'où deux mécanismes :
- **projection initiale** (`App.vue::listProjection`, `initialListProjection`) : toutes les colonnes
  déclarées par l'écran (`listConfig.columns`, visibles ou non : en montrer une ne recharge rien), et ce
  que lit la configuration (arbre, regroupement, ordre par défaut, décorations, conditions des actions
  par ligne et des filtres prédéfinis, conditions `readOnlyExpr`/`requiredExpr`/`invisibleExpr` des
  champs, vignette d'une colonne photo), l'état de la liste (filtre, regroupement, tri) et le champ du
  maître qui filtre une liste détail. Une liste **sans colonnes déclarées** montre tous les champs :
  pas de projection. Seuls les champs que la route renvoie (`listProperties`) sont demandés ;
- **champs annoncés** : `GenericList` émet `needed-fields` (`listReadFields`) — colonnes visibles,
  filtre appliqué, regroupement, tri, conditions des actions du modèle ; l'écran redemande les lignes
  avec ceux qui manquent (une colonne montrée, un filtre sur un autre champ). La clé de cache porte la
  projection (`['genericList', r, {fields}]`, distincte de la ressource entière : une autre vue ne
  reçoit jamais des lignes partielles) ; pendant la relecture, les lignes affichées restent en place
  (`placeholderData`, seulement pour la même ressource).

**Une fiche n'est jamais nourrie d'une ligne projetée** : ouverte depuis une ligne
(`onEditGeneric`), rafraîchie après une modification (`refreshActiveGenericPanelIfMatches`) ou
groupée (sélection multiple), elle relit les enregistrements complets (`readFullRecords`, une requête
`?ids=`, dédoublonnée quand le clic émet `row-click` puis `selection-change`). Une ligne complète
(liste sans projection) sert telle quelle, sans requête. L'édition en ligne envoie la ligne projetée :
la mise à jour ne touche que les champs reçus (`exclude_unset`).

**6. La grille lit la projection `grid`** (`timetable.ts`, `GRID_FILTERS.courses`,
`Course._projections["grid"]`, § 5.H) sous sa propre clé de cache, et le sélecteur d'élèves ses
quatre champs (`fields=display_name,first_name,last_name,division_id`). Un champ dont la grille a
besoin s'ajoute à la projection du modèle.

**Mesures** (copie de la base de démonstration, serveur lancé sur la copie avec le bundle construit,
Chromium sans tête, administrateur connecté par un vrai cookie ; chargement à froid de l'écran,
octets décodés, sans compression) :

| Écran | Avant | Après |
|---|---|---|
| Cours › Liste : requêtes d'API / octets | 59 / 10,98 Mo | 45 / 6,05 Mo |
| dont API générique | 38 / 7,16 Mo | 24 / 2,24 Mo |
| dont la liste des cours (deux pages) | 3,69 Mo | 0,76 Mo |
| dont ressources liées | 23 ressources entières (élèves deux fois) | 3 lectures par identifiants (2,8 Ko) |
| Ouverture d'une fiche de cours | 0 requête (la ligne complète) | 1 requête (`?ids=`) |
| Liste de choix « Matière » : ouverture, puis « fran » | 0 (préchargée) | 2 `name_search` (≈ 300 octets chacune) |
| Grille (Visualiseur) : requêtes d'API / octets | 37 / 9,65 Mo | 37 / 5,55 Mo |
| dont API générique | 21 / 5,84 Mo | 21 / 1,73 Mo |
| dont cours / élèves | 3,69 Mo / 1,25 Mo | 0,70 Mo / 0,14 Mo |

Reste sur Cours › Liste ce qui ne relève pas des relations : le schéma (2,5 Mo décodés, gardé par le
navigateur, § 15.AQ), le problème du calcul pour le score local (1,1 Mo) et les données de la grille,
que le module charge au démarrage quel que soit l'écran.

**Tests** : `services/resourceSchema.test.ts`, `services/relatedRecords.test.ts` (requête groupée par
tour, champs manquants seuls, invalidation et réponse périmée, découpage),
`SearchableSelect.remote.test.ts` (rien fermé, ouverture, pause de frappe, domaine, lecture seule,
nom lu par identifiant ; many2many : exclusion au serveur, couleur), `widgets/registry.remote.test.ts`,
`utils/listFields.test.ts`, `GenericList.neededFields.test.ts`, `GenericList.columnFilter.test.ts`
(« correspond à » : ressource liée lue une fois, au filtre appliqué), `Many2ManyOrderedList.test.ts`,
`Many2ManyCheckboxes.test.ts`, `OwnedRelationField.test.ts`, `GenericListModal.selection.test.ts`,
`timetable.targeted.test.ts` (projection `grid`).


### AT. Toutes les listes d'une ressource servies par le serveur (audit SEP-5 temps 2, côté front, 2026-12-30)

**Le problème** ([SEP-5](../archive/audit_architecture.md#sep-5)). `GenericList` recevait **toute** la ressource
(`fetchAllGenericItems`, pages de 500) puis filtrait, triait, regroupait, totalisait et paginait dans le
navigateur, avec un portage TypeScript du langage de domaines : une charge proportionnelle à la taille
de la base, et deux sémantiques du même langage. Le tableau de bord, le menu guidé et le tableau croisé
téléchargeaient de même des ressources entières pour les compter (≈ 7,6 Mo sur une copie de la démo).
Le serveur sait désormais tout cela (§ 5.I) : `?domain=`, `order=`, `skip/limit`, `fields=`,
`read_group`.

**1. Une interface de source de données, deux implémentations** (`composables/listData.ts`). La liste
décrit son état — domaine, tri (ou `defaultOrder`), page, lignes par page (`null` : « Tout »),
regroupement, arbre, colonnes à sous-totaliser, groupes et nœuds dépliés (`ListDataState`, des
*getters* réactifs) — et lit les mêmes sorties (`ListData`) : lignes de la page, total, groupes de
premier niveau (`ListGroupNode` : libellé, effectif en **lignes** comme Odoo, sous-totaux, puis
`children` ou `rows` une fois chargés), lignes de l'arbre et ses métadonnées, `loading`, `fetching`,
`error`, `allIds()` (toutes les lignes du filtre) et `loadMore(groupe)`.
- **Serveur** (`useServerListData.ts`) : **toute liste d'une ressource que le serveur sait chercher,
  petites tables comprises**, sans seuil. `GenericList` la reçoit par sa prop `source`
  (`ServerListSource` : ressource, filtres d'égalité et `ids` de l'écran — `listConfig.filters`, popin
  d'une cellule de pivot —, domaine imposé — liste détail, mode sélection —, projection `fields`).
- **Mémoire** (`useMemoryListData.ts`) : des lignes déjà dans le navigateur, passées par `items` — liste
  intégrée d'un formulaire en cours de saisie (`OwnedRelationField`, ses lignes ne sont pas en base),
  lignes d'un assistant (`ListPreviewField`), ressource **virtuelle** que le serveur ne sait pas
  chercher (TRMD, lignes de qualité, lignes de l'audit STS… : `TransientModel`, sans route
  `read_group`). Petits volumes par nature : filtre (conditions simples, § 2 ci-dessous), tri,
  regroupement, pagination, dans le navigateur. Ce n'est pas un second mode de la même liste : une
  autre source.
- **Qui décide** : le schéma. `ResourceSchema.isSearchable(r)` (`services/resourceSchema.ts`) est vrai
  quand la route `GET /api/generic/{r}/read_group` est publiée — elle ne l'est que pour un modèle réel.
  Un composant qui choisit au montage attend le schéma (`useSchemaReady()`), sans quoi il prendrait une
  ressource réelle pour une virtuelle et la téléchargerait entière ; la liste principale d'`App.vue`
  reste sous l'indicateur de chargement tant que le schéma manque (`masterListMode` : `pending`,
  `server`, `memory`). `GenericList` porte les deux sources (`pickListData`) : la même instance passe
  d'une ressource virtuelle à une réelle ; la source inactive ne fait aucune requête.
- **La grille horaire n'est pas une `GenericList`** : elle garde ses données (projection `grid`,
  § 15.AS point 6).

**2. Ce que fait la source serveur.**
- **Page** : `searchGenericList(r, {domain, order, offset, limit, fields, filters})`
  (`services/api.ts`) ; « Tout » (`disablePagination: true` compris) lit toutes les pages
  (`searchAllGenericList`, pages de 1 000), rendues par le fenêtrage virtuel (§ 15.C). L'ordre est
  celui de la colonne triée (`name desc`), sinon `listConfig.defaultOrder` (`orderString`) ; un lien se
  trie sur le nom de l'enregistrement lié, une énumération sur sa valeur (comme Odoo), les vides en
  dernier.
- **Regroupement** : `read_group(groupby=[premier niveau], fields=["col:sum"|"col:avg"…], offset,
  limit)` — les groupes de premier niveau sont paginés comme avant. Un groupe déplié charge ses
  sous-groupes (`read_group` sur son `__domain`, niveau suivant) ou ses lignes (`?domain=__domain`,
  autant que **la taille de page choisie** en bas de la liste — 10 à 100, 1 000 pour « Tout », la plus
  grande page du serveur —, puis « Voir plus (N autres lignes) », une taille de page de plus ; 80 fixes
  jusqu'au 2026-12-30). **Groupes dépliés d'office** (`autoExpandLevel`, décision n° 16 du suivi de
  l'audit, 2026-12-30) : quand le niveau demandé est le dernier (ses groupes ont des lignes) et déplié
  d'office, le `read_group` porte `expand` (§ 5.I : taille de page, ordre et projection de la liste,
  garde-fou `autoExpandMaxGroups`) et chaque groupe arrive **avec ses premières lignes**
  (`__records`) : Cours › Liste regroupée par matière, 2 requêtes au lieu de 32 (une par groupe
  déplié), 52 requêtes SQL au lieu de 1 010 (mesures au § 5.I). C'est aussi vrai des sous-groupes du
  dernier niveau lus au dépliage d'un groupe (MEF par établissement puis niveau : une requête par
  établissement, plus une par niveau) ; le premier niveau d'un regroupement à plusieurs niveaux, et la
  vue arbre, restent lus au dépliage. Les lignes reçues servent le groupe tant qu'aucune lecture plus
  récente n'existe (`nodeData` : celles chargées au dépliage, de la génération courante, priment ;
  celles d'un « Voir plus » sont relues à la même taille après une écriture) : un groupe déplié
  d'office, replié puis rouvert, ne fait aucune requête. Au-delà du garde-fou, le serveur ne lit
  aucune ligne et aucun groupe n'est déplié. Libellés : `[id, nom]` d'un lien,
  période d'une date (`formatDateGroupLabel`, le serveur renvoie le premier jour : semaine ISO « W53
  2026 », « Mars 2026 »), libellé d'option, « Aucune valeur ». Granularités : jour, semaine, mois, année
  — pas de **trimestre** au serveur, le sélecteur ne le propose plus pour ces listes
  (`GenericListGroupByPicker`, prop `granularities`). **Sous-totaux** : calculés par la base, seulement
  pour une colonne dont le champ est publié agrégeable (`aggregator` du schéma, recopié dans les champs
  par `App.vue::getFormFieldsConfig`) — un champ calculé sans expression SQL n'a plus de sous-total ; la
  ligne de total du pied de tableau reste la somme des lignes affichées (§ 15.W). Le total de lignes
  d'une liste groupée ou en arbre est un comptage à part (une ligne d'un lien multiple appartient à
  plusieurs groupes).
- **Vue arbre** (`listConfig.treeBy`) : les racines de la page — sans parent, **ou dont le parent ne
  vérifie pas le filtre** (`[parent, '=', false] | !(parent any <filtre>)`, même règle que la mémoire :
  une ligne ne disparaît jamais parce que son parent est filtré) ; un `read_group` sur le champ parent
  dit quelles lignes ont des enfants ; les enfants d'un nœud se lisent quand on le déplie (1 000 au
  plus).
- **Date-heure filtrée par jour** (`create_date = 28/12`) : envoyée comme l'intervalle de ce jour en
  heure locale, exprimé en UTC (`serverDomainOf`), le serveur comparant des horodatages UTC (§ 5.I).
  Le regroupement d'une date-heure par période reste celui du serveur, en UTC.
- **Brouillons** : une ligne ajoutée en saisie directe et pas encore enregistrée (id « new_… ») est
  passée par `draftRows` et affichée en tête de la page, hors domaine et hors ordre. Enregistrée, elle
  quitte les brouillons et revient avec la page rechargée, à sa place.
- **Une ligne modifiée peut sortir de la page** (comportement d'Odoo, documenté comme tel) : la
  réponse du serveur à une saisie remplace aussitôt la ligne dans les pages en cache
  (`services/listCache.ts::patchCachedRows`) ; l'invalidation qui suit (`resource:mutated`) relit la
  page, et une ligne qui ne vérifie plus le filtre, ou que le nouveau tri place ailleurs, en disparaît.
  La fiche ouverte, elle, reste sur l'enregistrement.

**3. Cache** (TanStack Query, § 15.T). Clés `['genericList', r, {filters, domain, order, offset,
limit, fields}]` (page), `{readGroup: …}` (groupes, avec les paramètres d'`expand` : une autre taille
de page, un autre ordre ou une autre projection font une autre requête de groupes ; les lignes reçues
vivent dans cette entrée, pas d'entrée par groupe à tenir à jour), `{tree: …}` (racines), `{total: domaine}`
(nombre de lignes d'une liste groupée), `{count: domaine}` (tuiles, ci-dessous) : **toutes sous le
préfixe de la ressource**, si bien que l'invalidation par préfixe déjà en place
(`invalidateResourceCache`, après toute écriture) marque tout périmé et ne recharge que ce qui est
affiché. La page affichée **reste à l'écran pendant le chargement** de la suivante (`placeholderData`
= `keepPreviousData`, pour la même ressource seulement, le tableau à demi transparent) ; la **page
suivante est préchargée** (`prefetchQuery`). Une page est **périmée dès sa lecture** (`staleTime` 0,
décision n° 19, ci-dessous « Fraîcheur des données ») : une liste remontée s'affiche depuis le cache
puis relit le serveur ; seule la page préchargée reste fraîche 10 secondes ; une écriture invalide de
toute façon. Le tableau n'est grisé (`is-fetching`) que s'il montre les lignes d'une autre vue en
attendant les siennes (`isPlaceholderData`), pas pendant la relecture d'une vue déjà en cache. Les
requêtes de page ne transmettent pas de `signal` : une liste démontée puis remontée aussitôt (au
chargement d'un écran) réutilise la requête en cours au lieu de l'abandonner et d'en relancer une. La
première requête attend que les filtres enregistrés de la ressource soient lus et, s'ils s'appliquent
d'office, appliqués (`filtersReady`) : pas de page sans filtre aussitôt remplacée. Plus de rechargement
en double après une écriture : `refreshActiveGenericPanelIfMatches` n'invalide plus ce que le
gestionnaire de `resource:mutated` vient d'invalider, et la suppression, la création et la duplication
d'une liste servie par le serveur s'en remettent à cet événement.

**4. Sélection.** La case de l'en-tête sélectionne la page ; le lien **« Sélectionner les N lignes
correspondantes »** (et Ctrl+A sur la liste active) étend la sélection au **domaine** : la source lit
les identifiants de toutes les lignes du filtre (`allIds()`, une requête `fields=id` au serveur), chargées
ou non. Les actions la reçoivent telle quelle : suppression groupée et duplication (les lignes non
chargées passent comme `{id}`), modification groupée (la fiche groupée relit les enregistrements jusqu'à
200 ; au-delà, elle ne montre pas de valeur commune et écrit la valeur saisie sur toute la sélection),
export et impression (les identifiants), actions métier (`active_ids`). La condition d'une action
groupée ne s'évalue que sur les lignes chargées (le serveur vérifie chaque enregistrement). Sans
sélection, l'export porte sur toutes les lignes du filtre (`allIds()`). La copie (Ctrl+C) relit par
identifiants les lignes sélectionnées non chargées. Une liste servie par le serveur ne purge plus sa
sélection à chaque page : après une écriture sur sa ressource, elle vérifie au serveur
(`ids=…&fields=id`) que les lignes sélectionnées existent encore.

**5. Capacités et filtres.** Une colonne n'est triable que si son champ est publié triable — dans une
liste servie par le serveur, une colonne sans champ ou un champ calculé sans expression SQL n'est plus
présenté comme triable, même si l'écran le déclare ; l'entonnoir et le sélecteur de regroupement suivent
déjà `filterable` et `groupable` (§ 15.X). Les filtres enregistrés et prédéfinis sont envoyés **tels
quels** au serveur ; les facettes cochées se combinent en OU, chacune ramenée à une expression
(`normalizeDomain` : un filtre `[A, B]` reste « A et B » dans un OU — la combinaison précédente le
déformait en `(A ou B) et …`). **Groupes de filtres prédéfinis** (2026-12-30) : un filtre de
`listConfig.predefinedFilters` peut porter `group`, comme les séparateurs de filtres d'Odoo — les filtres
cochés d'un même groupe se combinent en OU, les groupes entre eux en ET ; sans groupe, le groupe commun,
avec les filtres personnalisés enregistrés (comportement d'avant). Le sélecteur trace un trait avant le
premier filtre d'un autre groupe. Premier usage : la liste des cours (« Cours simples », « Cours composés
(parents) », « Cours composés (enfants) » dans le groupe `structure` ; « Non placés » et « Décomposition
incomplète » chacun dans son groupe, qui s'ajoutent donc aux autres) ; tests `list/useListFilters.test.ts`. **Un filtre que le serveur refuse** (400 : filtre enregistré sur un champ
qui n'est plus filtrable, valeur mal formée) affiche à la place des lignes « Ce filtre ne peut pas être
appliqué : <message du serveur> », avec « Retirer les filtres » (les facettes sont décochées, rien
n'est supprimé) — `ApiError {status, code, message}` (`services/apiError.ts`, § 15.AU). « Correspond à » (`any`)
n'est proposé que pour une liste servie par le serveur, qui l'évalue.

**6. L'évaluateur du navigateur réduit** (`utils/domain.ts`). Il évalue une condition sur **un**
enregistrement en mémoire : conditions d'un formulaire en cours de saisie (§ 5.F, SEP-2), lignes d'une
source mémoire, repli du comptage d'une tuile. Plus de contexte de relations : `DomainContext` ne porte
que `isDateTime` ; `any` n'est évalué que par le serveur (faux dans le navigateur) ;
`utils/domainContext.ts`, l'injection `loadResourceRecords` et la lecture d'une ressource liée entière
pour un sous-filtre sont supprimés. Le jeu de cas commun (`domain.parity.test.ts`) garde les deux
évaluateurs d'accord.

**7. Les autres listes.**
- **Liste principale** (`App.vue`) : `masterListSource` (ressource, `listConfig.filters`, projection
  `listProjection`, § 15.AS point 5). Les lignes de la page reviennent par `rows-change` dans
  `genericItems` (largeur des colonnes, maître d'une liste détail) ; une ligne d'une autre page
  (sélection sur le domaine, URL) est relue par son identifiant (`readFullRecords`, par paquets de 200).
  Ressource virtuelle : `genericListQuery`, comme avant.
- **Liste détail** : `detailListSource`, domaine `[[filterByField, 'in', valeurs du maître]]` (les
  valeurs lues sur la ligne du maître, sinon sur l'enregistrement relu) ; liste annexe : toute la
  ressource. Plus de ressource entière téléchargée puis filtrée.
- **`GenericListModal`** : fenêtre d'une cellule de pivot (`ids`), enfants d'un parent
  (`filterField`), « Rechercher plus… » (domaine du champ, identifiants exclus, recherche par nom
  `display_name ilike` **après 300 ms de pause de frappe**) ; les lignes choisies sont rendues avec
  leur nom (lignes vues). Brouillon (`draftItems`) : mémoire.

**8. Tableau de bord, menu guidé, tableau croisé** (§ 28.Q, § 15.L). Une étape ou un point à traiter
ne lit qu'un **nombre de lignes** (`utils/tiles.ts` : `tileCountRequests`, `stepState(step, countOf,
…)`, `stepDetail(step, countOf)`), demandé au serveur avec le domaine de la tuile
(`services/tileData.ts::countQueryOptions` : `?domain=&fields=id&limit=1`, son `total`). Replis, sans
changer le chiffre : un domaine sur un champ que le serveur ne filtre pas (ou un 400) lit les seules
colonnes du domaine (`?fields=`) et les compte avec l'évaluateur ; une ressource virtuelle est lue
entière, une fois. L'anneau et les statistiques (ressources virtuelles) lisent toujours des
enregistrements (`tileRecordResources`). Le menu guidé demande les mêmes comptages
(`useMenuGuidance`, `useQueries`, `staleTime` 0 depuis la décision n° 19). Le **tableau croisé** informatif (cellules
agrégées, ni sélection ni couleur) vient entièrement de `read_group` (croisements et lignes, `lazy:
false`) ; un tableau croisé qui sélectionne ou colore lit les seules colonnes utiles (`?fields=`), les
noms dans `relation_names` — plus aucune ressource liée chargée entière pour nommer ses axes.

**Mesures** (copie de la base de démo, serveur uvicorn lancé sur la copie avec le bundle construit —
avant : le front du commit `6375bd4`, après : l'arbre de travail —, administrateur local connecté,
Chromium du système sans tête, chaque écran dans un contexte neuf, octets décodés ; un seul serveur à
la fois) :

| Écran | Avant | Après |
|---|---|---|
| Cours › Liste : requêtes d'API / octets | 45 / 6,38 Mo | 47 / 5,67 Mo |
| dont API générique | 24 / 2,24 Mo | 26 / 1,53 Mo |
| dont la liste des cours | 2 pages, 757 Ko | 1 page de 30 racines, 27 Ko |
| premières lignes affichées | 4,0 s | 2,5 s |
| Élèves : requêtes d'API / octets | 47 / 11,62 Mo | 53 / 5,67 Mo |
| dont API générique | 29 / 7,48 Mo | 35 / 1,52 Mo |
| dont la liste des élèves | 2 pages, 175 Ko | page et page suivante, 10 Ko |
| dont le menu guidé (Pré-rentrée) | cours, élèves, services… entiers, ≈ 6 Mo | 13 comptages (0,6 Ko en tout) et 2 lectures de repli (2 × 5 Ko) |
| premières lignes affichées | 1,6 s | 1,05 s |
| Tableau de bord : requêtes d'API / octets | 48 / 11,94 Mo | 60 / 6,33 Mo |
| dont API générique | 32 / 7,80 Mo | 44 / 2,19 Mo |
| chiffres affichés | — | identiques (texte du panneau comparé) |

Le temps du tableau de bord (≈ 75 s sur cette machine, avant comme après) est celui des tuiles
différées calculées par le moteur. Reste, sur chaque écran : le schéma (2,9 Mo décodés, gardé par le
navigateur, § 15.AQ), le problème du calcul pour le score local (1,1 Mo) et les données que le module
de la grille charge au démarrage quel que soit l'écran (cours en projection `grid`, enseignants, salles
requises, classes, élèves : ≈ 1,4 Mo).

**Tests** : `composables/listData.test.ts` (combinaison des domaines en OU, ordre, date-heure par jour
local, libellés des périodes), `components/GenericList.server.test.ts` (page, projection et total ;
tri au serveur, colonne non triable ; page suivante préchargée ; « Sélectionner les N lignes
correspondantes » et suppression groupée de lignes non chargées ; groupes et sous-totaux par
`read_group`, lignes au dépliage, « Voir plus » à la taille de page ; groupes dépliés d'office avec
leurs lignes par `expand`, sans requête par groupe, repli puis dépli sans requête, taille de page
changée ; garde-fou ; deux niveaux, sous-groupes avec leurs lignes ; filtre refusé, message et retrait ; « correspond à »
envoyé tel quel ; brouillons), `services/tileData.test.ts` (comptage au serveur, replis),
`GenericPivot.readGroup.test.ts`, `GenericListModal.selection.test.ts` (source, recherche après une
pause), `utils/tiles.test.ts`, `utils/domain.test.ts` (évaluateur réduit) ; les tests des listes en
mémoire restent ceux de `GenericList.*.test.ts`.

**Fraîcheur des données** (décision n° 19 du suivi de l'audit, 2026-12-30). Avant, une page de liste,
un groupe ou un comptage restait frais 30 secondes, toute autre donnée 60 (défaut de `main.ts`) : la
modification d'un autre utilisateur n'apparaissait qu'une fois ce délai passé. Désormais, comme Odoo
qui relit les données à chaque ouverture d'une vue :

- **Données : `staleTime` 0.** Défaut du client (`services/queryClientConfig.ts`, lu par `main.ts`),
  repris explicitement par les listes (`LIST_STALE_TIME` de `composables/useServerListData.ts`) et
  les comptages (`COUNT_STALE_TIME` de `services/tileData.ts`). Une requête montée (liste, groupes,
  nombre de lignes, menu guidé, caches `useGenericCache` et listes de la grille) se relit à chaque
  nouvel abonné ; un appel impératif (`fetchQuery` : tableau de bord, tableau croisé, lignes d'un
  groupe déplié, grille) relit toujours. Le partage des requêtes identiques **en vol** reste : un
  écran qui monte plusieurs observateurs d'une même clé, ou un tableau de bord et le menu guidé qui
  demandent le même nombre au même moment, ne font qu'une lecture.
- **La version en mémoire s'affiche d'abord.** Liste : les données de la clé sont en cache, rendues
  aussitôt, `placeholderData` ne servant qu'au changement de vue ; sous-groupes et lignes d'un groupe
  déplié : `loadNode` affiche l'entrée du cache pendant la lecture ; tableau de bord : chaque tuile
  reprend le nombre ou les enregistrements du cache (`showCached`, tuiles différées comprises) et
  n'affiche « Chargement en cours… » que si rien n'est en cache — l'actualisation à la main garde
  donc les chiffres affichés, l'icône tourne ; tableau croisé : rendu depuis le cache (`fromCache`),
  puis relu (`fromServer`). Le partage structurel de TanStack garde la même donnée quand la relecture
  n'a rien changé : rien n'est redessiné, la page suivante n'est pas préchargée de nouveau.
- **Page suivante préchargée** : fraîche `PREFETCHED_PAGE_STALE_TIME` (10 s) tant qu'elle n'a pas
  été relue (`staleTime` fonction de la requête, marque `prefetchedAt` liée à l'instant de sa
  lecture). « Page suivante » dans ce délai l'affiche sans la relire ; passé ce délai, elle
  s'affiche depuis le cache et se relit. Sans ce délai, chaque page coûterait deux lectures (le
  préchargement, puis la relecture à l'affichage) ; sans préchargement, « Page suivante » attendrait
  le serveur.
- **Exception : l'assistant IA** (`modules/llm_base/context.ts`, `ASSISTANT_READ_STALE_TIME` de
  60 s). Un tour de conversation enchaîne les outils, et `displayName` relit la ressource à chaque
  nom : sans délai, chaque appel retéléchargerait la ressource entière (les cours : plusieurs Mo).
  Rien n'y est affiché, et une écriture invalide ce cache comme les autres.
- **Métadonnées : `staleTime: Infinity`** porté par chaque requête, jamais par le défaut : schéma de
  l'interface (`services/uiSchema.ts`), actions des modèles (`services/genericActions.ts`). Menus,
  traductions, droits (`/api/ui/access`) et `whoami` n'utilisent pas TanStack (caches propres).
- **Pas de relecture au retour sur l'onglet** (`refetchOnWindowFocus: false`, inchangé) : Odoo ne le
  fait pas, et chaque changement de fenêtre relirait toutes les listes, tous les comptages et les
  caches affichés. La relecture au retour du réseau (`refetchOnReconnect`, défaut de TanStack) relit
  désormais toutes les requêtes affichées.
- **Grille horaire** : inchangée. `loadData` invalidait déjà ses ressources avant de les relire
  (jeton d'écriture périmé, fin de calcul, § 15.T) ; elles sont relues à chaque ouverture du
  visualiseur, comme avant. Les listes que la grille lit par `useGenericCache` et
  `useTimetableLists` (établissements, périodes, groupes, matières, réglages, services de
  demi-pension…) se relisent à chaque ouverture.

**Mesures** (copie de la base de démo, uvicorn seul sur la copie, port 8798, administrateur de test
ajouté à la copie ; bundles construits à part — avant : l'arbre de travail sans ce changement,
après : avec — ; Chromium du système sans tête, navigation dans l'application par
`history.pushState` et `popstate`, un seul onglet ; requêtes d'API comptées à chaque étape, attente
du réseau au repos) :

| Étape | Avant | Après |
|---|---|---|
| Élèves, ouverture (chargement de la page) | 36 | 36 |
| Enseignants, première ouverture | 6 | 6 |
| Enseignants, « Page suivante » aussitôt | 2 (page 3 préchargée, noms des matières) | 2 (idem : la page 2 préchargée n'est pas relue) |
| Élèves, retour | 1 (filtres enregistrés) | 2 (+ la page relue) |
| Élèves, « Page suivante » (page 2 préchargée bien avant) | 1 | 2 (+ la page 2 relue, affichée depuis le cache) |
| Élèves, « Page suivante » 11 s plus tard | 1 | 2 (+ la page préchargée, passé son délai) |
| Cours (vue arbre), première ouverture | 11 | 11 |
| Enseignants, retour | 1 | 2 |
| Cours, retour | 1 | 4 (+ racines, nombre de lignes, parents) |
| Tableau de bord, première ouverture | 24 (+ 4 différées) | 24 (+ 4 différées) |
| Tableau de bord, retour | 4 (différées encore en cours) | 27 (tous les comptages relus) |
| Visualiseur, ouverture, autre écran, retour (cumulés) | 31 | 28 |

Sur chaque liste revisitée, les lignes étaient affichées 150 ms après la navigation, avant comme
après. Tableau de bord revisité (ouvert 8 s, quitté 2 s) : à 100 ms, 300 ms et 1 s, aucune tuile « en
chargement » et le même texte qu'à la première ouverture (sauf « Calculé le », affiché à la fin de
la relecture). Visualiseur : la grille relit ses 8 ressources à chaque ouverture, avant comme après ;
la répartition des autres lectures entre les trois étapes dépend du moment où le réseau se calme.
Le coût est celui que la décision accepte : une lecture par vue ouverte, et pour le tableau de
bord celle de tous ses comptages, dont les tuiles différées (calculées par le serveur).

**Une seule lecture de la liste affichée au chargement de la page** (corrigé le 2026-12-31, entrée 40
du suivi de l'audit). Constaté avec la décision n° 19 : la première page de la liste affichée était
parfois lue deux fois au chargement de la page, et la liste des enseignants jusqu'à trois fois. Deux
invalidations du démarrage la relisaient, quel que soit le `staleTime` (lecture déjà revenue :
relancée ; encore en vol : partagée par TanStack) :
- `App.vue::reloadAllData`, appelé au démarrage comme après un jeton périmé, invalidait le panneau
  générique affiché (`refreshActiveGenericPanel`) — alors que cet écran charge lui-même ses données :
  sa liste (requêtes de `GenericList`, ou de `useListFormScreen` en mode mémoire, activées dès que la
  feuille est classée), sa liste de détail (relue à l'arrivée du schéma et des lignes du maître) ;
- la grille d'emploi du temps (`timetable.ts::loadData`) invalide ses huit ressources avant de les
  lire ; or la clé sans filtre d'une ressource (`['genericList', 'teachers']`) est un **préfixe** de
  toutes ses listes : enseignants, salles, classes, personnels, sites, besoins de salle affichés
  étaient relus une fois de plus.

Le démarrage et le rechargement sont désormais deux opérations distinctes
(`composables/appDataLoading.ts`, `createAppDataLoading`) :
- **démarrage** (`loadAtStartup`, une fois la base choisie, le schéma lu et les modules activés) : les
  données des modules seulement — la grille, dont dépendent le score et le suivi d'un calcul en
  cours —, en **premier chargement** (`reloadData({ initial: true })`, `ModuleReloadOptions` de
  `modules/registry.ts`) : rien n'a changé sous nos pieds, la grille lit ses ressources sans rien
  invalider. Le schéma n'est pas concerné : lu juste avant (`loadUiSchema`), il reste en cache pour la
  session ;
- **rechargement global** (`reloadAll`, jeton d'écriture périmé, dont la fin d'un calcul lancé
  ailleurs) : inchangé — les données des modules, invalidation comprise, puis le panneau générique
  affiché (`refreshActiveGenericPanel`). Là, relire la liste affichée est voulu. La fin d'un calcul
  suivie dans l'onglet (`host.reloadData`), le retour sur une page de module et la suppression avec
  impact restent des rechargements (invalidation de la grille).

Mesuré sur une copie de la base de démo (serveur à part, Chromium sans tête, 8 chargements de page par
écran, lectures de la première page de la liste affichée) : Élèves `1-2-2-1-2-2-1-1` avant, une à
chaque chargement après ; Enseignants `1-3-3-1-1-1-1-1` avant, une à chaque chargement après ; 36
requêtes d'API par chargement après, 36 à 38 avant. Un jeton périmé simulé
(`write-token:stale`) relit toujours la liste affichée. **Limite connue, gardée** (décision du
2026-12-31) : ce rechargement-là la lit deux fois (invalidation du panneau, puis préfixe de la
grille). C'est rare (fin d'un calcul lancé ailleurs) et peu coûteux ; la correction envisagée —
grille limitée à sa propre clé, autres listes marquées périmées sans relecture (`refetchType:
'none'`) — laisserait périmées les autres listes visibles de ces ressources (liste de détail, fenêtre
de liste, comptages), sauf à les relire une à une : écartée.

**Tests** : `components/GenericList.freshness.test.ts` (réglage de l'application ; liste revisitée
affichée depuis le cache, sans grisé, relue en une requête puis mise à jour ; autre vue grisée
jusqu'à sa réponse ; page préchargée non relue dans son délai, relue passé ; sous-groupes revisités
affichés depuis le cache pendant leur relecture), `GenericDashboard.test.ts` et
`GenericPivot.readGroup.test.ts` (revisités : cache affiché, serveur relu), `services/uiSchema.test.ts`
et `services/genericActions.test.ts` (métadonnées non relues avec les réglages de l'application).
Démarrage : `composables/appDataLoading.test.ts` (contrôleur des écrans et liste réels : une lecture
de la première page au démarrage, qu'elle soit revenue ou en vol ; une relecture après un jeton
périmé) et `modules/timetable_base/timetable.targeted.test.ts` (premier chargement de la grille sans
relire une liste affichée des enseignants ; un rechargement la relit).

### AU. Une seule lecture des erreurs de l'API, comportements par code (audit SEP-6 point 4, 2026-12-30)

**Le constat.** La lecture d'une réponse en échec était réécrite à chaque appel : une trentaine de
lectures de `.detail` dans `services/api.ts`, cinq copies du formatage de la liste de Pydantic,
d'autres dans `AdminConsole.vue`, `App.vue`, les pages de connexion, le module du calcul
(`SolverRequestError`) et la grille (`PlacementConflictError`, `readPlacementResponse`).

**1. `ApiError {status, code, message, details}`** (`services/apiError.ts`). `apiFetch`
(`services/api.ts`) rend la réponse si elle réussit, et sinon **lève** une `ApiError`, lue une seule
fois pour toute l'application (`ApiError.fromResponse`, sur une copie du corps). Elle lit l'enveloppe
du serveur (§ 18.J) et, pour un serveur plus ancien ou une réponse simulée, chacune des anciennes
formes (`detail` texte, objet avec code, `confirmation_required`, liste de Pydantic, `{detail,
conflicts}`) ; un corps illisible donne le code du statut et le texte du statut. Avant de lever,
`apiFetch` traite les codes qui concernent toute l'application : redirections (`NOT_AUTHENTICATED`,
`MASTER_IDENTITY_FORBIDDEN`, `WRONG_DATABASE_FOR_LOCAL_IDENTITY`, `NOT_PROVISIONED`, `USER_INACTIVE`,
`PASSWORD_CHANGE_REQUIRED`, `DATABASE_REQUIRED`/`DATABASE_UNKNOWN`), confirmation d'un calcul sans
nouvelles (`SOLVE_LEASE_STALE`, rejeu), jeton d'écriture (évènement `write-token:stale`, dont
`wasWriteAttempt` vaut maintenant « code `WRITE_TOKEN_STALE` »). L'écriture refusée parce qu'un autre
onglet a ouvert une autre base lève `DATABASE_CHANGED_ELSEWHERE` (code propre à l'interface). Les
fonctions de `api.ts` n'ont plus de branche `if (!response.ok)` ; celles qui tolèrent un échec
(`fetchDefaults`, droits d'accès, aide au placement) l'attrapent. La confirmation à l'enregistrement et
la suppression avec impact lisent `CONFIRMATION_REQUIRED` (`details.confirmation_required`). Les pages
qui appellent l'API sans `apiFetch` (connexion, réinitialisation du mot de passe : aucune session
encore) lisent l'erreur par `ApiError.fromResponse`. Les écrans affichent `error.message` ;
`isApiError(error, code)` reconnaît un cas. `ApiRequestError`, `SolverRequestError` et la classe
`PlacementConflictError` du front ont disparu. Le Worker du calcul transmet le corps du refus de
renouvellement du bail, que la page lit par `ApiError.fromBody`.

**2. Comportements par code** (`services/errorBehaviors.ts`). Un code peut appeler plus qu'un
message ; le comportement est enregistré une fois, par celui qui le connaît : le socle
(`registerErrorBehavior`, dans `App.vue`), un module par son branchement `errorBehaviors` (`AppHooks`,
enregistré à l'activation du module, `modules/registry.ts`). Il est lancé par `showError(error,
repli)` (store des notifications, exposé aux modules comme `AppHost.notifyError`) : le comportement du
code s'il y en a un — l'erreur est alors marquée `handled` et rien d'autre n'est affiché —, sinon le
message en notification d'erreur. Un comportement peut rendre `false` pour laisser afficher le message.
Les chemins d'enregistrement d'`App.vue` (édition en ligne, duplication, suppression), `GenericListModal`,
la Fiche T et les gestes de la grille passent par `showError` ; l'enregistrement d'une fiche aussi, mais
par la fiche elle-même (§ 15.AX, « Refus du serveur ») : le `saveHandler` de l'écran (fiche en panneau,
fiche en fenêtre, `SingleRecordForm`) lève le refus au lieu de l'afficher, et `GenericForm` met en
erreur les champs cités par une `VALIDATION_ERROR` (`details.fields`) ou passe l'erreur à `showError`.
L'édition en ligne d'une liste fait de même avec ses cellules : le parent offre d'abord le refus à la
liste (`feedback.rejected`, § 15.AX), puis `showError` si elle ne l'a pas pris.
Comportements livrés :

| Code | Déclaré par | Comportement |
|---|---|---|
| `WRITE_TOKEN_STALE` | socle (`App.vue`) | notification « Les données ont été modifiées entre-temps… Votre action n'a pas été appliquée » ; le rechargement est fait par l'évènement du jeton |
| `PLACEMENT_CONFLICT` | `timetable_base` (`timetable.ts::openPlacementConflict`) | ouvre la fenêtre de conflit avec `details.conflicts` et `details.course`, que le refus vienne de la grille, de la Fiche T ou du formulaire générique ; sans `details.course` (cours en création), simple message |
| `SOLVE_LEASE_LOST`, `SOLVER_ENGINE_OUTDATED` | `timetable_solver` (`solver.ts`) | rien de plus : le bilan « Calcul interrompu » de la fenêtre de calcul le dit déjà, avec la raison du serveur (`useClientSolve.ts::settleFailure`) |

La fenêtre de conflit est montée à la racine par une couche du module (`PlacementConflictOverlay.vue`,
`overlays` de `timetable_base/index.ts`) et non plus par le visualiseur : elle s'ouvre aussi quand le
refus vient d'un formulaire, hors de la grille. Après « Retirer et placer » ou « Échanger », les
listes de cours sont marquées périmées (`invalidateResource('courses')`).

**3. Rattrapage d'un enregistrement refusé** (`services/errorBehaviors.ts`, 2026-12-30). Un
comportement agit après coup : l'enregistrement a échoué. Pour certains refus, l'utilisateur peut
régler le problème et enregistrer quand même. Un module enregistre un **rattrapage** par code
(`writeRecoveries` d'`AppHooks`) ; `updateGenericItem` (`services/api.ts`) le lance quand le PATCH
générique est refusé, avec ce qu'il envoyait (`RefusedWrite {resource, id, values}`), comme il lance
déjà la confirmation à l'enregistrement : la promesse de l'enregistrement **attend** la décision de
l'utilisateur, puis rend l'enregistrement relu (l'écran le traite comme un enregistrement réussi) ou
échoue avec l'erreur d'origine marquée `handled` (rien n'a été enregistré, la fiche garde sa saisie,
aucun second message). Un rattrapage rend `null` pour ne pas prendre le refus en charge : l'erreur suit
alors le chemin ordinaire (`showError`, comportement du code). Les écrans n'en savent rien. Seul
rattrapage livré : `PLACEMENT_CONFLICT` sur un cours (`timetable.ts::recoverCourseWrite`, § 15.O bis,
« Retirer et placer depuis une fiche »). Une seule fiche attend à la fois : un second refus pendant
que la fenêtre attend est affiché comme un message.

Tests : `services/apiError.test.ts` (chaque forme lue, comportements, `showError`),
`services/api.test.ts` et `api.solveLease.test.ts` (`apiFetch` lève, redirections par code, jeton),
`modules/timetable_base/timetable.conflict.test.ts` (fenêtre ouverte depuis la grille et depuis un
formulaire, sans `details.course`, « Retirer et placer », conflit restant),
`modules/timetable_solver/api.test.ts` (moteur périmé). Tests de bout en bout adaptés :
`e2e/mobile.spec.ts` (le geste appelle `set_placement`), `e2e/detached-students.spec.ts` (enveloppe
`CONFIRMATION_REQUIRED`).

### AV. Contrôleur d'écran, registre unique des panneaux, structure du front et règle des imports (audit GEN-1 étape 2 et MOD-2, 2026-12-30)

**Le constat.** `App.vue` (2 451 lignes) était le contrôleur de tous les écrans génériques (conversion
du schéma en champs et en colonnes, maître/détail, suppression avec impact, duplication, état d'URL,
fiches en fenêtre) et choisissait les panneaux du socle par une cascade de `v-if`, alors que ceux des
modules passaient par un registre. Le socle du front contenait aussi du métier « emploi du temps »
(magasins de données et de réglages de la grille, composable de la grille horaire, types, appels
`/api/timetable/*`), sans aucun garde-fou contre un import d'un module.

**1. Le contrôleur d'écran** (`composables/useListFormScreen.ts`). Un composable, créé une fois par
`App.vue` (`useListFormScreen({ resourceSchema, modulesActivated, reloadModuleData })`) et posé pour
les descendants par une clé d'injection typée (`LIST_FORM_SCREEN_KEY`) ; un panneau du socle le lit
par `useScreen()`. Il porte tout l'état de l'écran affiché : feuille et classement page de module /
écran générique, liste maître (source serveur ou mémoire, projection, brouillons), fiche (création,
modification, modification groupée, relation liée `relationName`), liste détail filtrée par le maître
ou annexe, suppression (confirmation, impact annoncé par le serveur, promesse rendue à un module par
`deleteRecordsFor`), duplication, état d'URL (§ 15.S : écriture, restauration, retour navigateur),
fiches ouvertes par les widgets de relation (§ 31.E). La conversion du schéma en champs de fiche et en
colonnes de liste est faite par des fonctions pures, testées seules (`composables/screenFields.ts` :
`buildFormFields`, `buildColumnsConfig`, champs techniques, `accessAwareListConfig` /
`accessAwareFormConfig`). Les fenêtres du contrôleur (fiche de repli, fiches des relations,
confirmation de suppression) sont montées à la racine par `components/ScreenDialogs.vue`.

`App.vue` (305 lignes) ne garde que la coquille : barre et menu (`NotebooksTree`), montages racine
(couches des modules, assistant lancé depuis le menu, boîtes de confirmation, notifications),
chargement du schéma, activation des modules et hôte qui leur est prêté (`AppHost`, dont la sélection
vient du contrôleur), évènements globaux (`write-token:stale`, `resource:mutated`, `popstate`). Aucun
comportement visible n'a changé.

**2. Un registre de panneaux unique** (`modules/registry.ts::registerPanels`, `getPanel`). Le socle et
les modules y enregistrent leurs panneaux de la même façon : le socle par
`components/panels/index.ts::registerCorePanels` (appelé par `App.vue` avant l'activation des
modules), un module par les `panels` de sa définition. Chaque panneau est chargé à son premier
affichage. Un nom déjà pris est refusé avec un avertissement en console : le premier enregistré gagne
(le socle). `components/ScreenView.vue` (ex-`ModulePanel.vue`) rend le composant nommé par
`component` dans `ui.json`, pour les panneaux d'un écran comme pour ceux d'un onglet de fiche
(`GenericForm`). Panneaux du socle (`components/panels/`) :

| `component` (ui.json) | Composant | Rôle |
|---|---|---|
| `GenericList` | `ListPanel.vue` | liste maître, ou liste détail (`role: "detail"`) |
| `GenericForm` | `FormPanel.vue` | fiche à côté de la liste (ou fiche d'un singleton) |
| `SingleRecordForm` | `SingleRecordPanel.vue` | fiche d'un enregistrement unique (réglages) |
| `GenericPivot` | `PivotPanel.vue` | tableau croisé (§ 15.L) |
| `GenericDashboard` | `DashboardPanel.vue` | tableau de bord (§ 28.Q) |

Le calendrier des périodes (`PeriodTransitionManager`) n'est plus codé en dur : c'est un panneau du
module frontend `base_school` (`modules/base_school/`, `frontend_depends` de son manifeste), qui lit
la sélection de l'écran par l'hôte, charge lui-même les établissements et relit la liste voisine après
l'enregistrement. `App.vue` ne charge plus `schools` ni `period_types` ; l'hôte ne les prête plus
(`AppHost.schools` / `periodTypes` retirés) : le module `timetable_base` les charge pour sa grille et sa
saisie des vœux (`useTimetableLists.ts`).

**3. Structure du front.** Le socle (`src/` hors `src/modules/<module>/`) ne contient plus de métier :

| Socle | Module |
|---|---|
| `services/api.ts` : API générique seulement | `timetable_base/api.ts` : gestes de la grille (méthodes de `Course`) et emploi du temps d'un élève (méthode de lecture de `Student`, depuis le 2026-12-30 ; avant, seule route `/api/timetable/*`) |
| `types/index.ts` : panneau (`PanelConfig` + droits) ; `types/ui.ts` : écrans (§ 28.R) ; `types/api.ts` : API (§ 5.J) | `timetable_base/types.ts` : enseignants, salles, classes, créneaux, cours… (schémas de lecture générés) |
| — | `timetable_base/stores/data.ts`, `stores/grid.ts`, `composables/useTimeslotGrid.ts`, `components/BaseGrid.vue` |
| `utils/resourceDrag.ts` : glisser d'une étiquette de ressource | `timetable_base/resourceNames.ts` : noms des ressources de la grille (ex-`utils/resourceFormatters.ts`, qui lisait le magasin de données de la grille et était importé par des widgets génériques) |
| `composables/useDurationStep.ts` : pas du champ « durée », 30 minutes par défaut | branchement `durationStep` : le pas de la grille (`STANDARD_TIMESLOT_DURATION`, `timetable_base/durationStep.ts`, lu dans la même entrée de cache que `useTimeslotGrid`, par un observateur créé au premier besoin) |
| — | widget `timeslot_picker` (`timetable_base/components/TimeslotPickerField.vue`), déclaré dans les `widgets` du module |
| `menuTree.ts::autoOpenActionNodes` : action ouverte d'office tant qu'une ressource est vide (`action.autoOpenWhenEmpty` dans `ui.json`) | l'assistant « Grille horaire » le déclare (`autoOpenWhenEmpty: "timeslots"`, `timetable_base/ui.json`) ; `NotebooksTree.vue` ne nomme plus `wizard_grid_settings` |

Les données de la grille sont toujours chargées au démarrage (branchement `reloadData`, inchangé).

**4. La règle des imports, testée** (`src/architecture.test.ts`, pendant de
`backend/tests/test_architecture.py`, § 28.J) : le socle n'importe jamais `modules/<module>/` ; un
module n'importe que lui-même et les modules dont il dépend, directement ou non (`depends` des
manifestes du serveur, lus par le test) ; tout dossier de module du front a son module serveur.
`modules/registry.ts` appartient au socle. Sont analysés le code et les tests : `import`, `export …
from`, `import()` et `vi.mock()`. Les découvertes par motif (`import.meta.glob` des `index.ts` des
modules et de leurs catalogues) ne sont pas des imports : c'est ce qui rend un module optionnel. La
liste d'exceptions du socle (`CORE_EXCEPTIONS`) est **vide** ; le test vérifie aussi qu'aucune
exception inutile n'y reste.

Tests : `composables/useListFormScreen.test.ts` (classement de la feuille, liste maître et champs,
maître/détail, fiche relue puis création, suppression confirmée, brouillon retiré, suppression pour un
module, duplication, URL et retour navigateur), `composables/screenFields.test.ts`,
`modules/registry.test.ts` (panneau du socle par le même registre, nom déjà pris refusé),
`composables/useDurationStep.test.ts`, `components/menuTree.autoOpen.test.ts`, `src/architecture.test.ts`.


### AW. Registre de widgets étendu aux types simples, afficheur commun (audit GEN-3, 2026-12-30)

**Le constat.** Trois rendus parallèles des types simples : la fiche (`FormLayoutGrid`, alors écrit
en fonctions `h()` dans `GenericForm.vue`) et la cellule de liste (`GenericListRow.vue`) avaient chacune
leur cascade `if/else` par type (texte, nombre, date, booléen, liste, couleur, durée, JSON, fichier,
texte mis en forme) ; `Many2ManyOrderedList.vue` mettait ses valeurs en texte à sa façon. Seules les
relations et les widgets déclarés passaient par le registre (§ 31.E).

**1. Un éditeur par type, dans le registre** (`components/widgets/registry.ts`,
`components/widgets/fields/`). Le registre inscrit aussi les types simples, sous le nom du type ; un
champ sans widget déclaré prend celui de sa nature relationnelle, **sinon celui de son type**
(`TYPE_DEFAULTS`). La règle de § 31.E garde ses deux premières étapes ; la troisième (« rendu d'après
son type ») passe elle aussi par le registre. Plus aucun `if/else` par type dans la fiche
(`form/FormFieldCells.vue`) ni dans la ligne (`GenericListRow.vue`, qui rend `ctx.cellWidget(clé,
ligne)` pour toute colonne sauf `id`).

| Widget (= type) | Composant | Fiche | Cellule de liste (`inline`) |
|---|---|---|---|
| `text` | `TextField.vue` | champ, ou zone de plusieurs lignes (`multiline`) ; valeur remontée à chaque frappe | champ sans cadre au repos, ou `InlineTextArea` ; valeur remontée à la validation (`change`) |
| `number` | `NumberField.vue` | `unitFactor` (saisie, min, max convertis), unité `unitLabel` dans le cadre | calé à droite, même conversion |
| `date` | `DateField.vue` | sélecteur natif | idem, compact |
| `boolean`, `boolean_toggle` | `BooleanField.vue` (`toggle`) | case, ou interrupteur avec « Oui / Non » ; invite de l'édition groupée | case ou interrupteur seuls |
| `select` | `SelectField.vue` | liste native (« -- Choisir -- » si le champ est nullable) | `SearchableSelect` compact (`commit`) |
| `multiselect` | `MultiSelectField.vue` | étiquettes (`SearchableMultiSelect`), `itemModeOptions` | idem, compactes |
| `color` | `ColorField.vue` | `ColorSwatchPicker` | idem ; couleur par défaut si vide |
| `duration` | `DurationField.vue` | `DurationInput` (`durationIncludeZero`, `max`) | idem |
| `json` | `JsonField.vue` | résumé + détail (`JsonSummaryField`) | résumé court |
| `html` | `HtmlField.vue` | HTML du serveur (`v-html`, classes `sk-callout`, `form-callout`, `data-icon`) | — (affiché comme un texte) |
| `binary` | `BinaryFileField.vue` | Parcourir, Télécharger, Effacer | variante `BinaryBadge.vue` : badge de présence |
| `richtext` | `RichTextField.vue` (chargé à la demande) | éditeur à barre fixe, libellé en haut | variante `RichTextCell.vue` : texte brut, lecture seule |
| `image` (déclaré) | `ImageField.vue` | aperçu, webcam, recadrage | variante `ImageThumbnail.vue` : vignette ronde |

- **Une entrée, deux contextes.** Un éditeur simple reçoit `inline` en cellule : même composant, rendu
  compact. Quand la cellule n'affiche pas le même contrôle (fichier, texte mis en forme, photo),
  l'entrée déclare une **variante de cellule** (`cell`, comme les `list.<widget>` d'Odoo) ; un widget
  qui en a une vaut aussi en liste.
- **L'état de saisie** (`fieldState`, contrat de `widgets/fields/fieldWidget.ts`) : les éditeurs simples
  et les listes de choix des relations (`many2one`, `many2many_tags` et leurs variantes avatar)
  reçoivent, en plus du contrat commun, `inline`, `required`, `placeholder`, l'édition groupée
  (`divergent`, `modified`), la source filtrée (`dynamicSource`, § 15.R) et, pour une variante de
  cellule, la ressource de la liste et le nom de la ligne (`parentResource`, `recordLabel`). Les autres
  widgets reçoivent ce qu'ils recevaient. Les props d'accessibilité (§ 31.B) vont à tous.
- **Colonne sans type** : en cellule, `resolveWidget(nom, champ, 'list', valeur)` prend le type que la
  valeur indique (`listCellType` : un booléen, un nombre), dans l'ordre de l'ancienne cascade.
- Le champ qui désigne la ressource de sa propre fiche (ex. `Course.parent_id`) est exclu de ses choix
  par l'enveloppe many2one elle-même (`parentResource`), et non plus par la fiche.
- Classes partagées des champs natifs de la fiche : `.form-input`, `.form-select`, leur état en lecture
  seule et les états de l'édition groupée (`.form-input-divergent`, `.form-input-modified`…) sont dans
  `main.css` ; le style des cellules (`.inline-input`…) dans `widgets/fields/inlineField.css`, importé
  en style limité par chaque éditeur qui s'en sert.

**2. Un afficheur commun** (`components/widgets/fieldDisplay.ts::formatFieldValue(champ, valeur,
enregistrement)`) : la valeur d'un champ en texte, comme ses éditeurs la montrent — libellé d'une
option, Oui / Non, nom d'une relation lu dans l'enregistrement (`relation_names`), nombre dans son unité,
liste séparée par des virgules. Il sert au résumé d'un groupe replié de la fiche
(`form/formLayout.ts::foldSummary`) et aux cellules de **`Many2ManyOrderedList.vue`**, qui garde sa
table (c'est une liste en lecture, avec poignée et retrait : ni une fiche, ni une `GenericList`) mais
ne met plus ses valeurs en texte à sa façon. Module sans composant : le widget, que le registre importe,
l'importe sans cycle.

**3. L'aide en Markdown réduit** (`utils/markdown.ts::renderMarkdown`, audit GEN-6 point 4) : une seule
fonction pour la fiche et l'en-tête de liste (deux copies auparavant) — gras, italique, code, listes,
retours à la ligne ; le HTML de la source est échappé avant toute transformation
(`utils/markdown.test.ts`).

Tests : `widgets/registry.test.ts` (type par défaut, variante de cellule, colonne sans type,
interrupteur, libellé en haut), `widgets/fields/fieldWidgets.test.ts` (valeur remontée en fiche et en
cellule, conversions, accessibilité, afficheur), `utils/markdown.test.ts`.

### AX. Structure de la fiche générique (audit GEN-1, étape 4, 2026-12-30)

`GenericForm.vue` (3 250 lignes, dont un `FormLayoutGrid` d'environ 650 lignes écrit en fonctions
`h()` et une feuille de style sans portée) est découpé en un orchestrateur et des composants à style
limité (`scoped`), sans changement de comportement :

| Fichier | Rôle |
|---|---|
| `components/GenericForm.vue` (≈ 460 lignes hors style) | orchestrateur : props et évènements (inchangés), fenêtre ou panneau, bandeau de l'édition groupée, légende des champs requis, sommaire des rubriques (§ 28.I), pied de page de l'assistant, garde des modifications non enregistrées (§ 15.AI), Ctrl+S, enregistrement ; fournit le contexte de la fiche |
| `form/FormHeader.vue` | en-tête (§ 15.AH) : titre, menu « Actions », Annuler, Enregistrer, barre compacte (§ 15.AG), Fermer d'une fenêtre sans actions |
| `form/FormLayoutGrid.vue` | grille récursive : saut de ligne, séparateur, groupe titré ou repliable, panneau de module (§ 15.P), onglets |
| `form/FormNotebook.vue` | barre d'onglets (motif WAI-ARIA) et page active, rendue par la grille (emplacement `page`) ; compteur des réglages actifs |
| `form/FormFieldCells.vue` | un champ : cellule du libellé (aide, astérisque, badge « Modifié ») et widget du registre (§ 15.AW), contrat d'accessibilité (§ 31.B), erreur sous le champ, case en ligne (`labelInline`) |
| `form/useFormState.ts` | état de saisie : brouillon, valeurs communes de l'édition groupée, défauts d'un nouvel enregistrement, état enregistré et saisie non enregistrée, `onchange`, champs binaires lus à part (§ 15.AR), validation des champs requis, erreurs de validation du serveur (`showServerFieldErrors`), contenu envoyé |
| `form/useFormActions.ts` | actions du modèle, impression, duplication, suppression ; assistant ouvert ; ouverture d'office (`autoOpenActionId`) |
| `form/formLayout.ts` | analyse de la mise en page (`buildLayoutTree`) et fonctions pures sur l'arbre (chemin d'un champ — onglets et plis à ouvrir —, requis, champs affichés, réglages actifs, champs modifiés, résumé d'un pli) |
| `form/formContext.ts` | contexte de la fiche (`FORM_CONTEXT`) : identifiants du DOM, erreurs, plis ouverts, onglet actif de chaque notebook, écriture d'un champ, enregistrement(s) affiché(s) |
| `form/formTypes.ts` | `LayoutElement` (nœud de mise en page analysé) ; `FieldDef` et `FormConfig` viennent de `types/ui.ts` (GEN-4, § 28.R) |

- **Contexte plutôt que fermeture.** L'ancien `FormLayoutGrid` lisait l'état de la fiche par
  fermeture (il était défini dans son `<script setup>`). Les composants de la grille le lisent
  maintenant dans un contexte fourni (`provide(FORM_CONTEXT)`) : chaque fiche fournit le sien, une fiche
  ouverte dans une autre (fenêtre d'une relation possédée) aussi. Un widget écrit par
  `setFieldValue`, et non plus en modifiant la prop `localModel`.
- **Styles.** Plus aucune règle sans portée : le voile de la fiche en fenêtre a sa classe propre
  (`.generic-form-overlay`) — l'ancien `.modal-overlay` global de la fiche s'appliquait aussi au voile de
  `BaseModal` (seule sa propre règle, plus précise, l'emportait). Les règles qui servaient ailleurs ont
  rejoint leur propriétaire : état de lecture seule et d'édition groupée des champs, `.glass-morphism` →
  `main.css` ; anneau de l'interrupteur en édition groupée → `BaseToggle.vue`. Les règles qui traversent
  plusieurs composants (onglet occupé par un panneau de module : `.form-body:has(…)`) restent dans
  `GenericForm.vue`, en style limité (le compilateur place l'attribut avant `:has()`).
- **Deux règles mortes supprimées sans changer l'affichage** : `.form-body :deep(.duration-select …)`
  et `.form-html-content :deep(p)` étaient écrites dans la feuille sans portée, où `:deep()` reste tel
  quel et rend le sélecteur invalide — elles n'avaient jamais d'effet. Passées en style limité, elles en
  auraient eu un (durée et créneau bordés dans la fiche, marges des paragraphes du HTML d'un assistant) :
  c'est une décision d'apparence, laissée de côté.

Tests : les onze fichiers `GenericForm.*.test.ts` existants, inchangés, plus `GenericForm.modal.test.ts`
(voile propre de la fiche en fenêtre).

**Refus du serveur : erreurs champ par champ** (audit SEP-6 point 4, décision n° 14 du suivi,
2026-12-30). Le serveur refuse une saisie mal formée par un 422 `VALIDATION_ERROR` dont `details.fields`
cite chaque champ (`[{field, label, message}]`, une phrase par champ et le libellé de la fiche :
`core/error_handlers.py::_describe_validation_error`, § 18.J). La fiche s'en sert comme de sa propre
vérification des champs obligatoires, avec le même mécanisme et le même rendu :

- **Qui affiche le refus.** Le `saveHandler` d'un écran (fiche en panneau et fiche en fenêtre de
  `useListFormScreen.ts` — `onSubmitGeneric`, `saveRecordDialog` —, `SingleRecordForm.vue`) ne rattrape
  plus l'erreur : il la **lève**, et `GenericForm::submitForm` l'affiche. `true` reste « enregistré »,
  `false` « échec déjà signalé ». La garde des modifications non enregistrées (§ 15.AI) passe par
  `submitForm` : même affichage.
- **Champs affichés** (`useFormState.ts::showServerFieldErrors`). Chaque champ cité que la fiche affiche
  (`formLayout.ts::displayedFieldKeys` : présent dans la mise en page, onglets et plis compris, et non
  masqué par sa condition `invisibleExpr`) reçoit son message dans `fieldErrors` — le dictionnaire des
  erreurs des champs obligatoires : message sous le champ, bord rouge, `aria-invalid`,
  `aria-describedby` (`FormFieldCells.vue`, § 31.B). Le chemin du premier dans l'ordre de la fiche
  (`findLayoutFieldPath`, onglets et groupes repliables, celui de `findFirstInvalidRequiredField`) est
  ouvert et le champ reçoit le focus. Deux messages sur un même champ (lignes d'une liste intégrée) se
  suivent.
- **Effacement.** L'erreur d'un champ disparaît dès que sa valeur n'est plus celle que le serveur a
  refusée (comparaison normalisée de la saisie non enregistrée : un widget qui réécrit une valeur vide
  sous une autre forme à l'ouverture d'un onglet ne l'efface pas), sans toucher aux autres champs ; celle
  d'un champ obligatoire, toujours dès qu'il est renseigné ou qu'une saisie remonte (comportement
  d'origine). Un autre enregistrement chargé efface tout.
- **Notification.** Elle ne répète pas les messages déjà placés sous leurs champs : une phrase courte
  (« Enregistrement refusé : un champ est à corriger. », « … N champs sont à corriger. »), annoncée par
  les lecteurs d'écran, le message détaillé étant lu avec le champ qui reçoit le focus. Les champs cités
  que la fiche n'affiche pas (absents de la mise en page ou masqués) n'ont pas d'autre place : leurs
  messages suivent la phrase, un par ligne. Si aucun champ cité n'est affiché, la notification garde le
  message complet du serveur (`showError`), comme avant.
- **Hors champ.** Les refus métier sans `details.fields` — chevauchement (`PLACEMENT_CONFLICT`, fenêtre de
  conflit et rattrapage du § 15.AU), doublon (`UNIQUE_VIOLATION`), `@constrains` (`VALIDATION_ERROR` 400
  sans `fields`) — restent une notification par `showError`, sans changement.
- **Édition en ligne d'une ligne de liste** (entrée 41 du suivi, 2026-12-31) : l'erreur s'affiche dans
  la cellule (voir ci-dessous).
- Les étapes d'un assistant (`GenericWizard.vue`, évènement `submit`, sans `saveHandler`) ne sont pas
  concernées : l'assistant affiche ses erreurs lui-même.

Tests : `GenericForm.serverErrors.test.ts` (champ en erreur, rendu et accessibilité, onglet ouvert et
focus ; groupe repliable ouvert ; effacement du seul champ modifié ; champ absent dans la notification ;
champ masqué, message complet ; erreur sans champ inchangée ; nouvel enregistrement), et
`SingleRecordForm.test.ts` (refus levé par le `saveHandler` affiché sous le champ).

**Refus du serveur dans une liste éditable en ligne** (`list/useInlineEdit.ts`, entrée 41 du suivi,
2026-12-31). Une ligne modifiée en ligne part en un `update-item` (§ 15.AY) ; le parent qui l'enregistre
au serveur reçoit avec elle un `feedback` (`listTypes.ts::InlineSaveFeedback`) et, en cas d'échec,
appelle `feedback.rejected(erreur)` avant tout affichage :

- **Canal.** `rejected` rend vrai quand la liste a montré le refus elle-même ; le parent n'affiche alors
  rien (`useListFormScreen.ts::onUpdateGenericInline` pour la liste d'un écran, maître ou détail ;
  `GenericListModal.vue::onUpdateItem` pour une fenêtre de liste, dont celle d'une relation possédée
  ouverte depuis une cellule, `liveSync`). Faux : `showError`, comme avant. Le parent rétablit l'ancienne
  ligne dans ses données comme avant ; c'est le **brouillon** de la liste (`rowSource`) qui garde la
  saisie refusée à l'écran. Une nouvelle ligne refusée reste (la fenêtre de liste en mémoire ne la retire
  plus). Les listes intégrées à une fiche (`ListPreviewField`, `OwnedRelationField` en brouillon) ne
  passent pas par ce chemin : leurs lignes partent avec la fiche, dont le refus est placé par la fiche.
- **Quand la liste prend le refus.** Une `ApiError` `VALIDATION_ERROR` non `handled` qui porte
  `details.fields`, dont au moins un champ est une **colonne affichée et modifiable pour la ligne**
  (`GenericList.vue`, option `isCellEditable` : pas l'identifiant, pas une colonne masquée ni en lecture
  seule), et la liste toujours là, sur la même ressource. Sinon (chevauchement → fenêtre de conflit,
  `UNIQUE_VIOLATION`, `@constrains` sans `fields`, droits, aucun champ cité en colonne) : faux. Si
  l'utilisateur a déjà retouché ces champs pendant la requête, sa nouvelle saisie l'emporte : seuls les
  champs qui portent encore la valeur refusée passent en erreur (aucun : faux).
- **Cellule en erreur** (`GenericListRow.vue`). La cellule garde la valeur refusée, prend un bord rouge
  (`box-shadow` intérieur `--color-danger`, la couleur des champs en erreur de la fiche ; la cellule rogne
  ce qui dépasse) ; le widget reçoit `invalid` et `describedBy` (contrat de `fieldWidget.ts`, comme dans
  la fiche : `aria-invalid`, `aria-describedby`). Le message est dans une infobulle
  (`list/ListCellErrorTip.vue`, `role="tooltip"`, identifiant cité par `aria-describedby`) ouverte au
  survol de la cellule et quand le focus y est, fermée par Échap ; téléportée et placée par Floating UI
  (`useFloatingDropdown`), la cellule (`overflow: hidden`) la rognerait. L'aide « ? » (`BaseTooltip`) ne
  convenait pas : c'est un bouton d'aide, pas un message attaché à un champ. Le curseur revient dans le
  premier champ en erreur, sauf si l'utilisateur saisit déjà dans un champ hors de la liste (fiche
  voisine). Deux messages sur un même champ se suivent.
- **Notification.** La même que la fiche (`apiError.ts::fieldRefusalSummary`, partagée) : « Enregistrement
  refusé : un champ est à corriger. », suivie des messages des champs cités qui ne sont pas des colonnes
  modifiables affichées.
- **Correction.** L'erreur d'une cellule disparaît dès que sa valeur n'est plus celle refusée ; quand la
  dernière erreur de la ligne disparaît, la ligne est **renvoyée aussitôt** (validation du champ : Entrée,
  sortie du champ, choix dans une liste), sans attendre que le focus quitte la ligne. Un nouveau refus la
  remet en erreur. **Échap** dans une cellule en erreur rétablit la valeur d'avant la modification de la
  ligne (mémorisée à la première modification : la ligne elle-même peut porter la valeur refusée,
  affichage optimiste du parent), efface l'erreur et ne renvoie rien ; le brouillon disparaît s'il ne
  modifie plus rien, sinon il part à la sortie de la ligne, comme tout brouillon. Une liste déroulante
  ouverte consomme Échap la première (`preventDefault`) ; consommée par la cellule, la touche ne ferme pas
  la fenêtre qui contiendrait la liste.
- **Ligne non enregistrée.** Tant qu'une erreur reste, le brouillon de la ligne n'est envoyé par aucun
  filet de sécurité (sortie de la ligne, clic hors de la liste, dépli de l'arbre) : le serveur refuserait
  la même saisie, et chaque renvoi ramènerait le curseur. **Quand la liste disparaît** (démontage : autre
  écran, fenêtre fermée ; ou même instance passée à une autre ressource), une saisie refusée encore en
  erreur est **abandonnée**, jamais renvoyée telle quelle, et une notification le dit (« Modification
  abandonnée : le serveur l'avait refusée. », suivie des messages) ; les autres brouillons partent comme
  avant. C'est la règle des brouillons de liste (le démontage est le dernier moment où ils existent),
  sauf qu'un renvoi certain d'échouer n'apporterait qu'une seconde erreur. Un refus qui arrive après le
  démontage est affiché par le parent (`rejected` rend faux). Fermer ou recharger l'onglet du navigateur
  perd les brouillons, refusés ou non, comme avant (aucune garde de page pour la liste).

Tests : `GenericList.inlineServerErrors.test.ts` (cellule en erreur, valeur gardée, `aria-invalid`,
infobulle reliée et ouverte, focus, notification courte, ligne bloquée ; correction renvoyée aussitôt ;
Échap ; champ cité hors des colonnes ; erreur sans champ affiché et `UNIQUE_VIOLATION` laissées au parent ;
abandon au démontage et au changement de ressource), `GenericListModal.inlineErrors.test.ts` (fenêtre de
liste : pas de notification quand la liste a pris le refus, nouvelle ligne gardée ; sinon comme avant),
`useListFormScreen.test.ts` (le contrôleur passe le refus à la liste, sinon le notifie).

### AY. Structure de la liste générique, cache des actions des modèles (audit GEN-1, étape 3, et GEN-6 point 4, 2026-12-30)

`GenericList.vue` (3 830 lignes, une quinzaine de responsabilités) est découpé en un orchestrateur et
des composables, sans changement de comportement (props, évènements, DOM, classes et textes
inchangés ; les dix-sept fichiers `GenericList.*.test.ts` passent sans retouche) :

| Fichier | Rôle |
|---|---|
| `components/GenericList.vue` (≈ 430 lignes hors style) | orchestrateur : crée les composables dans l'ordre qui compte, table (colonnes, corps plat ou groupé, lignes virtuelles, ligne d'ajout, pied de total), annonces au parent (`needed-fields`, `rows-change`), panneaux empilés (§ 32), contexte des lignes (`genericListRowContext.ts`, `genericListGroupContext.ts`) |
| `list/ListToolbar.vue` | barre du haut (§ 22.D, § 15.AG) : badge et « Sélectionner les N lignes correspondantes », « Regrouper par », « Filtrer », bascule de la vue arbre, menu « Actions » ; affichage seul |
| `list/ListHeader.vue` | en-tête : sur-en-têtes (`columnGroups`), tri, entonnoir (§ 15.AO), poignée de largeur, glisser des colonnes, case « tout sélectionner » (état indéterminé), sélecteur de colonnes téléporté (§ 15.K) |
| `list/ListPagination.vue` | barre du bas : « N éléments sur T », taille de page (« Tout »), navigation |
| `list/useListQuery.ts` | tri, page, taille de page, **source de données** (§ 15.AT : serveur ou mémoire, `pickListData` — aucune seconde source), total, erreur de filtre, lignes de la page et brouillons, lignes chargées par identifiant, fenêtrage virtuel de « Tout » |
| `list/useListGrouping.ts`, `list/useListTree.ts` | niveaux de regroupement (copie de `listConfig.groupBy`, granularités), groupes dépliés (dépliage d'office et son garde-fou `autoExpandMaxGroups`), feuilles visibles ; vue arbre (activation, nœuds dépliés) |
| `list/useListSelection.ts`, `list/useListKeyboard.ts` | sélection (clic, Ctrl, Maj, case, page, domaine), sélection restaurée, confirmation avant changement (§ 15.AI), vérification après écriture ; tabindex itinérant, flèches, Entrée, Espace, Ctrl+A, Ctrl+C, liste active |
| `list/useListColumns.ts` | colonnes affichées et leur ordre, largeurs, glisser, colonnes figées, ce que permet chaque colonne (tri, filtre, saisie, requis) |
| `list/useInlineEdit.ts` | brouillon d'une ligne et envoi groupé au départ du focus (ou immédiat), filets de sécurité (clic hors de la liste, démontage, dépli de l'arbre) ; refus du serveur placé dans les cellules (`feedback` de `update-item`, § 15.AX) |
| `list/useListFilters.ts`, `list/useListUrlState.ts` | facettes, filtres enregistrés et filtre personnalisé, domaine actif ; état d'adresse restauré au changement de ressource, remise à la page 1, `list-state-change` |
| `list/useListTotals.ts` | colonnes à totaliser, agrégat (somme, moyenne), pied de total, sous-totaux affichés |
| `list/useListDataExchange.ts` | droits du compte, export (direct, colonnes choisies), assistant d'import, Ctrl+C vers un tableur, Ctrl+V vers l'import (§ 29) |
| `list/useListActions.ts` | menu « Actions » (actions groupées, rapports, import/export, Dupliquer, Supprimer) et actions par ligne |
| `list/useListFields.ts`, `list/listTypes.ts` | définition d'un champ, widget d'une cellule, valeur affichée ; types (props et évènements ; `FieldDef`, `ListConfig`, `ColumnConfig` viennent de `types/ui.ts`, § 28.R) |

- **Ordre de création.** Les watchers déclenchés par un même changement s'exécutent dans l'ordre où ils
  ont été créés : l'orchestrateur garde celui d'avant le découpage (colonnes, regroupement, champs lus
  annoncés, état d'adresse, lignes annoncées, sélection). La source de données est créée avant la
  restauration de l'état d'adresse ; elle reste inactive au serveur tant que les filtres enregistrés ne
  sont pas lus (`filtersReady`), donc aucune requête de plus.
- **Styles** : chaque règle a suivi son balisage (barre du haut, en-tête, pagination) ; le badge de
  compte, commun aux deux barres, est écrit dans chacune. Règles mortes retirées (aucun élément du
  gabarit ni racine d'un enfant direct ne les portait) : ancienne barre d'outils (`.list-toolbar`,
  `.toolbar-title`…), ligne de filtres par colonne (`.filter-*`), interrupteur, pastille et sélecteur de
  couleur en ligne, badges booléens — ils vivent dans `GenericListRow.vue` et les widgets.

**Cache des actions des modèles** (`services/genericActions.ts`). `GET /api/generic/{ressource}/actions`
passe par TanStack Query : clé `['genericActions', ressource]`, `staleTime` et `gcTime` infinis,
sans nouvel essai ; `useGenericActions(() => ressource)` rend une liste réactive (vide tant qu'elle
n'est pas lue, ou en cas d'erreur). Appelants : la liste (`GenericList.vue`), la fiche
(`form/useFormActions.ts`) et le tableau croisé (`GenericPivot.vue`) — ouvrir une liste puis une fiche
de la même ressource ne redemande plus les actions (vérifié dans l'onglet réseau : une requête pour la
liste et la fiche des cours, une pour celles des enseignants). Hors de l'application (composant monté
seul), un client propre (`composables/currentQueryClient.ts`, partagé avec la source serveur des
listes). `invalidateGenericActions(queryClient)` les fait relire : au changement de base
(`DatabaseSwitcher.vue`) et à l'activation ou la désactivation d'un module (console d'instance,
`AdminConsole.vue`). Les deux sont aujourd'hui suivis d'un rechargement de la page, qui vide de toute
façon les caches : l'invalidation garantit le résultat si ce rechargement disparaît.

Tests : `services/genericActions.test.ts` (une requête pour plusieurs consommateurs, ressource
changée, erreur, invalidation).

### AZ. Listes de choix à recherche : `useSearchableDropdown` (audit GEN-6 point 4, 2026-12-30)

`SearchableSelect.vue` (une valeur, many2one) et `SearchableMultiSelect.vue` (plusieurs valeurs,
many2many) avaient treize fonctions du même nom. Le comportement commun est dans
`composables/useSearchableDropdown.ts` : ouverture au focus, Échap, clic à l'extérieur (phase de
capture, liste téléportée comprise), flèches en boucle sur les options puis les entrées de pied avec
défilement, Entrée ; liste téléportée positionnée par Floating UI et défilement virtuel ; options
fournies, source filtrée par un champ frère (`dynamicSource`, après 300 ms de pause) ou choix cherchés
au serveur (`name_search`) ; filtre sans casse ni accents, 8 résultats pour une relation ;
« Rechercher plus… », « Créer « xxx » », « Créer et modifier… ». Les composants ne gardent que ce qui
les distingue — la valeur (une, ou plusieurs avec leur sous-mode), son affichage (libellé dans le champ,
ou étiquettes colorées, glissables) — et le disent au composable par des options :

| Option | Choix unique | Choix multiple |
|---|---|---|
| `query` (saisie « utile ») | saisie, vide tant que le champ montre la valeur choisie | la saisie |
| `filterOnlyWhenOpen` | oui | non |
| `excluded` (retirés des choix d'une relation) | — | valeurs choisies |
| `searchMoreOnQuery` (« Rechercher plus… » sur une saisie sans option) | oui | non |
| `selectTextOnFocus` | oui (la frappe remplace la valeur) | non |
| `onChoose` / `onCreated` / `afterCreate` | choisir et fermer / poser et enregistrer | ajouter ou retirer / ajouter et enregistrer / focus rendu au champ |

Les différences de comportement d'avant sont gardées telles quelles (les options ci-dessus). Deux
alignements sans effet visible : les flèches qui rouvrent une liste fermée remettent la surbrillance sur
la première option dans les deux composants (le choix unique y arrivait déjà par le changement de ses
options filtrées) ; le repli d'une source filtrée compare les identifiants comme des textes dans les
deux. Tests : `composables/useSearchableDropdown.test.ts`, plus ceux des deux composants, inchangés.
