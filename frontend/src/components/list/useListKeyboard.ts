// Clavier de la liste générique (audit RGAA § 2.2, critère 7.3 ; architecture.md § 15.AY) : tabindex
// itinérant sur les lignes, flèches, Début/Fin, Entrée, Espace ; raccourcis de la liste active
// (Ctrl+A : tout le filtre, Ctrl+C : copie de la sélection). Sorti de GenericList.vue (audit
// d'architecture GEN-1, étape 3) sans changement de comportement.
import { computed, onMounted, onUnmounted, ref, type ComputedRef, type Ref } from 'vue';
import type { ListItem } from './listTypes';

type RowId = number | string;

export interface ListKeyboardOptions {
  rootRef: Ref<HTMLElement | null>;
  isMultiSelectAllowed: ComputedRef<boolean>;
  isGrouped: ComputedRef<boolean>;
  visibleLeafRows: ComputedRef<ListItem[]>;
  displayedItems: ComputedRef<ListItem[]>;
  onRowClick: (item: ListItem, event: KeyboardEvent) => void;
  toggleRowSelection: (item: ListItem, extendRange: boolean) => void;
  selectAllFiltered: () => Promise<void>;
  // Ctrl+C (useListDataExchange.ts::copySelectionToClipboard).
  onCopy: (event: KeyboardEvent) => void;
}

/** Cible de saisie : les raccourcis de la liste lui laissent ses touches. */
export function isEditableTarget(target: HTMLElement | null): boolean {
  return !!target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable);
}

export function useListKeyboard(options: ListKeyboardOptions) {
  const { rootRef, isMultiSelectAllowed } = options;

  // Liste que l'utilisateur vient de toucher : plusieurs listes peuvent être affichées côte à côte
  // (maître/détail), seule celle-ci répond à Ctrl+A, Ctrl+C et Ctrl+V.
  const isActiveList = ref(false);
  function trackActiveList(event: PointerEvent) {
    isActiveList.value = !!rootRef.value?.contains(event.target as Node);
  }

  // Tabindex itinérant : une seule ligne de donnée dans l'ordre de tabulation — la dernière ligne
  // focalisée (au clavier comme à la souris, voir onRowFocusIn), sinon la première ligne affichée.
  // Tab entre ainsi dans la liste puis en sort d'un seul coup ; les flèches parcourent les lignes.
  const activeRowId = ref<RowId | null>(null);

  const tabbableRowId = computed<RowId | null>(() => {
    const rows = options.isGrouped.value ? options.visibleLeafRows.value : options.displayedItems.value;
    if (activeRowId.value !== null && rows.some(row => row.id === activeRowId.value)) return activeRowId.value;
    return rows[0]?.id ?? null;
  });

  function rowTabIndex(id: RowId): 0 | -1 {
    return id === tabbableRowId.value ? 0 : -1;
  }

  function onRowFocusIn(item: ListItem) {
    activeRowId.value = item.id;
  }

  // Lignes de donnée sœurs, dans l'ordre réel d'affichage — lues dans le DOM plutôt que recalculées :
  // le même code couvre ainsi le corps plat, le regroupement (lignes de groupe intercalées, ignorées
  // car sans .body-tr), la vue arbre et la fenêtre du mode virtuel. Enfants directs du <tbody>
  // seulement : jamais les lignes d'une liste imbriquée dans une cellule.
  function siblingDataRows(tr: HTMLElement): HTMLElement[] {
    return Array.from(tr.parentElement?.children ?? [])
      .filter((el): el is HTMLElement => el instanceof HTMLElement && el.classList.contains('body-tr'));
  }

  // Flèches haut/bas : ligne précédente/suivante ; Début/Fin : première/dernière ligne affichée ;
  // Entrée : exactement le clic sur la ligne (onRowClick) ; Espace : exactement la case à cocher
  // (toggleRowSelection), sans faire défiler la page. Seulement quand la ligne ELLE-MÊME a le focus :
  // dans un champ d'édition en ligne, un bouton ou la case de la ligne, ces touches gardent leur rôle
  // natif (curseur, liste déroulante, activation du bouton…).
  function onRowKeydown(item: ListItem, event: KeyboardEvent) {
    if (event.target !== event.currentTarget || event.altKey) return;
    const tr = event.currentTarget as HTMLElement;
    switch (event.key) {
      case 'ArrowDown':
      case 'ArrowUp':
      case 'Home':
      case 'End': {
        event.preventDefault();
        const rows = siblingDataRows(tr);
        const index = rows.indexOf(tr);
        const next = event.key === 'Home' ? rows[0]
          : event.key === 'End' ? rows[rows.length - 1]
          : rows[index + (event.key === 'ArrowDown' ? 1 : -1)];
        next?.focus();
        return;
      }
      case 'Enter':
        event.preventDefault();
        options.onRowClick(item, event);
        return;
      case ' ':
        if (!isMultiSelectAllowed.value) return;
        event.preventDefault();
        options.toggleRowSelection(item, event.shiftKey);
        return;
    }
  }

  function handleGlobalKeyDown(event: KeyboardEvent) {
    if (isEditableTarget(event.target as HTMLElement)) return;
    // Ctrl+C ou Cmd+C : copie de la sélection
    if ((event.ctrlKey || event.metaKey) && (event.key === 'c' || event.key === 'C')) {
      options.onCopy(event);
      return;
    }
    // Ctrl+A ou Cmd+A : toutes les lignes du filtre
    if ((event.ctrlKey || event.metaKey) && (event.key === 'a' || event.key === 'A') && isMultiSelectAllowed.value && isActiveList.value) {
      event.preventDefault();
      void options.selectAllFiltered();
    }
  }

  onMounted(() => {
    window.addEventListener('keydown', handleGlobalKeyDown);
    document.addEventListener('pointerdown', trackActiveList, true);
  });

  onUnmounted(() => {
    window.removeEventListener('keydown', handleGlobalKeyDown);
    document.removeEventListener('pointerdown', trackActiveList, true);
  });

  return { isActiveList, rowTabIndex, onRowFocusIn, onRowKeydown };
}
