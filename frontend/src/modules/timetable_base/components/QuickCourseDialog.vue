<template>
  <!-- Création rapide après avoir dessiné une plage sur la grille (archive/proposition_visualiseur_evolutions.md
       § 6 ; spec.md, « Créer un cours en dessinant ») : matière, classes, enseignants, semaine ; la
       plage donne le créneau et la durée. « Plus d'options… » ouvre la fiche complète du cours. -->
  <BaseModal
    :modelValue="!!creation"
    :title="title"
    max-width="460px"
    initial-focus=".quick-course-subject input"
    @update:modelValue="!$event && $emit('cancel')"
  >
    <div v-if="creation" class="quick-course">
      <label class="qc-label">{{ $gettext('Matière') }}</label>
      <SearchableSelect
        v-model="values.subject_id"
        class="quick-course-subject"
        :options="subjectOptions"
        :placeholder="$gettext('-- Aucune matière --')"
        :ariaLabel="$gettext('Matière')"
      />
      <label class="qc-label">{{ $gettext('Classes') }}</label>
      <SearchableMultiSelect v-model="values.division_ids" :options="divisionOptions" :ariaLabel="$gettext('Classes')" />
      <label class="qc-label">{{ $gettext('Enseignants') }}</label>
      <SearchableMultiSelect v-model="values.teacher_ids" :options="teacherOptions" :ariaLabel="$gettext('Enseignants')" />
      <span class="qc-label">{{ $gettext('Durée') }}</span>
      <span class="qc-value">{{ durationLabel }} <small>{{ $gettext('de la plage dessinée') }}</small></span>
      <span class="qc-label" :id="weekLabelId">{{ $gettext('Semaine') }}</span>
      <span class="qc-segment" role="radiogroup" :aria-labelledby="weekLabelId">
        <button
          v-for="opt in WEEKS"
          :key="opt.value"
          type="button"
          role="radio"
          :class="{ 'is-current': values.week_type === opt.value }"
          :aria-checked="values.week_type === opt.value ? 'true' : 'false'"
          @click="values.week_type = opt.value"
        >{{ opt.label }}</button>
      </span>
    </div>

    <template #footer>
      <button type="button" class="qc-more" @click="$emit('more', { ...values })">{{ $gettext('Plus d\'options…') }}</button>
      <span class="qc-spacer"></span>
      <BaseButton variant="secondary" @click="$emit('cancel')">{{ $gettext('Annuler') }}</BaseButton>
      <BaseButton variant="primary" @click="$emit('create', { ...values })">{{ $gettext('Créer et placer') }}</BaseButton>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
import { computed, reactive, watch } from 'vue';
import BaseModal from '../../../components/BaseModal.vue';
import BaseButton from '../../../components/BaseButton.vue';
import SearchableSelect from '../../../components/SearchableSelect.vue';
import SearchableMultiSelect from '../../../components/SearchableMultiSelect.vue';
import type { GridChoice, Subject, Timeslot } from '../types';
import type { PendingCreation } from '../timetable';
import { dayOfWeekLabel } from '../../../utils/date';
import { formatDuration, formatTime } from '../../../utils/format';
import { $gettext } from '../../../i18n';

const props = defineProps<{
  creation: PendingCreation | null;
  timeslots: Timeslot[];
  subjects: Subject[];
  divisions: GridChoice[];
  teachers: GridChoice[];
}>();

defineEmits<{
  (e: 'cancel'): void;
  (e: 'create', values: PendingCreation['defaults']): void;
  (e: 'more', values: PendingCreation['defaults']): void;
}>();

const WEEKS: { value: 'W' | 'A' | 'B'; label: string }[] = [
  { value: 'W', label: $gettext('Hebdo.') },
  { value: 'A', label: $gettext('Sem. A') },
  { value: 'B', label: $gettext('Sem. B') },
];
const weekLabelId = `qc-week-${Math.random().toString(36).slice(2, 8)}`;

const values = reactive<PendingCreation['defaults']>({ subject_id: null, division_ids: [], teacher_ids: [], week_type: 'W' });
watch(() => props.creation, (creation) => {
  if (creation) Object.assign(values, { ...creation.defaults, division_ids: [...creation.defaults.division_ids], teacher_ids: [...creation.defaults.teacher_ids] });
}, { immediate: true });

const subjectOptions = computed(() => props.subjects.map((s) => ({ value: s.id, label: s.name || s.display_name || '' })));
const divisionOptions = computed(() => props.divisions.map((d) => ({ value: d.id, label: d.display_name ?? '' })));
const teacherOptions = computed(() => props.teachers.map((t) => ({ value: t.id, label: t.display_name ?? '' })));

const durationLabel = computed(() => formatDuration(props.creation?.durationMinutes || 0));
const title = computed(() => {
  const creation = props.creation;
  const ts = creation ? props.timeslots.find(t => t.id === creation.timeslotId) : undefined;
  if (!creation || !ts) return $gettext('Nouveau cours');
  const start = ts.minutes_from_midnight;
  return $gettext('Nouveau cours · %{slot}', {
    slot: `${dayOfWeekLabel(ts.day_of_week)} ${formatTime(start, { padHour: false })} – ${formatTime(start + creation.durationMinutes, { padHour: false })}`,
  });
});
</script>

<style scoped>
.quick-course { display: grid; grid-template-columns: 96px 1fr; gap: 10px 12px; align-items: center; }
.qc-label { font-size: var(--text-sm); color: var(--color-text-secondary); }
.qc-value { font-weight: 600; }
.qc-value small { font-weight: 400; color: var(--color-text-muted); margin-left: 6px; }
.qc-segment { justify-self: start; display: inline-flex; border: 1px solid var(--color-border-strong); border-radius: var(--radius-control); overflow: hidden; }
.qc-segment button { padding: 0 12px; height: 30px; border: 0; background: var(--color-surface); font: inherit; font-size: var(--text-sm); cursor: pointer; color: var(--color-text-secondary); }
.qc-segment button + button { border-left: 1px solid var(--color-border); }
.qc-segment button.is-current { background: var(--color-accent-subtle); color: var(--color-text); font-weight: 600; }
.qc-more { border: 0; background: none; color: var(--color-accent); font: inherit; font-weight: 600; cursor: pointer; padding: 0; }
.qc-spacer { flex: 1; }
</style>
