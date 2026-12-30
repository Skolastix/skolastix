// Types de la liste générique (GenericList.vue et ses composables, architecture.md § 15.AY) :
// colonnes reçues de l'écran (ListColumn), champs (ListField), réglages du panneau (ListConfig,
// ListColumnConfig), propriétés et évènements du composant. Sortis de GenericList.vue (audit
// d'architecture GEN-1, étape 3) sans changement ; les types partagés avec la fiche (GEN-4) restent à
// unifier.
import type { DomainNode, ResolveResourceFields } from '../../utils/domain';
import type { UiCondition } from '../../utils/fieldExpressions';
import type { ServerListSource } from '../../composables/useServerListData';
import type { RowAction } from '../genericListRowContext';

export type { ResolveResourceFields };

// Ligne d'une liste : un enregistrement de l'API générique (ou une ligne en mémoire), aux champs connus
// à l'exécution — d'où des valeurs non typées.
export type ListItem = Record<string, any>;

export interface ListColumn {
  key: string;
  label: string;
  width?: number;
  visible?: boolean;
  help?: string;
}

export interface ListField {
  key: string;
  label: string;
  type: 'text' | 'number' | 'boolean' | 'date' | 'select' | 'color' | 'duration' | 'multiselect' | 'richtext' | 'json' | 'binary';
  required?: boolean;
  readOnly?: boolean;
  // Condition déclarative (booléen ou domaine sur la ligne, utils/fieldExpressions.ts).
  readOnlyExpr?: UiCondition;
  placeholder?: string;
  min?: number;
  max?: number;
  step?: string;
  options?: Array<{ value: unknown; label: string }>;
  help?: string;
  resource?: string;
  parentField?: string;
  widget?: string;
  widgetParams?: any;
  // false uniquement si déclaré explicitement côté backend (info={"sortable": False}) — triable
  // par défaut, comme aujourd'hui.
  sortable?: boolean;
  // Même principe que sortable ci-dessus, pour l'entonnoir de filtre de l'en-tête (voir
  // isColumnFilterable) — false uniquement si déclaré explicitement (info={"filterable": False}).
  filterable?: boolean;
  // Pour un champ type: "duration" dont 0 minute est une valeur valide ("modalité non utilisée") —
  // voir DurationInput.vue::getDurationOptions.
  durationIncludeZero?: boolean;
  // Texte long (colonne `Text`, generic.py) : cellule multiligne (InlineTextArea.vue).
  multiline?: boolean;
  // Date-heure affichée comme texte (champs techniques, composables/screenFields.ts::technicalFieldDef) :
  // regroupée par jour, semaine, mois… comme une date (isDateGroupField).
  dateTime?: boolean;
  // Capacité publiée par le modèle (generic.py::_publish_capabilities) ; sortable et filterable
  // sont plus haut.
  groupable?: boolean;
  // Agrégat publié par le modèle (`sum`, `avg`…) : le serveur sait calculer le sous-total d'un
  // groupe sur ce champ (`read_group`) ; une colonne qui n'en a pas n'a pas de sous-total dans une
  // liste servie par le serveur.
  aggregator?: string;
  hideTotal?: boolean;
  // Champ technique (audit) : champ du modèle comme un autre, absent seulement de la fiche générée
  // sans mise en page (GenericForm.vue).
  technical?: boolean;
}

