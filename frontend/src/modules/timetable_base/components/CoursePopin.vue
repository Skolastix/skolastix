<template>
  <!-- Fiche T compacte, accrochée à la carte du cours (spec.md, US 3 ; architecture.md § 15.AL) :
       Floating UI la place à droite du cours, à gauche ou dessous selon la place ; glisser son
       en-tête la détache. Seules les ressources renseignées ont une ligne, en plus du cœur d'un
       cours (matière, enseignants, classes, salles). -->
  <div
    v-if="show && courses.length > 0"
    v-show="!hiddenDuringDrag"
    ref="containerRef"
    class="course-popin-container animate-pop"
    :class="{ 'is-detached': detached || !anchored, 'is-docked': docked }"
    role="dialog"
    :aria-label="$gettext('Fiche du cours')"
    :style="docked ? undefined : { top: y + 'px', left: x + 'px' }"
  >
    <span v-if="anchored && !detached && !docked" ref="arrowRef" class="popin-arrow" :class="`side-${arrowSide}`" :style="arrowStyle" aria-hidden="true"></span>

    <!-- En-tête : glisser pour détacher la fiche -->
    <div class="popin-header" @mousedown="docked ? undefined : startDrag($event)">
      <span class="header-swatch" :style="{ backgroundColor: headerColor }" aria-hidden="true"></span>
      <span class="header-title">{{ headerTitle }}</span>
      <span class="header-chip"><BaseIcon name="clock" />{{ totalDurationHours }}</span>
      <span v-if="headerWeekTypeLabel" class="header-chip">{{ headerWeekTypeLabel }}</span>
      <span v-if="headerPeriodCodes" class="header-chip">{{ headerPeriodCodes }}</span>
      <span class="header-spacer"></span>
      <template v-if="isSingle && singleCourse.timeslot_id">
        <button
          type="button"
          class="header-btn"
          :class="{ 'is-on': singleCourse.is_pinned }"
          :aria-label="singleCourse.is_pinned ? $gettext('Déverrouiller le cours') : $gettext('Verrouiller le cours sur ce créneau')"
          :title="singleCourse.is_pinned ? $gettext('Déverrouiller le cours') : $gettext('Verrouiller le cours sur ce créneau')"
          @click="$emit('toggle-pin', singleCourse.id)"
        ><BaseIcon :name="singleCourse.is_pinned ? 'lock' : 'unlock'" /></button>
        <button
          type="button"
          class="header-btn"
          :aria-label="$gettext('Retirer de la grille')"
          :title="$gettext('Retirer de la grille')"
          @click="$emit('unassign', singleCourse.id)"
        ><BaseIcon name="corner-up-left" /></button>
      </template>
      <button v-if="!readOnly" type="button" class="header-btn btn-close" :aria-label="$gettext('Fermer')" :title="$gettext('Fermer')" @click="$emit('close')"><BaseIcon name="x" /></button>
    </div>

    <!-- Corps de la Fiche T -->
    <div class="popin-body">
      <!-- Matière (singulier : un cours n'a qu'un seul subject_id) -->
      <div class="popin-row">
        <span class="row-label">{{ $gettext('Matière') }}</span>
        <div v-if="isSingle" class="editable-field" :style="subjectFieldStyle">
          <SearchableSelect
            :modelValue="singleCourse.subject_id ?? null"
            :options="subjectOptions"
            :placeholder="$gettext('-- Aucune matière --')"
            :ariaLabel="$gettext('Matière')"
            @update:modelValue="(val: unknown) => updateCourseField('subject_id', val)"
          />
        </div>
        <div v-else class="chips-container">
          <ConsolidatedChip v-for="chip in consolidatedSubjects" :key="chip.label" v-bind="chip" />
        </div>
      </div>

      <!-- Durée et semaine modifiables au clic et au clavier (proposition § 7 et § 8) : un seul
           cours, simple (la durée et la semaine d'un cours composé se déduisent de ses enfants),
           non verrouillé. L'en-tête, déjà plein, garde les puces en lecture seule. -->
      <div v-if="canEditTiming" class="popin-row">
        <span class="row-label">{{ $gettext('Durée') }}</span>
        <span class="duration-stepper">
          <button type="button" class="stepper-btn" :aria-label="$gettext('Raccourcir le cours')" :title="$gettext('Raccourcir le cours')" :disabled="(singleCourse.duration_minutes || 0) <= stepMinutes" @click="changeDuration(-stepMinutes)">−</button>
          <span class="stepper-value">{{ totalDurationHours }}</span>
          <button type="button" class="stepper-btn" :aria-label="$gettext('Allonger le cours')" :title="$gettext('Allonger le cours')" @click="changeDuration(stepMinutes)">+</button>
        </span>
      </div>
      <div v-if="canEditTiming && weekChoices.length" class="popin-row">
        <span class="row-label" :id="weekLabelId">{{ $gettext('Semaine') }}</span>
        <span class="week-segment" role="radiogroup" :aria-labelledby="weekLabelId">
          <button v-for="opt in weekChoices" :key="opt.value" type="button" role="radio" class="week-option" :class="{ 'is-current': opt.value === singleCourse.week_type }" :aria-checked="opt.value === singleCourse.week_type ? 'true' : 'false'" @click="chooseWeek(opt.value)">{{ shortWeekLabel(opt) }}</button>
        </span>
      </div>

      <!-- Ressources N-N : le cœur (enseignants, classes) toujours, les autres si renseignées ou
           demandées par « Ajouter : … ». Deux lignes d'étiquettes au plus, puis « +N » (maxTagRows) :
           une barrette a vite dix parties de classe, qui allongeaient la fiche jusqu'au bas de l'écran. -->
      <template v-for="rt in RESOURCE_TYPES" :key="rt.key">
        <div v-if="isRowVisible(rt)" class="popin-row">
          <span class="row-label">{{ rt.label }}</span>
          <SearchableMultiSelect
            v-if="isSingle"
            :modelValue="singleCourse[rt.key]"
            :options="rt.options.value"
            :highlightValues="highlightFor(rt.key)"
            :dragType="dragTypeFor(rt.key)"
            :disabled="readOnly"
            :maxTagRows="2"
            :ariaLabel="rt.label"
            @update:modelValue="(ids: unknown[]) => updateCourseField(rt.key, ids)"
          />
          <div v-else class="chips-container">
            <ConsolidatedChip v-for="chip in consolidateResource(rt.key, rt.nameFn)" :key="chip.label" v-bind="chip" />
          </div>
        </div>
      </template>

      <!-- Salles : section séparée (collection possédée avec quantité, voir RESOURCE_TYPES). -->
      <div class="popin-row">
        <span class="row-label">{{ $gettext('Salles') }}</span>
        <!-- Brouillon (séance de l'assistant « Décomposer le cours ») : les salles en simple liste,
             transmises à l'assistant ; jamais la collection possédée, qui écrit au serveur. -->
        <SearchableMultiSelect
          v-if="isSingle && draft"
          :modelValue="draftClassroomIds"
          :options="classroomOptions"
          :highlightValues="underventilatedClassroomIds"
          dragType="classroom"
          :disabled="readOnly"
          :ariaLabel="$gettext('Salles')"
          @update:modelValue="(ids: unknown[]) => updateCourseField('classroom_requirement_ids', ids.map(id => ({ classroom_id: id, quantity: 1 })))"
        />
        <div v-else-if="isSingle" class="editable-field">
          <OwnedRelationField
            :modelValue="classroomRequirementIds"
            :field="classroomRequirementField"
            :parentRecord="singleCourse"
            liveSync
            highlightField="classroom_id"
            :highlightValues="underventilatedClassroomIds"
            dragType="classroom"
            dragField="classroom_id"
            @update:modelValue="onClassroomRequirementIdsUpdated"
          />
        </div>
        <div v-else class="chips-container">
          <ConsolidatedChip v-for="chip in consolidatedClassroomRequirements" :key="chip.label" v-bind="chip" />
          <span v-if="consolidatedClassroomRequirements.length === 0" class="row-empty">{{ $gettext('aucune') }}</span>
        </div>
      </div>

      <!-- Site (spec.md BR-007, lot 5) : déduit des salles, en lecture seule ; seulement si des
           sites sont saisis. -->
      <div v-if="dataStore.sites.length > 0" class="popin-row">
        <span class="row-label">{{ $gettext('Site') }}</span>
        <span :class="siteSummary.known ? 'row-text' : 'row-empty'" :title="siteSummary.known ? undefined : $gettext('Le site d\'un cours est celui de ses salles : sans salle, avec une salle sans site ou des salles de plusieurs sites, il est inconnu et le cours échappe aux temps de trajet.')">{{ siteSummary.label }}</span>
      </div>

      <div v-if="isSingle && !readOnly && hiddenOptionalTypes.length > 0" class="popin-more">
        <span>{{ $gettext('Ajouter :') }}</span>
        <button v-for="rt in hiddenOptionalTypes" :key="rt.key" type="button" class="more-link" @click="revealed.add(rt.key)">
          <BaseIcon name="plus" />{{ rt.addLabel }}
        </button>
      </div>
    </div>

    <!-- Pied : actions sur le cours ou la sélection (archive/proposition_visualiseur_evolutions.md § 1).
         L'en-tête est déjà plein : ici, des libellés, et la suppression isolée à droite. Chaque
         bouton suit les droits de l'utilisateur sur les cours (simple affichage : le serveur
         revérifie). -->
    <div v-if="hasFooterActions" class="popin-footer">
      <button
        v-if="isSingle"
        type="button"
        class="footer-btn"
        :title="$gettext('Ouvrir la fiche complète du cours (Ctrl+clic : dans la liste des cours, nouvel onglet)')"
        @click="(ev: MouseEvent) => $emit('open-form', singleCourse.id, ev.ctrlKey || ev.metaKey)"
        @auxclick.prevent="(ev: MouseEvent) => ev.button === 1 && $emit('open-form', singleCourse.id, true)"
      ><BaseIcon name="external-link" />{{ $gettext('Ouvrir la fiche') }}</button>
      <!-- Cours composé à finir de décomposer (proposition_decomposition_cours.md, P5-3) : ouvre
           l'assistant sur ce cours. -->
      <button
        v-if="canDecompose"
        type="button"
        class="footer-btn is-primary"
        @click="$emit('decompose', singleCourse.id)"
      ><BaseIcon name="git-branch" />{{ $gettext('Décomposer…') }}</button>
      <button
        v-if="!isSingle && canPlace && access.write"
        type="button"
        class="footer-btn is-primary"
        @click="$emit('place', courseIds)"
      ><BaseIcon name="sparkles" />{{ $gettext('Placer les %{count}', { count: courses.length }) }}</button>
      <button
        v-if="canSwapWeeks"
        type="button"
        class="footer-btn"
        :title="$gettext('Les cours de semaine A passent en semaine B et inversement, en une fois')"
        @click="$emit('swap-weeks', courseIds)"
      ><BaseIcon name="refresh-cw" />{{ $gettext('Inverser A et B') }}</button>
      <button
        v-if="canDuplicate"
        type="button"
        class="footer-btn"
        @click="$emit('duplicate', courseIds)"
      ><BaseIcon name="copy" />{{ $gettext('Dupliquer') }}</button>
      <span class="header-spacer"></span>
      <button
        v-if="access.unlink"
        type="button"
        class="header-btn is-danger"
        :aria-label="isSingle ? $gettext('Supprimer le cours') : $gettext('Supprimer les cours sélectionnés')"
        :title="isSingle ? $gettext('Supprimer le cours') : $gettext('Supprimer les cours sélectionnés')"
        @click="$emit('delete', courseIds)"
      ><BaseIcon name="trash" /></button>
    </div>
    <!-- Hebdomadaire ↔ quinzaine change le volume d'enseignement : confirmation chiffrée. -->
    <ConfirmModal
      :show="pendingWeek !== null"
      :title="$gettext('Changer l\'alternance du cours ?')"
      :message="pendingWeekMessage"
      :confirmLabel="$gettext('Changer')"
      variant="primary"
      @confirm="confirmWeek"
      @cancel="pendingWeek = null"
    />
  </div>
</template>

<script setup lang="ts">
// Fiche T : détail d'un cours sélectionné (édition directe des ressources) ou vue consolidée en
// lecture seule de plusieurs cours sélectionnés à la fois. Le mode édition (multiselect générique
// + surlignage des ressources insuffisamment ventilées) n'est actif qu'à 1 seul cours sélectionné
// — au-delà, l'ambiguïté d'une édition en masse (quel cours modifier ? quel enfant surligner ?)
// n'a pas de réponse évidente, donc on garde l'affichage consolidé existant.
import { ref, reactive, computed, onMounted, onUnmounted, watch, nextTick } from 'vue';
import { useResourceSchema } from '../../../services/resourceSchema';
import { computePosition, autoUpdate, flip, offset, shift, arrow } from '@floating-ui/dom';
import BaseIcon from '../../../components/BaseIcon.vue';
import ConsolidatedChip from './ConsolidatedChip.vue';
import SearchableSelect from '../../../components/SearchableSelect.vue';
import SearchableMultiSelect from '../../../components/SearchableMultiSelect.vue';
import OwnedRelationField from '../../../components/widgets/OwnedRelationField.vue';
import type { Course, Teacher, NonTeachingStaff, Division, Classroom, Timeslot, Group, ClassPart, Material, Period, Subject } from '../types';
import type { ListRow } from '../../../composables/listData';
import type { DropdownOption } from '../../../composables/useSearchableDropdown';
import { getTeacherName, getDivisionName, getClassroomName, getNonTeachingStaffName, courseTitle } from '../resourceNames';
import { useDataStore } from '../stores/data';
import { useGenericCache } from '../../../composables/useGenericCache';
import * as api from '../../../services/api';
import { FULL_ACCESS, fetchResourceAccess, type ResourceAccess } from '../../../services/access';
import ConfirmModal from '../../../components/ConfirmModal.vue';
import { useTimeslotGrid } from '../composables/useTimeslotGrid';
import { $gettext, $ngettext } from '../../../i18n';
import { formatDuration } from '../../../utils/format';

const dataStore = useDataStore();

const props = defineProps<{
  show: boolean;
  courses: Course[];
  teachers: Teacher[];
  nonTeachingStaffs: NonTeachingStaff[];
  divisions: Division[];
  classrooms: Classroom[];
  timeslots: Timeslot[];
  groups: Group[];
  classParts: ClassPart[];
  materials: Material[];
  periods: Period[];
  subjects: Subject[];
  // Cours auquel la fiche s'accroche (le dernier sélectionné) ; sans carte visible, elle se place
  // en haut à droite.
  anchorCourseId?: number | null;
  // Un module fournit le placement automatique d'une sélection (« Placer les N »).
  canPlace?: boolean;
  // Fiche d'un brouillon (séances de l'assistant « Décomposer le cours », proposition_decomposition_cours.md
  // P3) : chaque changement est émis (`patch`) au lieu d'être écrit au serveur, et le pied d'actions
  // propre à la grille disparaît. `docked` : posée à sa place dans la page, sans flotter ni
  // s'accrocher à une carte. `readOnly` : rien n'est modifiable, les ressources restent glissables.
  draft?: boolean;
  docked?: boolean;
  readOnly?: boolean;
}>();

const emit = defineEmits<{
  (e: 'close'): void;
  (e: 'course-updated', course: Course): void;
  // L'erreur elle-même (une `ApiError` le plus souvent), que la couche passe à `notifyError` : un
  // chevauchement ouvre ainsi la fenêtre de conflit (audit SEP-6 point 4).
  (e: 'error', error: unknown): void;
  (e: 'toggle-pin', courseId: number): void;
  (e: 'unassign', courseId: number): void;
  (e: 'open-form', courseId: number, inNewTab: boolean): void;
  (e: 'duplicate', courseIds: number[]): void;
  (e: 'delete', courseIds: number[]): void;
  (e: 'place', courseIds: number[]): void;
  (e: 'swap-weeks', courseIds: number[]): void;
  (e: 'decompose', courseId: number): void;
  (e: 'patch', field: string, value: unknown): void;
}>();

// Glissables : enseignants, classes, personnels (vers une grille par ressource) ; dans un brouillon,
// aussi les groupes et parties de classe (vers une séance de la mini-grille de l'assistant).
function dragTypeFor(key: string): string | undefined {
  if (props.draft && key === 'group_ids') return 'group';
  if (props.draft && key === 'class_part_ids') return 'class_part';
  return RESOURCE_DRAG_TYPES[key];
}
// Salles d'une séance du brouillon : `{classroom_id, quantity}` (CompositionModes._build_base_vals) ou ids.
const draftClassroomIds = computed<number[]>(() => {
  const requirements = (singleCourse.value as unknown as { classroom_requirement_ids?: Array<{ classroom_id: number } | number> })
    .classroom_requirement_ids || [];
  return requirements.map(r => (typeof r === 'object' ? r.classroom_id : r)).filter((id): id is number => id != null);
});
const classroomOptions = computed(() => props.classrooms.map(c => ({ value: c.id, label: getClassroomName(props.classrooms, c.id) })));

// « Décomposer… » : un seul cours, composé et pas entièrement décomposé, ou simple et « Non
// décomposé » (plusieurs professeurs sans co-enseignement, D7) ; placé ou non (D5).
const canDecompose = computed(() => {
  if (!isSingle.value || !access.value.write || props.draft) return false;
  const course = singleCourse.value;
  if (course.is_composed) return (course.children_ids?.length || 0) > 0 && course.decomposition_status !== 'FULLY_VENTILATED';
  return course.decomposition_status === 'UNVENTILATED';
});

// --- Durée et semaine (proposition § 7 et § 8), un seul cours simple, non verrouillé.
const { currentStandardDuration } = useTimeslotGrid();
const stepMinutes = computed(() => currentStandardDuration.value || 60);
const canEditTiming = computed(() => isSingle.value && !singleCourse.value.is_pinned
  && !(singleCourse.value.children_ids && singleCourse.value.children_ids.length) && access.value.write);

function changeDuration(delta: number) {
  const duration = (singleCourse.value.duration_minutes || 0) + delta;
  if (duration > 0) updateCourseField('duration_minutes', duration);
}

const weekLabelId = `popin-week-${Math.random().toString(36).slice(2, 8)}`;
// Libellés courts dans le sélecteur (le libellé complet reste en infobulle de l'en-tête).
function shortWeekLabel(opt: { value: string; label: string }): string {
  if (opt.value === 'W') return $gettext('Hebdo.');
  if (opt.value === 'A') return $gettext('Sem. A');
  if (opt.value === 'B') return $gettext('Sem. B');
  return $gettext('Quinzaine');
}
// Quinzaine à déterminer : seulement pour un cours non placé (un cours placé a sa semaine).
const weekChoices = computed(() => weekTypeOptions.value.filter((o) => o.value !== 'Q' || !singleCourse.value.timeslot_id));
const pendingWeek = ref<string | null>(null);
const pendingWeekMessage = computed(() => {
  const duration = formatDuration(singleCourse.value.duration_minutes || 0);
  return pendingWeek.value === 'W'
    ? $gettext('Le cours aura lieu chaque semaine : %{duration} par semaine au lieu d\'une semaine sur deux. Le service de ses enseignants augmente d\'autant.', { duration })
    : $gettext('Le cours n\'aura lieu qu\'une semaine sur deux : %{duration} par quinzaine au lieu de chaque semaine. Le service de ses enseignants compte pour moitié.', { duration });
});

function chooseWeek(value: string) {
  const current = singleCourse.value.week_type;
  if (value === current) return;
  // A ↔ B (ou Q) ne change que la semaine ; hebdomadaire ↔ quinzaine change le volume.
  if ((current === 'W') !== (value === 'W')) {
    pendingWeek.value = value;
    return;
  }
  updateCourseField('week_type', value);
}

function confirmWeek() {
  const value = pendingWeek.value;
  pendingWeek.value = null;
  if (value) updateCourseField('week_type', value);
}

// « Inverser A et B » : plusieurs cours placés, non verrouillés, tous en semaine A ou B, les deux
// semaines représentées, sur le même créneau (une paire, ou toutes les moitiés d'une classe).
const canSwapWeeks = computed(() => {
  const list = props.courses;
  if (list.length < 2 || !access.value.write) return false;
  if (list.some(c => !c.timeslot_id || c.is_pinned || (c.week_type !== 'A' && c.week_type !== 'B'))) return false;
  if (new Set(list.map(c => c.timeslot_id)).size !== 1) return false;
  return list.some(c => c.week_type === 'A') && list.some(c => c.week_type === 'B');
});

// Droits sur les cours (GET /api/ui/access, mis en cache pour la page) : les boutons du pied
// n'apparaissent qu'avec le droit correspondant.
const access = ref<ResourceAccess>(FULL_ACCESS);
const resourceSchema = useResourceSchema();
fetchResourceAccess('courses').then((result) => { access.value = result; });
const courseIds = computed(() => props.courses.map(c => c.id));
// Duplicable : le schéma ne publie pas `copyable: false` (architecture.md § 15.AM) et l'utilisateur
// peut créer des cours.
const canDuplicate = computed(() => access.value.create && resourceSchema.isCopyable('courses'));
const hasFooterActions = computed(() => !props.draft && (isSingle.value || canDuplicate.value || access.value.unlink
  || (props.canPlace && access.value.write)));

const isSingle = computed(() => props.courses.length === 1);

// Site des cours sélectionnés (spec.md BR-007) : le site de leurs salles ; plusieurs noms si la
// sélection en couvre plusieurs, « inconnu » si aucun cours n'a de site.
const siteSummary = computed(() => {
  const names = new Set<string>();
  let unknown = 0;
  for (const course of props.courses) {
    const siteId = dataStore.courseSiteId(course.id);
    const site = siteId !== null ? dataStore.siteMap[siteId] : undefined;
    if (site) names.add(site.name);
    else unknown += 1;
  }
  if (names.size === 0) return { known: false, label: $gettext('inconnu (salles sans site unique)') };
  const label = [...names].join(', ') + (unknown > 0 ? ` + ${$gettext('inconnu')}` : '');
  return { known: true, label };
});
const singleCourse = computed(() => props.courses[0]);

const totalDurationHours = computed(() => {
  const sumMinutes = props.courses.reduce((acc, c) => acc + (c.duration_minutes || 0), 0);
  return formatDuration(sumMinutes, { showZeroMinutes: true });
});

// LIBELLÉ DE SEMAINE (EN-TÊTE) — résolu via le service de schéma (services/resourceSchema.ts), à
// partir des options attachées à week_type dans son info dict (backend/app/models/course.py)
// plutôt qu'un mapping dupliqué en dur ici.
// Valeurs de `week_type` : des chaînes (`W`, `A`, `B`, `Q`).
const weekTypeOptions = computed(() => (resourceSchema.property('courses', 'week_type')?.options || []) as Array<{ value: string; label: string }>);

function weekTypeLabelFor(weekType: string): string {
  const opt = weekTypeOptions.value.find((o) => o.value === weekType);
  return opt?.label || weekType;
}

const headerWeekTypeLabel = computed(() => {
  const distinct = new Set(props.courses.map(c => c.week_type));
  if (distinct.size === 0) return '';
  if (distinct.size > 1) return $gettext('Semaines multiples');
  return weekTypeLabelFor(props.courses[0].week_type);
});

const headerPeriodCodes = computed(() => {
  const hasNonAnnual = props.courses.some(c => !!c.period_type_id);
  if (!hasNonAnnual) return '';
  const codes = new Set<string>();
  props.courses.forEach(c => {
    (c.period_ids || []).forEach(pid => {
      const period = props.periods.find(p => p.id === pid);
      if (period) codes.add(period.code);
    });
  });
  return Array.from(codes).join(', ');
});

// COMPTEURS — nombre d'IDs distincts de ce type sur le(s) cours sélectionné(s), affiché à gauche
// du libellé de section, remplace les étiquettes "Sans <type>" supprimées.
function distinctCount(field: ResourceKey): number {
  const set = new Set<number>();
  props.courses.forEach(c => (c[field] || []).forEach((id) => set.add(id)));
  return set.size;
}

// OPTIONS DES MULTISELECT (mode 1 cours) — construites directement depuis les listes reçues en
// props, sous la forme {value, label} attendue par SearchableMultiSelect/SearchableSelect.
// Nom affiché : calculé par le serveur, toujours présent (texte vide à défaut).
function choice(id: number, label: string | null | undefined): DropdownOption {
  return { value: id, label: label ?? '' };
}
const subjectOptions = computed(() => props.subjects.map((s) => choice(s.id, s.name || s.display_name)));
const teacherOptions = computed(() => props.teachers.map((t) => choice(t.id, t.display_name)));
const divisionOptions = computed(() => props.divisions.map((d) => choice(d.id, d.display_name)));
const groupOptions = computed(() => props.groups.map((g) => choice(g.id, g.display_name)));
const classPartOptions = computed(() => props.classParts.map((cp) => choice(cp.id, cp.display_name)));
const nonTeachingStaffOptions = computed(() => props.nonTeachingStaffs.map((s) => choice(s.id, s.display_name)));
const materialOptions = computed(() => props.materials.map((m) => choice(m.id, m.display_name || m.name)));
// Élèves détachés (spec.md, « Élèves détachés ») : chargés seulement quand la fiche est ouverte,
// libellés avec leur classe pour distinguer deux homonymes.
// Ce que la fiche lit d'un élève (la ressource n'est pas dans le contrat typé).
type StudentChoice = { id: number; display_name?: string | null; first_name?: string | null; last_name?: string | null; division_id?: number | null };
const { items: students } = useGenericCache<StudentChoice>('students', undefined, () => props.show);
function studentLabel(s: StudentChoice): string {
  const name = s.display_name || `${s.first_name} ${s.last_name}`;
  const division = props.divisions.find((d) => d.id === s.division_id);
  return division ? `${name} (${division.display_name || division.name})` : name;
}
const studentOptions = computed(() => students.value.map((s) => ({ value: s.id, label: studentLabel(s) })));

// Pilote les 7 sections de ressources N-N à plat (ordre demandé : Enseignants, Divisions,
// Groupes, Parties de classe, Personnel, Matériels, Élèves détachés) — un seul bloc de template les parcourt tous
// plutôt que 6 blocs copiés-collés. `nameFn` sert uniquement au mode consolidé (2+ cours).
// Salles : section séparée ci-dessous (classroom_requirement_ids n'est plus une simple liste
// d'ids de Classroom mais une collection possédée de CourseClassroomRequirement avec quantity —
// voir plan salles §1.4/§1.5/§1.7 — rendue par OwnedRelationField, pas SearchableMultiSelect).
// Relations N-N d'un cours montrées par la fiche (listes d'identifiants).
type ResourceKey = 'teacher_ids' | 'division_ids' | 'group_ids' | 'class_part_ids' | 'non_teaching_staff_ids'
  | 'material_ids' | 'detached_student_ids';

const RESOURCE_TYPES: Array<{
  key: ResourceKey;
  label: string;
  addLabel: string;
  core: boolean;
  options: { value: DropdownOption[] };
  nameFn: (id: number) => string;
}> = [
  { key: 'teacher_ids', label: $gettext('Enseignants'), addLabel: '', core: true, options: teacherOptions, nameFn: (id: number) => getTeacherName(props.teachers, id) },
  { key: 'division_ids', label: $gettext('Classes'), addLabel: '', core: true, options: divisionOptions, nameFn: (id: number) => getDivisionName(props.divisions, id) },
  { key: 'group_ids', label: $gettext('Groupes'), addLabel: $gettext('groupe'), core: false, options: groupOptions, nameFn: (id: number) => props.groups.find((g) => g.id === id)?.display_name || $gettext('Inconnu') },
  { key: 'class_part_ids', label: $gettext('Parties de classe'), addLabel: $gettext('partie de classe'), core: false, options: classPartOptions, nameFn: (id: number) => props.classParts.find((cp) => cp.id === id)?.display_name || $gettext('Inconnu') },
  { key: 'non_teaching_staff_ids', label: $gettext('Personnels'), addLabel: $gettext('personnel'), core: false, options: nonTeachingStaffOptions, nameFn: (id: number) => getNonTeachingStaffName(props.nonTeachingStaffs, id) },
  { key: 'material_ids', label: $gettext('Matériels'), addLabel: $gettext('matériel'), core: false, options: materialOptions, nameFn: (id: number) => props.materials.find((m) => m.id === id)?.display_name || $gettext('Inconnu') },
  { key: 'detached_student_ids', label: $gettext('Élèves détachés'), addLabel: $gettext('élèves détachés'), core: false, options: studentOptions, nameFn: (id: number) => { const s = students.value.find((x) => x.id === id); return s ? studentLabel(s) : $gettext('Inconnu'); } },
];
type ResourceType = typeof RESOURCE_TYPES[number];

// Rubriques facultatives ouvertes par « Ajouter : … » (oubliées au changement de cours).
const revealed = reactive(new Set<string>());
// Ressources qu'on peut glisser de la fiche vers une grille par ressource (proposition § 5) ; les
// salles aussi, par la même option du widget des besoins de salle (dragType, dragField) : on glisse
// la salle ou le groupe de salles demandé, que les grilles affichent comme une salle.
const RESOURCE_DRAG_TYPES: Record<string, string | undefined> = {
  teacher_ids: 'teacher',
  division_ids: 'division',
  non_teaching_staff_ids: 'non_teaching_staff',
};
watch(() => props.courses.map(c => c.id).join(','), () => revealed.clear());

function isRowVisible(rt: ResourceType): boolean {
  return rt.core || distinctCount(rt.key) > 0 || revealed.has(rt.key);
}

const hiddenOptionalTypes = computed(() => RESOURCE_TYPES.filter(rt => !isRowVisible(rt)));

const headerTitle = computed(() => {
  if (!isSingle.value) return $ngettext('%{count} cours', '%{count} cours', props.courses.length, { count: props.courses.length });
  return courseTitle(singleCourse.value, props.subjects);
});

const headerColor = computed(() => {
  const subj = isSingle.value ? props.subjects.find((s) => s.id === singleCourse.value.subject_id) : null;
  return subj?.color || 'var(--color-border-strong)';
});


// SECTION SALLES — voir commentaire ci-dessus. `field.options` embarque classroom_id (en plus de
// value/label) : nécessaire en mode liveSync d'OwnedRelationField, qui ne charge jamais les lignes
// complètes lui-même (voir son commentaire de tête) — c'est ce qui permet au surlignage
// (highlightField="classroom_id") de fonctionner sans aller-retour serveur supplémentaire ici.
function classroomRequirementLabel(classroomId: number, quantity: number): string {
  const name = getClassroomName(props.classrooms, classroomId);
  return quantity > 1 ? `${name} ×${quantity}` : name;
}

const classroomRequirementField = computed(() => ({
  resource: 'course_classroom_requirements',
  parentField: 'course_id',
  label: $gettext('Salles'),
  options: dataStore.courseClassroomRequirements.map(r => ({
    value: r.id,
    label: classroomRequirementLabel(r.classroom_id, r.quantity),
    classroom_id: r.classroom_id,
  })),
}));


// Écart de quantité non ventilé, {classroom_id: quantité manquante} — voir plan salles §1.5,
// contrairement aux 6 autres relations (simple liste d'ids manquants).
const underventilatedClassroomIds = computed<number[]>(() => {
  if (!showUnderventilatedHighlight.value) return [];
  const dict = singleCourse.value.underventilated_resource_ids?.classroom_requirement_ids;
  return dict ? Object.keys(dict).map(Number) : [];
});

// OwnedRelationField (mode liveSync) persiste lui-même via GenericListModal, mais ne connaît pas
// la ligne complète — il émet update:modelValue avec les ids frais après chaque mutation (voir
// GenericListRow.vue pour le même pattern) : sans relayer cet évènement vers un état local, ses
// tags resteraient figés sur l'instantané initial de classroom_requirement_ids après un
// ajout/retrait de salle depuis la popin d'édition.
const classroomRequirementIds = ref<number[]>([]);
watch(() => singleCourse.value?.classroom_requirement_ids, (val) => {
  classroomRequirementIds.value = val || [];
}, { immediate: true });

// En mode liveSync, OwnedRelationField émet des identifiants (ses lignes de brouillon ne sont émises
// qu'en mode formulaire).
function onClassroomRequirementIdsUpdated(value: number[] | ListRow[]) {
  classroomRequirementIds.value = value.filter((id): id is number => typeof id === 'number');
}

const consolidatedClassroomRequirements = computed(() => {
  const counts: Record<string, number> = {};
  props.courses.forEach(c => {
    const ids = dataStore.courseClassroomIdsMap[c.id] || [];
    if (ids.length === 0) return;
    const label = ids.map(id => getClassroomName(props.classrooms, id)).join(', ');
    counts[label] = (counts[label] || 0) + 1;
  });
  const total = props.courses.length;
  return Object.entries(counts).map(([label, count]) => ({
    label, count, total, isDivergent: count < total,
  })).sort((a, b) => b.count - a.count);
});


// SURLIGNAGE DES RESSOURCES INSUFFISAMMENT VENTILÉES — n'a de sens que pour un cours composé avec
// des enfants pas encore FULLY_VENTILATED (voir Course.underventilated_resource_ids, recalculé
// côté backend au même endroit que decomposition_status).
const showUnderventilatedHighlight = computed(() => {
  if (!isSingle.value) return false;
  const c = singleCourse.value;
  return !!c.is_composed && (c.children_ids?.length || 0) > 0 && c.decomposition_status !== 'FULLY_VENTILATED';
});

function highlightFor(field: string): number[] {
  if (!showUnderventilatedHighlight.value) return [];
  return singleCourse.value.underventilated_resource_ids?.[field] || [];
}

// Couleur de fond de la Matière = subject.color (mêmes teintes que CourseCard/TimetableGrid).
function hexToRgba(hex: string, alpha: number): string {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m) return hex;
  const num = parseInt(m[1], 16);
  return `rgba(${(num >> 16) & 255}, ${(num >> 8) & 255}, ${num & 255}, ${alpha})`;
}

