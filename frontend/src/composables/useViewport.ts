// Points de rupture de l'interface (architecture.md § 32.C, specs/archive/plan_pwa_mobile.md, lot 1).
//
//   téléphone   : largeur < 640 px
//   tablette    : 640 px ≤ largeur < 1 024 px
//   ordinateur  : largeur ≥ 1 024 px
//
// Les mêmes valeurs servent dans les feuilles de style (`@media (max-width: 639px)` pour le
// téléphone, `@media (max-width: 1023px)` pour la tablette et le zoom à 200 %) : CSS ne sait pas lire
// une variable dans une requête média, d'où ce fichier de référence et le rappel dans tokens.css.
// Un écran étroit est un écran étroit : un ordinateur zoomé à 400 % reçoit la mise en page du
// téléphone, ce que demande aussi le RGAA (10.11).
//
// `isTouch` dit si le pointeur principal est imprécis (doigt) : il décide des cibles agrandies et
// des équivalents au toucher de ce qui s'affiche au survol, indépendamment de la largeur.
import { readonly, ref, type Ref } from 'vue';

export const PHONE_MAX_WIDTH = 639;
export const TABLET_MAX_WIDTH = 1023;

export const PHONE_QUERY = `(max-width: ${PHONE_MAX_WIDTH}px)`;
export const NARROW_QUERY = `(max-width: ${TABLET_MAX_WIDTH}px)`;
export const TOUCH_QUERY = '(pointer: coarse)';

function mediaRef(query: string): Ref<boolean> {
  const value = ref(false);
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return value;
  const list = window.matchMedia(query);
  value.value = list.matches;
  const update = () => { value.value = list.matches; };
  // Safari < 14 ne connaît que addListener.
  if (typeof list.addEventListener === 'function') list.addEventListener('change', update);
  else if (typeof (list as MediaQueryList).addListener === 'function') (list as MediaQueryList).addListener(update);
  return value;
}

// Une seule écoute par requête pour toute l'application : les composants partagent les mêmes refs.
let shared: { isPhone: Ref<boolean>; isNarrow: Ref<boolean>; isTouch: Ref<boolean> } | null = null;

export function useViewport() {
  if (!shared) {
    shared = { isPhone: mediaRef(PHONE_QUERY), isNarrow: mediaRef(NARROW_QUERY), isTouch: mediaRef(TOUCH_QUERY) };
  }
  return {
    /** Largeur de téléphone (< 640 px). */
    isPhone: readonly(shared.isPhone),
    /** Largeur de tablette ou de téléphone (< 1 024 px). */
    isNarrow: readonly(shared.isNarrow),
    /** Pointeur principal imprécis (doigt). */
    isTouch: readonly(shared.isTouch),
  };
}

/** Pour les tests : oublie les écoutes, pour qu'un nouveau `matchMedia` simulé soit relu. */
export function resetViewportForTests() {
  shared = null;
}
