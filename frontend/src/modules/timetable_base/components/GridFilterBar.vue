<template>
  <!-- Barre de filtres de la grille (spec.md, « Filtres Cumulatifs » § 5). Dans le visualiseur, elle
       ne garde que les ressources ; semaines, période, présentation et aides au placement passent
       dans le panneau de réglages (GridSettingsPanel.vue), rappelés par des puces quand semaines
       ou période filtrent les cours. En mode vœux, semaine et période restent en ligne : elles
       servent à la saisie. -->
  <div class="filter-bar">
    <!-- Téléphone : les filtres de ressources sont rangés dans un tiroir bas (.phone-sheet, main.css),
         ouvert par ce bouton qui rappelle la sélection. Au-delà, bouton et en-tête sont masqués et le
         tiroir s'efface (display: contents) : la barre reste telle quelle. -->
    <button type="button" class="filters-toggle" :aria-expanded="filtersOpen ? 'true' : 'false'" @click="filtersOpen = true">
      <BaseIcon name="search" /> <span class="filters-toggle-label">{{ selectionSummary || $gettext('Filtres') }}</span>
    </button>
    <div v-if="filtersOpen" class="filter-drawer-backdrop" aria-hidden="true" @click="filtersOpen = false"></div>
    <div class="filter-drawer phone-sheet" :class="{ 'is-open': filtersOpen }" @keydown.esc="filtersOpen = false">
    <div class="filter-drawer-header">
      <span>{{ $gettext('Filtres') }}</span>
      <button type="button" class="filter-chip-x" :aria-label="$gettext('Fermer')" @click="filtersOpen = false"><BaseIcon name="x" /></button>
    </div>
    <div class="filter-item" v-if="!hideSchoolSelector && schools && schools.length > 1">
      <label :for="`${uid}-school`">{{ $gettext('Établissement') }}</label>
      <select
        :id="`${uid}-school`"
        :value="schoolId === null ? '' : schoolId"
        @change="$emit('update:schoolId', ($event.target as HTMLSelectElement).value ? Number(($event.target as HTMLSelectElement).value) : null)"
        class="select-custom"
      >
        <option value="">{{ $gettext('Tous') }}</option>
        <option v-for="s in schools" :key="s.id" :value="s.id">{{ s.name }}</option>
      </select>
    </div>

    <template v-if="mode === 'timetable' || (mode === 'preference' && !hideResourceSelectors)">
      <ResourceFilterPicker
        v-for="rt in resourceTypes"
        :key="rt.key"
        :label="rt.label"
        :icon="rt.icon"
        :allLabel="rt.allLabel"
        :options="rt.options"
        :modelValue="rt.selected"
        :pendingCounts="pendingCounts[rt.key] || {}"
        @update:modelValue="(ids: number[]) => emitUpdateForType(rt.key, ids)"
      />
    </template>
    </div>

    <template v-if="mode === 'preference'">
      <div class="filter-item" v-if="!hideWeekSelector">
        <label :for="`${uid}-week`">{{ $gettext('Semaine') }}</label>
        <select
          :id="`${uid}-week`"
          :value="weekType"
          @change="$emit('update:weekType', ($event.target as HTMLSelectElement).value as 'W' | 'A' | 'B')"
          class="select-custom select-small"
        >
          <option value="W">{{ $gettext('Toutes') }}</option>
          <option value="A">{{ $gettext('Semaine A') }}</option>
          <option value="B">{{ $gettext('Semaine B') }}</option>
        </select>
      </div>

      <div class="filter-item periods-group" v-if="!hidePeriodSelector">
        <label :for="`${uid}-period`">{{ $gettext('Période') }}</label>
        <select :id="`${uid}-period`" :value="periodTypeId === null ? '' : periodTypeId" @change="onPeriodTypeSelect" class="select-custom select-small">
          <option value="">{{ $gettext('Annuelle') }}</option>
          <option v-for="pt in filteredPeriodTypes" :key="pt.id" :value="pt.id">
            {{ pt.label || pt.name }}
          </option>
        </select>

        <div class="periods-checkboxes" v-if="periodTypeId && periodsOfType.length > 0">
          <label v-for="p in periodsOfType" :key="p.id" class="checkbox-wrapper">
            <input
              type="checkbox"
              :value="p.id"
              :checked="periodIds.includes(p.id)"
              @change="onPeriodCheckboxToggle(p.id, $event)"
              class="checkbox-custom"
            />
            <span class="checkbox-text">{{ p.name }}</span>
          </label>
        </div>
      </div>
    </template>

    <div class="filter-spacer"></div>

    <template v-if="mode === 'timetable'">
      <!-- Puces des filtres cachés dans le panneau de réglages (la croix rétablit le défaut). -->
      <span v-if="weekType !== 'W'" class="filter-chip" :class="`filter-chip-week-${weekType}`">
        {{ weekType === 'A' ? $gettext('Semaine A seule') : $gettext('Semaine B seule') }}
        <button type="button" class="filter-chip-x" :aria-label="$gettext('Afficher les deux semaines')" @click="$emit('update:weekType', 'W')"><BaseIcon name="x" /></button>
      </span>
      <!-- Ciblage automatique actif (réglage du panneau) : visible sans l'ouvrir, sa croix le coupe
           (archive/proposition_visualiseur_evolutions.md § 5). -->
      <span v-if="showAutoTargetToggle && gridStore.autoTarget" class="filter-chip">
        {{ $gettext('Ciblage auto') }}
        <button type="button" class="filter-chip-x" :aria-label="$gettext('Désactiver le ciblage auto')" @click="gridStore.autoTarget = false"><BaseIcon name="x" /></button>
      </span>
      <span v-if="shownDaysLabel" class="filter-chip">
        {{ shownDaysLabel }}
        <button type="button" class="filter-chip-x" :aria-label="$gettext('Afficher tous les jours')" @click="gridStore.hiddenDays = []"><BaseIcon name="x" /></button>
      </span>
      <span v-if="periodTypeId !== null && selectedPeriodNames" class="filter-chip">
        {{ selectedPeriodNames }}
        <button type="button" class="filter-chip-x" :aria-label="$gettext('Afficher toute l\'année')" @click="resetPeriod"><BaseIcon name="x" /></button>
      </span>
    </template>

    <slot name="actions"></slot>

    <GridSettingsPanel
      v-if="mode === 'timetable'"
      :weekType="weekType"
      :periodTypeId="periodTypeId"
      :periodIds="periodIds"
      :periodTypes="hidePeriodSelector ? [] : filteredPeriodTypes"
      :periods="schoolPeriods"
      :showAutoTargetToggle="showAutoTargetToggle"
      :showPlacementAssistantToggle="showPlacementAssistantToggle"
      :days="days"
      @update:weekType="$emit('update:weekType', $event)"
      @update:periodTypeId="$emit('update:periodTypeId', $event)"
      @update:periodIds="$emit('update:periodIds', $event)"
    >
      <template v-if="$slots['settings-extra']" #extra><slot name="settings-extra"></slot></template>
    </GridSettingsPanel>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, useId } from 'vue';
