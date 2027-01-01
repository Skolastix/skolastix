// Poignée de réordonnancement d'une liste (widget « handle » d'Odoo ; archive/proposition_widgets_relationnels.md
// § 3.6, audit RGAA 7.3) : partagée par le many2many en liste (Many2ManyOrderedList.vue) et la liste
// intégrée d'un one2many (OwnedRelationField.vue).
// - Clavier : Espace (ou Entrée) saisit la ligne, les flèches la déplacent, Espace la pose, Échap
//   annule ; chaque position est annoncée (« Salle 101, position 1 sur 3 ») dans `announcement`, à
//   relier à une région vivante.
// - Souris : on fait glisser la poignée et on la dépose sur une autre ligne.
// `items` est la liste ordonnée (identifiants ou lignes) : elle change pendant le déplacement au
// clavier ; `commit(items)` est appelé quand l'ordre est posé (Espace, ou dépôt de la souris).
import { ref, nextTick, type Ref } from 'vue';
import { $gettext } from '../i18n';

export interface RowReorderOptions<T> {
  items: Ref<T[]>;
  labelOf: (item: T) => string;
  commit: (items: T[]) => void;
  /** Racine où chercher les poignées (`.drag-handle`), pour rendre le focus après un déplacement. */
  root: Ref<HTMLElement | null>;
}

export function useRowReorder<T>({ items, labelOf, commit, root }: RowReorderOptions<T>) {
  const announcement = ref('');
  const grabbedIndex = ref<number | null>(null);
  const dragIndex = ref<number | null>(null);
  const dropIndex = ref<number | null>(null);
  let orderBeforeGrab: T[] | null = null;

  function moveItem(from: number, to: number): void {
    if (from === to || to < 0 || to >= items.value.length) return;
    const next = [...items.value];
    const [item] = next.splice(from, 1);
    next.splice(to, 0, item);
    items.value = next;
  }

  function announcePosition(index: number) {
    announcement.value = $gettext('%{name}, position %{position} sur %{total}', {
      name: labelOf(items.value[index]),
      position: String(index + 1),
      total: String(items.value.length),
    });
  }

  async function focusHandle(index: number) {
    await nextTick();
    root.value?.querySelectorAll<HTMLButtonElement>('.drag-handle')[index]?.focus();
  }

  function cancelGrab() {
    if (orderBeforeGrab) items.value = orderBeforeGrab;
    orderBeforeGrab = null;
    grabbedIndex.value = null;
    announcement.value = $gettext('Déplacement annulé.');
  }

  function onHandleKeydown(event: KeyboardEvent, index: number) {
    if (event.key === ' ' || event.key === 'Enter') {
      event.preventDefault();
      if (grabbedIndex.value === null) {
        grabbedIndex.value = index;
        orderBeforeGrab = [...items.value];
        announcement.value = $gettext('%{name} saisi, position %{position} sur %{total}. Flèches pour déplacer, Espace pour poser, Échap pour annuler.', {
          name: labelOf(items.value[index]),
          position: String(index + 1),
          total: String(items.value.length),
        });
      } else {
        const placed = grabbedIndex.value;
        grabbedIndex.value = null;
        orderBeforeGrab = null;
        commit(items.value);
        announcement.value = $gettext('%{name} posé, position %{position} sur %{total}.', {
          name: labelOf(items.value[placed]),
          position: String(placed + 1),
          total: String(items.value.length),
        });
      }
    } else if (grabbedIndex.value !== null && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
      event.preventDefault();
      const target = grabbedIndex.value + (event.key === 'ArrowUp' ? -1 : 1);
      if (target < 0 || target >= items.value.length) return;
      moveItem(grabbedIndex.value, target);
      grabbedIndex.value = target;
      announcePosition(target);
      focusHandle(target);
    } else if (event.key === 'Escape' && grabbedIndex.value !== null) {
      // Échap ne doit pas fermer la fenêtre qui contient la fiche.
      event.preventDefault();
      event.stopPropagation();
      const index0 = orderBeforeGrab?.indexOf(items.value[grabbedIndex.value]) ?? 0;
      cancelGrab();
      focusHandle(index0);
    }
  }

  // Perte du focus pendant une saisie au clavier : annulée seulement si le focus a vraiment quitté
  // les poignées. Un déplacement rend la ligne à nouveau (la liste générique la déplace dans le
  // DOM), ce qui ôte un instant le focus à sa poignée avant que focusHandle ne le rende.
  function onHandleBlur(index: number) {
    if (grabbedIndex.value !== index) return;
    setTimeout(() => {
      const active = document.activeElement;
      const stillOnHandle = !!active && !!root.value?.contains(active) && active.classList.contains('drag-handle');
      if (grabbedIndex.value !== null && !stillOnHandle) cancelGrab();
    }, 0);
  }

  function onDragStart(event: DragEvent, index: number) {
    dragIndex.value = index;
    event.dataTransfer?.setData('text/plain', String(index));
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
  }

  function onDragOver(index: number) {
    if (dragIndex.value !== null) dropIndex.value = index;
  }

  function onDragEnd() {
    dragIndex.value = null;
    dropIndex.value = null;
  }

  function onDrop(index: number) {
    if (dragIndex.value === null) return;
    moveItem(dragIndex.value, index);
    commit(items.value);
    announcePosition(index);
    onDragEnd();
  }

  return {
    announcement, grabbedIndex, dragIndex, dropIndex,
    onHandleKeydown, onHandleBlur, cancelGrab, onDragStart, onDragOver, onDrop, onDragEnd,
  };
}
