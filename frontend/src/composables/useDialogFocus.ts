import { nextTick, onBeforeUnmount, watch, type Ref } from 'vue';

/**
 * Comportement clavier d'une fenêtre modale (RGAA 7.1 et 12.8, motif « dialog » de WAI-ARIA),
 * partagé par BaseModal.vue et le formulaire générique en mode modale (voir architecture.md § 31) :
 * - à l'ouverture, le focus va dans la fenêtre (élément `initialFocus`, sinon `[autofocus]`, sinon
 *   premier champ, sinon premier bouton qui n'est pas la croix de fermeture, sinon la fenêtre) ;
 * - Tab et Maj+Tab tournent dans la fenêtre, sans jamais en sortir ;
 * - Échap ferme (`onEscape`), sauf si `closeOnEscape` vaut false ;
 * - à la fermeture, le focus revient à l'élément qui l'avait avant (le bouton d'ouverture).
 *
 * Une fenêtre ouverte depuis une autre est téléportée ailleurs dans le DOM : ses touches ne
 * remontent pas jusqu'à la première, qui ne réagit donc qu'une fois redevenue active.
 */
const FOCUSABLE = [
  'a[href]', 'button:not([disabled])', 'input:not([disabled]):not([type="hidden"])',
  'select:not([disabled])', 'textarea:not([disabled])', '[tabindex]:not([tabindex="-1"])',
  '[contenteditable="true"]',
].join(',');

export function focusableIn(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE))
    .filter((el) => el.getClientRects().length > 0 && !el.closest('[inert]'));
}

export interface DialogFocusOptions {
  onEscape?: () => void;
  closeOnEscape?: () => boolean;
  /** Sélecteur CSS de l'élément qui reçoit le focus à l'ouverture. */
  initialFocus?: () => string | undefined;
}

export function useDialogFocus(container: Ref<HTMLElement | null>, isOpen: Ref<boolean>, options: DialogFocusOptions = {}) {
  let previouslyFocused: HTMLElement | null = null;

  function focusInitial() {
    const root = container.value;
    if (!root) return;
    const selector = options.initialFocus?.();
    const preferred = (selector && root.querySelector<HTMLElement>(selector))
      || root.querySelector<HTMLElement>('[autofocus]')
      || focusableIn(root).find((el) => el.matches('input, select, textarea'))
      || focusableIn(root).find((el) => !el.matches('.btn-close'))
      || root;
    // Focus d'ouverture sans geste de l'utilisateur : une liste de choix (combobox) ne se déplie pas
    // pour autant (2026-12-31 : la liste du premier champ d'une fiche en fenêtre s'ouvrait seule) ;
    // un clic, une frappe ou ↓ l'ouvrent ensuite (useSearchableDropdown.ts::handleFocus).
    if (preferred.getAttribute('role') === 'combobox') preferred.dataset.focusSilent = 'true';
    preferred.focus();
  }

  function onKeydown(event: KeyboardEvent) {
    const root = container.value;
    if (!root) return;
    if (event.key === 'Escape') {
      if (options.closeOnEscape && !options.closeOnEscape()) return;
      // Une liste déroulante ouverte dans la fenêtre consomme Échap la première (elle appelle
      // preventDefault) : la fenêtre ne se ferme qu'au second appui.
      if (event.defaultPrevented) return;
      event.stopPropagation();
      options.onEscape?.();
      return;
    }
    if (event.key !== 'Tab') return;
    const items = focusableIn(root);
    if (items.length === 0) {
      event.preventDefault();
      root.focus();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement as HTMLElement | null;
    if (event.shiftKey && (active === first || !root.contains(active))) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && (active === last || !root.contains(active))) {
      event.preventDefault();
      first.focus();
    }
  }

  function restoreFocus() {
    const target = previouslyFocused;
    previouslyFocused = null;
    if (target && document.contains(target)) target.focus();
  }

  watch(isOpen, async (open, wasOpen) => {
    if (open && !wasOpen) {
      previouslyFocused = document.activeElement as HTMLElement | null;
      await nextTick();
      container.value?.addEventListener('keydown', onKeydown);
      focusInitial();
    } else if (!open && wasOpen) {
      restoreFocus();
    }
  }, { immediate: true });

  // Le conteneur est recréé à chaque ouverture (v-if) : on rattache l'écouteur au nouveau nœud.
  watch(container, (el, old) => {
    old?.removeEventListener('keydown', onKeydown);
    if (el && isOpen.value) el.addEventListener('keydown', onKeydown);
  });

  onBeforeUnmount(() => {
    container.value?.removeEventListener('keydown', onKeydown);
    if (isOpen.value) restoreFocus();
  });
}
