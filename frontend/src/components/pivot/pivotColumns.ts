// Colonnes explosées d'un tableau croisé (GenericPivot.vue, architecture.md § 15.L) : leur ordre,
// leur regroupement sous un en-tête commun (`matrix.groupBy`), le pliage d'un groupe, les colonnes
// masquées par l'utilisateur et les colonnes vides. Fonctions pures, sans Vue : le composant leur
// passe l'état et reçoit les colonnes à dessiner.
//
// Masquer n'est pas filtrer : une colonne masquée disparaît de l'écran, mais compte encore dans le
// sous-total de son groupe, dans la colonne fixe et dans la ligne de total — seuls les filtres
// (domaine fixe, bouton « Filtrer ») changent les nombres.

/** Ordre et groupe de chaque valeur de colonne, tels que le serveur les rend (voir loadColumnMeta). */
export interface PivotColumnMeta {
  /** Valeurs de colonne dans l'ordre voulu (`matrix.orderBy`, puis libellé) ; vide : ordre alphabétique. */
  order: string[];
  /** Groupe de chaque valeur (`matrix.groupBy`), par clé de groupe. */
  groupOf: Map<string, string>;
  /** Libellé de chaque groupe. */
  groupLabels: Map<string, string>;
}

/** Colonne dessinée : une valeur, le sous-total d'un groupe déplié, ou un groupe plié. */
export interface DisplayColumn {
  kind: 'value' | 'subtotal' | 'folded';
  /** Clé unique dans l'en-tête. */
  key: string;
  label: string;
  /** Valeurs de colonne additionnées dans cette colonne (une seule pour `value`). */
  values: string[];
  /** Groupe de la colonne (sous-total et groupe plié ; une valeur d'un tableau regroupé). */
  group?: string;
}

/** Cellule de la ligne de sur-en-tête : un groupe, plié (une colonne) ou déplié (ses valeurs + Σ). */
export interface HeaderGroup {
  key: string;
  label: string;
  span: number;
  folded: boolean;
}

export interface BuildColumnsInput {
  /** Valeurs de colonne présentes dans les données. */
  values: string[];
  meta: PivotColumnMeta | null;
  grouped: boolean;
  labelOf: (value: string) => string;
  hidden: ReadonlySet<string>;
  folded: ReadonlySet<string>;
  /** Vrai si la colonne n'a rien dans aucune ligne affichée (`hideEmptyColumns`). */
  isEmpty: (value: string) => boolean;
  hideEmpty: boolean;
  /** Faux pour des cases qui ne s'additionnent pas (case « liste ») : pas de colonne « Σ » dans un
   *  groupe déplié. Plié, le groupe garde sa colonne : elle réunit les valeurs de ses colonnes. Vrai
   *  par défaut. */
  subtotals?: boolean;
}

/** Clé du groupe des valeurs sans groupe (champ de regroupement vide). */
export const NO_GROUP = '';

/** Les valeurs de colonne dans l'ordre : celui du serveur, puis par libellé celles qu'il ne range pas. */
export function orderedValues(values: string[], meta: PivotColumnMeta | null, labelOf: (value: string) => string): string[] {
  const rank = new Map((meta?.order ?? []).map((value, index) => [value, index]));
  return [...values].sort((a, b) => {
    const ra = rank.get(a) ?? Number.MAX_SAFE_INTEGER;
    const rb = rank.get(b) ?? Number.MAX_SAFE_INTEGER;
    return ra !== rb ? ra - rb : labelOf(a).localeCompare(labelOf(b));
  });
}

/** Groupes dans l'ordre de leur première valeur, avec leurs valeurs (ordonnées). */
export function groupsOf(ordered: string[], meta: PivotColumnMeta | null): Array<{ key: string; label: string; values: string[] }> {
  const groups = new Map<string, string[]>();
  for (const value of ordered) {
    const key = meta?.groupOf.get(value) ?? NO_GROUP;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(value);
  }
  return [...groups].map(([key, values]) => ({ key, label: meta?.groupLabels.get(key) ?? key, values }));
}

/** Les colonnes à dessiner et, pour un tableau regroupé, la ligne de sur-en-tête. */
export function buildColumns(input: BuildColumnsInput): { columns: DisplayColumn[]; headerGroups: HeaderGroup[] | null } {
  const ordered = orderedValues(input.values, input.meta, input.labelOf);
  const shown = (value: string) => !input.hidden.has(value) && !(input.hideEmpty && input.isEmpty(value));
  const valueColumn = (value: string, group?: string): DisplayColumn => ({ kind: 'value', key: `v:${value}`, label: input.labelOf(value), values: [value], group });
  if (!input.grouped) return { columns: ordered.filter(shown).map((value) => valueColumn(value)), headerGroups: null };

  const columns: DisplayColumn[] = [];
  const headerGroups: HeaderGroup[] = [];
  for (const group of groupsOf(ordered, input.meta)) {
    const visible = group.values.filter(shown);
    // Toutes ses colonnes masquées (ou vides) : le groupe disparaît, plié ou non.
    if (visible.length === 0) continue;
    if (input.folded.has(group.key)) {
      columns.push({ kind: 'folded', key: `g:${group.key}`, label: group.label, values: group.values, group: group.key });
      headerGroups.push({ key: group.key, label: group.label, span: 1, folded: true });
      continue;
    }
    columns.push(...visible.map((value) => valueColumn(value, group.key)));
    // Le sous-total compte toutes les valeurs du groupe, masquées comprises (masquer n'est pas filtrer) ;
    // un groupe d'une seule valeur n'en a pas : il répéterait sa colonne.
    const withSubtotal = input.subtotals !== false && group.values.length > 1;
    if (withSubtotal) columns.push({ kind: 'subtotal', key: `s:${group.key}`, label: `Σ ${group.label}`, values: group.values, group: group.key });
    headerGroups.push({ key: group.key, label: group.label, span: visible.length + (withSubtotal ? 1 : 0), folded: false });
  }
  return { columns, headerGroups };
}