const subjectFieldStyle = computed(() => {
  if (!isSingle.value) return {};
  const subj = props.subjects.find((s) => s.id === singleCourse.value.subject_id);
  if (!subj?.color) return {};
  return { backgroundColor: hexToRgba(subj.color, 0.15), borderColor: hexToRgba(subj.color, 0.5) };
});

// PERSISTANCE — appelle directement l'API générique (déjà validée côté serveur : conflits de
// ressources, cascade Group<->ClassPart...) puis remonte l'objet cours COMPLET renvoyé par le
// serveur (pas seulement le champ modifié localement) : App.vue le réinjecte dans son ref
// `courses`, ce qui propage par réactivité tout effet de bord (cascade, recalcul de
// decomposition_status/underventilated_resource_ids) à cette Fiche T et au reste de l'IHM.
async function updateCourseField(field: string, value: unknown) {
  // Brouillon : le changement est transmis (l'assistant l'applique à sa séance), jamais écrit.
  if (props.draft) {
    if (!props.readOnly) emit('patch', field, value);
    return;
  }
  const course = singleCourse.value;
  try {
    const updated = await api.updateGenericItem<Course>('courses', course.id, { [field]: value });
    emit('course-updated', updated);
  } catch (e: unknown) {
    emit('error', e);
  }
}

