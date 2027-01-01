// Liste verticale « virtualisée » à hauteurs variables (audit d'architecture FRONT-5, architecture.md
// § 15.AQ) : seuls les éléments visibles, plus une marge, sont rendus ; un `padding` au-dessus et au-dessous tient la
// place des autres, pour que la barre de défilement garde sa taille. Sert au volet des cours à
// placer du visualiseur, qui en compte des milliers avant le premier calcul.
//
// Les hauteurs sont connues d'avance (`itemHeight`, ex. : la durée du cours) : aucune mesure du
// DOM, donc pas de saut pendant le défilement. Sous `threshold` éléments, tout est rendu, comme
// avant (petites listes, tests, impression).
import { computed, onMounted, onUnmounted, ref, watch, type Ref } from 'vue';

export interface VirtualListOptions<T> {
  items: Readonly<Ref<T[]>>;
  /** Élément qui défile (`overflow-y: auto`). */
  container: Readonly<Ref<HTMLElement | null>>;
  /** Hauteur d'un élément en pixels, sans l'espacement. */
  itemHeight: (item: T) => number;
  /** Espacement entre deux éléments (`gap` du conteneur), en pixels. */
  gap?: number;
  /** Marge rendue au-dessus et au-dessous de la zone visible, en pixels. */
  overscan?: number;
  /** En dessous de ce nombre d'éléments, tout est rendu. */
  threshold?: number;
}

export interface VirtualListWindow {
  /** Indice du premier élément rendu et indice qui suit le dernier. */
  start: number;
  end: number;
  /** Place des éléments non rendus, au-dessus et au-dessous. */
  paddingTop: number;
  paddingBottom: number;
}

/** Plage d'éléments à rendre (fonction pure, testée seule). `tops[i]` : haut de l'élément i. */
export function computeVirtualWindow(
  tops: number[], heights: number[], scrollTop: number, viewportHeight: number, overscan: number,
): VirtualListWindow {
  const count = tops.length;
  if (count === 0) return { start: 0, end: 0, paddingTop: 0, paddingBottom: 0 };
  const total = tops[count - 1] + heights[count - 1];
  const from = Math.max(0, scrollTop - overscan);
  const to = scrollTop + viewportHeight + overscan;
  // Premier élément dont le bas dépasse strictement `from` (recherche dichotomique : les hauts sont croissants).
  let low = 0;
  let high = count - 1;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (tops[mid] + heights[mid] <= from) low = mid + 1;
    else high = mid;
  }
  const start = low;
  let end = start;
  while (end < count && tops[end] <= to) end++;
  end = Math.max(end, Math.min(count, start + 1));
  const lastBottom = tops[end - 1] + heights[end - 1];
  return { start, end, paddingTop: tops[start], paddingBottom: Math.max(0, total - lastBottom) };
}

export function useVirtualList<T>(options: VirtualListOptions<T>) {
  const gap = options.gap ?? 0;
  const overscan = options.overscan ?? 400;
  const threshold = options.threshold ?? 50;
  const scrollTop = ref(0);
  const viewportHeight = ref(0);

  const enabled = computed(() => options.items.value.length > threshold);

  // Haut de chaque élément : les hauteurs, plus l'espacement qui sépare deux éléments.
  const layout = computed(() => {
    const heights = options.items.value.map(options.itemHeight);
    const tops: number[] = new Array(heights.length);
    let y = 0;
    heights.forEach((height, i) => { tops[i] = y; y += height + gap; });
    return { tops, heights };
  });

  // Les marges sont à poser en `padding` sur l'élément qui contient les éléments rendus (pas en
  // éléments vides : l'espacement `gap` s'ajouterait après eux).
  const range = computed<VirtualListWindow>(() => {
    const count = options.items.value.length;
    if (!enabled.value) return { start: 0, end: count, paddingTop: 0, paddingBottom: 0 };
    const { tops, heights } = layout.value;
    return computeVirtualWindow(tops, heights, scrollTop.value, viewportHeight.value, overscan);
  });

  /** Éléments à rendre, avec leur indice dans la liste complète. */
  const visibleItems = computed(() => {
    const { start, end } = range.value;
    return options.items.value.slice(start, end).map((item, offset) => ({ item, index: start + offset }));
  });

  function measure() {
    const el = options.container.value;
    if (!el) return;
    scrollTop.value = el.scrollTop;
    viewportHeight.value = el.clientHeight;
  }

  /** Fait défiler juste ce qu'il faut pour voir l'élément `index` (comme `block: 'nearest'`). */
  function scrollToIndex(index: number) {
    const el = options.container.value;
    if (!el || index < 0 || index >= options.items.value.length) return;
    const { tops, heights } = layout.value;
    const top = tops[index];
    const bottom = top + heights[index];
    if (top < el.scrollTop) el.scrollTop = top;
    else if (bottom > el.scrollTop + el.clientHeight) el.scrollTop = bottom - el.clientHeight;
    measure();
  }

  let resizeObserver: ResizeObserver | null = null;
  const onScroll = () => measure();
  function attach(el: HTMLElement | null, previous?: HTMLElement | null) {
    previous?.removeEventListener('scroll', onScroll);
    resizeObserver?.disconnect();
    if (!el) return;
    el.addEventListener('scroll', onScroll, { passive: true });
    if (typeof ResizeObserver !== 'undefined') {
      resizeObserver = new ResizeObserver(measure);
      resizeObserver.observe(el);
    }
    measure();
  }
  onMounted(() => attach(options.container.value));
  watch(options.container, (el, previous) => attach(el, previous));
  onUnmounted(() => {
    options.container.value?.removeEventListener('scroll', onScroll);
    resizeObserver?.disconnect();
  });

  return { enabled, visibleItems, range, scrollToIndex, measure };
}
