<template>
  <div class="generic-wizard">
    <div v-if="loading" class="wizard-loading">
      <div class="spinner"></div>
    </div>
    <div v-if="errorMessage" class="wizard-error">{{ errorMessage }}</div>
    <div v-if="selectionCount" class="wizard-selection-scope" role="status">
      <BaseIcon name="list" />
      <span>{{ scopeLabel || $ngettext('Porte sur la ligne sélectionnée.', 'Porte sur les %{count} lignes sélectionnées.', selectionCount, { count: selectionCount }) }}</span>
    </div>

    <div v-if="steps.length > 1" class="wizard-steps-indicator">
      <span
        v-for="(s, i) in steps"
        :key="s.id"
        class="wizard-step-pill"
        :class="{ 'is-active': i === currentStepIndex, 'is-done': i < currentStepIndex }"
      >{{ s.title || s.id }}</span>
    </div>

    <GenericForm
      v-if="currentStep"
      :key="currentStep.id"
      :title="currentStep.title || ''"
      :fields="currentStepFields"
      :modelValue="draft"
      inline
      actionsPlacement="footer"
      :submitLabel="currentStep.submitLabel"
      :formConfig="{ deletable: false, fields: stepLayout, editableForm: currentStep.editableForm }"
      @submit="onStepSubmit"
      @cancel="onCancel"
    >
      <template #actions-start>
        <BaseButton v-if="currentStepIndex > 0" type="button" variant="secondary" class="wizard-back-btn" @click="goBack">
          {{ $gettext('Précédent') }}
        </BaseButton>
      </template>
    </GenericForm>
  </div>
</template>

<script setup lang="ts">
// Coquille d'orchestration générique pour les assistants multi-étapes ("wizards") — pendant, pour
// les flux pilotés par RPC sans ressource propre, de ce que GenericForm.vue est pour l'édition
// d'un enregistrement unique. Ne réinvente pas le rendu de champ : chaque étape délègue
// entièrement à GenericForm (réutilisé tel quel), avec un `submitLabel` propre à l'étape. Pas de
// persistance en base du brouillon (délibéré, voir architecture.md) : l'état vit ici, dans ce
// composant, entre les appels RPC.
//
// Contrat d'une étape (déclaré côté backend, sur __actions__ du modèle, voir Course.__actions__) :
//   { id, title?, fields: FormField[], submitLabel?, rpc?: string,
//     rpcParams?: Record<paramName, cheminPointDansLeBrouillon>, isLast?: boolean }
// - fields : mêmes objets FormField que GenericForm (type, widget, widgetParams...) — les champs
//   complexes passent par le registre de widgets partagé (voir widgets/registry.ts), exactement
//   comme dans un formulaire classique. Une étape accepte aussi les NŒUDS DE LAYOUT de GenericForm
//   ({type: "group", string, children}, "separator", "newline", "notebook"/"page") mêlés à ses
//   champs : voir stepLayout ci-dessous.
// - rpc : nom de la méthode d'instance à appeler à la soumission de cette étape (facultatif : une
//   étape sans rpc avance simplement au brouillon accumulé, sans aller-retour serveur).
// - rpcParams : associe chaque paramètre attendu par la méthode RPC à un chemin (à points) dans le
//   brouillon accumulé — utile dès qu'un widget porte plusieurs valeurs sous une seule clé de champ
//   composite, ou simplement pour associer un nom de paramètre RPC différent de la clé du champ
//   (cas le plus courant, ex: Course.__actions__ -> compose_course).
// - Le résultat JSON de l'appel RPC est fusionné tel quel dans le brouillon (Object.assign) : si
//   une clé de la réponse correspond à la clé d'un champ d'une étape suivante, ce champ est déjà
//   peuplé sans code de "plomberie" supplémentaire (ex: rpc_preview_composition renvoie
//   children_vals, lu directement par l'étape suivante qui porte un champ de cette même clé).
// - isLast (ou la dernière étape déclarée) : après l'appel RPC, ferme le wizard (`success`) au
//   lieu d'avancer à l'étape suivante — dispatch alors un événement `resource:mutated` pour la
//   ressource propre du wizard (props.resourceKey, écouté par App.vue pour invalider les caches/
//   recharger les données globales), PLUS un par entrée de `mutated_resources` (clé optionnelle
//   du résultat RPC d'une étape quelconque, accumulée dans le brouillon comme les autres) — pour
//   un wizard dont la ressource propre (ex: un TransientModel singleton) diffère de ce qu'il mute
//   réellement en base (ex: rpc_generate_courses mute "courses", pas "wizard_course_generations").
import { ref, computed, reactive, inject } from 'vue';
import GenericForm from '../GenericForm.vue';
import BaseButton from '../BaseButton.vue';
import * as api from '../../services/api';
import { $gettext, $ngettext } from '../../i18n';
import BaseIcon from '../BaseIcon.vue';

