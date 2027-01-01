// Actions de la liste générique (architecture.md § 22.D, § 15.AK, § 15.AY) : le menu « Actions » de
// la barre — actions groupées métier sur la sélection, rapports (section « Imprimer »), import et
// export (section « Importer / Exporter »), Dupliquer, puis Supprimer la sélection, à part et en
// rouge — et les actions par ligne (listConfig.rowActions). Les actions du modèle viennent du cache
// partagé avec la fiche et le tableau croisé (services/genericActions.ts). Sorti de GenericList.vue
// (audit d'architecture GEN-1, étape 3) sans changement de comportement.
import { computed, ref, type ComputedRef, type Ref } from 'vue';
import * as api from '../../services/api';
import { runReportAction } from '../../services/reportPrint';
import type { ModelAction } from '../../services/genericActions';
import { getAppHost } from '../../modules/registry';
import { loadScreens, screenForResource, screenUrl } from '../../services/screens';
import { isOpening, runOpening } from '../../services/openings';
import { $gettext, $ngettext } from '../../i18n';
import { useNotificationStore } from '../../stores/notifications';
import { errorMessage } from '../../services/apiError';
import { evaluateDomain } from '../../utils/domain';
import { selectionConditionMet } from '../../utils/fieldExpressions';
import type { DropdownMenuItem } from '../DropdownMenuButton.vue';
import type { RowAction } from '../genericListRowContext';
import type { GenericListEmits, ListConfig, ListItem } from './listTypes';

export interface ListActionsSource {
  title: string;
  listConfig?: ListConfig;
  rowActionHandler?: (action: RowAction, item: ListItem) => Promise<void>;
  bulkDelete?: boolean;
  duplicable?: boolean;
}

export interface ListActionsOptions {
  modelActions: ComputedRef<ModelAction[]>;
  selectedIds: Ref<Set<number | string>>;
  selectedRecords: ComputedRef<ListItem[]>;
  selectedRows: () => ListItem[];
  selectedNumericIds: () => number[];
  // Menu « Importer / Exporter » (useListDataExchange.ts), intégré au menu « Actions ».
  dataMenuLabel: ComputedRef<string>;
  dataMenuItems: ComputedRef<DropdownMenuItem[]>;
  canExport: () => boolean;
  onDataMenuSelect: (item: DropdownMenuItem) => Promise<void>;
}

// Actions groupées métier : `bulk_api` (méthode de classe, comme dans GenericPivot.vue, § 15.L) et
// `bulk_wizard` (assistant d'une autre ressource, ouvert sur la sélection, § 15.AK).
const BULK_ACTION_TYPES = new Set(['bulk_api', 'bulk_wizard']);

function notifyResourceMutated(resourceName: string) {
  window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resourceName } }));
}

