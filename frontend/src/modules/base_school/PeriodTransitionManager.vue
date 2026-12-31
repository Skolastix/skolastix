<template>
  <div class="period-transition-manager glass-morphism">
    <div class="manager-header">
      <h3 class="title"><BaseIcon name="calendar" /> {{ $gettext('Calendrier des Périodes') }}</h3>
      
      <div class="school-selector-container">
        <label for="school-select" class="selector-label">{{ $gettext('Établissement :') }}</label>
        <select id="school-select" v-model="selectedSchoolId" class="select-custom">
          <option v-for="school in schools" :key="school.id" :value="school.id">
            {{ school.name }}
          </option>
        </select>
      </div>

      <div v-if="activeSchool && hasSchoolDates" class="school-year-badge">
        {{ $gettext('Année scolaire :') }} <strong>{{ formatDateNice(activeSchool.student_start_date) }}</strong> {{ $gettext('au') }} <strong>{{ formatDateNice(activeSchool.student_end_date) }}</strong>
      </div>
    </div>

    <div v-if="!periodTypeId" class="placeholder-view">
      <BaseIcon name="arrow-left" class="placeholder-icon" />
      <p class="placeholder-text">{{ $gettext('Sélectionnez un type de période à gauche pour configurer son calendrier.') }}</p>
    </div>

    <div v-else class="manager-content">
      <div v-if="!hasSchoolDates" class="alert-warning">
        <BaseIcon name="alert-triangle" /> {{ $gettext('Renseignez d\'abord les dates de rentrée et de sortie dans la fiche établissement.') }}
      </div>

      <div v-else class="table-wrapper">
        <table class="premium-table">
          <thead>
            <tr class="header-tr">
              <th style="width: 15%;" class="header-th">{{ $gettext('Code') }}</th>
              <th style="width: 40%;" class="header-th">{{ $gettext('Nom de la période') }}</th>
              <th style="width: 20%;" class="header-th">{{ $gettext('Date Début') }}</th>
              <th style="width: 20%;" class="header-th">{{ $gettext('Date Fin (Transition)') }}</th>
              <th style="width: 5%;" class="header-th actions-th"></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(p, index) in localPeriods" :key="index" class="body-tr">
              <td class="body-td">
                <input type="text" v-model="p.code" class="inline-input" :placeholder="$gettext('ex: S1')" required />
              </td>
              <td class="body-td">
                <input type="text" v-model="p.name" class="inline-input" :placeholder="$gettext('ex: Semestre 1')" required />
              </td>
              <td class="body-td">
                <span v-if="index === 0" class="date-text locked">
                  {{ formatDateNice(p.start_date) }} {{ $gettext('(Rentrée - Verrouillée)') }}
                </span>
                <span v-else class="date-text">
                  {{ formatDateNice(p.start_date) }}
                </span>
              </td>
              <td class="body-td">
                <span v-if="index === localPeriods.length - 1" class="date-text locked">
                  {{ formatDateNice(p.end_date) }} {{ $gettext('(Sortie - Verrouillée)') }}
                </span>
                <input 
                  v-else 
                  type="date" 
                  :value="p.end_date"
                  :min="p.start_date"
                  :max="addDays(localPeriods[index + 1].end_date, -1)"
                  @change="handleTransitionChange(index, ($event.target as HTMLInputElement).value)"
                  class="input-date-inline"
                />
              </td>
              <td class="body-td actions-td">
                <div class="actions-group">
                  <button 
                    v-if="localPeriods.length > 1" 
                    class="btn-action btn-delete" 
                    @click.stop="deletePeriod(index)"
                    :title="$gettext('Supprimer (fusionne l\'intervalle)')"
                  >
                    <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                    </svg>
                  </button>
                </div>
              </td>
            </tr>
            <tr v-if="localPeriods.length === 0">
              <td colspan="5" class="empty-row text-center" style="padding: 20px;">
                {{ $gettext('Aucune période définie. Cliquez sur "Ajouter une période" pour commencer.') }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="actions-footer">
        <button class="btn btn-secondary btn-sm" @click="addPeriod">
          <BaseIcon name="plus" /> {{ $gettext('Ajouter une période') }}
        </button>
        <button 
          class="btn btn-primary btn-sm" 
          :disabled="saving" 
          @click="savePeriods"
        >
          <BaseIcon v-if="!saving" name="save" /> {{ saving ? $gettext('Enregistrement...') : $gettext('Enregistrer') }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import BaseIcon from '../../components/BaseIcon.vue';
import { ref, computed, watch } from 'vue';
import * as api from '../../services/api';
import { useGenericCache } from '../../composables/useGenericCache';
import { $gettext } from '../../i18n';
import { useNotificationStore } from '../../stores/notifications';
import { formatDate } from '../../utils/format';

interface School {
  id: number;
  name: string;
  uai: string;
  student_start_date: string;
  student_end_date: string;
}

interface Period {
  id?: number;
  period_type_id: number;
  school_id?: number;
  code: string;
  name: string;
  start_date: string;
  end_date: string;
  isNew?: boolean;
}

const props = defineProps<{
  periodTypeId: number | null;
  schools: School[];
}>();

const emit = defineEmits<{
  (e: 'change'): void;
}>();

const localPeriods = ref<Period[]>([]);
const saving = ref(false);
const notificationStore = useNotificationStore();
const selectedSchoolId = ref<number | null>(null);

watch(() => props.schools, (newSchools) => {
  if (newSchools && newSchools.length > 0) {
    if (selectedSchoolId.value === null || !newSchools.some(s => s.id === selectedSchoolId.value)) {
      selectedSchoolId.value = newSchools[0].id;
    }
  }
}, { immediate: true });

const activeSchool = computed(() => {
  if (!props.schools || !selectedSchoolId.value) return null;
  return props.schools.find(s => s.id === selectedSchoolId.value) || null;
});

const hasSchoolDates = computed(() => {
  return !!activeSchool.value?.student_start_date && !!activeSchool.value?.student_end_date;
});

// Périodes de l'école sélectionnée via le cache partagé (voir useGenericCache,
// architecture.md §15.T) — partage sa clé/son fetch avec PreferenceGrid pour la même école, et
// avec periodsList (App.vue) via le préfixe ['genericList','periods'] pour l'invalidation. Le
// filtrage par periodTypeId et le tri restent une dérivation locale : localPeriods reste un
// brouillon éditable (ajout/suppression de lignes avant enregistrement), pas un simple miroir.
const schoolPeriodsFilter = computed(() => (selectedSchoolId.value ? { school_id: selectedSchoolId.value } : null));
const { items: schoolPeriods } = useGenericCache<Period>('periods', schoolPeriodsFilter, computed(() => !!selectedSchoolId.value));

function loadPeriods() {
  if (!props.periodTypeId || !selectedSchoolId.value) {
    localPeriods.value = [];
    return;
  }
  // Copies : le brouillon ne modifie jamais les lignes du cache partagé.
  localPeriods.value = (schoolPeriods.value as Period[])
    .filter((p) => Number(p.period_type_id) === Number(props.periodTypeId))
    .sort((a, b) => a.start_date.localeCompare(b.start_date))
    .map((p) => ({ ...p }));
  adjustPeriodsToSchoolDates();
}

watch([() => props.periodTypeId, selectedSchoolId, schoolPeriods], loadPeriods, { immediate: true });
watch(activeSchool, adjustPeriodsToSchoolDates);

function adjustPeriodsToSchoolDates() {
  if (!hasSchoolDates.value || localPeriods.value.length === 0 || !activeSchool.value) return;
  const start = activeSchool.value.student_start_date;
  const end = activeSchool.value.student_end_date;
  if (localPeriods.value[0].start_date !== start) {
    localPeriods.value[0].start_date = start;
  }
  if (localPeriods.value[localPeriods.value.length - 1].end_date !== end) {
    localPeriods.value[localPeriods.value.length - 1].end_date = end;
  }
}

function formatDateNice(dateStr: string): string {
  if (!dateStr) return '';
  try {
    const d = new Date(dateStr);
    return formatDate(d);
  } catch {
    return dateStr;
  }
}

function formatDateISO(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function addDays(dateStr: string, days: number): string {
  const d = new Date(dateStr);
  d.setDate(d.getDate() + days);
  return formatDateISO(d);
}

function handleTransitionChange(index: number, newEndDate: string) {
  if (index < 0 || index >= localPeriods.value.length - 1) return;
  localPeriods.value[index].end_date = newEndDate;
  localPeriods.value[index + 1].start_date = addDays(newEndDate, 1);
}

function addPeriod() {
  if (!hasSchoolDates.value || !activeSchool.value || !props.periodTypeId || !selectedSchoolId.value) return;
  const typeId = props.periodTypeId;

  if (localPeriods.value.length === 0) {
    localPeriods.value.push({
      period_type_id: typeId,
      school_id: selectedSchoolId.value,
      code: 'P1',
      name: $gettext('Période %{number}', { number: 1 }),
      start_date: activeSchool.value.student_start_date,
      end_date: activeSchool.value.student_end_date,
      isNew: true
    });
    return;
  }

  const lastIndex = localPeriods.value.length - 1;
  const lastPeriod = localPeriods.value[lastIndex];
  const start = new Date(lastPeriod.start_date);
  const end = new Date(lastPeriod.end_date);
  const diffDays = Math.ceil((end.getTime() - start.getTime()) / (1000 * 60 * 60 * 24));

  if (diffDays <= 2) {
    notificationStore.showNotification('error', $gettext("La période est trop courte pour être divisée."));
    return;
  }

  const midDays = Math.floor(diffDays / 2);
  const midDateStr = addDays(lastPeriod.start_date, midDays);

  const oldEndDate = lastPeriod.end_date;
  lastPeriod.end_date = midDateStr;

  const nextNum = localPeriods.value.length + 1;
  localPeriods.value.push({
    period_type_id: typeId,
    school_id: selectedSchoolId.value,
    code: 'P' + nextNum,
    name: $gettext('Période %{number}', { number: nextNum }),
    start_date: addDays(midDateStr, 1),
    end_date: oldEndDate,
    isNew: true
  });
}

function deletePeriod(index: number) {
  if (localPeriods.value.length <= 1) return;
  const deleted = localPeriods.value[index];
  if (index === 0) {
    localPeriods.value[1].start_date = deleted.start_date;
  } else {
    localPeriods.value[index - 1].end_date = deleted.end_date;
  }
  localPeriods.value.splice(index, 1);
  adjustPeriodsToSchoolDates();
}

// Le calendrier entier part en UN appel (PeriodType.set_calendar, audit GEN-6) : le serveur supprime
// les périodes absentes de la liste, modifie les autres, crée les nouvelles et contrôle la continuité
// une seule fois, dans une seule transaction — une erreur ne laisse plus un calendrier à moitié
// enregistré. Les règles (sans trou ni chevauchement, de la rentrée à la sortie) sont celles du
// serveur (models/period.py) ; cet écran ne fait que les rendre faciles à respecter.
async function savePeriods() {
  if (!props.periodTypeId || !selectedSchoolId.value) return;
  saving.value = true;
  try {
    await api.callInstanceMethod('period_types', props.periodTypeId, 'set_calendar', {
      kwargs: {
        school_id: selectedSchoolId.value,
        periods: localPeriods.value.map((p) => ({
          id: p.isNew ? null : (p.id ?? null),
          code: p.code,
          name: p.name,
          start_date: p.start_date,
          end_date: p.end_date,
        })),
      },
    });
    notificationStore.showNotification('success', $gettext('Calendrier des périodes enregistré.'));
    emit('change');
    // Invalide le cache partagé 'periods' : schoolPeriods se rafraîchit, et localPeriods avec, via
    // le watch ci-dessus.
    window.dispatchEvent(new CustomEvent('resource:mutated', { detail: { resource_name: 'periods' } }));
  } catch (e) {
    const message = e instanceof Error ? e.message : String(e);
    notificationStore.showNotification('error', $gettext('Erreur : %{message}', { message }));
  } finally {
    saving.value = false;
  }
}
</script>

<style scoped>
.period-transition-manager {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 20px;
  box-sizing: border-box;
  overflow-y: auto;
  color: var(--color-text);
}

.manager-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--color-border);
  padding-bottom: 12px;
}

.school-selector-container {
  display: flex;
  align-items: center;
  gap: 8px;
}

.selector-label {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text-secondary);
}

