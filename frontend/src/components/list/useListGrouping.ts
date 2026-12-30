// Regroupement des lignes de la liste générique, façon Odoo (architecture.md § 15.AY, § 15.R) :
// niveaux choisis (copie locale de listConfig.groupBy), granularité d'un champ date, groupes
// dépliés. Les groupes eux-mêmes viennent de la source de données (composables/listData.ts). Sorti
// de GenericList.vue (audit d'architecture GEN-1, étape 3) sans changement de comportement.
import { computed, ref, watch, type ComputedRef } from 'vue';
import type { DateGroupGranularity, GroupByLevel, ListGroupNode } from '../../composables/listData';
import type { ListConfig, FieldDef, ListItem } from './listTypes';

/** Garde-fou du dépliage d'office, à défaut de `listConfig.autoExpandMaxGroups`. */
export const DEFAULT_AUTO_EXPAND_MAX_GROUPS = 50;

export interface ListGroupingSource {
  fields?: FieldDef[];
  listConfig?: ListConfig;
}

export interface ListGroupingOptions {
  getFieldDef: (key: string) => FieldDef | undefined;
  isDateGroupField: (field: FieldDef | undefined) => boolean;
  isServerList: ComputedRef<boolean>;
}

// Un champ est regroupable (listConfig.groupBy / GenericListGroupByPicker.vue) si le modèle le dit :
// capacité publiée pour chaque champ (generic.py::_publish_capabilities, comme `groupable` chez
// Odoo) — ni un one2many, ni un JSON, ni un fichier, ni un texte long. Un many2many l'est : il met
// la ligne dans chacun de ses groupes.
function isFieldGroupable(field: FieldDef): boolean {
  return field.groupable !== false;
}

