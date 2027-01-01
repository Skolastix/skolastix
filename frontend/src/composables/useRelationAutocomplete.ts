// Autocomplétion commune au many2one (SearchableSelect) et au many2many (SearchableMultiSelect,
// Many2ManyOrderedList) — voir architecture.md § 31.E et specs/archive/audit_design_rgaa.md § 3.1 :
// 8 résultats au plus, puis « Rechercher plus… », « Créer « xxx » » et « Créer et modifier… », avec
// les options de masquage d'Odoo et les droits de l'utilisateur. Sans `relation` (liste fermée de
// valeurs fixes), rien de tout cela : le widget reste un simple choix dans sa liste.
//
// Les choix d'une relation sont cherchés au serveur (`name_search`, audit FRONT-1, architecture.md
// § 15.AS) : à l'ouverture de la liste, puis à la frappe après une courte pause
// (`useRemoteRelationOptions`). Une liste d'options fournie par l'appelant (valeurs fixes, listes
// d'un module) reste filtrée sur place, casse et accents ignorés.
import { computed, onBeforeUnmount, ref, shallowRef, watch, watchEffect } from 'vue';
import { createGenericItem } from '../services/api';
import { errorMessage } from '../services/apiError';
import { nameSearch, relatedRecord, requestRelatedRecords } from '../services/relatedRecords';
import { schemaOf, useResourceSchema, jsonTypeOf, type OpenApiSpec } from '../services/resourceSchema';
import type { DomainNode } from '../utils/domain';
import type { ListConfig } from '../types/ui';
import { FULL_ACCESS, fetchResourceAccess, type ResourceAccess } from '../services/access';
import { loadScreens, screenForResource, screenUrl } from '../services/screens';
import { getAppHost } from '../modules/registry';
import { isRecord } from '../utils/records';
import { normalizeForSearch } from '../utils/searchText';
import { $gettext } from '../i18n';

/** Options d'un widget de relation (`widgetParams` dans ui.json), sur le modèle d'Odoo. */
export interface RelationWidgetParams {
  /** Masque « Créer « xxx » » (Odoo : no_quick_create). */
  noQuickCreate?: boolean;
  /** Masque « Créer et modifier… » (Odoo : no_create_edit). */
  noCreateEdit?: boolean;
  /** Masque toute création, y compris « Créer… » de « Rechercher plus… » (Odoo : no_create). */
  noCreate?: boolean;
  /** Masque le bouton d'ouverture de la fiche liée (Odoo : no_open). */
  noOpen?: boolean;
  /** Où s'ouvre la fiche liée : `new` (défaut), une fenêtre au-dessus de la fiche ; `current`,
   *  l'écran de la ressource (valeurs reprises de l'attribut `target` des actions d'Odoo). */
  openTarget?: 'new' | 'current';
  /** many2many : un clic sur une étiquette ouvre la fiche liée. */
  openOnClick?: boolean;
}

export interface RelationConfig {
  resource: string;
  params?: RelationWidgetParams;
  /** Libellé du champ : titre de la fenêtre « Rechercher plus… ». */
  label?: string;
  /** Valeurs d'une création (« Créer « xxx » », « Créer et modifier… ») : le `context` d'Odoo
   *  (`default_<champ>`), déjà résolu pour la fiche (utils/fieldExpressions.ts::contextDefaults). */
  defaults?: Record<string, unknown>;
  /** Enregistrements permis par le `domain` du champ : « Rechercher plus… » n'en montre pas
   *  d'autres. Absent : pas de domaine. */
  allowedIds?: number[];
  /** Nom des valeurs de la fiche ou de la ligne, lu dans `relation_names`
   *  (utils/relationNames.ts), par identifiant : le libellé d'une valeur absente des options. */
  labels?: Record<string, string>;
  /** Choix cherchés au serveur (`name_search`) plutôt que dans une liste fournie : posé par le
   *  registre des widgets pour toute relation sans options fixes. */
  remote?: boolean;
  /** Domaine du champ, déjà résolu : restreint la recherche et « Rechercher plus… ». */
  domain?: DomainNode | null;
}

export interface RelationOption {
  // Identifiant de l'enregistrement lié, ou valeur d'une liste fixe.
  value: unknown;
  label: string;
  // Enregistrement lu avec le choix (vignette, couleur…).
  rawData?: unknown;
}