// POSITIONNEMENT — accrochée à la carte du cours par Floating UI ; détachée (position libre) dès
// qu'on glisse son en-tête, raccrochée au prochain cours sélectionné.
const x = ref(100);
const y = ref(100);
const containerRef = ref<HTMLElement | null>(null);
const arrowRef = ref<HTMLElement | null>(null);
const detached = ref(false);
const anchored = ref(false);
const arrowSide = ref<'left' | 'right' | 'top' | 'bottom'>('left');
const arrowStyle = ref<Record<string, string>>({});
const hiddenDuringDrag = ref(false);
let stopAutoUpdate: (() => void) | null = null;
let anchorEl: HTMLElement | null = null;

function findAnchor(): HTMLElement | null {
  if (props.anchorCourseId == null) return null;
  const cards = Array.from(document.querySelectorAll<HTMLElement>(`[data-course-id="${props.anchorCourseId}"]`));
  // Une carte placée sur la grille de préférence à celle du volet des cours à placer.
  return cards.find(c => c.dataset.placed === 'true') || cards[0] || null;
}

function placeTopRight() {
  const width = containerRef.value?.offsetWidth || 320;
  x.value = Math.max(10, window.innerWidth - width - 24);
  y.value = 140;
}

async function updatePosition() {
  const container = containerRef.value;
  if (!container || detached.value) return;
  if (!anchorEl || !anchorEl.isConnected) {
    // La carte a été redessinée (déplacement, filtre) : on la cherche à nouveau.
    stopAutoUpdate?.();
    stopAutoUpdate = null;
    anchor();
    return;
  }
  const { x: px, y: py, placement, middlewareData } = await computePosition(anchorEl, container, {
    strategy: 'fixed',
    placement: 'right-start',
    middleware: [
      offset(12),
      flip({ fallbackPlacements: ['left-start', 'bottom-start', 'top-start'] }),
      shift({ padding: 8 }),
      ...(arrowRef.value ? [arrow({ element: arrowRef.value, padding: 12 })] : []),
    ],
  });
  x.value = px;
  y.value = py;
  const side = placement.split('-')[0] as 'left' | 'right' | 'top' | 'bottom';
  // La flèche est sur le bord opposé au côté où la fiche est posée.
  arrowSide.value = ({ right: 'left', left: 'right', bottom: 'top', top: 'bottom' } as const)[side];
  const a = middlewareData.arrow;
  arrowStyle.value = side === 'left' || side === 'right'
    ? { top: a?.y != null ? `${a.y}px` : '16px' }
    : { left: a?.x != null ? `${a.x}px` : '16px' };
}

