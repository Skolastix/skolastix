// Sélection de la liste générique (multisélection et raccourcis d'EDT p. 41, architecture.md § 15.AY) :
// clic, Ctrl+clic, Maj+clic, case de chaque ligne et case « tout sélectionner » de la page,
// « Sélectionner les N lignes correspondantes » (sélection sur le domaine, comme Odoo), sélection
// restaurée (adresse, copies d'une duplication), confirmation avant de changer de ligne, sélection
// vérifiée après une écriture. Sorti de GenericList.vue (audit d'architecture GEN-1, étape 3) sans
// changement de comportement.
import { computed, onMounted, onUnmounted, ref, watch, type ComputedRef } from 'vue';
import * as api from '../../services/api';
import { $gettext } from '../../i18n';
import { useNotificationStore } from '../../stores/notifications';
import { errorMessage } from '../../services/apiError';
import type { ListData } from '../../composables/listData';
import type { ServerListSource } from '../../composables/useServerListData';
import type { GenericListEmits, ListConfig, ListItem } from './listTypes';
import { isDraftRecord } from '../../utils/draftRecords';

type RowId = number | string;

export interface ListSelectionSource {
  title: string;
  items?: ListItem[];
  source?: ServerListSource | null;
  listConfig?: ListConfig;
  initialSelectedIds?: Array<string | number>;
  autoSelectSingle?: boolean;
  beforeSelectionChange?: () => Promise<boolean>;
}

export interface ListSelectionOptions {
  isServerList: ComputedRef<boolean>;
  isMultiSelectAllowed: ComputedRef<boolean>;
  listData: ListData;
  listTotal: ComputedRef<number>;
  loadedRowsById: ComputedRef<Map<unknown, ListItem>>;
  // Lignes affichées, dans l'ordre : feuilles des groupes dépliés, ordre de l'arbre, lignes de la page.
  isGrouped: ComputedRef<boolean>;
  isTreeMode: ComputedRef<boolean>;
  visibleLeafRows: ComputedRef<ListItem[]>;
  pageRows: ComputedRef<ListItem[]>;
  paginatedItems: ComputedRef<ListItem[]>;
}

