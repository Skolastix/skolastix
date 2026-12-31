<template>
  <!-- Mini-grille d'un cours composé (assistant « Décomposer le cours », proposition_decomposition_cours.md
       P3) : la hauteur est la durée du cours, une colonne par professeur, chaque séance à sa place
       (« Commence après », durée), sur la moitié gauche (semaine A) ou droite (semaine B) de sa
       colonne quand elle n'a lieu qu'une semaine sur deux. Étape 1 (`widgetParams.mode: "preview"`) :
       le résultat des réglages, recalculé au serveur à chaque changement, et le bilan de ce qui sera
       créé. Étape 2 (`edit`) : les séances du brouillon, modifiables à la souris et au clavier, avec
       la Fiche T de la séance choisie et celle du cours. -->
  <div class="composition-grid" :class="{ 'is-edit': editable }">
    <div class="cg-main">
      <p v-if="error" class="cg-message cg-error" role="alert">{{ error }}</p>
      <p v-else-if="!rows.length" class="cg-message">{{ loading ? $gettext('Calcul du résultat…') : $gettext('Le résultat s\'affichera ici.') }}</p>
      <div v-else class="cg-frame" :style="{ height: `${bodyHeight + HEADER}px` }">
        <div class="cg-hours" :style="{ top: `${HEADER}px` }" aria-hidden="true">
          <span v-for="tick in ticks" :key="tick.minutes" :style="{ top: `${tick.minutes * pxPerMinute}px` }">{{ tick.label }}</span>
        </div>
        <div ref="bodyRef" class="cg-body">
          <div class="cg-lanes-header" :style="{ height: `${HEADER}px` }">
            <div v-for="lane in lanes" :key="lane.key" class="cg-lane-title">{{ lane.title }}</div>
          </div>
          <div class="cg-lanes" :style="{ height: `${bodyHeight}px` }">
            <div v-for="(lane, laneIndex) in lanes" :key="lane.key" class="cg-lane" :data-lane="laneIndex">
              <div
                v-for="index in lane.rows"
                :key="index"
                class="cg-card"
                :class="{ 'is-selected': selected === index, 'is-dragging': drag?.index === index, 'is-drop-target': dropTarget === index }"
                :style="cardStyle(index)"
                :data-index="index"
                :tabindex="editable ? 0 : undefined"
                :role="editable ? 'button' : undefined"
                :aria-label="cardLabel(index)"
                @pointerdown="editable && onPointerDown(index, $event, 'move')"
                @click="selected = index"
                @keydown="editable && onKeydown(index, $event)"
                @dragover="editable && onResourceDragOver($event)"
                @drop="editable && onResourceDrop(index, $event)"
              >
                <b>{{ subjectName(rowAt(index).subject_id) }}</b>
                <span class="cg-card-line">{{ audienceText(rowAt(index)) }}</span>
                <span v-if="rowAt(index).slot_label" class="cg-card-line cg-slot">{{ rowAt(index).slot_label }}</span>
                <span class="cg-card-line">{{ weekText(rowAt(index)) }} · {{ formatDuration(rowAt(index).duration_minutes || 0) }}<template v-if="periodsText(rowAt(index))"> · {{ periodsText(rowAt(index)) }}</template></span>
                <span v-if="editable" class="cg-resize" :title="$gettext('Tirer pour changer la durée')" @pointerdown.stop="onPointerDown(index, $event, 'resize')"></span>
              </div>
            </div>
          </div>
        </div>
      </div>
      <p v-if="rows.length" class="cg-summary">{{ summary }}</p>
      <!-- Périodes de la séance choisie (P4, D4 : dans l'assistant seulement) : la séance n'a lieu
           que pendant les périodes allumées ; aucune allumée : toute l'année. -->
      <div v-if="editable && selected !== null && rowAt(selected)" class="cg-periods">
        <span class="cg-periods-label">{{ $gettext('Périodes de la séance choisie') }}</span>
        <PeriodBarField
          :modelValue="rowAt(selected).period_ids || []"
          :parentRecord="parentRecord"
          :widgetParams="{ periodTypeField: 'period_type_id', emptyText: $gettext('Le cours n\'a pas de type de période : la séance a lieu toute l\'année.') }"
          :ariaLabel="$gettext('Périodes de la séance choisie')"
          @update:modelValue="(ids: number[]) => patchRow(selected!, 'period_ids', ids)"
        />
      </div>
      <p v-if="editable && rows.length" class="cg-hint">{{ $gettext('Glissez une séance pour la décaler, posez-la sur la moitié gauche ou droite de sa colonne pour la semaine A ou B, sur une autre séance pour les échanger ; tirez son bord bas pour sa durée. Au clavier : flèches haut et bas, Maj pour la durée, A, B ou H pour la semaine.') }}</p>
    </div>
    <!-- Fiches T (étape 2) : la séance choisie, et le cours, dont les ressources portées par aucune
         séance sont surlignées et se glissent sur une séance. -->
    <div v-if="editable && rows.length" class="cg-side">
      <CoursePopin
        v-if="selected !== null && rowAt(selected)"
        show
        draft
        docked
        :courses="[draftCourse(selected)]"
        :teachers="teachers" :nonTeachingStaffs="nonTeachingStaffs" :divisions="divisions" :classrooms="classrooms"
        :timeslots="timeslots" :groups="groupsList" :classParts="classPartsList" :materials="materialsList"
        :periods="periodsList" :subjects="subjectsList"
        @patch="(field: string, value: unknown) => patchRow(selected!, field, value)"
        @close="selected = null"
      />
      <CoursePopin
        show
        draft
        docked
        readOnly
        :courses="[parentCourse]"
        :teachers="teachers" :nonTeachingStaffs="nonTeachingStaffs" :divisions="divisions" :classrooms="classrooms"
        :timeslots="timeslots" :groups="groupsList" :classParts="classPartsList" :materials="materialsList"
        :periods="periodsList" :subjects="subjectsList"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
// Widget de champ propre au module (modules/timetable_base/index.ts, `widgets`) : la seule partie de
// l'assistant qui n'est pas générique (avec la barre des périodes), décidé dans la proposition. Le
// dessin est léger (pas BaseGrid : une seule journée relative, sans créneaux réels) ; la Fiche T est
// celle du visualiseur (CoursePopin.vue), en mode brouillon.
import { computed, onBeforeUnmount, ref, watch } from 'vue';
import CoursePopin from './CoursePopin.vue';
import PeriodBarField from '../../../components/widgets/PeriodBarField.vue';
import * as api from '../../../services/api';
import { $gettext } from '../../../i18n';
import { formatDuration } from '../../../utils/format';
import { useTimeslotGrid } from '../composables/useTimeslotGrid';
import { timeslots } from '../timetable';
import { useGenericCache } from '../../../composables/useGenericCache';
import type { ClassPart, Classroom, Course, Division, Group, Material, NonTeachingStaff, Period, Teacher } from '../types';

interface Pending { label: string }
// Séance du brouillon (une ligne de `children_vals`, CompositionModes._build_base_vals).
interface Row {
  subject_id?: number | null;
  duration_minutes?: number;
  parent_timeslot_offset?: number;
  week_type?: string;
  teacher_ids?: number[];
  group_ids?: number[];
  class_part_ids?: number[];
  division_ids?: number[];
  non_teaching_staff_ids?: number[];
  material_ids?: number[];
  classroom_requirement_ids?: Array<{ classroom_id: number; quantity?: number } | number>;
  pending_class_parts?: Pending[];
  pending_group?: Pending | null;
  period_ids?: number[];
  slot_label?: string;
  [key: string]: unknown;
}
interface Named { id: number; display_name?: string; name?: string; color?: string }
type ParentRecord = Record<string, unknown> & { id?: number; duration_minutes?: number };

const props = defineProps<{
  modelValue?: Row[] | null;
  field?: unknown;
  widgetParams?: { mode?: 'preview' | 'edit' };
  disabled?: boolean;
  parentRecord?: ParentRecord;
}>();
const emit = defineEmits<{ (e: 'update:modelValue', value: Row[]): void }>();

// Ressources nommées par la grille et les Fiches T : lues par le cache partagé (useGenericCache), pas
// dans les listes du visualiseur, qui ne sont chargées qu'à son ouverture.
const { items: teachers } = useGenericCache<Teacher>('teachers');
const { items: nonTeachingStaffs } = useGenericCache<NonTeachingStaff>('non_teaching_staffs');
const { items: divisions } = useGenericCache<Division>('divisions');
const { items: classrooms } = useGenericCache<Classroom>('classrooms');
const { items: groupsList } = useGenericCache<Group>('groups');
const { items: classPartsList } = useGenericCache<ClassPart>('class_parts');
const { items: materialsList } = useGenericCache<Material>('materials');
const { items: periodsList } = useGenericCache<Period>('periods');
const { items: subjectsList } = useGenericCache<Named>('subjects');

const HEADER = 26;
const { currentStandardDuration } = useTimeslotGrid();
const slotMinutes = computed(() => currentStandardDuration.value || 30);
const editable = computed(() => props.widgetParams?.mode === 'edit' && !props.disabled);

// --- Séances : le brouillon (étape 2) ou l'aperçu calculé au serveur (étape 1) ---
const previewRows = ref<Row[]>([]);
const error = ref('');
const loading = ref(false);
const rows = computed<Row[]>(() => (props.widgetParams?.mode === 'edit' ? props.modelValue || [] : previewRows.value));
const rowAt = (index: number): Row => rows.value[index] || {};

let debounce: ReturnType<typeof setTimeout> | null = null;
let requestSeq = 0;
async function refreshPreview() {
  const record = props.parentRecord;
  if (!record?.id) return;
  const seq = ++requestSeq;
  loading.value = true;
  try {
    const result = await api.callInstanceMethod<{ children_vals?: Row[] }>('courses', record.id, 'rpc_preview_composition', {
      kwargs: {
        mode: record.composition_mode ?? null,
        mapping: record.composition_mapping || [],
        side_by_side: record.composition_side_by_side ?? null,
        stacked: record.composition_stacked ?? null,
        alternate_weeks: record.composition_alternate_weeks ?? null,
        use_full_mode: record.composition_use_full_mode ?? null,
      },
    });
    if (seq !== requestSeq) return;
    previewRows.value = result?.children_vals || [];
    error.value = '';
  } catch (e) {
    if (seq !== requestSeq) return;
    previewRows.value = [];
    error.value = e instanceof Error ? e.message : String(e);
  } finally {
    if (seq === requestSeq) loading.value = false;
  }
}
const previewKey = computed(() => (props.widgetParams?.mode === 'edit' ? '' : JSON.stringify([
  props.parentRecord?.composition_mapping, props.parentRecord?.composition_mode, props.parentRecord?.composition_side_by_side,
  props.parentRecord?.composition_stacked, props.parentRecord?.composition_alternate_weeks, props.parentRecord?.composition_use_full_mode,
])));
watch(previewKey, (key) => {
  if (!key) return;
  if (debounce) clearTimeout(debounce);
  debounce = setTimeout(refreshPreview, 300);
}, { immediate: true });
onBeforeUnmount(() => { if (debounce) clearTimeout(debounce); });

// --- Géométrie : hauteur = durée du cours, une colonne par professeur ---
const totalMinutes = computed(() => Number(props.parentRecord?.duration_minutes)
  || Math.max(60, ...rows.value.map(r => (r.parent_timeslot_offset || 0) * slotMinutes.value + (r.duration_minutes || 0))));
const bodyHeight = computed(() => Math.max(180, Math.min(320, totalMinutes.value * 2.4)));
const pxPerMinute = computed(() => bodyHeight.value / totalMinutes.value);
const ticks = computed(() => {
  const list: { minutes: number; label: string }[] = [];
  for (let m = 0; m <= totalMinutes.value; m += slotMinutes.value) list.push({ minutes: m, label: m === 0 ? '0' : `+${formatDuration(m)}` });
  return list;
});

const nameIn = (list: readonly { id: number; display_name?: string | null; name?: string | null }[], id: number): string => {
  const record = list.find(r => r.id === id);
  return record?.display_name || record?.name || '';
};
const subjectName = (id: number | null | undefined): string => (id != null && nameIn(subjectsList.value, id)) || $gettext('Matière');
const subjectColor = (id: number | null | undefined): string => subjectsList.value.find(s => s.id === id)?.color || '#CBD8D5';

const lanes = computed(() => {
  const byKey = new Map<string, { key: string; title: string; rows: number[] }>();
  rows.value.forEach((row, index) => {
    const ids = row.teacher_ids || [];
    const key = ids.length ? ids.join(',') : `row-${index}`;
    if (!byKey.has(key)) byKey.set(key, { key, title: ids.map(id => nameIn(teachers.value, id)).filter(Boolean).join(', ') || $gettext('Sans professeur'), rows: [] });
    byKey.get(key)!.rows.push(index);
  });
  return [...byKey.values()];
});

// Aperçu du glisser en cours : la séance suit la souris, au pas de la grille.
interface DragState { index: number; kind: 'move' | 'resize'; startY: number; offset: number; duration: number; week: string }
const drag = ref<DragState | null>(null);
const dropTarget = ref<number | null>(null);

function geometry(index: number) {
  const row = rowAt(index);
  if (drag.value && drag.value.index === index) return { offset: drag.value.offset, duration: drag.value.duration, week: drag.value.week };
  return { offset: row.parent_timeslot_offset || 0, duration: row.duration_minutes || slotMinutes.value, week: row.week_type || 'W' };
}

function cardStyle(index: number) {
  const { offset, duration, week } = geometry(index);
  const half = week === 'A' ? 'left' : week === 'B' ? 'right' : null;
  const color = subjectColor(rowAt(index).subject_id);
  return {
    top: `${offset * slotMinutes.value * pxPerMinute.value + 2}px`,
    height: `${Math.max(18, duration * pxPerMinute.value - 4)}px`,
    left: half === 'right' ? 'calc(50% + 2px)' : '4px',
    width: half ? 'calc(50% - 6px)' : 'calc(100% - 8px)',
    background: `color-mix(in srgb, ${color} 30%, white)`,
    borderLeftColor: color,
  };
}

function audienceText(row: Row): string {
  const names: string[] = [
    ...(row.group_ids || []).map(id => nameIn(groupsList.value, id)),
    ...(row.class_part_ids || []).map(id => nameIn(classPartsList.value, id)),
    ...(row.division_ids || []).map(id => nameIn(divisions.value, id)),
    ...(row.pending_class_parts || []).map(p => p.label),
    ...(row.pending_group ? [row.pending_group.label] : []),
  ];
  return names.filter(Boolean).join(', ');
}
function periodsText(row: Row): string {
  return (row.period_ids || []).map(id => nameIn(periodsList.value, id)).filter(Boolean).join(', ');
}
function weekText(row: Row): string {
  return ({ A: $gettext('Semaine A'), B: $gettext('Semaine B'), Q: $gettext('Quinzaine') } as Record<string, string>)[row.week_type || 'W'] || $gettext('Hebdomadaire');
}
function cardLabel(index: number): string {
  const row = rowAt(index);
  return $gettext('%{subject}, %{audience}, commence après %{offset} créneau(x), %{duration}, %{week}', {
    subject: subjectName(row.subject_id), audience: audienceText(row), offset: geometry(index).offset,
    duration: formatDuration(row.duration_minutes || 0), week: weekText(row),
  });
}

// Bilan : ce qui sera créé à la validation (parties de classe et groupes « à créer »).
const summary = computed(() => {
  const labels = new Set<string>();
  for (const row of rows.value) {
    for (const pending of row.pending_class_parts || []) labels.add(pending.label);
    if (row.pending_group) labels.add(row.pending_group.label);
  }
  return labels.size
    ? $gettext('Sera créé à la validation : %{items}. Rien n\'est créé avant.', { items: [...labels].join(' ; ') })
    : $gettext('Rien à créer : les séances reprennent les ressources du cours.');
});

// --- Édition (étape 2) ---
const selected = ref<number | null>(null);
const bodyRef = ref<HTMLElement | null>(null);

function emitRows(mutate: (copy: Row[]) => void) {
  const copy = rows.value.map(r => ({ ...r }));
  mutate(copy);
  emit('update:modelValue', copy);
}

function clampOffset(offset: number, duration: number): number {
  const maxSlots = Math.floor((totalMinutes.value - duration) / slotMinutes.value);
  return Math.min(Math.max(0, offset), Math.max(0, maxSlots));
}

function onPointerDown(index: number, event: PointerEvent, kind: 'move' | 'resize') {
  if (event.button !== 0) return;
  const { offset, duration, week } = geometry(index);
  drag.value = { index, kind, startY: event.clientY, offset, duration, week };
  selected.value = index;
  window.addEventListener('pointermove', onPointerMove);
  window.addEventListener('pointerup', onPointerUp, { once: true });
}

function onPointerMove(event: PointerEvent) {
  const d = drag.value;
  if (!d) return;
  const row = rowAt(d.index);
  const deltaSlots = Math.round((event.clientY - d.startY) / (slotMinutes.value * pxPerMinute.value));
  if (d.kind === 'resize') {
    const base = row.duration_minutes || slotMinutes.value;
    const maxDuration = totalMinutes.value - (row.parent_timeslot_offset || 0) * slotMinutes.value;
    d.duration = Math.min(maxDuration, Math.max(slotMinutes.value, base + deltaSlots * slotMinutes.value));
    return;
  }
  d.offset = clampOffset((row.parent_timeslot_offset || 0) + deltaSlots, row.duration_minutes || slotMinutes.value);
  const over = cardUnder(event.clientX, event.clientY, d.index);
  dropTarget.value = over;
  d.week = over === null ? weekAt(d.index, event.clientX) : (row.week_type || 'W');
}

function cardUnder(x: number, y: number, self: number): number | null {
  const element = document.elementFromPoint?.(x, y)?.closest?.('[data-index]') as HTMLElement | null;
  const index = element ? Number(element.dataset.index) : NaN;
  return Number.isFinite(index) && index !== self ? index : null;
}

// Semaine d'après la position dans la colonne de la séance : tiers gauche A, tiers droit B, milieu
// hebdomadaire. Une séance de quinzaine à déterminer (Q) le reste au milieu.
function weekAt(index: number, x: number): string {
  const lane = (bodyRef.value?.querySelector(`[data-index="${index}"]`) as HTMLElement | null)?.parentElement;
  const rect = lane?.getBoundingClientRect();
  if (!rect || rect.width === 0) return rowAt(index).week_type || 'W';
  const ratio = (x - rect.left) / rect.width;
  if (ratio < 1 / 3) return 'A';
  if (ratio > 2 / 3) return 'B';
  return rowAt(index).week_type === 'Q' ? 'Q' : 'W';
}

function onPointerUp() {
  window.removeEventListener('pointermove', onPointerMove);
  const d = drag.value;
  const target = dropTarget.value;
  drag.value = null;
  dropTarget.value = null;
  if (!d) return;
  const row = rowAt(d.index);
  if (d.kind === 'resize') {
    if (d.duration !== row.duration_minutes) emitRows(copy => { copy[d.index].duration_minutes = d.duration; });
    return;
  }
  if (target !== null) {
    // Posée sur une autre séance : les deux échangent leur place (début et semaine).
    emitRows(copy => {
      const a = copy[d.index];
      const b = copy[target];
      [a.parent_timeslot_offset, b.parent_timeslot_offset] = [b.parent_timeslot_offset || 0, a.parent_timeslot_offset || 0];
      [a.week_type, b.week_type] = [b.week_type, a.week_type];
    });
    return;
  }
  if (d.offset !== (row.parent_timeslot_offset || 0) || d.week !== (row.week_type || 'W')) {
    emitRows(copy => { copy[d.index].parent_timeslot_offset = d.offset; copy[d.index].week_type = d.week; });
  }
}
onBeforeUnmount(() => window.removeEventListener('pointermove', onPointerMove));

function onKeydown(index: number, event: KeyboardEvent) {
  const row = rowAt(index);
  const offset = row.parent_timeslot_offset || 0;
  const duration = row.duration_minutes || slotMinutes.value;
  const key = event.key.toLowerCase();
  if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
    event.preventDefault();
    const step = event.key === 'ArrowUp' ? -1 : 1;
    if (event.shiftKey) {
      const maxDuration = totalMinutes.value - offset * slotMinutes.value;
      const next = Math.min(maxDuration, Math.max(slotMinutes.value, duration + step * slotMinutes.value));
      if (next !== duration) emitRows(copy => { copy[index].duration_minutes = next; });
    } else {
      const next = clampOffset(offset + step, duration);
      if (next !== offset) emitRows(copy => { copy[index].parent_timeslot_offset = next; });
    }
  } else if (key === 'a' || key === 'b' || key === 'h') {
    const week = key === 'a' ? 'A' : key === 'b' ? 'B' : 'W';
    if (week !== row.week_type) emitRows(copy => { copy[index].week_type = week; });
  }
}

