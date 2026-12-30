// État de la liste générique dans l'adresse (architecture.md, « URLs profondes », § 15.AY) : au
// changement de ressource, restauration du domaine, du regroupement, du tri et de la page
// (initialListState), puis lecture des filtres enregistrés de la ressource ; ensuite, chaque
// changement est annoncé au parent (`list-state-change`), qui l'écrit dans l'adresse. Sorti de
// GenericList.vue (audit d'architecture GEN-1, étape 3) sans changement de comportement.
import { nextTick, ref, watch, type ComputedRef, type Ref } from 'vue';
import { groupBySpec, type GroupByLevel } from '../../composables/listData';
import type { DomainNode } from '../../utils/domain';
import { PAGINATION_ALL, PER_PAGE_OPTIONS } from './useListQuery';
import type { GenericListEmits, InitialListState, ListConfig } from './listTypes';

export interface ListUrlStateSource {
  title: string;
  listConfig?: ListConfig;
  initialListState?: InitialListState;
}

export interface ListUrlStateOptions {
  activeDomain: ComputedRef<DomainNode>;
  resetFilters: (restoredDomain: DomainNode) => void;
  loadCustomFilters: (resourceKey: string, urlProvidedDomain: boolean) => Promise<void>;
  internalGroupBy: Ref<GroupByLevel[]>;
  parseGroupBy: (entries: string[]) => GroupByLevel[];
  applyConfiguredGroupBy: () => void;
  isColumnSortable: (key: string) => boolean;
  sortBy: Ref<string | null>;
  sortDesc: Ref<boolean>;
  perPage: Ref<number>;
  currentPage: Ref<number>;
}

export function useListUrlState(props: ListUrlStateSource, emit: GenericListEmits, options: ListUrlStateOptions) {
  const { activeDomain, internalGroupBy, sortBy, sortDesc, perPage, currentPage } = options;

  // Empêche le watcher de remise à la page 1 (plus bas, sur activeDomain/perPage/internalGroupBy)
  // d'écraser la page restaurée pendant que le bloc ci-dessous assigne ces mêmes refs en une fois.
  const isApplyingInitialListState = ref(false);

  // Restauration depuis l'URL (composables/useListFormScreen.ts::urlListState, urlState.ts::UrlListState)
  // + chargement des CustomFilter de cette ressource — un seul watcher pour garantir que la
  // restauration (§1, synchrone) s'applique AVANT que l'auto-application des filtres (§2) ne décide
  // s'il reste quelque chose à faire, plutôt que deux watchers dont l'ordre d'exécution relatif ne
  // serait pas garanti.
  watch(() => props.title, async (resourceKey) => {
    // 1. Restauration depuis l'URL — contrairement à initialSelectedIds (qui doit attendre les lignes
    // pour valider les ids), domain/groupBy/sort/perPage/page ne dépendent d'aucune donnée chargée.
    isApplyingInitialListState.value = true;
    const restored = props.initialListState;
    options.resetFilters(restored?.domain && restored.domain.length ? restored.domain : []);
    // Sans regroupement dans l'URL, celui déclaré par l'écran (listConfig.groupBy).
    if (restored?.groupBy && restored.groupBy.length) {
      internalGroupBy.value = options.parseGroupBy(restored.groupBy);
    } else {
      options.applyConfiguredGroupBy();
    }
    // Un tri restauré sur une colonne non triable (URL ancienne ou écrite à la main) est ignoré, comme
    // l'ordre demandé sur une relation multiple chez Odoo.
    if (restored?.sort && options.isColumnSortable(restored.sort.key)) {
      sortBy.value = restored.sort.key;
      sortDesc.value = restored.sort.desc;
    } else {
      sortBy.value = null;
      sortDesc.value = false;
    }
    perPage.value = props.listConfig?.enableFrontEndPagination === false
      ? PAGINATION_ALL
      : (restored?.perPage && PER_PAGE_OPTIONS.includes(restored.perPage) ? restored.perPage : 30);
    currentPage.value = restored?.page && restored.page >= 1 ? restored.page : 1;
    emit('initial-list-state-applied');
    // Laisse le watcher de remise à la page 1 (déclenché par les assignations ci-dessus) s'exécuter et
    // se voir absorbé par le drapeau AVANT de le lever — sans ce tick, il s'exécuterait après coup
    // (watchers Vue par défaut asynchrones/`flush: 'pre'`) et écraserait silencieusement `page` restauré.
    await nextTick();
    isApplyingInitialListState.value = false;

    // 2. Filtres personnalisés (custom_filters) de cette ressource, et leur application automatique.
    await options.loadCustomFilters(resourceKey, !!(restored?.domain && restored.domain.length));
  }, { immediate: true });

  // Remise à la page 1 au changement de filtre, de taille de page ou de regroupement — activer,
  // désactiver ou modifier le regroupement change radicalement le dénominateur de pagination (pages de
  // groupes ou de lignes), sans quoi l'utilisateur peut atterrir sur une page vide hors bornes. Absorbé
  // pendant la restauration depuis l'URL (voir isApplyingInitialListState).
  watch([activeDomain, perPage, internalGroupBy], () => {
    if (isApplyingInitialListState.value) return;
    currentPage.value = 1;
  }, { deep: true });

  // Reflète domaine/regroupement/tri/pagination dans l'URL (composables/useListFormScreen.ts::onListStateChange,
  // services/urlState.ts) — même principe que selection-change pour les ids. PAS absorbé par
  // isApplyingInitialListState (contrairement au watcher ci-dessus) : l'émission doit au contraire
  // refléter l'état qui vient d'être restauré (ou remis à défaut pour une nouvelle ressource sans état
  // à restaurer) — Vue regroupe les assignations synchrones du bloc de restauration en un seul
  // déclenchement.
  watch([activeDomain, internalGroupBy, sortBy, sortDesc, perPage, currentPage], () => {
    emit('list-state-change', {
      domain: activeDomain.value,
      groupBy: internalGroupBy.value.map(groupBySpec),
      sort: sortBy.value ? { key: sortBy.value, desc: sortDesc.value } : null,
      perPage: perPage.value,
      page: currentPage.value,
    });
  }, { deep: true });
}