export function useListSelection(props: ListSelectionSource, emit: GenericListEmits, options: ListSelectionOptions) {
  const { isServerList, isMultiSelectAllowed, listData, isGrouped, isTreeMode } = options;
  const notificationStore = useNotificationStore();

  const selectedIds = ref<Set<RowId>>(new Set());
  const lastClickedItem = ref<ListItem | null>(null);

  // Dernière sélection annoncée au parent — pour la rétablir si beforeSelectionChange refuse.
  let lastEmittedSelection: RowId[] = [];
  let revertingSelection = false;

  function sameSelection(a: RowId[], b: RowId[]): boolean {
    if (a.length !== b.length) return false;
    const set = new Set(a);
    return b.every(id => set.has(id));
  }

  watch(selectedIds, async (newVal) => {
    if (revertingSelection) {
      revertingSelection = false;
      return;
    }
    let ids = Array.from(newVal);
    if (props.beforeSelectionChange) {
      // Même sélection (ex. : re-clic sur la ligne déjà ouverte) : rien à annoncer — le parent
      // rechargerait la fiche par-dessus la saisie en cours.
      if (sameSelection(ids, lastEmittedSelection)) return;
      if (!(await props.beforeSelectionChange())) {
        revertingSelection = true;
        selectedIds.value = new Set(lastEmittedSelection);
        return;
      }
      ids = Array.from(selectedIds.value);
    }
    lastEmittedSelection = ids;
    emit('selection-change', ids);
  }, { deep: true });

  function isRowSelected(id: RowId): boolean {
    return selectedIds.value.has(id);
  }

  // Ensemble sur lequel calculer une plage de Maj+clic : les lignes affichées — feuilles dépliées en
  // mode groupé, ordre de l'arbre, lignes de la page sinon.
  function rangeSelectableItems(): ListItem[] {
    if (isGrouped.value) return options.visibleLeafRows.value;
    if (isTreeMode.value) return listData.treeRows.value;
    return options.pageRows.value;
  }

  // Ajoute à la sélection la plage qui va de la dernière ligne cliquée à `item` (jamais rien de
  // désélectionné) ; la ligne seule si l'une des deux n'est plus affichée.
  function selectRangeTo(item: ListItem) {
    if (lastClickedItem.value) {
      const rangeItems = rangeSelectableItems();
      const idx1 = rangeItems.findIndex(x => x.id === lastClickedItem.value!.id);
      const idx2 = rangeItems.findIndex(x => x.id === item.id);
      if (idx1 !== -1 && idx2 !== -1) {
        const start = Math.min(idx1, idx2);
        const end = Math.max(idx1, idx2);
        for (let i = start; i <= end; i++) selectedIds.value.add(rangeItems[i].id);
        return;
      }
    }
    selectedIds.value.add(item.id);
  }

  // Clic sur une ligne — ou touche Entrée sur la ligne focalisée (useListKeyboard.ts) : un
  // KeyboardEvent porte les mêmes target/ctrlKey/metaKey/shiftKey, donc le même comportement.
  function onRowClick(item: ListItem, event: MouseEvent | KeyboardEvent) {
    const target = event.target as HTMLElement;
    // Clic d'action (boutons, pastilles de couleur) : rien ici, le bouton fait son action.
    if (target.closest('button') || target.closest('.inline-color-swatch-wrapper') || target.closest('.btn-action')) {
      return;
    }
    const isCheckboxClick = !!target.closest('.checkbox-td');
    const isSelectionShortcut = event.ctrlKey || event.metaKey || event.shiftKey;

    // Clic normal sur un input ou un select (hors checkbox-td) : rien, pour laisser l'édition en ligne.
    if (!isCheckboxClick && (target.closest('input') || target.closest('select'))) {
      const inputEl = (target.closest('input') || target.closest('select')) as HTMLInputElement | HTMLSelectElement;
      // readOnly n'existe pas sur HTMLSelectElement (l'attribut HTML readonly est d'ailleurs ignoré
      // par tous les navigateurs sur <select> — seul disabled compte pour cet élément).
      const isReadOnly = inputEl instanceof HTMLInputElement && inputEl.readOnly;
      if (inputEl && !inputEl.disabled && !isReadOnly && !isSelectionShortcut) return;
    }

    if (!isMultiSelectAllowed.value) {
      selectedIds.value.clear();
      selectedIds.value.add(item.id);
      lastClickedItem.value = item;
      emit('row-click', item);
      return;
    }

    // Clic sur la case ou sa cellule : clic normal ou Ctrl+clic coche/décoche la ligne sans ouvrir
    // le formulaire d'édition ; Maj+clic sélectionne la plage de lignes correspondante.
    if (isCheckboxClick) {
      event.preventDefault();
      toggleRowSelection(item, event.shiftKey);
      return;
    }

    // Raccourcis d'EDT (p. 41) pour le clic hors de la case.
    if (event.ctrlKey || event.metaKey) {
      event.preventDefault();
      if (selectedIds.value.has(item.id)) selectedIds.value.delete(item.id); else selectedIds.value.add(item.id);
      lastClickedItem.value = item;
      return;
    }

    if (event.shiftKey) {
      event.preventDefault();
      selectRangeTo(item);
      lastClickedItem.value = item;
      return;
    }

    // Clic normal sur le reste de la ligne : sélectionne uniquement cette ligne et ouvre le formulaire.
    selectedIds.value.clear();
    selectedIds.value.add(item.id);
    lastClickedItem.value = item;
    emit('row-click', item);
  }

  // Bascule la sélection d'UNE ligne comme sa case à cocher : Maj étend la plage depuis la dernière
  // ligne cliquée (sans jamais rien désélectionner), sinon coche ou décoche la ligne seule. Un seul
  // chemin pour le clic dans la cellule de la case (onRowClick), la case elle-même
  // (onRowCheckboxClick) et la touche Espace sur une ligne focalisée (useListKeyboard.ts).
  function toggleRowSelection(item: ListItem, extendRange: boolean) {
    if (extendRange) {
      selectRangeTo(item);
    } else if (selectedIds.value.has(item.id)) {
      selectedIds.value.delete(item.id);
    } else {
      selectedIds.value.add(item.id);
    }
    lastClickedItem.value = item;
  }

  // Case à cocher d'une ligne (clic, ou Espace quand elle a le focus). Pas de preventDefault : il
  // annulerait le basculement natif APRÈS le rendu de Vue et désynchroniserait la case de la
  // sélection (le défaut constaté par l'audit RGAA § 2.2). On recale plutôt la case sur la
  // sélection, qui diffère de son état natif dans un seul cas : un Maj+clic sur une ligne déjà
  // sélectionnée (la plage ne désélectionne jamais, voir toggleRowSelection).
  function onRowCheckboxClick(item: ListItem, event: MouseEvent) {
    toggleRowSelection(item, event.shiftKey);
    (event.target as HTMLInputElement).checked = selectedIds.value.has(item.id);
  }

  // --- Sélection restaurée (adresse, copies d'une duplication) ---
  // Une seule fois par chargement de ressource (réarmée au changement de `title`). Le watch de
  // selectedIds ci-dessus émet ensuite `selection-change` normalement : toute la chaîne en aval
  // (contrôleur d'écran, panneau détail maître/détail, PreferenceGrid, formulaire) réagit exactement
  // comme pour un clic utilisateur, sans code spécifique à écrire pour ces cas.
  const hasAppliedInitialSelection = ref(false);
  // Incrémenté à chaque sélection demandée de l'extérieur (URL, duplication) et appliquée : la liste
  // amène alors la ligne à l'écran (GenericList.vue, `revealSelectedRow`).
  const revealRequest = ref(0);

  function applyInitialSelection(newItems: ListItem[] | undefined) {
    if (hasAppliedInitialSelection.value) return;
    if (!newItems || newItems.length === 0) return;

    if (props.initialSelectedIds && props.initialSelectedIds.length > 0) {
      const validIds = newItems
        .map(item => item.id)
        .filter(id => props.initialSelectedIds!.some(rid => String(rid) === String(id)));
      hasAppliedInitialSelection.value = true;
      emit('initial-selection-applied');
      if (validIds.length === 0) return;
      // Une vue non multi-sélectionnable ne garde jamais que la première valeur valide, comme pour
      // un simple clic (voir onRowClick) — sans quoi une URL fournissant plusieurs ids sur une liste
      // à sélection unique laisserait un Set incohérent avec ce que l'UI peut normalement produire.
      selectedIds.value = new Set(isMultiSelectAllowed.value ? validIds : validIds.slice(0, 1));
      revealRequest.value += 1;
      return;
    }

    // listConfig.selectAllLine : à défaut de restauration depuis l'URL, sélectionne tout par défaut —
    // sans effet si le multi-select est désactivé, une vue à sélection unique n'a pas de notion
    // cohérente de "tout sélectionné".
    if (props.listConfig?.selectAllLine && isMultiSelectAllowed.value) {
      hasAppliedInitialSelection.value = true;
      selectedIds.value = new Set(newItems.map(item => item.id));
    }
  }

  // Lignes sur lesquelles la sélection restaurée est vérifiée : celles de la page, et pour une liste
  // servie par le serveur, les identifiants demandés hors de la page, une fois vérifiés au serveur
  // (une ligne d'une autre page reste sélectionnée — la fiche relit l'enregistrement par son
  // identifiant). Sans cette vérification, un identifiant inconnu (`?id=28` d'une autre base, ligne
  // supprimée) devenait une sélection fantôme : « 1 sélectionné(s) » sans ligne cochée, et un panneau
  // détail filtré sur rien (2026-12-31). Tant que la réponse n'est pas là : aucune ligne, la
  // restauration attend.
  const verifiedRequested = ref<{ key: string; rows: ListItem[] } | null>(null);
  function selectionSourceRows(): ListItem[] {
    if (!isServerList.value) return props.items || [];
    if (listData.loading.value) return [];
    const known = new Set(listData.rows.value.map(row => String(row.id)));
    const requested = (props.initialSelectedIds || [])
      .filter(id => !known.has(String(id)))
      .map(id => (typeof id === 'string' && /^\d+$/.test(id) ? Number(id) : id));
    if (!requested.length) return listData.rows.value;
    const key = requested.map(String).join(',');
    if (verifiedRequested.value?.key === key) return [...listData.rows.value, ...verifiedRequested.value.rows];
    void verifyRequestedIds(key, requested);
    return [];
  }

  async function verifyRequestedIds(key: string, requested: RowId[]) {
    const numeric = requested.filter((id): id is number => typeof id === 'number');
    // Un identifiant non numérique (brouillon) ne se vérifie pas au serveur : gardé tel quel.
    let rows: ListItem[] = requested.filter(id => typeof id !== 'number').map(id => ({ id }));
    if (numeric.length) {
      try {
        const { items } = await api.searchAllGenericList(props.title, { filters: { ids: numeric.join(',') }, fields: ['id'] });
        const wanted = new Set(numeric);
        rows = [...rows, ...items.filter(item => wanted.has(item.id as number)).map(item => ({ id: item.id }))];
      } catch {
        // Vérification impossible (réseau) : les identifiants demandés sont gardés, comme avant.
        rows = [...rows, ...numeric.map(id => ({ id }))];
      }
    }
    verifiedRequested.value = { key, rows };
    applyInitialSelection(selectionSourceRows());
  }

  // Le parent peut aussi demander une sélection en cours de route — ex. les copies juste créées par
  // « Dupliquer » (composables/useListFormScreen.ts::duplicateRecords, architecture.md § 15.AM) : un
  // nouveau initialSelectedIds non vide réarme la restauration, appliquée aussitôt.
  watch(() => props.initialSelectedIds, (ids, previous) => {
    if (!ids || ids.length === 0 || ids === previous) return;
    hasAppliedInitialSelection.value = false;
    applyInitialSelection(selectionSourceRows());
  });

  // Aussi à la fin du chargement : une liste regroupée ou en arbre servie par le serveur n'a pas de
  // lignes de page (ses lignes sont celles des groupes), sa source ne change donc jamais — la
  // sélection demandée (`?id=`) n'était jamais appliquée, et l'URL la perdait (2026-12-31).
  watch(
    [() => (isServerList.value ? listData.rows.value : props.items), () => listData.loading.value],
    () => applyInitialSelection(selectionSourceRows()),
    { immediate: true },
  );

  // Sélection d'office de l'unique ligne (architecture.md § 15.E) : une liste principale qui pilote
  // un détail ou une fiche (`autoSelectSingle`, décidé par l'écran), qui n'affiche qu'une ligne
  // enregistrée et où rien n'est sélectionné, la sélectionne — les panneaux qu'elle pilote se
  // chargent comme après un clic. Vérifié à chaque arrivée de lignes (ouverture, filtre, recherche,
  // suppression) : une désélection de l'utilisateur tient donc jusqu'au prochain rechargement. Pas
  // en regroupement ni en arbre, ni quand une sélection est demandée (URL, duplication). Les lignes
  // comptées sont celles qu'affiche la liste, filtre appliqué (`listData`, en mémoire comme servie
  // par le serveur), pas celles qu'elle a reçues.
  function autoSelectSingleRow() {
    if (!props.autoSelectSingle || isGrouped.value || isTreeMode.value || listData.loading.value) return;
    if (selectedIds.value.size > 0 || (props.initialSelectedIds && props.initialSelectedIds.length > 0)) return;
    const rows = listData.rows.value;
    if (rows.length !== 1 || listData.total.value !== 1 || isDraftRecord(rows[0])) return;
    selectedIds.value = new Set([rows[0].id as RowId]);
  }
  // Déclenchée quand les lignes affichées changent (filtre, recherche, suppression) ou que la source
  // est relue (nouvelles lignes reçues, page rechargée) — pas pour un simple recalcul de l'affichage
  // (réglage de colonnes), qui ne doit pas annuler une désélection.
  watch(
    [() => listData.rows.value.map((row) => String(row.id)).join('|'), () => (isServerList.value ? listData.rows.value : props.items), () => props.autoSelectSingle],
    autoSelectSingleRow,
    { immediate: true },
  );

  // --- Case « tout sélectionner » de la page ---
  // Ne porte que sur ce qui est RÉELLEMENT affiché (page courante en mode plat, feuilles dépliées de
  // la page de groupes/racines courante sinon — même ensemble que rangeSelectableItems) : façon Odoo,
  // la case ne sélectionne que la page, un lien dédié (canExtendSelectionToAllFiltered) étend la
  // sélection à toutes les lignes qui vérifient le filtre, chargées ou non.
  const pageSelectableItems = computed(() => {
    if (isGrouped.value) return options.visibleLeafRows.value;
    if (isTreeMode.value) return listData.treeRows.value;
    return options.paginatedItems.value;
  });

  const isAllSelected = computed(() => {
    if (pageSelectableItems.value.length === 0) return false;
    return pageSelectableItems.value.every(item => selectedIds.value.has(item.id));
  });

  const isSomeSelected = computed(() => {
    if (pageSelectableItems.value.length === 0) return false;
    const numSelected = pageSelectableItems.value.filter(item => selectedIds.value.has(item.id)).length;
    return numSelected > 0 && numSelected < pageSelectableItems.value.length;
  });

  function toggleSelectAll(checked: boolean) {
    pageSelectableItems.value.forEach(item => {
      if (checked) selectedIds.value.add(item.id); else selectedIds.value.delete(item.id);
    });
  }

  // « Sélectionner les N lignes correspondantes » : la sélection porte alors sur le DOMAINE, pas sur
  // les lignes chargées — comme Odoo. N'apparaît que si toute la page courante est cochée ET qu'il
  // reste des lignes du filtre non sélectionnées.
  const canExtendSelectionToAllFiltered = computed(() => isAllSelected.value && selectedIds.value.size < options.listTotal.value);

  // Identifiants de toutes les lignes du filtre, lus par la source (une requête `fields=id` pour une
  // liste servie par le serveur) : les actions qui travaillent sur une sélection (suppression,
  // modification groupée, duplication, export, impression, actions métier) la reçoivent telle quelle.
  const selectingAll = ref(false);
  async function selectAllFiltered() {
    if (selectingAll.value) return;
    selectingAll.value = true;
    try {
      const ids = await listData.allIds();
      selectedIds.value = new Set([...selectedIds.value, ...ids]);
    } catch (error) {
      notificationStore.showNotification('error', errorMessage(error, $gettext('Sélection impossible.')));
    } finally {
      selectingAll.value = false;
    }
  }

  watch(() => props.title, () => {
    selectedIds.value.clear();
    lastClickedItem.value = null;
    // Réarme la restauration depuis l'URL : si l'utilisateur navigue vers une autre ressource puis
    // revient (bouton Précédent) sur celle-ci avec initialSelectedIds à nouveau pertinent, il faut
    // pouvoir la réappliquer plutôt que la considérer comme déjà consommée.
    hasAppliedInitialSelection.value = false;
  });

  // Sélection purgée des lignes disparues (liste en mémoire). Sans `deep` (audit FRONT-2 : 363 à 436 ms
  // à chaque remplacement de la liste des cours) : seuls les identifiants comptent, et le tableau est
  // remplacé à chaque rechargement ; sa longueur est suivie en plus, pour une ligne retirée sur place.
  // Une liste servie par le serveur ne charge qu'une page : sa sélection est vérifiée au serveur après
  // une écriture sur sa ressource (voir onResourceMutated).
  watch([() => props.items, () => props.items?.length], ([newItems]) => {
    if (isServerList.value || !newItems) return;
    const validIds = new Set(newItems.map(item => item.id));
    const toDelete: RowId[] = [];
    selectedIds.value.forEach(id => {
      if (!validIds.has(id)) toDelete.push(id);
    });
    toDelete.forEach(id => selectedIds.value.delete(id));
    if (lastClickedItem.value && !validIds.has(lastClickedItem.value.id)) {
      lastClickedItem.value = null;
    }
  });

  // Liste servie par le serveur : après une écriture sur sa ressource (suppression…), la sélection ne
  // garde que les lignes qui existent encore — une requête `ids=…&fields=id`, seulement s'il y a une
  // sélection.
  async function onResourceMutated(event: Event) {
    if (!isServerList.value || (event as CustomEvent).detail?.resource_name !== props.title) return;
    const ids = [...selectedIds.value].filter((id): id is number => typeof id === 'number');
    if (!ids.length) return;
    try {
      const { items } = await api.searchAllGenericList(props.title, { filters: { ids: ids.join(',') }, fields: ['id'] });
      const existing = new Set(items.map(item => item.id));
      const gone = ids.filter(id => !existing.has(id));
      if (!gone.length) return;
      const next = new Set(selectedIds.value);
      gone.forEach(id => next.delete(id));
      selectedIds.value = next;
      if (lastClickedItem.value && gone.includes(lastClickedItem.value.id)) lastClickedItem.value = null;
    } catch {
      // Vérification impossible (réseau) : la sélection reste telle quelle.
    }
  }

  onMounted(() => window.addEventListener('resource:mutated', onResourceMutated));
  onUnmounted(() => window.removeEventListener('resource:mutated', onResourceMutated));

  // Enregistrements sélectionnés déjà chargés, pour les conditions des actions groupées. Une sélection
  // « les N lignes correspondantes » compte des lignes non chargées : la condition d'une action n'est
  // évaluée que sur les lignes chargées (le serveur vérifie de toute façon chaque enregistrement).
  const selectedRecords = computed(() => {
    const byId = options.loadedRowsById.value;
    return [...selectedIds.value].map(id => byId.get(id)).filter((row): row is ListItem => !!row);
  });

  // Lignes sélectionnées remises au parent (suppression, duplication) : la ligne chargée, sinon son
  // seul identifiant (sélection « les N lignes correspondantes » : le parent ne lit que `id`).
  function selectedRows(): ListItem[] {
    const byId = options.loadedRowsById.value;
    return [...selectedIds.value].map(id => byId.get(id) ?? { id });
  }

  // Identifiants numériques de la sélection (impression, actions groupées). Sélection vide = toute
  // la liste accessible (une RECHERCHE, filtrage silencieux par le moteur de droits) ; sélection non
  // vide = une DÉSIGNATION, et le backend refuse alors si l'un des identifiants est inaccessible
  // plutôt que de rendre un document amputé (voir base.py::browse).
  function selectedNumericIds(): number[] {
    return Array.from(selectedIds.value).map(Number).filter((id) => !Number.isNaN(id));
  }

  return {
    selectedIds, isRowSelected, onRowClick, toggleRowSelection, onRowCheckboxClick,
    pageSelectableItems, isAllSelected, isSomeSelected, toggleSelectAll,
    canExtendSelectionToAllFiltered, selectingAll, selectAllFiltered,
    selectedRecords, selectedRows, selectedNumericIds, revealRequest,
  };
}

export type ListSelection = ReturnType<typeof useListSelection>;