export interface ListColumnConfig {
  visibleByDefault?: boolean;
  // Retire la colonne de ce panneau, sélecteur compris. Une entrée qui ne porte que `hidden` ne
  // fait pas de `listConfig.columns` une liste blanche : `{course_ids: {hidden: true}}` garde
  // toutes les autres colonnes (architecture.md § 15.J, « Colonnes retirées »).
  hidden?: boolean;
  overrideLabel?: string;
  // Booléen, ou condition déclarative (domaine sur la ligne, utils/fieldExpressions.ts).
  readOnly?: UiCondition;
  required?: boolean;
  help?: string;
  // Largeur (px) qui prime sur celle de la colonne d'origine (voir defaultColumnWidth) — même
  // convention que ListColumn.width, surchargeable par panneau via listConfig.columns.
  width?: number;
  // Exclut cette colonne de la ligne de total en pied de tableau (voir ListConfig.showColumnTotals)
  // même si elle est numérique — sans effet si showColumnTotals n'est pas activé.
  hideTotal?: boolean;
  // Agrégat du pied de tableau et des sous-totaux de groupe : `sum` (défaut) ou `avg`, la
  // moyenne des valeurs renseignées (attributs `sum` / `avg` d'une colonne d'Odoo). Se déclare
  // aussi sur la colonne d'un widget relationnel (`widgetParams.columns`).
  aggregator?: 'sum' | 'avg';
  // Surcharge, propre à ce panneau, du sortable déclaré côté backend (ListField.sortable) — un clic
  // sur l'en-tête ne déclenche alors pas de tri (voir isColumnSortable/toggleSort). Sans cette clé,
  // c'est le sortable du champ (par défaut true) qui s'applique.
  sortable?: boolean;
  // Même principe, pour l'entonnoir de filtre de l'en-tête (voir isColumnFilterable) — surcharge
  // propre à ce panneau du filterable déclaré côté backend (ListField.filterable).
  filterable?: boolean;
  // Pour une colonne _ids représentant une relation possédée (voir generic.py::parentField) :
  // listConfig complet de la popin CRUD ouverte sur la ressource enfant — même structure que le
  // listConfig d'un panneau GenericList classique (columns, editableInline, disableAdd, ...),
  // simplement imbriquée ici plutôt que déclarée à un nouvel endroit. Voir GenericListModal.vue.
  listConfig?: ListConfig;
}