// Fourni par App.vue (provide('fkOptionsCache', ...)) — GenericForm.vue, lui, ne le lit jamais
// directement : pour un formulaire de RESSOURCE classique, c'est App.vue qui pré-résout
// field.options depuis ce cache avant de construire le tableau `fields` (voir generateDynamicFields).
// Un wizard n'a pas cette étape : ses champs viennent tels quels de __actions__ (déclaration
// statique côté backend, jamais de valeurs de base en dur) — sans l'injecter ici, tout champ
// resource d'une étape (ex: un select "Niveau" pointant ref_grades) resterait vide.
const fkOptionsCache = inject<{ value: Record<string, { items: Array<{ value: any; label: string; rawData?: any }> }> }>('fkOptionsCache');

interface WizardStep {
  id: string;
  title?: string;
  fields: any[];
  submitLabel?: string;
  rpc?: string;
  rpcParams?: Record<string, string>;
  isLast?: boolean;
  // Déclaré côté backend (__actions__) sur la dernière étape des wizards qui lancent une
  // résolution asynchrone en arrière-plan (placement, attribution des salles, optimisation) —
  // propagé jusqu'à App.vue (voir GenericForm.vue) pour qu'il démarre le polling de progression
  // (loading + checkStatus) au bon moment, sans que ce composant générique n'ait besoin de
  // connaître la liste des wizards concernés.
  startsBackgroundJob?: boolean;
  // Masque le bouton de soumission de cette étape (voir GenericForm.vue::isEditableForm, false
  // uniquement sur cette valeur explicite) — pour une étape purement informative où seul le
  // bouton Annuler, toujours affiché lui, a un sens (aucune action réelle à confirmer côté
  // serveur, voir wizard_omogen_settings.py comme premier exemple).
  editableForm?: boolean;
}

const props = defineProps<{
  recordId: number;
  model?: any;
  resourceKey: string;
  steps: WizardStep[];
  cancelRpc?: string;
  // Si fourni et renvoie une valeur non-null/undefined pour ce (rpc, kwargs), ce résultat
  // remplace l'appel RPC réel (voir onStepSubmit) — seul hook générique pour qu'un appelant
  // (App.vue, mode client WASM, plan_migration_multi_solver.md §5.x) puisse remplacer EXACTEMENT
  // ce qu'un step précis ferait, sans que ce composant générique (utilisé par bien d'autres
  // wizards) n'ait besoin de connaître ce cas particulier. `null`/`undefined` (ou prop absente) =
  // comportement strictement inchangé, le vrai RPC est toujours appelé.
  rpcOverride?: (rpc: string, kwargs: Record<string, any>) => Promise<any>;
}>();

const emit = defineEmits<{
  (e: 'cancel'): void;
  (e: 'success', payload: { startsBackgroundJob: boolean }): void;
}>();

const currentStepIndex = ref(0);
const loading = ref(false);
const errorMessage = ref('');
// Pré-rempli avec l'enregistrement déjà chargé par le formulaire parent (props.model) : sans ça,
// un champ de la toute première étape ne peut rien afficher tant qu'aucun RPC n'a tourné (le
// draft ne se remplit normalement qu'à partir du résultat JSON de chaque étape, voir onStepSubmit
// ci-dessous) — utile pour une étape d'introduction/confirmation qui reprend un champ déjà connu
// de l'enregistrement (ex: un texte d'avertissement calculé par read()).
const draft = reactive<Record<string, any>>({ ...(props.model || {}) });

