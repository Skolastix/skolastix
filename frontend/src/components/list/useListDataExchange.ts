// Import, export et copier-coller de la liste générique (menu « Importer / Exporter », Ctrl+C, Ctrl+V
// — architecture.md § 29 et § 15.AY) : droits du compte, export direct ou avec choix des colonnes,
// assistant d'import, copie de la sélection vers un tableur, collage de lignes d'un tableur. Sorti
// de GenericList.vue (audit d'architecture GEN-1, étape 3) sans changement de comportement.
import { computed, onMounted, onUnmounted, ref, type ComputedRef, type Ref } from 'vue';
import * as api from '../../services/api';
import { $gettext } from '../../i18n';
import { useNotificationStore } from '../../stores/notifications';
import { errorMessage } from '../../services/apiError';
import { tableToTsv } from '../../utils/clipboardTable';
import { pasteToImportUpload } from '../../utils/dataExchange';
import type { DropdownMenuItem } from '../DropdownMenuButton.vue';
import type { ListData } from '../../composables/listData';
import type { ServerListSource } from '../../composables/useServerListData';
import { isEditableTarget } from './useListKeyboard';
import type { ListColumn, ListConfig, FieldDef, ListItem } from './listTypes';

// Types de champ jamais exportés, comme côté serveur (data_exchange/fields.py::BINARY_UI_TYPES).
const NOT_EXPORTED_TYPES: ReadonlySet<string> = new Set(['binary', 'image']);

export interface ListDataExchangeSource {
  title: string;
  source?: ServerListSource | null;
  listConfig?: ListConfig;
}

export interface ListDataExchangeOptions {
  isServerList: ComputedRef<boolean>;
  isActiveList: Ref<boolean>;
  selectedIds: Ref<Set<number | string>>;
  loadedRowsById: ComputedRef<Map<unknown, ListItem>>;
  listData: ListData;
  visibleColumns: ComputedRef<ListColumn[]>;
  getFieldDef: (key: string) => FieldDef | undefined;
  getDisplayValue: (item: ListItem, key: string) => string;
}

/** Assistant d'import ouvert : l'action de l'assistant générique et ses valeurs de départ. */
type ImportWizardState = Awaited<ReturnType<typeof api.fetchImportWizard>>;

