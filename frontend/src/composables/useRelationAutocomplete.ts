// Autocomplétion commune au many2one (SearchableSelect) et au many2many (SearchableMultiSelect,
// Many2ManyOrderedList) — voir architecture.md § 31.E et specs/archive/audit_design_rgaa.md § 3.1 :
// recherche dans les options déjà en cache, sans tenir compte des accents ni de la casse, 8
// résultats au plus, puis « Rechercher plus… », « Créer « xxx » » et « Créer et modifier… », avec
// les options de masquage d'Odoo et les droits de l'utilisateur. Sans `relation` (liste fermée de
// valeurs fixes), rien de tout cela : le widget reste un simple choix dans sa liste.
import { computed, inject, ref, watch, type Ref } from 'vue';
import { createGenericItem } from '../services/api';
import { FULL_ACCESS, fetchResourceAccess, type ResourceAccess } from '../services/access';
import { fetchDisplayName } from '../services/displayNames';
import { loadScreens, screenForResource, screenUrl } from '../services/screens';
import { getAppHost } from '../modules/registry';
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
  defaults?: Record<string, any>;
  /** Enregistrements permis par le `domain` du champ : « Rechercher plus… » n'en montre pas
   *  d'autres. Absent : pas de domaine. */
  allowedIds?: any[];
}

export interface RelationOption {
  value: any;
  label: string;
  rawData?: any;
}

/** Nombre de propositions de la liste ; au-delà, « Rechercher plus… ». */
export const MAX_RESULTS = 8;

/** Options dont le libellé contient la saisie (casse et accents ignorés), hors valeurs exclues. */
export function filterRelationOptions<T extends { value: any; label: string }>(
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
export function quickCreateFieldOf(spec: any, resource: string): string | null {
  const schema = spec?.components?.schemas?.[`${resource}_CreatePayload`];
  if (!schema?.properties) return null;
  const required = new Set<string>(schema.required || []);
  for (const [key, prop] of Object.entries<any>(schema.properties)) {
    if (prop?.required_field === true) required.add(key);
  }
  const keys = [...required].filter((key) => !('default' in (schema.properties[key] || {})));
  if (keys.length !== 1) return null;
  const prop = schema.properties[keys[0]] || {};
  const type = prop.type || (prop.anyOf || []).find((o: any) => o.type && o.type !== 'null')?.type;
  return type === 'string' && !prop.resource && !prop.ui_type ? keys[0] : null;
}

function host() {
  try {
    return getAppHost();
  } catch {
    return null;
  }
}

export function useRelationAutocomplete(relation: () => RelationConfig | undefined) {
  const spec = inject<Ref<any>>('openApiSpec', ref(null));
  const access = ref<ResourceAccess>(FULL_ACCESS);

  watch(() => relation()?.resource, async (resource) => {
    access.value = FULL_ACCESS;
    if (!resource) return;
    const result = await fetchResourceAccess(resource);
    if (relation()?.resource === resource) access.value = result;
  }, { immediate: true });

  const params = computed<RelationWidgetParams>(() => relation()?.params || {});
  const isRelation = computed(() => !!relation()?.resource);
  const quickCreateField = computed(() => (isRelation.value ? quickCreateFieldOf(spec.value, relation()!.resource) : null));
  const canCreate = computed(() => isRelation.value && access.value.create && !params.value.noCreate);
  const canCreateEdit = computed(() => canCreate.value && !params.value.noCreateEdit);
  const canOpen = computed(() => isRelation.value && access.value.read && !params.value.noOpen);

  function canQuickCreate(query: string): boolean {
    return canCreate.value && !params.value.noQuickCreate && !!quickCreateField.value && query.trim() !== '';
  }

  // Libellés connus hors des options : créations de la session (avant que le cache ne se
  // rafraîchisse) et valeurs hors liste résolues par le serveur.
  const knownLabels = ref<Record<string, string>>({});

  function notifyMutated(resource: string) {
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resource } }));
  }

  /** « Créer « xxx » » : crée l'enregistrement par son seul libellé. */
  async function quickCreate(label: string): Promise<RelationOption | null> {
    const resource = relation()?.resource;
    const field = quickCreateField.value;
    if (!resource || !field) return null;
    try {
      const created = await createGenericItem(resource, { ...(relation()?.defaults || {}), [field]: label.trim() });
      const option = { value: created.id, label: created.display_name || label.trim(), rawData: created };
      knownLabels.value = { ...knownLabels.value, [String(option.value)]: option.label };
      notifyMutated(resource);
      return option;
    } catch (e: any) {
      host()?.notify('error', e?.message || $gettext("Échec de l'enregistrement."));
      return null;
    }
  }

  /** Champ prérempli par « Créer et modifier… » : celui de la création rapide, sinon `name`. */
  const prefillField = computed(() => {
    if (quickCreateField.value) return quickCreateField.value;
    const props = spec.value?.components?.schemas?.[`${relation()?.resource}_CreatePayload`]?.properties;
    return props?.name ? 'name' : null;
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
    const option = { value: created.id, label: created.display_name || created.name || String(created.id), rawData: created };
    knownLabels.value = { ...knownLabels.value, [String(option.value)]: option.label };
    return option;
  }

  /** Ouvre la fiche liée : en fenêtre (défaut) ou sur l'écran de la ressource (`openTarget: 'current'`). */
  async function openRecord(id: any): Promise<void> {
    const resource = relation()?.resource;
    const appHost = host();
    if (!resource || !appHost || id === null || id === undefined) return;
    if (params.value.openTarget === 'current') {
      const screen = screenForResource(await loadScreens(), resource);
      if (screen) {
        appHost.navigate(screenUrl(screen, { ids: [id] }));
        return;
      }
    }
    const saved = await appHost.openRecordForm(resource, { id, readOnly: !access.value.write });
    if (saved?.id !== undefined) {
      knownLabels.value = { ...knownLabels.value, [String(saved.id)]: saved.display_name || saved.name || String(saved.id) };
    }
  }

  /** listConfig de l'écran de la ressource, pour « Rechercher plus… » (mêmes colonnes). */
  async function screenListConfig(): Promise<Record<string, any> | undefined> {
    const resource = relation()?.resource;
    if (!resource) return undefined;
    try {
      const screen = screenForResource(await loadScreens(), resource);
      return screen?.panels?.find((p: any) => p?.resourceKey === resource && p.listConfig)?.listConfig;
    } catch {
      return undefined;
    }
  }

  // Valeurs hors liste : leur libellé est demandé au serveur, après un court délai pour laisser
  // aux options le temps d'arriver (sans quoi chaque ouverture de fiche interrogerait le serveur
  // pour toutes ses relations).
  let resolveTimer: ReturnType<typeof setTimeout> | null = null;
  function resolveMissingLabels(ids: any[], options: { value: any }[]) {
    const resource = relation()?.resource;
    if (resolveTimer) clearTimeout(resolveTimer);
    if (!resource) return;
    const known = new Set(options.map((o) => String(o.value)));
    const missing = ids.filter((id) => id !== null && id !== undefined && id !== '' && !known.has(String(id)) && !(String(id) in knownLabels.value));
    if (!missing.length) return;
    resolveTimer = setTimeout(async () => {
      const labels = await Promise.all(missing.map((id) => fetchDisplayName(resource, id)));
      const next = { ...knownLabels.value };
      missing.forEach((id, i) => { next[String(id)] = labels[i]; });
      knownLabels.value = next;
    }, 400);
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
    resolveMissingLabels,
  };
}