// Une ressource glissée depuis une Fiche T (`application/x-skolastix-resource`, « type:id ») et posée
// sur une séance la lui donne.
const RESOURCE_MIME = 'application/x-skolastix-resource';
const FIELD_BY_TYPE: Record<string, string> = {
  teacher: 'teacher_ids', division: 'division_ids', non_teaching_staff: 'non_teaching_staff_ids',
  group: 'group_ids', class_part: 'class_part_ids', classroom: 'classroom_requirement_ids',
};
function onResourceDragOver(event: DragEvent) {
  if (event.dataTransfer?.types.includes(RESOURCE_MIME)) event.preventDefault();
}
function onResourceDrop(index: number, event: DragEvent) {
  const raw = event.dataTransfer?.getData(RESOURCE_MIME);
  if (!raw) return;
  event.preventDefault();
  const [type, value] = raw.split(':');
  const field = FIELD_BY_TYPE[type];
  const id = Number(value);
  if (!field || !Number.isFinite(id)) return;
  emitRows(copy => {
    const row = copy[index];
    if (field === 'classroom_requirement_ids') {
      const current = row.classroom_requirement_ids || [];
      if (!current.some(r => (typeof r === 'object' ? r.classroom_id : r) === id)) row.classroom_requirement_ids = [...current, { classroom_id: id, quantity: 1 }];
    } else {
      const current = (row[field] as number[] | undefined) || [];
      if (!current.includes(id)) row[field] = [...current, id];
    }
  });
  selected.value = index;
}