.title {
  font-size: var(--text-lg);
  font-weight: 600;
  margin: 0;
}

.school-year-badge {
  font-size: var(--text-xs);
  color: var(--color-text-secondary);
  background: var(--color-bg-canvas);
  padding: 4px 10px;
  border-radius: var(--radius-control);
  border: 1px solid var(--color-border);
}

.placeholder-view {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  flex: 1;
  color: var(--color-text-secondary);
  text-align: center;
  padding: 40px;
}

.placeholder-icon {
  --icon-size: 40px;
  stroke-width: 1.5;
  color: var(--color-text-disabled);
  margin-bottom: 16px;
}

.placeholder-text {
  font-size: var(--text-sm);
  max-width: 250px;
}

.alert-warning {
  background-color: var(--color-warning-bg);
  border: 1px solid var(--color-warning-border);
  color: var(--color-warning);
  padding: 12px;
  border-radius: var(--radius-container);
  font-size: var(--text-sm);
  margin-bottom: 15px;
}

.table-wrapper {
  flex: 1;
  position: relative;
  overflow: auto;
  border: 1px solid var(--color-border);
  border-radius: 0;
  background-color: var(--color-surface);
  margin-bottom: 20px;
}

.premium-table {
  width: 100%;
  border-collapse: collapse;
  text-align: left;
}

