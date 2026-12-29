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
import { useNotificationStore } from '../stores/notifications';
import { $gettext } from '../i18n';

const props = defineProps<{
  panel: any;
  fields: any[];
  formConfig?: Record<string, any>;
}>();

const notifications = useNotificationStore();
const record = ref<Record<string, any> | null>(null);
const loading = ref(true);
const loadError = ref('');

const recordId = computed(() => Number(props.panel.recordId ?? 1));
const title = computed(() => props.panel.title || record.value?.display_name || '');

const generatedLayout = computed(() => {
  const groups = new Map<string, any>();
  const loose: string[] = [];
  for (const field of props.fields) {
    if (!field.formGroup) {
      loose.push(field.key);
      continue;
    }
    if (!groups.has(field.formGroup)) {
      groups.set(field.formGroup, { id: `group_${groups.size + 1}`, type: 'group', string: field.formGroup, col: 1, children: [] });
    }
    groups.get(field.formGroup).children.push({ key: field.key });
  }
  return [...groups.values(), ...loose];
});

const effectiveFormConfig = computed(() => {
  const config: Record<string, any> = { deletable: false, duplicable: false, ...(props.formConfig || {}) };
  if (!config.fields || config.fields.length === 0) config.fields = generatedLayout.value;
  return config;
});

async function load() {
  loading.value = true;
  loadError.value = '';
  try {
    record.value = await api.fetchGenericItem(props.panel.resourceKey, recordId.value);
  } catch (err: any) {
    loadError.value = err.message || $gettext('Impossible de charger la fiche.');
  } finally {
    loading.value = false;
  }
}

async function save(payload: Record<string, any>): Promise<boolean> {
  try {
    record.value = await api.updateGenericItem(props.panel.resourceKey, recordId.value, payload);
    notifications.showNotification('success', $gettext('Modifications enregistrées.'));
    for (const resource of [props.panel.resourceKey, ...(props.panel.invalidates || [])]) {
      window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: resource } }));
    }
    return true;
  } catch (err: any) {
    notifications.showNotification('error', err.message || $gettext('Impossible d\'enregistrer la ressource.'));
    return false;
  }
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
