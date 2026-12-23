// Panneaux empilés sur téléphone (architecture.md § 32.C, specs/archive/plan_pwa_mobile.md lot 1).
//
// Sous 640 px, SplitPanel.vue n'affiche qu'un panneau à la fois. Ce n'est ni à App.vue ni à
// l'écran de dire lequel : chaque panneau signale lui-même qu'il vient de recevoir un contenu à
// montrer (une fiche ouverte ou en création, une liste détail filtrée par une nouvelle sélection), par
// `useRevealInPanel`, et SplitPanel l'affiche. Un bouton « Retour » ramène au panneau précédent.
//
// Hors d'un SplitPanel (fenêtre, panneau unique) ou au-delà de 640 px, l'appel est sans effet :
// un composant peut l'utiliser sans savoir où il est monté.
import { inject, onMounted, watch, type InjectionKey } from 'vue';

export const REVEAL_PANEL: InjectionKey<() => void> = Symbol('revealPanel');

/**
 * Demande l'affichage du panneau qui contient ce composant quand `source` change de valeur pour une
 * valeur non vide (et au montage, si elle n'est pas vide). `source` dit ce que le panneau montre :
 * l'identifiant de la fiche ouverte, la sélection maître d'une liste détail…
 */
export function useRevealInPanel(source: () => unknown) {
  const reveal = inject(REVEAL_PANEL, null);
  if (!reveal) return;
  const isShown = (value: unknown) => value !== null && value !== undefined && value !== '';
  onMounted(() => { if (isShown(source())) reveal(); });
  watch(source, (value, previous) => { if (isShown(value) && value !== previous) reveal(); });
}