export function useListDataExchange(props: ListDataExchangeSource, options: ListDataExchangeOptions) {
  const { selectedIds, visibleColumns } = options;
  const notificationStore = useNotificationStore();
  const dataExchangePending = ref(false);

  // Compte courant : son identifiant (filtres partagés, modèles d'export) et ce qu'il peut faire.
  const currentUserId = ref<number | null>(null);
  const capabilities = ref<{ export: boolean; import: boolean }>({ export: false, import: false });
  api.fetchWhoAmICached().then(who => {
    currentUserId.value = who.id;
    capabilities.value = who.capabilities ?? { export: false, import: false };
  }).catch(() => {});

  // Identifiants concernés par un export : la sélection si elle existe (chargée ou non : « les N lignes
  // correspondantes »), sinon toutes les lignes du filtre, lues par la source (une requête `fields=id`
  // pour une liste servie par le serveur). Toujours des identifiants désignés.
  async function targetIds(): Promise<number[]> {
    const ids = selectedIds.value.size ? [...selectedIds.value] : await options.listData.allIds();
    return ids.map(Number).filter(id => !Number.isNaN(id));
  }

  // Lignes sélectionnées, avec leurs valeurs (copie dans le presse-papiers) : celles déjà chargées, et
  // les autres relues par identifiants (sélection « les N lignes correspondantes »).
  async function selectedRowsWithValues(): Promise<ListItem[]> {
    const loaded = options.loadedRowsById.value;
    const missing = [...selectedIds.value].filter(id => !loaded.has(id) && typeof id === 'number');
    let fetched: ListItem[] = [];
    if (missing.length && options.isServerList.value) {
      fetched = (await api.searchAllGenericList(props.title, { filters: { ids: missing.join(',') }, fields: props.source?.fields ?? null })).items;
    }
    const byId = new Map<unknown, ListItem>([...loaded, ...fetched.map(row => [row.id, row] as [unknown, ListItem])]);
    return [...selectedIds.value].map(id => byId.get(id)).filter((row): row is ListItem => !!row);
  }

  // Colonnes exportables : les colonnes visibles qui correspondent à un champ du modèle (les
  // colonnes purement décoratives ou calculées côté navigateur n'ont pas d'équivalent serveur).
  // Colonnes visibles que le serveur sait exporter : pas une photo ni un fichier, qu'il refuse
  // (backend/app/core/data_exchange/fields.py::BINARY_UI_TYPES, « Champ inconnu »).
  function exportableColumns() {
    return visibleColumns.value.filter((column) => {
      const field = options.getFieldDef(column.key);
      return !!field && !NOT_EXPORTED_TYPES.has(field.type);
    });
  }

  // Libellé selon ce que le compte peut faire : jamais d'action annoncée qu'il ne pourrait pas lancer.
  const dataMenuLabel = computed(() => {
    if (capabilities.value.export && capabilities.value.import && !props.listConfig?.disableAdd) {
      return $gettext('Importer / Exporter');
    }
    return capabilities.value.export ? $gettext('Exporter') : $gettext('Importer');
  });

  const dataMenuItems = computed<DropdownMenuItem[]>(() => {
    if (!props.title) return [];
    const items: DropdownMenuItem[] = [];
    if (capabilities.value.export) {
      items.push(
        { id: 'export:xlsx', label: $gettext('Exporter (Excel, .xlsx)') },
        { id: 'export:ods', label: $gettext('Exporter (LibreOffice, .ods)') },
        { id: 'export:csv', label: $gettext('Exporter (CSV)') },
        { id: 'export-choose', label: $gettext('Exporter en choisissant les colonnes…') },
        {
          id: 'export-compatible:xlsx',
          label: $gettext('Exporter pour réimporter (Excel, .xlsx)'),
          title: $gettext('Avec la colonne « id » et les relations par identifiant : modifiez le fichier, puis réimportez-le pour mettre à jour ces lignes.'),
        },
      );
    }
    if (capabilities.value.import && !props.listConfig?.disableAdd) {
      items.push({ id: 'import', label: $gettext('Importer…') });
    }
    return items;
  });

  async function onDataMenuSelect(item: DropdownMenuItem) {
    const [kind, format] = item.id.split(':');
    if (kind === 'export') await exportList(format as api.ExportFormat);
    if (kind === 'export-compatible') await exportList(format as api.ExportFormat, true);
    if (kind === 'import') await openImportWizard();
    if (kind === 'export-choose') openExportDialog();
  }

  // Export avec choix des colonnes et modèles d'export (DataExportDialog.vue).
  const exportDialog = ref<{ ids: number[]; columns: { path: string; label: string }[] } | null>(null);

  async function openExportDialog() {
    try {
      exportDialog.value = {
        ids: await targetIds(),
        columns: exportableColumns().map(column => ({ path: column.key, label: column.label })),
      };
    } catch (error) {
      notificationStore.showNotification('error', errorMessage(error, $gettext("Erreur lors de l'export.")));
    }
  }

  async function exportList(format: api.ExportFormat, importCompatible = false) {
    const columns = exportableColumns();
    if (!columns.length) {
      notificationStore.showNotification('info', $gettext('Aucune colonne à exporter.'));
      return;
    }
    dataExchangePending.value = true;
    try {
      await api.downloadExport(props.title, {
        format,
        fields: columns.map(column => column.key),
        labels: Object.fromEntries(columns.map(column => [column.key, column.label])),
        ids: await targetIds(),
        ...(importCompatible ? { import_compatible: true } : {}),
      });
    } catch (error) {
      notificationStore.showNotification('error', errorMessage(error, $gettext("Erreur lors de l'export.")));
    } finally {
      dataExchangePending.value = false;
    }
  }

  // Assistant d'import : l'assistant générique (GenericWizard.vue), dans une fenêtre, sur la
  // ressource du socle `wizard_data_imports` — aucun composant dédié (architecture.md § 29.J).
  const importWizard = ref<ImportWizardState | null>(null);

  // `initial` : valeurs de départ de l'assistant (ex. le fichier d'un collage) — données AVANT son
  // ouverture, GenericWizard.vue ne lisant son état initial qu'une fois, à sa création.
  async function openImportWizard(initial: Record<string, unknown> = {}) {
    dataExchangePending.value = true;
    try {
      const wizard = await api.fetchImportWizard(props.title);
      importWizard.value = { ...wizard, model: { ...wizard.model, ...initial } };
    } catch (error) {
      notificationStore.showNotification('error', errorMessage(error, $gettext("Impossible d'ouvrir l'import.")));
    } finally {
      dataExchangePending.value = false;
    }
  }

  function onImportWizardSuccess() {
    importWizard.value = null;
    // Même signal que toute écriture : le contrôleur d'écran recharge la liste et les caches de cette ressource.
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.title } }));
  }

  // Ctrl+V (Cmd+V) : des lignes copiées depuis un tableur ouvrent l'assistant d'import, avec le
  // collage comme fichier — colonnes associées dans l'ordre aux colonnes visibles de la liste (voir
  // utils/dataExchange.ts::pasteToImportUpload). Mêmes conditions que Ctrl+C (liste que l'utilisateur
  // vient de toucher, pas de champ de saisie), et la capacité d'import.
  async function onPaste(event: ClipboardEvent) {
    if (!options.isActiveList.value || !props.title || !capabilities.value.import || props.listConfig?.disableAdd) return;
    if (isEditableTarget(event.target as HTMLElement | null)) return;
    const text = event.clipboardData?.getData('text/plain') || '';
    const prepared = pasteToImportUpload(text, exportableColumns().map(column => ({ key: column.key, label: column.label })));
    if (!prepared) return;
    event.preventDefault();
    await openImportWizard({ data_file: prepared.upload });
    if (importWizard.value) {
      notificationStore.showNotification('info', $gettext('%{count} ligne(s) collée(s) : vérifiez la correspondance, testez, puis importez.', { count: prepared.rows }));
    }
  }

  // Ctrl+C (Cmd+C) : copie les lignes SÉLECTIONNÉES (colonnes visibles, valeurs affichées) en texte
  // séparé par des tabulations, que les tableurs collent en cellules. Même droit que l'export. Sans
  // effet si du texte est sélectionné (copie native du navigateur), si le focus est dans un champ de
  // saisie (filtré par useListKeyboard.ts), ou si la liste n'est pas celle que l'utilisateur vient de
  // toucher — plusieurs listes peuvent être affichées côte à côte (maître/détail).
  async function copySelectionToClipboard(event: KeyboardEvent) {
    if (!options.isActiveList.value || selectedIds.value.size === 0 || !capabilities.value.export) return;
    if (window.getSelection()?.toString()) return;
    event.preventDefault();
    const columns = visibleColumns.value;
    try {
      const rows = (await selectedRowsWithValues()).map(item => columns.map(column => options.getDisplayValue(item, column.key)));
      await navigator.clipboard.writeText(tableToTsv(columns.map(column => column.label), rows));
      notificationStore.showNotification('success', $gettext('%{count} ligne(s) copiée(s) : collez-les dans un tableur.', { count: rows.length }));
    } catch {
      notificationStore.showNotification('error', $gettext("Le navigateur a refusé l'accès au presse-papiers."));
    }
  }

  onMounted(() => document.addEventListener('paste', onPaste));
  onUnmounted(() => document.removeEventListener('paste', onPaste));

  return {
    currentUserId, capabilities, dataExchangePending, dataMenuLabel, dataMenuItems, onDataMenuSelect,
    exportDialog, importWizard, onImportWizardSuccess, copySelectionToClipboard,
  };
}

export type ListDataExchange = ReturnType<typeof useListDataExchange>;