export function useListActions(props: ListActionsSource, emit: GenericListEmits, options: ListActionsOptions) {
  const { modelActions, selectedIds } = options;
  const notificationStore = useNotificationStore();

  // Rapports disponibles pour cette ressource — plus de filtre sur `scope` (voir architecture.md
  // §22.D) : une action "report" est imprimable depuis n'importe quelle vue, seule la résolution des
  // ids (la sélection, sinon toute la liste accessible) est propre à la liste.
  const listActions = computed(() => modelActions.value.filter(action => action.type === 'report'));

  // Actions groupées métier, seulement sur une sélection, et si leur `condition` (évaluée sur le
  // tableau `records`, utils/fieldExpressions.ts — audit SEP-2) est vraie. Une action déclarée
  // `selection: "optional"` est aussi offerte sans sélection (liste vide comprise), appelée alors
  // avec `ids: []` (§ 15.AK).
  const bulkActions = computed(() => {
    const bulk = modelActions.value.filter(action => BULK_ACTION_TYPES.has(action.type ?? ''));
    if (!options.selectedRecords.value.length) return bulk.filter(action => action.selection === 'optional');
    return bulk.filter(action => selectionConditionMet(action.condition, options.selectedRecords.value));
  });

  // Dupliquer la sélection (voir architecture.md § 15.AM) : seulement si le parent la gère et que le
  // modèle le permet (prop `duplicable`, calculée par le contrôleur d'écran), sauf
  // listConfig.disableDuplicate.
  const canDuplicate = computed(() => !!props.duplicable && !props.listConfig?.disableDuplicate && selectedIds.value.size > 0);
  // Supprimer la sélection (voir architecture.md § 15.AJ) : seulement si le parent la gère et que
  // la suppression n'est pas désactivée (droits en lecture seule, listConfig.disableDelete).
  const canBulkDelete = computed(() => !!props.bulkDelete && !props.listConfig?.disableDelete && selectedIds.value.size > 0);

  const actionsMenuItems = computed<DropdownMenuItem[]>(() => {
    const items: DropdownMenuItem[] = [];
    const count = selectedIds.value.size;
    for (const action of bulkActions.value) {
      items.push({ id: `bulk:${action.id}`, label: action.label || action.name || '' });
    }
    // Rapports : la sélection si elle existe, sinon toute la liste accessible.
    const printSection = count ? `${$gettext('Imprimer')} (${count})` : $gettext('Imprimer');
    const printTitle = count
      ? $gettext('Imprimer uniquement les %{count} ligne(s) sélectionnée(s)', { count })
      : $gettext('Imprimer toute la liste (aucune ligne sélectionnée)');
    for (const action of listActions.value) {
      items.push({ id: `report:${action.id}`, label: action.label || action.name || '', section: printSection, title: printTitle });
    }
    // Export / import : même portée que l'impression pour l'export (sélection, sinon liste affichée).
    const dataSection = count && options.canExport() ? `${options.dataMenuLabel.value} (${count})` : options.dataMenuLabel.value;
    const exportTitle = count
      ? $gettext('Exporter uniquement les %{count} ligne(s) sélectionnée(s)', { count })
      : $gettext('Exporter toute la liste affichée (aucune ligne sélectionnée)');
    for (const item of options.dataMenuItems.value) {
      items.push({ ...item, id: `data:${item.id}`, section: dataSection, title: item.title || (item.id === 'import' ? undefined : exportTitle) });
    }
    // Dupliquer la sélection (§ 15.AM) : une seule requête, tout ou rien (contrôleur d'écran).
    if (canDuplicate.value) {
      items.push({
        id: 'duplicate',
        label: $ngettext('Dupliquer la ligne sélectionnée', 'Dupliquer les %{count} lignes sélectionnées', count, { count }),
        separated: true,
      });
    }
    // Supprimer la sélection (§ 15.AJ) : une seule requête, tout ou rien, après confirmation.
    if (canBulkDelete.value) {
      items.push({
        id: 'delete-many',
        label: $ngettext('Supprimer la ligne sélectionnée', 'Supprimer les %{count} lignes sélectionnées', count, { count }),
        danger: true,
        separated: true,
      });
    }
    return items;
  });

  const actionsMenuPending = ref(false);

  async function onActionsMenuSelect(item: DropdownMenuItem) {
    if (item.id === 'delete-many') {
      const items = options.selectedRows();
      if (items.length) emit('delete-many', items);
      return;
    }
    if (item.id === 'duplicate') {
      const items = options.selectedRows();
      if (items.length) emit('duplicate', items);
      return;
    }
    const separator = item.id.indexOf(':');
    const kind = item.id.slice(0, separator);
    const rest = item.id.slice(separator + 1);
    if (kind === 'data') {
      await options.onDataMenuSelect({ ...item, id: rest });
      return;
    }
    actionsMenuPending.value = true;
    try {
      if (kind === 'report') {
        const report = listActions.value.find(candidate => String(candidate.id) === rest);
        if (report) await runReportAction(report as Parameters<typeof runReportAction>[0], options.selectedNumericIds());
      } else if (kind === 'bulk') {
        const action = bulkActions.value.find(candidate => String(candidate.id) === rest);
        if (action) await runBulkAction(action);
      }
    } finally {
      actionsMenuPending.value = false;
    }
  }

  // `bulk_api` : même appel que GenericPivot.vue — `kwargs` (jamais `args`, collision avec
  // l'injection de `db`) et le nom de paramètre générique `ids` (§ 15.L).
  // `bulk_wizard` : ouvre l'assistant désigné par le même chemin qu'une feuille `action` du menu,
  // avec la sélection en contexte (`active_model`, `active_ids`, § 15.AK). Le rechargement viendra de
  // l'assistant lui-même (`resource:mutated` à sa dernière étape), pas d'ici : à ce stade rien n'a
  // encore changé, l'utilisateur peut annuler.
  async function runBulkAction(action: ModelAction) {
    if (action.type === 'bulk_wizard') {
      try {
        await getAppHost().triggerAction({
          resourceKey: action.resourceKey!,
          actionId: action.actionId!,
          context: { active_model: props.title, active_ids: options.selectedNumericIds() },
        });
      } catch (error) {
        notificationStore.showNotification('error', errorMessage(error, $gettext("Impossible d'ouvrir l'assistant.")));
      }
      return;
    }
    try {
      const result = await api.callClassMethod(props.title, String(action.id), { kwargs: { ids: options.selectedNumericIds() } });
      notifyResourceMutated(props.title);
      await openReturned(result);
    } catch (error) {
      notificationStore.showNotification('error', errorMessage(error, $gettext("Échec de l'action.")));
    }
  }

  // --- Actions par ligne (voir RowAction) : visibles selon leur domaine, exécutées par le parent s'il
  // le demande (liste intégrée), sinon sur l'enregistrement de la ligne. ---
  const rowActionPending = ref<string | null>(null);

  function rowActionsFor(item: ListItem): RowAction[] {
    const actions = props.listConfig?.rowActions || [];
    return actions.filter(action => !action.domain || evaluateDomain(item, action.domain));
  }

  // Une méthode peut renvoyer une ouverture (`{"open": {"resource", "ids" ou "domain"}}`, à la façon
  // d'une action d'Odoo) : l'écran de la ressource, filtré (services/openings.ts).
  async function openReturned(result: unknown) {
    const opening = (result as { open?: unknown } | null)?.open;
    if (isOpening(opening) && !(await runOpening(opening))) {
      notificationStore.showNotification('error', $gettext("Aucun écran ne montre ces éléments."));
    }
  }

  // `open` : ouvre l'enregistrement de la ligne, en fenêtre (`new`) ou sur l'écran de sa ressource
  // (`current`, à défaut d'écran : en fenêtre) — même chemin que l'ouverture d'une fiche depuis un
  // champ de relation (useRelationAutocomplete.ts::openRecord).
  async function openRowRecord(action: RowAction, item: ListItem) {
    const appHost = getAppHost();
    if (action.open === 'current') {
      const screen = screenForResource(await loadScreens(), props.title);
      if (screen) {
        appHost.navigate(screenUrl(screen, { ids: [item.id as number] }));
        return;
      }
    }
    // Fenêtre large : la fiche entière d'une ligne, pas un sélecteur (demande du 2026-12-31).
    await appHost.openRecordForm(props.title, { id: item.id as number, wide: true });
  }

  async function onRowAction(action: RowAction, item: ListItem) {
    if (rowActionPending.value) return;
    if (action.confirm && !window.confirm(action.confirm)) return;
    rowActionPending.value = `${action.id}:${item.id}`;
    try {
      if (action.open) {
        await openRowRecord(action, item);
      } else if (props.rowActionHandler) {
        await props.rowActionHandler(action, item);
      } else {
        const result = await api.callInstanceMethod(props.title, item.id, action.method as string);
        notifyResourceMutated(props.title);
        await openReturned(result);
      }
    } catch (error) {
      notificationStore.showNotification('error', errorMessage(error, $gettext("Échec de l'action.")));
    } finally {
      rowActionPending.value = null;
    }
  }

  function isRowActionPending(action: RowAction, item: ListItem): boolean {
    return rowActionPending.value === `${action.id}:${item.id}`;
  }

  return { actionsMenuItems, actionsMenuPending, onActionsMenuSelect, rowActionsFor, onRowAction, isRowActionPending };
}