function patchRow(index: number, field: string, value: unknown) {
  emitRows(copy => { copy[index][field] = value; });
}

// Séance du brouillon vue comme un cours (identifiant négatif : jamais un cours réel).
function draftCourse(index: number): Course {
  return { ...rowAt(index), id: -(index + 1), timeslot_id: null, is_pinned: false, children_ids: [] } as unknown as Course;
}

// Le cours, en lecture seule, avec les ressources qu'aucune séance du brouillon ne porte (une partie
// de classe portée par le groupe d'une séance compte comme portée : la cascade l'y ajoutera).
const RESOURCE_KEYS = ['teacher_ids', 'division_ids', 'group_ids', 'class_part_ids', 'non_teaching_staff_ids', 'material_ids'] as const;
const parentCourse = computed<Course>(() => {
  const record = props.parentRecord || {};
  const missing: Record<string, number[]> = {};
  const partsOfGroups = new Set(rows.value.flatMap(r => (r.group_ids || []).flatMap(id => groupsList.value.find(g => g.id === id)?.class_part_ids || [])));
  for (const key of RESOURCE_KEYS) {
    const carried = new Set<number>(rows.value.flatMap(r => (r[key] as number[] | undefined) || []));
    if (key === 'class_part_ids') partsOfGroups.forEach(id => carried.add(id));
    const ids = ((record[key] as number[] | undefined) || []).filter(id => !carried.has(id));
    if (ids.length) missing[key] = ids;
  }
  const partial = Object.keys(missing).length > 0;
  return {
    ...record, timeslot_id: null, children_ids: rows.value.map((_, i) => -(i + 1)), is_composed: true,
    decomposition_status: partial ? 'PARTIALLY_VENTILATED' : 'FULLY_VENTILATED',
    underventilated_resource_ids: partial ? missing : null,
  } as unknown as Course;
});
</script>