import BaseIcon from '../../../components/BaseIcon.vue';
import GridSettingsPanel from './GridSettingsPanel.vue';
import ResourceFilterPicker from './ResourceFilterPicker.vue';
import { $gettext } from '../../../i18n';
import { useGridStore } from '../stores/grid';
import type { GridChoice, GridPeriod, NamedRecord } from '../types';

const gridStore = useGridStore();

const uid = `gfb-${useId()}`;

const props = withDefaults(defineProps<{
  mode?: 'timetable' | 'preference';
  schools?: NamedRecord[];
  teachers?: GridChoice[];
  nonTeachingStaffs?: (GridChoice & { first_name: string; last_name: string })[];
  divisions?: GridChoice[];
  classrooms?: GridChoice[];
  periodTypes?: NamedRecord[];
  periods?: GridPeriod[];
  
  selectedTeacherIds?: number[];
  selectedNonTeachingStaffIds?: number[];
  selectedDivisionIds?: number[];
  selectedClassroomIds?: number[];
  // Filtre « Élèves » : la liste (vide sans droit de lecture, et le sélecteur disparaît).
  students?: { id: number; label: string; division: string; school_id: number | null }[];
  selectedStudentIds?: number[];
  
  schoolId?: number | null;
  weekType?: 'W' | 'A' | 'B';
  periodTypeId?: number | null;
  periodIds?: number[];
  
  hideResourceSelectors?: boolean;
  hideSchoolSelector?: boolean;
  hideWeekSelector?: boolean;
  hidePeriodSelector?: boolean;
  showAutoTargetToggle?: boolean;
  showPlacementAssistantToggle?: boolean;
  // Cours à placer par ressource, par type (teacher, non_teaching_staff, division, classroom).
  pendingCounts?: Record<string, Record<number, number>>;
  // Jours de la grille (tous), pour le réglage « Jours » et sa puce.
  days?: { value: number; label: string }[];
}>(), {
  mode: 'timetable',
  schools: () => [],
  teachers: () => [],
  nonTeachingStaffs: () => [],
  divisions: () => [],
  classrooms: () => [],
  periodTypes: () => [],
  periods: () => [],
  selectedTeacherIds: () => [],
  selectedNonTeachingStaffIds: () => [],
  selectedDivisionIds: () => [],
  selectedClassroomIds: () => [],
  students: () => [],
  selectedStudentIds: () => [],
  schoolId: null,
  weekType: 'W',
  periodTypeId: null,
  periodIds: () => [],
  hideResourceSelectors: false,
  hideSchoolSelector: false,
  hideWeekSelector: false,
  hidePeriodSelector: false,
  showAutoTargetToggle: true,
  showPlacementAssistantToggle: true,
  pendingCounts: () => ({}),
  days: () => [],
});

