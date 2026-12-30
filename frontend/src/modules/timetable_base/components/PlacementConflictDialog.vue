<template>
  <!-- Fenêtre de conflit au dépôt (specs/archive/proposition_visualiseur_evolutions.md § 3 ; spec.md,
       « Déposer un cours sur un créneau occupé ») : les cours qui gênent, la ressource qu'ils
       partagent avec le cours déposé, et ce qu'on peut faire — retirer et placer (avec, si un module
       le fournit, le replacement automatique des cours retirés), ou échanger quand un seul cours de
       même durée gêne. Un cours épinglé bloque : on ne retire jamais un cours épinglé. -->
  <BaseModal
    :modelValue="!!conflict"
    :title="$gettext('Ce créneau est occupé')"
    max-width="520px"
    initial-focus=".modal-footer .btn-secondary"
    @update:modelValue="!$event && $emit('cancel')"
  >
    <template v-if="conflict">
      <p class="conflict-intro">
        {{ $gettext('Pour placer « %{course} » %{slot}, il faut retirer :', { course: courseName, slot: targetSlot }) }}
      </p>
      <ul class="conflict-list">
        <li v-for="item in conflict.conflicts" :key="item.course_id" class="conflict-row" :class="{ 'is-pinned': item.pinned }">
          <div class="conflict-main">
            <span class="conflict-name">{{ item.name }}</span>
            <span class="conflict-meta">
              {{ slotLabel(item.timeslot_id, item.duration_minutes) }}
              <template v-if="item.pinned"> · {{ $gettext('épinglé : déverrouillez-le pour le retirer') }}</template>
            </span>
          </div>
          <span class="conflict-resources">
            <span v-for="res in item.resources" :key="`${res.type}-${res.id}`" class="conflict-resource" :class="{ 'is-pinned': item.pinned }">
              <BaseIcon :name="RESOURCE_ICONS[res.type] || 'alert-triangle'" />{{ res.name }}
            </span>
          </span>
        </li>
      </ul>
      <label v-if="canReplace" class="conflict-option">
        <input v-model="replaceAutomatically" type="checkbox" />
        <span>
          {{ $gettext('Replacer automatiquement les cours retirés') }}
          <small>{{ $gettext('Calcul limité à ces cours ; le reste de l\'emploi du temps ne bouge pas.') }}</small>
        </span>
      </label>
    </template>

    <template #footer>
      <BaseButton variant="secondary" @click="$emit('cancel')">{{ $gettext('Annuler') }}</BaseButton>
      <BaseButton v-if="canSwap" variant="secondary" @click="$emit('swap')">
        <BaseIcon name="refresh-cw" />{{ $gettext('Échanger les deux cours') }}
      </BaseButton>
      <BaseButton variant="primary" :disabled="hasPinned" @click="$emit('displace', replaceAutomatically && canReplace)">
        {{ $ngettext('Retirer %{count} cours et placer', 'Retirer %{count} cours et placer', blockingCount, { count: blockingCount }) }}
      </BaseButton>
    </template>
  </BaseModal>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import BaseModal from '../../../components/BaseModal.vue';
import BaseButton from '../../../components/BaseButton.vue';
import BaseIcon from '../../../components/BaseIcon.vue';
import type { Course, Timeslot } from '../types';
import type { PendingConflict } from '../timetable';
import { dayOfWeekLabel } from '../../../utils/date';
import { formatTime } from '../../../utils/format';
import { $gettext, $ngettext } from '../../../i18n';

const props = defineProps<{
  conflict: PendingConflict | null;
  courses: Course[];
  timeslots: Timeslot[];
  // Un module fournit le placement automatique : la case « Replacer automatiquement » est proposée.
  canReplace?: boolean;
}>();

defineEmits<{
  (e: 'cancel'): void;
  (e: 'swap'): void;
  (e: 'displace', replaceAutomatically: boolean): void;
}>();

const RESOURCE_ICONS: Record<string, string> = {
  teacher: 'teacher',
  non_teaching_staff: 'briefcase',
  classroom: 'building',
  division: 'users',
  class_part: 'users',
  detached_student: 'user',
};

// Cochée par défaut à chaque nouvelle fenêtre (proposition § 3).
const replaceAutomatically = ref(true);
watch(() => props.conflict?.courseId, () => { replaceAutomatically.value = true; });

const movingCourse = computed(() => props.courses.find(c => c.id === props.conflict?.courseId) || null);
const courseName = computed(() => (movingCourse.value as any)?.display_name || props.conflict?.courseName || '');

function slotLabel(timeslotId: number | null, durationMinutes: number): string {
  const ts = props.timeslots.find(t => t.id === timeslotId);
  if (!ts) return '';
  const start = ts.minutes_from_midnight;
  return `${dayOfWeekLabel(ts.day_of_week)} ${formatTime(start, { padHour: false })} – ${formatTime(start + durationMinutes, { padHour: false })}`;
}

const targetSlot = computed(() => {
  if (!props.conflict) return '';
  const label = slotLabel(props.conflict.timeslotId, props.conflict.durationMinutes ?? (movingCourse.value?.duration_minutes || 0));
  return props.conflict.weekType ? `${label} (${$gettext('semaine %{week}', { week: props.conflict.weekType })})` : label;
});

const blockingCount = computed(() => props.conflict?.conflicts.length || 0);
const hasPinned = computed(() => !!props.conflict?.conflicts.some(c => c.pinned));
// Un seul cours gêne, de même durée, non épinglé : l'échange est possible (le serveur vérifie
// que l'ancienne place du cours déposé lui convient, sinon l'échange est refusé et annoncé).
const canSwap = computed(() => {
  const c = props.conflict;
  return !!c && c.durationMinutes === undefined && c.conflicts.length === 1 && !c.conflicts[0].pinned
    && c.conflicts[0].duration_minutes === movingCourse.value?.duration_minutes;
});
</script>

<style scoped>
.conflict-intro { margin: 0 0 10px; color: var(--color-text-secondary); }
.conflict-list { list-style: none; margin: 0; padding: 0; border: 1px solid var(--color-border); border-radius: var(--radius-control); }
.conflict-row { display: flex; align-items: flex-start; gap: 10px; padding: 8px 10px; }
.conflict-row + .conflict-row { border-top: 1px solid var(--color-border); }
.conflict-row.is-pinned .conflict-name { color: var(--color-text-muted); }
.conflict-main { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.conflict-name { font-weight: 600; }
.conflict-meta { font-size: var(--text-xs); color: var(--color-text-muted); }
.conflict-resources { display: flex; flex-direction: column; align-items: flex-end; gap: 3px; }
.conflict-resource {
  display: inline-flex; align-items: center; gap: 4px; white-space: nowrap;
  font-size: var(--text-xs); font-weight: 600; padding: 2px 7px; border-radius: var(--radius-control);
  color: var(--color-danger); background: var(--color-danger-bg); --icon-size: 12px;
}
.conflict-resource.is-pinned { color: var(--color-warning); background: var(--color-warning-bg); }
.conflict-option { display: flex; gap: 8px; align-items: flex-start; margin-top: 12px; cursor: pointer; }
.conflict-option small { display: block; color: var(--color-text-muted); font-size: var(--text-xs); }
</style>