async function anchor() {
  if (props.docked) return;
  await nextTick();
  stopAutoUpdate?.();
  stopAutoUpdate = null;
  anchorEl = findAnchor();
  anchored.value = !!anchorEl;
  if (!containerRef.value) return;
  if (!anchorEl) {
    if (!detached.value) placeTopRight();
    return;
  }
  await nextTick();
  if (containerRef.value && anchorEl) stopAutoUpdate = autoUpdate(anchorEl, containerRef.value, updatePosition);
}

// Nouveau cours d'accroche : la fiche se raccroche.
watch(() => [props.show, props.anchorCourseId], () => {
  detached.value = false;
  if (props.show) anchor();
}, { immediate: true });

// Le cours a bougé (déplacement, retrait) : sa carte a changé de place dans le DOM.
watch(() => props.courses.map(c => `${c.id}:${c.timeslot_id}:${c.week_type}`).join(','), () => {
  if (props.show && !detached.value) anchor();
});

// Masquée pendant un glisser-déposer, pour ne pas cacher les cases visées.
// Sauf si le glisser part de la fiche elle-même (une ressource glissée vers une grille,
// proposition § 5) : la cacher ferait disparaître l'élément d'origine du glisser.
function onDocDragStart(event: DragEvent) {
  if (containerRef.value && event.target instanceof Node && containerRef.value.contains(event.target)) return;
  hiddenDuringDrag.value = true;
}
function onDocDragEnd() {
  hiddenDuringDrag.value = false;
  if (props.show && !detached.value) anchor();
}