const emit = defineEmits<{
  (e: 'update:selectedTeacherIds', value: number[]): void;
  (e: 'update:selectedNonTeachingStaffIds', value: number[]): void;
  (e: 'update:selectedDivisionIds', value: number[]): void;
  (e: 'update:selectedClassroomIds', value: number[]): void;
  (e: 'update:selectedStudentIds', value: number[]): void;
  (e: 'update:schoolId', value: number | null): void;
  (e: 'update:weekType', value: 'W' | 'A' | 'B'): void;
  (e: 'update:periodTypeId', value: number | null): void;
  (e: 'update:periodIds', value: number[]): void;
}>();

// Filter resources by schoolId if set
const filteredTeachers = computed(() => {
  if (!props.schoolId) return props.teachers;
  return props.teachers.filter(t => t.school_id === props.schoolId);
});

const filteredNonTeachingStaffs = computed(() => {
  if (!props.schoolId) return props.nonTeachingStaffs;
  return props.nonTeachingStaffs.filter(s => s.school_id === props.schoolId).map((s) => ({...s, name: s.first_name + ' ' + s.last_name}));
});

const filteredDivisions = computed(() => {
  if (!props.schoolId) return props.divisions;
  return props.divisions.filter(d => d.school_id === props.schoolId);
});

const filteredClassrooms = computed(() => {
  if (!props.schoolId) return props.classrooms;
  return props.classrooms.filter(c => c.school_id === props.schoolId);
});

const toOptions = (list: GridChoice[]) => list.map((r) => ({ id: r.id, label: r.display_name || r.name || String(r.id) }));

// Élèves groupés par classe (la liste arrive triée par classe puis par nom, timetable.ts).
const studentOptions = computed(() => (props.schoolId ? props.students.filter(s => s.school_id === props.schoolId) : props.students)
  .map(s => ({ id: s.id, label: s.label, group: s.division })));