export interface ListConfig {
  // Liste détail (ui.json, panneau `role: "detail"`) : champ du maître qui la filtre — lu par
  // le contrôleur d'écran pour charger les lignes, et ici pour se montrer quand les panneaux sont
  // empilés.
  filterFromMasterField?: string;
  rowActions?: RowAction[];
  editableInline?: boolean;
  allowMultiSelect?: boolean;
  disableAdd?: boolean;
  disableDelete?: boolean;
  // Texte du bouton d'ajout (« Ajouter un responsable »), à la place de « Ajouter une ligne… »
  // (`create_text` d'une liste intégrée, widgetParams.createText).
  addLabel?: string;
  // Ordre des lignes tant que l'utilisateur n'a pas trié par une colonne (`default_order` d'Odoo) :
  // `"begin_date desc, id"`, valeurs vides en dernier.
  defaultOrder?: string;
  // Décorations de ligne (`decoration-*` d'Odoo) : `{ muted: [["state", "=", "past"]] }` ; chaque
  // condition vraie (domaine sur la ligne, utils/fieldExpressions.ts) ajoute sa classe (muted,
  // danger, warning, success, info, bf, it). `parent.<champ>` y désigne un champ de
  // `decorationParent` (fiche d'une liste intégrée).
  decorations?: Record<string, UiCondition>;
  decorationParent?: ListItem;
  // Masque « Dupliquer » pour cet écran (architecture.md § 15.AM), même si le modèle est duplicable.
  disableDuplicate?: boolean;
  disableEditModal?: boolean;
  // Sélectionne toutes les lignes par défaut dès leur premier chargement (voir applyInitialSelection,
  // useListSelection.ts) — défaut false, sans effet si allowMultiSelect est false. Premier
  // consommateur : ListPreviewField.vue (widget "list_preview", étape de review du wizard
  // d'affectation des professeurs), où tout est proposé pré-coché et l'utilisateur décoche ce
  // qu'il veut exclure — mais c'est un paramètre générique de listConfig, réutilisable par
  // n'importe quel autre panneau/widget qui voudrait le même comportement.
  selectAllLine?: boolean;
  // Affiche une ligne de total en pied de tableau, sommant chaque colonne numérique affichée (voir
  // ListColumnConfig.hideTotal pour exclure une colonne précise) — somme sur les lignes actuellement
  // affichées (displayedItems), pas sur l'ensemble filtré.
  showColumnTotals?: boolean;
  // Sur-en-têtes de colonnes (regroupement thématique, imbriqué sur plusieurs niveaux) : une entrée
  // par colonne concernée, du libellé le plus englobant au plus précis. Incompatible avec le
  // réordonnancement des colonnes par glisser-déposer (désactivé automatiquement si non vide) — le
  // sélecteur d'affichage/masquage des colonnes reste, lui, toujours actif.
  columnGroups?: Record<string, string[]>;
  // Fige les N premières colonnes visibles à gauche (façon "volets figés" d'Excel) : au scroll
  // horizontal, elles restent affichées, les autres colonnes défilent "derrière" elles. Fige par
  // POSITION, pas par identité de champ — si l'utilisateur réordonne les colonnes par
  // glisser-déposer, ce sont les nouvelles N premières qui deviennent figées. 0/absent = aucune
  // colonne figée. Voir useListColumns.ts::frozenLeftStyle.
  frozenColumns?: number;
  // Regroupement de lignes façon Odoo (voir useListGrouping.ts) : liste ORDONNÉE de clés de champ
  // ("field" ou "field:granularité" pour un champ date, ex "created_at:month") — le premier niveau
  // de nesting est le premier élément. Un champ non regroupable (one2many "possédé", json, binary…)
  // est silencieusement ignoré s'il apparaît ici (voir isFieldGroupable) — ce n'est qu'une valeur
  // INITIALE, l'utilisateur peut la changer en direct via le widget (voir showGroupByWidget), sans
  // jamais muter cette prop (voir internalGroupBy).
  groupBy?: string[];
  // Profondeur de regroupement dépliée par défaut au chargement (0 = tout replié, défaut). Un
  // niveau déjà basculé manuellement par l'utilisateur (voir manuallyToggledPaths) prévaut ensuite
  // sur cette valeur par défaut, jusqu'au prochain changement de groupBy. Vaut aussi pour la vue arbre.
  autoExpandLevel?: number;
  // Affiche le widget de sélection des champs de regroupement (voir GenericListGroupByPicker.vue),
  // dans la barre du haut, à côté du widget "Filtrer" — true par défaut.
  showGroupByWidget?: boolean;
  // Affiche le widget "Filtrer" (voir GenericListFilterPicker.vue) — true par défaut ; false pour
  // une liste intégrée à une fiche (widget one2many, OwnedRelationField.vue).
  showFilterWidget?: boolean;
  // Filtres prédéfinis proposés dans le widget "Filtrer" (voir GenericListFilterPicker.vue), en plus
  // des filtres personnalisés persistés (CustomFilter, backend/app/core/models/custom_filter.py) — propre
  // au PANEL (pas seulement à la resource : deux panels peuvent partager un resourceKey avec des
  // predefinedFilters différents). Domaine au format arbre ET/OU (voir utils/domain.ts, même
  // notation Odoo que IrModelAccess.domain côté backend), limité aux champs directs de la ressource.
  predefinedFilters?: Array<{ name: string; domain: DomainNode }>;
  // true par défaut : pagination classique, avec sa barre dédiée en bas (nombre par page, "Page X
  // sur Y", navigation). `false` force la ressource entière sur une seule "page" — même mécanisme
  // que l'option "Tout" du sélecteur "Afficher N par page" (voir isVirtualMode : fenêtrage DOM
  // virtuel, pas un vrai rendu de milliers de lignes à la fois) — et masque toute la barre du bas,
  // devenue sans objet. Pensé pour un panneau qui n'a de toute façon jamais assez de lignes pour
  // justifier une pagination (ex: une liste de préférences bornée par nature).
  enableFrontEndPagination?: boolean;
  columns?: Record<string, ListColumnConfig>;
  // Émet `update-item` dès updateInline (chaque changement de cellule), au lieu d'attendre que le
  // focus quitte toute la ligne (voir useInlineEdit.ts::onRowFocusOut) — défaut false, comportement
  // de tout panneau CRUD classique inchangé (le blur-jusqu'à-la-ligne bat plusieurs éditions de
  // cellules en UN seul PATCH). N'a de sens que pour un panneau sans coût réseau par émission,
  // typiquement list_preview (ListPreviewField.vue, lignes transitoires en mémoire, jamais un vrai
  // PATCH) — sans lui, la correction croisée entre lignes (ListPreviewField.vue::applyCrossRowRules)
  // n'apparaît qu'au clic en dehors de la ligne éditée, pas au moment même du choix.
  immediateInlineUpdate?: boolean;
  // Vue arbre parent/enfant (voir useListTree.ts) : nom d'un champ many2one AUTO-RÉFÉRENT de la
  // ressource (ex: "parent_id" pour courses) — chaque ligne dont ce champ pointe vers une autre ligne
  // DU MÊME jeu filtré devient son enfant, dépliable/repliable. Incompatible avec groupBy (voir
  // isTreeMode) : groupBy prévaut si l'utilisateur en choisit un explicitement via le picker pendant
  // que treeBy est configuré. Réutilise GenericListRow.vue tel quel (une ligne = un vrai
  // enregistrement éditable) : seule la CONSTRUCTION de l'ordre d'affichage diffère.
  treeBy?: string;
}