onMounted(() => {
  document.addEventListener('dragstart', onDocDragStart);
  document.addEventListener('dragend', onDocDragEnd);
  document.addEventListener('drop', onDocDragEnd);
});

onUnmounted(() => {
  stopAutoUpdate?.();
  document.removeEventListener('dragstart', onDocDragStart);
  document.removeEventListener('dragend', onDocDragEnd);
  document.removeEventListener('drop', onDocDragEnd);
});

// Glisser l'en-tête : détache la fiche (position libre).
let startX = 0;
let startY = 0;
let dragOffsetX = 0;
let dragOffsetY = 0;

function startDrag(event: MouseEvent) {
  if ((event.target as HTMLElement).closest('button')) return;
  startX = event.clientX;
  startY = event.clientY;
  dragOffsetX = x.value;
  dragOffsetY = y.value;

  document.addEventListener('mousemove', onDrag);
  document.addEventListener('mouseup', stopDrag);
  document.body.style.userSelect = 'none';
}

function onDrag(event: MouseEvent) {
  const diffX = event.clientX - startX;
  const diffY = event.clientY - startY;
  if (!detached.value && Math.abs(diffX) + Math.abs(diffY) < 4) return;
  if (!detached.value) {
    detached.value = true;
    stopAutoUpdate?.();
    stopAutoUpdate = null;
  }
  // Limites d'écran basées sur la taille réelle de la fiche.
  const width = containerRef.value?.offsetWidth || 320;
  const height = containerRef.value?.offsetHeight || 240;
  x.value = Math.max(10, Math.min(window.innerWidth - width - 10, dragOffsetX + diffX));
  y.value = Math.max(10, Math.min(window.innerHeight - height - 10, dragOffsetY + diffY));
}