const resourceTypes = computed(() => [
  { key: 'teacher', label: $gettext('Enseignants'), icon: 'teacher', allLabel: $gettext('Tous'), options: toOptions(filteredTeachers.value), selected: props.selectedTeacherIds },
  { key: 'non_teaching_staff', label: $gettext('Personnels'), icon: 'briefcase', allLabel: $gettext('Tous'), options: toOptions(filteredNonTeachingStaffs.value), selected: props.selectedNonTeachingStaffIds },
  { key: 'division', label: $gettext('Classes'), icon: 'users', allLabel: $gettext('Toutes'), options: toOptions(filteredDivisions.value), selected: props.selectedDivisionIds },
  { key: 'classroom', label: $gettext('Salles'), icon: 'building', allLabel: $gettext('Toutes'), options: toOptions(filteredClassrooms.value), selected: props.selectedClassroomIds },
  ...(props.mode === 'timetable' && props.students.length > 0
    ? [{ key: 'student', label: $gettext('Élèves'), icon: 'graduation-cap', allLabel: $gettext('Aucun'), options: studentOptions.value, selected: props.selectedStudentIds }]
    : []),
]);

// Tiroir des filtres (téléphone) et rappel de la sélection sur son bouton (« 6A », « Prof X, 6B »).
const filtersOpen = ref(false);
const selectionSummary = computed(() => resourceTypes.value
  .flatMap((rt) => rt.options.filter((o) => rt.selected.includes(o.id)).map((o) => o.label))
  .join(', '));

function emitUpdateForType(type: string, ids: number[]) {
  if (type === 'teacher') emit('update:selectedTeacherIds', ids);
  if (type === 'non_teaching_staff') emit('update:selectedNonTeachingStaffIds', ids);
  if (type === 'division') emit('update:selectedDivisionIds', ids);
  if (type === 'classroom') emit('update:selectedClassroomIds', ids);
  if (type === 'student') emit('update:selectedStudentIds', ids);
}

// Period types selection logic
const filteredPeriodTypes = computed(() => {
  let relevantPeriods = props.periods;
  if (props.schoolId) {
    relevantPeriods = relevantPeriods.filter(p => p.school_id === props.schoolId);
  }
  const activePtIds = Array.from(new Set(relevantPeriods.map(p => p.period_type_id)));
  return props.periodTypes.filter(pt => activePtIds.includes(pt.id));
});

// Périodes de l'établissement choisi (toutes sans établissement).
const schoolPeriods = computed(() => props.schoolId ? props.periods.filter(p => p.school_id === props.schoolId) : props.periods);

// Puce « T1, T2 » : périodes cochées du type choisi.
const selectedPeriodNames = computed(() => schoolPeriods.value
  .filter(p => p.period_type_id === props.periodTypeId && props.periodIds.includes(p.id))
  .map(p => p.name)
  .join(', '));

// Puce des jours masqués : les jours encore affichés, abrégés (« Lun., mar., jeu., ven. »).
const shownDaysLabel = computed(() => {
  if (!props.days.some(d => gridStore.hiddenDays.includes(d.value))) return '';
  const shown = props.days.filter(d => !gridStore.hiddenDays.includes(d.value));
  if (!shown.length) return '';
  return shown
    .map((d, index) => {
      const short = `${d.label.slice(0, 3)}.`;
      return index === 0 ? short : short.toLocaleLowerCase();
    })
    .join(', ');
});

function resetPeriod() {
  emit('update:periodTypeId', null);
  emit('update:periodIds', []);
}

const periodsOfType = computed(() => {
  if (!props.periodTypeId) return [];
  let relevantPeriods = props.periods;
  if (props.schoolId) {
    relevantPeriods = relevantPeriods.filter(p => p.school_id === props.schoolId);
  }
  return relevantPeriods.filter(p => p.period_type_id === props.periodTypeId);
});