export function useListGrouping(props: ListGroupingSource, options: ListGroupingOptions) {
  const { getFieldDef, isDateGroupField, isServerList } = options;

  // Le trimestre n'existe que pour une liste en mémoire : `read_group` regroupe par jour, semaine, mois
  // ou année.
  const granularities = computed<DateGroupGranularity[]>(() => (
    isServerList.value ? ['day', 'week', 'month', 'year'] : ['day', 'week', 'month', 'quarter', 'year']
  ));

  // Parse une entrée ListConfig.groupBy ("field" ou "field:granularité") en GroupByLevel, en
  // ignorant silencieusement une clé de champ inconnue ou non regroupable (voir isFieldGroupable) —
  // listConfig.groupBy n'est qu'une valeur initiale, jamais revalidée à la main par l'appelant.
  function parseGroupByEntry(entry: string): GroupByLevel | null {
    const [key, granRaw] = entry.split(':');
    const field = getFieldDef(key);
    if (!field || !isFieldGroupable(field)) return null;
    if (!isDateGroupField(field)) return { key };
    const granularity = granularities.value.includes(granRaw as DateGroupGranularity)
      ? (granRaw as DateGroupGranularity)
      : 'month';
    return { key, granularity };
  }

  function parseGroupBy(entries: string[]): GroupByLevel[] {
    return entries.map(parseGroupByEntry).filter((level): level is GroupByLevel => level !== null);
  }

  // Candidats du sélecteur de regroupement (GenericListGroupByPicker.vue) : TOUS les champs
  // regroupables, y compris ceux dont la colonne n'est pas affichée (candidats = props.fields en
  // entier, jamais les colonnes visibles — demandé explicitement).
  const groupableFields = computed(() => (props.fields || []).filter(isFieldGroupable));

  // Copie locale mutable de listConfig.groupBy (même patron que les colonnes internes) : la prop
  // n'est qu'une valeur INITIALE, l'utilisateur la change en direct via GenericListGroupByPicker.vue
  // sans jamais la muter. Une entrée invalide/non regroupable est silencieusement filtrée (voir
  // parseGroupByEntry).
  const internalGroupBy = ref<GroupByLevel[]>([]);

  function applyConfiguredGroupBy() {
    internalGroupBy.value = parseGroupBy(props.listConfig?.groupBy || []);
  }
  watch(() => props.listConfig?.groupBy, applyConfiguredGroupBy, { immediate: true, deep: true });
  // Les champs arrivés après coup (schéma chargé) : le regroupement par défaut, écarté faute de champ
  // connu, est réappliqué — mais seulement si aucun regroupement n'est actif, et seulement quand
  // l'ENSEMBLE des champs change, jamais leurs options : les libellés d'une relation chargés après la
  // restauration depuis l'URL (`?groupBy=teacher_ids`), ou rechargés après une modification,
  // effaçaient sinon le regroupement en cours.
  watch(() => (props.fields || []).map(f => f.key).join(','), () => {
    if (internalGroupBy.value.length === 0) applyConfiguredGroupBy();
  });

  const isGrouped = computed(() => internalGroupBy.value.length > 0);

  // État de dépli/repli — volontairement PAS une propriété sur les nœuds de groupe : ils sont
  // reconstruits (nouvelles instances d'objets) à chaque rechargement, y compris après une simple
  // édition en ligne sans rapport avec le regroupement. Si l'état déplié vivait sur les nœuds, toute
  // édition en ligne replierait tous les groupes. À la place, un Set des chemins (node.path)
  // manuellement basculés par l'utilisateur — toujours réassigné (jamais muté en place), même patron
  // que selectedCells dans GenericPivot.vue.
  const manuallyToggledPaths = ref<Set<string>>(new Set());

  // listConfig.autoExpandLevel : profondeur dépliée par défaut (0 = tout replié). Un clic utilisateur
  // inverse cet état par défaut pour le chemin concerné — la clé stable (path, basée sur les valeurs
  // BRUTES des ancêtres) fait survivre ce choix aux reconstructions tant que les mêmes groupes
  // existent toujours après une édition. Même seuil pour la vue arbre (useListTree.ts).
  const autoExpandLevel = computed(() => props.listConfig?.autoExpandLevel ?? 0);
  // Garde-fou (listConfig.autoExpandMaxGroups) : au-delà de ce nombre de groupes affichés ensemble
  // (page de groupes, ou sous-groupes d'un même groupe), aucun n'est déplié d'office — chacun
  // ouvert coûterait ses lignes. Même borne envoyée au serveur (`read_group`, `expand_max_groups`).
  const autoExpandMaxGroups = computed(() => props.listConfig?.autoExpandMaxGroups ?? DEFAULT_AUTO_EXPAND_MAX_GROUPS);

  function isPathExpanded(path: string, level: number, siblings = 0): boolean {
    const manuallyToggled = manuallyToggledPaths.value.has(path);
    const defaultExpanded = level < autoExpandLevel.value && siblings <= autoExpandMaxGroups.value;
    return manuallyToggled ? !defaultExpanded : defaultExpanded;
  }

  function isNodeExpanded(node: ListGroupNode): boolean {
    return isPathExpanded(node.path, node.level, node.siblings ?? 0);
  }

  function toggleNodeExpanded(node: ListGroupNode) {
    const next = new Set(manuallyToggledPaths.value);
    if (next.has(node.path)) next.delete(node.path); else next.add(node.path);
    manuallyToggledPaths.value = next;
  }

  // Changer les champs de regroupement (réordonner, ajouter, retirer un niveau) change ce qu'un path
  // représente conceptuellement — les anciennes entrées n'ont plus de sens et doivent être purgées,
  // sans quoi elles s'accumulent indéfiniment sur une session longue.
  watch(internalGroupBy, () => {
    manuallyToggledPaths.value = new Set();
  });

  // Lignes feuilles des groupes dépliés, dans l'ordre RÉEL d'affichage (page de groupes courante) —
  // nécessaire pour le Maj+clic et la case « tout sélectionner » : en mode groupé, deux lignes
  // visuellement adjacentes ne le sont pas dans l'ordre de la source.
  function visibleLeafRows(nodes: ListGroupNode[]): ListItem[] {
    const result: ListItem[] = [];
    for (const node of nodes) {
      if (!isNodeExpanded(node)) continue;
      if (node.children) {
        result.push(...visibleLeafRows(node.children));
      } else if (node.rows) {
        result.push(...node.rows);
      }
    }
    return result;
  }

  return {
    granularities, parseGroupBy, applyConfiguredGroupBy, groupableFields, internalGroupBy, isGrouped,
    autoExpandLevel, autoExpandMaxGroups, isPathExpanded, isNodeExpanded, toggleNodeExpanded, visibleLeafRows,
  };
}

export type ListGrouping = ReturnType<typeof useListGrouping>;
