// État de saisie de la fiche générique (architecture.md § 15.AX) : le brouillon (copie locale de
// l'enregistrement, ou des valeurs communes en édition groupée), l'état enregistré et la détection de
// saisie non enregistrée, l'appel `onchange` au serveur, la lecture des champs binaires absents d'une
// ligne de liste, la validation des champs requis, les erreurs de validation renvoyées par le serveur
// (`VALIDATION_ERROR`, `details.fields`), et ce qui est envoyé à l'enregistrement.
// Sorti de GenericForm.vue (audit d'architecture GEN-1, étape 4) sans changement de comportement.
import { computed, nextTick, reactive, ref, watch } from 'vue';
import * as api from '../../services/api';
import { useNotificationStore } from '../../stores/notifications';
import { $gettext, $ngettext } from '../../i18n';
import { isApiError } from '../../services/apiError';
import { DEFAULT_RECORD_COLOR } from '../../utils/recordColors';
import { RELATION_NAMES_KEY } from '../../utils/relationNames';
import { displayedFieldKeys, findFirstInvalidRequiredField, findLayoutFieldPath, isValueEmpty, type LayoutPathStep } from './formLayout';
import type { FormConfig, FieldDef, FormRecord, LayoutElement } from './formTypes';

/** Ce que l'état lit des propriétés de la fiche. */
export interface FormStateSource {
  fields: FieldDef[];
  modelValue: FormRecord;
  selectedRecords?: FormRecord[];
  resourceKey?: string;
  formConfig?: FormConfig;
}

type Model = FormRecord;

const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));