function onPeriodTypeSelect(event: Event) {
  const val = (event.target as HTMLSelectElement).value;
  const pTypeId = val ? Number(val) : null;
  emit('update:periodTypeId', pTypeId);
  
  if (pTypeId) {
    // Select all periods of this type by default
    const associatedPeriods = props.periods.filter(p => p.period_type_id === pTypeId);
    emit('update:periodIds', associatedPeriods.map(p => p.id));
  } else {
    emit('update:periodIds', []);
  }
}

function onPeriodCheckboxToggle(pId: number, event: Event) {
  const isChecked = (event.target as HTMLInputElement).checked;
  let newIds = [...props.periodIds];
  
  if (isChecked) {
    if (!newIds.includes(pId)) {
      newIds.push(pId);
    }
  } else {
    // Constraint: must keep at least one checked period
    if (newIds.length > 1) {
      newIds = newIds.filter(id => id !== pId);
    } else {
      // Force keep the checkbox checked in DOM by toggling checked state back
      (event.target as HTMLInputElement).checked = true;
    }
  }
  emit('update:periodIds', newIds);
}
</script>

<style scoped>
.filter-bar {
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  gap: 10px 14px;
  padding: 9px 14px;
  /* Fond blanc, comme la barre latérale du visualiseur (pas de fond teinté) ; un seul filet
     dessous : la barre est posée en haut d'un panneau nu ou d'une carte (SplitPanel.vue). */
  background-color: var(--color-surface);
  border-bottom: 1px solid var(--color-border);
  align-items: center;
}

/* Puces des filtres cachés (semaines, période). Semaine : couleurs des pastilles A et B des cartes
   de cours (CourseCard.vue). */
.filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 26px;
  padding: 0 3px 0 10px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--color-accent-border);
  background: var(--color-accent-subtle);
  color: var(--color-accent-hover, var(--color-accent));
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
}

.filter-chip-week-A {
  background: rgba(14, 165, 233, 0.2);
  border-color: rgba(2, 132, 199, 0.45);
  color: rgb(2, 132, 199);
}

.filter-chip-week-B {
  background: rgba(245, 158, 11, 0.2);
  border-color: rgba(180, 83, 9, 0.4);
  color: rgb(180, 83, 9);
}

.filter-chip-x {
  width: 20px;
  height: 20px;
  display: inline-grid;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: inherit;
  cursor: pointer;
  padding: 0;
  --icon-size: 12px;
}

.filter-chip-x:hover {
  background: rgba(0, 0, 0, 0.08);
}

.filter-spacer {
  flex: 1 0 0;
}

/* Tiroir des filtres : sans effet au-delà du téléphone. */
.filter-drawer { display: contents; }
.filters-toggle, .filter-drawer-header, .filter-drawer-backdrop { display: none; }
@media (max-width: 639px) {
  .filters-toggle {
    display: inline-flex; align-items: center; gap: 6px; min-width: 0; flex: 1 1 auto;
    min-height: var(--target-min); padding: 0 12px;
    border: 1px solid var(--color-border-control); border-radius: var(--radius-control);
    background: var(--color-surface); color: var(--color-text); font: inherit; font-weight: 600; cursor: pointer;
  }
  .filters-toggle-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .filter-drawer { display: none; }
  .filter-drawer.is-open {
    display: flex; flex-direction: column; align-items: stretch; gap: 12px;
    z-index: 5000; padding: 12px 16px 20px; background: var(--color-surface);
  }
  .filter-drawer-header { display: flex; align-items: center; justify-content: space-between; font-weight: 600; }
  .filter-drawer-backdrop { display: block; position: fixed; inset: 0; z-index: 4999; }
}

.filter-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.filter-item > label {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-secondary);
}

.periods-group {
  flex-grow: 1;
}

.periods-checkboxes {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-left: 12px;
  padding-left: 12px;
  border-left: 1px solid var(--color-border);
}

.checkbox-wrapper {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  font-size: 12px;
  color: var(--color-text-secondary);
}

.checkbox-custom {
  cursor: pointer;
  accent-color: var(--color-accent);
}

.checkbox-text {
  user-select: none;
}
</style>