/** État restaurable d'une liste (adresse de l'écran, services/urlState.ts::UrlListState). */
export interface InitialListState {
  domain?: DomainNode;
  groupBy?: string[];
  sort?: { key: string; desc: boolean } | null;
  perPage?: number | null;
  page?: number | null;
}

/** État annoncé au parent à chaque changement (`list-state-change`), reflété dans l'adresse. */
export interface ListStateSnapshot {
  domain: DomainNode;
  groupBy: string[];
  sort: { key: string; desc: boolean } | null;
  perPage: number;
  page: number;
}

/** Filtre personnalisé enregistré (`custom_filters`, backend/app/core/models/custom_filter.py). */
export interface CustomFilterRecord {
  id: number;
  name: string;
  domain: string | null;
  is_shared: boolean;
  is_auto_apply: boolean;
  user_id: number;
}

export interface GenericListProps {
  // Exécution d'une action de ligne par le parent (liste intégrée sans ressource propre, voir
  // RowAction) ; à défaut, appel de la méthode sur l'enregistrement de la ligne (ressource `title`).
  rowActionHandler?: (action: RowAction, item: ListItem) => Promise<void>;
  // Clé de la ressource (le contrôleur d'écran lui passe activeAdminModel).
  title: string;
  columns: ListColumn[];
  // Source « mémoire » (composables/listData.ts) : des lignes déjà dans le navigateur — liste
  // intégrée d'un formulaire en cours de saisie, lignes d'un assistant, ressource virtuelle.
  items?: ListItem[];
  // Source « serveur » : la liste d'une ressource (toutes, petites tables comprises — audit SEP-5
  // temps 2) ; le serveur filtre, trie, pagine et regroupe. Prioritaire sur `items`.
  source?: ServerListSource | null;
  // Lignes ajoutées mais pas encore enregistrées (id « new_… », saisie directe) d'une liste servie
  // par le serveur : affichées en tête de la page, hors du domaine et de l'ordre.
  draftRows?: ListItem[];
  fields?: ListField[];
  listConfig?: ListConfig;
  // Restauration de sélection depuis l'URL (voir architecture.md, "URLs profondes") — appliquée
  // une seule fois dès que les lignes se peuplent pour cette ressource (useListSelection.ts), puis la
  // sélection redevient un état purement interactif classique.
  initialSelectedIds?: Array<string | number>;
  // Restauration du reste de l'état d'URL (domaine de filtre, regroupement, tri, pagination) — voir
  // urlState.ts::UrlListState. Contrairement à initialSelectedIds, ne dépend d'aucune donnée déjà
  // chargée : appliqué de façon synchrone dès le changement de ressource (useListUrlState.ts).
  initialListState?: InitialListState;
  // Demandé avant d'appliquer un changement de sélection (voir architecture.md § 15.AI) : la
  // liste principale d'une feuille « liste + formulaire » le reçoit du contrôleur d'écran
  // (confirmLeave), pour qu'un clic sur une autre ligne ne fasse pas perdre la saisie en cours du
  // formulaire. `false` : la sélection revient à ce qu'elle était.
  beforeSelectionChange?: () => Promise<boolean>;
  // Le parent sait supprimer une sélection (écoute `delete-many`) : le menu « Actions » propose
  // alors « Supprimer » dès qu'une ligne est sélectionnée (voir architecture.md § 15.AJ).
  bulkDelete?: boolean;
  // Le parent sait dupliquer une sélection (écoute `duplicate`) et le modèle le permet (schéma,
  // droit de création) : le menu « Actions » propose « Dupliquer » (voir architecture.md § 15.AM).
  duplicable?: boolean;
}

