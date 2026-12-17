<template>
  <!-- Grille interactive de saisie des vœux (panneau « PreferenceGrid »), à côté de la liste des
       ressources : la ressource suivie est celle sélectionnée dans l'écran générique. -->
  <main class="main-layout">
    <PreferenceGrid
      :teachers="teachers"
      :nonTeachingStaffs="nonTeachingStaffs"
      :classrooms="classrooms"
      :divisions="divisions"
      :timeslots="timeslots"
      :courses="courses"
      :schools="host.schools.value"
      :resourceTypeProp="resourceKey === 'teachers' ? 'Teacher' : (resourceKey === 'non_teaching_staffs' ? 'NonTeachingStaff' : (resourceKey === 'classrooms' ? 'Classroom' : (resourceKey === 'divisions' ? 'Division' : (resourceKey === 'courses' ? 'Course' : 'Teacher'))))"
      :resourceIdProp="selectedIds && selectedIds.length === 1 ? selectedIds[0] : (record && record.id ? record.id : null)"
      :resourceIdsProp="selectedIds || []"
      :hideSelectors="['teachers_preferences_tab', 'non_teaching_staffs_preferences_tab', 'classrooms_preferences_tab', 'divisions_preferences_tab', 'courses_preferences_tab'].includes(leafId as string)"
      :hideWeekSelectorProp="panel.gridConfig?.hideWeekSelector || false"
      :hidePeriodSelectorProp="panel.gridConfig?.hidePeriodSelector || false"
    />
  </main>
</template>

<script setup lang="ts">
import { defineAsyncComponent } from 'vue';
import { getAppHost } from '../registry';
import { courses, timeslots, teachers, nonTeachingStaffs, divisions, classrooms } from './timetable';

defineProps<{ panel: any }>();

const PreferenceGrid = defineAsyncComponent(() => import('./components/PreferenceGrid.vue'));

const host = getAppHost();
const { resourceKey, selectedIds, record, leafId } = host.selection;
</script>