/** Nom d'un enregistrement rendu par une fiche en fenêtre : son nom affiché, sinon son identifiant. */
function savedRecordName(record: Record<string, unknown>): string {
  return String(record.display_name || record.name || record.id);
}

/** Nombre de propositions de la liste ; au-delà, « Rechercher plus… ». */
export const MAX_RESULTS = 8;

/** Options dont le libellé contient la saisie (casse et accents ignorés), hors valeurs exclues. */
export function filterRelationOptions<T extends { value: unknown; label: string }>(
  options: T[],
  query: string,
  excluded: Set<string> = new Set(),
  limit: number = Infinity,
): { items: T[]; total: number } {
  const q = normalizeForSearch(query);
  const matching = options.filter((o) => !excluded.has(String(o.value)) && (!q || normalizeForSearch(o.label).includes(q)));
  return { items: matching.slice(0, limit), total: matching.length };
}

/**
 * Champ à remplir par la création rapide : le seul champ obligatoire sans valeur par défaut du
 * modèle cible, s'il est de type texte (comme le `name_create` d'Odoo). null sinon : la création
 * passe alors par « Créer et modifier… ».
 */
export function quickCreateFieldOf(spec: OpenApiSpec | null | undefined, resource: string): string | null {
  const schema = schemaOf(spec, resource);
  const properties = schema?.properties;
  if (!properties) return null;
  const required = new Set<string>(schema.required || []);
  for (const [key, prop] of Object.entries(properties)) {
    if (prop?.required_field === true) required.add(key);
  }
  const keys = [...required].filter((key) => !('default' in (properties[key] || {})));
  if (keys.length !== 1) return null;
  const prop = properties[keys[0]] || {};
  return jsonTypeOf(prop).type === 'string' && !prop.resource && !prop.ui_type ? keys[0] : null;
}

function host() {
  try {
    return getAppHost();
  } catch {
    return null;
  }
}

