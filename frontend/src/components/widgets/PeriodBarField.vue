<template>
  <!-- Barre des périodes (`widget: "period_bar"`, proposition_decomposition_cours.md P4) : un segment
       par période, sa largeur selon ses dates, dans l'ordre chronologique ; un clic allume ou éteint
       la période (case à cocher native, accessible au clavier). Valeur : la liste des périodes
       allumées. Aucune période allumée, comme une liste vide : toutes. -->
  <div class="period-bar" role="group" :aria-label="ariaLabel || $gettext('Périodes')">
    <p v-if="!periods.length" class="period-bar-empty">{{ emptyText }}</p>
    <label
      v-for="period in periods"
      :key="period.id"
      class="period-bar-segment"
      :class="{ 'is-on': isOn(period.id), 'is-disabled': disabled }"
      :style="{ flexGrow: weight(period) }"
      :title="dateRange(period)"
    >
      <input
        type="checkbox"
        class="period-bar-input"
        :checked="isOn(period.id)"
        :disabled="disabled"
        @change="toggle(period.id)"
      />
      <span class="period-bar-name">{{ period.name || period.code }}</span>
      <span class="period-bar-dates">{{ dateRange(period) }}</span>
    </label>
  </div>
</template>

<script setup lang="ts">
// Widget générique d'un champ many2many vers les périodes (`period_ids`). Périodes proposées :
// `field.options` (enregistrements chargés par la fiche) ou, à défaut, celles de la ressource
// `periods` lues par le cache partagé ; filtrées par type quand `widgetParams.periodTypeField` nomme
// le champ de la fiche qui porte ce type (ex. `period_type_id`), ou par `widgetParams.periodTypeId`.
// Premier usage : la Fiche T d'une séance dans l'assistant « Décomposer le cours » (D4 : l'assistant
// seulement pour l'instant).
import { computed } from 'vue';
import { $gettext } from '../../i18n';
import { useGenericCache } from '../../composables/useGenericCache';

interface PeriodRecord { id: number; name?: string; code?: string; start_date?: string; end_date?: string; period_type_id?: number | null }

const props = defineProps<{
  modelValue?: number[] | null;
  field?: { options?: PeriodRecord[] };
  widgetParams?: { periodTypeField?: string; periodTypeId?: number | null; emptyText?: string };
  disabled?: boolean;
  parentRecord?: Record<string, unknown>;
  ariaLabel?: string;
}>();
const emit = defineEmits<{ (e: 'update:modelValue', value: number[]): void }>();

const { items: cached } = useGenericCache<PeriodRecord>('periods');

const periodTypeId = computed<number | null | undefined>(() => {
  const fieldName = props.widgetParams?.periodTypeField;
  if (fieldName) return (props.parentRecord?.[fieldName] as number | null | undefined) ?? null;
  return props.widgetParams?.periodTypeId;
});

const periods = computed<PeriodRecord[]>(() => {
  const all = props.field?.options?.length ? props.field.options : cached.value;
  const typeId = periodTypeId.value;
  return all
    .filter(p => typeId === undefined || typeId === null || p.period_type_id === typeId)
    .slice()
    .sort((a, b) => String(a.start_date || '').localeCompare(String(b.start_date || '')));
});

const emptyText = computed(() => props.widgetParams?.emptyText || $gettext('Aucune période pour ce cours.'));
const selected = computed(() => new Set(props.modelValue || []));
const isOn = (id: number) => selected.value.has(id);

function toggle(id: number) {
  if (props.disabled) return;
  const next = new Set(selected.value);
  if (next.has(id)) next.delete(id); else next.add(id);
  emit('update:modelValue', periods.value.map(p => p.id).filter(pid => next.has(pid)));
}

// Largeur proportionnelle à la durée de la période, en jours (au moins un).
function weight(period: PeriodRecord): number {
  const start = Date.parse(period.start_date || '');
  const end = Date.parse(period.end_date || '');
  if (!Number.isFinite(start) || !Number.isFinite(end)) return 1;
  return Math.max(1, Math.round((end - start) / 86400000) + 1);
}

function dateRange(period: PeriodRecord): string {
  const format = (iso?: string) => (iso ? new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : '');
  return period.start_date && period.end_date ? `${format(period.start_date)} → ${format(period.end_date)}` : '';
}
</script>

<style scoped>
.period-bar {
  display: flex;
  border: 1px solid var(--color-border-strong);
  border-radius: 6px;
  overflow: hidden;
  min-height: 34px;
}
.period-bar-empty {
  margin: 0;
  padding: 6px 10px;
  font-size: var(--text-sm);
  color: var(--color-text-muted);
}
.period-bar-segment {
  position: relative;
  flex-basis: 0;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  padding: 4px 8px;
  border-left: 1px solid var(--color-border-strong);
  background: var(--color-bg-subtle);
  color: var(--color-text-muted);
  text-decoration: line-through;
  cursor: pointer;
  font-size: var(--text-sm);
}
.period-bar-segment:first-child { border-left: 0; }
.period-bar-segment.is-on {
  background: var(--color-accent-subtle);
  color: var(--color-accent);
  text-decoration: none;
  font-weight: 600;
}
.period-bar-segment.is-disabled { cursor: default; }
.period-bar-segment:focus-within { outline: 2px solid var(--color-accent); outline-offset: -2px; }
.period-bar-input { position: absolute; opacity: 0; width: 1px; height: 1px; }
.period-bar-name, .period-bar-dates { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.period-bar-dates { font-size: var(--text-xs); font-weight: 400; }
</style>
