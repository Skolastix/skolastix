// Actions de la fiche générique (architecture.md § 15.AH, § 22, § 15.AM) : actions métier du modèle
// (assistants), impression, duplication et suppression, réunies dans le menu « Actions » de
// l'en-tête ou dans le pied de page de l'assistant. Sorti de GenericForm.vue (audit d'architecture
// GEN-1, étape 4) sans changement de comportement.
import { computed, ref, watch, type ComputedRef, type Ref } from 'vue';
import { useGenericActions, type ModelAction } from '../../services/genericActions';
import { runReportAction } from '../../services/reportPrint';
import { $gettext, $ngettext } from '../../i18n';
import { selectionConditionMet } from '../../utils/fieldExpressions';
import type { DropdownMenuItem } from '../DropdownMenuButton.vue';
import type { FormConfig, FormRecord } from './formTypes';

// Action du modèle : type commun à la fiche, à la liste et au tableau croisé (services/genericActions.ts).
export type { ModelAction };

export interface FormActionsSource {
  resourceKey?: string;
  formConfig?: FormConfig;
  modelValue: FormRecord;
  selectedRecords?: FormRecord[];
  duplicable?: boolean;
  actionsPlacement?: 'header' | 'footer';
}

export interface FormActionsOptions {
  localModel: Ref<FormRecord>;
  isMultiEdit: ComputedRef<boolean>;
  onDelete: () => void;
  onDeleteMany: (records: FormRecord[]) => void;
  onDuplicate: (records: FormRecord[]) => void;
}

// Actions "métier" unitaires (wizard, api) rendues comme boutons individuels — les actions de
// type "report" sont exclues d'ici : elles vivent toutes derrière le bouton unique "Imprimer" (voir
// ReportPrintMenu et reportActions ci-dessous, architecture.md §22.D). Les actions groupées
// (`bulk_api`, `bulk_wizard`) portent sur une sélection : elles vivent dans le menu « Actions » de
// la liste (§ 15.AK), jamais ici. Avant ce filtre, elles n'étaient masquées que parce que leur
// `condition` lit `records`, absent ici (erreur d'évaluation = action cachée) ; une action groupée
// sans condition serait apparue dans la fiche, sans effet au clic.
const FORM_EXCLUDED_ACTION_TYPES = new Set(['report', 'bulk_api', 'bulk_wizard']);

