// Filtres de la liste générique (arbre ET/OU façon Odoo, voir GenericListFilterPicker.vue /
// utils/domain.ts ; architecture.md § 15.AY) — combine : (a) les filtres prédéfinis de ce panneau
// (listConfig.predefinedFilters, statiques), (b) les CustomFilter propres/partagés persistés (modèle
// backend, chargés par ressource), (c) un éventuel filtre construit dans la popin mais
// volontairement non enregistré ("filtre personnalisé actif"). (a)+(b) cochés se combinent en OU
// entre eux, puis en ET avec (c) — même hiérarchie que la barre de recherche Odoo (facettes cochées =
// OU, combinées en ET avec le champ de recherche libre). Sorti de GenericList.vue (audit
// d'architecture GEN-1, étape 3) sans changement de comportement.
import { computed, inject, ref, type ComputedRef } from 'vue';
import * as api from '../../services/api';
import { $gettext } from '../../i18n';
import { errorMessage } from '../../services/apiError';
import { andDomain, orDomain } from '../../composables/listData';
import type { DomainNode } from '../../utils/domain';
import type { CustomFilterRecord, ListConfig, ResolveResourceFields } from './listTypes';

export interface ListFiltersSource {
  title: string;
  listConfig?: ListConfig;
}

export function useListFilters(props: ListFiltersSource, isServerList: ComputedRef<boolean>) {
  const customFilters = ref<CustomFilterRecord[]>([]);
  const activePredefinedNames = ref<Set<string>>(new Set());
  const activeCustomIds = ref<Set<number>>(new Set());
  const adhocCustomDomain = ref<DomainNode>([]);
  const showCustomFilterModal = ref(false);
  // Champs d'une autre ressource (composables/useListFormScreen.ts::getFormFieldsConfig) : sous-filtre
  // d'un `any` sur une liste multiple (« correspond à »). Proposé seulement pour une liste servie par
  // le serveur, qui l'évalue (le navigateur n'évalue plus que des conditions simples, sur des lignes
  // en mémoire) ; absent hors de l'application (tests, aperçus).
  const injectedResolveResourceFields = inject<ResolveResourceFields | null>('resolveResourceFields', null);
  const resolveResourceFields = computed<ResolveResourceFields | null>(() => (isServerList.value ? injectedResolveResourceFields : null));

  // Colonne dont l'entonnoir a ouvert la popin (null : bouton « Filtre personnalisé… »).
  const customFilterAppendField = ref<string | null>(null);

  function openCustomFilterModal(fieldKey: string | null) {
    customFilterAppendField.value = fieldKey;
    showCustomFilterModal.value = true;
  }

  const hasAppliedAutoFilters = ref(false);
  // Filtres enregistrés lus (et appliqués s'ils s'appliquent d'office) : une liste servie par le
  // serveur attend ce moment pour sa première requête — sans quoi elle chargerait une page sans le
  // filtre automatique, aussitôt remplacée.
  const filtersReady = ref(false);

  function togglePredefinedFilter(name: string) {
    const next = new Set(activePredefinedNames.value);
    if (next.has(name)) next.delete(name); else next.add(name);
    activePredefinedNames.value = next;
  }

  function toggleCustomFilter(id: number) {
    const next = new Set(activeCustomIds.value);
    if (next.has(id)) next.delete(id); else next.add(id);
    activeCustomIds.value = next;
  }

  async function deleteCustomFilter(id: number) {
    try {
      await api.deleteGenericItem('custom_filters', id);
      customFilters.value = customFilters.value.filter(f => f.id !== id);
      const next = new Set(activeCustomIds.value);
      next.delete(id);
      activeCustomIds.value = next;
    } catch (e) {
      alert(errorMessage(e, $gettext('Échec de la suppression du filtre.')));
    }
  }

  function onCustomFilterApplied(domain: DomainNode) {
    adhocCustomDomain.value = domain;
  }

  function onCustomFilterSaved(record: CustomFilterRecord) {
    customFilters.value = [...customFilters.value, record];
    // Le filtre enregistré devient LE filtre actif (coché), à la place du domaine ad hoc qui vient
    // de produire le même résultat — sans ça, le widget afficherait deux indicateurs redondants
    // ("Ma classe test" ET "Filtre personnalisé actif") pour un seul et même domaine.
    activeCustomIds.value = new Set([...activeCustomIds.value, record.id]);
    adhocCustomDomain.value = [];
  }

  // Facettes cochées par groupe (`predefinedFilters[].group`, séparateurs de filtres d'Odoo) : OU
  // dans un groupe, ET entre groupes. Le groupe commun ('') réunit les filtres prédéfinis sans
  // groupe et les filtres personnalisés enregistrés.
  const activeDomain = computed<DomainNode>(() => {
    const groups = new Map<string, DomainNode[]>([['', []]]);
    const orTerms = groups.get('')!;
    for (const f of props.listConfig?.predefinedFilters || []) {
      if (!activePredefinedNames.value.has(f.name)) continue;
      const key = f.group || '';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(f.domain);
    }
    for (const f of customFilters.value) {
      if (activeCustomIds.value.has(f.id) && f.domain) {
        try {
          orTerms.push(JSON.parse(f.domain));
        } catch {
          // Domaine corrompu en base : ignoré plutôt que de faire planter le filtrage de toute la liste.
        }
      }
    }
    // Facettes de chaque groupe en OU (chacune ramenée à une expression), groupes en ET, puis en ET
    // avec le filtre personnalisé.
    return andDomain(...[...groups.values()].map((terms) => orDomain(...terms)), adhocCustomDomain.value);
  });

  // Filtres retirés d'un coup (message d'un filtre que le serveur refuse) : rien n'est supprimé des
  // filtres enregistrés, ils sont seulement décochés.
  function clearFilters() {
    activePredefinedNames.value = new Set();
    activeCustomIds.value = new Set();
    adhocCustomDomain.value = [];
  }

  // Facettes et filtre de l'adresse au changement de ressource (useListUrlState.ts) : rien de coché,
  // le domaine restauré comme filtre personnalisé.
  function resetFilters(restoredDomain: DomainNode) {
    activePredefinedNames.value = new Set();
    activeCustomIds.value = new Set();
    adhocCustomDomain.value = restoredDomain;
  }

  // Filtres personnalisés (custom_filters) de la ressource, puis application automatique
  // (CustomFilter.is_auto_apply) — seulement si l'adresse n'a restauré aucun domaine ET que rien n'est
  // déjà actif : l'adresse prime toujours sur l'auto-application.
  async function loadCustomFilters(resourceKey: string, urlProvidedDomain: boolean) {
    customFilters.value = [];
    hasAppliedAutoFilters.value = false;
    filtersReady.value = false;
    if (!resourceKey) {
      filtersReady.value = true;
      return;
    }
    try {
      const { items } = await api.fetchAllGenericItems('custom_filters', undefined, { resource: resourceKey });
      customFilters.value = items as CustomFilterRecord[];
    } catch {
      customFilters.value = [];
    }
    if (!urlProvidedDomain && !hasAppliedAutoFilters.value && activePredefinedNames.value.size === 0 && activeCustomIds.value.size === 0) {
      hasAppliedAutoFilters.value = true;
      const autoIds = customFilters.value.filter(f => f.is_auto_apply).map(f => f.id);
      if (autoIds.length) activeCustomIds.value = new Set(autoIds);
    }
    if (props.title === resourceKey) filtersReady.value = true;
  }

  return {
    customFilters, activePredefinedNames, activeCustomIds, adhocCustomDomain, showCustomFilterModal,
    resolveResourceFields, customFilterAppendField, openCustomFilterModal, filtersReady,
    togglePredefinedFilter, toggleCustomFilter, deleteCustomFilter, onCustomFilterApplied, onCustomFilterSaved,
    activeDomain, clearFilters, resetFilters, loadCustomFilters,
  };
}

export type ListFilters = ReturnType<typeof useListFilters>;