export function useFormState(props: FormStateSource, emitModel: (value: Model) => void) {
  const notificationStore = useNotificationStore();

  // Copie locale réactive pour éviter de modifier directement le modèle parent avant soumission.
  const localModel = ref<Model>({});
  // Valeurs chargées : référence de l'édition groupée (champs modifiés, envoyés). Hors édition
  // groupée, suit la saisie à chaque écho.
  const initialModelValue = ref<Model>({});
  // État enregistré, réactif (pristineModel ne l'est pas) : référence du badge « Modifié » et du
  // compteur du sommaire. initialModelValue ne convient pas hors édition groupée : en fiche reliée
  // par v-model, il suit la saisie.
  const pristineValues = ref<Model>({});
  // État enregistré, référence de la détection de saisie non enregistrée (voir resetPristine).
  const pristineSnapshot = ref('');
  let pristineModel: Model = {};

  const isEditableForm = computed(() => props.formConfig?.editableForm !== false);
  const isMultiEdit = computed(() => !!props.selectedRecords && props.selectedRecords.length > 1);

  /** Messages d'erreur affichés sous les champs, par clé de champ. */
  const fieldErrors = reactive<Record<string, string>>({});
  // Erreurs posées par le serveur : la valeur refusée de chaque champ (forme normalisée, voir
  // normalizeForDirtyCheck). Un champ obligatoire vide n'en a pas : son erreur suit sa propre règle.
  const refusedValues = new Map<string, string>();

  // Une erreur disparaît dès que le champ est renseigné (champ obligatoire), ou dès que sa valeur
  // n'est plus celle que le serveur a refusée (erreur du serveur) — sans toucher aux autres champs.
  watch(() => localModel.value, (model) => {
    for (const key of Object.keys(fieldErrors)) {
      const refused = refusedValues.get(key);
      const cleared = refused === undefined
        ? !isValueEmpty(model?.[key])
        : JSON.stringify(normalizeForDirtyCheck(model?.[key])) !== refused;
      if (cleared) {
        delete fieldErrors[key];
        refusedValues.delete(key);
      }
    }
  }, { deep: true });

  function clearFieldErrors() {
    for (const key of Object.keys(fieldErrors)) delete fieldErrors[key];
    refusedValues.clear();
  }

  let oldLocalModelStr = '';
  let onchangeTimeout: ReturnType<typeof setTimeout> | null = null;

  function initializeModel() {
    if (isMultiEdit.value) {
      const model: Model = {};
      props.fields.forEach(field => {
        const key = field.key;
        if (!props.selectedRecords || props.selectedRecords.length === 0) return;
        const firstVal = props.selectedRecords[0][key];
        const isIdentical = props.selectedRecords.every(rec => rec[key] === firstVal);
        model[key] = isIdentical ? firstVal : undefined;
      });
      // Nom des valeurs communes (utils/relationNames.ts) : celui de la première fiche, la paire
      // [id, nom] ne servant que pour la valeur qu'elle désigne.
      const names = props.selectedRecords?.[0]?.[RELATION_NAMES_KEY];
      if (names) model[RELATION_NAMES_KEY] = names;
      localModel.value = model;
      initialModelValue.value = clone(model);
      return;
    }
    const cleanNewVal = props.modelValue ? { ...props.modelValue } : {};
    localModel.value = cleanNewVal;
    initialModelValue.value = clone(cleanNewVal);

    // Valeurs d'un champ absent de l'enregistrement (création) : jamais `undefined` pour un booléen,
    // une couleur, une liste de choix, une durée (non nullables avec une vraie valeur par défaut côté
    // backend : pas d'option « -- Choisir -- » dans DurationInput.vue) ni un choix multiple (le
    // widget attend toujours une liste — sans quoi Vue avertit « Expected Array, got Undefined »).
    const seed = (key: string, value: unknown) => {
      localModel.value[key] = value;
      initialModelValue.value[key] = value;
    };
    props.fields.forEach(field => {
      const current = localModel.value[field.key];
      if (field.type === 'boolean' && current === undefined) seed(field.key, field.default !== undefined ? field.default : false);
      if (field.type === 'color' && !current) seed(field.key, field.default || DEFAULT_RECORD_COLOR);
      if (field.type === 'select' && current === undefined) seed(field.key, field.default !== undefined ? field.default : null);
      if (field.type === 'duration' && current === undefined) seed(field.key, field.default !== undefined ? field.default : 0);
      if (field.type === 'multiselect' && current === undefined) seed(field.key, []);
    });
    oldLocalModelStr = JSON.stringify(localModel.value);
  }

  // ==========================================
  // SAISIE NON ENREGISTRÉE (voir architecture.md § 15.AI)
  // ==========================================
  // `pristine` : l'état enregistré des champs du formulaire, posé quand un enregistrement est chargé
  // (pas sur l'écho de notre propre saisie, voir le watch sur props.modelValue) et après chaque
  // enregistrement réussi. Distinct d'initialModelValue, qui suit la saisie à chaque écho et sert aux
  // badges « Modifié » de l'édition groupée.
  //
  // Comparaison normalisée : un widget peut écrire au montage une valeur « vide » d'une autre forme
  // que celle reçue (null, '', undefined, []) — ce n'est pas une saisie de l'utilisateur.
  function normalizeForDirtyCheck(value: unknown): unknown {
    if (value === undefined || value === null || value === '') return null;
    if (Array.isArray(value) && value.length === 0) return null;
    return value;
  }

  function trackedSnapshot(model: Model): string {
    const out: Model = {};
    for (const field of props.fields) out[field.key] = normalizeForDirtyCheck(model?.[field.key]);
    return JSON.stringify(out);
  }

  function resetPristine() {
    pristineModel = clone(localModel.value || {});
    pristineValues.value = pristineModel;
    pristineSnapshot.value = trackedSnapshot(localModel.value);
  }

  // Watch props.modelValue et props.selectedRecords pour mettre à jour la copie locale.
  watch([() => props.modelValue, () => props.selectedRecords], () => {
    // Écho de notre propre saisie : chaque frappe remonte au parent (update:modelValue, voir le watch
    // sur localModel ci-dessous), qui nous la renvoie aussitôt en props. Ce n'est pas un nouvel
    // enregistrement : la référence « enregistrée » (pristine) ne doit pas bouger, sinon la saisie
    // ne serait jamais vue comme modifiée.
    const isEcho = !isMultiEdit.value && oldLocalModelStr !== '' && JSON.stringify(props.modelValue) === oldLocalModelStr;
    // Un nouvel enregistrement efface les erreurs affichées. L'écho d'une saisie n'efface que celle
    // d'un champ obligatoire (comportement d'origine) : les erreurs du serveur restent jusqu'à ce que
    // leur propre champ soit modifié — corriger un champ n'efface pas l'erreur des autres.
    if (!isEcho) clearFieldErrors();
    else for (const key of Object.keys(fieldErrors)) if (!refusedValues.has(key)) delete fieldErrors[key];
    initializeModel();
    if (!isEcho) resetPristine();
  }, { immediate: true, deep: true });

  // Saisie remontée au parent en temps réel (hors édition groupée), puis `onchange` au serveur pour
  // le champ modifié : valeurs recalculées par le modèle (250 ms après la dernière frappe).
  watch(localModel, (newVal) => {
    if (isMultiEdit.value) return;
    const newStr = JSON.stringify(newVal);
    if (newStr === JSON.stringify(props.modelValue)) return;

    // Identifier le champ qui a changé
    let changedKey: string | null = null;
    const oldObj = oldLocalModelStr ? JSON.parse(oldLocalModelStr) : {};
    for (const k in newVal) {
      if (JSON.stringify(newVal[k]) !== JSON.stringify(oldObj[k])) {
        changedKey = k;
        break;
      }
    }

    oldLocalModelStr = newStr;
    emitModel({ ...newVal });

    if (changedKey && props.resourceKey) {
      if (onchangeTimeout) clearTimeout(onchangeTimeout);
      onchangeTimeout = setTimeout(async () => {
        try {
          const response = await api.apiFetch(`/api/generic/${props.resourceKey}/onchange`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ values: localModel.value, field_changed: changedKey }),
          });
          const data = await response.json();
          if (data.status === 'success' && data.diff) {
            let hasChanges = false;
            for (const k in data.diff) {
              if (localModel.value[k] !== data.diff[k]) {
                localModel.value[k] = data.diff[k];
                hasChanges = true;
              }
            }
            if (hasChanges) {
              oldLocalModelStr = JSON.stringify(localModel.value);
              emitModel({ ...localModel.value });
            }
          }
        } catch (e) {
          console.error("Erreur lors de l'appel onchange:", e);
        }
      }, 250);
    }
  }, { deep: true });

  // Une relation possédée (OwnedRelationField) reçoit du serveur une liste d'ids, qu'elle remplace
  // dès son montage par les lignes complètes chargées pour l'édition (mêmes ids). Ce n'est pas une
  // saisie : on adopte ces lignes comme état enregistré du champ, pour que les modifications faites
  // ENSUITE dans ces lignes soient bien vues. Watch « pre » : passe avant le rendu, Enregistrer
  // n'apparaît pas même un instant.
  const isIdList = (value: unknown): value is number[] => Array.isArray(value) && value.length > 0 && value.every(item => typeof item === 'number');
  const rowIds = (value: unknown): number[] | null => {
    if (!Array.isArray(value) || !value.every(item => item && typeof item === 'object' && item.id != null)) return null;
    return value.map(item => item.id);
  };
  watch(localModel, (model) => {
    let upgraded = false;
    for (const field of props.fields) {
      const before = pristineModel[field.key];
      if (!isIdList(before)) continue;
      const ids = rowIds(model?.[field.key]);
      if (!ids || ids.length !== before.length || !before.every((id: number) => ids.includes(id))) continue;
      pristineModel[field.key] = clone(model[field.key]);
      upgraded = true;
    }
    if (upgraded) {
      pristineSnapshot.value = trackedSnapshot(pristineModel);
      pristineValues.value = { ...pristineModel };
    }
  }, { deep: true });

  // ==========================================
  // CHAMPS BINAIRES DE LA FICHE (architecture.md § 15.AR)
  // ==========================================
  // Une ligne de liste ne porte jamais les colonnes binaires (photo…) : ouverte depuis une liste, la
  // fiche les lit sur l'enregistrement (`GET /api/generic/{ressource}/{id}`), et les pose comme état
  // enregistré — ce n'est pas une saisie (ni onchange, ni badge « Modifié », ni bouton Enregistrer).
  // Seulement une clé ABSENTE : `null` est une vraie valeur (pas de photo), et une valeur déjà saisie
  // n'est jamais écrasée. Tant qu'elle manque, elle n'est pas envoyée à l'enregistrement
  // (buildSubmitPayload ne reprend que les clés présentes) : la photo n'est jamais effacée par
  // mégarde.
  const binaryFieldKeys = computed(() => props.fields.filter(field => field.type === 'binary').map(field => field.key));
  watch(
    [() => props.resourceKey, () => localModel.value?.id, isMultiEdit, () => binaryFieldKeys.value.join(',')],
    async ([resource, id, multiEdit]) => {
      if (multiEdit || !resource || typeof id !== 'number') return;
      const missing = binaryFieldKeys.value.filter(key => !(key in localModel.value));
      if (!missing.length) return;
      let record: Record<string, unknown>;
      try {
        record = await api.fetchGenericItem(resource, id);
      } catch {
        return;
      }
      if (!record || localModel.value?.id !== id) return;
      const loaded = missing.filter(key => !(key in localModel.value) && key in record);
      if (!loaded.length) return;
      for (const key of loaded) {
        localModel.value[key] = record[key];
        initialModelValue.value[key] = clone(record[key]);
        pristineModel[key] = clone(record[key]);
      }
      oldLocalModelStr = JSON.stringify(localModel.value);
      pristineValues.value = { ...pristineModel };
      pristineSnapshot.value = trackedSnapshot(pristineModel);
    },
    { immediate: true },
  );

  const isDirty = computed(() => isEditableForm.value && trackedSnapshot(localModel.value) !== pristineSnapshot.value);
  const isCreating = computed(() => !isMultiEdit.value && !localModel.value?.id);

  // Validation générique des champs requis (required=true ou requiredExpr) au moment de la
  // soumission — nécessaire en plus de la validation HTML5 native des <input required> car un widget
  // en collection (OwnedRelationField, « au moins une ligne requise », voir Teacher.discipline_lines)
  // ne porte aucun <input> natif à valider, et un champ placé sur un onglet non actif n'est même pas
  // rendu dans le DOM : la validation native ne peut couvrir ni l'un ni l'autre cas. Ignorée en
  // édition groupée : seuls les champs explicitement modifiés y sont soumis (payload partiel).
  // Retourne false après avoir ouvert le chemin du champ en défaut (`open` : onglets, groupes
  // repliables), affiché l'erreur sous le champ (aria-invalid + aria-describedby, RGAA 11.10, 11.11),
  // notifié (annoncé par les lecteurs d'écran) et donné le focus au champ (`focus`).
  function validateRequiredFields(layout: LayoutElement[], open: (path: LayoutPathStep[]) => void, focus: (key: string) => void): boolean {
    if (isMultiEdit.value) return true;
    const invalid = findFirstInvalidRequiredField(layout, localModel.value);
    if (!invalid) return true;
    open(invalid.path);
    const message = $gettext('Le champ « %{label} » est obligatoire.', { label: invalid.label });
    fieldErrors[invalid.key] = message;
    refusedValues.delete(invalid.key);
    notificationStore.showNotification('error', message);
    nextTick(() => focus(invalid.key));
    return false;
  }

  // Enregistrement refusé par la validation du serveur (`VALIDATION_ERROR` avec `details.fields`,
  // services/apiError.ts — schéma Pydantic de la ressource, core/error_handlers.py) : chaque champ
  // que la fiche affiche passe en erreur, avec le MÊME rendu que les champs obligatoires ci-dessus
  // (message sous le champ, aria-invalid, aria-describedby) ; le chemin du premier (onglet, groupe
  // repliable) est ouvert et il reçoit le focus. La notification ne répète pas les messages déjà
  // placés sous leurs champs : une phrase courte, suivie des messages des champs que la fiche
  // n'affiche pas (absents de la mise en page ou masqués), qui n'ont pas d'autre place. Rend `false`
  // (rien affiché) pour toute autre erreur, ou si aucun champ cité n'est affiché : l'appelant la
  // montre alors telle quelle (showError, message complet du serveur).
  function showServerFieldErrors(error: unknown, layout: LayoutElement[], open: (path: LayoutPathStep[]) => void, focus: (key: string) => void): boolean {
    if (!isApiError(error, 'VALIDATION_ERROR') || error.handled || error.fields.length === 0) return false;
    const displayed = displayedFieldKeys(layout, localModel.value);
    const shown = error.fields.filter(entry => displayed.has(entry.field));
    if (shown.length === 0) return false;
    clearFieldErrors();
    for (const entry of shown) {
      // Deux erreurs sur un même champ (ex. : deux lignes d'une liste intégrée) : messages cumulés.
      fieldErrors[entry.field] = fieldErrors[entry.field] ? `${fieldErrors[entry.field]} ${entry.message}` : entry.message;
      refusedValues.set(entry.field, JSON.stringify(normalizeForDirtyCheck(localModel.value?.[entry.field])));
    }
    const shownKeys = new Set(shown.map(entry => entry.field));
    const first = findLayoutFieldPath(layout, (elem) => shownKeys.has(elem.key) && displayed.has(elem.key));
    if (first) {
      open(first.path);
      nextTick(() => focus(first.key));
    }
    const others = [...new Set(error.fields.filter(entry => !displayed.has(entry.field)).map(entry => entry.message))];
    const summary = $ngettext(
      'Enregistrement refusé : un champ est à corriger.',
      'Enregistrement refusé : %{count} champs sont à corriger.',
      shownKeys.size,
      { count: shownKeys.size },
    );
    notificationStore.showNotification('error', [summary, ...others].join('\n'));
    return true;
  }

  // Construit ce qui est envoyé (et, hors édition groupée, fait de la saisie le nouvel état local —
  // comportement historique de la soumission).
  function buildSubmitPayload(): Model {
    if (isMultiEdit.value) {
      const submitPayload: Model = {};
      props.fields.forEach(field => {
        if (field.resource && field.parentField) return;
        const key = field.key;
        const current = localModel.value[key];
        const initial = initialModelValue.value[key];
        if ((current !== undefined || initial !== undefined) && current !== initial) submitPayload[key] = current;
      });
      return submitPayload;
    }
    initialModelValue.value = clone(localModel.value);
    emitModel(localModel.value);
    // Les relations 1-N "possédées" (OwnedRelationField, ex: discipline_line_ids) sont soumises ici
    // avec le reste du formulaire, sous forme de "commandes" à la Odoo (un dict par ligne : {id,
    // ...champs} pour garder/modifier, {...champs} sans id pour créer — tout id rattaché mais absent
    // de la liste est supprimé) : voir OwnedRelationField.vue et
    // CRUDMixin._apply_owned_collection_commands (base.py, architecture.md 15.J).
    //
    // Restreint aux champs de la fiche (+ id) plutôt que localModel tel quel : localModel est une
    // copie du GET, qui inclut aussi les champs calculés en lecture seule (@exposed sans setter, ex:
    // student_ids) — jamais déclarés comme champs de CE formulaire. Les réémettre ferait planter
    // CRUDMixin.update() avec une AttributeError brute plutôt qu'une erreur métier claire.
    const submitPayload: Model = { id: localModel.value.id };
    props.fields.forEach(field => {
      if (field.key in localModel.value) submitPayload[field.key] = localModel.value[field.key];
    });
    return submitPayload;
  }

  // Revient à l'état enregistré (la saisie redescend au parent par le watch sur localModel).
  function discardChanges() {
    localModel.value = clone(pristineModel);
  }

  return {
    localModel,
    initialModelValue,
    pristineValues,
    isEditableForm,
    isMultiEdit,
    isDirty,
    isCreating,
    fieldErrors,
    resetPristine,
    validateRequiredFields,
    showServerFieldErrors,
    buildSubmitPayload,
    discardChanges,
  };
}
