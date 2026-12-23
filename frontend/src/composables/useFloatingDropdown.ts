import { ref, watch, onUnmounted, nextTick, type Ref } from 'vue';
import { computePosition, offset, flip, shift, size, autoUpdate, type Placement } from '@floating-ui/dom';

/**
 * Positionnement d'un dropdown en `position: fixed`, calé sur son ancre (`anchorRef`) via
 * Floating UI (successeur de Popper.js, ~5 Ko) — utilisé conjointement à `<Teleport to="body">`
 * par SearchableSelect.vue et SearchableMultiSelect.vue (voir ces fichiers). Sans téléportation +
 * positionnement viewport, un dropdown en `position: absolute` classique reste imbriqué dans le
 * DOM de son conteneur : dès que ce conteneur vit dans une zone scrollable qui ne fait pas
 * elle-même toute la hauteur nécessaire (ex: GenericWizard.vue dans une BaseModal), son overflow
 * s'ajoute à celui de l'ancêtre scrollable au lieu de flotter par-dessus — un ascenseur apparaît
 * là où on attendait un simple menu déroulant.
 *
 * Delegated à Floating UI plutôt que réimplémenté à la main (voir historique architecture.md
 * §15.K / ideas_for_later.md) : `flip` retourne le dropdown au-dessus de l'ancre s'il n'y a pas
 * assez de place en dessous, `shift` le recale pour ne jamais déborder du viewport horizontalement
 * — deux cas que la première version (hand-rolled) ne gérait pas. `autoUpdate` (scroll/resize/
 * mutation de layout) remplace les listeners scroll/resize posés à la main.
 *
 * Options (toutes facultatives, défauts = comportement historique des listes déroulantes) :
 * - `placement` : côté d'ouverture (`bottom-start` par défaut ; `bottom-end` pour un menu ancré à
 *   une icône au bord droit, ex. le sélecteur de colonnes de GenericList.vue) ;
 * - `matchAnchorWidth` : le menu prend la largeur de son ancre (vrai par défaut — une liste
 *   déroulante de sélection ; faux pour un menu ancré à une simple icône, qui serait sinon large
 *   de 16 px) ;
 * - `fitViewportHeight` : le menu ne dépasse jamais la hauteur disponible dans la fenêtre
 *   (middleware `size`) — il prend la hauteur de son contenu, et l'ascenseur n'apparaît que si ce
 *   contenu ne tient pas (voir architecture.md § 15.K). Le menu doit alors être une colonne flex
 *   dont la partie défilante a `min-height: 0; overflow-y: auto`.
 */
export interface FloatingDropdownOptions {
  placement?: Placement;
  matchAnchorWidth?: boolean;
  fitViewportHeight?: boolean;
}

export function useFloatingDropdown(
  anchorRef: Ref<HTMLElement | null>,
  floatingRef: Ref<HTMLElement | null>,
  isOpen: Ref<boolean>,
  options: FloatingDropdownOptions = {},
) {
  const { placement = 'bottom-start', matchAnchorWidth = true, fitViewportHeight = false } = options;
  const dropdownStyle = ref<Record<string, string>>({ position: 'fixed', top: '0px', left: '0px' });
  let stopAutoUpdate: (() => void) | null = null;

  async function updatePosition() {
    const anchor = anchorRef.value;
    const floating = floatingRef.value;
    if (!anchor || !floating) return;
    const fallbackPlacement = placement.replace('bottom', 'top') as Placement;
    let maxHeight: number | null = null;
    const middleware = [offset(4), flip({ fallbackPlacements: [fallbackPlacement] }), shift({ padding: 8 })];
    if (fitViewportHeight) {
      middleware.push(size({ padding: 8, apply({ availableHeight }) { maxHeight = Math.max(120, availableHeight); } }));
    }
    const { x, y, strategy } = await computePosition(anchor, floating, { strategy: 'fixed', placement, middleware });
    const style: Record<string, string> = { position: strategy, top: `${y}px`, left: `${x}px` };
    if (matchAnchorWidth) style.width = `${anchor.getBoundingClientRect().width}px`;
    if (maxHeight !== null) style.maxHeight = `${maxHeight}px`;
    dropdownStyle.value = style;
  }

  watch(isOpen, async (open) => {
    if (!open) {
      stopAutoUpdate?.();
      stopAutoUpdate = null;
      return;
    }
    // nextTick : le dropdown (v-if) ne vient d'être monté que dans le rendu qui suit isOpen=true —
    // floatingRef.value est encore null au moment où ce watcher se déclenche.
    await nextTick();
    const anchor = anchorRef.value;
    const floating = floatingRef.value;
    if (!anchor || !floating) return;
    stopAutoUpdate = autoUpdate(anchor, floating, updatePosition);
  });

  onUnmounted(() => stopAutoUpdate?.());

  return { dropdownStyle };
}