export function useRelationAutocomplete(relation: () => RelationConfig | undefined) {
  const resourceSchema = useResourceSchema();
  const access = ref<ResourceAccess>(FULL_ACCESS);

  watch(() => relation()?.resource, async (resource) => {
    access.value = FULL_ACCESS;
    if (!resource) return;
    const result = await fetchResourceAccess(resource);
    if (relation()?.resource === resource) access.value = result;
  }, { immediate: true });

  const params = computed<RelationWidgetParams>(() => relation()?.params || {});
  const isRelation = computed(() => !!relation()?.resource);
  const quickCreateField = computed(() => (isRelation.value ? quickCreateFieldOf(resourceSchema.spec.value, relation()!.resource) : null));
  const canCreate = computed(() => isRelation.value && access.value.create && !params.value.noCreate);
  const canCreateEdit = computed(() => canCreate.value && !params.value.noCreateEdit);
  const canOpen = computed(() => isRelation.value && access.value.read && !params.value.noOpen);

  function canQuickCreate(query: string): boolean {
    return canCreate.value && !params.value.noQuickCreate && !!quickCreateField.value && query.trim() !== '';
  }

  // Libellés connus hors des options : créations et choix de la session (avant que le cache ne
  // se rafraîchisse). Les valeurs déjà enregistrées ont leur nom dans la ligne (`labels`).
  const knownLabels = ref<Record<string, string>>({});

  /** Libellé d'une valeur absente des options : choisie pendant la session, sinon le nom lu dans
   *  la ligne, sinon le nom lu par identifiant (`ensureValues`) ; undefined si personne ne le
   *  connaît (encore). */
  function labelOf(id: unknown): string | undefined {
    if (id === null || id === undefined || id === '') return undefined;
    return knownLabels.value[String(id)] ?? relation()?.labels?.[String(id)]
      ?? relatedRecord(relation()?.resource, id)?.display_name;
  }

  /**
   * Lit par identifiant (en lot, services/relatedRecords.ts) ce qu'il faut pour afficher les
   * valeurs `ids` : leur nom quand ni la ligne ni la session ne le donnent (brouillon d'assistant,
   * valeur par défaut, enregistrement créé ailleurs), et les champs `fields` (couleur d'une
   * étiquette, empreinte d'une vignette). Rien pour une valeur déjà connue.
   */
  function ensureValues(ids: readonly unknown[], fields: string[] = []): void {
    const resource = relation()?.resource;
    if (!resource) return;
    const unnamed = ids.filter((id) => id !== null && id !== undefined && id !== ''
      && knownLabels.value[String(id)] === undefined && relation()?.labels?.[String(id)] === undefined);
    if (unnamed.length) requestRelatedRecords(resource, unnamed);
    if (fields.length) requestRelatedRecords(resource, ids, fields);
  }

  /** Champs publiés par la ressource liée, parmi `fields` (une projection inconnue est refusée). */
  function publishedFields(fields: string[]): string[] {
    const properties = resourceSchema.listProperties(relation()?.resource);
    return fields.filter((field) => field in properties);
  }

  function notifyMutated(resource: string) {
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resource } }));
  }

  /** « Créer « xxx » » : crée l'enregistrement par son seul libellé. */
  async function quickCreate(label: string): Promise<RelationOption | null> {
    const resource = relation()?.resource;
    const field = quickCreateField.value;
    if (!resource || !field) return null;
    try {
      const created = await createGenericItem<{ id: number; display_name?: string }>(resource, { ...(relation()?.defaults || {}), [field]: label.trim() });
      const option = { value: created.id, label: created.display_name || label.trim(), rawData: created };
      knownLabels.value = { ...knownLabels.value, [String(option.value)]: option.label };
      notifyMutated(resource);
      return option;
    } catch (e: unknown) {
      host()?.notify('error', errorMessage(e, $gettext("Échec de l'enregistrement.")));
      return null;
    }
  }

  /** Champ prérempli par « Créer et modifier… » : celui de la création rapide, sinon `name`. */
  const prefillField = computed(() => {
    if (quickCreateField.value) return quickCreateField.value;
    return resourceSchema.property(relation()?.resource, 'name') ? 'name' : null;
  });

  /** « Créer et modifier… » / « Créer… » : formulaire de création en fenêtre, prérempli. */
  async function createAndEdit(label = ''): Promise<RelationOption | null> {
    const resource = relation()?.resource;
    const appHost = host();
    if (!resource || !appHost) return null;
    const defaults = {
      ...(relation()?.defaults || {}),
      ...(prefillField.value && label.trim() ? { [prefillField.value]: label.trim() } : {}),
    };
    const created = await appHost.openRecordForm(resource, { defaults });
    if (!created?.id) return null;
    const option = { value: created.id, label: savedRecordName(created), rawData: created };
    knownLabels.value = { ...knownLabels.value, [String(option.value)]: option.label };
    return option;
  }

  /** Ouvre la fiche liée : en fenêtre (défaut) ou sur l'écran de la ressource (`openTarget: 'current'`). */
  async function openRecord(id: unknown): Promise<void> {
    const resource = relation()?.resource;
    const appHost = host();
    // Identifiant de l'enregistrement lié (nombre, ou texte d'une valeur lue dans l'URL).
    if (!resource || !appHost || (typeof id !== 'number' && typeof id !== 'string')) return;
    if (params.value.openTarget === 'current') {
      const screen = screenForResource(await loadScreens(), resource);
      if (screen) {
        appHost.navigate(screenUrl(screen, { ids: [id] }));
        return;
      }
    }
    const saved = await appHost.openRecordForm(resource, { id, readOnly: !access.value.write });
    if (saved?.id !== undefined) {
      knownLabels.value = { ...knownLabels.value, [String(saved.id)]: savedRecordName(saved) };
    }
  }

  /** listConfig de l'écran de la ressource, pour « Rechercher plus… » (mêmes colonnes). */
  async function screenListConfig(): Promise<ListConfig | undefined> {
    const resource = relation()?.resource;
    if (!resource) return undefined;
    try {
      const screen = screenForResource(await loadScreens(), resource);
      return screen?.panels?.find((p) => p?.resourceKey === resource && p.listConfig)?.listConfig;
    } catch {
      return undefined;
    }
  }

  return {
    access,
    params,
    isRelation,
    canCreate,
    canCreateEdit,
    canOpen,
    canQuickCreate,
    quickCreate,
    createAndEdit,
    openRecord,
    screenListConfig,
    knownLabels,
    labelOf,
    ensureValues,
    publishedFields,
  };
}

/** Pause de frappe avant de relancer la recherche (ms). */
export const SEARCH_DEBOUNCE_MS = 250;

