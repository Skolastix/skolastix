<template>
  <!-- Grille interactive de saisie des vœux (panneau « PreferenceGrid »). La ressource suivie est,
       au choix : celle sélectionnée dans l'écran générique (panneau posé à côté d'une liste), ou
       l'enregistrement ouvert dans un formulaire (panneau affiché dans un onglet, nœud « panel » de
       GenericForm, qui fournit alors `panel.context`). -->
  <main class="main-layout">
    <PreferenceGrid
      :teachers="teachers"
      :nonTeachingStaffs="nonTeachingStaffs"
      :classrooms="classrooms"
      :divisions="divisions"
      :timeslots="timeslots"
      :courses="courses"
      :schools="schoolsList"
      :resourceTypeProp="resourceType"
      :resourceIdProp="resourceId"
      :resourceIdsProp="resourceIds"
      :hideSelectors="hideSelectors"
      :hideWeekSelectorProp="panel.gridConfig?.hideWeekSelector || false"
      :hidePeriodSelectorProp="panel.gridConfig?.hidePeriodSelector || false"
    />
  </main>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue';
import { getAppHost } from '../registry';
import { courses, timeslots, teachers, nonTeachingStaffs, divisions, classrooms, schoolsList } from './timetable';
import { useSchoolsList } from './useTimetableLists';
import type { ModulePanel } from './formResourceSelection';

const props = defineProps<{ panel: ModulePanel }>();

const PreferenceGrid = defineAsyncComponent(() => import('./components/PreferenceGrid.vue'));

const host = getAppHost();
useSchoolsList();
const { resourceKey: selectionResourceKey, selectedIds, record } = host.selection;

type ResourceType = 'Teacher' | 'NonTeachingStaff' | 'Classroom' | 'Division' | 'Course';
const RESOURCE_TYPES: Record<string, ResourceType> = {
  teachers: 'Teacher',
  non_teaching_staffs: 'NonTeachingStaff',
  classrooms: 'Classroom',
  divisions: 'Division',
  courses: 'Course',
};

// Contexte fourni par un formulaire (nœud « panel ») prioritaire sur la sélection de l'écran.
const context = computed(() => props.panel?.context);
const resourceType = computed<ResourceType>(() => RESOURCE_TYPES[context.value?.resourceKey ?? selectionResourceKey.value] || 'Teacher');
// Identifiants des enregistrements choisis : des nombres pour ces ressources (clé primaire entière).
const resourceIds = computed(() => ((context.value ? context.value.recordIds : selectedIds.value) || []) as number[]);
const resourceId = computed(() => {
  if (context.value) return resourceIds.value.length === 1 ? resourceIds.value[0] : null;
  if (selectedIds.value && selectedIds.value.length === 1) return resourceIds.value[0];
  return record.value && typeof record.value.id === 'number' && record.value.id ? record.value.id : null;
});

// Sélecteurs de ressource de la grille inutiles quand la ressource est déjà choisie ailleurs (liste
// à côté, ou fiche ouverte) : `gridConfig.hideSelectors` le dit dans ui.json ; à défaut, masqués
// dans une fiche (contexte fourni).
const hideSelectors = computed(() => props.panel?.gridConfig?.hideSelectors ?? !!context.value);
</script>
