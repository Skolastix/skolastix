// Types de la liste générique (GenericList.vue et ses composables, architecture.md § 15.AY) :
// colonnes reçues de l'écran (ListColumn), propriétés et évènements du composant. Les champs
// (`FieldDef`) et les réglages du panneau (`ListConfig`, `ColumnConfig`) ont une seule définition,
// partagée avec la fiche : types/ui.ts (audit d'architecture GEN-4).
import type { DomainNode, ResolveResourceFields } from '../../utils/domain';
import type { ServerListSource } from '../../composables/useServerListData';
import type { RowAction } from '../genericListRowContext';

export type { ResolveResourceFields };
export type { FieldDef, ListConfig, ColumnConfig } from '../../types/ui';
import type { FieldDef, ListConfig } from '../../types/ui';

// Ligne d'une liste : un enregistrement de l'API générique (ou une ligne en mémoire), aux champs connus
// à l'exécution — d'où des valeurs non typées.
export type ListItem = Record<string, any>;

/** Suite donnée par la liste au refus d'un enregistrement en ligne (évènement `update-item`,
 *  list/useInlineEdit.ts, architecture.md § 15.AY). */
export interface InlineSaveFeedback {
  /** Le serveur a refusé l'enregistrement. Vrai : la liste a montré le refus elle-même — erreurs de
   *  validation (`VALIDATION_ERROR`, `details.fields`) dans les cellules des colonnes éditables
   *  affichées, saisie gardée, notification courte. Faux (toute autre erreur, aucun champ cité
   *  affiché, liste démontée) : à l'appelant de l'afficher, comme avant. */
  rejected(error: unknown): boolean;
}

export interface ListColumn {
  key: string;
  label: string;
  width?: number;
  visible?: boolean;
  help?: string;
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
  fields?: FieldDef[];
  listConfig?: ListConfig;
  // Restauration de sélection depuis l'URL (voir architecture.md, "URLs profondes") — appliquée
  // une seule fois dès que les lignes se peuplent pour cette ressource (useListSelection.ts), puis la
  // sélection redevient un état purement interactif classique.
  initialSelectedIds?: Array<string | number>;
  // Sélection d'office de l'unique ligne (architecture.md § 15.E, décision 12 de
  // proposition_pre_rentree.md) : vrai pour une liste principale qui pilote un détail ou une fiche
  // — le contrôleur d'écran en décide (useListFormScreen.ts::masterAutoSelectSingle).
  autoSelectSingle?: boolean;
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
  // Brouillon d'une ligne éditée en ligne, à enregistrer. `feedback` : à appeler si le serveur
  // refuse l'enregistrement (InlineSaveFeedback) ; un parent qui n'enregistre pas au serveur
  // (liste intégrée en mémoire) l'ignore.
  (e: 'update-item', item: ListItem, feedback: InlineSaveFeedback): void;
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