.header-tr {
  background-color: var(--color-bg-muted);
  border-bottom: 2px solid var(--color-border);
}

.header-th {
  position: sticky;
  top: 0;
  background-color: var(--color-bg-muted);
  z-index: 10;
  color: var(--color-text-secondary);
  font-size: var(--text-sm);
  font-weight: 600;
  padding: 8px 16px;
  user-select: none;
  border-right: 1px solid var(--color-border);
}

.body-tr {
  border-bottom: 1px solid var(--color-border);
  transition: background-color var(--transition-fast, 0.15s);
  background-color: var(--color-surface);
}

.body-tr:hover {
  background-color: var(--color-bg-subtle);
}

.body-td {
  padding: 0;
  font-size: var(--text-sm);
  color: var(--color-text);
  border-right: 1px solid var(--color-border);
  vertical-align: middle;
}

.actions-th {
  width: 45px !important;
  min-width: 45px !important;
  max-width: 45px !important;
  padding: 8px 4px !important;
  text-align: center;
  border-right: none;
}

.actions-td {
  width: 45px !important;
  min-width: 45px !important;
  max-width: 45px !important;
  padding: 0 4px !important;
  text-align: center;
  border-right: none;
}

.actions-group {
  display: flex;
  justify-content: center;
  gap: 8px;
}