function stopDrag() {
  document.removeEventListener('mousemove', onDrag);
  document.removeEventListener('mouseup', stopDrag);
  document.body.style.userSelect = '';
}

// LOGIQUE DE CONSOLIDATION (mode 2+ cours sélectionnés, lecture seule)

function consolidate(attrGetter: (c: Course) => string) {
  const counts: Record<string, number> = {};
  props.courses.forEach(c => {
    const val = attrGetter(c) || $gettext('Non défini');
    counts[val] = (counts[val] || 0) + 1;
  });

  const total = props.courses.length;
  return Object.entries(counts).map(([label, count]) => ({
    label,
    count,
    total,
    isDivergent: count < total
  })).sort((a, b) => b.count - a.count);
}

// Variante pour les ressources N-N (hors Matière) : un cours sans aucune ressource de ce type ne
// produit plus de chip "Sans X" — il est simplement absent du regroupement (le compteur de
// section indique déjà le total de ressources distinctes).
function consolidateResource(field: ResourceKey, nameFn: (id: number) => string) {
  const counts: Record<string, number> = {};
  props.courses.forEach(c => {
    const ids: number[] = c[field] || [];
    if (ids.length === 0) return;
    const label = ids.map(nameFn).join(', ');
    counts[label] = (counts[label] || 0) + 1;
  });
  const total = props.courses.length;
  return Object.entries(counts).map(([label, count]) => ({
    label,
    count,
    total,
    isDivergent: count < total
  })).sort((a, b) => b.count - a.count);
}