export function useFormActions(props: FormActionsSource, options: FormActionsOptions) {
  const { localModel, isMultiEdit } = options;
  // Actions du modèle, lues une fois par ressource et partagées avec la liste et le tableau croisé
  // (services/genericActions.ts, audit GEN-6 point 4).
  const modelActions = useGenericActions(() => props.resourceKey);
  // Assistant ouvert par une action (BaseModal de GenericForm.vue).
  const showWizard = ref(false);
  const activeAction = ref<ModelAction | null>(null);
  const activeActionTitle = ref('');

  // Condition déclarative de l'action (utils/fieldExpressions.ts, audit SEP-2) : sur l'enregistrement
  // affiché, vu comme une sélection d'un seul enregistrement.
  const conditionMet = (action: ModelAction) => selectionConditionMet(action.condition, [localModel.value]);

  const formActions = computed(() => modelActions.value
    .filter((action: ModelAction) => !FORM_EXCLUDED_ACTION_TYPES.has(action.type ?? ''))
    .filter(conditionMet));

  // Actions mises en avant (`highlight`, le `oe_highlight` d'Odoo) : leur condition est vraie sur la
  // fiche affichée — un bouton principal de l'en-tête, hors du menu « Actions ».
  const highlightedActions = computed(() => (localModel.value?.id && !isMultiEdit.value
    ? formActions.value.filter((action) => action.highlight !== undefined && action.highlight !== null
      && selectionConditionMet(action.highlight, [localModel.value]))
    : []));

  // Rapports disponibles pour l'enregistrement affiché — un seul point d'entrée ("Imprimer"), quelle
  // que soit la vue (voir GenericList.vue, même filtre). Les actions "report" n'ont plus de scope :
  // c'est resolvePrintIds, propre à la fiche, qui décide des ids ciblés.
  const reportActions = computed(() => modelActions.value
    .filter((action: ModelAction) => action.type === 'report')
    .filter(conditionMet));

  // Enregistrement(s) COURANT(s) : celui affiché, ou tous ceux de l'édition groupée — jamais une
  // portée plus large. Sert à l'impression et aux panneaux affichés dans le formulaire (nœud 'panel').
  function resolvePrintIds(): number[] {
    if (isMultiEdit.value) {
      return (props.selectedRecords || []).map((record) => record.id as number).filter((id) => id != null);
    }
    return [localModel.value?.id as number].filter((id) => id != null);
  }

  const canPrint = computed(() => {
    if (!reportActions.value.length) return false;
    if (isMultiEdit.value) return !!(props.selectedRecords && props.selectedRecords.length);
    return !!(localModel.value && localModel.value.id);
  });

  const actionsInHeader = computed(() => props.actionsPlacement !== 'footer');
  const isDeletableForm = computed(() => props.formConfig?.deletable !== false);
  const canDelete = computed(() => !!localModel.value?.id && !isMultiEdit.value && isDeletableForm.value);
  // Dupliquer : un enregistrement existant (ou une édition groupée), menu dans l'en-tête, parent
  // qui sait le faire, et pas exclu par l'écran (formConfig.duplicable: false).
  const canDuplicate = computed(() =>
    !!props.duplicable && props.formConfig?.duplicable !== false && actionsInHeader.value
    && (isMultiEdit.value ? !!props.selectedRecords?.length : !!localModel.value?.id));
  const canDeleteSelection = computed(() => !!isMultiEdit.value && isDeletableForm.value && actionsInHeader.value);

  // Menu « Actions » de l'en-tête : actions métier, puis les rapports sous l'intitulé « Imprimer ».
  const headerMenuItems = computed<DropdownMenuItem[]>(() => {
    const items: DropdownMenuItem[] = [];
    if (localModel.value?.id && !isMultiEdit.value) {
      const highlighted = new Set(highlightedActions.value.map((action) => action.id));
      for (const action of formActions.value) {
        if (highlighted.has(action.id)) continue;
        items.push({ id: `action:${action.id}`, label: (action.label || action.name) as string });
      }
    }
    if (canPrint.value) {
      for (const action of reportActions.value) {
        items.push({ id: `report:${action.id}`, label: (action.label || action.name) as string, section: $gettext('Imprimer') });
      }
    }
    // Dupliquer (architecture.md § 15.AM) : l'enregistrement affiché, ou toute la sélection en
    // édition groupée — juste avant Supprimer.
    if (canDuplicate.value) {
      const count = isMultiEdit.value ? (props.selectedRecords?.length ?? 0) : 1;
      items.push({
        id: 'duplicate',
        label: isMultiEdit.value
          ? $ngettext('Dupliquer l\'élément', 'Dupliquer les %{count} éléments', count, { count })
          : $gettext('Dupliquer'),
        separated: true,
      });
    }
    // Supprimer : dernière entrée, à part et en rouge — action destructrice, qu'on ne doit pas
    // déclencher par mégarde depuis une icône posée à côté d'Enregistrer. La confirmation reste
    // celle du parent.
    if (canDelete.value) {
      items.push({ id: 'delete', label: $gettext('Supprimer'), danger: true, separated: true });
    }
    // Édition groupée : supprimer tous les enregistrements sélectionnés (voir architecture.md
    // § 15.AJ), même place et même style ; la confirmation et la requête unique sont chez le parent.
    if (canDeleteSelection.value) {
      const count = props.selectedRecords?.length ?? 0;
      items.push({
        id: 'delete-many',
        label: $ngettext('Supprimer l\'élément', 'Supprimer les %{count} éléments', count, { count }),
        danger: true,
        separated: true,
      });
    }
    return items;
  });
  const headerMenuPending = ref(false);

  function handleActionClick(action: ModelAction) {
    // Impression PDF (voir architecture.md §22) : jamais ici — seul chemin, ReportPrintMenu /
    // reportActions / resolvePrintIds.
    if (action.type !== 'wizard') return;
    activeAction.value = action;
    activeActionTitle.value = action.label || action.name || $gettext('Assistant');
    showWizard.value = true;
  }

  async function onHeaderMenuSelect(item: DropdownMenuItem) {
    if (item.id === 'delete') {
      options.onDelete();
      return;
    }
    if (item.id === 'delete-many') {
      options.onDeleteMany([...(props.selectedRecords || [])]);
      return;
    }
    if (item.id === 'duplicate') {
      options.onDuplicate(isMultiEdit.value ? [...(props.selectedRecords || [])] : [localModel.value]);
      return;
    }
    const separator = item.id.indexOf(':');
    const [kind, id] = [item.id.slice(0, separator), item.id.slice(separator + 1)];
    if (kind === 'action') {
      const action = formActions.value.find((candidate) => String(candidate.id) === id);
      if (action) handleActionClick(action);
      return;
    }
    const report = reportActions.value.find((candidate) => String(candidate.id) === id);
    if (!report) return;
    headerMenuPending.value = true;
    try {
      await runReportAction(report as ModelAction & { report: string }, resolvePrintIds());
    } finally {
      headerMenuPending.value = false;
    }
  }

  // Ouverture automatique du wizard désigné par formConfig.autoOpenActionId — une seule fois par
  // enregistrement chargé (identité de props.modelValue : l'écran assigne un nouvel objet à chaque
  // visite de la feuille, ce qui permet de rouvrir le wizard si l'utilisateur revient sur cette
  // feuille après l'avoir annulé/fermé).
  let autoOpenedForModel: unknown = null;
  watch(
    () => [props.formConfig?.autoOpenActionId, props.modelValue, modelActions.value] as const,
    ([actionId, model, actions]) => {
      if (!actionId || !model?.id || autoOpenedForModel === model) return;
      const action = (actions || []).find((a) => a.id === actionId);
      if (action) {
        autoOpenedForModel = model;
        handleActionClick(action);
      }
    },
    { immediate: true },
  );

  return {
    showWizard,
    activeAction,
    activeActionTitle,
    formActions,
    highlightedActions,
    reportActions,
    canPrint,
    actionsInHeader,
    isDeletableForm,
    headerMenuItems,
    headerMenuPending,
    onHeaderMenuSelect,
    handleActionClick,
    resolvePrintIds,
  };
}