.btn-action {
  background: transparent;
  border: none;
  width: 28px;
  height: 28px;
  border-radius: var(--radius-control);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--color-text-secondary);
  transition: all var(--transition-fast, 0.15s);
}

.btn-action svg {
  width: 16px;
  height: 16px;
}

.btn-delete:hover {
  background-color: var(--color-danger-bg);
  color: var(--color-danger, var(--color-danger));
}

.inline-input {
  width: 100%;
  background-color: transparent;
  border: 1px solid transparent;
  color: var(--color-text);
  padding: 6px 10px;
  border-radius: 0;
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  transition: all var(--transition-fast, 0.15s);
  box-sizing: border-box;
}

.inline-input:hover {
  background-color: var(--color-bg-subtle);
  border-color: var(--color-border);
}

.inline-input:focus {
  background-color: var(--color-surface);
  border-color: var(--color-accent);
  box-shadow: 0 0 0 2px var(--color-focus-ring);
}

.date-text {
  font-family: monospace;
  color: var(--color-text-secondary);
  font-size: var(--text-xs);
  display: block;
  padding: 6px 10px;
  border: 1px solid transparent;
}

.date-text.locked {
  font-style: italic;
  color: var(--color-text-muted, var(--color-text-muted));
}

.input-date-inline {
  background: var(--color-bg-canvas);
  border: 1px solid var(--color-border);
  color: var(--color-text);
  padding: 4px 8px;
  border-radius: var(--radius-control);
  font-family: monospace;
  font-size: var(--text-xs);
  transition: border-color var(--transition-fast, 0.15s);
  margin: 4px 12px;
}

.input-date-inline:focus {
  border-color: var(--color-accent);
}

.actions-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.btn {
  padding: 6px 14px;
  border-radius: var(--radius-control);
  font-weight: 500;
  font-size: var(--text-xs);
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-sm {
  padding: 5px 12px;
}

.btn-secondary {
  background-color: var(--color-bg-canvas);
  border: 1px solid var(--color-border);
  color: var(--color-text);
}

.btn-secondary:hover {
  background-color: var(--color-border);
}

.btn-primary {
  background-color: var(--color-accent);
  border: 1px solid var(--color-accent);
  color: var(--color-text-on-accent);
}

.btn-primary:hover:not(:disabled) {
  opacity: 0.9;
}

.btn-primary:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.text-center {
  text-align: center;
}

/* Icônes du jeu commun (BaseIcon, R5) et cibles de 24 px (R6) */
.title { display: inline-flex; align-items: center; gap: 8px; --icon-size: 18px; }
.alert-warning { --icon-size: 16px; }
</style>
