import { ref, watch, onUnmounted, nextTick, type Ref } from 'vue';

/**
 * Barre d'outils compacte (voir architecture.md § 15.AG) : quand le contenu d'une barre ne tient
 * plus sur sa largeur, chaque bouton n'affiche plus que son icône — son libellé reste en infobulle.
 *
 * Mesuré plutôt que fixé par un seuil CSS (container query) : la largeur utile d'une barre dépend
 * de ce qu'elle contient À CET INSTANT (badge de sélection, menus présents ou non selon les droits
 * et la ressource), aucun seuil unique ne serait juste partout. Le principe : on réaffiche les
 * libellés, on attend le rendu, et on regarde si le contenu déborde. Les deux mises à jour se
 * font dans la même tâche (microtâches de Vue), avant que le navigateur ne peigne : aucun
 * clignotement.
 *
 * Déclencheurs : un changement de largeur de la barre (ResizeObserver) et un changement de son
 * contenu (MutationObserver : un badge apparaît, un menu s'ajoute). Basculer en compact ne change
 * qu'une classe sur la barre elle-même — un attribut, que le MutationObserver n'écoute pas, donc
 * pas de boucle.
 *
 * Contrat CSS côté appelant : la barre a `white-space: nowrap` (sinon un libellé passerait à la
 * ligne au lieu de déborder), et sous la classe `is-compact` elle masque les éléments
 * `.toolbar-label` (et `.btn-text` de BaseButton) et affiche les `.toolbar-compact-only`.
 */
export function useCompactToolbar(barRef: Ref<HTMLElement | null>) {
  const compact = ref(false);
  let resizeObserver: ResizeObserver | null = null;
  let mutationObserver: MutationObserver | null = null;
  let pending = false;

  async function evaluate() {
    // Plusieurs déclencheurs dans la même tâche (redimensionnement + mutation) : une seule mesure.
    if (pending) return;
    pending = true;
    try {
      compact.value = false;
      await nextTick();
      const bar = barRef.value;
      if (!bar) return;
      // +1 : arrondis sous-pixel (zoom navigateur), qui donneraient un faux débordement d'un pixel.
      compact.value = bar.scrollWidth > bar.clientWidth + 1;
    } finally {
      pending = false;
    }
  }

  function disconnect() {
    resizeObserver?.disconnect();
    mutationObserver?.disconnect();
    resizeObserver = null;
    mutationObserver = null;
  }

  watch(barRef, (bar) => {
    disconnect();
    if (!bar) return;
    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(() => { void evaluate(); });
      resizeObserver.observe(bar);
    }
    if (typeof MutationObserver !== 'undefined') {
      mutationObserver = new MutationObserver(() => { void evaluate(); });
      mutationObserver.observe(bar, { childList: true, subtree: true, characterData: true });
    }
    void evaluate();
  }, { immediate: true });

  onUnmounted(disconnect);

  return { compact, evaluate };
}