<style scoped>
.composition-grid { display: flex; gap: 16px; align-items: flex-start; width: 100%; }
.cg-main { flex: 1; min-width: 0; }
.cg-side { width: 360px; flex: none; display: flex; flex-direction: column; gap: 12px; }
.cg-message { margin: 0; padding: 10px 12px; border: 1px dashed var(--color-border-strong); border-radius: 8px; color: var(--color-text-muted); font-size: var(--text-sm); }
.cg-error { border-color: var(--color-danger-border); background: var(--color-danger-bg); color: var(--color-danger); }
.cg-frame { position: relative; display: grid; grid-template-columns: 52px 1fr; border: 1px solid var(--color-border-strong); border-radius: 8px; overflow: hidden; background: var(--color-surface); }
.cg-hours { position: absolute; left: 0; width: 48px; bottom: 0; font-size: 10.5px; color: var(--color-text-muted); }
.cg-hours span { position: absolute; right: 4px; transform: translateY(-50%); white-space: nowrap; }
.cg-body { grid-column: 2; display: flex; flex-direction: column; border-left: 1px solid var(--color-border); }
.cg-lanes-header { display: flex; background: var(--color-bg-subtle); border-bottom: 1px solid var(--color-border); }
.cg-lane-title { flex: 1; min-width: 0; font-size: 11px; color: var(--color-text-secondary); text-align: center; padding: 5px 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; border-left: 1px solid var(--color-border); }
.cg-lanes { display: flex; position: relative; }
.cg-lane { flex: 1; position: relative; border-left: 1px solid var(--color-border); min-width: 0; }
.cg-card { position: absolute; border-radius: 6px; border-left: 4px solid; padding: 3px 6px; font-size: 11px; line-height: 1.3; overflow: hidden; color: var(--color-text); display: flex; flex-direction: column; user-select: none; }
.is-edit .cg-card { cursor: grab; }
.cg-card b { font-size: 11.5px; }
.cg-card-line { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cg-slot { font-weight: 600; color: var(--color-accent); }
.cg-card.is-selected { box-shadow: 0 0 0 2px var(--color-accent); }
.cg-card.is-dragging { opacity: 0.85; cursor: grabbing; z-index: 2; }
.cg-card.is-drop-target { box-shadow: 0 0 0 2px var(--color-warning); }
.cg-card:focus-visible { outline: 2px solid var(--color-accent); outline-offset: 1px; }
.cg-resize { position: absolute; left: 0; right: 0; bottom: 0; height: 6px; cursor: ns-resize; }
.cg-summary { margin: 8px 0 0; padding: 7px 10px; border: 1px solid var(--color-accent-border); background: var(--color-accent-subtle); border-radius: 8px; font-size: var(--text-sm); }
.cg-periods { margin-top: 8px; display: flex; flex-direction: column; gap: 4px; }
.cg-periods-label { font-size: var(--text-sm); font-weight: 600; color: var(--color-text-secondary); }
.cg-hint { margin: 6px 0 0; font-size: var(--text-xs); color: var(--color-text-muted); }
</style>