/**
 * Choix d'une relation cherchés au serveur (`name_search`, audit FRONT-1) : à l'ouverture de la
 * liste (sans attendre), puis à chaque frappe après `SEARCH_DEBOUNCE_MS` ; la requête précédente
 * est annulée. `MAX_RESULTS + 1` demandés : le surplus dit qu'il y en a d'autres (« Rechercher
 * plus… »). Les valeurs `excluded` (déjà choisies d'un many2many, la fiche elle-même) et le domaine
 * du champ restreignent la recherche au serveur. Inactif tant que `enabled()` est faux : rien n'est
 * demandé pour une cellule qu'on ne fait que lire.
 */
export function useRemoteRelationOptions(params: {
  relation: () => RelationConfig | undefined;
  enabled: () => boolean;
  isOpen: () => boolean;
  query: () => string;
  excluded?: () => readonly unknown[];
  /** Champs lus en plus pour chaque choix (empreinte de vignette d'un avatar). */
  extraFields?: () => string[];
}) {
  const results = shallowRef<RelationOption[]>([]);
  const hasMore = ref(false);
  const loading = ref(false);
  let timer: ReturnType<typeof setTimeout> | null = null;
  let controller: AbortController | null = null;
  let lastKey: string | null = null;

  function domainFor(): DomainNode | null {
    const base = params.relation()?.domain || [];
    const excluded = (params.excluded?.() || []).filter((id) => id !== null && id !== undefined && id !== '');
    const extra: DomainNode = excluded.length ? [['id', 'not in', excluded]] : [];
    const domain = [...base, ...extra] as DomainNode;
    return domain.length ? domain : null;
  }

  async function run(resource: string, query: string, domain: DomainNode | null) {
    controller?.abort();
    controller = new AbortController();
    const signal = controller.signal;
    loading.value = true;
    try {
      const pairs = await nameSearch(resource, { query, limit: MAX_RESULTS + 1, domain, signal });
      if (signal.aborted) return;
      hasMore.value = pairs.length > MAX_RESULTS;
      results.value = pairs.slice(0, MAX_RESULTS).map(([value, label]) => ({ value, label }));
      const extra = params.extraFields?.() || [];
      if (extra.length && results.value.length) requestRelatedRecords(resource, results.value.map((o) => o.value), extra);
    } catch (error: unknown) {
      if (!isRecord(error) || error.name !== 'AbortError') console.error(`Recherche dans ${resource} impossible`, error);
    } finally {
      if (!signal.aborted) loading.value = false;
    }
  }

  watch(
    () => {
      const resource = params.relation()?.resource;
      if (!params.enabled() || !params.isOpen() || !resource) return null;
      return JSON.stringify([resource, params.query().trim(), domainFor()]);
    },
    (key, previous) => {
      if (timer) clearTimeout(timer);
      if (key === null) {
        lastKey = null;
        return;
      }
      if (key === lastKey) return;
      const [resource, query, domain] = JSON.parse(key) as [string, string, DomainNode | null];
      // À l'ouverture, tout de suite ; à la frappe, après une courte pause.
      const delay = previous === null || previous === undefined ? 0 : SEARCH_DEBOUNCE_MS;
      timer = setTimeout(() => {
        lastKey = key;
        void run(resource, query, domain);
      }, delay);
    },
    { immediate: true },
  );

  // Les choix, avec l'enregistrement lu en plus (vignette) quand il est là.
  const options = computed<RelationOption[]>(() => {
    const resource = params.relation()?.resource;
    if (!(params.extraFields?.() || []).length) return results.value;
    return results.value.map((option) => ({ ...option, rawData: relatedRecord(resource, option.value) }));
  });

  onBeforeUnmount(() => {
    if (timer) clearTimeout(timer);
    controller?.abort();
  });

  return { options, hasMore, loading };
}

/**
 * Lecture par identifiant des valeurs affichées d'une relation (services/relatedRecords.ts) :
 * nom manquant et champs `fields` (couleur, empreinte de vignette), en lot pour toute la page.
 */
export function useRelationValues(
  relationApi: ReturnType<typeof useRelationAutocomplete>,
  ids: () => readonly unknown[],
  fields: () => string[],
) {
  watchEffect(() => {
    if (!relationApi.isRelation.value) return;
    relationApi.ensureValues(ids(), relationApi.publishedFields(fields()));
  });
}