const consolidatedSubjects = computed(() => {
  return consolidate(c => props.subjects.find((s) => s.id === c.subject_id)?.short_name || $gettext('Aucune Matière'));
});
</script>

<style scoped>
/* Posée à sa place (assistant « Décomposer le cours ») : ni flottante, ni ombre portée. */
.course-popin-container.is-docked {
  position: static;
  width: auto;
  max-height: none;
  box-shadow: none;
  z-index: auto;
}
.course-popin-container {
  position: fixed;
  width: 360px;
  max-width: calc(100vw - 16px);
  max-height: 80vh;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  box-shadow: var(--shadow-lg);
  /* Au-dessus de la grille, mais sous ce que la fiche ouvre : fenêtres (BaseModal, 1000) et listes
     déroulantes téléportées (SearchableSelect / SearchableMultiSelect, 2000). */
  z-index: 950;
  display: flex;
  flex-direction: column;
  font-size: var(--text-sm);
}

/* Flèche vers le cours : un carré tourné, bordé sur deux côtés. */
.popin-arrow {
  position: absolute;
  width: 12px;
  height: 12px;
  background: var(--color-surface);
  border: 1px solid var(--color-border);
  transform: rotate(45deg);
  z-index: 1;
}
.popin-arrow.side-left { left: -7px; border-top: 0; border-right: 0; }
.popin-arrow.side-right { right: -7px; border-bottom: 0; border-left: 0; }
.popin-arrow.side-top { top: -7px; border-right: 0; border-bottom: 0; }
.popin-arrow.side-bottom { bottom: -7px; border-left: 0; border-top: 0; }

