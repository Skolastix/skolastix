// Comportement commun des listes de choix à recherche (audit d'architecture GEN-6 point 4,
// architecture.md § 15.AZ) : SearchableSelect.vue (une valeur, many2one) et SearchableMultiSelect.vue
// (plusieurs valeurs, many2many) ne gardent que ce qui les distingue — la valeur et son affichage
// (libellé dans le champ, ou étiquettes).
//
// Porté ici, une seule fois :
// - **ouverture et fermeture** : focus (texte sélectionné ou non), Échap, clic à l'extérieur (en
//   phase de capture, liste téléportée comprise) ;
// - **clavier** : flèches (avec défilement de la liste pour garder l'option visible), Entrée sur une
//   option ou une entrée de pied ;
// - **liste téléportée** positionnée par Floating UI, **défilement virtuel** des options ;
// - **options** : liste fournie, source filtrée par un champ frère (`dynamicSource`, requête après
//   300 ms de pause), ou choix cherchés au serveur (`name_search`, relation sans liste fournie) ;
//   filtrage sans casse ni accents, 8 résultats pour une relation ;
// - **entrées de pied** d'une relation : « Rechercher plus… » (fenêtre de la liste générique),
//   « Créer « xxx » », « Créer et modifier… ».
import { computed, onMounted, onUnmounted, ref, useId, watch } from 'vue';
import { fetchGenericList } from '../services/api';
import { useFloatingDropdown } from './useFloatingDropdown';
import {
  MAX_RESULTS, filterRelationOptions, useRelationAutocomplete, useRemoteRelationOptions, type RelationConfig,
} from './useRelationAutocomplete';
import { thumbnailVersionKey } from '../utils/avatarUrl';
import { $gettext } from '../i18n';
import type { ListConfig } from '../types/ui';

/** Un choix de la liste : sa valeur, son libellé, et l'enregistrement lié s'il est connu. */
export interface DropdownOption {
  value: unknown;
  label: string;
  rawData?: unknown;
}

/** Source filtrée par un champ frère (attribut `domain` d'Odoo sur une relation, architecture.md § 15.R). */
export interface DynamicOptionsSource {
  resource: string;
  filterQueryParam: string;
  filterValue: unknown;
  recordIdQueryParam?: string;
  recordId?: unknown;
}

export type DropdownActionKind = 'search-more' | 'quick-create' | 'create-edit';

/** Ce que la liste lit des propriétés du composant. */
export interface SearchableDropdownSource {
  options: DropdownOption[];
  disabled?: boolean;
  relation?: RelationConfig;
  dynamicSource?: DynamicOptionsSource;
  avatarField?: string;
}

export interface SearchableDropdownOptions {
  /** Préfixe des identifiants de la liste (`ss`, `sms`). */
  idPrefix: string;
  /** Saisie de recherche « utile » : envoyée au serveur, reprise par les entrées de pied. Par défaut,
   *  la saisie elle-même (`searchQuery`). */
  query?: () => string;
  /** Les options en mémoire ne sont filtrées par la saisie que liste ouverte (choix unique). */
  filterOnlyWhenOpen?: boolean;
  /** Valeurs déjà choisies, retirées des choix d'une relation (choix multiple). */
  excluded?: () => unknown[];
  /** « Rechercher plus… » proposé dès qu'une saisie est faite, même sans option (choix unique). */
  searchMoreOnQuery?: boolean;
  /** Au focus, le texte du champ est sélectionné : la frappe le remplace (choix unique). */
  selectTextOnFocus?: boolean;
  /** Repli d'une source filtrée : les options des valeurs déjà choisies (leur libellé reste connu). */
  currentValueOptions: () => DropdownOption[];
  /** Saisie remise en état à la fermeture (libellé de la valeur, ou vide). */
  resetQuery: () => void;
  /** Entrée (ou clic) sur une option. */
  onChoose: (option: DropdownOption) => void;
  /** Valeur créée (« Créer… », « Créer et modifier… »), à poser puis enregistrer. */
  onCreated: (option: DropdownOption) => void;
  /** Après une création lancée depuis la liste (rendre le focus au champ). */
  afterCreate?: () => void;
}

