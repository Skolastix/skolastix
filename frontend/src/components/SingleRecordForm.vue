<template>
  <!-- Fiche d'un enregistrement unique, sans liste (ui.json : `component: "SingleRecordForm"`,
       `resourceKey`, `recordId`) — ex. la page de réglages (architecture.md § 28.I). Charge
       l'enregistrement, l'affiche dans GenericForm, l'enregistre d'un seul coup. -->
  <div class="single-record-form">
    <div v-if="loading" class="loader-container">
      <div class="spinner"></div>
      <span>{{ $gettext('Chargement en cours...') }}</span>
    </div>
    <div v-else-if="loadError" class="pref-placeholder">
      <div class="placeholder-title">{{ loadError }}</div>
    </div>
    <GenericForm
      v-else-if="record"
      v-model="record"
      :title="title"
      :fields="fields"
      :inline="true"
      :formConfig="effectiveFormConfig"
      :resourceKey="panel.resourceKey"
      :saveHandler="save"
    />
  </div>
</template>

<script setup lang="ts">
// Panneau générique « fiche unique ». Sans `formConfig.fields`, la disposition se déduit des champs :
// ceux qui déclarent un groupe (`formGroup`, publié par le serveur) sont rangés dans des groupes
// titrés, dans l'ordre de première apparition ; les autres suivent, hors groupe. `invalidates` :
// ressources dont les caches sont aussi périmés après un enregistrement (la page de réglages écrit
// dans `system_settings`, que d'autres écrans lisent).
import { computed, onMounted, ref, watch } from 'vue';
import GenericForm from './GenericForm.vue';
import * as api from '../services/api';
import { errorMessage } from '../services/apiError';
import { useNotificationStore } from '../stores/notifications';
import { $gettext } from '../i18n';
import type { ScreenField, ScreenPanelConfig } from '../composables/screenFields';
import type { FormConfig, FormElement } from '../types/ui';
import type { FormRecord } from './form/formTypes';

const props = defineProps<{
  panel: ScreenPanelConfig;
  fields: ScreenField[];
  formConfig?: FormConfig;
}>();

// Groupe titré d'une disposition déduite des champs (`formGroup`).
interface GeneratedGroup { id: string; type: 'group'; label: string; col: number; children: FormElement[] }

const notifications = useNotificationStore();
const record = ref<FormRecord | null>(null);
const loading = ref(true);
const loadError = ref('');

const recordId = computed(() => Number(props.panel.recordId ?? 1));
const title = computed(() => props.panel.title || String(record.value?.display_name || ''));
// Ressource de la fiche (`resourceKey` du panneau, toujours déclarée pour ce composant).
const resourceKey = computed(() => props.panel.resourceKey ?? '');

const generatedLayout = computed(() => {
  const groups = new Map<string, GeneratedGroup>();
  const loose: string[] = [];
  for (const field of props.fields) {
    // Rubrique publiée par le serveur (texte), absente pour un champ hors groupe.
    const formGroup = typeof field.formGroup === 'string' ? field.formGroup : undefined;
    if (!formGroup) {
      loose.push(field.key);
      continue;
    }
    let group = groups.get(formGroup);
    if (!group) {
      group = { id: `group_${groups.size + 1}`, type: 'group', label: formGroup, col: 1, children: [] };
      groups.set(formGroup, group);
    }
    group.children.push({ key: field.key });
  }
  return [...groups.values(), ...loose];
});

const effectiveFormConfig = computed(() => {
  const config: FormConfig = { deletable: false, duplicable: false, ...(props.formConfig || {}) };
  if (!config.fields || config.fields.length === 0) config.fields = generatedLayout.value;
  return config;
});

async function load() {
  loading.value = true;
  loadError.value = '';
  try {
    record.value = await api.fetchGenericItem(resourceKey.value, recordId.value);
  } catch (err: unknown) {
    loadError.value = errorMessage(err, $gettext('Impossible de charger la fiche.'));
  } finally {
    loading.value = false;
  }
}

// Un refus du serveur est levé vers GenericForm (saveHandler), qui l'affiche : champ par champ pour
// une erreur de validation, en notification sinon.
async function save(payload: FormRecord): Promise<boolean> {
  record.value = await api.updateGenericItem(resourceKey.value, recordId.value, payload);
  notifications.showNotification('success', $gettext('Modifications enregistrées.'));
  for (const resource of [props.panel.resourceKey, ...(props.panel.invalidates || [])]) {
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resource } }));
  }
  return true;
}

onMounted(load);
watch(() => [props.panel.resourceKey, props.panel.recordId], load);
</script>

<style scoped>
.single-record-form {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}
</style>