export interface GenericListEmits {
  (e: 'add'): void;
  (e: 'edit', item: ListItem): void;
  (e: 'delete', item: ListItem): void;
  // Suppression des lignes sélectionnées (voir architecture.md § 15.AJ) — entrée « Supprimer » du
  // menu « Actions », présente seulement si le parent la gère (prop bulkDelete).
  (e: 'delete-many', items: ListItem[]): void;
  // Duplication des lignes sélectionnées (voir architecture.md § 15.AM) — prop `duplicable`.
  (e: 'duplicate', items: ListItem[]): void;
  (e: 'update-item', item: ListItem): void;
  (e: 'row-click', item: ListItem): void;
  (e: 'selection-change', ids: Array<number | string>): void;
  // Accusé de réception de initialSelectedIds — voir architecture.md, "URLs profondes". Sans ça,
  // le parent n'a aucun moyen de savoir quand une sélection restaurée depuis l'URL a été consommée :
  // la même instance de GenericList (réutilisée pour toute ressource affichée dans ce panneau)
  // recevrait sinon indéfiniment le même initialSelectedIds périmé à chaque changement de
  // ressource suivant, et l'appliquerait à nouveau à tort (bug réel observé : une sélection
  // restaurée sur les Classes se retrouvait réappliquée en changeant d'onglet vers les Enseignants).
  (e: 'initial-selection-applied'): void;
  // Accusé de réception de initialListState — même raison d'être que initial-selection-applied
  // ci-dessus, pour le domaine/regroupement/tri/pagination restaurés depuis l'URL.
  (e: 'initial-list-state-applied'): void;
  // Émis à chaque changement de domaine/regroupement/tri/pagination — le parent les reflète dans
  // l'URL (voir services/urlState.ts), même principe que selection-change pour les ids.
  (e: 'list-state-change', state: ListStateSnapshot): void;
  // Champs lus sur une ligne (colonnes visibles, filtre, regroupement, tri, conditions) : le parent
  // qui charge des lignes projetées (`?fields=`) les redemande avec ceux qui manquent
  // (utils/listFields.ts, audit FRONT-1).
  (e: 'needed-fields', names: string[]): void;
  // Lignes de la page affichée (liste servie par le serveur) : le parent qui en a besoin (largeur des
  // colonnes, enregistrement du maître d'une liste détail) les lit ici, sans requête.
  (e: 'rows-change', rows: ListItem[]): void;
}