const currentStep = computed<WizardStep | undefined>(() => props.steps[currentStepIndex.value]);

// Assistant ouvert sur la sélection d'une liste (action `bulk_wizard`, architecture.md § 15.AK) :
// `active_ids` arrive dans le brouillon avec l'enregistrement. Le bandeau dit la portée, que le
// texte de l'assistant (souvent écrit pour « tout ») ne dit pas forcément.
const selectionCount = computed(() => (Array.isArray(draft.active_ids) ? draft.active_ids.length : 0));
// Portée dite autrement par l'appelant (`scope_label` du contexte de triggerAction) quand
// « lignes sélectionnées » serait faux : ex. le volet des cours à placer, où l'assistant porte sur
// tous les cours du volet sans que l'utilisateur en ait sélectionné un seul.
const scopeLabel = computed(() => (typeof draft.scope_label === 'string' ? draft.scope_label : ''));

// Injecte dans widgetParams le contexte que seul le wizard connaît (l'enregistrement concret sur
// lequel il opère) — les steps sont déclarées génériquement sur le modèle, sans connaître à
// l'avance quel enregistrement sera composé.
// Nœuds de STRUCTURE, par opposition aux champs. Même vocabulaire que GenericForm.vue — à ne pas
// confondre avec le `type` d'un champ, qui désigne son widget (`boolean`, `html`…).
const LAYOUT_NODE_TYPES = new Set(['group', 'separator', 'newline', 'notebook', 'page']);

const isLayoutNode = (item: any) => !!item && LAYOUT_NODE_TYPES.has(item.type);

/**
 * Champs feuilles d'une étape, groupes traversés.
 *
 * GenericForm attend DEUX choses distinctes, et c'est tout l'objet de ce dédoublement : `fields`,
 * la liste plate des champs (c'est là qu'il résout chaque `key`), et `formConfig.fields`, l'arbre
 * de disposition. Une étape de wizard, elle, n'en déclare qu'une seule — son arbre. Sans cet
 * aplatissement, les champs d'un groupe restaient introuvables et le groupe s'affichait vide.
 */
function flattenStepFields(items: any[]): any[] {
  return (items || []).flatMap((item: any) => {
    if (isLayoutNode(item)) return flattenStepFields(item.children || []);
    return item ? [item] : [];
  });
}

/**
 * Arbre de disposition de l'étape, ou `undefined` si elle ne déclare que des champs.
 *
 * Rendu conditionnel exprès : sans nœud de structure, ne rien passer laisse GenericForm sur son
 * repli habituel (tous les champs à plat, dans l'ordre déclaré) — le comportement de toutes les
 * étapes existantes reste donc strictement identique.
 */
const stepLayout = computed(() => {
  const items = currentStep.value?.fields || [];
  return items.some(isLayoutNode) ? items : undefined;
});

const currentStepFields = computed(() => {
  return flattenStepFields(currentStep.value?.fields || []).map((f: any) => ({
    ...f,
    // f.options prime si déjà fourni explicitement par l'étape (cas rare, non observé à ce jour) —
    // sinon résolu depuis fkOptionsCache pour tout champ resource (voir import ci-dessus).
    options: f.options || (f.resource ? (fkOptionsCache?.value[f.resource]?.items || []) : undefined),
    widgetParams: {
      ...(f.widgetParams || {}),
      recordId: props.recordId,
      resourceKey: props.resourceKey,
      sourceRecord: props.model,
    },
  }));
});

function resolvePath(obj: any, path: string): any {
  return path.split('.').reduce((acc, key) => (acc == null ? undefined : acc[key]), obj);
}

async function onStepSubmit(payload: Record<string, any>) {
  Object.assign(draft, payload);
  const step = currentStep.value;
  if (!step) return;

  if (!step.rpc) {
    advanceOrFinish(step);
    return;
  }

  errorMessage.value = '';
  loading.value = true;
  try {
    const kwargs: Record<string, any> = {};
    for (const [paramName, path] of Object.entries(step.rpcParams || {})) {
      kwargs[paramName] = resolvePath(draft, path);
    }
    const overridden = props.rpcOverride ? await props.rpcOverride(step.rpc, kwargs) : null;
    const result = overridden ?? await api.callInstanceMethod(props.resourceKey, props.recordId, step.rpc, { kwargs });
    if (result && typeof result === 'object') Object.assign(draft, result);
    advanceOrFinish(step);
  } catch (e: any) {
    errorMessage.value = e.message || $gettext("Erreur lors de l'exécution de l'étape.");
  } finally {
    loading.value = false;
  }
}