.animate-pop {
  animation: popIn 0.18s cubic-bezier(0.16, 1, 0.3, 1);
}

@keyframes popIn {
  from { opacity: 0; transform: scale(0.97); }
  to { opacity: 1; transform: scale(1); }
}

/* En-tête : glisser pour détacher */
.popin-header {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 6px 7px 12px;
  border-bottom: 1px solid var(--color-border);
  border-radius: var(--radius-container) var(--radius-container) 0 0;
  background: var(--color-surface);
  cursor: grab;
  flex-shrink: 0;
}

.popin-header:active {
  cursor: grabbing;
}

.header-swatch {
  width: 10px;
  height: 10px;
  border-radius: 3px;
  flex: none;
}

.header-title {
  flex: 0 1 auto;
  min-width: 2.5em;
  font-weight: 600;
  font-size: var(--text-md);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.header-chip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 1px 7px;
  border-radius: var(--radius-pill);
  background: var(--color-bg-muted);
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  font-weight: 500;
  white-space: nowrap;
  flex: 0 100 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  --icon-size: 11px;
}

.header-spacer {
  flex: 1;
}

.header-btn {
  width: 26px;
  height: 26px;
  flex: none;
  display: inline-grid;
  place-items: center;
  border: 0;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--color-text-secondary);
  cursor: pointer;
  --icon-size: 15px;
}

.header-btn:hover {
  background: var(--color-hover);
  color: var(--color-text);
}

.header-btn.is-danger { color: var(--color-danger); }

/* Durée : − 1h00 + ; semaine : Hebdo. | Sem. A | Sem. B. */
.duration-stepper { justify-self: start; width: max-content; display: inline-flex; align-items: center; border: 1px solid var(--color-border-strong); border-radius: var(--radius-control); overflow: hidden; }
.stepper-btn {
  width: 28px; height: 28px; border: 0; background: var(--color-surface); color: var(--color-text);
  font: inherit; font-size: 15px; font-weight: 600; cursor: pointer;
}
.stepper-btn:hover:not(:disabled) { background: var(--color-hover); }
.stepper-btn:disabled { opacity: 0.35; cursor: default; }
.stepper-value { min-width: 56px; text-align: center; font-weight: 600; border-left: 1px solid var(--color-border); border-right: 1px solid var(--color-border); line-height: 28px; }
.week-segment { justify-self: start; width: max-content; display: inline-flex; border: 1px solid var(--color-border-strong); border-radius: var(--radius-control); overflow: hidden; }
.week-option {
  padding: 0 10px; height: 28px; border: 0; background: var(--color-surface); color: var(--color-text-secondary);
  font: inherit; font-size: var(--text-xs); font-weight: 500; cursor: pointer; white-space: nowrap;
}
.week-option + .week-option { border-left: 1px solid var(--color-border); }
.week-option:hover { background: var(--color-hover); }
.week-option.is-current { background: var(--color-accent-subtle); color: var(--color-text); font-weight: 600; }
.header-btn.is-danger:hover { background: var(--color-danger-bg); color: var(--color-danger); }

/* Pied : actions sur le cours ou la sélection. */
.popin-footer {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 7px 6px 7px 12px;
  border-top: 1px solid var(--color-border);
  border-radius: 0 0 var(--radius-container) var(--radius-container);
  background: var(--color-bg-subtle);
  flex-shrink: 0;
}

.footer-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 28px;
  padding: 0 9px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-control);
  background: var(--color-surface);
  color: var(--color-text);
  font: inherit;
  font-size: var(--text-xs);
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  --icon-size: 14px;
}

.footer-btn:hover { background: var(--color-hover); }

.footer-btn.is-primary {
  background: var(--color-accent);
  border-color: var(--color-accent);
  color: #fff;
}

.footer-btn.is-primary:hover { background: var(--color-accent-hover); }

.header-btn.is-on {
  color: var(--color-warning);
}

/* Corps : étiquette à gauche, champ à droite, une ligne par ressource renseignée. */
.popin-body {
  position: relative;
  z-index: 2;
  padding: 8px 12px 10px;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.popin-row {
  display: grid;
  grid-template-columns: 80px 1fr;
  align-items: center;
  gap: 8px;
  min-height: 30px;
}

/* Une cellule de grille garde par défaut min-width: auto : sans ce reset, le widget de droite
   pousse au-delà de la colonne 1fr et fait déborder la fiche. */
.popin-row > *:last-child {
  min-width: 0;
}

/* Densité de la fiche : champs à étiquettes plus bas que dans un formulaire. */
.popin-row :deep(.input-tags-wrapper) {
  min-height: 32px;
  padding-top: 3px;
  padding-bottom: 3px;
}

.popin-row :deep(.search-input) {
  min-width: 40px;
}

.row-label {
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--color-text-muted);
}

.row-empty {
  color: var(--color-text-muted);
  font-size: var(--text-xs);
}

.row-text {
  font-size: var(--text-sm);
  color: var(--color-text);
}

.chips-container {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  min-height: 28px;
}

.editable-field {
  border-radius: var(--radius-control);
  transition: background-color 0.2s, border-color 0.2s;
}

.popin-more {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  margin-top: 2px;
  padding-top: 7px;
  border-top: 1px dashed var(--color-border);
  font-size: var(--text-xs);
  color: var(--color-text-muted);
}

.more-link {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  border: 0;
  background: none;
  padding: 0;
  font: inherit;
  font-weight: 500;
  color: var(--color-accent);
  cursor: pointer;
  --icon-size: 11px;
}

.more-link:hover {
  text-decoration: underline;
}
</style>