const ITEM_HEIGHT = 32; // Hauteur fixe d'une option (défilement virtuel)

export function useSearchableDropdown(props: SearchableDropdownSource, options: SearchableDropdownOptions) {
  const isOpen = ref(false);
  const listboxId = `${options.idPrefix}-${useId()}`;
  const searchQuery = ref('');
  const highlightedIndex = ref(-1);
  const containerRef = ref<HTMLElement | null>(null);
  const dropdownRef = ref<HTMLElement | null>(null);
  const query = options.query ?? (() => searchQuery.value);

  // Liste téléportée hors du flux + positionnée par Floating UI — voir useFloatingDropdown.ts pour
  // le pourquoi (échappe à l'overflow de tout ancêtre défilant, ex. GenericWizard.vue dans une fenêtre).
  const { dropdownStyle } = useFloatingDropdown(containerRef, dropdownRef, isOpen);

  // --- Défilement virtuel ---
  const scrollTop = ref(0);
  function onScroll(e: Event) {
    scrollTop.value = (e.target as HTMLElement).scrollTop;
  }

  // --- Source filtrée par un champ frère (dynamicSource) ---
  const dynamicOptions = ref<DropdownOption[]>([]);
  let dynamicDebounce: ReturnType<typeof setTimeout> | null = null;

  async function refreshDynamicOptions() {
    if (!props.dynamicSource) return;
    const { resource, filterQueryParam, filterValue, recordIdQueryParam, recordId } = props.dynamicSource;
    if (!resource || filterValue === undefined || filterValue === null || filterValue === '') {
      dynamicOptions.value = options.currentValueOptions();
      return;
    }
    const filters: Record<string, unknown> = { [filterQueryParam]: filterValue };
    if (recordIdQueryParam !== undefined && recordId !== undefined && recordId !== null) {
      filters[recordIdQueryParam] = recordId;
    }
    try {
      const res = await fetchGenericList<{ id: number; display_name?: string; name?: string; code?: string }>(resource, 0, 50, undefined, filters);
      const fetched: DropdownOption[] = (res.items || []).map((item) => ({
        value: item.id,
        label: item.display_name || item.name || item.code || String(item.id),
      }));
      for (const fallback of options.currentValueOptions()) {
        if (!fetched.some(o => String(o.value) === String(fallback.value))) fetched.push(fallback);
      }
      dynamicOptions.value = fetched;
    } catch (e) {
      console.error(`Échec du chargement filtré de ${resource}`, e);
      dynamicOptions.value = options.currentValueOptions();
    }
  }

  watch(() => props.dynamicSource?.filterValue, () => {
    if (!props.dynamicSource) return;
    if (dynamicDebounce) clearTimeout(dynamicDebounce);
    dynamicDebounce = setTimeout(refreshDynamicOptions, 300);
  });

  onMounted(() => {
    if (props.dynamicSource) refreshDynamicOptions();
  });

  // --- Relation : choix cherchés au serveur, création, « Rechercher plus… » ---
  const relationApi = useRelationAutocomplete(() => props.relation);

  // Choix cherchés au serveur (`name_search`, audit FRONT-1) pour une relation sans liste fournie : à
  // l'ouverture, puis à la frappe. Jamais pour une source filtrée (dynamicSource), qui a sa propre
  // requête, ni en lecture seule.
  const isRemote = computed(() => !!props.relation?.remote && !props.dynamicSource);
  const remote = useRemoteRelationOptions({
    relation: () => props.relation,
    enabled: () => isRemote.value && !props.disabled,
    isOpen: () => isOpen.value,
    query,
    excluded: options.excluded,
    extraFields: () => (props.avatarField ? relationApi.publishedFields([thumbnailVersionKey(props.avatarField)]) : []),
  });
  const remoteLoading = computed(() => isRemote.value && remote.loading.value);

  // Source active des options : les choix cherchés au serveur, la source filtrée, sinon la liste fournie.
  const activeOptions = computed<DropdownOption[]>(() => {
    if (isRemote.value) return remote.options.value;
    return props.dynamicSource ? dynamicOptions.value : props.options;
  });

  // Filtrage des options (casse et accents ignorés) ; pour une relation, sans les valeurs déjà
  // choisies et 8 résultats au plus, le reste par « Rechercher plus… ». Choix cherchés au serveur :
  // déjà filtrés par la saisie (aucun second filtre ici).
  const filtered = computed(() => filterRelationOptions(
    activeOptions.value,
    !isRemote.value && (isOpen.value || !options.filterOnlyWhenOpen) ? query() : '',
    props.relation ? new Set((options.excluded?.() || []).map(String)) : new Set(),
    props.relation ? MAX_RESULTS : Infinity,
  ));
  const filteredOptions = computed(() => filtered.value.items);

  const visibleOptions = computed(() => {
    const start = Math.max(0, Math.floor(scrollTop.value / ITEM_HEIGHT) - 2);
    const end = Math.min(filteredOptions.value.length, start + Math.ceil(220 / ITEM_HEIGHT) + 4);
    return filteredOptions.value.slice(start, end).map((opt, i) => ({ ...opt, index: start + i }));
  });

  // Entrées de pied (§ 3.1) : des options comme les autres pour le clavier (flèches, Entrée).
  const actionEntries = computed<{ kind: DropdownActionKind; label: string }[]>(() => {
    if (!props.relation) return [];
    const typed = query().trim();
    const entries: { kind: DropdownActionKind; label: string }[] = [];
    const moreOnServer = isRemote.value && (remote.hasMore.value || !!typed);
    const moreInMemory = !isRemote.value && (filtered.value.total > filteredOptions.value.length || (!!options.searchMoreOnQuery && !!typed));
    if (activeOptions.value.length > 0 || moreOnServer || moreInMemory) {
      entries.push({ kind: 'search-more', label: $gettext('Rechercher plus…') });
    }
    if (relationApi.canQuickCreate(typed)) entries.push({ kind: 'quick-create', label: $gettext('Créer « %{name} »', { name: typed }) });
    if (relationApi.canCreateEdit.value) entries.push({ kind: 'create-edit', label: $gettext('Créer et modifier…') });
    return entries;
  });

  // --- « Rechercher plus… » ---
  const searchMoreOpen = ref(false);
  const searchMoreQuery = ref('');
  const searchMoreListConfig = ref<ListConfig | undefined>(undefined);
  // La fenêtre « Rechercher plus… » rend le focus au champ en se fermant : ce retour ne doit pas
  // rouvrir la liste.
  let skipOpenOnFocus = false;

  function closeSearchMore() {
    skipOpenOnFocus = true;
    // Le focus revient tout de suite ; passé ce délai, un focus normal rouvre de nouveau la liste.
    setTimeout(() => { skipOpenOnFocus = false; }, 300);
    searchMoreOpen.value = false;
  }

  async function runAction(kind: DropdownActionKind) {
    const typed = query().trim();
    closeDropdown();
    if (kind === 'search-more') {
      searchMoreQuery.value = typed;
      searchMoreListConfig.value = await relationApi.screenListConfig();
      searchMoreOpen.value = true;
      return;
    }
    const created = kind === 'quick-create' ? await relationApi.quickCreate(typed) : await relationApi.createAndEdit(typed);
    if (created) options.onCreated(created);
    options.afterCreate?.();
  }

  // Création demandée depuis la fenêtre « Rechercher plus… ».
  async function onSearchMoreCreate(search: string) {
    closeSearchMore();
    const created = await relationApi.createAndEdit(search);
    if (created) options.onCreated(created);
  }

  // --- Ouverture, fermeture, clavier ---
  // Réinitialiser l'index en surbrillance lors du filtrage
  watch(filteredOptions, () => {
    highlightedIndex.value = 0;
  });

  function handleFocus(event: FocusEvent) {
    if (props.disabled) return;
    if (skipOpenOnFocus) {
      skipOpenOnFocus = false;
      return;
    }
    // Focus posé par l'ouverture d'une fenêtre (useDialogFocus.ts) : la liste reste repliée.
    const input = event.target as HTMLElement | null;
    if (input?.dataset?.focusSilent) {
      delete input.dataset.focusSilent;
      return;
    }
    isOpen.value = true;
    // La valeur reste affichée et son texte est sélectionné : la frappe la remplace (§ 3.2).
    if (options.selectTextOnFocus) (event.target as HTMLInputElement | null)?.select?.();
    highlightedIndex.value = 0;
  }

  function closeDropdown() {
    isOpen.value = false;
    options.resetQuery();
  }

  /** Échap ferme la liste si elle est ouverte ; sinon il remonte (pour fermer une fenêtre). */
  function onEscape(event: KeyboardEvent) {
    if (!isOpen.value) return;
    event.preventDefault();
    closeDropdown();
  }

  function selectHighlighted() {
    if (!isOpen.value) {
      isOpen.value = true;
      return;
    }
    const index = highlightedIndex.value;
    const count = filteredOptions.value.length;
    if (index >= 0 && index < count) {
      options.onChoose(filteredOptions.value[index]);
    } else if (index >= count && actionEntries.value[index - count]) {
      void runAction(actionEntries.value[index - count].kind);
    }
  }

  function navigateOptions(direction: number) {
    if (!isOpen.value) {
      isOpen.value = true;
      highlightedIndex.value = 0;
      return;
    }
    const count = filteredOptions.value.length + actionEntries.value.length;
    if (count === 0) return;
    highlightedIndex.value = (highlightedIndex.value + direction + count) % count;
    // Défilement pour garder l'option en surbrillance visible
    if (dropdownRef.value && highlightedIndex.value < filteredOptions.value.length) {
      const el = dropdownRef.value;
      const top = highlightedIndex.value * ITEM_HEIGHT;
      const bottom = top + ITEM_HEIGHT;
      if (top < el.scrollTop) {
        el.scrollTop = top;
      } else if (bottom > el.scrollTop + el.clientHeight) {
        el.scrollTop = bottom - el.clientHeight;
      }
    }
  }

  // Clic à l'extérieur pour fermer — la liste étant téléportée hors du conteneur, un clic dedans doit
  // aussi compter comme "à l'intérieur" malgré sa position dans le DOM, sans quoi elle se refermerait
  // avant que le choix (mousedown) n'ait eu l'occasion d'agir.
  function handleClickOutside(e: MouseEvent) {
    const target = e.target as Node;
    const insideContainer = containerRef.value?.contains(target);
    const insideDropdown = dropdownRef.value?.contains(target);
    if (!insideContainer && !insideDropdown) closeDropdown();
  }

  // Écouteur posé en phase de CAPTURE (3e argument `true`) : le conteneur de ce widget, comme celui de
  // tout widget voisin (ex. une autre colonne éditable de la même ligne), stoppe volontairement la
  // propagation de ses propres clics (nécessaire pour ne pas resélectionner la ligne en édition en
  // ligne) — un écouteur en phase bubble ne verrait donc jamais un clic commencé dans un widget voisin,
  // laissant cette liste ouverte indéfiniment. La capture s'exécute avant tout stopPropagation().
  onMounted(() => document.addEventListener('click', handleClickOutside, true));
  onUnmounted(() => document.removeEventListener('click', handleClickOutside, true));

  return {
    isOpen, listboxId, searchQuery, highlightedIndex, containerRef, dropdownRef, dropdownStyle,
    itemHeight: ITEM_HEIGHT, scrollTop, onScroll, visibleOptions,
    relationApi, isRemote, remoteLoading, activeOptions, filteredOptions, actionEntries,
    searchMoreOpen, searchMoreQuery, searchMoreListConfig, closeSearchMore, runAction, onSearchMoreCreate,
    handleFocus, closeDropdown, onEscape, selectHighlighted, navigateOptions,
  };
}