function advanceOrFinish(step: WizardStep) {
  const isLastStep = step.isLast || currentStepIndex.value === props.steps.length - 1;
  if (isLastStep) {
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: props.resourceKey } }));
    if (Array.isArray(draft.mutated_resources)) {
      for (const resourceName of draft.mutated_resources) {
        window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resourceName } }));
      }
    }
    emit('success', { startsBackgroundJob: step.startsBackgroundJob === true });
  } else {
    currentStepIndex.value++;
  }
}

// Navigation locale uniquement (pas de ré-appel RPC) : l'étape précédente se ré-affiche avec le
// brouillon accumulé tel quel — un champ déjà rempli à cette étape (ex: la sélection de mapping)
// reste visible, l'utilisateur peut le modifier puis ré-avancer, ce qui rappellera le RPC de
// l'étape avec les valeurs à jour.
function goBack() {
  if (currentStepIndex.value > 0) {
    currentStepIndex.value--;
  }
}

// Nettoyage best-effort des ressources déjà créées en base par les étapes précédentes (ex:
// parties de classe/groupes générés par "Générer l'aperçu", voir Course.rpc_cancel_composition) —
// ne bloque jamais la fermeture du wizard, même si l'appel échoue.
async function onCancel() {
  if (props.cancelRpc) {
    try {
      await api.callInstanceMethod(props.resourceKey, props.recordId, props.cancelRpc, {});
    } catch {
      // Best-effort : une éventuelle ressource orpheline sera nettoyée à la prochaine mutation
      // du cours (voir CompositionModes.gc_resources, appelée aussi depuis Course.update/delete).
    }
  }
  emit('cancel');
}
</script>

<style scoped>
.generic-wizard {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
/* GenericForm.vue (mode inline) a son propre .form-body en overflow-y:auto + max-height:80vh —
   pertinent quand il est utilisé seul (ex: panneau latéral), mais le wizard est déjà hébergé dans
   une modale qui défile elle-même (BaseModal.vue, .modal-body). Sans ça, deux ascenseurs
   indépendants s'empilent. Neutralisé ici uniquement (via :deep, jamais dans GenericForm.vue
   lui-même) pour que seule la modale défile. */
.generic-wizard :deep(.generic-form-inline .form-body) {
  max-height: none;
  overflow-y: visible;
}
.wizard-loading {
  display: flex;
  justify-content: center;
  padding: 20px;
}
.spinner {
  width: 28px;
  height: 28px;
  border: 3px solid var(--color-border);
  border-top-color: var(--color-accent);
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}
@keyframes spin {
  to { transform: rotate(360deg); }
}
.wizard-error {
  background: var(--color-danger-bg);
  color: var(--color-danger);
  padding: 12px;
  border-radius: var(--radius-container);
  border-left: 4px solid var(--color-danger);
}
.wizard-selection-scope {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: var(--radius-container);
  border: 1px solid var(--color-info-border);
  background: var(--color-info-bg);
  color: var(--color-text);
}
.wizard-selection-scope .base-icon {
  color: var(--color-info);
}
.wizard-steps-indicator {
  display: flex;
  align-items: center;
  gap: 8px;
}
.wizard-back-btn {
  margin-right: auto;
}
.wizard-step-pill {
  font-size: var(--text-xs);
  font-weight: 600;
  padding: 4px 10px;
  border-radius: var(--radius-pill);
  background: var(--color-bg-muted);
  border: 1px solid var(--color-border);
  color: var(--color-text-muted);
}
.wizard-step-pill.is-active {
  color: var(--color-accent);
  border-color: var(--color-accent);
}
.wizard-step-pill.is-done {
  color: var(--color-success);
  border-color: var(--color-success);
}
</style>
